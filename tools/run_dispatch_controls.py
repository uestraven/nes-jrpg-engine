#!/usr/bin/env python3
"""The nine negative controls 022-B §10 requires.

EACH CONTROL MUST SATISFY THREE THINGS, and this driver checks all three
because 020-G §4 made two of them mandatory and M2-D paid an hour learning
why:

  the patch MUST APPLY to the current sources -- a control anchored on code a
    later assignment rewrote prints BUILD FAILED and proves nothing;
  the MUST-FAIL check must fail THROUGH THE INTENDED ASSERTION -- a generic
    non-zero exit is not evidence, so each control names a marker string that
    has to appear in the output;
  the MUST-PASS check must SELECT A NON-ZERO NUMBER OF TESTS -- `unittest -k`
    with a name nothing matches exits non-zero under discovery, which a driver
    can misread as "failed as required".

WHY THE DISCRIMINATORS ARE SCOPED TO ONE BUILD. `qualify_dispatch_ordering.py`
exits non-zero on an UNPATCHED tree, because Candidate A genuinely diverges on
four ordered sequences -- that is a finding about the candidate, not a broken
build. A control whose check already fails before the patch discriminates
nothing, so controls on Candidate B run the tool against the baseline and B
only, where it exits 0 clean.

Worktrees carry a UNIQUE PATH PER RUN and a cleanup failure is REPORTED rather
than swallowed: an aborted Mesen run leaves a directory without owner write
permission, and `ignore_errors=True` hid that until every later run of the same
control reported BUILD FAILED.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/dispatch-controls")
RUN_ID = os.getpid()


class Tool:
    """A qualification tool that must exit non-zero AND name its assertion."""

    def __init__(self, script, marker, roms=()):
        self.script, self.marker, self.roms = script, marker, roms

    def __str__(self):
        r = (" --roms " + " ".join(self.roms)) if self.roms else ""
        return f"tool:{self.script}{r}"

    def run(self, wt, log):
        cmd = [sys.executable, "-I", str(wt / "tools" / self.script)]
        if self.roms:
            cmd += ["--roms"] + [str(wt / r) for r in self.roms]
        r = subprocess.run(cmd, cwd=wt, capture_output=True, text=True)
        log.write_text(r.stdout + r.stderr)
        return r.returncode, (r.stdout + r.stderr)


class Unit:
    """A host-test selection."""

    def __init__(self, key, pattern="test_host_*.py"):
        self.key, self.pattern = key, pattern

    def __str__(self):
        return f"unit:{self.key}"

    def run(self, wt, log):
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests",
             "-p", self.pattern, "-k", self.key, "-v"],
            cwd=wt, capture_output=True, text=True)
        txt = r.stdout + r.stderr
        log.write_text(txt)
        n = 0
        for line in txt.splitlines():
            if line.startswith("Ran ") and " test" in line:
                try:
                    n = int(line.split()[1])
                except ValueError:
                    pass
        return r.returncode, txt, n


# name -> (patch, targets to build, must-fail checks, must-pass checks)
#
# **SEVEN OF 022-B's NINE CONTROLS ARE RETIRED, NOT DELETED, AND NOT BROKEN.**
# 022-C.1 adopted Candidate B into production and RETIRED BOTH DISPATCHER
# CANDIDATES -- the `candidate-a` and `candidate-b` make targets, Candidate
# B's `cp_resolve` resolve window and Candidate A's input latch are all gone,
# along with `src/world/combat_probe.s`. Every control that patched one of
# them therefore cannot apply, and would print `BUILD FAILED` an hour into a
# sweep.
#
# They are listed in RETIRED below WITH THE REASON, because a control that
# quietly vanishes from a driver is indistinguishable from one nobody noticed
# was stale -- and because their FIRST-SWEEP EVIDENCE IS THE 022-B
# QUALIFICATION RECORD and stands: nine of nine discriminating, logged in
# `evidence/m2f-execution/`. What is no longer true is that they can be
# RE-RUN, and that is a consequence of the Executive's decision to retire the
# candidates, not a defect in the controls.
#
# `HostPythonDriverControlAnchors` found all seven in about a second, in the
# gate, which is that class's entire purpose.
CONTROLS = {
    "res_bank_wrong": (
        "break_res_bank_wrong.py", ["world"],
        [Tool("qualify_battle_res_bank.py", "is bank 1, want 6")],
        [Unit("HostBattleSceneContract")]),
    "res_bank_stale": (
        "break_res_bank_stale.py", ["world"],
        [Tool("qualify_battle_res_bank.py", "is bank 6, want 1")],
        [Unit("HostBattleSceneContract")]),
}

#: **RETIRED WITH THE THING THEY TESTED.** Each entry is (patch, why). The
#: driver does not run these and `HostPythonDriverControlAnchors` does not
#: anchor-check them, because the code they patch no longer exists -- but a
#: qualification report that cites 022-B's nine controls must cite this table
#: with them.
RETIRED = {
    "dispatch_every_frame": (
        "break_dispatch_every_frame.py",
        "patches Candidate B's `cp_resolve` resolve window, which 022-C "
        "§6.3 did not adopt: M2-F.1 has no action resolution to put in it"),
    "dispatch_two_far_calls": (
        "break_dispatch_two_far_calls.py",
        "patches the two-candidate dispatch branch, which no longer exists"),
    "latch_absent": (
        "break_latch_absent.py",
        "patches Candidate A's input latch; Candidate A was REJECTED and its "
        "make target is gone"),
    "latch_not_cleared": (
        "break_latch_not_cleared.py",
        "patches Candidate A's input latch; see latch_absent"),
    "playback_input_deferred": (
        "break_playback_input_deferred.py",
        "patches Candidate A's deferred-input path; see latch_absent"),
    "publication_stale": (
        "break_publication_stale.py",
        "patches Candidate B's resolve window; see dispatch_every_frame"),
    "animation_cadence": (
        "break_animation_cadence.py",
        "patches Candidate B's resolve window; see dispatch_every_frame"),
}


def sh(cmd, cwd, log):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    log.write_text(r.stdout + r.stderr)
    return r.returncode, r.stdout + r.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("revision", nargs="?", default="HEAD")
    ap.add_argument("--only")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    names = [a.only] if a.only else list(CONTROLS)
    results = {}

    for name in names:
        patch, targets, must_fail, must_pass = CONTROLS[name]
        print("=" * 72)
        print(f"CONTROL: {name}  ({patch})")
        print("=" * 72, flush=True)
        wt = pathlib.Path(f"/tmp/dispatch-control-{name}-{RUN_ID}")
        if wt.exists():
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                           cwd=REPO, capture_output=True)
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  cannot reclaim {wt}: {exc}", flush=True)

        rc, _ = sh(["git", "worktree", "add", "--detach", str(wt), a.revision],
                   REPO, OUT / f"{name}.worktree")
        if rc:
            print("  *** could not create the worktree"); results[name] = False
            continue

        rc, txt = sh([sys.executable, "-I", str(REPO / "tools" / patch)],
                     wt, OUT / f"{name}.patch")
        if rc or "negative control applied" not in txt:
            print("  *** THE PATCH DID NOT APPLY -- the control proves nothing")
            print("     " + txt.strip().splitlines()[-1][:100] if txt.strip() else "")
            results[name] = False
            continue
        print("  patch applied")

        built = True
        for tgt in targets:
            if tgt == "world":
                # ASSETS FIRST. "Regenerating assets is a build": running the
                # link against stale generated tables compares new tables
                # with an old ROM, and the symptom is arithmetic that cannot
                # be wrong.
                rc, _ = sh(["make", "world-assets"], wt, OUT / f"{name}.assets")
                if rc == 0:
                    rc, _ = sh(["make", "world"], wt, OUT / f"{name}.build-world")
            else:
                rc, _ = sh(["make", tgt], wt, OUT / f"{name}.build-{tgt}")
            if rc:
                print(f"  *** BUILD FAILED for target {tgt}")
                built = False
                break
        if targets and not built:
            results[name] = False
            continue
        if targets:
            print(f"  built: {', '.join(targets)}")

        verdicts = []
        for c in must_fail:
            if isinstance(c, Unit):
                rc, txt, n = c.run(wt, OUT / f"{name}.mustfail.{c.key}.log")
                if n == 0:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     "SELECTED NO TESTS -- STALE KEY"))
                elif rc != 0:
                    verdicts.append((True, "MUST FAIL", str(c),
                                     f"{n} test(s) selected, failed as required"))
                else:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     f"{n} test(s) selected and ALL PASSED"))
            else:
                rc, txt = c.run(wt, OUT / f"{name}.mustfail.{c.script}.log")
                if rc == 0:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     "the tool exited 0 -- not discriminating"))
                elif c.marker in txt:
                    verdicts.append((True, "MUST FAIL", str(c),
                                     f"failed naming {c.marker!r}"))
                else:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     f"failed WITHOUT {c.marker!r} -- a generic "
                                     "failure is not evidence"))
        for c in must_pass:
            rc, txt, n = c.run(wt, OUT / f"{name}.mustpass.{c.key}.log")
            if n == 0:
                verdicts.append((False, "MUST PASS", str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif rc == 0:
                verdicts.append((True, "MUST PASS", str(c), f"{n} test(s) passed"))
            else:
                verdicts.append((False, "MUST PASS", str(c),
                                 f"{n} test(s) selected and FAILED -- too broad"))

        for ok, half, what, why in verdicts:
            print(f"  {'ok ' if ok else 'BAD'} {half}  {what}: {why}")
        good = all(v[0] for v in verdicts)
        results[name] = good
        print(f"  -> {'DISCRIMINATING' if good else 'NOT PROVEN'}\n", flush=True)
        print(f"  worktree kept at {wt}\n", flush=True)

    print("=" * 72)
    ok = sum(1 for v in results.values() if v)
    for n, v in results.items():
        print(f"  {'DISCRIMINATING' if v else 'NOT PROVEN    '}  {n}")
    print(f"\n{ok} of {len(results)} controls discriminating")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
