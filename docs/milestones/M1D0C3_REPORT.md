# Assignment 008-C.3 — parallel qualification infrastructure

**Verification tooling only.** No NES runtime source was touched and the
candidate ROM is byte-identical to the accepted 008-C.2 artifact.

| | |
|---|---|
| Immutable runtime baseline | **`012b318`** — 008-C.2, accepted under Outcome B |
| Required ROM SHA-256 | **`d2b6612da0758edb70d7ca420a713289e80aa291daffc1ccdf5221b3f2aac958`** |
| Branch | `m1d-behaviour-cache` |

---

## 1. Why a test count is not the deliverable

The obvious implementation partitions the suite, runs the parts, and compares
"547 executed" against "547 expected". **That runner passes while running one
test twice and omitting another**, and it is the only interesting failure mode
a parallel gate has — because a dropped test turns a red gate green and
nothing else in the system would notice.

So the inventory is a **set of fully qualified test identifiers**, discovered
dynamically, and reconciliation is set algebra:

```
missing    = expected − executed           -> FAIL
unexpected = executed − expected           -> FAIL
duplicated = any id executed more than once -> FAIL
```

**The inventory is never declared.** §4 forbids another hardcoded
population-style constant, and this project has had **five** separate defects
from exactly that: `ENT_BENCH_STATES` in the tests, the sprite clipping
threshold, the M1-A attribute byte, the population label lists in three
measurement tools, and the Mesen entity script's own state count. A test
asserts that the runner contains no integer literal equal to the current
discovered count, so the check updates itself as the suite grows.

**It grew during the assignment, exactly as §4 anticipated:** 529 tests at the
008-C.2 gate, **547** now — `tests/test_host_gate_runner.py` adds 18 and two
deliberate fixtures were removed. The runner picked that up without being
told.

---

## 2. Execution architecture — §3

Three targets, all retained:

| Target | What it is |
|---|---|
| `make test-quick` | development verification; skips the three stability runs and says so |
| **`make test`** | **the authoritative serial qualification gate, and the permanent fallback** |
| `make test-parallel` | the full inventory across `GATE_WORKERS` processes |

**The serial gate is not replaced and does not delegate.** `HostGateTargets`
asserts it still runs `unittest discover` directly and does **not** mention
`gate_runner` — so when a parallel run fails there is always an independent
way to reproduce it.

**Orchestration is `subprocess.Popen` and nothing else.** §3 asks for a
straightforward mechanism rather than a test-framework dependency: no pytest,
no xdist, no plugin API. A worker is `python3 -I tools/gate_runner.py --run
ids --out result.json`, which is also exactly how a human reproduces one
worker by hand.

**Concurrency is configurable** — `make test-parallel GATE_WORKERS=8`, or
`--workers`, or the `GATE_WORKERS` environment variable.

### 2.1 Partitioning, and why it is explicitly not a correctness concern

The three stability runs are placed in different workers, found **from the
`skip_if_quick` guard** rather than from a copied list of three names — the
guard is what defines "long" in this project, so it is the single source of
truth. The list it produces is a deliberate superset: six tests are
quick-guarded, three of them being the stability runs and three being cheap
`HostRunTiers` checks.

The remainder is dealt to the lowest-weighted bucket, where a stability run
counts as **300** short tests (measured: ~680 s against ~2.2 s).

**Nothing about correctness depends on the split being good.** A bad weight
costs wall clock and shows up in the per-worker runtimes the report prints.
Correctness comes from the reconciliation in §1.

---

## 3. Artifact isolation — §5

**The ROM is built once, before verification, by the `test-parallel` target's
`build` dependency. The runner never invokes make.** All six shared artifacts
are hashed before the workers start and again after they finish, and any
change fails the gate:

`jrpg-engine-demo.nes` · `.map` · `.dbg` · `m0-diagnostics.nes` · `.map` ·
`.dbg`

### 3.1 The shared mutable state audit

| What | Finding |
|---|---|
| `tests/test_tool_transport.py`, two tests in `test_host_world.py` | `tempfile` — per-process safe |
| `build/generated/_test_bad{,2,3}.tiles` | **fixed paths**, each written and unlinked by **exactly one** test |
| `build/bench-states-probe.inc` | **fixed path**, one test |
| The ROM, map and debug files | **no test writes any of them** |
| The build | **no test invokes it** |
| `subprocess` users | three — `git rev-parse`, `make -n`, and one cheap nested unittest selection. All read-only |
| Working directory | every worker runs with `cwd=REPO`, as the serial gate does |
| Environment | `JRPG_QUICK` stripped per worker; `TMPDIR` set per worker |

