# M2-E handoff

**What M2-E inherits, and what it must not assume.** Assignment 020-G §6.

**M2-E is not authorised.** This is a technical handoff written at M2-D's
closure, not a licence to begin.

---

## 1. RAM ownership — the binding constraint

| | bytes |
|---|--:|
| internal RAM | 2,048 |
| committed | 1,620 |
| **unallocated** | **428 (20.9%)** |

### The reservation, and why 428 is not the budget

| | bytes |
|---|--:|
| M1-D.0 protected reservation | 512 |
| **drawn so far** | **97** of the **124** authorised |
| remaining reservation | **415** |
| **unreserved surplus** | **13 — A FLOOR, NOT A POOL** |
| **headroom under the 124-byte ceiling** | **27** |

> **27 BYTES IS WHAT M2-E ACTUALLY HAS WITHOUT A NEW AUTHORISATION.** The
> surplus is 13 bytes at the baseline *and* at the maximum authorised
> allocation, so **every byte above it is a reservation draw**, and the draw
> is capped at 124 until an architect raises it. `resource_report.py` asserts
> both halves: the draw must stay inside its authorisation **and** the surplus
> must not be touched at all. A flat `free >= 512` would report an authorised
> allocation as VIOLATED, and a reader who sees that once stops believing the
> line.

### Who owns what today

| owner | bytes | note |
|---|--:|---|
| the streamer | 399 | of which **352 is attribute machinery** — `attr_shadow` 128, `attr_mirror` 128, `attr_buf` 64, `attr_stage` 16, `attr_stage_part` 16 |
| row buffers | 64 | |
| camera | 18 | |
| scene scratch | 16 | |
| loaded-map cache | 14 | |
| transitions | 11 | |
| renderer scratch | 7 | |
| arrival state | 4 | |
| **party state** | **81** | persistent; survives scene changes |
| **battle scene state** | **16** | `bt_phase` … `bt_ehit`, contiguous, `.assert`ed |
| text renderer | 18 | |
| far call | 4 | |

**Adding one new PER-ENTITY byte costs EIGHT** — one per `ENT_MAX` slot — and a
ninth slot costs twelve. Do not raise `ENT_MAX` without redoing that
arithmetic.

**`$0800-$1FFF` is 6,144 bytes of MIRRORED ADDRESS SPACE, not memory.** There
is nothing to recover there.

**The stack page is not free memory.** Measured at **12 bytes** across four
pre-banking workloads and **19** with banked execution; M2-A budgets 15 per
nesting level. 244 bytes are never touched and assignment 017 §1 **decided
against reusing any of them** — 6502 stack overflow wraps within the page and
silently overwrites the oldest return address with no fault.

---

## 2. Overlay candidates — the arithmetic, not a plan

**533 bytes of internal RAM hold exploration working memory that means nothing
during a battle**, and that is more than the 428 free. A scene overlay would
roughly double what a battle can work with.

| candidate | bytes | why it is a candidate |
|---|--:|---|
| **attribute machinery** | **352** | the largest single block. `attr_shadow`, `attr_mirror`, `attr_buf`, `attr_stage`, `attr_stage_part` exist to stream background palettes while scrolling, and **a battle does not scroll** |
| row buffers | 64 | streaming only |
| camera | 18 | the battle has no camera |
| scene scratch | 16 | |
| loaded-map cache | 14 | **CAUTION: the return path reads it** |
| transitions | 11 | **CAUTION: `trans_sup_*` is armed by the return** |
| renderer scratch | 7 | |

### Three things an overlay must answer before it is designed

1. **What reconstructs the exploration state on return?** M2-D's return costs
   **zero RAM** precisely because it reloads the map and re-instantiates every
   NPC through the existing arrival path. An overlay that clobbers the
   streamer's state inherits that reload — which is already paid for — but an
   overlay that clobbers `entry_*`, `trans_sup_*` or the loaded-map cache
   breaks the return itself.
2. **Where does the boundary live?** `ram_world.s` is the only place the
   production ROM reserves RAM (invariant 1). An overlay is two names for one
   address range, which that invariant was written to forbid; it needs an
   explicit architectural exception, not a second `.res`.
3. **What proves it?** A memory-isolation oracle over `$0000-$07FF` **must
   exclude `$0100-$01FF`** — the stack page is scratch by definition, and
   including it reported a *refused* `party_put` as writing five bytes that
   were the test's own call mechanism.

**No overlay is authorised**, and assignment 020 §10 excluded it from M2-D
explicitly.

---

## 3. Exploration-state preservation — what already works

**The battle return costs ZERO new RAM, and that is load-bearing.**
`battle_restore` copies the live player position into the **existing** `entry_*`
record, so `player_init` places the player, `camera_init` **derives** the
camera and `player_init` **arms** `trans_sup_*`. Nothing is stored for the
purpose.

