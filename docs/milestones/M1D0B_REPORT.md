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

---

## 2. The implementation — §5, §6, handoff item 2

Three files, one byte of state.

| File | Change |
|---|---|
| `src/world/metasprite.s` | `ms_init` added; `ms_begin` reduced to resetting the count; `ms_end` now parks and finalizes |
| `src/world/player.s` | `draw_player` becomes a pure producer — `jsr ms_begin` and the `jmp ms_end` tail call removed |
| `src/world/demo.s` | `world_main` calls `ms_init` once at startup and `ms_begin` / `ms_end` around the two producers |
| `src/world/ram_world.s` | `ms_prev`, one byte of zero page |

### 2.1 `ms_end`, the whole of it

```asm
        ldx ms_count
        cpx ms_prev
        bcs no_shrink               ; nothing was vacated
        txa                         ; byte offset = first vacated entry * 4,
        asl a                       ; hoisted out of the loop; <= 252 because
        asl a                       ; ms_count < ms_prev <= 64
        tay
        lda #OAM_Y_OFFSCREEN
park_loop:
        sta oam_buffer, y
        iny
        iny
        iny
        iny
        inx                         ; X is the ENTRY index
        cpx ms_prev                 ; bounded on entries, never on bytes
        bcc park_loop
no_shrink:
        lda ms_count
        sta ms_prev                 ; only now: the park is complete
        lda #1
        sta oam_dirty
```

### 2.2 The occupancy and initialization contract — §6, §7, handoff item 3

| Term | Meaning |
|---|---|
| **previous occupancy** | `ms_prev` — entries `0 … ms_prev-1` may hold live sprites; **entries `ms_prev … 63` are guaranteed hidden** |
| **current occupancy** | `ms_count` — hardware entries placed by the composition being built |
| **completed composition** | both producers have returned, `ms_end` has parked `ms_count … ms_prev-1`, and `ms_prev` has been set to `ms_count` |

**The invariant is established, not inherited.** `ms_init` parks all 64 entries
and zeroes `ms_prev`, called once from `world_main`. It would hold without it —
`reset_handler` fills all 256 bytes with `$FF` and the RAM clear leaves
`ms_prev` at 0 — but that is a correctness argument resting on the order of two
unrelated loops in the boot path. One-off 1,101 cycles buys independence from
it. §7 asks for exactly this.

**Paths that could invalidate it, and why none does.** The investigation
established that in the production ROM only `reset_handler`, `ppu_clear_oam`,
`ms_begin` and `ms_draw_16x16_at` write `oam_buffer`, and that
`ppu_clear_oam`'s only production caller is reset. So **no scene load, map
change, population change or rendering transition touches the buffer
independently** — there is no path that changes it behind the occupancy state's
back. A scene load changes the *population*, which changes the next
composition's count, which is precisely the case the park arithmetic handles.
`test_a_scene_change_after_a_crowded_composition` checks it anyway.

### 2.3 Publication and DMA integrity — §10, handoff item 4

| Requirement | How it is met |
|---|---|
| Cleanup before hand-off | `ms_end` is the last call in the main-loop body; `wait_frame`, which publishes, is the first call of the next iteration |
| Occupancy describes the completed composition | `ms_prev` is written after the park loop, by the only writer, at the end of a finished composition |
| NMI cannot consume a partially cleaned buffer | the handler DMAs only inside `lda nmi_ready / beq no_updates`, and `nmi_ready` is **0** throughout the body. An NMI during the park counts a miss and transfers nothing |
| A missed deadline cannot authorize incorrect cleanup | a miss means no DMA happened; the main thread finishes the composition and publishes one frame late. `ms_prev` only ever describes a completed composition, so there is no state a miss can make stale |
| The DMA sequence is intact | unchanged — `oam_dirty`, `$4014`, the ordering before `queue_flush`, all untouched |
| DMA cost not falsely reported as reduced | **the NES still transfers a full 256-byte page every dirty frame.** Lever 1 reduces main-thread composition work only, and no figure in this report claims otherwise |