**The fixed paths are safe only because no test runs twice**, which is the
duplicate check of §1. That makes the two requirements connected rather than
independent, and it is written down in the runner's own docstring so the next
person changing the partitioner knows the coupling exists.

---

## 4. Fail-closed behaviour — §6

The gate fails on **any** of:

| Condition | How it is detected |
|---|---|
| a test failure | the worker's `failures` list |
| a test error | the worker's `errors` list |
| **an unexpected skip** | the worker's `skipped` list — **unittest calls a skipped run successful**, so the exit code alone cannot catch this |
| a worker exiting non-zero | `Popen.wait()` |
| a crashed worker | **no result file** — and a missing result is never a pass |
| an incomplete result | the `complete` sentinel, written only after the run returns, with the file renamed into place **atomically** so a partial can never be visible |
| a worker that saw the quick flag | each worker records the `JRPG_QUICK` it observed; a non-`None` value is fatal |
| a worker that started fewer tests than it was given | `requested − started` per worker |
| an inventory that does not reconcile | the set algebra of §1 |
| **an artifact changing during the run** | before/after SHA-256 of all six |

**Quick-tier skipping is disabled in two independent places**: the
`test-parallel` recipe begins `unset JRPG_QUICK`, and the orchestrator strips
it from each worker's environment *and* fails if any worker reports having
seen it. Either alone would do; both are there because this is the exact hole
008-C.2 §17 found in the serial gate, where the gate merely failed to *set*
the variable and silently inherited it.

---

## 5. Runner negative controls — §7

`tests/test_host_gate_runner.py`, **18 tests in 0.85 seconds**. §7 requires
they not re-run the sustained suite, so none of them does; the expensive
tests are never scheduled.

| § | Control | Detected by |
|---|---|---|
| 7.1 | a deliberately omitted test | `expected − started` is exactly the omitted id |
| 7.2 | a duplicated identifier | the id appears twice in the execution list |
| 7.3 | **a failing test** | a real worker over a genuinely failing test exits **1**, records `wasSuccessful: false`, and names it |
| 7.4 | **an unexpected skip** | a real worker over a genuinely skipping test exits **0** — and the orchestrator fails on the skip list anyway |
| 7.5 | a crashed worker | SIGKILL leaves **no** result file |
| 7.6 | an incomplete result file | the missing `complete` sentinel, plus the atomic rename that prevents the shape arising |
| 7.7 | an inherited quick flag | the worker records what it saw; the orchestrator strips and then fails on it |
| 5 | an artifact change | the hash changes when the bytes do, and a missing artifact hashes to `None` |
| — | **a positive control** | the same machinery over a passing test exits 0 with empty failure and skip lists |

The positive control matters: without it, every control above would be
satisfied by a runner that always reported failure.

### 5.1 Three defects the controls found while being written

**1. My own deliberate-skip fixture would have broken the gate's zero-skips
requirement.** A `@unittest.skip` test living in `tests/` makes `make test`
report `skipped=1` — and a gate that reports a skip is not a gate. The
companion `@unittest.expectedFailure` fixture was worse: unittest counts an
expected failure as success, so it exercised **nothing**. Both now live in a
throwaway module the controls write into their own temp directory, loaded
through an `--extra-path` hook that exists for them alone and says so.

**2. The "no hardcoded count" check failed on its own docstring**, which
discusses the number the code must not contain, and then on `rss / 1024`,
which is a unit conversion. It now asks the only precise question — is there a
literal equal to *today's discovered count* — and updates itself.

**3. Eight controls passed alone and errored as a class.** Importing the
synthetic module leaves a `__pycache__` **directory**, and the teardown
unlinked entries one at a time. Per-test directories removed with `rmtree`
now.

---

## 6. Performance qualification — §9

### 6.1 Host resources

| | |
|---|--:|
| Available CPUs | **8** (`os.sched_getaffinity`) |
| Worker concurrency | **4**, the `GATE_WORKERS` default |
| Peak child RSS | **64–95 MiB** summed over workers, as the kernel reports it |

Four workers on eight CPUs deliberately leaves headroom: each worker is a
pure-Python 6502 emulator and the host also runs the orchestrator.

### 6.2 Serial reference

**Reused, not re-run.** §9 permits reusing valid serial evidence, and the
008-C.2 gate is valid for the 529 tests it covered:

```
Ran 529 tests in 3199.868s          (make test, JRPG_QUICK=1 inherited)
OK
```

**The 18 runner tests of this assignment were not in that run.** They were
confirmed serially in **0.85 s**, so the serial reference for the current
547-test inventory is **3,200 s + 0.9 s ≈ 3,201 s**. The distinction is kept
rather than rounded away: claiming a 547-test serial gate from a 529-test run
would be exactly the inventory sloppiness this assignment exists to prevent.

