# Assignment 008-C — entity world-pixel positioning (Lever 2)

**Status: IN PROGRESS.** Sections are filled as the work is done; nothing here
is a claim until its evidence is recorded.

**Branch:** `m1d-entity-position-optimization`, from `da81df6`.
**Accepted baseline:** `da81df6` (008-B), ROM
`28c22def7d3a7d9158c2dbe28337e7e3714e1beea1b9778ffa910289ac6fe64f` —
reproduced exactly by `tools/isolated_build.sh`.
**Deficit to close:** **867 cycles**, the accepted measured figure.

---

## 1. Pre-implementation coordinate investigation — §4

**Completed and committed before any runtime file was modified.**

### 1.1 The positional surface is four routines wide

Every reader and writer of `ent_mt_x`, `ent_mt_y`, `ent_off_x`, `ent_off_y`,
by grep over `src/world/`:

| Routine | What it does with position |
|---|---|
| `ent_set_state` (spawn) | writes `mt` from the ROM definition plus the map spawn; writes `off = 0` |
| `step_advance` (movement) | reads and writes `off` each frame; at completion zeroes `off` and increments or decrements `mt` |
| `can_step` (collision) | reads `mt` to compute the target metatile |
| `ent_screen_pos` (render) | reads `mt` **and** `off`, converts to world pixels, subtracts the camera |

**`ent_off_*` is read by exactly one routine outside its own maintenance:
`ent_screen_pos`.** Nothing else in the engine needs the subtile offset.
`ent_mt_*` is read by `can_step` and `ent_screen_pos`.

### 1.2 The invariant, and when it changes

```
world_pixel_x = ent_mt_x * 16 + ent_off_x        (ent_off_x signed, -15..15)
world_pixel_y = ent_mt_y * 16 + ent_off_y
```

| Event | What changes |
|---|---|
| Spawn | `mt` ← definition + map spawn, clamped; `off` ← 0; `step` ← 0 |
| Step initiation | `step` ← `MOVE_STEP_FRAMES`; `dir` set. **`mt` and `off` unchanged** |
| Every movement frame | `off` moves one pixel in `dir`; `step` decremented |
| Step completion | `off` ← 0 **and** `mt` ← `mt ± 1`, in that order, so the derived pixel position is continuous across the boundary |
| Blocked movement | nothing positional changes; the timer is reset so the entity retries |
| Direction change | `dir` only |
| Map selection / table reset | `ent_init` frees every slot; `ent_set_state` respawns |

### 1.3 Logical metatile ownership during an incomplete step — §4, emphasised

**During a step, `mt` holds the ORIGIN metatile, not the destination.** It
commits only at completion. That is what makes the next question decidable:

**Collision runs only when the entity is idle.** `can_step` is called from
exactly one place (`behaviour`), and `ent_update_all` calls `behaviour` only on
its `idle:` branch, guarded by `lda ent_step, x / beq idle`. So **every
collision test happens with `ent_step == 0`, and therefore with `off == 0`**.

The consequence matters for the design: **when position is read for collision,
`world_pixel >> 4` equals `mt` exactly.** During a step, when they could
disagree, nothing reads `mt` at all.

**But the disagreement is real and asymmetric**, which is why `mt` cannot
simply be derived everywhere:

| Travelling | `off` during the step | `px >> 4` during the step | `mt` during the step |
|---|---|---|---|
| right / down | 0 … +15 | `mt` | `mt` ✓ same |
| **left / up** | 0 … −15 | **`mt − 1`** | `mt` ✗ **differs** |

A derived metatile would advance at the *start* of a leftward or upward step
instead of at the end, which §7 forbids. Any design that drops `mt` must
therefore guarantee it is never read mid-step — which §1.3's guard does, but
only as long as that guard holds.

### 1.4 The horizontal and vertical rejection costs differ — §9, measured

`ent_screen_pos` computes X, tests it, and **returns early if X is outside**,
so a horizontally rejected entity never performs the Y conversion.

| Outcome | Measured cost | Conversions performed |
|---|--:|--:|
| **visible** | **265 cycles** | 2 |
| **rejected on X** | **138 cycles** | 1 |
| rejected on Y | ~270 cycles | 2 |