---

## 3. Shrinking-population evidence — §8, handoff item 5

Every case inspects the **first completed and presented frame** after the
decrease, on **real OAM after DMA**, and requires the live entries to be
exactly the prefix `0 … ms_prev-1` — so a stale tail and a hole inside the
prefix both fail. No case resets or re-initializes the buffer between the two
compositions.

| §8 case | Occupancy | Result |
|---|---|---|
| 12 NPCs → 0 | 40 → 4 | **pass** |
| 8 NPCs → 2 | 36 → 12 | **pass** |
| 4 NPCs → 0 | 20 → 4 | **pass** |
| Multiple consecutive decreases | 40 → 36 → 28 → 20 → 12 → 4 | **pass**, each on its own first frame |
| Decreases followed by increases | 40 → 4 → 40 → 12 → 36 | **pass** |
| Constant active, decreasing visible | state 5, walking | **pass** — §4 |
| Constant visible, fewer placed quadrants | clipping at all four edges | **pass** — §4 |
| An NPC walking completely outside the viewport | 12 → 4 and back | **pass** |
| NPCs returning to the viewport | 4 → 12 | **pass** |
| Scene change after a crowded composition | state 7 then a map change | **pass** |

`EmulatedSelectiveParking` and `EmulatedSelectiveParkingClipping`, 10 tests.

---

## 4. Clipping-induced shrinks — §8, §9, handoff item 6

A composition's entry count falls **with no population change at all** when a
metasprite starts to straddle an edge: four entries when wholly visible, two
when clipped by one edge, one at a corner, none when entirely off screen.

`test_quadrants_clipped_at_every_edge_shrink_the_occupancy_safely` walks 120
frames in each of the four directions at 12 NPCs, checks the prefix invariant
on **every frame where the count falls**, and asserts that at least one such
fall happened with the active and rendered counts unchanged. Both hold.

**This is the case a population-based bound would get wrong**, which is why §6
requires hardware entries be tracked and `ms_prev` counts them.

---

## 5. Maximum occupancy and the negative controls — §9, §11, handoff items 7 and 8

### 5.1 The 64-entry boundary

Twelve NPCs plus the player is 52 of 64 entries, so full occupancy is beyond
what the benchmark can compose. `EmulatedSelectiveParkingBoundary` plants the
state and calls `ms_end` directly — **instrumented, and no result there
describes unmodified gameplay.**

| Case | Expected | Result |
|---|---|---|
| 64 → 0 | all 64 parked | **pass** |
| 64 → 1 | only entry 0 live | **pass** |
| 64 → 64 | nothing parked | **pass** |
| 4 → 64 | nothing parked | **pass** |
| 0 → 8 | nothing parked, occupancy recorded | **pass** |
| 0 → 0 | nothing live | **pass** |
| every (previous, current) pair | exactly `0 … current-1` live | **pass** |

**The boundary is the point.** 64 entries is byte offset 256 ≡ 0; a loop
bounded on `entry * 4` parks nothing at full occupancy. `ms_end` is bounded on
the entry index and the 64 → 0 case proves it.

### 5.2 The negative control — §11

`tools/break_park.py` adds one `inx` to the park loop, bounding it one entry
short. Built by `tools/isolated_build.sh` in its own detached worktree.

| §11 requirement | Observed |
|---|---|
| 1. live sprites in the entries to be vacated | 40 live entries before the shrink |
| 2. the new composition uses fewer entries | 40 → 4 |
| 3. the broken build leaves a stale live entry | **18 of them**: 18–31 and 36–39 |
| 4. the oracle detects it | **yes** — the prefix check fails, and `compare_streams.py` reports **NOT EQUIVALENT on 1,337 of 1,420 frames** |
| 5. restoring the fix passes | **yes** — 0 stale entries, and the broken worktree is separate from both the baseline and candidate artifacts |

