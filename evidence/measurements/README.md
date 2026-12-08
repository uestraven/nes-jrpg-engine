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
