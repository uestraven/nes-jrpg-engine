# Assignment 008-A — handoff

The seventeen items §14 asks for, in its order. Figures are measured unless
labelled otherwise; `M1D0A_REPORT.md` carries the derivations.

**Scope delivered:** Lever 0 only — the loop-invariant camera-coordinate hoist,
in both staging loops of the row path.
**Not implemented, as required:** Lever 1, Lever 2, distributed row
preparation, multi-frame VRAM scheduling, entity update staggering, M1-D.1.

---

## 1. Pre-implementation data-flow investigation

`M1D0A_REPORT.md` §1, **committed before the runtime change** (`cff4825`,
ahead of the implementation commit) so the order is on the record.

All eight questions of §4 answered. The conclusions that mattered:

| | |
|---|---|
| Call count, measured | **98** per row crossing — `cam_tile_col` 48, `cam_tile_row` 50. 64 in the tile loop, 32 in the attribute loop, 2 outside. Confirms the addendum's count; corrects my own preliminary report, which described only the 64 |
| Purity | both are pure functions of one camera axis — a 16-bit shift right by 3. No table, map, mapper or PPU state |
| Invariance | `cam_x`/`cam_y` are written in six places, all in `camera_update`, which has already returned before `stream_update` runs. Nothing in the `stream_row` call tree writes either |
| Why the recomputation existed | **each loop iteration consumes `str_tmp0`–`str_tmp3` in place** — twice per iteration in the attribute loop. The values are destroyed by their own consumers |
| The existing source comment | said a loop cannot hold the camera position in `tmp0`–`tmp7` because `stream_attr_apply` clobbers them, and that six instructions are cheaper than the bookkeeping. **The premise is right and rules out one storage choice; the conclusion fails at 98 calls**, where six instructions cost 4,704 cycles — 15.8% of a frame |

## 2. Exact runtime changes

`M1D0A_REPORT.md` §2. Four edits to `src/world/stream.s`, five bytes of zero
page in `src/world/ram_world.s`, three declarations in `src/world/world.inc`.
**No other runtime file touched.**

* `cam_cache_prime` — computes `c0` and `r0` once per `stream_row` invocation.
* `cam_cache_col` / `cam_cache_row` — restore a cached coordinate into
  `str_tmp*`, reproducing exactly the clobber contracts of the routines they
  replace. Used at the two sites outside the loops.
* Both staging loops read the cache **directly**, with the column's two
  additions folded into one 16-bit add.
* `str_cam_valid` set on priming, cleared at **both** exits of `stream_row`.

**The one subtle correction the hoist forced:** `stream_row_attrs` read the
world column's high byte from `str_tmp2`, which was only correct because
`cam_tile_col` had just written it there. With the call hoisted it must come
from the cache. §2.3.

## 3. Coordinate routine call counts, before and after

| | Baseline `320e7fd` | Optimized |
|---|--:|--:|
| `cam_tile_col` | 48 | **1** |
| `cam_tile_row` | 50 | **1** |
| `cam_cache_prime` | — | 1 |
| `cam_cache_col` / `cam_cache_row` | — | 0 / 2 |
| **total** | **98** | **4** |

## 4. Exclusive cycle decomposition, before and after

Walking south, worst of six clean invocations, NMI-contaminated ones discarded
and counted:

| Component | Baseline | Optimized | Change |
|---|--:|--:|--:|
| Attribute processing | 6,394 | 6,314 | −80 |
| Row preparation | 6,288 | 6,288 | **0** |
| **Coordinate arithmetic** | **4,723** | **198** | **−4,525** |
| Streaming loop | 3,423 | 2,922 | −501 |
| Queue construction | 1,124 | 1,124 | **0** |
| **Total `stream_row`** | **21,952** | **16,846** | **−5,106** |

Walking north: 21,088 → **16,248**, −4,840.

**Row preparation and queue construction are unchanged to the cycle**, which is
the evidence that nothing but coordinate handling moved.

## 5. Measured net cycle saving

