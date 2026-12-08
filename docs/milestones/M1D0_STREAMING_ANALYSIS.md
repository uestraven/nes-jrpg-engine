# The 21,952-cycle row crossing — decomposition, levers and scheduling risk

**Purpose.** Assignment 008's *Preliminary Architecture Response* items 4, 5, 9
and 10: absolute cycle measurements for every major contributor to the worst
frame, all proposed optimization levers with their benefits, the scheduling
risks of distributing row preparation, and which parts of row processing can
safely happen before a tile row becomes visible.

**Nothing in the accepted production streaming implementation was modified.**
The response forbids it during this qualification, and no file under
`src/world/` changed to produce this document. `tools/profile_stream_row.py`
measures the shipped code and writes nothing.

**Status of every figure:** the decomposition in §1 is **measured**. The lever
benefits in §3 are **calculated from those measurements** and are not
qualification claims — none is implemented. §4 and §5 are **analysis**, and
where a risk is unquantified this page says so.

> **AUTHORISATION, as revised.** Assignment 008's *Revised Architecture
> Response* accepts this decomposition and sets the priority: hoist the
> loop-invariant coordinate calculations first, then evaluate selective OAM
> parking, then entity world-pixel positioning. **Distributed row preparation
> is DEFERRED and no multi-frame streaming redesign is authorised.** §4 and §5
> are therefore kept as the record of why it is the last resort rather than as
> a plan — they are the analysis that justified deferring it, and they should
> be read again only if levers 0 to 2 prove insufficient.
>
> The subsequent assignment begins with **lever 0 alone**, and its actual cycle
> saving, memory cost, rendering correctness and concurrent entity capacity are
> to be measured before anything further is authorised.

---

## 1. Where the 21,952 cycles go — item 5

Exclusive cycle time, charged to the innermost routine on the call stack, so the
parts sum to the whole. Worst of four clean invocations; invocations that took
an NMI are discarded rather than averaged in.

**`stream_row`, walking south — 21,952 cycles, 73.7% of a 29,781-cycle frame.**
Walking north measures identically to the cycle.

| Group | Routine | Cycles | % of the crossing | % of a frame |
|---|---|--:|--:|--:|
| **Attribute processing** | | **6,394** | **29.1%** | 21.5% |
| | `stream_row_attrs` | 4,330 | 19.7% | 14.5% |
| | `attr_shift` | 1,088 | 5.0% | 3.7% |
| | `attr_index` | 976 | 4.4% | 3.3% |
| **Row preparation** (world → row buffer) | | **6,288** | **28.6%** | 21.1% |
| | `world_tile_at` | 4,336 | 19.8% | 14.6% |
| | `world_palette_at` | 1,952 | 8.9% | 6.6% |
| **Coordinate arithmetic** | | **4,723** | **21.5%** | 15.9% |
| | `cam_tile_row` | 2,400 | 10.9% | 8.1% |
| | `cam_tile_col` | 2,304 | 10.5% | 7.7% |
| | `vrow_reduce` | 19 | 0.1% | — |
| **`stream_row`'s own loop and control flow** | | **3,423** | **15.6%** | 11.5% |
| **Queue construction** | | **1,124** | **5.1%** | 3.8% |
| | `stream_queue_bytes` | 1,002 | 4.6% | 3.4% |
| | `stream_tile_addr` | 122 | 0.6% | 0.4% |
| | **TOTAL** | **21,952** | **100.0%** | **73.7%** |

**Queue construction is 5% of the problem.** The expensive part of a row
crossing is not writing the queue — it is working out *what* to write: 32 world
tile lookups, 32 palette lookups, and the coordinate arithmetic feeding them.

### 1a. The column path, for contrast — 15,381 cycles

| Group | Cycles | % of the crossing |
|---|--:|--:|
| Attribute processing | **5,575** | 36.2% |
| `stream_column`'s own loop | 4,856 | 31.6% |
| Column preparation (`column_metatile`) | 3,586 | 23.3% |
| Queue construction | 1,060 | 6.9% |
| Coordinate arithmetic | **304** | **2.0%** |
| **TOTAL** | **15,381** | 100.0% |

**The contrast in the last row is the finding of §2.** The column path spends
304 cycles on coordinate arithmetic; the row path spends 4,723 for the same
kind of work.

---

## 2. A fourth lever, found by this decomposition — the loop-invariant hoist

**`stream_row` calls `cam_tile_col` and `cam_tile_row` inside its 32-iteration
staging loop, and neither depends on the loop variable.**