`EmulatedSelectiveParkingNegativeControls` keeps the equivalent condition in
the suite by planting an understated occupancy, plus a control proving the
prefix oracle sees a hole as well as a tail.

**Build isolation held throughout.** The first attempt to build the control
aborted — `FATAL: patch target not found exactly once (0)` — because the
worktree is built from the committed branch and the implementation was still
uncommitted. That is the safeguard working: under the old chained-`;` script
that failure would have patched the live source.

---

## 6. Rendering equivalence — §12, handoff item 9

`compare_streams.py` compares, every frame, immediately after OAM DMA: **all
256 OAM bytes**, both physical nametables, both attribute tables, palette RAM,
the committed camera, the scroll shadows, PPUCTRL/PPUMASK, the streaming
cursors and counters, and the player's state. 1,420 frames per comparison, on a
route covering both vertical directions, both axis changes, reversals and two
clamp edges.

| Comparison | Graphics differ | Scalars differ | Result |
|---|--:|--:|---|
| **state 0**, player only | **0** | **0** | **EQUIVALENT** |
| **state 1**, +2 NPCs | **0** | **0** | **EQUIVALENT** |
| **state 5**, +12 NPCs (overloaded) | **0** | **0** | **EQUIVALENT** — deadlines 80 → **48** |
| **state 7**, +12 crowded (overloaded) | **0** | **0** | **EQUIVALENT** — deadlines 106 → **61** |
| state 8, the 8/3 fixture | — | — | **not applicable** — §6.2 |
| **negative control** | **1,337** | 0 | **NOT EQUIVALENT** |

**Full 256-byte OAM equality holds**, so §12's fallback — justifying a
difference restricted to hidden entries — is not needed. The reason is in the
investigation: `ms_begin` only ever wrote the 64 **Y** bytes, so the tile,
attribute and X bytes of an unoccupied entry were already stale in the
baseline. Selective parking changes how many Y bytes are written and nothing
else, and the Y bytes end up identical: entries below the count hold real
positions, entries at or above it hold `$FF` in both builds.

That covers every item §12 lists — entry order, live coordinates, tile
indices, attributes, the hidden status of every unused entry, and player
priority — because any difference in any of them is a difference in one of the
256 bytes.

Deadline-clean routes (states 0 and 1) are the primary evidence. The overloaded
routes are reported separately and are **also** equivalent in presentation; the
only difference is that the candidate misses 32 and 45 fewer deadlines.

### 6.1 Observation points, kept apart

OAM is read immediately after the DMA, inside the NMI — the only instant at
which the buffer and the RAM that composed it describe the same frame.
Nametables, attributes and the scroll shadows are read at the same point, by
which time `queue_flush` has not yet run for that frame — so what is compared
is the VRAM state the previous flush left plus the scroll the handler is about
to write, identically on both machines. §12 warns against assuming one
observation point serves both; here it does, because both machines are stepped
to the *same* point and the comparison is between them rather than against an
independent model. The independent-model comparison is the tile and palette
oracles' job, and they run separately.

### 6.2 The state-8 comparison, and why it is not applicable

The first run reported **"1,420 frames differing, NOT EQUIVALENT"** for state
8. That was a measurement artifact.

State 8 is 008-B's new fixture. The 008-A baseline has eight populations, so
the tool's "press SELECT until `ent_state` is 8" loop cycled it 0–7 and left it
back at **0** — the baseline then ran the player-only workload while the
candidate ran eight NPCs. Different populations, so of course every frame
differed.

`compare_streams.py` now refuses the comparison outright:

```
!! baseline: population state 8 is UNREACHABLE on this build (it settled at 0).
   Equivalence is not applicable to a population that exists on only one of
   the two builds -- compare a state both have.
```

**Equivalence for the 8/3 fixture is not a meaningful question** — there is
nothing to be equivalent to. Its correctness rests on the oracles that compare
against the world model, not against another build: the tile oracle, the
palette oracle, and the OAM prefix invariant, all of which it passes.

