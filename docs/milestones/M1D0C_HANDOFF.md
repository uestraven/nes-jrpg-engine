# Assignment 008-C.1 — handoff

The eighteen items §11 asks for, in its order, plus the five sections the
*Architectural Reprioritization and Baseline Closure* response adds.
`M1D0C_REPORT.md` carries the derivations.

**Scope delivered:** the benchmark corrections, the corrected moving-entity
baseline, and two bounded pre-implementation investigations — Lever 2's
coordinate architecture and **Lever 4's behaviour-definition caching**.

**Not implemented, as required:** Lever 2, **Lever 4**, distributed row
preparation, multi-frame VRAM scheduling, entity update staggering, production
NPC activation or behaviour, interaction dispatch, map transitions, M1-D.1.

**The 4,500-cycle reservation was not reduced and `Q_BUDGET_WORLD` stays
at 84.** No existing tag was altered and the accepted M1-C release package was
not touched.

---

## 1. The two benchmark defects, and what they invalidated

| | |
|---|---|
| **`can_step` compared the raw `mt_flags` byte** against `COLL_OPEN` | the collision class is bits 5–6. Only 1 of the 84 metatiles in the tileset has a raw byte of 0, so **83 of 84 were refused and no benchmark NPC ever took a step** — through M1-D.0, 008-A and 008-B |
| **The root cause was a comment, not an instruction** | `can_step`'s own header said `player_terrain_at` "returns the collision class". It returns the raw byte. The code was written against the comment |
| **The spawn clamp was unsigned** | a westward or northward offset underflowed to `$D8`–`$FF`, compared as a large positive number, and clamped to the **far** edge. **Seven placements across four of the ten populations** sat at `map_width - 1`, where an eastward step is refused anyway |

**What this invalidates:** every per-entity cost, capacity figure and deficit
from M1-D.0, 008-A and 008-B describes **stationary** entities. The
populations, OAM occupancy, sprite-per-scanline and VRAM figures stand — those
do not depend on movement. The CPU figures do.

**What was NOT invalidated:** Lever 0's and Lever 1's *savings* are properties
of the streaming and OAM paths, which movement does not touch. Their measured
deltas are unaffected; only the baseline they were measured against moved.

## 2. The corrective changes

Three source files, **no new RAM**, and one shared contract.

* **`world.inc`** — `.macro mt_collision` (`and #MT_COLLISION_MASK`), so the
  player path and the entity path cannot diverge again. `ENT_BEH_PACE_V = 3`,
  `ENT_BEH_COUNT = 4`, `ENT_LAYOUT_SPARSE_MOVE = 3`, `ENT_BENCH_STATES = 10`.
* **`entity.s`** — `can_step` applies `mt_collision`; the header now says *raw
  byte* and explains why. `clamp_signed` replaces `clamp_x`/`clamp_y`'s
  unsigned compare with a sign-extended 16-bit add, and the addition moved
  *inside* the clamp because adding first and clamping afterwards is what lost
  the sign. `behaviour` dispatches `pace_v` as well as `pace_h`.
* **A moving fixture, and a stationary one retained.** `ent_def_sparse`
  (state 8) was made uniformly stationary so it stays comparable with every
  measurement taken before movement worked; `ent_def_sparse_move` (state 9) is
  the new eight-active/three-rendered moving fixture. **State 8 is not
  deleted** — the historical comparison would be lost.

Two errors were made *while* fixing the clamp and are recorded because the
next person will be tempted the same way: `clamp_signed` first used
`tmp1`/`tmp2`, which hold the layout base address and are live across the whole
spawn loop; and a reload of `ldx cnt1` replaced the slot index, parking all
eight entities at (0,0). Scratch is now `tmp4`–`tmp6` and X is documented as
the slot index.

## 3. Movement coverage, by direction and by phase

`EmulatedEntityMovementCoverage`, instruction-level over 136 frames of the
state-9 route, four legs. Sampled at **`ms_begin`** — once per main-loop
iteration, after every entity has been updated and before anything is drawn.

| | |
|---|--:|
| Completed steps | **11** |
| **By observed metatile change** | **DOWN 3 · UP 2 · LEFT 2 · RIGHT 4** |
| Attempts / accepted / refused | 13 / 10 / **3** |
| `step_advance` calls | 143 |
| Max simultaneously moving | **3** |
| Moving frames: visible / offscreen | 55 / 86 |
| Frames traced against updates | 136 / 137 |