Measured over state 1 (both visible), state 8 (3 visible, 5 rejected on X) and
state 5 (9 visible, 3 rejected).

**So the estimate of "120 cycles per active entity" does not apply uniformly**,
exactly as §9 warns. Removing both conversion loops saves ~120 for a visible
entity and only ~60 for one rejected on X. At state 8 — 3 visible, 5 rejected
on X — that is `3 × 120 + 5 × 60 = 660`, **not 960**, and 660 does not close a
867-cycle deficit.

A design that only replaces the *shift loops* therefore cannot reach the
target. One that also removes the offset addition and lets the subtraction read
storage directly can:

| Per axis | Current | With world-pixel storage |
|---|--:|--:|
| `mt * 16` conversion | ~74 | 0 |
| signed offset addition | ~20 | 0 |
| camera subtraction | ~18 | **22** |
| **total** | **~112** | **~22** |

≈ **90 cycles per axis**, so ~180 per visible entity and ~90 per X-rejected
one: `3 × 180 + 5 × 90 = 990` at state 8, before maintenance.

### 1.5 TWO DEFECTS IN THE BENCHMARK, found by this investigation

Both are in the fixture, not the engine, and both predate 008-C.

#### 1.5.1 No benchmark entity has ever moved

`step_advance` was **never called** in 900,000 instructions at state 8. Over
400 frames at states 1 and 8, no slot was ever observed mid-step.

`can_step` is called once per pacing entity per 64 frames and was **blocked on
every one of 6 observations**, always with `dir = DIR_LEFT`.

| Consequence | |
|---|---|
| `step_advance` is unexercised | so **position maintenance has never been measured**, and the per-entity figure of 288 cycles excludes it entirely |
| The 8/3 capacity figure describes **stationary** NPCs | which is not the production case, and is the same class of objection §16 raises against a route where NPCs stop being visible |
| Lever 2's cost side is unmeasurable as things stand | its whole subject is maintaining position *during movement* |

**This must be fixed before Lever 2 can be evaluated honestly**, or the
measurement would credit a saving on the draw path while charging nothing for
the maintenance path, because the maintenance path never runs.

#### 1.5.2 The spawn clamp sends negative coordinates to the wrong edge

```asm
clamp_x:
        cmp map_width       ; a negative offset arrives as 252..255
        bcc :+              ; 252 < 64 is false
        lda map_width       ; so it clamps to map_width - 1
        sec
        sbc #1
:       rts
```

A spawn offset that would place an entity west or north of the map underflows
to `$FC`-`$FF`, compares as a large *positive* number, and is clamped to the
**far** edge instead of to 0.

Enumerated against the oracle of §4 over **all ten populations**, spawn
`(10, 14)` in a 64 × 60 map:

| State | Layout | Slot | Offset byte | Table asks for column | Landed at |
|--:|---|--:|---|--:|--:|
| 5 | distributed | 10 | `$F4` (−12) | −2 → **0** | **63** |
| 7 | concentrated | 11 | `$F4` (−12) | −2 → **0** | **63** |
| 8 | sparse | 4 | `$F2` (−14) | −4 → **0** | **63** |
| 8 | sparse | 6 | `$F1` (−15) | −5 → **0** | **63** |
| 9 | sparse-moving | 4 | `$F2` (−14) | −4 → **0** | **63** |
| 9 | sparse-moving | 6 | `$F1` (−15) | −5 → **0** | **63** |
| 9 | sparse-moving | 7 | `$D8` (−40) | −30 → **0** | **63** |

**Seven placements across four populations**, every one of them at the eastern
map edge instead of the western one. An earlier edition of this section said
"three slots across two layouts": that was counted before the moving layout
existed and over the two eight-active fixtures only. The correct figures are
**two in state 8, three in state 9**, and seven across all ten.

They are still off screen, so the **populations** every previous measurement
reported are correct — but their positions are not what the tables say, and
every one of them is at `map_width - 1`, where an eastward step is refused by
the bounds check. That is part of why nothing moves.

### 1.6 What this means for the design choice

The investigation changes the shape of the assignment:

1. **Fix the benchmark first** — the clamp, and a layout from which entities
   can actually walk — otherwise Lever 2's maintenance cost is measured as
   zero and its draw saving is measured against a workload no production
   scene resembles.