Recorded because a brand-new fixture diverging on *every* frame while its four
neighbours were bit-identical is the shape of a real defect, and it took
checking to establish it was not one.

---

## 7. Performance — §13, handoff items 10 and 11

### 7.1 Exclusive composition costs, before and after

Inclusive worst over ~90 samples per build, walking south, NMI-contaminated
samples discarded.

| Routine | 008-A | **008-B** | Change |
|---|--:|--:|--:|
| `player_draw` (contained the unconditional park) | **1,990** | **875** | **−1,115** |
| `ms_begin` | *(inside `player_draw`)* | **11** | — |
| `ms_end` | 11 | **26** | +15 |
| `ent_draw_all`, 2 NPCs | 1,920 | 1,918 | −2 |
| **net bookkeeping added** | — | — | **+26** |
| **net saving, steady state** | — | — | **≈1,089** |

### 7.2 `ms_end`'s cost model, measured

**26 cycles with no shrink; 34 + 21 × n when n entries are vacated.**

> **CORRECTED by Assignment 008-C §13.** This section first gave a single
> `26 + 21n`. That fitted the no-shrink case and was **8 cycles low on every
> shrink** — the `txa / asl / asl / tay` that computes the first byte offset
> runs only on the shrink path, so the intercept differs between the two
> branches. The architect caught it against the raw table below, every row of
> which the corrected model reproduces exactly.

Measured directly at every magnitude:

| previous | current | parked | cycles | vs the old 1,101 |
|--:|--:|--:|--:|--:|
| 4 | 4 | 0 | **26** | −1,075 |
| 52 | 52 | 0 | **26** | −1,075 |
| 12 | 4 | 8 | 202 | −899 |
| 20 | 4 | 16 | 370 | −731 |
| 40 | 4 | 36 | 790 | −311 |
| **52 → 4** (the largest a reachable workload produces) | | **48** | **1,042** | **−59** |
| *crossover* | | *51* | *1,105* | *+4* |
| 64 | 4 | 60 | 1,294 | **+193** |
| **64 → 0** (the theoretical worst) | | **64** | **1,378** | **+277** |

**Best saving 1,075 cycles; typical 1,075; worst −277.**

### 7.3 The tradeoff, disclosed — §18

**The selective park costs more than the unconditional one when it vacates 51
or more entries** — `34 + 21 × 51 = 1,105` against 1,101.

An earlier edition said "more than 51", which put the crossover one entry too
high; it followed from the wrong intercept above.

The largest shrink any reachable workload produces is **52 → 4**, which costs
1,042 and is still 59 cycles cheaper. Reaching the regression needs a
**16-metasprite composition collapsing in a single frame**, and the benchmark's
maximum composition is 13 metasprites (player + 12 NPCs = 52 entries). **So
within every workload the engine can currently build, the selective park is
never worse than the park it replaced**, and a 277-cycle worst case on an
unreachable frame is the price of 1,075 on every reachable one.

It is recorded rather than dismissed because a production game with 16
metasprites on screen could reach it, and whoever raises `ENT_MAX` past 15
should know the crossover exists.

### 7.4 Complete-frame CPU capacity — handoff item 11

Authoritative accounting: every cycle charged, buckets summing to the measured
frame, `unacc` = 0 throughout.

| Population | 008-A worst idle | **008-B worst idle** | Gain | Overruns 008-A → 008-B |
|---|--:|--:|--:|---|
| player only | 8,025 | **9,100** | **+1,075** | 0 → 0 |
| +2 NPCs | 5,812 | **6,856** | **+1,044** | 0 → 0 |
| +4 NPCs | 3,673 | **4,695** | **+1,022** | 0 → 0 |
| +6 NPCs | 1,255 | **2,266** | **+1,011** | 0 → 0 |
| **+8 NPCs** | — | **57** | — | **8 → 0** |
| +12 NPCs | — | — | — | 29 → 21 |
| +8 crowded | — | **236** | — | **14 → 0** |
| +12 crowded | — | — | — | 30 → 28 |
| **8 active / 3 rendered** | *not measurable* | **3,659** | — | **— → 0** |

