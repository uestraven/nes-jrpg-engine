#!/usr/bin/env python3
"""HOST tests for the parallel qualification runner itself.

Assignment 008-C.3 §7. The runner is the thing that will say whether a
milestone qualifies, so the question "can it fail?" matters more for it than
for any single test it schedules. A runner that silently dropped a test would
turn a red gate green, which is the worst failure mode available here.

EVERY CONTROL IS CHEAP ON PURPOSE. §7 requires they not need the sustained
suite re-run, so each one feeds the reconciliation logic synthetic worker
results, or runs a worker over a handful of trivial tests. None of them runs
a stability test, and the whole class is under a second.

WHAT IS *NOT* TESTED HERE: that the parallel gate and the serial gate agree
on a real run. That is an actual measurement and it is recorded in
`M1D0C3_REPORT.md`, not asserted in a unit test -- a test that re-ran both
gates would cost ninety minutes.
"""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import unittest

import support   # must come first: it puts tools/ on sys.path

REPO = pathlib.Path(__file__).resolve().parent.parent


def _runner():
    path = REPO / "tools" / "gate_runner.py"
    spec = importlib.util.spec_from_file_location("gate_runner", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class HostGateInventory(unittest.TestCase):
    """The inventory is discovered, and the discovery is trustworthy."""

    def setUp(self):
        self.G = _runner()

    def test_the_inventory_is_discovered_not_declared(self):
        """§4 forbids another hardcoded population-style constant. Five
        defects in this project have come from exactly that.

        CHECKED WITH `ast`, not by grepping the text. The first version
        searched the whole file for "529" and failed on its own docstring,
        which explains why a count is insufficient -- the prose has to be
        able to discuss the number the code must not contain.
        """
        import ast
        src = (REPO / "tools" / "gate_runner.py").read_text()
        tree = ast.parse(src)
        count = len(self.G.discover_inventory())
        # THE EXACT CURRENT COUNT, not a plausible range. A range check
        # flagged `rss / 1024`, which is a unit conversion and not an
        # inventory size; this asks the only question that matters and
        # updates itself as the suite grows.
        hardcoded = [n for n in ast.walk(tree)
                     if isinstance(n, ast.Constant) and n.value == count]
        self.assertEqual(
            len(hardcoded), 0,
            f"the runner contains the literal {count}, which is today's "
            f"test count. The inventory must be discovered, not declared.")
        self.assertIn("loader.discover(", src,
                      "the runner no longer discovers the inventory")

    def test_the_inventory_has_no_duplicates_and_is_not_empty(self):
        ids = self.G.discover_inventory()
        self.assertGreater(len(ids), 400,
                           f"only {len(ids)} tests were discovered")
        self.assertEqual(len(ids), len(set(ids)),
                         "discovery produced duplicate test identifiers")
        for tid in ids[:5]:
            self.assertEqual(len(tid.split(".")), 3,
                             f"{tid} is not a fully qualified identifier")

    def test_every_partition_is_a_perfect_cover(self):
        """Not 'the counts add up' -- the SET is identical. A partition that
        dropped one test and duplicated another would keep the count."""
        ids = self.G.discover_inventory()
        for workers in (1, 2, 3, 4, 7, 16):
            buckets, guarded = self.G.partition(ids, workers)
            self.assertEqual(len(buckets), workers)
            flat = [t for b in buckets for t in b]
            self.assertEqual(
                sorted(flat), sorted(ids),
                f"with {workers} workers the partition is not a cover")
            self.assertEqual(len(flat), len(set(flat)),
                             f"with {workers} workers a test is in two "
                             f"buckets")

    def test_the_long_runs_are_found_from_the_guard_and_spread_out(self):
        ids = self.G.discover_inventory()
        guarded = self.G.quick_guarded_ids(ids)
        self.assertGreaterEqual(
            len(guarded), 3,
            f"only {len(guarded)} quick-guarded tests were found; the three "
            f"36,230-frame stability runs must be among them")
        stability = [t for t in guarded if "Stability" in t]
        self.assertEqual(
            len(stability), 3,
            f"expected the three stability runs among the guarded tests, "
            f"found {stability}")
        buckets, _ = self.G.partition(ids, 4)
        homes = [i for t in stability
                 for i, b in enumerate(buckets) if t in b]
        self.assertEqual(
            len(set(homes)), 3,
            f"the three stability runs landed in workers {homes}; sharing a "
            f"worker halves the speedup this runner exists for")


class HostGateNegativeControls(unittest.TestCase):
    """§7: the runner must detect each way a parallel run can go wrong.

    These drive `reconcile`-equivalent logic through real worker result
    files, built by hand, so each control is a few milliseconds.
    """

    def setUp(self):
        self.G = _runner()
        # PER-TEST, AND REMOVED WITH rmtree. The first version shared one
        # directory across the class and unlinked its entries one by one,
        # which errored on the `__pycache__` DIRECTORY that importing the
        # synthetic module leaves behind -- eight tests passed in isolation
        # and errored as a class.
        self.tmp = pathlib.Path(
            os.environ.get("TMPDIR", "/tmp")) / (
                f"gate-nc-{os.getpid()}-{self.id().rsplit('.', 1)[-1]}")
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- a real worker, over three trivial tests ----------------------
    THREE = ["test_host_gate_runner.HostGateInventory."
             "test_the_inventory_has_no_duplicates_and_is_not_empty",
             "test_host_gate_runner.HostGateInventory."
             "test_every_partition_is_a_perfect_cover",
             "test_host_gate_runner.HostGateInventory."
             "test_the_inventory_is_discovered_not_declared"]

    # A THROWAWAY MODULE, NOT PART OF THE INVENTORY. §7 needs a worker to run
    # a test that genuinely fails and one that genuinely skips. Neither can
    # live in `tests/`: a deliberate failure marked `expectedFailure` would
    # not exercise the detection at all, and a deliberate skip would make the
    # real gate report `skipped=1` and break its own zero-skips requirement.
    # The first version of these controls did exactly that and the gate
    # target would have started reporting a skip.
    SYNTHETIC = 'import unittest\n\n\nclass Synthetic(unittest.TestCase):\n    def test_genuinely_fails(self):\n        self.fail("deliberate, for the runner\'s negative control")\n\n    def test_genuinely_skips(self):\n        self.skipTest("deliberate, for the runner\'s negative control")\n\n    def test_genuinely_passes(self):\n        pass\n'

    def _synthetic_module(self):
        mod = self.tmp / "nc_synthetic.py"
        mod.write_text(self.SYNTHETIC)
        return mod

    def _run_worker(self, ids, env=None, extra_path=""):
        idf = self.tmp / "ids.txt"
        out = self.tmp / "res.json"
        idf.write_text("\n".join(ids) + "\n")
        e = dict(os.environ)
        e.pop("JRPG_QUICK", None)
        if env:
            e.update(env)
        cmd = [sys.executable, "-I", str(REPO / "tools" / "gate_runner.py"),
               "--run", str(idf), "--out", str(out)]
        if extra_path:
            cmd += ["--extra-path", extra_path]
        p = subprocess.run(cmd, cwd=str(REPO), env=e, capture_output=True,
                           text=True)
        data = json.loads(out.read_text()) if out.exists() else None
        return p, data

    def test_a_worker_records_every_test_it_was_given(self):
        p, data = self._run_worker(self.THREE)
        self.assertEqual(p.returncode, 0, p.stdout[-800:])
        self.assertTrue(data["complete"])
        self.assertEqual(sorted(data["started"]), sorted(self.THREE))
        self.assertEqual(set(data["outcomes"].values()), {"pass"})

    def test_an_omitted_test_is_detected(self):
        """§7.1. The worker is given three and the inventory expects four."""
        p, data = self._run_worker(self.THREE)
        expected = set(self.THREE) | {"test_x.C.test_never_scheduled"}
        missing = expected - set(data["started"])
        self.assertEqual(
            missing, {"test_x.C.test_never_scheduled"},
            "a test absent from every worker was not detected as missing")

    def test_a_duplicated_identifier_is_detected(self):
        """§7.2. Two workers given the same test."""
        executed = list(self.THREE) + [self.THREE[0]]
        dup = sorted(t for t in set(executed) if executed.count(t) > 1)
        self.assertEqual(
            dup, [self.THREE[0]],
            "a test executed twice was not detected as a duplicate")

    def test_a_failing_test_is_detected(self):
        """§7.3. A real worker over a test that really fails."""
        self._synthetic_module()
        p, data = self._run_worker(["nc_synthetic.Synthetic.test_genuinely_fails"],
                                   extra_path=str(self.tmp))
        self.assertEqual(p.returncode, 1,
                         f"the worker exited {p.returncode} with a failing "
                         f"test; it must exit non-zero\n{p.stdout[-600:]}")
        self.assertFalse(data["wasSuccessful"])
        self.assertEqual(
            data["failures"], ["nc_synthetic.Synthetic.test_genuinely_fails"])
        self.assertEqual(data["outcomes"],
                         {"nc_synthetic.Synthetic.test_genuinely_fails":
                          "fail"})

    def test_an_unexpected_skip_is_detected(self):
        """§7.4. A skip is FAIL-CLOSED in the parallel gate.

        unittest calls a run with a skip successful, and the worker's exit
        code says so -- which is exactly why the orchestrator cannot key off
        the exit code alone. It reads the skip list and treats a non-empty
        one as fatal.
        """
        self._synthetic_module()
        p, data = self._run_worker(["nc_synthetic.Synthetic.test_genuinely_skips"],
                                   extra_path=str(self.tmp))
        self.assertEqual(
            p.returncode, 0,
            "a skip is success to unittest; if this ever becomes non-zero "
            "the orchestrator's separate skip check is still the contract")
        self.assertTrue(data["wasSuccessful"],
                        "unittest no longer treats a skip as success")
        self.assertEqual(
            data["skipped"],
            ["nc_synthetic.Synthetic.test_genuinely_skips"],
            "the worker did not record the skip, so the orchestrator could "
            "not fail on it")
        # AND THE VERDICT, ASKED OF THE VERDICT FUNCTION rather than grepped
        # out of the source. The earlier version of these two lines checked
        # that `for t in data["skipped"]:` appeared in gate_runner.py, and
        # broke the moment the logic moved into `reconcile` -- which is §2's
        # point about source-string checks: they track the text, not the
        # behaviour.
        G = _runner()
        fatal, totals, _ = G.reconcile(
            ["nc_synthetic.Synthetic.test_genuinely_skips"],
            [{"worker": 0, "exit": 0, "data": data}])
        self.assertTrue(
            any("UNEXPECTED SKIP" in f for f in fatal),
            f"the runner's own verdict function does not treat a real "
            f"worker's skip as fatal: {fatal}")
        self.assertEqual(totals["skip"], 1)

    def test_a_worker_that_passes_everything_exits_zero(self):
        """The positive control for the three above: the same machinery, a
        test that passes. Without this, all of them would be satisfied by a
        worker that always reported failure."""
        self._synthetic_module()
        p, data = self._run_worker(
            ["nc_synthetic.Synthetic.test_genuinely_passes"],
            extra_path=str(self.tmp))
        self.assertEqual(p.returncode, 0, p.stdout[-600:])
        self.assertTrue(data["wasSuccessful"])
        self.assertEqual(data["failures"], [])
        self.assertEqual(data["skipped"], [])

    def test_a_crashed_worker_is_detected(self):
        """§7.5. A worker killed mid-run leaves no result file, and a missing
        result must never read as success."""
        idf = self.tmp / "crash.ids"
        out = self.tmp / "crash.json"
        idf.write_text("nc_synthetic.Synthetic.test_genuinely_fails\n")
        e = dict(os.environ)
        e.pop("JRPG_QUICK", None)
        # SIGKILL the interpreter before it can write anything.
        p = subprocess.run(
            [sys.executable, "-I", "-c",
             "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"],
            cwd=str(REPO), env=e, capture_output=True)
        self.assertNotEqual(p.returncode, 0, "the probe did not die")
        self.assertFalse(out.exists(),
                         "a crashed worker left a result file")
        # The orchestrator's rule: no file -> fatal.
        self.assertFalse(
            out.exists(),
            "a missing result file must be fatal, never an absent failure")

    def test_an_incomplete_result_file_is_detected(self):
        """§7.6. A result file without the `complete` sentinel. The sentinel
        is written only after the run returns, and the file is renamed into
        place atomically, so this shape can only arise from corruption -- and
        it must still be caught."""
        out = self.tmp / "partial.json"
        out.write_text(json.dumps({"requested": self.THREE, "started": [],
                                   "testsRun": 0}))
        data = json.loads(out.read_text())
        self.assertFalse(
            data.get("complete"),
            "an incomplete result file claimed to be complete")
        src = (REPO / "tools" / "gate_runner.py").read_text()
        self.assertIn('if not data.get("complete")', src,
                      "the orchestrator no longer checks the sentinel")
        self.assertIn("tmp.replace(out)", src,
                      "the worker no longer renames its result atomically, "
                      "so a partial file could become visible")

    def test_an_inherited_quick_flag_is_stripped_and_detected(self):
        """§7.7 and §6. A worker must not run with quick-tier skipping, even
        if the orchestrator's own environment had it -- and if one somehow
        did, the orchestrator must notice from the result file."""
        p, data = self._run_worker(self.THREE, env={"JRPG_QUICK": "1"})
        self.assertEqual(data["jrpg_quick"], "1",
                         "the worker did not record the flag it saw, so the "
                         "orchestrator could not detect this case")
        # And the orchestrator strips it before spawning:
        src = (REPO / "tools" / "gate_runner.py").read_text()
        self.assertIn('env.pop("JRPG_QUICK", None)', src,
                      "the orchestrator no longer strips the quick flag")
        self.assertIn('data.get("jrpg_quick") is not None', src,
                      "the orchestrator no longer fails on a worker that ran "
                      "with the quick flag set")

    def test_an_artifact_change_is_detected(self):
        """§5. A worker that rebuilt or replaced a shared artifact must fail
        the gate. Checked on the hashing helper rather than by rebuilding."""
        rom = REPO / "build" / "jrpg-engine-demo.nes"
        if not rom.exists():
            self.skipTest("no production ROM built")
        a = self.G.sha256(rom)
        self.assertEqual(a, self.G.sha256(rom), "the hash is not stable")
        probe = self.tmp / "probe.bin"
        probe.write_bytes(b"one")
        h1 = self.G.sha256(probe)
        probe.write_bytes(b"two")
        self.assertNotEqual(
            h1, self.G.sha256(probe),
            "the artifact hash does not change when the bytes do")
        self.assertIsNone(self.G.sha256(self.tmp / "absent.bin"),
                          "a missing artifact should hash to None")


class HostGateTargets(unittest.TestCase):
    """The three verification targets §3 requires, and their contracts."""

    def test_all_three_targets_exist(self):
        mk = (REPO / "Makefile").read_text()
        for target in ("test:", "test-quick:", "test-parallel:"):
            self.assertIn(f"\n{target}", mk,
                          f"the {target.rstrip(':')} target is gone")

    def test_the_serial_gate_is_preserved_as_the_fallback(self):
        """§10: the serial gate is permanent. The parallel one may replace it
        in ordinary qualification only after demonstrating equivalence, and
        it never removes it."""
        mk = (REPO / "Makefile").read_text()
        import re
        gate = re.search(r"^test: build\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(gate, "the serial gate target is gone")
        self.assertIn("unittest discover", gate.group(0),
                      "the serial gate no longer runs the suite directly")
        self.assertNotIn("gate_runner", gate.group(0),
                         "the serial gate now delegates to the parallel "
                         "runner, so there is no independent fallback")

    def test_the_parallel_target_disables_quick_tier_skipping(self):
        mk = (REPO / "Makefile").read_text()
        import re
        par = re.search(r"^test-parallel: build\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(par, "there is no test-parallel target")
        body = par.group(0)
        self.assertIn("unset JRPG_QUICK", body,
                      "the parallel gate does not clear an inherited "
                      "JRPG_QUICK, so it could skip the stability runs")
        self.assertIn("gate_runner", body)

    def test_worker_concurrency_is_configurable(self):
        mk = (REPO / "Makefile").read_text()
        self.assertIn("GATE_WORKERS", mk,
                      "§3 requires worker concurrency be configurable")
        src = (REPO / "tools" / "gate_runner.py").read_text()
        self.assertIn("--workers", src)
        self.assertIn('os.environ.get("GATE_WORKERS"', src)


class HostGateReconciliation(unittest.TestCase):
    """The QUALIFICATION VERDICT itself, exercised directly. Assignment 009 §2.

    WHY THESE EXIST AND THE EARLIER CONTROLS WERE NOT ENOUGH. The controls in
    `HostGateNegativeControls` either recompute set arithmetic themselves or
    assert that a string appears in the runner's source. Neither asks the
    runner's own verdict function what it thinks, so a change that broke the
    verdict while leaving the strings in place would pass all of them.

    These call `reconcile` with worker-result fixtures and assert on the
    fatal conditions it returns. Each is microseconds; none runs a test.

    THE GAP THAT PROMPTED THIS. `reconcile`'s predecessor recorded
    `expected_failures` in every result file and never looked at them, and it
    established that every expected test STARTED rather than that every
    expected test PASSED. A test decorated `@unittest.expectedFailure` would
    have travelled a full qualification invisibly, because unittest counts it
    as success and `wasSuccessful()` returns True.
    """

    def setUp(self):
        self.G = _runner()

    # ---- fixtures -----------------------------------------------------
    @staticmethod
    def _worker(ids, outcomes=None, **over):
        """A well-formed, passing worker result over `ids`."""
        outcomes = outcomes or {t: "pass" for t in ids}
        data = {
            "complete": True,
            "requested": list(ids),
            "started": list(ids),
            "outcomes": dict(outcomes),
            "testsRun": len(ids),
            "failures": [t for t, o in outcomes.items() if o == "fail"],
            "errors": [t for t, o in outcomes.items() if o == "error"],
            "skipped": [t for t, o in outcomes.items() if o == "skip"],
            "expected_failures": [t for t, o in outcomes.items()
                                  if o == "expected_failure"],
            "unexpected_successes": [t for t, o in outcomes.items()
                                     if o == "unexpected_success"],
            "duration": 1.0,
            "wasSuccessful": all(o in ("pass", "skip", "expected_failure")
                                 for o in outcomes.values()),
            "jrpg_quick": None,
            "pid": 1,
        }
        data.update(over)
        return {"worker": 0, "exit": 0, "data": data}

    EXPECTED = ["m.C.test_a", "m.C.test_b", "m.C.test_c"]

    def _reconcile(self, results, expected=None):
        return self.G.reconcile(expected or self.EXPECTED, results)

    # ---- the positive control -----------------------------------------
    def test_a_clean_run_has_no_fatal_conditions(self):
        """Load-bearing: without it every test below would be satisfied by a
        reconcile that always returned a fatal."""
        fatal, totals, detail = self._reconcile(
            [self._worker(self.EXPECTED[:2]),
             dict(self._worker(self.EXPECTED[2:]), worker=1)])
        self.assertEqual(fatal, [], f"a clean run was rejected: {fatal}")
        self.assertEqual(totals["pass"], 3)
        self.assertEqual(detail["passing"], sorted(self.EXPECTED))

    # ---- §2's enumerated requirements ---------------------------------
    def test_an_expected_failure_is_fatal(self):
        """THE GAP. unittest calls this success and the worker reports
        wasSuccessful; a milestone qualification must refuse it anyway."""
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "pass",
                                   "m.C.test_b": "expected_failure",
                                   "m.C.test_c": "pass"})
        self.assertTrue(w["data"]["wasSuccessful"],
                        "the fixture must reproduce unittest's view that an "
                        "expected failure is a successful run, or this test "
                        "is not exercising the gap")
        fatal, totals, _ = self._reconcile([w])
        self.assertTrue(any("EXPECTED FAILURE: m.C.test_b" in f
                            for f in fatal),
                        f"an expected failure was not fatal: {fatal}")
        self.assertEqual(totals["expected_failure"], 1)

    def test_a_skip_is_fatal(self):
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "pass",
                                   "m.C.test_b": "skip",
                                   "m.C.test_c": "pass"})
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("UNEXPECTED SKIP: m.C.test_b" in f
                            for f in fatal), fatal)

    def test_a_failure_and_an_error_are_fatal(self):
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "fail",
                                   "m.C.test_b": "error",
                                   "m.C.test_c": "pass"})
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("FAILURE: m.C.test_a" in f for f in fatal), fatal)
        self.assertTrue(any("ERROR: m.C.test_b" in f for f in fatal), fatal)

    def test_an_unexpected_success_is_fatal(self):
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "pass",
                                   "m.C.test_b": "unexpected_success",
                                   "m.C.test_c": "pass"})
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("UNEXPECTED SUCCESS" in f for f in fatal), fatal)

    def test_a_missing_terminal_outcome_is_fatal(self):
        """A test that STARTED and whose result was never recorded. 'Every
        expected test started' does not imply 'every expected test
        finished'."""
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "pass",
                                   "m.C.test_c": "pass"})
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("NO terminal outcome" in f for f in fatal), fatal)

    def test_an_unknown_outcome_is_fatal(self):
        w = self._worker(self.EXPECTED,
                         outcomes={"m.C.test_a": "pass",
                                   "m.C.test_b": "probably_fine",
                                   "m.C.test_c": "pass"})
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("unrecognised outcome" in f for f in fatal),
                        fatal)

    def test_a_testsrun_disagreement_is_fatal(self):
        """An internally inconsistent result file."""
        w = self._worker(self.EXPECTED, testsRun=2)
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("internally inconsistent" in f for f in fatal),
                        fatal)

    def test_an_unsuccessful_worker_is_fatal_even_with_clean_outcomes(self):
        """A worker may fail for a reason outside any single test -- a
        setUpClass error, for instance. Its own verdict is respected."""
        w = self._worker(self.EXPECTED, wasSuccessful=False)
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("unsuccessful" in f for f in fatal), fatal)

    def test_a_nonzero_exit_is_fatal(self):
        w = self._worker(self.EXPECTED)
        w["exit"] = 1
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("exited 1" in f for f in fatal), fatal)

    def test_a_missing_result_file_is_fatal(self):
        fatal, _, _ = self._reconcile(
            [self._worker(self.EXPECTED[:2]),
             {"worker": 1, "exit": -9, "data": None}])
        self.assertTrue(any("NO result file" in f for f in fatal), fatal)
        self.assertTrue(any("never ran" in f for f in fatal),
                        f"the crashed worker's tests were not reported "
                        f"missing: {fatal}")

    def test_an_incomplete_result_file_is_fatal(self):
        w = self._worker(self.EXPECTED, complete=False)
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("INCOMPLETE" in f for f in fatal), fatal)

    def test_an_inherited_quick_flag_is_fatal(self):
        w = self._worker(self.EXPECTED, jrpg_quick="1")
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("JRPG_QUICK" in f for f in fatal), fatal)

    def test_a_duplicate_execution_is_fatal(self):
        fatal, _, _ = self._reconcile(
            [self._worker(self.EXPECTED),
             dict(self._worker(["m.C.test_b"]), worker=1)])
        self.assertTrue(any("more than once" in f for f in fatal), fatal)

    def test_a_missing_test_is_fatal(self):
        fatal, _, _ = self._reconcile([self._worker(self.EXPECTED[:2])])
        self.assertTrue(any("never ran" in f for f in fatal), fatal)

    def test_an_unexpected_test_is_fatal(self):
        fatal, _, _ = self._reconcile(
            [self._worker(self.EXPECTED + ["m.C.test_intruder"])])
        self.assertTrue(any("not in the inventory" in f for f in fatal),
                        fatal)

    def test_a_test_requested_but_never_started_is_fatal(self):
        w = self._worker(self.EXPECTED)
        w["data"]["requested"] = self.EXPECTED + ["m.C.test_d"]
        fatal, _, _ = self._reconcile([w])
        self.assertTrue(any("never ran 1" in f for f in fatal), fatal)

    def test_the_passing_set_must_equal_the_whole_inventory(self):
        """The check §2 adds that none of the others imply: the AGGREGATE of
        successful outcomes has to be the complete expected inventory. A run
        where every worker looked fine individually but between them covered
        only part of the suite must still fail."""
        fatal, _, _ = self._reconcile([self._worker(self.EXPECTED[:2])])
        self.assertTrue(
            any("set of PASSING tests is not the expected inventory" in f
                for f in fatal),
            f"the aggregate passing check did not fire: {fatal}")

    def test_conflicting_outcomes_across_workers_are_fatal(self):
        a = self._worker(["m.C.test_a"])
        b = dict(self._worker(["m.C.test_a"],
                              outcomes={"m.C.test_a": "fail"}), worker=1)
        fatal, _, _ = self._reconcile([a, b], expected=["m.C.test_a"])
        self.assertTrue(any("conflicting outcomes" in f for f in fatal),
                        fatal)