Directions are attributed by the **metatile change observed**, not by the
facing field: `behaviour` can reverse an entity's facing in the same frame its
step completed, so the field is not a safe witness.

Asserted, each as its own test:

* repeated completed steps in **each** of the four directions (≥ 2 each);
* a completed step moves **exactly one metatile on exactly one axis** and ends
  with a zero offset;
* **every intermediate phase advances exactly one pixel**, and the **logical
  metatile does not change until the step completes** — checked at all 16
  phases of every fully-observed step;
* the **world-pixel position is continuous** — no frame moves an entity more
  than a pixel on an axis, which is how a reversed `off → 0` / `mt ± 1` order
  would show;
* a **refused** attempt changes no metatile, offset or step counter, checked on
  the instruction after `can_step` returns;
* the **walk pose** advances during a step, at most `STEP_FRAMES / WALK_FRAMES`
  changes, and never indexes outside the frame table;
* **one update per frame**, so a per-update pixel count *is* a per-frame pixel
  count. Asserted rather than assumed.

**The first version of this trace was wrong and the trace caught it.** Sampling
at NMI entry reported two three-pixel jumps: the NMI fires inside
`ent_update_all`, so the sample is torn, and the probe carried its previous
sample across the unobserved interval between legs. Both fixed — the sample
moved to `ms_begin` and the probe re-baselines at every leg boundary, the same
error and the same fix as `measure_mixed_capacity.py` §7.1.

## 4. The spawn-clamp oracle

`EmulatedSpawnClamp`, five tests.

| | |
|---|--:|
| `clamp_signed` called directly, **all 256 offset bytes** × 6 origins | **1,536 combinations, all matching the oracle** |
| Placements verified against ROM records, both axes, all ten populations | **68** |
| Inputs where the signed and unsigned algorithms differ | **> 100 of 1,536** |

Origins cover every category §4 enumerates: negative offsets crossing zero,
an offset landing exactly on zero, valid negatives from a positive origin,
`$80` (the most negative byte), the maximum valid coordinate, one past the
dimension, a sum of 300 (**past eight bits**), and a one-metatile dimension.

* **The oracle is independent** — derived from the requirement (sign-extend,
  add in wide arithmetic, clamp into `0 .. dim-1`), not from the assembly.
* **It is shown to be able to fail**: a model of the unsigned predecessor is
  included, the two are shown to differ on over 100 inputs, and the ROM is
  asserted to follow the oracle and *not* the predecessor on a sample of them.
* **The defect's signature is pinned**: no ROM record legitimately asks for the
  eastern map edge, and the unsigned algorithm **would park 7 entities at
  column 63**. If either stops being true the test says so.
* **The direct call is instrumented and labelled as such** — it writes
  `tmp5`/`tmp6`. The 68-placement check injects nothing and reaches its
  populations with SELECT.

An NMI during the synthetic call is harmless *by invariant*, not by luck:
invariant 3 forbids the handler from touching `tmp0`–`tmp7`, and the
termination condition is the stack pointer returning to its entry value, which
an interrupt cannot satisfy early.

## 5. The corrected baseline

| Workload | Worst complete-frame idle | Margin on 4,500 |
|---|--:|--:|
| 8 active / 3 rendered, **stationary** (state 8) — 008-C | 3,633 | **−867** |
| **8 active / 3 rendered, moving (state 9)** | **3,517** | **−983** |

**983 cycles is the baseline for everything that follows.** The stationary
figure of 867 is superseded and must not be reverted to.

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

Across the binding frames (row crossing with exactly 3 rendered): idle
**3,517 – 19,819** over 18 such frames in a 280-frame route with zero
overruns and zero incomplete samples. The worst is the figure above.


## 5b. The population boundary moved, and downward

| Population | 008-B worst idle | **This build** | Overruns |
|---|--:|--:|--:|
| +4 NPCs | 4,695 | **4,633** | 0 |
| +6 NPCs | 2,266 | **2,333** | 0 |
| **+8 NPCs** | **57** | **314** (walk north) | **2 on walk south** |

**Eight entities now miss a deadline.** Eight had 57 cycles of idle left on
008-B — the thinnest margin in the series — and making the entities move was
enough to cross it. Four and six moved by −62 and +67, which is noise. **The
workload got more honest; the engine did not get slower.**