2. **Then measure the real baseline**, with entities moving, which will be
   *worse* than 3,633 and so a larger deficit than 867.
3. **Then implement Lever 2** and measure against that.

§13 of 008-C asked for the baseline evidence to be strengthened before the
candidate was evaluated, and this is the same principle one level deeper: the
baseline was measuring a workload in which the subject of the optimization
never executed.

---

## 2. Lever 4 — behaviour-definition caching: pre-implementation investigation (§5)

**No runtime change was made.** This is the bounded investigation 008-C.1 §5
asks for, so that 008-C.2 can be assigned on evidence.

### 2.1 Is the behaviour classification immutable for an entity's lifetime?

**Yes, and the surface is two callers and one writer.**

| | |
|---|---|
| Callers of `def_byte_beh` | **two** — `behaviour` (line 442) and `anim_advance` (line 591) |
| Consumers of the classification | `behaviour`'s `PACE`/`PACE_V` dispatch; `anim_advance`'s `ANIM` test. Nothing else |
| Writers of `ent_def` | **two, both in `entity.s`** — `ent_init` (sets `ENT_FREE`) and `ent_set_state`'s spawn loop (sets the record index) |
| Writers of `ent_state` | **one** — `handle_input`, which calls `ent_set_state` on the very next instruction |

`def_byte_beh` derives the behaviour from `ent_bench_layout[ent_state]` and the
ROM record at `ent_def * ENT_DEF_BYTES`. Both inputs change **only** when
`ent_set_state` runs, and `ent_set_state` respawns every slot when it does. So
for any slot with `ent_def != ENT_FREE`, **the behaviour byte cannot change
until that slot is respawned.**

### 2.2 Every operation that would need the cache initialized or invalidated

| Operation | Effect | Handled by |
|---|---|---|
| Entity initialization (`ent_init`) | frees every slot | no cache value is readable while `ent_def == ENT_FREE` |
| Spawning (`ent_set_state`) | assigns `ent_def` | **the single initialization point** |
| Population change (SELECT) | `handle_input` → `ent_set_state` | the same point |
| Scene change / map selection | `load_scene` → `ent_set_state` | the same point |
| Entity-slot reuse | only via `ent_set_state` | the same point |
| Animation behaviour selection | reads only | no invalidation |

**There is exactly one initialization point and no invalidation point.** That is
the property that makes this cheap: a cached byte written at spawn is correct
for the slot's whole life.

### 2.3 Can it be copied while the record is already being read?

**Yes.** `ent_set_state`'s spawn loop already reads `ENT_DEF_FLAGS` from the
record through `ptr`. Adding the behaviour byte is three instructions beside
it — `ldy #ENT_DEF_BEH / lda (ptr), y / sta <cache>, x` — about **11 cycles
per entity, once per spawn.** No second pointer setup, no second layout
selection.

**ROM definitions remain authoritative.** The cache holds one field, copied at
spawn; the record is not moved into RAM and nothing else about it is cached.

### 2.4 The smallest justified representation

| Option | RAM | Read cost | Notes |
|---|--:|--:|---|
| **A. dedicated byte `ent_beh`** | **+1/entity** (12 at `ENT_MAX=12`) | **4 cycles** (`lda ent_beh, x`) | simplest; what the projection below uses |
| **B. packed into `ent_flags` bits 0–1** | **0** | 6 cycles (`lda ent_flags, x / and #$03`) | `ent_flags` uses only bits 4–7 (`$80` ACTIVE, `$40` SOLID, `$20` VISIBLE, `$10` DRAWN), so **bits 0–3 are free and the behaviour needs two of them** |

§5 asks that an existing field be documented if suitable. **Option B is
suitable and costs no RAM at all.** It costs 2 cycles more per read — 32 cycles
per frame at 16 reads — and couples a persistent field to two per-frame
recomputed bits, which is the kind of coupling that produced the
`VISIBLE`/`DRAWN` confusion risk already noted in `ENTITY_SYSTEM.md`.

**Recommendation: Option A.** 12 bytes against 554 free is not a constraint,
and the clarity is worth 12 bytes. Option B is recorded as the fallback if RAM
ever becomes binding.

### 2.5 The binding-frame cost — §6, measured in the same interval

