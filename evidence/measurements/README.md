# M1-D.0 measurement evidence

Preserved under Assignment 008's *Preliminary Architecture Response* item 2:
"preserve the benchmark implementation and all measurement evidence."

These are the raw outputs the tables in `docs/milestones/M1D0_REPORT.md` and
`docs/milestones/M1D0_STREAMING_ANALYSIS.md` are built from. They are kept
verbatim, including the figures that were later superseded, because a report
that cannot be checked against its own inputs is not evidence.

| File | Produced by | What it establishes |
|---|---|---|
| `resource-baseline.txt` | `python3 -I tools/measure_entities.py --frames 40` | static RAM allocation; per-routine main-thread cycles over five conditions; the fixed/per-entity split inside `player_draw`; stack depth from reset through the first scene load; OAM occupancy |
| `benchmark-populations.txt` | `python3 -I tools/benchmark_entities.py` | the §13 comparative table: eight populations × seven movement conditions, with worst frame, headroom, entity costs, vblank, queue peak, OAM, sprites per scanline, missed deadlines and refusals |
| `benchmark-populations.json` | the same run, `--json` | the same results machine-readable |
| `stream-row-decomposition.txt` | `python3 -I tools/profile_stream_row.py --runs 4` | exclusive cycle time inside `stream_row` and `stream_column`, grouped into row preparation, coordinate arithmetic, attribute processing and queue construction. The parts sum to 100% |

### Added by Assignment 008-A (the Lever 0 coordinate hoist)

| File | Produced by | What it establishes |
|---|---|---|
| `stream-row-decomposition-baseline.txt` | `profile_stream_row.py` on `320e7fd` | the row crossing before the hoist: 21,952 cycles, 4,723 of them coordinate arithmetic |
| `stream-row-decomposition-optimized.txt` | the same tool on the optimized build | after: 16,846 cycles, 198 coordinate arithmetic. Row preparation and queue construction unchanged to the cycle |
| `frame-budget-baseline.txt` | `frame_budget.py` on `320e7fd` | complete-frame accounting, every cycle charged. Worst headroom **2,921**, not the 4,679 the old method reported |
| `frame-budget-optimized.txt` / `.json` | the same tool on the optimized build | worst headroom **8,025**; four and six NPCs deadline-clean where the baseline overran |
| `rendering-equivalence.txt` | `compare_streams.py` | 1,420 frames per comparison at three populations, all EQUIVALENT, plus the off-by-one negative control at 1,279 of 1,420 frames differing |
| `regression-suite-008a.txt` | `make test` | the full 461-test run, verbatim |

The authentic Mesen evidence — 16 entity screenshots, the seam log and the
check logs for all seven world items — is in `../authentic/world-*`, alongside
M1-C's.

## Two measurement methods, and which to cite

**Complete-frame accounting (`frame_budget.py`) is authoritative for any CPU
budget or capacity claim.** It charges every cycle in a frame — the NMI
handler, interrupt entry, OAM DMA, queue consumption, input polling, the audio
tick, the main thread and the scheduler — and the buckets sum to the measured
frame. Headroom is the measured idle bucket, never a nominal constant minus a
sum.

**Exclusive profiling (`profile_stream_row.py`) is for attribution, not
budgets.** It says where the time inside a routine goes; it excludes
interrupt-contaminated samples by design, which makes it unsuitable for a
statement about a whole frame.

**The ROM's spare-loop counter is advisory and asserts nothing.** It is latched
by the NMI for the previous interval and produced three false reservation
violations during 008-A. `../../docs/milestones/M1D0A_REPORT.md` §7.1.

## Three things to know when reading these

**The counters in `benchmark-populations.txt` are reset between conditions.**
An earlier run did not reset them, so every row inherited the previous one's
missed deadlines and the table read as though the damage grew with population.
Only the corrected run is preserved here. `M1D0_REPORT.md` §2a.