From `src/world/stream.s`, the staging loop body calls `cam_tile_col` (which
derives `c0` from `cam_x`) and `cam_tile_row` (which derives `r0` from `cam_y`),
then does its own arithmetic on the results using `str_i`. `cam_x` and `cam_y`
do not change during the call. So the same two values are recomputed **64 times
per crossing** — 32 of each — at a measured cost of **4,723 cycles**, which is
**21.5% of the worst frame and 15.9% of the whole frame.**

| | Cycles |
|---|--:|
| Measured cost today | 4,723 |
| Two calls instead of sixty-four, at the measured per-call cost | ~148 |
| **Calculated saving** | **~4,575** |

**Why this matters more than its size.** It requires **no frame splitting, no
new buffer, no scheduling change and no new state**. It does not alter what is
written to VRAM, in what order, or in which frame — the staged bytes and the
queue commands are identical. It is the only lever of the four with no
scheduling risk at all, and its correctness argument is a single sentence: the
two values are loop-invariant.

**It is not implemented.** The response forbids modifying the accepted
streaming implementation during this qualification, and this is that
implementation. It is offered as the first candidate for the subsequent bounded
assignment, ahead of the frame-splitting work, because it is strictly cheaper
and strictly safer.

**What it does not do:** 21,952 − 4,575 = **17,377 cycles**, still 58% of a
frame. The worst frame would fall from 25,102 to about 20,530, and the headroom
would roughly double from 4,679 to about 9,250 — enough for **7** rendered
entities rather than 3. It reduces the bottleneck; it does not remove it.

---

## 3. All four levers — item 4

> **SUPERSEDED TWICE OVER — read `M1D0A_REPORT.md` §3 instead.**
>
> 1. **The arithmetic was wrong.** 288 + 948 = **1,236**, not 1,222. Every
>    capacity derived by dividing a headroom figure by 1,222 is about 1% high.
> 2. **The headroom figure itself was wrong, and by much more.** It came from
>    summing selected main-thread routines and subtracting from the nominal
>    frame, which excluded the NMI handler, interrupt entry and return, OAM
>    DMA, queue consumption, input polling, the audio tick and the main loop's
>    own control flow. Complete-frame accounting measures the baseline's worst
>    headroom as **2,921 cycles, not 4,679** — the NMI side alone is
>    1,275-1,909 cycles every frame.
>
> The tables below are kept because they are what was submitted and because
> the correction is the point. **Do not cite a capacity from them.**

Baseline: worst frame **25,102** cycles, headroom **4,679**, cost per visible
entity **1,222**. Capacity figures are `headroom ÷ 1,222`, floored.

| # | Lever | What changes | Benefit | Class | Capacity after | Scheduling risk |
|--:|---|---|--:|---|--:|---|
| **0** | **Hoist the loop-invariant camera lookups out of `stream_row`'s staging loop** | 64 redundant calls become 2 | **~4,575 cy/frame** | calculated from a measured 4,723 | 3 → **7** | **none** — §2 |
| **1** | **Selective OAM parking** — `ms_begin` parks all 64 entries every frame; park only the delta against last frame's count | fixed per-frame cost | **~850 cy/frame** | calculated from a measured 1,101 | 7 → **8** | none; but it touches a path M1-C qualified, so it needs its own regression |
| **2** | **Store entity world-pixel position** instead of metatile + subtile offset | removes two 16-bit shift loops per entity from `ent_screen_pos` | **~120 cy/entity** | calculated | 8 → **9** | none; +2 bytes per entity |
| **3** | **Distribute row preparation across frames** — **DEFERRED, NOT AUTHORISED** | the staging loop moves off the crossing frame | **~10,900 cy** on the crossing frame | calculated from measured components | 9 → **~18** | **substantial** — §4. Deferred by the revised response precisely because of it |

Levers 0, 1 and 2 are **independent and additive**: 4,575 + 850 = 5,425 cycles
of fixed saving plus 120 per entity. Taken together, without touching the frame
schedule at all:

| | Worst frame | Headroom | Cost/entity | Rendered capacity |
|---|--:|--:|--:|--:|
| today | 25,102 | 4,679 | 1,222 | **3** (2 measured clean) |
| + lever 0 | 20,527 | 9,254 | 1,222 | **7** |
| + levers 0, 1 | 20,527 | 10,104 | 1,222 | **8** |
| + levers 0, 1, 2 | 20,527 | 10,104 | 1,102 | **9** |
| + lever 3 as well — *deferred, for reference only* | ~9,500 | ~20,300 | 1,102 | *~18* |

**Nine rendered entities is reachable without redistributing any work across
frames.** That is the practical conclusion of this decomposition, and it was not
visible before the row crossing was broken down: the preliminary report
recommended lever 3 as the one that mattered, on the strength of its size alone.
Lever 0 delivers a third of lever 3's benefit for none of its risk.