§6 forbids substituting the largest lookup cost seen elsewhere, so the lookup
cost and the reclaimable idle were measured **within one complete-frame
interval**, over 280 frames of the state-9 route.

| | |
|---|--:|
| Valid frames measured (route of 280, zero overruns, zero incomplete) | **280** |
| Binding frames (row crossing, exactly 3 rendered) | **18** |
| Idle across the binding frames | **3,517 – 19,819** |
| Lookup cost across them | **862 – 1,378** |
| Calls per frame | 10 – 16 |
| Callers, cycles over the whole route | `behaviour` **160,584**, `anim_advance` **160,498** — within 0.05% of each other, which is two lookups per active entity per frame |

**The worst binding frame is also the most expensive to look up**, which is
favourable and not a coincidence: a frame where no entity is mid-step is the
frame where `anim_advance` *also* performs its lookup (16 calls instead of 10)
**and** where `behaviour` does the most decision work. The binding frame and
the maximum lookup cost are the same frame.

| On the worst binding frame | Cycles |
|---|--:|
| Reclaimable idle, measured | **3,517** |
| `ent_update_all` on that frame, measured | 2,288 |
| **Gross lookup cost removed**, measured | **1,378** (16 calls) |
| Replacement cost, calculated (16 × `lda ent_beh, x`) | **64** |
| Additional bookkeeping, calculated (spawn only, not per frame) | ~11 per entity, once |
| **Projected net recovery** | **1,314** |
| **Projected idle** | **4,831** |
| Reservation | 4,500 |
| **Projected surplus** | **+331** |

**This is a projection.** The gross figure is measured; the replacement cost is
calculated from the instruction, because Lever 4 is not implemented. The
`jsr`/`rts` pair at each call site (12 cycles) would also go, so the real
recovery is likely slightly larger — not claimed.

### 2.6 Why 10–16 calls rather than always 16

`behaviour` looks up unconditionally — 8 calls at 8 active. `anim_advance`
looks up **only on the non-walking path**: a mid-step entity branches to
`walking` before the lookup. So the count is `8 + (8 − moving)`, and the
cheapest frames are the ones with the most entities in motion.

**This is the same mechanism that makes the moving subset cheaper than the
worst frame** (§3 below), and it is why §2's warning not to assume independent
maxima coincide cuts the *other* way here: the lookup maximum and the idle
minimum do coincide, and that is what makes the projection hold on the frame
that matters.

---

## 3. Why the moving subset is cheaper than the worst frame — §5 of the prior assignment

Exclusive per-routine costs over the 280-frame state-9 route, every
instruction attributed to the innermost named routine
(`tools/profile_entity_update.py --state 9`):

| Routine | Calls | Exclusive | Per call | Per frame |
|---|--:|--:|--:|--:|
| `ms_draw_16x16_at` | 1,088 | 595,220 | **547** | 2,126 |
| `ent_screen_pos` | 2,240 | 418,858 | **187** | 1,496 |
| **`def_byte_beh`** | **3,713** | **319,870** | **86** | **1,142** |
| `ent_draw_all` (own code) | 280 | 170,264 | 608 | 608 |
| `ent_update_all` (own code) | 276 | 108,652 | 394 | 388 |
| `anim_advance` | 2,227 | 71,998 | 32 | 257 |
| `behaviour` | 1,856 | 60,690 | 33 | 217 |
| `step_advance` | 369 | 17,856 | **48** | 64 |
| `player_terrain_at` | 44 | 3,036 | 69 | 11 |
| `can_step` | 27 | 1,666 | 62 | 6 |

**`def_byte_beh` is not the largest line item, and that must be said plainly.**
`ms_draw_16x16_at` costs more (2,126 per frame) and `ent_screen_pos` costs more
on average (1,496). The distinction is **removable** work:

| Line item | Per frame | Removable | Why |
|---|--:|--:|---|
| `ms_draw_16x16_at` | 2,126 | **~0** | it writes the OAM bytes and clips the quadrants. There is no cheaper way to place a sprite |
| `ent_screen_pos` | 1,496 | **990** (weighted, calculated) | the camera subtraction and the visibility test must happen every frame; only the `mt × 16 + off` derivation can go — Lever 2 |
| **`def_byte_beh`** | 1,142 avg / **1,378** on the binding frame | **1,314** on the binding frame (projected) | **all of it**, bar a 4-cycle load. The result cannot change between spawns |