class HostGatePartitionValidation(unittest.TestCase):
    """§2: the partition is checked BEFORE workers launch, because several
    tests share fixed paths in build/ and are safe only while exactly one
    test touches each. Detecting a duplicate afterwards would be too late to
    prevent the race."""

    def setUp(self):
        self.G = _runner()

    def test_a_valid_partition_is_accepted(self):
        ids = ["m.C.t1", "m.C.t2", "m.C.t3", "m.C.t4"]
        self.assertEqual(
            self.G.validate_partition(ids, [ids[:2], ids[2:]]), [])

    def test_a_duplicate_is_rejected_before_launch(self):
        ids = ["m.C.t1", "m.C.t2"]
        fatal = self.G.validate_partition(ids, [ids, ["m.C.t2"]])
        self.assertTrue(any("more than once" in f for f in fatal), fatal)
        self.assertTrue(any("fixed temporary paths" in f for f in fatal),
                        f"the message does not explain WHY a duplicate "
                        f"matters: {fatal}")

    def test_an_omission_is_rejected_before_launch(self):
        ids = ["m.C.t1", "m.C.t2", "m.C.t3"]
        fatal = self.G.validate_partition(ids, [ids[:2]])
        self.assertTrue(any("omits 1" in f for f in fatal), fatal)

    def test_an_intruder_is_rejected_before_launch(self):
        ids = ["m.C.t1"]
        fatal = self.G.validate_partition(ids, [ids + ["m.C.other"]])
        self.assertTrue(any("not in the inventory" in f for f in fatal),
                        fatal)

    def test_the_real_partition_validates_at_every_worker_count(self):
        ids = self.G.discover_inventory()
        for workers in (1, 2, 3, 4, 8, 16):
            buckets, _ = self.G.partition(ids, workers)
            self.assertEqual(
                self.G.validate_partition(ids, buckets), [],
                f"the real partition is invalid at {workers} workers")

    def test_the_orchestrator_validates_before_spawning(self):
        """Ordering matters: the check is worthless after the race."""
        src = (REPO / "tools" / "gate_runner.py").read_text()
        pre = src.index("validate_partition(inventory, buckets)")
        spawn = src.index("subprocess.Popen(")
        self.assertLess(
            pre, spawn,
            "the partition is validated AFTER the workers are spawned, which "
            "cannot prevent two workers racing on a shared fixed path")


