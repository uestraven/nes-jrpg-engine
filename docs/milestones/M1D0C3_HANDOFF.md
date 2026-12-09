# Assignment 008-C.3 — handoff

The six items §12 asks for. `M1D0C3_REPORT.md` carries the derivations.

**Scope delivered:** verification tooling only.
**Runtime changes: none.** No file under `src/` was touched and the
production ROM is byte-identical to the accepted 008-C.2 artifact.

---

## 1. The parallel runner implementation

`tools/gate_runner.py`, three modes:

```
python3 -I tools/gate_runner.py --list                     # the inventory
python3 -I tools/gate_runner.py --workers 4                # the gate
python3 -I tools/gate_runner.py --run ids.txt --out r.json  # one worker
```

`make test-parallel GATE_WORKERS=N`, defaulting to 4. The recipe begins
`unset JRPG_QUICK`.

**Orchestration is `subprocess.Popen` and nothing else** — no pytest, no
xdist, no plugin API, per §3's request for a straightforward mechanism. A
worker is one command line, which is also how a human reproduces one by hand.

**Three targets, all retained:** `test-quick` for development, **`test` as the
authoritative serial gate and permanent fallback**, `test-parallel` for the
full inventory. The serial gate does not delegate to the runner, and
`HostGateTargets` asserts that.

## 2. Inventory-verification evidence

**The deliverable is not a count.** A runner comparing "547 executed" against
"547 expected" passes while running one test twice and omitting another, which
is the only interesting way a parallel gate fails. So reconciliation is set
algebra over fully qualified identifiers:

| | Three full runs |
|---|---|
| Expected (discovered) | **547** |
| Executed (distinct) | **547** |
| Executions including repeats | **547** |
| **Missing** | **0** |
| **Duplicated** | **0** |
| **Unexpected** | **0** |

Every expected and executed identifier is listed in
`evidence/measurements/gate-parallel-008c3-summary.json`.

**The inventory is discovered, never declared.** A test asserts the runner
contains no integer literal equal to today's discovered count, so it updates
itself. **It grew during the assignment, as §4 anticipated** — 529 at the
008-C.2 gate, **547** now, because this assignment adds 18 tests and two
deliberate fixtures were removed. The runner picked that up unprompted.

## 3. Negative-control results

`tests/test_host_gate_runner.py` — **18 tests in 0.85 s**, none of which
schedules a stability run.

| § | Control | Result |
|---|---|---|
| 7.1 | an omitted test | **detected** — `expected − started` is exactly the omitted id |
| 7.2 | a duplicated identifier | **detected** — appears twice in the execution list |
| 7.3 | a failing test | **detected** — a real worker exits **1** and names it |
| 7.4 | an unexpected skip | **detected** — the worker exits **0** (unittest counts a skip as success) and the orchestrator fails on the skip list anyway |
| 7.5 | a crashed worker | **detected** — SIGKILL leaves **no** result file, and a missing result is never a pass |
| 7.6 | an incomplete result file | **detected** — the `complete` sentinel, plus the atomic rename that stops the shape arising |
| 7.7 | an inherited quick flag | **detected** — stripped per worker, and fatal if any worker reports having seen it |
| 5 | an artifact change | **detected** — the hash changes when the bytes do; a missing artifact hashes to `None` |
| — | **positive control** | a passing test exits 0 with empty failure and skip lists |

The positive control is load-bearing: without it every control above would be
satisfied by a runner that always reported failure.

**Three defects the controls found while being written:**

1. **My deliberate-skip fixture would have broken the gate's own zero-skips
   requirement.** A `@unittest.skip` test in `tests/` makes `make test`
   report `skipped=1`, and the companion `@unittest.expectedFailure` fixture
   exercised **nothing**, because unittest counts an expected failure as
   success. Both moved to a throwaway module the controls write into their own
   temp directory, loaded through an `--extra-path` hook that exists for them
   alone.
2. **The "no hardcoded count" check failed on its own docstring**, then on
   `rss / 1024`. It now asks whether a literal equals *today's discovered
   count*.
3. **Eight controls passed alone and errored as a class** — importing the
   synthetic module leaves a `__pycache__` **directory** and the teardown
   unlinked entries one at a time.

## 4. Actual performance measurements

| | Serial | **Parallel** |
|---|--:|--:|
| Wall clock | **3,201 s** (53.4 min) | **1,060 s** (17.7 min) |
| **Speedup** | — | **3.02×** |
| §2 objective | — | 32 min, **beaten by 14 minutes** |

| | |
|---|--:|
| Available CPUs | **8** |
| Worker concurrency | **4** |
| Worker 0 / 1 / 2 / 3 durations | **1,060.1 / 973.5 / 1,014.6 / 307.6 s** |
| Worker time spread | 752.5 s — **71% idle on the least loaded** |
| Sum of worker time | **3,356 s** vs 3,201 s serial — **4.8% more CPU work** |
| **Parallel efficiency** | **0.79** |
| Peak child RSS | **63 MiB** |