**Rows marked `!` missed a frame deadline, and their worst-frame figure is not
trustworthy.** Once a deadline is missed the main loop and the NMI are no
longer in step, so the profiler's frame boundaries stop corresponding to real
frames and the measured cost understates. `M1D0_REPORT.md` §11c reconciles
those rows against the marginal cost model, which is the better figure for
them.

**`resource-baseline.txt` reports a "SUM OF WORSTS" per condition.** That is a
sum of per-routine worsts, which may come from different frames; it is not the
worst actual frame. Where the two differ, cite the frame figure from
`benchmark-populations.txt`. They agree to within 0.3% because one routine
dominates.

## Reproducing

All three tools are read-only — they drive the ROM through the controller and
read emulator state, and none writes memory, patches the ROM or injects state.
They need `make world` first, and they are deterministic given the same ROM.

```
make world
python3 -I tools/measure_entities.py --frames 40
python3 -I tools/benchmark_entities.py --json /tmp/bench.json
python3 -I tools/profile_stream_row.py --runs 4
python3 -I tools/container/qualify.py --out build/evidence --only world-entities
```

Added by 008-C.1, all read-only and deterministic given the same ROM:

```
python3 -I tools/frame_budget.py --states 8,9
python3 -I tools/measure_mixed_capacity.py --state 9
python3 -I tools/profile_entity_update.py --state 9
python3 -I tools/measure_lever4.py --state 9
```

`measure_lever4.py` measures only what exists: the cycles `def_byte_beh`
spends now, the calls, and the callers, read off the stack. The replacement
cost it prints is **calculated** from the instruction that would replace a
call and is labelled CALCULATED in its own output. No cache is implemented
and none is patched in.

### Added by Assignment 008-C.1 (the benchmark correction and the moving baseline)

| File | Produced by | What it establishes |
|---|---|---|
| `frame-budget-state9.txt` / `.json` | `frame_budget.py --states 8,9` | the corrected moving-entity baseline: worst complete-frame idle **3,517** at eight active with three rendered, a **983-cycle** deficit on the 4,500 reservation |
| `mixed-capacity-state9.txt` | `measure_mixed_capacity.py --state 9` | every frame of the route classified by its own interval's crossing kind, active, visible, rendered, moving and OAM-occupancy change, with overruns and incomplete samples disclosed rather than absorbed |
| `entity-decomposition-state9.txt` / `.json` | `profile_entity_update.py --state 9` | exclusive per-routine cost over 280 frames, every instruction charged to the innermost named routine. This is what found Lever 4: `def_byte_beh` at **86 cycles × 3,713 calls**, **55% of the whole update path**, where no whole-routine figure showed it at all |
| `lever4-binding-frame.txt` / `.json` | `measure_lever4.py --state 9` | idle and lookup cost **from the same interval** on every frame — 3,517 idle with 1,378 of lookup on the worst binding frame — so the projection is not assembled from two different frames. Also the caller split, read off the stack at each call |

**Why the pre-008-C.1 CPU evidence is retained but superseded.** `can_step`
compared the raw `mt_flags` byte, so **no benchmark NPC ever moved** through
M1-D.0, 008-A and 008-B. The population, OAM, sprite-per-scanline and VRAM
figures of that period are unaffected; the per-entity CPU costs, capacities and
deficits describe stationary entities and are superseded by the state-9
baseline. The files are kept because a report that cannot be checked against
its own inputs is not evidence — including the inputs that turned out to
measure the wrong thing.

**The 867-cycle deficit is superseded, not corrected.** It was a real
measurement of a real workload; that workload simply was not the one the
capacity claim was about. **983 is the figure to cite.**

**Two numbers for one workload, and which to cite.** The seven-condition sweep
and the 440-frame classified route measure the same thing by different routes
and do not agree exactly: state 9 is **3,628** by the sweep and **3,517** by
the route; state 8 is **3,659** and **3,633**. The route is worse in both
cases and is cited. The sweep's state-8 figure reproduces 008-B's exactly,
which is the evidence that the disagreement is route coverage and not method.