| | Cycles |
|---|--:|
| Gross — coordinate computation removed | 4,561 |
| Restoration overhead, first implementation | 1,764 |
| Net, first implementation | 2,797 |
| Restoration overhead remaining | ~36 |
| **Net, as delivered** | **5,106** |
| Original calculated expectation | ~4,575 |

The estimate was built on the wrong model — "64 calls become 2" — and
undercounted the calls while ignoring restoration cost. **Two errors in
opposite directions**, which is why it landed close by accident.

## 6. Worst complete-frame processing comparison

Complete-frame accounting: every cycle charged, nothing subtracted from a
nominal constant, buckets summing to the measured frame (`unacc` = 0 on all 56
condition-rows of both ROMs).

| Population | Baseline idle | Baseline overruns | **Optimized idle** | **Optimized overruns** |
|---|--:|--:|--:|--:|
| player only | 2,921 | 0 | **8,025** | 0 |
| +2 NPCs | 706 | 0 | **5,812** | 0 |
| +4 NPCs | — | **20** | **3,673** | **0** |
| +6 NPCs | — | **34** | **1,255** | **0** |
| +8 NPCs | — | 34 | — | 8 |

The old method reported the baseline's worst headroom as 4,679; it is **2,921**.
The 1,758-cycle overstatement is the NMI side (1,275–1,909 per frame) plus
main-loop control flow. `M1D0A_REPORT.md` §4.

## 7. Rendering equivalence evidence

1,420 frames per comparison, identical controller script, compared every frame
immediately after OAM DMA: both nametables, both attribute tables, palette RAM,
OAM, the committed camera, the scroll shadows, PPUCTRL/PPUMASK, the streaming
cursors and counters, and the player's state. Timing and scratch excluded by
construction.

| Comparison | Graphics differ | Scalars differ | Result |
|---|--:|--:|---|
| baseline vs optimized, player only | **0** | **0** | **EQUIVALENT** |
| baseline vs optimized, +2 NPCs (deadline-clean) | **0** | **0** | **EQUIVALENT** |
| baseline vs optimized, +12 NPCs (both overrun) | **0** | **0** | **EQUIVALENT** — missed deadlines 102 vs **80** |
| **negative control**, cached column off by one tile | **1,279** | 0 | **NOT EQUIVALENT** |

The deadline-clean comparisons are the primary evidence. The overloaded case is
reported separately: it is equivalent in presentation, and the only difference
is that the optimized build misses 22 fewer deadlines.

Pixel-level seam qualification, authentic Mesen: **maximum run 4 px** across 33
measured conditions — the accepted bound is preserved.

## 8. Entity population benchmarks

`M1D0A_REPORT.md` §6.1 for the full series. Raw measured clean capacity
**2 → 6** rendered NPCs. The VRAM queue peak is unchanged at 49 of 84 at every
population and `str_overflow` is zero throughout — entity work writes OAM, not
the queue.

## 9. Capacity with the 4,500-cycle reservation retained

| # | Capacity | Baseline | **Optimized** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 2 | **6** |
| 2 | raw measured clean | 2 | **6** |
| 3 | **retaining the reservation** | **0** | **2** (margin **1,312**) |
| 4 | retaining it, mixed visible/offscreen | 0 | §10 |
| 5 | native OAM | 15 metasprites | 15 |
| 6 | **native scanline** | **4 metasprites total, player included** | 4 |
| 7 | entity table | 8 provisional | 8 |

Capacities 1 and 2 are raw CPU and **are not production rendering capacity**.
Capacity 3 is the production figure.

**Native sprite accounting, unambiguously:** four 16×16 metasprites *in total*
may share a scanline, the player being one of them. Three NPCs plus the player
is **at** the limit, not below it; four NPCs plus the player **exceeds** it.
**No population at or below four NPCs is inherently flicker-free.** A future
entity contract must handle more NPCs visible than can be safely rendered;
nothing of the sort is implemented or authorised.

## 10. Eight-active / three-rendered feasibility