**Eight NPCs and eight crowded became deadline-clean.** Twelve still overruns
in both builds.

### 7.5 RAM — §16, handoff item 14

**Linked and measured**, from each build's `ld65` map:

| | 008-A | **008-B** | Δ |
|---|--:|--:|--:|
| Zero page | 157 | **158** | **+1** |
| Working memory | 569 | **569** | 0 |
| Committed | 1,494 | **1,495** of 2,048 | +1 |
| **Free** | 554 | **553** | −1 |

One byte: `ms_prev`. §16 asks that per-sprite metadata be avoided where a
smaller representation suffices — the contiguous-prefix property means a single
count describes the occupancy exactly, so one byte is sufficient and 64 would
be waste.

**Computed, not linked** — the eight-slot production proposal with Levers 0
and 1: zero page 157, working 525, committed 1,450, **598 free**. It drops
`ent_state` (1 byte) and four slots × 11 arrays (44 bytes). **No eight-slot
build has been linked.**

Stack: deepest **$01F3**, 12 bytes of 256, **margin 244** — one level shallower
than 008-A's 14, because `ms_begin`/`ms_end` are now called from `world_main`
rather than nested inside `draw_player`.

---

## 8. Entity capacity requalification — §15, handoff items 12 and 13

### 8.1 The seven capacities

Reservation **retained in full**. Marginal cost per visible entity unchanged at
**1,236** (288 update + 948 draw) — Lever 1 changes the fixed per-frame cost,
not the per-entity cost.

| # | Capacity | 008-A | **008-B** | Basis |
|--:|---|--:|--:|---|
| 1 | raw calculated CPU | 6 | **7** | 9,100 ÷ 1,236 |
| 2 | **raw measured clean** | **6** | **8** | zero overruns at +8 |
| 3 | **retaining the 4,500 reservation** | **2** | **4** | 4,695 at +4 leaves **195** |
| 4 | **retaining it, mixed visible/offscreen** | 0 calculated | **see §8.2** | **measured** |
| 5 | native OAM | 15 metasprites | 15 | 60 of 64 entries plus the player's 4 |
| 6 | **native scanline** | **4 metasprites total, player included** | 4 | 8 sprite units ÷ 2 per 16×16 |
| 7 | entity table | 8 provisional | 8 | RAM-bound; 598 bytes free |

**Capacity 3 is the production figure and it is 4 — but with only 195 cycles of
margin.** Three NPCs clears the reservation by about 2,400. A 195-cycle margin
is inside the route-to-route variation already seen in this project (the two
independent measurements of the two-NPC worst frame differed by 168 cycles), so
**the figure to build on is 3 and the measured ceiling is 4.**

### 8.2 Eight active / three rendered — now MEASURED

§15 authorised a benchmark-only fixture, and benchmark state 8 is it: three
NPCs near the spawn on three different metatile rows, five pacing at a 13–15
metatile radius. All eight are active and simulated every frame; **nothing
deactivates the distant ones** and no visibility management is implemented —
the ordinary visibility test simply excludes them from rendering.

Confirmed by both mechanisms:

| | Python | authentic Mesen |
|---|---|---|
| active / visible / rendered | 8 / 3 / 3 | **8 / 3 / 3** |
| OAM entries | 16 of 64 | **16 of 64** |
| peak sprites per scanline | 4 | **4, 0 lines over the limit, 0 dropped** |
| missed deadlines | 0 | **0** |

| | Cycles |
|---|--:|
| **Worst complete-frame idle, measured** | **3,659** |
| The 4,500-cycle reservation | 4,500 |
| **DEFICIT** | **−841** |

**The 8/3 target still does not fit, but the deficit is now 841 measured
cycles rather than 2,561 calculated.** Lever 1 closed **1,720** of it — twice
its 850 projection, because the 008-A figure was calculated against a model
and this one is measured against the real configuration.

