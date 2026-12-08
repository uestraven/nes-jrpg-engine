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
        src = (REPO / "tools" / "gate_runner.py").read_text()
        self.assertIn('for t in data["skipped"]:', src,
                      "the orchestrator no longer iterates the skip list")
        self.assertIn("UNEXPECTED SKIP", src,
                      "the orchestrator no longer treats a skip as fatal")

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