The cost: the returning `load_scene` reloads the map and re-instantiates every
NPC at its authored tile. **An NPC's position is not preserved across a
battle, and that is the arrival path working** — documented, asserted by a
test, and **not** to be "fixed" by storing per-NPC state.

### The defect class that lives here

> **A scene load installs palettes through `fade_colour`, so the brightness
> state at the moment of the load decides what is installed — and clearing
> `fade_level` afterwards does not rewrite the PPU.** This shipped a black
> screen past a passing qualification. If a scene load takes the no-fade path,
> **the brightness must already be full** when the palettes are installed.

And: **`ppu_mask != 0` is not an oracle for "the screen shows something".**
A visual claim needs a visual oracle — distinct colours in the frame, the PPU
palette compared byte-for-byte against a reference, and agreement with a frame
captured before the transition.

---

## 4. Scene transitions — the contract M2-E inherits

| | |
|---|---|
| **one far call per frame, at the scene level** | never nested. Nesting is **designed safe and NOT qualified**; no nested call has ever executed |
| cost | **149 cycles** per caller, and the 4,644-cycle measured idle holds a 4,500-cycle reservation — leaving **144 unreserved**, so one far call per frame **already exceeds it** and must be charged to the reservation |
| **not safe from inside the streamer** | `column_metatile`, `row_metatile`, `world_palette_at` and `player_terrain_at` read the tileset through window A |
| the NMI | **window-agnostic and must stay so.** No switchable-bank code may be called from it and it must not read through a PRG window — an audio driver reading sequence data through window A would break the convention for everything |
| OAM | `load_scene` **must flush OAM before unblanking** (`OAM_DMA_NOW`), or a one-frame flash of the previous scene's sprites returns |
| the fade | the approved ramp `1,1,1,1,2,2,2,2,3,3,4,4` is **locked**; `fade_seq` is exported and must not be copied. **`fade_apply` reads the loaded MAP's palettes**, so any non-exploration scene needs its own `*_fade_apply` walking that same table |

---

## 5. Remaining resource budgets

### PRG

| | bytes |
|---|--:|
| `BANK04` — the battle scene | **6,020 of 8,192**, **2,172 free** |
| bank 62 (`WORLD` + `WORLDRO`) | 6,869 used |
| bank 63 (`WORLD2` + `WORLDRO2`) | 2,675 used |
| fixed-bank free space | **fragmented**: one run of ~1,507 in bank 62, and ~4,953 plus a smaller run in bank 63 |
| switchable banks 5–61 | **~456 KiB unused**, reachable only through the far-call convention |

**Fragmentation is the constraint, not the total.** A routine that must live in
a fixed bank competes for a contiguous run.

### CHR — 256 KiB

**Simultaneously mapped capacity binds, not the total.** One 2 KiB background
window is 128 tiles.

| | |
|---|--:|
| background banks in use | **3** — units 14–15, 20–21, 22–23 |
| fullest | **122 of 128 (95.3%)** |
| battle sprites | units 16–19, the whole 4 KiB sprite pattern table |
| R1's window | the production font at tiles 128–190, the **highlight set at 191–253**, **2 tiles spare** |
| unallocated | units 24–255 |

`BT_BANK_RESERVE` holds six tiles back when packing a second scene into a
bank, because first-fit once filled a window to exactly 128 of 128.

### Vertical blank — the sharpest limit

| | |
|---|--:|
| **minimum remaining vblank at the water bank write** | **109 cycles of 2,276** |
| writes outside vblank | **0** |

**That is a measured sampled minimum, not an allowance, and it is a cliff.**
An audio driver is the obvious next claimant and has about 109 cycles before
the R0 write leaves vblank. **Re-measure it after any change that moves bank
62 or 63 code** — it moved 111 → 109 at M2-D on one workload of four, from code
relocation changing page-crossing penalties on indexed reads.

### The frame

**The main thread's frame is the binding constraint, not the vertical blank.**
The worst row-streaming frame already uses about 87% of the measured idle
slack. **Simultaneous production text rendering and world streaming is NOT
authorised** until that combined workload is measured with complete-frame
accounting — what is missing is a measurement, not an optimisation.

---

## 6. Three things that will bite

1. **A set-only flag is invisible to every test that reads the variable.**
   `BT_F_CURSOR` was defined, set on every move and consumed by nothing; the
   menu navigated correctly and drew nothing, and `bt_cmd` was always right.
   A test for a visible indicator must read the **nametable** or the frame.
2. **Two queued text writes in one frame exceed the 84-byte budget**, and
   `stream_queue_bytes` refuses a command **whole** — so one simply does not
   appear. The battle scene writes at most one per frame and defers the rest
   through spare bits of `bt_flags`.
3. **Regenerating assets is a build.** `make world-assets` rewrites the
   generated tables and `make world` links them; running a suite after only the
   first compares new tables against an old ROM, and the symptom is arithmetic
   that cannot be wrong.