Zero overruns at 8/3, so the workload is deadline-clean; it is the
*reservation* it fails, not the frame.

### 8.3 Sustained two-NPC qualification — §17, handoff item 17

36,232 frames of concurrent streaming at the qualified population.

| | 008-A | **008-B** |
|---|--:|--:|
| Missed deadlines | 0 | **0** |
| Refused VRAM operations | 0 | **0** |
| Refused metasprites | 0 | **0** |
| Queue high-water mark | 59 of 84 | **59 of 84** |
| **Reservation violations** | **0** | **0** |
| Frames with both NPCs rendered | 22,675 (62.6%) | **22,675 (62.6%)** |
| Row crossings with both rendered | 1,890 | **1,890** |
| Column crossings with both rendered | 280 | **280** |
| **Min idle, ROW crossing + both rendered** | 5,980 (+1,480) | **7,030 (+2,530)** |
| Min idle, column crossing + both rendered | 7,605 | **8,647** |
| Palette errors away from the accepted seam | 0 | **0** |

**+1,050 cycles on the binding class** — the row crossing carrying the full
render load — and the margin over the reservation nearly doubles.

Monitoring classes unchanged and kept distinct: EXHAUSTIVE over all 36,232
frames for the ROM counters, render load and crossing classification; 1,200
frames measured instruction-level in thirty 40-frame bursts; SAMPLED oracles at
30 points; END-OF-RUN aggregates. **No exhaustive reservation coverage is
claimed from the sampled measurements** — §17 forbids it and §7.2 of
`M1D0A_REPORT.md` states the limit.

---

## 9. Measurement-tool corrections — §14

| Gap | Fix |
|---|---|
| `measure_frame` could return a sample whose instruction limit was exhausted before the next NMI | it now sets `complete` only on reaching the next NMI entry, and `worst_frame` counts such a sample as **incomplete** and discards it. A partial frame's buckets do not sum to a frame length, so accepting one understates work and overstates idle |
| Per-condition counts were attached to the JSON only when **no** valid sample was found | every condition now records `overruns`, `incomplete`, `frames_seen` and `valid_sample` regardless. A condition that overran on some frames and was clean on others was losing the overrun count — which is exactly what disqualifies a capacity claim |
| `wait_frame`'s fixed entry/return counted as reclaimable idle | `WAIT_FIXED_CYCLES = 17` documented and deducted: 2+3+3 of preamble, 3 of the final comparison, 6 of `rts`, measured from `src/runtime/frame.s`. "Idle" now means genuinely reclaimable spin |

`HostFrameBudgetTool` covers the rejection logic, including a grep that fails
if headroom is ever again derived by subtracting from the nominal frame. The
spare-loop counter remains **advisory and asserts nothing**.


---

## 10. Regression suite — the exact result

### 10.1 The qualification gate

```
Ran 480 tests in 2332.310s

OK
```

| | |
|---|--:|
| Tests run | **480** |
| Failures / errors / **skipped** | **0 / 0 / 0** |
| Wall clock | 38 min 52 s |
| Exit status | **0** |

Both 36,230-frame stability runs are inside that figure: the player-only one
unchanged and mandatory, and the NPC-inclusive one of §8.3.

### 10.2 The first gate run, and the two stale assertions it caught

```
Ran 480 tests in 2320.662s

FAILED (failures=2)
```

Neither was a ROM defect; both were my own test-side staleness.

**The pinned boundary moved for the second time.**
`test_a_population_beyond_the_qualified_one_is_known_to_overrun` pinned four
entities at M1-D.0; Lever 0 made four deadline-clean and it failed, so the pin
moved to eight; **Lever 1 has made eight clean too**, so it failed again and
the pin is now twelve. Its positive counterpart now covers four, six and eight.
**Twice now it has been the only check in the suite that objected to a capacity
claim going stale** — nothing else cares where the boundary is.