### 6.3 Two partitions, both measured on the full inventory

| Partition | Buckets | Worker durations (s) | Wall clock |
|---|---|---|--:|
| **by count** | 137/137/137/136 | 1,064 · 985 · 1,008 · **325** | **1,064 s** |
| weighted, stability = 300 short tests | 62/62/62/361 | 708 · 730 · 741 · **1,231** | **1,231 s** |

**The weighted partition is slower, and the reason generalises.** Its weight
came from serial timings — 680 s for a stability run against ~2.1 s for a
short test. Under four-way contention a short test actually costs about
**3.4 s** (worker 3: 1,231 s for 361 tests). The parallel run performs about
**7% more total CPU work** than the serial one — 3,410 s of worker time
against 3,200 s serial — and its parallel efficiency is **0.69**. **A cost
model measured under serial execution does not transfer to a contended
parallel one**, and using it over-loaded the single worker that had no
stability run until it became the critical path.

So the shipped partition deals by count. That is the measured-best of the two,
not the a priori obvious one.

### 6.4 The shipped configuration, measured

```
VERDICT: PASS -- 547 tests, 0 failures, 0 errors, 0 skips,
                 inventory reconciled, artifacts unchanged
```

| | |
|---|--:|
| Tests expected / executed | **547 / 547** |
| Passed / failed / errored / skipped | **547 / 0 / 0 / 0** |
| Missing / duplicated / unexpected | **0 / 0 / 0** |
| Worker 0 | 137 tests, **1,060.1 s** |
| Worker 1 | 137 tests, **973.5 s** |
| Worker 2 | 136 tests, **1,014.6 s** |
| Worker 3 | 137 tests, **307.6 s** |
| **Total wall clock** | **1,060.3 s** |
| Worker time spread | 752.5 s — **71% idle on the least loaded** |
| Sum of worker time | 3,355.8 s |
| **Parallel efficiency** | **0.79** |
| Peak child RSS | 63 MiB |
| ROM SHA-256, before and after | `d2b6612d…` — **unchanged** |

Verbatim in `evidence/measurements/gate-parallel-008c3.txt`; the machine-
readable summary, including every expected and executed identifier, is in
`gate-parallel-008c3-summary.json`.

### 6.5 Speedup

| | Serial | **Parallel** |
|---|--:|--:|
| Wall clock | **3,201 s** (53.4 min) | **1,060 s** (17.7 min) |
| **Speedup** | — | **3.02×** |
| Objective (§2) | — | 32 min — **beaten by 14 minutes** |

**Resource contention, quantified.** The parallel run spends **3,356 s** of
worker CPU time against the serial gate's **3,201 s** — about **4.8% more
total work** for the same tests. That overhead is the contention cost of four
pure-Python emulators sharing eight CPUs, and it is why efficiency is 0.79
rather than 1.0. The weighted partition of §6.3 spent 3,410 s, about 6.6%
more, because its longer critical path kept four workers contending for
longer.

---

## 7. Known limitations

1. **One worker idles for 71% of the run** — 307.6 s against the critical
   path's 1,060.1 s. Dealing by count gives the worker without a stability
   run far too little to do. Closing it needs a contention-aware cost model,
   and the weighted attempt of §6.3 shows that is not as simple as it looks:
   the obvious model made the gate 16% slower. Recorded rather than papered
   over — the report prints the per-worker spread and the parallel efficiency
   on every run, so the imbalance is visible without anyone going looking.
2. **The speedup is sublinear and will stay so.** Parallel efficiency is
   **0.79** at four workers on eight CPUs, and the hard floor is one
   stability run — about **1,000 s** including its share of short tests, or
   **680 s** for the stability test alone — no matter how many workers there
   are. Even a perfect partition across eight workers could not take the gate
   much below twelve minutes without shortening those runs, which §11
   forbids.
3. **Per-worker runtimes are each worker's own measurement**, taken inside
   the worker and read from its result file. The orchestrator cannot time a
   worker by waiting for it in turn — see §8.
4. **The parallel gate has not been demonstrated to catch a regression that
   the serial gate catches.** Both report the same 547 identifiers and the
   same zero failures on a passing tree; no run has yet had a real failure
   pass through the parallel path. The negative controls exercise the
   runner's detection with synthetic failures, which is a weaker claim and is
   stated as one.