So Lever 4 is not the biggest cost in the entity path. It is the biggest cost
that **does not need to be paid at all**, which is a different and better
property.

**Movement is cheap and deciding not to move is expensive.** `step_advance` is
**48 cycles**; a movement *decision* costs `behaviour` 33 + `def_byte_beh` 86
+ `can_step` 62 + `player_terrain_at` 69 = **250**. And a mid-step entity *skips*
`anim_advance`'s lookup entirely, saving a further 86.

So a frame with three entities in motion is **cheaper** than a frame with
eight idle entities, and the binding condition is **idle entities evaluating
movement**, not simultaneous movement. §5's instruction not to assume maximum
simultaneous movement is the binding condition is confirmed by measurement.

**The whole update path is 2,085 cycles per frame averaged over the route, of
which `def_byte_beh` is 1,142 — 55%.** On the binding frame specifically,
`ent_update_all` costs **2,288** and `def_byte_beh` **1,378**, which is
**60%**. Both pairs come from the same measured interval as each other
(`tools/profile_entity_update.py` and `tools/measure_lever4.py`, both
`--state 9`); neither mixes a cost from one frame with a total from another.

---

## 3b. The corrected baseline, and its two methods

**Reconciled against the independent condition sweep.** `frame_budget.py`'s
seven-condition sweep gives state 9's worst frame as **3,628** (walking south)
and state 8's as **3,659** — the latter reproducing 008-B's figure exactly,
which is the cross-check that the two methods agree. The 440-frame classified
route is worse in both cases (3,517 and 3,633) and **the route figures are the
ones cited**: the worse of two measurements of the same workload is the one a
capacity claim must use.

**The binding frame has NO entity moving**, which is the direct confirmation of
the decomposition below:

| Class, state 9, 440 classified frames | Min idle | Margin | Frames |
|---|--:|--:|--:|
| **no entity moving** | **3,517** | **−983** | 84 |
| at least one entity moving | 3,675 | −825 | 356 |
| **ROW crossing + 3 rendered** | **3,517** | **−983** | 28 |
| ROW crossing + 3 rendered + moving | 3,675 | −825 | 21 |
| COLUMN crossing + 3 rendered | 5,109 | +609 | 28 |
| fewer than 3 rendered | 6,699 | +2,199 | 16 |

Zero overruns and zero incomplete samples across all 440 frames. Simultaneous
movement across the route: 0 moving in 84 frames, 1 in 154, 2 in 162, 3 in 40.

---

## 3c. The population boundary moved, and downward

The corrected benchmark costs more than the stationary one, and it crossed a
boundary. Complete-frame accounting, seven conditions per population:

| Population | 008-B worst idle | **This build** | Overruns |
|---|--:|--:|--:|
| +4 NPCs | 4,695 | **4,633** | 0 |
| +6 NPCs | 2,266 | **2,333** | 0 |
| **+8 NPCs** | **57** | **314** (walk north) | **2 on walk south** |
| +12 NPCs | — | — | yes |

**Eight entities now miss a deadline.** On the 008-B build eight was
deadline-clean with **57 cycles** of idle left — the thinnest margin anywhere
in the series — and making the entities move was enough to cross it.

**This is the workload getting more honest, not the engine getting slower.**
Four and six moved by −62 and +67 cycles, which is route-to-route noise. The
+8 figure did not move much either; it had nowhere left to go.

Consequences for the capacity table:

| # | Capacity | 008-B | **This build** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 7 | 7 |
| 2 | **raw measured clean** | **8** | **6** |
| 3 | **retaining the 4,500 reservation** | 4 (margin 195) | **4 (margin 133)** |
| 5 | native OAM | 15 | 15 |
| 6 | **native scanline** | 4 metasprites total, player included | unchanged |
| 7 | entity table | 8 | 8 |

**Capacity 2 was 8 and is 6.** It was never production rendering capacity —
capacities 1 and 2 are raw CPU and 008's architecture response is explicit
that they must not be presented as rendering capacity — but it was quoted as
a measured ceiling, and the ceiling has moved.