| # | Capacity | 008-B | **This build** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 7 | 7 |
| 2 | **raw measured clean** | **8** | **6** |
| 3 | **retaining the 4,500 reservation** | 4 (margin 195) | **4 (margin 133)** |
| 5 | native OAM | 15 | 15 |
| 6 | **native scanline** | 4 metasprites total, player included | unchanged |
| 7 | entity table | 8 | 8 |

**Capacity 2 was 8 and is 6.** Capacities 1 and 2 are raw CPU and are not
production rendering capacity, but capacity 2 was quoted as a measured ceiling
and that ceiling has moved. **Capacity 3 is still 4, now with 133 cycles of
margin** — inside this project's route-to-route variation. **Build on 3.**

The pinned boundary test caught it, for the third time and the first time
downward. Both pins were updated together so the boundary stays closed from
both sides: `test_a_population_beyond_the_qualified_one_is_known_to_overrun`
moved from twelve back to **eight**, and
`test_four_six_and_eight_entities_are_now_deadline_clean` became
`test_four_and_six_entities_are_deadline_clean`.

## 6. Why the moving subset is cheaper than the worst frame

Exclusive per-routine costs over the 280-frame state-9 route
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

**Movement is cheap; deciding not to move is expensive.** `step_advance` is 48
cycles. A movement *decision* is `behaviour` 33 + `def_byte_beh` 86 +
`can_step` 62 + `player_terrain_at` 69 = **250** — and a mid-step entity skips
`anim_advance`'s lookup entirely, saving another 86.

**So the binding condition is idle entities evaluating movement, not
simultaneous movement.** §5's instruction not to assume maximum simultaneous
movement is the binding condition is confirmed by measurement, in the opposite
direction to the intuition.

The whole update path averages **2,085 cycles per frame** over the route, of
which `def_byte_beh` is **1,142 — 55%**. On the binding frame specifically
`ent_update_all` is **2,288** and `def_byte_beh` **1,378 — 60%**. Each pair is
from one measured interval; no figure here pairs a cost from one frame with a
total from another.

## 7. Per-condition decomposition and frequencies

`tools/measure_mixed_capacity.py --state 9`, every frame measured
instruction-level and classified by **its own** interval's crossing kind,
active, visible, rendered, moving and OAM-occupancy change.

Three §7 corrections were needed before its output could be believed:

1. **Counters re-baselined after every unmeasured inter-leg interval.** The
   previous version carried `prev_rows`/`prev_cols` across the `run_frames(2)`
   between legs, so a crossing that happened in an *unmeasured* frame was
   attributed to the next *measured* one.
2. **OAM occupancy recorded before and after each interval**, so "a park
   happened in this frame" is a statement about that frame.
3. **Overruns and incomplete samples disclosed, not absorbed.** A workload with
   overruns is not called deadline-clean on the strength of its surviving
   frames, and the tool now says so in its own output.

## 8. Synchronized expensive workloads

Three classes, never conflated:

| Class | What it is | Citable as |
|---|---|---|
| **Representative** | the state-9 route — crossings and movement occur when the input and the behaviour timers produce them | ordinary gameplay |
| **Synchronized** | a route chosen to put a row crossing and the maximum rendered count in the same frame | ordinary gameplay, rare |
| **Instrumented bound** | population shrink forced into a crossing frame by injected input | **never** as ordinary gameplay |

**Large population-driven shrinks cannot coincide with streaming under the
current benchmark input contract**, because SELECT is the only way to change
the population and it does not cross a boundary. That is a property of the
benchmark's input contract, **not a restriction on future production gameplay
systems**, and it is recorded as such.

An earlier instrumented concurrent-shrink measurement was **discarded, not
reported**: it measured the frame *after* the park and produced ~20,000-cycle
idle figures.

## 9. Memory impact from the corrected baseline

**Measured** from the build's own `ld65` map:

| | Bytes |
|---|--:|
| Zero page | **158** |
| OAM shadow / PPU queue / stack | 256 each |
| Working memory (BSS) | **569** |
| **Committed** | **1,495** of 2,048 |
| **Free** | **553** |

**The 008-C.1 corrections added no RAM.** The clamp uses existing scratch, the
behaviour constant is assembly-time, the layout is a ROM table.