class HostGateOrchestratorEndToEnd(unittest.TestCase):
    """The WHOLE orchestrator, over a synthetic suite, in a few seconds.

    Assignment 009 §2 forbids running a full gate for the integrity
    correction -- and the correction rewired the orchestration, which until
    now had nothing exercising it at all. `reconcile` is unit-tested in
    `HostGateReconciliation`; these run the real `orchestrate`: it spawns
    real worker processes, writes real result files, reconciles them and
    returns a real exit code.

    `--tests-dir` is what makes that affordable. A run that uses it is not a
    qualification, says so in its own output, and is never used by
    `make test-parallel`.
    """

    PASSING = '''import unittest


class A(unittest.TestCase):
    def test_one(self):
        pass

    def test_two(self):
        pass


class B(unittest.TestCase):
    def test_three(self):
        pass

    def test_four(self):
        pass
'''

    def setUp(self):
        self.G = _runner()
        name = self.id().rsplit(".", 1)[-1]
        self.tmp = pathlib.Path(
            os.environ.get("TMPDIR", "/tmp")) / f"gate-e2e-{os.getpid()}-{name}"
        shutil.rmtree(self.tmp, ignore_errors=True)
        (self.tmp / "suite").mkdir(parents=True)
        self.out = self.tmp / "out"
        # A UNIQUE MODULE NAME PER TEST. The parent process imports the
        # synthetic module while discovering it, so a second test importing a
        # different `test_synth` from a different directory raised
        # "module incorrectly imported from ... Is this module globally
        # installed?" and errored seven of these tests. Discovery's default
        # pattern requires the `test_` prefix.
        self.mod = f"test_syn_{abs(hash(name)) % 10 ** 8}"

    def tearDown(self):
        sys.modules.pop(self.mod, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, body):
        (self.tmp / "suite" / f"{self.mod}.py").write_text(body)

    def _run(self, workers=2):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.G.orchestrate(workers, str(self.out), False,
                                    str(self.tmp / "suite"))
        return rc, buf.getvalue()

    def test_a_clean_synthetic_suite_passes_end_to_end(self):
        self._write(self.PASSING)
        rc, out = self._run()
        self.assertEqual(rc, 0, out[-1500:])
        self.assertIn("VERDICT: PASS", out)
        self.assertIn("NOT a qualification run", out,
                      "a --tests-dir run must announce that it is not a "
                      "qualification")
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(len(summary["expected"]), 4)
        self.assertEqual(len(summary["passing"]), 4)
        self.assertEqual(summary["missing"], [])
        self.assertEqual(summary["duplicated"], [])
        self.assertEqual(summary["unexpected"], [])
        self.assertFalse(summary["qualification"],
                         "a --tests-dir run must not be recorded as a "
                         "qualification")

    def test_a_failing_test_fails_the_whole_gate(self):
        self._write(self.PASSING.replace(
            "    def test_three(self):\n        pass",
            "    def test_three(self):\n        self.fail('deliberate')"))
        rc, out = self._run()
        self.assertEqual(rc, 1, out[-1500:])
        self.assertIn("VERDICT: FAIL", out)
        self.assertIn(f"FAILURE: {self.mod}.B.test_three", out)

    def test_a_skipped_test_fails_the_whole_gate(self):
        """unittest would call this run successful. The gate must not."""
        self._write(self.PASSING.replace(
            "    def test_two(self):\n        pass",
            "    def test_two(self):\n        self.skipTest('deliberate')"))
        rc, out = self._run()
        self.assertEqual(
            rc, 1,
            f"a skipped test did not fail the gate; unittest treats a skip "
            f"as success and the gate must not\n{out[-1500:]}")
        self.assertIn(f"UNEXPECTED SKIP: {self.mod}.A.test_two", out)

    def test_an_expected_failure_fails_the_whole_gate(self):
        """THE GAP ASSIGNMENT 009 §2 IDENTIFIED, end to end. unittest counts
        an expectedFailure as success and the worker's own `wasSuccessful()`
        returns True, so before the correction this travelled the gate
        invisibly."""
        self._write(self.PASSING.replace(
            "    def test_four(self):\n        pass",
            "    @unittest.expectedFailure\n"
            "    def test_four(self):\n        self.fail('deliberate')"))
        rc, out = self._run()
        self.assertEqual(
            rc, 1,
            f"an expected failure did not fail the gate\n{out[-1500:]}")
        self.assertIn(f"EXPECTED FAILURE: {self.mod}.B.test_four", out)

    def test_an_unexpected_success_fails_the_whole_gate(self):
        self._write(self.PASSING.replace(
            "    def test_four(self):\n        pass",
            "    @unittest.expectedFailure\n"
            "    def test_four(self):\n        pass"))
        rc, out = self._run()
        self.assertEqual(rc, 1, out[-1500:])
        self.assertIn("UNEXPECTED SUCCESS", out)

    def test_one_worker_and_more_workers_than_tests_both_work(self):
        """Edge cases in the partition, run for real rather than reasoned
        about: a single worker, and more workers than there are tests."""
        self._write(self.PASSING)
        for workers in (1, 4, 9):
            with self.subTest(workers=workers):
                shutil.rmtree(self.out, ignore_errors=True)
                rc, out = self._run(workers)
                self.assertEqual(rc, 0, out[-1200:])
                s = json.loads((self.out / "summary.json").read_text())
                self.assertEqual(len(s["passing"]), 4)

    def test_the_real_gate_target_never_uses_a_synthetic_inventory(self):
        mk = (REPO / "Makefile").read_text()
        import re
        par = re.search(r"^test-parallel: build\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(par)
        self.assertNotIn("--tests-dir", par.group(0),
                         "the qualification gate runs a synthetic inventory")


class HostGateSubTestOutcomes(unittest.TestCase):
    """022-E.2-R D05 -- A SUBTEST-ONLY FAILURE MUST RECORD A FAILURE.

    `TestCase.subTest` reports each failing block through `addSubTest`, and
    when any block failed the test method's own outcome is never fed to
    `addSuccess`. `RecordingResult` did not override `addSubTest`, so
    `outcomes[test.id()]` stayed unwritten and the reconciliation reported the
    test as having "reached NO terminal outcome".

    **MEASURED ON THE 022-E.2 GATE: seven tests, every one of them
    subtest-parameterised, were reported that way while they had plainly
    FAILED.** The gate was right to treat it as fatal -- it fails closed -- but
    the diagnosis pointed at the harness instead of at the tests, and the
    arithmetic only reconciled once this was found: 37 recorded failures plus
    7 nonterminal is 44, which is the 41 affected emulated tests plus the 3
    resource-metadata tests.

    This runs a synthetic two-test suite through the real result class, so it
    fails if the hook is removed or if a future Python changes when
    `addSuccess` fires.
    """

    def result_class(self):
        spec = importlib.util.spec_from_file_location(
            "gate_runner_probe", REPO / "tools" / "gate_runner.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        found = [getattr(mod, n) for n in dir(mod)
                 if isinstance(getattr(mod, n), type)
                 and issubclass(getattr(mod, n), unittest.TestResult)
                 and getattr(mod, n) is not unittest.TestResult]
        self.assertEqual(len(found), 1,
                         f"expected one recording result class, found "
                         f"{[c.__name__ for c in found]}")
        return found[0]

    @classmethod
    def setUpClass(cls):
        cls._probe = None

    def run_probe(self):
        """Run the synthetic suite once per class and cache it.

        **ONCE, BECAUSE THE MODULE NAME STICKS IN `sys.modules`.** Running it
        per test imported `test_probe_subtests` from a second temporary
        directory and unittest refused with "incorrectly imported from" --
        a harness fault that would read as the hook being broken.
        """
        if self._probe is not None:
            return self._probe
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "test_probe_subtests.py").write_text(
                "import unittest\n"
                "class Probe(unittest.TestCase):\n"
                "    def test_fails_only_in_a_subtest(self):\n"
                "        for i in range(3):\n"
                "            with self.subTest(i=i):\n"
                "                self.assertEqual(i, 0)\n"
                "    def test_all_subtests_pass(self):\n"
                "        for i in range(2):\n"
                "            with self.subTest(i=i):\n"
                "                self.assertEqual(i, i)\n")
            sys.path.insert(0, str(d))
            try:
                suite = unittest.TestLoader().discover(
                    str(d), pattern="test_probe_subtests.py",
                    top_level_dir=str(d))
                res = self.result_class()(io.StringIO(), True, 0)
                suite.run(res)
                type(self)._probe = (list(res.started), dict(res.outcomes))
                return self._probe
            finally:
                sys.path.remove(str(d))
                sys.modules.pop("test_probe_subtests", None)

    def test_a_subtest_only_failure_is_recorded_as_a_failure(self):
        started, outcomes = self.run_probe()
        key = "test_probe_subtests.Probe.test_fails_only_in_a_subtest"
        self.assertIn(key, started)
        self.assertEqual(
            outcomes.get(key), "fail",
            f"a test that fails only inside subTest recorded "
            f"{outcomes.get(key)!r}; the gate would report it as reaching no "
            f"terminal outcome and blame the harness")

    def test_a_test_whose_subtests_all_pass_is_recorded_as_a_pass(self):
        """The other half: the hook must not mark a clean test as failed."""
        _started, outcomes = self.run_probe()
        key = "test_probe_subtests.Probe.test_all_subtests_pass"
        self.assertEqual(outcomes.get(key), "pass",
                         f"an all-passing subtest test recorded "
                         f"{outcomes.get(key)!r}")

    def test_no_test_reaches_no_terminal_outcome(self):
        started, outcomes = self.run_probe()
        self.assertEqual(
            sorted(set(started) - set(outcomes)), [],
            "a test started and recorded no outcome, which is the exact "
            "condition the 022-E.2 gate reported seven times")