**Capacity 3 is unchanged at 4 and its margin is now 133 cycles.** 133 is
inside this project's route-to-route variation. **Build the production scene
on 3 rendered NPCs**, which is the recommendation 008-B already made for a
different reason.

The pinned boundary test caught this, for the third time and the first time in
this direction. The two pins were updated together so the boundary stays
closed from both sides.

---

## 4. Three coordinate architectures, compared — §4 of the reprioritization

**Every figure in this section is CALCULATED from instruction timings, not
measured**, because none of the three is implemented. The one measured anchor
is `ent_screen_pos` at **187 cycles per call**, 8 calls per frame at 8 active —
**1,496 cycles per frame**, the pool all three draw from. The average is below
the on-screen cost because an entity rejected on the X axis never runs the Y
axis.

### 4.0 What the current representation costs, per axis

| Step | Cycles |
|---|--:|
| `ldx cnt1` | 3 |
| `lda ent_mt_x, x / sta tmp0 / lda #0 / sta tmp1 / ldy #4` | 14 |
| **the ×16 shift loop**, 4 iterations of `asl / rol / dey / bne` | **59** |
| `lda ent_off_x, x`, sign test, 16-bit add | 22 |
| camera subtraction into `ms_px` | 20 |
| visibility test (on-screen path) | 6 |
| **per axis** | **124** |

The ×16 shift loop is **48% of the per-axis cost**, and it is a multiply by a
constant.

### 4.1 Architecture A — keep `mt + off`, optimize the arithmetic

Replace the shift loop with either an unrolled shift pair or a ROM table.

| Variant | Per-axis derivation | Saving/axis | Ceiling at 8 active, both axes | **Weighted, 3 visible + 5 X-rejected** | ROM |
|---|--:|--:|--:|--:|--:|
| current | 73 | — | — | — | — |
| unrolled `asl/rol` ×4 | 54 | 19 | 304 | **209** | 0 |
| nibble split (`and #$0F`, 4×`asl` / 4×`lsr`) | 32 | 41 | 656 | **451** | 0 |
| **64-entry `mt16_lo`/`mt16_hi` tables** | **18** | **55** | 880 | **605** | **128 B** |

**The weighted column is the one that matters**, for the reason §1.4
establishes by measurement: an entity rejected on X never performs the Y
conversion, so five of the eight pay for one axis, not two. The ceiling column
is what a uniform "per active entity" estimate would wrongly predict.

* **RAM: zero.** No representation change.
* **Maintenance: zero.** No consumer changes, no new invariant, no new field.
* **Step completion: unchanged** — `step_advance` keeps its `off → 0,
  mt ± 1` fixup, ~40 cycles on the frame a step completes.
* **Correctness risk: the lowest of the three.** The output is bit-identical by
  construction; a table generated at build time from the same expression is
  checkable by a host test.

### 4.2 Architecture B — world pixel authoritative, replacing `mt + off`

`ent_px_lo`/`ent_px_hi`/`ent_py_lo`/`ent_py_hi` replace
`ent_mt_x`/`ent_off_x`/`ent_mt_y`/`ent_off_y`.

| Step | Cycles |
|---|--:|
| `lda ent_px, x / sec / sbc cam_shown_x / sta ms_px` | 12 |
| `lda ent_px_hi, x / sbc cam_shown_x+1 / sta ms_px_hi` | 10 |
| visibility test | 6 |
| **per axis** | **28** |