Projections — **computed, not linked**:

| Configuration | Committed | Free |
|---|--:|--:|
| today, 12 slots | 1,495 | **553** |
| + Lever 4 Option A (`ent_beh`, +1/entity) | 1,507 | **541** |
| + Lever 4 Option B (`ent_flags` bits 0–1, +0) | 1,495 | **553** |
| eight-slot production proposal | 1,450 | **598** |
| eight-slot + Lever 4 Option A | 1,458 | **590** |
| eight-slot + Lever 2 Architecture B (+0) | 1,450 | **598** |
| eight-slot + Lever 2 Architecture C (+4/entity) | 1,482 | **566** |

**RAM is not a constraint on any of these.** Stack unchanged: deepest `$01F3`,
margin 244.

## 10. Lever 2 — the three coordinate architectures

`M1D0C_REPORT.md` §4 carries the per-instruction derivations. **All three
savings are calculated**; the measured anchors are `ent_screen_pos` at 187
cycles per call (1,496 per frame at 8 active) and §1.4's measured outcome
split — **265 cycles visible, 138 rejected on X**. The ×16 shift loop is
**48% of the per-axis cost** and it is a multiply by a constant.

**The weighted figure is the one to use.** An entity rejected on X never
performs the Y conversion, so at eight active with three rendered five of the
eight pay for one axis, not two — `3 × 180 + 5 × 90 = 990` for Architecture B.
A uniform "per active entity" estimate predicts ~1,440 and is wrong, exactly
as 008-C §9 warns.

| | **A** optimize the arithmetic | **B** world pixel authoritative | **C** both stored |
|---|--:|--:|--:|
| Draw saving/frame at 8 active, **weighted** | **605** | **990** | 990 |
| the same as a both-axes ceiling | 880 | ~1,440 | ~1,440 |
| RAM per entity | **0** | **0** (4 replace 4) | **+4** |
| ROM | 128 B table | 0 | 0 |
| Step completion | unchanged | **simpler — the fixup disappears** | heavier |
| Consumers to change | **none** | spawn, collision, bounds, draw | the same + a sync contract |
| New invariant to test | **none** | **none** (single-valued) | **one, pairwise** |
| Mid-step metatile ownership | open | **removed** | open |

**B is net zero RAM**, which corrects 008-B §20's assumption that Lever 2
"costs two bytes per entity" — that estimate assumed world pixels were *added*
rather than *replacing* the pair. **C is not recommended**: it buys nothing
over B and costs an invariant pair, and this project has already produced three
false failures from a duplicated value drifting out of step.

## 11. Lever 4 — the behaviour-definition caching investigation

**Nothing was implemented.** The findings:

| Question | Answer |
|---|---|
| Is the classification immutable for an entity's lifetime? | **Yes.** `def_byte_beh`'s inputs are `ent_state` and `ent_def`; both change only in `ent_set_state`, which respawns every slot |
| Callers | **two** — `behaviour` (`entity.s:442`) and `anim_advance` (`:591`) |
| Writers of `ent_def` | **two**, both in `entity.s` — `ent_init` (frees) and `ent_set_state` (assigns) |
| Initialization points | **one** — `ent_set_state`'s spawn loop |
| **Invalidation points** | **none** |
| Can it be copied while the record is already open? | **Yes** — the spawn loop already reads the record through `ptr`; three instructions beside it, ~11 cycles per entity, once per spawn |

**Representation.** `ENT_F_*` occupy bits 7–4 of `ent_flags`, so **bits 0–3
are free and the behaviour class needs two of them** — a zero-RAM option.

| Option | RAM | Read | Verdict |
|---|--:|--:|---|
| **A. dedicated `ent_beh` byte** | +1/entity (12) | **4 cycles** | **recommended** — 12 bytes against 553 free |
| B. `ent_flags` bits 0–1 | **0** | 6 cycles | suitable; documented as the fallback if RAM becomes binding. Couples a persistent field to two per-frame recomputed bits |

**Cost on the binding frame, measured in the same interval** as the capacity
figure — §6 forbids importing a larger lookup cost from elsewhere:

| | Cycles |
|---|--:|
| Reclaimable idle, worst binding frame, **measured** | **3,517** |
| Gross lookup cost in that frame, **measured** (16 calls) | **1,378** |
| Replacement cost, **calculated** (16 × `lda ent_beh, x`) | **64** |
| **Projected net recovery** | **1,314** |
| **Projected idle** | **4,831** |
| **Projected surplus on the reservation** | **+331** |

Across the 18 binding frames: idle 3,517–19,819, lookup 862–1,378, 10–16
calls. Over the whole 280-frame route the callers split `behaviour`
**160,584** / `anim_advance` **160,498** — within 0.05%, which is two lookups
per active entity per frame.

**The worst binding frame is also the most expensive to look up**, and that is
not a coincidence: a frame with no entity mid-step is the frame where
`anim_advance` *also* performs its lookup (16 calls rather than 10) and where
`behaviour` does the most work. The maxima coincide, which is what makes the
projection hold on the frame that matters.

## 12. Recommendation: implement Lever 4, defer Lever 2

| | Cycles | Residual on the 983 deficit |
|---|--:|--:|
| **Lever 4**, projected net, from a measured gross | **1,314** | **+331** |
| Lever 2 Architecture B, weighted, calculated | 990 | **+7** |
| Lever 2 Architecture A, weighted, calculated | 605 | **−378** |

1. **Lever 4's target (1,376/frame) is larger than Lever 2's whole weighted
   saving (990)**, and it is re-deriving a byte that cannot change between
   spawns.
2. **Lever 4 clears the reservation with margin; Lever 2 clears it by seven
   calculated cycles at best**, and Architecture A does not clear it at all.
3. **It is the smaller change by every measure** — one byte, three
   instructions in a loop that already reads the record, two call sites
   replaced by a load, no consumer changes, no invalidation point.
4. **It is the demonstrated bottleneck.** Lever 2 came from a model in 008-A's
   lever list; Lever 4 came from decomposing the corrected baseline.

**Not both.** With Lever 4 the binding frame has a surplus, so Lever 2 would be
optimizing a frame that already meets its reservation. **If the target
population later rises above 8 active / 3 rendered, Lever 2 Architecture B is
the next candidate** — the larger remaining saving, at no RAM cost.

## 13. What the recommendation does not claim

1. **1,314 is a projection.** The gross is measured; the replacement is
   calculated. Lever 0's first implementation delivered 61% of its estimate.
2. **+331 is thin** — below the ~500-cycle additional margin the architect
   records as an objective, and inside this project's route-to-route
   variation. **Build the production scene on 3 rendered NPCs.**
3. **This is CPU capacity, not flicker-free rendering capacity.** Four 16×16
   metasprites per scanline **including the player** stands; three NPCs plus
   the player is *at* that limit. **No population is inherently
   flicker-free.**
4. **Only 1 px/frame scrolling is qualified.**
5. **The spare-loop counter is advisory** and asserts nothing. Every figure
   here comes from `tools/frame_budget.py`'s complete-frame accounting.
6. **Behaviour is synthetic.** State 9 implements pacing, not production
   activation, visibility management, interaction or NPC collision.

## 14. Remaining limitations

1. **The 8/3 target still fails the reservation by 983 cycles** as built. It is
   **deadline-clean** — it is the reservation it fails, not the frame.