**A hardcoded copy of a ROM constant went stale.** Adding the 8/3 fixture made
the ROM nine populations, so `test_the_cycle_returns_to_the_control_state`
pressed SELECT eight times expecting to wrap to state 0 and landed on state 8.
The test was right and the constant was wrong. It now **parses**
`ENT_BENCH_STATES` from `world.inc` and `ent_bench_counts` from `entity.s` and
asserts the two agree. **This was the third false failure in this project
caused by a hardcoded duplicate of a ROM value**, so the fix is the parse, not
a new number.

### 10.3 Run tiers — and the 39 minutes that were being wasted

Two tests of 480 — the two 36,230-frame stability runs — are **25 of the
gate's 39 minutes**. The full gate was run five times during 008-A and 008-B,
four of them as iteration loops that ended in a stale assertion unrelated to
streaming stability.

| Target | Contents | Measured |
|---|---|--:|
| **`make test-quick`** | everything except the two stability runs | **1,019 s — 17 min** |
| `make test` | the qualification gate | 2,332 s — 39 min |

The quick run **reports its skips** with a reason naming the gate, so it cannot
be mistaken for one. `HostRunTiers` makes that structural rather than
remembered: it checks the guard is inert on the gate path, that **exactly two**
tests sit behind it, and that the `test` target does not set `JRPG_QUICK`.

**And the tier's own test failed the first quick run it was written to
protect** — it asserted `JRPG_QUICK` was unset, which is false by construction
under `make test-quick`. It now skips on the quick path, where there is nothing
for it to check. Recorded because it is the same class of error as the two
above: an assertion about the environment that was true when written and false
in the configuration it was meant to guard.

### 10.4 Test inventory

| | Tests |
|---|--:|
| 008-A baseline (`522ec8f`) | 461 |
| `EmulatedSelectiveParking` | +8 |
| `EmulatedSelectiveParkingClipping` | +2 |
| `EmulatedSelectiveParkingBoundary` | +7 |
| `EmulatedSelectiveParkingNegativeControls` | +2 |
| `test_four_six_and_eight_entities_are_now_deadline_clean` (renamed, +1 state) | — |
| `HostRunTiers` | +3 |
| **total** | **483** |

The gate figure of 480 predates `HostRunTiers`; the three tier tests were added
after it and are verified on both paths.

---

## 11. Baseline evidence corrections — Assignment 008-C §13

Four bounded corrections to this report, made before 008-C's candidate was
evaluated. **Lever 1 itself was not reopened** and no runtime behaviour
changed; one source comment and three figures did.

### 11.1 The `ms_end` cost model was wrong on every shrink

| entries parked | measured | this report's first model, `26 + 21n` | corrected, `34 + 21n` |
|--:|--:|--:|--:|
| 0 | 26 | 26 | 26 (no-shrink path) |
| 8 | 202 | 194 ✗ | **202** ✓ |
| 16 | 370 | 362 ✗ | **370** ✓ |
| 36 | 790 | 782 ✗ | **790** ✓ |
| 48 | 1,042 | 1,034 ✗ | **1,042** ✓ |
| 64 | 1,378 | 1,370 ✗ | **1,378** ✓ |

**No shrink: 26 cycles. A shrink of n: 34 + 21n.** The 8-cycle difference is
the `txa / asl / asl / tay` that computes the first byte offset, which runs
only on the shrink path — so the two branches have different intercepts and a
single affine model cannot describe both.

I fitted the intercept on the no-shrink case and applied it to the shrink
case. It was 8 cycles low on **every** shrink measurement in my own table,
and the table was printed immediately below the model.

**The crossover moves with it.** `34 + 21 × 51 = 1,105` against the
unconditional park's 1,101, so the selective park costs more at **51 or more**
entries vacated — not "more than 51". The largest reachable shrink is 48
entries at 1,042, so the conclusion is unchanged.

### 11.2 `ms_end`'s clobber list omitted Y

