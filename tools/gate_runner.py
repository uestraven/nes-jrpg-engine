#!/usr/bin/env python3
"""Parallel qualification gate: the full regression inventory, across processes.

    python3 -I tools/gate_runner.py --workers 4          # the parallel gate
    python3 -I tools/gate_runner.py --list               # the canonical inventory
    python3 -I tools/gate_runner.py --run ids.txt --out r.json   # one worker

Assignment 008-C.3. The serial gate (`make test`) stays authoritative and is
never replaced by this; it is the reference and the diagnostic fallback.

WHY THIS EXISTS. Three tests of 529 are two thirds of the gate's 54 minutes:
the player-only, two-NPC and moving eight-active stability runs, each 36,230
frames of a Python 6502 emulator. They are independent and read-only on the
ROM, so they can run beside each other and beside everything else.

WHY A TEST COUNT IS NOT ENOUGH, and this is the whole design constraint. A
runner that partitioned the suite and compared "529 run" against "529
expected" would pass while running one test twice and omitting another. So
the inventory is a SET OF FULLY QUALIFIED TEST IDENTIFIERS, discovered
dynamically, and reconciliation is set algebra:

    missing    = expected - executed      -> FAIL
    unexpected = executed - expected      -> FAIL
    duplicated = ids executed more than once -> FAIL

FAIL-CLOSED, which means a missing answer is never a passing answer. The gate
fails if any worker reports a failure, an error, an unexpected skip, exits
non-zero, crashes, leaves no result file, leaves an incomplete one, or
reports an inventory that does not reconcile. Each worker writes its result
to a temporary file and renames it into place only after the run finishes, so
a crashed worker cannot leave a plausible-looking partial.

THE ROM IS BUILT ONCE AND NEVER REBUILT. Its SHA-256 is taken before the
workers start and again after they finish, and a change between the two fails
the gate. No worker may rebuild anything -- the runner never invokes make.

SHARED MUTABLE STATE, audited for 008-C.3 §5:

  * `tests/test_tool_transport.py` and two tests in `test_host_world.py` use
    `tempfile`, which is per-process safe.
  * `build/generated/_test_bad{,2,3}.tiles` and
    `build/bench-states-probe.inc` are FIXED paths in the shared build
    directory, each written and unlinked by exactly one test. They are safe
    only because no test runs twice -- which is what the duplicate check
    above guarantees, so the two requirements are connected rather than
    independent.
  * No test writes the ROM, the map or the debug file. No test invokes the
    build. The three subprocess users run `git rev-parse`, `make -n` and one
    cheap nested unittest selection, all read-only.
  * Each worker gets its own TMPDIR, so any library temp use is separated
    even where a test did not ask for it.
"""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
TESTS = REPO / "tests"
ROM = REPO / "build" / "jrpg-engine-demo.nes"

# How heavily a stability run counts when choosing which bucket gets the
# first short tests. It ORDERS the buckets; it does not size them -- see the
# note in `partition` for why weighting by size made the gate slower.
STABILITY_WEIGHT = 300.0

# The artifacts every worker shares and none may touch.
ARTIFACTS = [
    REPO / "build" / "jrpg-engine-demo.nes",
    REPO / "build" / "jrpg-engine-demo.map",
    REPO / "build" / "jrpg-engine-demo.dbg",
    REPO / "build" / "m0-diagnostics.nes",
    REPO / "build" / "m0-diagnostics.map",
    REPO / "build" / "m0-diagnostics.dbg",
]


def _prepare_path():
    """Put tests/ and tools/ on sys.path, as `discover -t tests` does.

    Needed because this script runs under -I, which removes the script's own
    directory and the working directory from sys.path.
    """
    for p in (str(TESTS), str(HERE)):
        if p not in sys.path:
            sys.path.insert(0, p)


def discover_inventory(tests_dir=None):
    """Every test id in the suite, as a list in discovery order.

    THE CANONICAL INVENTORY. Discovered, never declared: §4 forbids another
    hardcoded population-style constant, and this project has had five
    separate defects from exactly that.
    """
    root = pathlib.Path(tests_dir) if tests_dir else TESTS
    _prepare_path()
    if tests_dir and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    loader = unittest.TestLoader()
    suite = loader.discover(str(root), top_level_dir=str(root))
    ids = []

    def walk(s):
        for item in s:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                ids.append(item.id())
    walk(suite)
    if loader.errors:
        raise SystemExit(
            "FATAL: test discovery itself reported errors, so the inventory "
            "cannot be trusted:\n" + "\n".join(str(e) for e in loader.errors))
    return ids