| | |
|---|--:|
| Saving per axis against the current code | **~90** (§1.4's measured decomposition) |
| Saving per axis against Architecture A with tables | **~35** |
| Ceiling at 8 active, both axes | ~1,440 |
| **Weighted, 3 visible + 5 rejected on X** | **990** |

**990 is the figure to use**, from §1.4: `3 × 180 + 5 × 90`. It is the same
number the pre-implementation investigation arrived at before the benchmark
was corrected, and the correction did not move it — the visible/rejected split
at eight active is unchanged.

* **RAM: net zero.** Four bytes per entity replace four bytes per entity. This
  is the finding that makes B attractive and it contradicts 008-B §20's
  assumption that Lever 2 "costs two bytes per entity"; that estimate assumed
  world pixels were *added*.
* **Step completion gets simpler, not harder.** `step_advance` becomes a 16-bit
  increment (`lda / clc / adc / sta / bcc / inc hi` ≈ 15–20) and **the
  completion fixup disappears entirely** — there is no offset to zero and no
  metatile to carry. §1.3's "which metatile does a mid-step entity own"
  question **ceases to exist**, because the position becomes single-valued.
* **Maintenance: a derived metatile on demand.** Every consumer wanting a
  logical metatile computes `px >> 4`: 4 × (`lsr hi` / `ror lo`) plus loads,
  ~40 cycles. The consumers are the bounds check and the terrain lookup inside
  a movement decision — **13 calls in 136 frames, measured**, so the aggregate
  cost is negligible. Future interaction dispatch would join them.
* **`px >> 4` flips at exactly the frame a 16-pixel step completes**, so the
  logical metatile sequence is identical to today's. That is checkable: the §3
  movement coverage tests assert the metatile at every intermediate phase, and
  they would pass unchanged.
* **Correctness risk: moderate but bounded.** The representation change touches
  spawn, movement, collision and draw; the spawn clamp (§1.5.2) would have to
  be rewritten in 16-bit terms, and that is the routine that has already
  produced two defects.

### 4.3 Architecture C — logical metatile *and* world pixel, both stored

| | |
|---|--:|
| Derivation saving | **the same as B** — the draw path reads the world pixel either way |
| RAM | **+4 bytes per entity**: 48 at `ENT_MAX = 12`, 32 at eight slots |
| Step completion | both must be updated, so **more** work than either A or B |
| Maintenance | **two representations that must agree at every mutation** |

**C buys nothing over B and costs an invariant pair.** Its only argument is
that collision keeps an O(1) metatile read; that saves ~40 cycles on the 13
movement decisions per 136 frames — about **4 cycles per frame** — in exchange
for a field that can silently disagree with the authoritative one. This
project has already produced three false failures from a duplicated constant
drifting out of step (`ENT_BENCH_STATES`, the collision-class confusion twice).
**C is not recommended.**

### 4.4 The comparison, side by side

| | **A** optimized arithmetic | **B** world pixel authoritative | **C** both |
|---|--:|--:|--:|
| Draw-path saving/frame at 8 active, **weighted**, calculated | **605** | **990** | 990 |
| the same, as a both-axes ceiling | 880 | ~1,440 | ~1,440 |
| RAM per entity | **0** | **0** | **+4** |
| RAM at `ENT_MAX = 12` | **0** | **0** | **+48** |
| ROM | 128 B | 0 | 0 |
| Step-completion cost | unchanged | **lower** | higher |
| Consumers that must change | **none** | spawn, collision, bounds, draw | the same, plus a sync contract |
| New invariant to test | **none** | none (single-valued) | **one, pairwise** |
| Mid-step metatile ownership question | open (§1.3) | **removed** | open |

**If Lever 2 is implemented, B is the right architecture** — larger saving than
A, no RAM cost, and it *deletes* the ambiguity §1.3 found rather than managing
it. A is the right choice only if the scope must stay minimal. C should not be
built.

---

## 5. Memory impact from the corrected baseline — §9

**Measured** from the current build's own `ld65` map
(`ZEROPAGE $9E`, `OAM $100`, `PPUQUEUE $100`, `BSS $239`, plus the 256-byte
stack page):

| | Bytes |
|---|--:|
| Zero page | **158** |
| OAM shadow | 256 |
| PPU queue | 256 |
| Working memory (BSS) | **569** |
| Stack page | 256 |
| **Committed** | **1,495** of 2,048 |
| **Free** | **553** |

Unchanged from 008-B. The 008-C.1 benchmark corrections — the signed clamp,
`ENT_BEH_PACE_V`, the moving layout — added **no RAM**: the clamp uses
`tmp4`–`tmp6`, the behaviour constant is an assembly-time value, and the layout
is a ROM table.

**Projections. Computed, not linked — no such build exists:**

| Configuration | Per-entity Δ | Committed | Free |
|---|--:|--:|--:|
| today, 12 slots | — | 1,495 | **553** |
| **+ Lever 4 Option A** (`ent_beh`, 12 slots) | +1 | 1,507 | **541** |
| **+ Lever 4 Option B** (`ent_flags` bits 0–1) | **0** | 1,495 | **553** |
| eight-slot production proposal | −45 total | 1,450 | **598** |
| eight-slot **+ Lever 4 Option A** | +1 | 1,458 | **590** |
| eight-slot + Lever 2 Architecture B | **0** | 1,450 | **598** |
| eight-slot + Lever 2 Architecture C | +4 | 1,482 | **566** |
| eight-slot + Lever 4 A **and** Lever 2 B | +1 | 1,458 | **590** |

The eight-slot figure drops `ent_state` (1 byte) and four slots across eleven
`ENT_MAX`-sized arrays (44 bytes).

**RAM is not a constraint on any of these.** The most expensive combination
leaves 566 bytes free. The 12 bytes of Lever 4 Option A are affordable and the
clarity is worth them; Option B exists for a future where it is not.

---

## 6. Lever 2 against Lever 4 — the recommendation, §10

### 6.1 The arithmetic

| | Cycles |
|---|--:|
| **Deficit on the binding frame, measured** (moving fixture, ROW crossing, 3 rendered) | **983** |
| Lever 4 net recovery, projected from a measured gross | **1,314** |
| **Residual with Lever 4 alone** | **+331 surplus** |
| Lever 2 Architecture B, weighted, calculated | **990** → **+7** |
| Lever 2 Architecture A, weighted, calculated | **605** → **−378** |

### 6.2 Recommendation: implement Lever 4, and defer Lever 2

**Reasons, in the order they carry weight:**

1. **Lever 4's target is bigger than Lever 2's whole weighted saving.**
   `def_byte_beh` costs **1,376 cycles per frame** at 8 active — two-thirds of
   all entity update work — against Architecture B's 990, and it is
   re-deriving a byte that **cannot change** between spawns. Lever 2's best
   case is a faster computation of something that genuinely has to be
   recomputed every frame.
2. **Lever 4 clears the reservation with margin; Lever 2 clears it by seven
   cycles at best.** 1,314 against a 983 deficit is a **+331** surplus.
   Architecture B's 990 is **+7** — a figure that is *calculated*, on a
   four-field representation change, and well inside this project's
   route-to-route variation. Architecture A's 605 does not clear it at all.
3. **Lever 4 is the smaller change by every measure.** One byte per entity,
   three instructions in a spawn loop that already reads the record, and two
   call sites replaced by a load. No consumer changes, one initialization
   point, **no invalidation point**. Lever 2 Architecture B rewrites the
   positional representation across spawn, movement, collision and draw —
   including the clamp that has already produced two defects.
4. **It is the demonstrated bottleneck.** The reprioritization assignment's
   instruction is to optimize demonstrated bottlenecks rather than
   predetermined implementation ideas. Lever 2 was predetermined in 008-A's
   lever list from a model; Lever 4 was found by decomposing the corrected
   baseline. The decomposition is in §3 and the per-call costs are measured.

**Not both.** The assignment forbids recommending both merely because both
would save cycles, and the evidence does not support it: with Lever 4 the
binding frame has a surplus, and Lever 2 would then be optimizing a frame that
already meets its reservation. **If the architect later raises the target
population above 8 active / 3 rendered, Lever 2 Architecture B becomes the next
candidate** — it is the larger remaining saving and costs no RAM.

### 6.3 What the recommendation does not claim

* **The 1,314 is a projection.** The gross 1,378 is measured in the binding
  frame's own interval; the 64-cycle replacement is calculated from
  `lda ent_beh, x`. Lever 0's first implementation delivered 61% of its
  estimate. A Lever 4 implementation that, say, re-derived the behaviour on a
  state change path would land in that range.
* **+331 cycles of margin is thin.** It is below the ~500-cycle additional
  margin the architect records as an engineering objective, and inside the
  route-to-route variation this project has already seen. **Build the
  production scene on 3 rendered NPCs**, not on the measured ceiling.
* **This is CPU capacity, not flicker-free rendering capacity.** Four 16×16
  metasprites per scanline including the player stands. Three NPCs plus the
  player is *at* that limit. Nothing in this section changes it.
* **The 4,500-cycle reservation is unchanged and was not reduced.**