2. Capacity retaining the reservation is **4** with **133** cycles of margin.
   Build on 3. *(Corrected under Assignment 008-C.2 §21: this line said 195,
   which was 008-B's figure carried over. The corrected baseline measured
   133 — §5b of this handoff has always given 133 in its table, so the two
   disagreed. 008-C.2's figure is +844.)*
3. **Entities do not collide with each other**, and two may occupy one
   metatile. Not in scope.
4. **The selective park regresses at 51 or more entries vacated.**
   Unreachable today.
5. **The palette oracle reports the accepted seam as an error at some scroll
   phases.**
6. **The sampled channel cannot establish a run's minimum.** The condition
   sweep is authoritative.
7. **No physical hardware qualification.** Optional M9.

## 15. Regression results

```
Ran 510 tests in 1074.936s

OK (skipped=3)
```

**510 tests, 0 failures, 0 errors, exit 0.** The three skips are the two
36,230-frame stability runs and the gate-path inertness check, each of which
says in its own message that it is a gate run and that `make test` must report
zero skips. Verbatim in `evidence/measurements/regression-quick-008c1.txt`.

**Iterated with `make test-quick`; the gate is reserved for a milestone
qualification.** 008-C.1 is a baseline-correction and investigation
assignment, it changes no runtime behaviour beyond the two benchmark fixes,
and CLAUDE.md §10 records why the gate's two long runs are wasteful as a
development loop.

**27 tests added since 008-B** (483 → 510):

| Class | Tests | What |
|---|--:|---|
| `HostCollisionClassification` | 6 | the collision class is bits 5–6; comparing the raw byte would refuse 83 of 84 metatiles; both movement paths use the shared macro |
| `HostTerrainLookupDescription` | 2 | no comment may claim `player_terrain_at` returns a decoded class — the sentence that caused the defect |
| `EmulatedEntityMovementCoverage` | 10 | §3 in full; 3 of these predate this closure |
| `EmulatedSpawnClamp` | 5 | §4, the oracle and the placements |
| `HostBenchmarkLabels` | 4 | the duplicated population label list |
| *renamed* | 0 | `test_four_six_and_eight_entities_are_now_deadline_clean` → `test_four_and_six_entities_are_deadline_clean` |

**The first run of this suite failed with one failure, and it was the pinned
boundary doing its job for the third time** — §5b. The response was to
re-measure the population series and move both pins, never to delete them.

## 16. Authentic Mesen results

| Item | Checks | Failed |
|---|--:|--:|
| `world` | 103 | 0 |
| `world-player` | 72 | 0 |
| `world-scroll` | 13 | 0 |
| `world-seam` | 25 | 0 |
| `world-entities` | **134** | 0 |
| `world-timing` | 13 | 0 |
| `world-stress` | 22 | 0 |
| **total** | **382** | **0** |

Pixel seam **max run 4 px** across 33 conditions — the accepted bound holds.
Sprite limitations intact; no enhanced sprite capability used.

**A FIFTH DUPLICATED CONSTANT, and this one was inside the qualification.**
`qualify_world_entities.lua` carried `ENT_BENCH_STATES = 9` as a literal. Its
loops are bounded by it and its ROM-versus-script count check only compared
the states the script knew about, so **state 9 was never visited** and an
earlier run of 360 checks passed while saying nothing at all about the moving
fixture. The count is now **discovered** by cycling SELECT until the state
wraps — authentic, read-only, self-correcting — and asserted equal to the
number of labels, so a future population fails loudly instead of being
skipped in silence.

**The authentic movement qualification §11 asks for.** Read-only: no memory
write, no injected state, no cheat, no save state.

| Fixture | Entities that changed metatile | Completed steps | Frames with a step in progress |
|---|--:|--:|--:|
| **state 9, moving** | **7 of 8** | **34** | **516** |
| **state 8, stationary** | **0** | **0** | **0** |

This is the first authentic evidence that any benchmark NPC moves, and the
confirmation that the stationary fixture is still stationary — without which
every pre-movement measurement would stop being comparable.

## 17. Determinism and ROM identity

| | |
|---|---|
| `make world-validate` | **both builds byte-identical** |
| ROM SHA-256 | **`58eb9d9f5c1de7c47ea68c356736a969fd30b15eedcfcd290cde6159f502e669`** |
| PRG SHA-256 | `c6c9b7554f33dfac7787b1886b90b61519452394b17d3e92cae4d02cc8879b36` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |

**The ROM differs from 008-B's only in the benchmark fixtures**, not in any
runtime service: the collision mask, the signed clamp, `ENT_BEH_PACE_V` and
the moving layout. The Lua, Python and documentation changes of this closure
do not enter the ROM at all.

## 18. Git identifiers

| | |
|---|---|
| M1-C completion tag | **`m1c-complete`** at **`9161f6c`** — unaltered |
| Owner-accepted release ROM | **`56bb22b5…`** in `release-demo/` — not overwritten |
| 008-A accepted | **`522ec8f`** |
| 008-B final | **`da81df6`** |
| Branch | **`m1d-entity-position-optimization`** |
| 008-C investigation | **`f6f1784`** |
| 008-C.1 collision contract, signed clamp and moving fixture | **`3e9e640`** |
| 008-C.1 movement coverage, clamp oracle and Lever 4 investigation | **`73cdf60`** |
| 008-C.1 closure — the moved boundary and the authentic movement qualification | **`80a5611`** |
| Pushed or merged | **no** |