def quick_guarded_ids(ids, tests_dir=None):
    """The tests behind the quick-tier guard, found from the guard itself.

    NOT A HARDCODED LIST OF NAMES. A copied list of three names would be the
    sixth duplicated-constant defect in this project, so the guard is the
    source of truth: a test is quick-guarded if its body calls
    `support.skip_if_quick`.

    THIS IS A SUPERSET OF "LONG", AND DELIBERATELY SO. Six tests are
    quick-guarded: the three 36,230-frame stability runs, and three cheap
    `HostRunTiers` tests that are guarded or that mention the guard. Spreading
    a cheap test across workers costs nothing, and the alternative -- naming
    the three expensive ones -- is the duplication this avoids.

    The three stability runs come FIRST in this list, because the files are
    walked in sorted order and `test_emulated_world.py` precedes
    `test_host_world.py`. With the round-robin in `partition` that puts them
    in three different workers, which is the only placement that matters.
    Partitioning is a performance heuristic; correctness comes from the
    inventory reconciliation, not from the split being good.
    """
    import re
    root = pathlib.Path(tests_dir) if tests_dir else TESTS
    out = []
    for path in sorted(root.glob("test_*.py")):
        src = path.read_text()
        module = path.stem
        # Split into method bodies, keeping the name, then look for the guard.
        parts = re.split(r"\n    def (test_\w+)\(", src)
        for i in range(1, len(parts), 2):
            name, body = parts[i], parts[i + 1]
            if "skip_if_quick" in body.split("\n    def ")[0]:
                for tid in ids:
                    if tid.startswith(module + ".") and tid.endswith(
                            "." + name):
                        out.append(tid)
    return out


def partition(ids, workers, tests_dir=None):
    """Split the inventory so the long runs land in different workers.

    Every id goes to exactly one worker, which the caller then verifies by
    set algebra rather than trusting this function. The quick-guarded tests
    are dealt first, one per worker, because the three stability runs among
    them dominate the wall clock; everything else is dealt round-robin
    starting from the emptiest bucket. No duration model and no measurement.
    """
    longs = quick_guarded_ids(ids, tests_dir)
    buckets = [[] for _ in range(workers)]
    weights = [0.0] * workers
    for n, tid in enumerate(longs):
        buckets[n % workers].append(tid)
        # Only the stability runs carry real weight. The other quick-guarded
        # tests are milliseconds.
        weights[n % workers] += STABILITY_WEIGHT if "Stability" in tid else 1.0
    rest = [t for t in ids if t not in set(longs)]

    # DEALT BY COUNT, AND THAT IS THE MEASURED-BEST CHOICE -- not the
    # obvious one. Both alternatives were run on the full suite:
    #
    #   by COUNT    137/137/137/136 tests   ->  1,064 s wall
    #   WEIGHTED    62/62/62/361 tests      ->  1,231 s wall
    #
    # The weighted version treated one stability run as 300 short tests, a
    # ratio derived from SERIAL timings (680 s against ~2.1 s). Under 4-way
    # contention a short test actually costs about 3.4 s -- the parallel run
    # does about 7% more total CPU work than the serial one and its parallel
    # efficiency is 0.69 -- so the model under-predicted and the single
    # worker without a stability run was over-loaded into being the critical
    # path. A cost model taken from serial execution does not transfer.
    #
    # Dealing by count leaves one worker idle for about 40% of the run, which
    # is visible in the per-worker runtimes the report prints and is recorded
    # as a known limitation rather than papered over. The remaining headroom
    # is about 90 seconds against an objective already beaten twice over, so
    # it is not worth a cost model that has already been wrong once.
    #
    # NOTHING ABOUT CORRECTNESS DEPENDS ON THIS. Correctness comes from the
    # inventory reconciliation in `orchestrate`, which is set algebra over
    # the result files.
    order = sorted(range(workers), key=lambda i: weights[i])
    for n, tid in enumerate(rest):
        buckets[order[n % workers]].append(tid)
    return buckets, longs