| | Cycles |
|---|--:|
| Available after the reservation | 3,525 |
| Required: 8×288 + 23 + 3×948 + 5×183 | **6,086** |
| **Deficit** | **−2,561** |

**Calculated**, not measured — no benchmark configuration has eight active with
exactly three visible. The model predicted over/under-frame correctly in all
seven measured populations.

**Projection** for the next levers, recorded as a projection:

| | Cycles |
|---|--:|
| Deficit after Lever 0 | 2,561 |
| Lever 1, selective OAM parking (estimated) | −850 |
| Lever 2, world-pixel position, 8 active (estimated) | −960 |
| **Projected residual deficit** | **−751** |

Neither implemented. **The reservation was not reduced.**

## 11. Actual RAM impact

**Linked and measured**, from each build's own `ld65` map:

| | Baseline | **Optimized** | Δ |
|---|--:|--:|--:|
| Zero page | 152 | **157** | **+5** |
| Working memory | 569 | **569** | 0 |
| Committed | 1,489 | **1,494** of 2,048 | +5 |
| **Free** | 559 | **554** | −5 |

**Computed, not linked** — the eight-slot production proposal with Lever 0:
zero page 156, working 525, committed 1,449, **599 free**. It drops
`ent_state` (1 byte) and four slots × 11 arrays (44 bytes). **No eight-slot
build has been linked, and this is not described as measured.**

Stack: deepest **$01F1**, 14 bytes of 256, **margin 242** — unchanged.

## 12. Regression results

```
Ran 461 tests in 2242.500s

OK
```

**461 tests, 0 failures, 0 errors, 0 skipped, exit 0.** 444 at the M1-D.0
baseline plus 17.

**The first run failed with one failure, and it was a pinned negative result
doing its job.** `test_a_population_beyond_the_qualified_one_is_known_to_overrun`
asserted that four entities miss a deadline; Lever 0 made four
deadline-clean, so the pin failed and its own message said to re-measure and
move it. The boundary moved from four to eight, a positive counterpart was
added so it is pinned from both sides, and the final run is above.
`M1D0A_REPORT.md` §11.1.

New tests added by this assignment:

| Class | Tests | What |
|---|--:|---|
| `EmulatedStreamingCoordinateCache` | 5 | cache-versus-camera at every crossing, camera invariance during a crossing, lifetime, clobber survival, both vertical directions |
| `EmulatedCoordinateCacheNegativeControls` | 4 | palette oracle catches a wrong column; the cache-versus-camera check detects corruption; a uniformly wrong row cache is invisible in the output (a pinned limitation) |
| `EmulatedEntityStability` | 1 | the sustained NPC-inclusive run |
| `HostFrameBudgetTool` | 6 | the measurement tool's own rejection logic, including a grep against the subtraction-from-nominal regression |
| `test_four_and_six_entities_are_now_deadline_clean` | 1 | the positive half of the moved boundary |
| **total** | **17** | 444 -> **461** |

## 13. Authentic Mesen results

| Item | Checks | Failed |
|---|--:|--:|
| `world` | 103 | 0 |
| `world-player` | 72 | 0 |
| `world-scroll` | 13 | 0 |
| `world-seam` | 25 | 0 |
| `world-entities` | 100 | 0 |
| `world-timing` | 13 | 0 |
| `world-stress` | 22 | 0 |
| **total** | **348** | **0** |

Sprite limitations intact; no enhanced sprite capability used. Evidence under
`evidence/authentic/`.

## 14. Stability results

Both runs, and the player-only one is not replaced:

| | Player-only | **NPC-inclusive (2 NPCs)** |
|---|---|---|
| Frames | 36,230 | **36,232** |
| Missed deadlines | 0 | **0** |
| Refused VRAM updates | 0 | **0** |
| Refused metasprites | n/a | **0** |
| Engine errors | 0 | **0** |
| Queue peak | 69 of 84 | **59 of 84** |
| Reservation violations | n/a | **0** |
| Frames with both NPCs rendered | n/a | **22,675 (62.6%)** |
| **Row crossings with both rendered** | n/a | **1,890** |
| **Column crossings with both rendered** | n/a | **280** |