**None of these figures is a qualification claim.** Each is arithmetic on
measured components, and the arithmetic assumes the saving is realised in full
and nothing else changes. Only a measurement after implementation can confirm
any of them.

---

## 4. The scheduling risks of distributing row preparation — item 9

Lever 3 moves the staging loop off the crossing frame. At 1 px/frame there are
**eight frames between row crossings**, so the arithmetic is comfortable: about
1,800 cycles per frame to spread 14,400. The risks are not arithmetic.

### 4.1 A direction reversal invalidates prepared work — the primary risk

Preparation must commit to a *direction*: walking south stages world row
`r0 + 30`, walking north stages `r0`. The player may reverse on any frame, and
at 1 px/frame a reversal one frame before a crossing leaves the prepared buffer
describing the wrong row.

Three responses, none free:

| Response | Cost | Consequence |
|---|---|---|
| Fall back to full preparation in the crossing frame | 0 bytes | the 21,952-cycle frame still exists, just more rarely. **The worst case is unchanged** — and a budget is a statement about the worst case |
| Prepare **both** candidate rows | **+32 bytes** of RAM and double the preparation work (~3,600 cy/frame) | the worst case is genuinely removed; the per-frame cost roughly doubles but stays well inside a non-crossing frame |
| Detect reversal and re-prepare over the remaining frames | 0 bytes | works only if the reversal is early; a late reversal degenerates to the first response |

**The second is the only one that removes the worst case**, which is the point
of the exercise. 32 bytes against 559 free is affordable.

### 4.2 It adds state that must be invalidated, and that is where M1-C's defects lived

M1-C found four defects of exactly this shape, each recorded in
`PRODUCTION_FRAME_TIMING.md` §4.4a and `M1C_SEAM_OPTIMIZATION.md`:

* a frame that serviced **both axes** (132 queue bytes against a budget of 84);
* a frame that **appended after a missed deadline**, leaving a stale line in the
  queue;
* `str_ownnow` **uninitialised** across a scene load, clobbering 15 attribute
  fields;
* **stale re-ownership**, applying a previous crossing's palettes to a column
  that had moved on — found only by a 36,230-frame run.

Every one is a cross-frame state invalidation bug. Distributed preparation adds
a buffer whose validity depends on the camera position, the direction, the axis
and the loaded map simultaneously. **This is the highest-probability source of
defects in the proposed change, and the history is specific rather than
rhetorical.**

The invalidation conditions that must all be handled: a direction reversal, an
axis change, a scene load, a camera clamp at a map edge, and a frame on which
`stream_update` deferred because `ppubuf_len` was non-zero.

### 4.3 The staging buffer is shared with the full-scene renderer

`row_buf_bot` is documented in `ram_world.s` as safe to share precisely because
"the full-scene renderer never runs at the same time as incremental streaming."
**Holding staged data across frames breaks that argument**: a scene load during
the preparation window would overwrite it. A map change invalidates the staged
row anyway, so the fix is to clear the valid flag on scene load — but the shared
buffer's safety comment stops being true and must be rewritten, or the
preparation gets its own 32 bytes.

### 4.4 Interaction with the existing deferral rule

`stream_update` returns immediately if `ppubuf_len != 0`, which is what fixed
M1-C's append-after-missed-deadline defect. A preparation schedule spread over
frames will sometimes be interrupted by that deferral, leaving partial state.
Preparation must therefore be **idempotent and restartable**, or carry an
explicit progress cursor that the deferral path leaves alone.

### 4.5 The window is a function of a frozen parameter

Eight frames between crossings is a consequence of 1 px/frame. **Only
1 px/frame is qualified**, but the movement speed is a configuration the project
has already changed once (Assignment 006-A). At 2 px/frame the window halves to
four frames and the per-frame preparation cost doubles. A distributed schedule
should be expressed in terms of *frames remaining until the crossing* rather
than a fixed slice size, so that a speed change degrades the margin rather than
breaking correctness.

### 4.6 It does not reduce total work, only its distribution

The engine still performs 32 tile lookups and 32 palette lookups per crossing.
Non-crossing frames become more expensive by about 1,800 cycles (3,600 if both
candidates are prepared). Today those frames cost about 2,810 cycles, so they
would roughly double — still trivial, but the *mean* frame cost rises while the
worst falls. Anything that later wants steady per-frame time rather than
worst-case headroom — a music driver with tight timing, for instance — sees a
less uniform load, not a more uniform one.

### 4.7 Verification cost