# ---------------------------------------------------------------- worker side

class RecordingResult(unittest.TextTestResult):
    """Records the id of every test that actually started and how it ended."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.started = []
        self.outcomes = {}

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.outcomes[test.id()] = "pass"
        super().addSuccess(test)

    def addFailure(self, test, err):
        self.outcomes[test.id()] = "fail"
        super().addFailure(test, err)

    def addError(self, test, err):
        self.outcomes[test.id()] = "error"
        super().addError(test, err)

    def addSkip(self, test, reason):
        self.outcomes[test.id()] = "skip"
        super().addSkip(test, reason)

    def addSubTest(self, test, subtest, outcome):
        """**A TEST THAT FAILS ONLY INSIDE `subTest` NEVER REACHES
        `addSuccess`, AND WITHOUT THIS IT RECORDED NO OUTCOME AT ALL.**

        `TestCase.subTest` reports each failing block through `addSubTest`
        and, when any block failed, the test method's own outcome is never
        fed to `addSuccess` -- so `outcomes[test.id()]` stayed unwritten and
        the reconciliation reported the test as having "reached NO terminal
        outcome". Measured on the 022-E.2 gate: **seven** tests, every one of
        them subtest-parameterised, were reported that way while they had in
        fact plainly FAILED. The gate was right to treat it as fatal -- it
        fails closed -- but the diagnosis pointed at the harness rather than
        at the tests, and 37 + 7 = 44 only reconciled once this was found.

        A failing block assigns unconditionally so it cannot be overwritten
        by a later passing one; a passing block only fills a gap, because
        `addSuccess` still fires when every block passed.
        """
        if outcome is not None:
            kind = ("fail"
                    if issubclass(outcome[0], test.failureException)
                    else "error")
            self.outcomes[test.id()] = kind
        else:
            self.outcomes.setdefault(test.id(), "pass")
        super().addSubTest(test, subtest, outcome)

    def addExpectedFailure(self, test, err):
        self.outcomes[test.id()] = "expected_failure"
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self.outcomes[test.id()] = "unexpected_success"
        super().addUnexpectedSuccess(test)


def run_worker(idfile, outfile, extra_path=""):
    """Run exactly the tests named in `idfile` and record what happened.

    `extra_path` exists for ONE caller: the runner's own negative controls in
    `tests/test_host_gate_runner.py`. They need a worker to run a test that
    genuinely fails and one that genuinely skips, and those tests must not
    live in the real inventory -- a deliberate failure marked
    `expectedFailure` would not exercise the detection, and a deliberate skip
    would make the gate report `skipped=1` and break its own zero-skips
    requirement. So the controls write a throwaway module into their temp
    directory and name it here.
    """
    _prepare_path()
    if extra_path and extra_path not in sys.path:
        sys.path.insert(0, extra_path)
    requested = [l.strip() for l in pathlib.Path(idfile).read_text().splitlines()
                 if l.strip()]
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(requested)
    started = time.time()
    runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout,
                                     resultclass=RecordingResult)
    result = runner.run(suite)
    payload = {
        # `complete` is written only here, after the run returned. A worker
        # that crashed mid-suite cannot produce it.
        "complete": True,
        "requested": requested,
        "started": result.started,
        "outcomes": result.outcomes,
        "testsRun": result.testsRun,
        "failures": [t.id() for t, _ in result.failures],
        "errors": [t.id() for t, _ in result.errors],
        "skipped": [t.id() for t, _ in result.skipped],
        "expected_failures": [t.id() for t, _ in result.expectedFailures],
        "unexpected_successes": [t.id() for t in result.unexpectedSuccesses],
        "duration": time.time() - started,
        "wasSuccessful": result.wasSuccessful(),
        "jrpg_quick": os.environ.get("JRPG_QUICK"),
        "pid": os.getpid(),
    }
    out = pathlib.Path(outfile)
    tmp = out.with_suffix(out.suffix + ".partial")
    tmp.write_text(json.dumps(payload, indent=1))
    tmp.replace(out)                    # atomic: no partial file is visible
    return 0 if result.wasSuccessful() else 1


# ------------------------------------------------------- reconciliation
#
# EXTRACTED SO IT CAN BE TESTED WITHOUT RUNNING A GATE. Assignment 009 §2.
# The verdict is the product this tool exists to produce, and before this
# correction the only way to exercise it was a 17-minute run -- so the tests
# checked set arithmetic they computed themselves, which is not the same
# thing as checking the runner's answer.

# Every outcome `RecordingResult` can record. Anything else in a result file
# is malformed, which is fatal rather than ignored: an outcome this tool does
# not understand is an outcome it cannot have checked.
VALID_OUTCOMES = frozenset((
    "pass", "fail", "error", "skip", "expected_failure",
    "unexpected_success",
))

# The ONLY outcome a full qualification accepts.
#
# EXPECTED FAILURES ARE FATAL, and that is the gap §2 identified. unittest
# treats an `expectedFailure` as success and `wasSuccessful()` returns True,
# so a test decorated that way would have travelled the whole gate invisibly.
# A milestone qualification cannot accept "this is known to be broken": the
# decorator is a development convenience and the gate is the place it must be
# refused. The same applies to a skip, for the same reason.
QUALIFYING_OUTCOME = "pass"


def validate_partition(expected, buckets):
    """Check the split BEFORE any worker starts. -> list of fatal strings.

    WHY BEFOREHAND AND NOT ONLY AFTERWARDS. Several tests write fixed paths
    in the shared build directory -- `build/generated/_test_bad{,2,3}.tiles`
    and `build/bench-states-probe.inc` -- and each is safe only because
    exactly one test touches it. If a partition ever scheduled a test twice,
    two workers would race on one path and the failure would look like a
    defect in the test. Detecting it after the run would be too late to stop
    the race; detecting it here costs microseconds.
    """
    fatal = []
    flat = [t for b in buckets for t in b]
    seen = set()
    dup = sorted({t for t in flat if t in seen or seen.add(t)})
    if dup:
        fatal.append(f"the partition schedules {len(dup)} test(s) more than "
                     f"once, and some tests share fixed temporary paths: "
                     f"{dup[:5]}")
    missing = sorted(set(expected) - set(flat))
    if missing:
        fatal.append(f"the partition omits {len(missing)} test(s): "
                     f"{missing[:5]}")
    extra = sorted(set(flat) - set(expected))
    if extra:
        fatal.append(f"the partition contains {len(extra)} test(s) that are "
                     f"not in the inventory: {extra[:5]}")
    return fatal


def reconcile(expected, results):
    """Decide the qualification verdict. -> (fatal, totals, executed).

    `expected` is the discovered inventory. `results` is one dict per worker:
    `{"worker": int, "exit": int, "data": dict or None}`, where `data` is the
    parsed result file or None if there was not one.

    A PASSING VERDICT REQUIRES, and §2 enumerates these:

      * every expected identifier STARTED exactly once;
      * every expected identifier has exactly one VALID TERMINAL OUTCOME;
      * every terminal outcome is `pass`;
      * each worker's `testsRun` agrees with what it recorded starting;
      * no expected failure, skip or unexpected success anywhere;
      * every worker reported itself successful and exited zero;
      * the set of PASSING identifiers equals the whole expected inventory.

    The last of those is not implied by the others and is the one that
    matters: "every test started" is not "every test passed", and before this
    correction the aggregate check was on starts.
    """
    fatal = []
    expected = set(expected)
    started_all = []
    outcomes_all = {}
    totals = {"pass": 0, "fail": 0, "error": 0, "skip": 0,
              "expected_failure": 0, "unexpected_success": 0}

    for rec in results:
        i = rec.get("worker")
        data = rec.get("data")
        if data is None:
            fatal.append(f"worker {i} left NO result file (exit "
                         f"{rec.get('exit')}) -- a missing result is never a "
                         f"pass")
            continue
        if not data.get("complete"):
            fatal.append(f"worker {i} result file is INCOMPLETE")
            continue
        if rec.get("exit") != 0:
            fatal.append(f"worker {i} exited {rec.get('exit')}")
        if not data.get("wasSuccessful"):
            fatal.append(f"worker {i} reported its own run unsuccessful")
        if data.get("jrpg_quick") is not None:
            fatal.append(f"worker {i} ran with JRPG_QUICK="
                         f"{data['jrpg_quick']!r}; a full qualification must "
                         f"disable quick-tier skipping")

        started = list(data.get("started", []))
        outcomes = dict(data.get("outcomes", {}))
        started_all.extend(started)

        seen = set()
        dup_here = sorted({t for t in started if t in seen or seen.add(t)})
        if dup_here:
            fatal.append(f"worker {i} started {len(dup_here)} test(s) more "
                         f"than once: {dup_here[:3]}")

        run = data.get("testsRun")
        if run != len(started):
            fatal.append(f"worker {i} reports testsRun={run} but recorded "
                         f"{len(started)} starts; its result file is "
                         f"internally inconsistent")

        never_ran = set(data.get("requested", [])) - set(started)
        if never_ran:
            fatal.append(f"worker {i} was given "
                         f"{len(data.get('requested', []))} tests and never "
                         f"ran {len(never_ran)}: {sorted(never_ran)[:3]}")

        no_outcome = sorted(set(started) - set(outcomes))
        if no_outcome:
            fatal.append(f"worker {i} started {len(no_outcome)} test(s) that "
                         f"reached NO terminal outcome -- they began and the "
                         f"result was never recorded: {no_outcome[:3]}")
        stray = sorted(set(outcomes) - set(started))
        if stray:
            fatal.append(f"worker {i} recorded an outcome for "
                         f"{len(stray)} test(s) it never started: "
                         f"{stray[:3]}")

        for tid, outcome in sorted(outcomes.items()):
            if outcome not in VALID_OUTCOMES:
                fatal.append(f"worker {i}: {tid} has the unrecognised "
                             f"outcome {outcome!r}; an outcome this runner "
                             f"does not understand is one it cannot have "
                             f"checked")
                continue
            totals[outcome] += 1
            if outcome != QUALIFYING_OUTCOME:
                label = {"skip": "UNEXPECTED SKIP",
                         "expected_failure": "EXPECTED FAILURE",
                         "unexpected_success": "UNEXPECTED SUCCESS",
                         "fail": "FAILURE", "error": "ERROR"}[outcome]
                fatal.append(f"{label}: {tid}")
            if tid in outcomes_all and outcomes_all[tid] != outcome:
                fatal.append(f"{tid} has conflicting outcomes across "
                             f"workers: {outcomes_all[tid]} and {outcome}")
            outcomes_all[tid] = outcome

    # ---- the inventory, as set algebra -------------------------------
    started_set = set(started_all)
    seen = set()
    duplicated = sorted({t for t in started_all if t in seen or seen.add(t)})
    missing = sorted(expected - started_set)
    unexpected = sorted(started_set - expected)
    if missing:
        fatal.append(f"{len(missing)} test(s) never ran: {missing[:5]}")
    if duplicated:
        fatal.append(f"{len(duplicated)} test(s) ran more than once: "
                     f"{duplicated[:5]}")
    if unexpected:
        fatal.append(f"{len(unexpected)} test(s) ran that are not in the "
                     f"inventory: {unexpected[:5]}")

    # ---- and the check that is not implied by any of the above --------
    passing = {t for t, o in outcomes_all.items()
               if o == QUALIFYING_OUTCOME}
    if passing != expected:
        short = sorted(expected - passing)
        over = sorted(passing - expected)
        fatal.append(
            f"the set of PASSING tests is not the expected inventory: "
            f"{len(passing)} passing against {len(expected)} expected"
            + (f"; {len(short)} expected test(s) did not pass: {short[:5]}"
               if short else "")
            + (f"; {len(over)} passing test(s) are unexpected: {over[:5]}"
               if over else ""))

    return fatal, totals, {"started": started_all, "outcomes": outcomes_all,
                           "missing": missing, "duplicated": duplicated,
                           "unexpected": unexpected,
                           "passing": sorted(passing)}


# ------------------------------------------------------------ orchestrator

def sha256(path):
    if not path.exists():
        return None
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def cpu_count():
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


def peak_rss_kb():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    except Exception:
        return None


def orchestrate(workers, outdir, keep_going, tests_dir=None):
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    print("=" * 78)
    print("PARALLEL QUALIFICATION GATE")
    print("=" * 78)
    # `--tests-dir` EXISTS SO THE ORCHESTRATOR ITSELF CAN BE TESTED in a
    # couple of seconds instead of seventeen minutes. Assignment 009 §2
    # forbids running a full gate for the integrity correction, and the
    # rewired orchestration had nothing exercising it otherwise. A run that
    # uses it is NOT a qualification and says so loudly; `make test-parallel`
    # never passes it, and a test asserts that.
    if tests_dir:
        print("!! --tests-dir IS SET: this is NOT a qualification run. The")
        print("!! inventory below is a synthetic directory, not the suite.")
        artifacts = []
    else:
        artifacts = ARTIFACTS
    for p in artifacts:
        if not p.exists():
            print(f"FATAL: {p} does not exist. Build once, before the gate.",
                  file=sys.stderr)
            return 2
    before = {p.name: sha256(p) for p in artifacts}
    if artifacts:
        print(f"ROM SHA-256 before : {before[ROM.name]}")

    inventory = discover_inventory(tests_dir)
    dup_in_inventory = [t for t in set(inventory)
                        if inventory.count(t) > 1]
    if dup_in_inventory:
        print(f"FATAL: discovery itself produced duplicate ids: "
              f"{dup_in_inventory[:5]}", file=sys.stderr)
        return 2
    expected = set(inventory)
    buckets, longs = partition(inventory, workers, tests_dir)
    print(f"inventory          : {len(inventory)} tests, discovered")
    print(f"long runs          : {len(longs)} (one per worker, from the "
          f"skip_if_quick guard)")
    for t in longs:
        print(f"                     {t}")
    print(f"workers            : {workers} on {cpu_count()} available CPUs")
    for i, b in enumerate(buckets):
        mine = [t for t in b if t in set(longs)]
        print(f"  worker {i}: {len(b):>4} tests"
              + (f", including {len(mine)} long run(s)" if mine else ""))

    # ---- VALIDATE THE PARTITION BEFORE ANY WORKER STARTS (§2) ---------
    # Several tests share fixed paths in build/ and are safe only because
    # exactly one test touches each. A duplicate would race, and detecting it
    # after the run would be too late to prevent the race.
    pre = validate_partition(inventory, buckets)
    if pre:
        print()
        print("FATAL: the partition is invalid; no worker was started.",
              file=sys.stderr)
        for f in pre:
            print(f"  {f}", file=sys.stderr)
        return 2
    print(f"partition          : validated -- every test scheduled exactly "
          f"once")

    # ---- spawn ---------------------------------------------------------
    procs = []
    t0 = time.time()
    for i, b in enumerate(buckets):
        idfile = outdir / f"worker-{i}.ids"
        idfile.write_text("\n".join(b) + "\n")
        resfile = outdir / f"worker-{i}.json"
        if resfile.exists():
            resfile.unlink()
        logfile = outdir / f"worker-{i}.log"
        env = dict(os.environ)
        # §6: the full parallel gate must explicitly disable quick-tier
        # skipping regardless of what it inherited.
        env.pop("JRPG_QUICK", None)
        # §5: an isolated temporary directory per worker.
        tmp = outdir / f"worker-{i}-tmp"
        tmp.mkdir(exist_ok=True)
        env["TMPDIR"] = str(tmp)
        log = open(logfile, "w")
        cmd = [sys.executable, "-I", str(HERE / "gate_runner.py"),
               "--run", str(idfile), "--out", str(resfile)]
        if tests_dir:
            cmd += ["--extra-path", str(pathlib.Path(tests_dir).resolve())]
        p = subprocess.Popen(
            cmd,
            cwd=str(REPO), env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append({"i": i, "p": p, "log": log, "res": resfile,
                      "ids": b, "start": time.time()})

    # THE ORCHESTRATOR CANNOT TIME A WORKER BY WAITING FOR IT IN TURN. The
    # first version recorded `time.time() - rec["start"]` after each
    # sequential `wait()`, so every worker was reported as 1,063.9 s -- the
    # wall clock -- because by the time the loop reached worker 1 the slowest
    # had already finished. Each worker times ITSELF and reports `duration`
    # in its result file; that is the authoritative per-worker figure. What
    # is recorded here is only an upper bound, and it is labelled as one.
    for rec in procs:
        rec["rc"] = rec["p"].wait()
        rec["joined_at"] = time.time() - t0
        rec["log"].close()
    wall = time.time() - t0

    # ---- reconcile -----------------------------------------------------
    print()
    print("=" * 78)
    print("WORKER RESULTS")
    print("=" * 78)
    print(f"  {'worker':>6} {'exit':>5} {'tests':>6} {'pass':>6} {'fail':>5} "
          f"{'err':>4} {'skip':>5} {'xfail':>6} {'seconds':>9}  result")
    print(f"  (seconds is each worker's OWN measurement, from its result "
          f"file)")

    # Collect the raw results, then hand them to `reconcile`. The verdict
    # logic lives in one testable function and this loop only reads files.
    results = []
    for rec in procs:
        i = rec["i"]
        data = None
        if rec["res"].exists():
            try:
                data = json.loads(rec["res"].read_text())
            except Exception as exc:
                print(f"  {i:>6} {rec['rc']:>5}  unreadable result file: "
                      f"{exc}")
        rec["data"] = data
        results.append({"worker": i, "exit": rec["rc"], "data": data})

    fatal, totals, detail = reconcile(inventory, results)

    for rec in procs:
        i, data = rec["i"], rec.get("data")
        if data is None:
            print(f"  {i:>6} {rec['rc']:>5} {'-':>6} {'-':>6} {'-':>5} "
                  f"{'-':>4} {'-':>5} {'-':>6} {rec['joined_at']:>9.1f}  "
                  f"NO RESULT FILE")
            continue
        oc = data.get("outcomes", {})
        n_pass = sum(1 for v in oc.values() if v == "pass")
        n_x = sum(1 for v in oc.values() if v == "expected_failure")
        ok = (rec["rc"] == 0 and data.get("wasSuccessful")
              and not data.get("skipped") and not data.get("expected_failures")
              and all(v == "pass" for v in oc.values()))
        print(f"  {i:>6} {rec['rc']:>5} {data.get('testsRun', 0):>6} "
              f"{n_pass:>6} {len(data.get('failures', [])):>5} "
              f"{len(data.get('errors', [])):>4} "
              f"{len(data.get('skipped', [])):>5} {n_x:>6} "
              f"{data.get('duration', 0.0):>9.1f}  "
              f"{'ok' if ok else 'FAILED'}")

    missing = detail["missing"]
    duplicated = detail["duplicated"]
    unexpected = detail["unexpected"]
    executed_set = set(detail["started"])
    executed = detail["started"]
    expected = set(inventory)

    print()
    print("=" * 78)
    print("INVENTORY RECONCILIATION")
    print("=" * 78)
    print(f"  expected (discovered)      {len(expected)}")
    print(f"  started (distinct)         {len(executed_set)}")
    print(f"  starts (with repeats)      {len(executed)}")
    print(f"  terminal outcomes recorded {len(detail['outcomes'])}")
    print(f"  PASSING                    {len(detail['passing'])}")
    print(f"  missing                    {len(missing)}  {missing[:3]}")
    print(f"  duplicated                 {len(duplicated)}  "
          f"{duplicated[:3]}")
    print(f"  unexpected                 {len(unexpected)}  "
          f"{unexpected[:3]}")
    print(f"  expected failures          {totals['expected_failure']}"
          f"   (FATAL to a full qualification)")
    print(f"  unexpected successes       {totals['unexpected_success']}")

    # ---- artifact identity --------------------------------------------
    after = {p.name: sha256(p) for p in artifacts}
    print()
    print("=" * 78)
    print("ARTIFACT IDENTITY")
    print("=" * 78)
    for name in before:
        same = before[name] == after[name]
        print(f"  {name:<28} {'unchanged' if same else 'CHANGED'}")
        if not same:
            fatal.append(f"{name} changed during the gate "
                         f"({before[name]} -> {after[name]}); a worker "
                         f"rebuilt or replaced a shared artifact")
    if artifacts:
        print(f"  ROM SHA-256 after  : {after[ROM.name]}")

    # ---- the report ----------------------------------------------------
    rss = peak_rss_kb()
    print()
    print("=" * 78)
    print("QUALIFICATION REPORT")
    print("=" * 78)
    print(f"  tests expected / executed  {len(expected)} / {len(executed_set)}")
    print(f"  passed                     {totals['pass']}")
    print(f"  failed                     {totals['fail']}")
    print(f"  errored                    {totals['error']}")
    print(f"  skipped                    {totals['skip']}")
    print(f"  expected failures          {totals['expected_failure']}")
    print(f"  unexpected successes       {totals['unexpected_success']}")
    print(f"  workers                    {workers}")
    print(f"  available CPUs             {cpu_count()}")
    durs = [r["data"]["duration"] for r in procs if r.get("data")]
    if durs:
        print(f"  slowest worker             {max(durs):.1f} s")
        print(f"  fastest worker             {min(durs):.1f} s")
        print(f"  worker time spread         {max(durs) - min(durs):.1f} s"
              f"   ({100.0 * (1 - min(durs) / max(durs)):.0f}% idle on the "
              f"least loaded)")
        print(f"  sum of worker time         {sum(durs):.1f} s")
    print(f"  TOTAL WALL CLOCK           {wall:.1f} s")
    if durs:
        print(f"  parallel efficiency        "
              f"{sum(durs) / (wall * workers):.2f}  "
              f"(sum of worker time / wall x workers)")
    if rss:
        print(f"  peak child RSS             {rss / 1024:.0f} MiB "
              f"(sum over workers, as the kernel reports it)")
    if artifacts:
        print(f"  ROM SHA-256                {after[ROM.name]}")
    print(f"  worker logs                {outdir}/worker-*.log")

    summary = {
        "expected": sorted(expected),
        "executed": sorted(executed_set),
        "missing": missing,
        "duplicated": duplicated,
        "unexpected": unexpected,
        "totals": totals,
        "passing": detail["passing"],
        "outcomes": detail["outcomes"],
        "workers": [{"i": r["i"], "exit": r["rc"],
                     "seconds": r.get("data", {}).get("duration"),
                     "joined_at": r["joined_at"],
                     "tests": len(r["ids"]),
                     "complete": bool(r.get("data", {}).get("complete"))}
                    for r in procs],
        "wall_clock": wall,
        "cpus": cpu_count(),
        "peak_child_rss_kb": rss,
        "rom_sha256_before": before.get(ROM.name),
        "rom_sha256_after": after.get(ROM.name),
        "tests_dir": tests_dir or None,
        "qualification": tests_dir is None,
        "fatal": fatal,
        "verdict": "PASS" if not fatal else "FAIL",
    }
    (outdir / "summary.json").write_text(json.dumps(summary, indent=1))

    print()
    if fatal:
        print("=" * 78)
        print(f"VERDICT: FAIL -- {len(fatal)} condition(s)")
        print("=" * 78)
        for f in fatal[:40]:
            print(f"  {f}")
        if len(fatal) > 40:
            print(f"  ... and {len(fatal) - 40} more")
        return 1
    print("=" * 78)
    print(f"VERDICT: PASS -- {len(expected)} tests, every one with a "
          f"terminal outcome of pass,\n         inventory reconciled, "
          f"artifacts unchanged")
    print("=" * 78)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true",
                    help="print the canonical test inventory")
    ap.add_argument("--run", default="", help="worker mode: an id file")
    ap.add_argument("--out", default="", help="worker mode: a result file")
    ap.add_argument("--extra-path", default="",
                    help="worker mode: an extra sys.path entry, used only by "
                         "the runner's own negative controls")
    ap.add_argument("--workers", type=int,
                    default=int(os.environ.get("GATE_WORKERS", "0")) or None,
                    help="worker count; defaults to GATE_WORKERS or 4")
    ap.add_argument("--outdir", default=str(REPO / "build" / "gate-parallel"))
    ap.add_argument("--keep-going", action="store_true")
    ap.add_argument("--tests-dir", default="",
                    help="discover from this directory instead of tests/. "
                         "NOT a qualification run; for testing the "
                         "orchestrator itself")
    args = ap.parse_args()

    if args.list:
        for t in discover_inventory(args.tests_dir or None):
            print(t)
        return 0
    if args.run:
        if not args.out:
            print("FATAL: --run needs --out", file=sys.stderr)
            return 2
        return run_worker(args.run, args.out, args.extra_path)
    workers = args.workers or 4
    if workers < 1:
        print("FATAL: --workers must be at least 1", file=sys.stderr)
        return 2
    return orchestrate(workers, args.outdir, args.keep_going,
                       args.tests_dir or None)


if __name__ == "__main__":
    raise SystemExit(main())