**`measure_entities.py` and `benchmark_entities.py` were two populations short
and `frame_budget.py` crashed on state 9.** All three carried their own copy of
the benchmark label list. The count now comes from `maplib.bench_labels()`,
which reads `ENT_BENCH_STATES` from the assembly source. The fourth duplicated
ROM constant in this project to produce a wrong result.

### Added by Assignment 008-C.2 (Lever 4, behaviour-definition caching)

| File | Produced by | What it establishes |
|---|---|---|
| `frame-budget-008c2.txt` | `frame_budget.py --states 2,3,4,5,6,7,8,9` | the re-measured population series; eight distributed and twelve crowded are deadline-clean, twelve distributed is not |
| `frame-aligned-008c2.txt` / `.json` | `compare_frame_budget.py --state 9` | the two binding-frame identities and the frame-aligned net saving distribution — min +909, median +1,263, max +1,460 over 280 frames measured on BOTH builds |
| `synchronized-008c2.txt` / `.json` | `measure_synchronized.py --state 9` | the representative co-occurrence frequencies, and the instrumented upper bounds including the one shortfall (eight simultaneous decisions on a row crossing, −567) |
| `sustained-moving-008c2.txt` | `make test` / the targeted run of `EmulatedMovingEntityStability` | the 36,232-frame sustained qualification, verbatim, including the four four-rendered reservation violations |
| `mesen-authentic-008c2.txt` | `tools/container/qualify.py` | 7 items, 382 authentic checks, 0 failed |

**Two figures for the same workload, and which to cite.** Three
independently measured representative routes give the worst three-rendered
frame as **4,846 (+346)** (the 440-frame classified route), **4,846 (+346)**
(`measure_synchronized`) and **4,571 (+71)** (the 36,232-frame sustained
run's 343 measured three-rendered frames). All three are measured; the spread
is how much of the map each route covers, not measurement noise. **Cite
+71** — the lowest, and the one to plan against.

**Why the frame-aligned saving and the workload improvement differ.** The
improvement in the workload minimum is +1,432 and is the difference between
two DIFFERENT frames, because the binding frame moved when the cache landed.
The frame-aligned net saving is measured on the same frame of the same route
on both builds and has a distribution. Assignment 008-C.2's preliminary
acceptance §1 requires the two be kept apart; `compare_frame_budget.py`
reports both and names both binding frames.

### Added by Assignment 008-C.3 (parallel qualification infrastructure)

| File | Produced by | What it establishes |
|---|---|---|
| `gate-parallel-008c3.txt` | `make test-parallel` | the shipped configuration: 547 tests, 0 failures, 0 errors, 0 skips, inventory reconciled, artifacts unchanged, **1,060 s** against the serial gate's 3,201 s |
| `gate-parallel-008c3-summary.json` | the same run | **every expected and executed test identifier**, the per-worker durations, and the before/after ROM hashes. This is the inventory-equivalence evidence; the text report is a summary of it |
| `gate-parallel-008c3-weighted-summary.json` | the same tool with `STABILITY_WEIGHT` sizing the buckets | **the negative performance result**: 1,231 s, 16% slower than dealing by count |

**Why the weighted partition is preserved.** It is a measurement that
disproved a plausible design, and the reason generalises: the weight was
derived from serial timings, and a short test costs about 60% more under
four-way contention than it does serially. A cost model measured in one
execution regime is not evidence about another — the same error class as
timing the whole NMI handler to judge a vertical-blank cost
(`FRAME_TIMING.md`) and as reading the latched spare-cycle counter for the
previous interval (`M1D0A_REPORT.md` §7.1).

**The serial reference is reused rather than re-run**, as 008-C.3 §9 permits:
`regression-gate-008c2.txt` is the 529-test serial gate, and this
assignment's own 18 tests were confirmed serially in 0.85 s. The 547-test
serial figure of 3,201 s is those two added, and is labelled as such rather
than presented as one run.
