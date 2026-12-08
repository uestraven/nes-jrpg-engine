# Assignment 008-B — selective OAM parking (Lever 1)

**Status: IN PROGRESS.** Sections are filled as the work is done; nothing here
is a claim until its evidence is recorded.

**Branch:** `m1d-oam-optimization`, from `522ec8f`.
**Accepted optimization baseline:** `522ec8f` (008-A).
**Authorised scope:** Lever 1 only — replace the unconditional per-frame park
of all 64 sprites with a bounded selective park.

---

## 1. Pre-implementation OAM lifecycle investigation — §4

**Completed and committed before any runtime file was modified.** The
measurements and source references below are from `522ec8f`.

### 1.1 Every writer of the OAM shadow, in the production ROM

Enumerated by grep over all of `src/`, excluding the diagnostic ROM, which has
its own RAM module and never links with these.

| Writer | Where | What it writes |
|---|---|---|
| `reset_handler` | `src/boot/reset.s:66-71` | **all 256 bytes to `$FF`** |
| `ppu_clear_oam` | `src/hardware/ppu/ppu.s:142-152` | **all 256 bytes to `$FF`**, then sets `oam_dirty` |
| `ms_begin` | `src/world/metasprite.s:73-84` | **the 64 Y bytes only**, to `$FF` (`OAM_Y_OFFSCREEN`); steps the index by 4 |
| `ms_draw_16x16_at` | `src/world/metasprite.s:204-241` | one entry's four bytes, at offset `ms_count * 4` |

**Nothing else in the production ROM touches `oam_buffer`.** In particular
**no scene load, map change or population change clears it** —
`ppu_clear_oam`'s only production caller is `reset.s:92` (the other caller,
`diag.s:69`, is the diagnostic ROM).

**`ms_begin` parks Y only, not whole entries.** That matters for equivalence:
the tile, attribute and X bytes of an unoccupied entry already hold stale data
from whenever that entry was last composed, and have done since M1-B. Selective
parking does not change that — it changes only *how many* Y bytes are written.

### 1.2 Does the initialization actually hide sprites? — §7

**Yes, and it is `$FF`, not zero.** §7 warns against assuming zero-initialized
OAM is hidden, and it would not be: OAM Y is the true Y minus one, so a Y byte
of 0 puts a sprite on scanlines 1–8, plainly visible. Both initialization
paths write `$FF`, which is in the `$EF-$FF` range the PPU treats as hidden
(`https://www.nesdev.org/wiki/PPU_OAM`, read 2026-12-06, recorded in
`docs/hardware/REFERENCES.md`).

Note the ordering in `reset_handler`: it clears all 2 KiB of RAM to **zero**
first, and then fills `oam_buffer` with `$FF`. So the RAM clear does not leave
OAM in a hidden state — the explicit `$FF` fill that follows it does.

### 1.3 Do occupied entries form a contiguous prefix? — §4 item 3

**Yes, strictly, with no holes.** `ms_draw_16x16_at` computes the destination
as `ms_count * 4`:

```asm
        ldx ms_count
        txa
        asl a
        asl a
        tax                         ; byte offset = slot * 4
        … four stores …
        inc ms_count
```

So every placed entry goes at the next free slot and `ms_count` advances by
exactly one. A quadrant that is clipped branches to `next_quad` **before** the
stores and before the increment, so it consumes no slot and creates no hole.

### 1.4 Does `ms_count` count hardware entries? — §4 item 4

**Yes — hardware entries placed, not metasprites, not NPCs.** `inc ms_count`
sits inside the per-quadrant placement, after the four byte stores. A 16×16
metasprite wholly on screen advances it by 4; one straddling an edge advances
it by 1, 2 or 3; one entirely off screen advances it by 0.

This is exactly the quantity §6 requires be tracked, and it is already
maintained. **No new per-sprite metadata is needed** — §16's preference.

### 1.5 Clipped and refused metasprites — §4 item 6

| Case | Effect on `ms_count` |
|---|---|
| wholly visible 16×16 | **+4** |
| straddling one edge | **+2** (one column or row of quadrants clipped) |
| straddling a corner | **+1** |
| entirely off screen | **0** — all four quadrants branch away |
| **refused** for want of slots | **0** — `ms_count + 4 > 64` returns with carry set, before any store |

So a composition's entry count can fall **without any population change**,
purely because an entity walked towards an edge. §8's "constant visible
population with fewer placed quadrants" is not a contrived case; it happens
every time an NPC approaches a screen boundary.

### 1.6 When is the composition complete? — §4 items 7 and 8, and §5

The architect's source review is confirmed. The order in `world_main` is:

```
wait_frame → handle_input → player_update → ent_update_all → camera_update
           → stream_update → camera_commit → player_draw → ent_draw_all
```

and `draw_player` (`src/world/player.s:674-699`) both **opens** the
composition with `jsr ms_begin` and **closes** it with `jmp ms_end` — a tail
call, which is why `grep "jsr ms_end"` finds nothing.

`ms_end` is three instructions:

```asm
.proc ms_end
        lda #1
        sta oam_dirty
        rts
.endproc
```

**So `oam_dirty` is set before `ent_draw_all` has composed a single NPC.** The
current `ms_end` is therefore not the end of the composition, exactly as §5
states.

**Why that is harmless today**, and this is the key finding for §10:
`oam_dirty` does not publish anything. The gate is **`nmi_ready`**.
`nmi_handler` does `lda nmi_ready / beq no_updates` and performs the DMA only
inside that branch; `wait_frame` sets `nmi_ready = 1` as its *first* action and
then spins. So throughout the main-loop body `nmi_ready` is **0**, and an NMI
arriving mid-composition increments `missed_count` and touches neither OAM nor
VRAM.

| Stage | Where |
|---|---|
| composition becomes complete | when `ent_draw_all` returns |
| composition becomes eligible for DMA | when `wait_frame` sets `nmi_ready = 1`, after the whole body |
| composition is consumed | the next NMI, which clears `nmi_ready` and DMAs |

**`oam_dirty` selects whether to DMA; `nmi_ready` decides whether the frame's
work is publishable at all.** Selective parking must finish before
`wait_frame`, which is a much weaker requirement than finishing before
`oam_dirty` is set.

### 1.7 Missed deadlines — §4 item 10 and §10

A missed deadline means the NMI found `nmi_ready = 0`: it counts the miss and
performs **no** DMA. The main thread then finishes the body, closes the
composition, and publishes at the next `wait_frame`. The composition arrives one
frame late and is otherwise complete.

**Consequence for the occupancy state:** it must be updated only when a
composition *completes*, never speculatively. Then a missed deadline cannot
leave it describing a composition that was never finished, because the only
writer runs at the end of a finished one. This is a property of where the
update is placed, and §3 of the implementation keeps it.

### 1.8 Maximum occupancy and the 256-byte boundary — §9

`ms_count` can legitimately reach **64**, whose byte offset is **256** — zero
in a byte. `ms_begin` sidesteps this today by looping on the *byte* index and
relying on `inx`×4 wrapping to 0 after 64 entries, which works only because it
always covers the whole buffer.

**A selective park must loop on the ENTRY index, not the byte offset.** Parking
entries `C … P-1` where `P ≤ 64` touches byte offsets `4C … 4(P-1)`, and the
largest is `4 × 63 = 252` — inside a byte. A loop written against
`entry * 4 < P * 4` would compare against 256 ≡ 0 and park nothing at full
occupancy, which is precisely the failure §9 asks be verified against.

### 1.9 What the lifecycle has to become — §5

| # | Step | Today | After |
|--:|---|---|---|
| 1 | begin composition | `draw_player` calls `ms_begin` | `world_main` calls `ms_begin` |
| 2 | reset current count | `ms_begin`, together with parking all 64 | `ms_begin`, **count only** |
| 3 | compose player | `player_draw` | `player_draw`, a pure producer |
| 4 | compose NPCs | `ent_draw_all` | unchanged |
| 5 | **park vacated entries** | — (done up front, unconditionally) | **`ms_end`**, after both producers |
| 6 | finalize and update occupancy | — | `ms_end` |
| 7 | publish | `wait_frame` sets `nmi_ready` | unchanged |
| 8 | OAM DMA | NMI, if `oam_dirty` | unchanged |

`player_draw` and `ent_draw_all` become pure producers; `world_main` owns both
ends of the composition. That is the "localized relocation of composition
begin/end responsibilities" §5 authorises, and it is the smallest arrangement
in which step 5 can be correct — a park inside `draw_player` cannot know how
many entries `ent_draw_all` is about to add.

### 1.10 The state this needs

One byte: **`ms_prev`**, the number of hardware entries the previous
*completed* composition used.

| | |
|---|---|
| Semantics of **previous occupancy** | `ms_prev` — entries `0 … ms_prev-1` may hold live sprites; entries `ms_prev … 63` are **guaranteed hidden** |
| Semantics of **current occupancy** | `ms_count` — entries placed by the composition now being built |
| Semantics of a **completed composition** | both producers have returned; `ms_end` has parked `ms_count … ms_prev-1` and set `ms_prev = ms_count` |
| Initial value | **0**, which is correct because `reset_handler` fills all 256 bytes with `$FF`, so every entry is hidden and the invariant "entries ≥ `ms_prev` are hidden" holds vacuously |

§7 asks that the invariant be established *explicitly* rather than inherited,
so the implementation adds an `ms_init` that performs a full-buffer park and
zeroes `ms_prev`, called once from `world_main`. Relying on the RAM clear would
be correct today and silently wrong the day someone reorders boot.

### 1.11 What this cannot change

`ms_draw_16x16_at`, `ms_draw_16x16`, the clipping rules, the quadrant order,
the priority order (player first, so slots 0–3), `ent_draw_all`'s ordering,
`oam_dirty`, the NMI's DMA sequence, and the full-page DMA itself. **Lever 1
reduces main-thread composition work only.** The NES still transfers 256 bytes
every frame the buffer is dirty, and §10 forbids reporting otherwise.
