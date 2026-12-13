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
CONTROLS = {
    "res_bank_wrong": (
        "break_res_bank_wrong.py", ["world"],
        [Tool("qualify_battle_res_bank.py", "is bank 1, want 6")],
        [Unit("HostBattleSceneContract")]),
    "res_bank_stale": (
        "break_res_bank_stale.py", ["world"],
        [Tool("qualify_battle_res_bank.py", "is bank 6, want 1")],
        [Unit("HostBattleSceneContract")]),
    "dispatch_every_frame": (
        "break_dispatch_every_frame.py", ["world", "candidate-b"],
        [Tool("qualify_dispatch_ordering.py", "never left",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-b.nes"])],
        [Unit("HostBattleSceneContract")]),
    "dispatch_two_far_calls": (
        "break_dispatch_two_far_calls.py", [],
        [Unit("HostBattleSceneContract")],
        [Unit("HostApprovedFadeRamp")]),
    "latch_absent": (
        "break_latch_absent.py", ["world", "candidate-a"],
        [Tool("qualify_dispatch_input.py", "PROBLEM",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-a.nes"])],
        [Unit("HostBattleSceneContract")]),
    "latch_not_cleared": (
        "break_latch_not_cleared.py", ["world", "candidate-a"],
        [Tool("qualify_dispatch_input.py", "PROBLEM",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-a.nes"])],
        [Unit("HostBattleSceneContract")]),
    "playback_input_deferred": (
        "break_playback_input_deferred.py", ["world", "candidate-a"],
        [Tool("qualify_dispatch_input.py", "DEFERRED",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-a.nes"])],
        [Unit("HostBattleSceneContract")]),
    "publication_stale": (
        "break_publication_stale.py", ["world", "candidate-b"],
        [Tool("qualify_dispatch_presentation.py", "PROBLEMS",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-b.nes"])],
        [Unit("HostBattleSceneContract")]),
    "animation_cadence": (
        "break_animation_cadence.py", ["world", "candidate-b"],
        [Tool("qualify_dispatch_ordering.py", "CADENCE FAIL",
              roms=["build/jrpg-engine-demo.nes", "build/jrpg-candidate-b.nes"])],
        [Unit("HostBattleSceneContract")]),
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