5. **Inventory equivalence is asserted against discovery, not against the
   serial gate's own count.** Both run `unittest discover` over `tests/` with
   the same top-level directory, so they enumerate identically by
   construction — but that is an argument, not a measurement, and the two
   have only been compared at 529 (serial) against 547 (parallel) with the
   18-test difference accounted for by hand.
6. **`--extra-path` exists for the negative controls alone.** It is a
   deliberate hole in the worker's import isolation, used only to load a
   throwaway module that must not live in `tests/`. Nothing else may use it.
7. **No worker-level timeout.** A hung worker hangs the gate rather than
   failing it. The serial gate has the same property, so this is not a
   regression, but it means a deadlock shows up as a gate that never returns
   instead of one that fails closed.

---

## 8. Two measurement defects found in this assignment's own tooling

Both recorded because the figures they produced were plausible and wrong,
and the second would have reached the handoff.

### 8.1 The orchestrator could not time its own workers

The first version computed `time.time() - start` for each worker after
`wait()`ing for them **in sequence**. The waits return in order, so by the
time the loop reached worker 1 the slowest worker had already finished, and
**every worker was reported as 1,063.9 s — the wall clock.** The report
showed four perfectly balanced workers.

The true durations, recovered from the workers' own result files, were
**1,064 / 985 / 1,008 / 325 s**: one worker idle for twelve minutes. Each
worker now times itself and that figure is authoritative; what the
orchestrator observes is kept only as a labelled upper bound.

**This is what found the load imbalance of §6.3.** Had the handoff gone out on
the buggy figures it would have claimed a well-balanced gate.

### 8.2 A cost model from the wrong regime

§6.3 in full. The weight was derived honestly from measured serial timings
and was still wrong, because the quantity it predicted is 60% larger under
contention. The lesson for this project's measurement practice: **a timing
measured in one execution regime is not evidence about another**, which is
the same error class as timing the whole NMI handler to judge a vertical-blank
cost, and as reading a latched spare-cycle counter for the previous interval.

---

## 9. Artifact identity and runtime immutability — §4, §11

| | |
|---|---|
| Committed changes since the accepted **`012b318`** | `CLAUDE.md`, `docs/milestones/M1D0_CLOSURE.md` — **documentation only** |
| Added by this assignment | `tools/gate_runner.py`, `tests/test_host_gate_runner.py`, a `Makefile` target, this report, evidence |
| **Files under `src/` changed** | **none** |
| Production ROM SHA-256, before and after every parallel run | **`d2b6612d…`** — the accepted 008-C.2 artifact, unchanged |

**No deterministic re-verification was run, deliberately.** 008-C.2's
acceptance §4 says not to repeat completed deterministic verification unless
the qualified ROM changes, and §4 of this assignment requires only that the
candidate ROM stay byte-identical — which the runner's before-and-after
hashes establish on every run against the accepted value. `make test-parallel`
depends on `build`, which builds the **diagnostic** ROM; the production ROM is
the untouched 008-C.2 artifact.

*Incidental, recorded so it is not mistaken for a finding:* the diagnostic ROM
is `4bdb50c6…` where the M0 release package holds `9f095733…`. That difference
comes from M1-era changes to `src/boot/reset.s` and
`src/diagnostics/app_entry.s`, committed long before this assignment. The M0
release package itself is untouched.

---

## 10. Against §10's acceptance criteria

§10 permits the parallel gate to replace the serial one in ordinary milestone
qualification **only after** demonstrating complete test-inventory
equivalence and fail-closed behaviour.

| Criterion | Status |
|---|---|
| Complete test-inventory equivalence | **Demonstrated for the discovered inventory** — 547 expected, 547 executed, 0 missing, 0 duplicated, 0 unexpected, on three separate full runs. **Not** demonstrated against the serial gate's own enumeration as a measurement: both call `unittest discover` over `tests/` with the same top-level directory, so they enumerate identically by construction, but that is an argument. The serial gate has executed 529 of the 547; the other 18 are this assignment's own tests, confirmed serially in 0.85 s |
| Fail-closed behaviour | **Demonstrated** — ten fatal conditions, seven §7 negative controls plus a positive control, 18 tests in 0.85 s |
| Serial gate preserved | **Yes, permanently.** `HostGateTargets` asserts it still runs the suite directly and does not delegate to the runner |

**Recommendation.** The parallel gate is suitable as the ordinary
qualification path, with the serial gate retained as the reference and used
whenever a parallel run fails or a result is doubted. The one gap worth the
architect's attention is limitation §7.4: **no real regression has yet passed
through the parallel path**, because the tree has been green throughout. The
first genuine failure it reports should be reproduced serially before being
believed — not because the runner is suspected, but because that is the only
way the equivalence claim gets tested against a failure rather than a
success.