**Minimum complete-frame idle during concurrent rendering and streaming**,
instruction-level, 1,200 frames measured in thirty 40-frame bursts:

| Class | Measured | Min idle | Margin on 4,500 |
|---|--:|--:|--:|
| **ROW crossing + both rendered** | 66 | **5,980** | **+1,480** |
| COLUMN crossing + both rendered | 6 | 7,605 | +3,105 |
| any measured frame | 1,200 | 5,980 | +1,480 |
| *spare-loop proxy (advisory only)* | *36,232* | *5,600* | *+1,100* |

The row crossing carrying both NPCs is the binding class and holds the
reservation with 1,480 cycles to spare. It agrees with the independent
condition sweep's 5,812 by a different route — a 168-cycle spread.
`M1D0A_REPORT.md` §10.

## 15. Remaining limitations

1. **Production capacity with the reservation retained is 2 rendered NPCs.**
   The 8/3 target is 2,561 cycles short, and Levers 1 and 2 project 751 short.
2. **Only 1 px/frame scrolling is qualified.** Unchanged.
3. **Four metasprites per scanline, player included.** Three NPCs plus the
   player has no margin.
4. **A uniformly wrong cached coordinate is invisible in the rendered output** —
   the tile path derives source, destination and cursor from the same cache, so
   it stays self-consistent. The detector is the direct cache-versus-camera
   comparison, not the tile oracle.
5. **A hoist defect in the horizontal coordinate is invisible during vertical
   travel**, because `cam_x` is frozen then. §5.1.
6. **The palette oracle reports the accepted seam as an error at some scroll
   phases**, because it resolves quadrants rather than pixels. The existing
   player-only stability run's clean palette record is **phase luck**, not a
   stronger claim.
7. **The sampled channel cannot establish a run's minimum** — it measures ~1,200
   of 36,230 frames. The authoritative worst case is the condition sweep.
8. **Behaviour is synthetic.** No production NPC behaviour is qualified.
9. **No physical hardware qualification.** Optional M9.

## 16. Recommendation regarding Levers 1 and 2

**Proceed to 008-B (selective OAM parking) and measure it alone**, as the
revised priority sets out. Reasons from the measurements:

* It is the larger of the two remaining estimates (850 against 960 at eight
  active, but 850 is **unconditional** while Lever 2's figure scales with the
  active population and is only 240 at two).
* It touches `ms_begin`, a path M1-B and M1-C qualified, so it needs its own
  equivalence comparison — the apparatus for that now exists and is proven by
  a negative control.
* **Neither lever closes the 8/3 deficit.** 751 cycles would remain. The
  architect should decide whether the production target moves to the
  achievable figure or whether distributed row preparation is reconsidered
  later — but on the evidence, **expecting eight active with three rendered
  from localized optimization alone is not supported.**

A caution for 008-B: `ms_begin`'s 1,101 cycles park all 64 OAM entries
unconditionally, and that unconditional behaviour is what makes a forgotten
sprite impossible. A delta-parking scheme must be correct on the frame **after**
a population decreases, which is exactly the case the current code was written
to make unrepresentable. The negative control for it should reduce the
population and check the vacated slots.

## 17. Git commit identifiers

| | |
|---|---|
| Accepted M1-C release | **`9161f6c`**, tag **`m1c-complete`** — unaltered |
| M1-D.0 qualification baseline | **`320e7fd`** |
| Branch | **`m1d-streaming-optimization`**, from `320e7fd` |
| Pre-implementation investigation | **`cff4825`** |
| Implementation and qualification | see the final commit on this branch |
| Optimized ROM SHA-256 | `962721a815779d06353ac2a280e80a146eb2def945584a6cbf6e2f90e57dd9d2` |
| Baseline ROM SHA-256 | `ee9050751bab3ac8317f9e87b5702bac3778ef285f1efd59ccc9a32792400ad7` |
| Determinism | `make world-validate` — both builds byte-identical |
| Pushed or merged | **no** |