It read `Clobbers A, X.` The park loop carries the byte offset in **Y**.
Corrected in the source. No caller was affected — `world_main` holds nothing
in Y across the call — but a clobber list that is wrong is worse than none.

### 11.3 The mixed-population samples, with their exact populations

§13 asks which workload actually produced the 8/3 capacity figure. Every frame
of a 440-frame route measured instruction-level, on the accepted 008-B ROM:

| | |
|---|--:|
| Valid frames | **440** (0 incomplete, 0 overruns) |
| Samples at (active 8, visible 3, rendered 3) | **424** |
| Samples at (8, 2, 2) | 16 |
| Samples with **more** than 3 rendered | **none** |
| Row crossings, 28 of them with exactly 3 rendered | 28 |
| Column crossings, 28 with exactly 3 rendered | 29 |

| Class | Min reclaimable idle | Margin on 4,500 |
|---|--:|--:|
| **ROW crossing + exactly 3 rendered** | **3,633** | **−867** |
| COLUMN crossing + exactly 3 rendered | 4,991 | +491 |
| exactly 3 rendered, any frame | 3,633 | −867 |
| **fewer** than 3 rendered (16 frames) | 5,957 | +1,457 |
| frames below the reservation | **11 of 440** | — |

**The capacity figure is not being flattered by NPCs drifting out of view** —
§16's concern. The 16 frames with fewer rendered are the *most* idle in the
sample, and there is no frame with more than three rendered.

**The authoritative 008-B deficit at 8/3 is 867 cycles**, on the row-crossing
class with exactly three rendered. The 841 reported in `M1D0B_HANDOFF.md`
came from `frame_budget.py`'s condition sweep on a different route and without
the `WAIT_FIXED_CYCLES` deduction; **cite 867.**

### 11.4 The concurrent shrink: not reachable, and why

§13 asks that a large occupancy decrease be aligned with an expensive
streaming frame. **It cannot be, through the controller**, and the reason is
structural rather than a limitation of the route:

> Changing the population requires pressing SELECT. Pressing SELECT requires
> releasing the D-pad. While the D-pad is released the camera does not move,
> so no tile line is streamed. **A population-driven occupancy decrease and a
> crossing frame are mutually exclusive by construction.**

Measured over 1,274 instruction-level frames oscillating between two
deadline-clean populations (state 6, 32 entries ↔ state 1, 12 entries), twenty
times, walking vertically throughout:

| | |
|---|---|
| Shrink frames captured | **37** |
| Largest shrink | **24 entries** (32 → 8) — on a **non-crossing** frame, idle 19,735 |
| Shrinks that coincided with a crossing | **9**, all **clipping-induced, 1–4 entries** |
| Worst of those | 2 entries on a row crossing at state 6, idle **17** cycles |
| Missed deadlines / VRAM refusals / metasprites refused | 6 / **0** / **0** |

So the **controller-reachable** answer is: a shrink on a crossing frame is
always small, because the only shrinks that can happen while the camera moves
are clipping-induced.

**The bound for a large shrink is calculated from two measured quantities**,
and labelled as such: a shrink of n costs `8 + 21n` cycles more than the
no-shrink path, and the state-8 worst row crossing leaves 3,633 reclaimable
cycles. So

| vacated | extra cycles | idle left | margin |
|--:|--:|--:|--:|
| 4 | 92 | 3,541 | −959 |
| 16 | 344 | 3,289 | −1,211 |
| 24 | 512 | 3,121 | −1,379 |
| **48** (the largest reachable) | **1,016** | **2,617** | **−1,883** |

**An instrumented attempt to measure this directly was discarded**, because it
inflated the occupancy and then called `measure_frame`, which advances to the
*next* NMI — so it measured the frame after the park rather than the one
containing it, and returned ~20,000-cycle idle figures that were plainly
stationary-camera frames. Recorded rather than quietly dropped: a measurement
that disagrees with its own premise by a factor of five is worth saying out
loud.