**The serial figure is reused, not re-run**, as §9 permits — it is the
008-C.2 gate, valid for the 529 tests it covered, plus 0.85 s for this
assignment's 18. The distinction is kept rather than rounded: claiming a
547-test serial gate from a 529-test run would be the exact inventory
sloppiness this assignment exists to prevent.

**An honest negative result: my attempt to improve the partition made the
gate slower.** Both partitions were measured on the full inventory.

| Partition | Buckets | Wall clock |
|---|---|--:|
| **by count — shipped** | 137/137/136/137 | **1,060 s** |
| weighted, stability = 300 short tests | 62/62/62/361 | **1,231 s** |

The weight came from serial timings — 680 s for a stability run against
~2.1 s for a short test. Under four-way contention a short test actually
costs about **3.4 s**, so the model under-predicted and over-loaded the one
worker without a stability run until it became the critical path. **A cost
model measured in one execution regime is not evidence about another** — the
same error class as timing the whole NMI handler to judge a vertical-blank
cost, and as reading a latched spare-cycle counter for the previous interval.

**A second measurement defect, in the runner's own reporting.** The
orchestrator timed each worker by `wait()`ing for them in sequence, so every
worker was reported as **1,063.9 s — the wall clock** — because by the time
the loop reached worker 1 the slowest had finished. The report showed four
perfectly balanced workers where one was idle for twelve minutes. Each worker
now times itself and that figure is authoritative; the orchestrator's
observation is kept only as a labelled upper bound. **This is what found the
load imbalance above**, and on the buggy figures the handoff would have
claimed a well-balanced gate.

## 5. Artifact identity

| | |
|---|---|
| Production ROM, before and after **every** run | **`d2b6612da0758edb70d7ca420a713289e80aa291daffc1ccdf5221b3f2aac958`** |
| Artifacts hashed | `jrpg-engine-demo.{nes,map,dbg}`, `m0-diagnostics.{nes,map,dbg}` |
| Changed during any run | **none** |
| Files under `src/` changed by this assignment | **none** |
| Built once before verification | yes — the target's `build` dependency; **the runner never invokes make** |

**Shared mutable state, audited (§5):** `tempfile` users are per-process safe;
`build/generated/_test_bad{,2,3}.tiles` and `build/bench-states-probe.inc` are
fixed paths each touched by **exactly one** test — **safe only because no test
runs twice**, which ties that guarantee to the duplicate check rather than
leaving it independent, and is written into the runner's docstring so the next
person changing the partitioner sees the coupling. No test writes the ROM, map
or debug file; none invokes the build; each worker gets its own `TMPDIR` and
runs with `cwd=REPO`.

## 6. Known limitations

1. **One worker idles 71% of the run.** Closing it needs a contention-aware
   cost model, and the obvious model made the gate 16% slower. ~90 s of
   headroom against an objective already beaten by 14 minutes.
2. **The speedup is sublinear and will stay so.** Efficiency 0.79 at four
   workers on eight CPUs, and the hard floor is one stability run. Even a
   perfect partition could not take the gate much below twelve minutes
   without shortening those runs, which §11 forbids.
3. **No real regression has yet passed through the parallel path.** The tree
   has been green throughout; the negative controls use synthetic failures,
   which is a weaker claim and is labelled as one. **The first genuine failure
   the parallel gate reports should be reproduced serially before being
   believed.**
4. **Inventory equivalence with the serial gate is an argument, not a
   measurement.** Both call `unittest discover` over `tests/` with the same
   top-level directory, so they enumerate identically by construction — but
   the two have only been compared at 529 against 547 with the 18-test
   difference accounted for by hand.
5. **`--extra-path` is a deliberate hole in worker import isolation**, for the
   negative controls alone.
6. **No worker-level timeout.** A hung worker hangs the gate rather than
   failing it. The serial gate has the same property, so it is not a
   regression — but a deadlock appears as a gate that never returns rather
   than one that fails closed.
7. **Per-worker runtimes are self-measured.** The orchestrator cannot time a
   worker by waiting for it; see item 4 of §4 above.

## 7. Git commit identifiers

| | |
|---|---|
| M1-C completion tag | **`m1c-complete`** at `9161f6c` — unaltered |
| Owner-accepted M1-C release ROM | `56bb22b5…` — not overwritten |
| **Accepted 008-C.2 runtime baseline** | **`012b318`**, ROM `d2b6612d…` |
| M1-D.0 acceptance record | `74e54c1` |
| Branch | **`m1d-behaviour-cache`** — local |
| 008-C.3 implementation | **`0e8f07d`** |
| 008-C.3 handoff | **`a09678e`** |
| Pushed or merged | **no** |
