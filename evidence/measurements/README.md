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

The authentic Mesen evidence — 16 screenshots and the check log — is in
`../authentic/world-entities*`, alongside M1-C's.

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