M1-C's lesson was that three independent mechanisms each found defects the
others could not. A distributed schedule will need: the 36,230-frame exhaustive
stability run (which is what caught stale re-ownership), the authentic pixel
seam oracle (which caught an 8-pixel regression the Python tests passed), and a
baseline comparison against the accepted build on an identical route. **That is
the bulk of the subsequent assignment's effort, not the implementation.**

---

## 5. What can safely be prepared early — item 10

A row crossing's work splits cleanly by **what each part depends on**. Anything
depending only on the map and the target row can be computed as soon as the
target row is known; anything depending on the displayed camera or on the VRAM
queue cannot.

| Part | Cycles | Depends on | Safe to prepare early? |
|---|--:|---|---|
| `cam_tile_col` / `cam_tile_row` results | 4,723 | `cam_x`, `cam_y` at the crossing | **No — but see §2.** They are loop-invariant, so the fix is to compute them **once in the crossing frame**, not earlier. Preparing them early would make them stale |
| `world_tile_at` × 32 — the tile bytes | 4,336 | the loaded map and the target row/column only | **Yes.** The target row is known as soon as the camera's tile row is, up to eight frames ahead |
| `world_palette_at` × 32 — the palette bytes | 1,952 | the loaded map and the target row only | **Yes**, on the same basis |
| `stream_row`'s staging loop control flow | ~2,400 of 3,423 | the loop itself | **Yes**, it moves with the loop |
| `attr_index` / `attr_shift` | 2,064 | the physical attribute position | **Yes** — a function of the target row, not of the camera's fine scroll |
| `stream_row_attrs`' field merging | 4,330 | the attribute **shadow** and `attr_mirror` | **Partly, and this is the dangerous part** — §5.1 |
| `attr_set_owner` ownership resolution | 27 | `cam_x` of the **displayed** frame | **No.** `0003` §5a: ownership describes the presented frame |
| `vrow_reduce` | 19 | the target row | **Yes**, trivially |
| `stream_tile_addr` | 122 | the physical row | **Yes** |
| `stream_queue_bytes` | 1,002 | the queue's state **this** frame | **No.** The queue is drained every vblank; a command built early would be flushed in the wrong frame |
| cursor update (`str_row`, `str_rows`) | in the 3,423 | acceptance of the queued command | **No.** It must stay with acceptance, or a refused line is recorded as sent — M1-C's `attr_mirror` defect, exactly |

### 5.1 The safe split, and its arithmetic

**Safely movable: the staging loop and the address arithmetic** —
`world_tile_at` (4,336) + `world_palette_at` (1,952) + the loop's own control
flow (~2,400) + `attr_index`/`attr_shift` (2,064) + `vrow_reduce` (19) +
`stream_tile_addr` (122) = **about 10,900 cycles**, half of the crossing.

**Must stay in the crossing frame:** queue construction (1,002), ownership
resolution (27), the cursor (within `stream_row`'s residual ~1,000), and —
critically — the attribute **field merge** unless §5.2 is resolved.

| | Cycles on the crossing frame |
|---|--:|
| Today | 21,952 |
| With the ~10,900 of §5.1 moved earlier | **~11,050** |
| With lever 0 as well (the camera lookups are not moved, they are hoisted) | **~6,500** |

So **levers 0 and 3 together take the crossing frame from 21,952 to roughly
6,500 cycles**, and the worst main-thread frame from 25,102 to about 9,650.

### 5.2 The one part that looks movable and is not, yet

`stream_row_attrs` is the single largest line item at 4,330 cycles, and most of
what it does — rebuilding four quadrant fields per byte from world data — depends
only on the map. **But it reads `attr_shadow` and writes `attr_mirror`**, and
`attr_mirror` records a byte as *sent* the moment it is queued. M1-C's report
is explicit about the consequence: "a refused attribute write is never retried;
skip-if-unchanged actively declines to repair it."

If attribute preparation runs early and the queue later refuses the command,
`attr_mirror` must not have been touched. That is a solvable sequencing problem —
prepare into a staging buffer, touch `attr_mirror` only on acceptance, which is
what `attr_queue_byte` already does within a frame — but it is the mechanism
that produced two separate M1-C defects, and **extending it across frames
should be treated as the riskiest part of lever 3 rather than the incidental
part.**

### 5.3 What must not be assumed

**This analysis is static.** It is derived from reading the dependencies of each
routine and from the measured cost of each, not from a working implementation.
The claim "safe to prepare early" means *its inputs do not change between
preparation and use, provided the invalidation conditions of §4.2 are all
handled*. Whether an implementation handles all five of them is exactly what
the subsequent assignment has to establish by measurement, and M1-C's record is
that three of four such defects were found only by exhaustive long runs or by
an independent emulator.
