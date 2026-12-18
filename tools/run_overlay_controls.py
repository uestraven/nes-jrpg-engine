#!/usr/bin/env python3
"""The nine M2-E overlay negative controls, with both halves of each reported.

    python3 -I tools/run_overlay_controls.py [revision] [--only NAME]

ASSIGNMENT 021-B §7. The nine objectives are binding; this drives them.

WHY THIS DRIVER IS NOT `run_farcall_controls.sh`. That script knows one kind of
check -- a `unittest -k` selection -- and three of these controls are not
testable that way:

  * `bounds` is a STATIC guard. §7: "An expected named assertion failure may be
    valid evidence for a static guard, but a generic build failure is not
    evidence of runtime discrimination." So the build is required to fail AND
    the named assertion message is required to appear in its output.
  * `early_claim` and `shared_service` are detected by the ownership oracle,
    and `no_boundary` by the execution-lifecycle oracle. Those are tools, not
    test cases, and §7 requires each control fail through the mechanism its
    objective names.

EVERY RULE §7 ATTACHES IS ENFORCED HERE RATHER THAN ASSUMED:

  * the patch must apply -- a non-zero exit from the patch script is fatal
  * the mutated artifact must build, EXCEPT for a static control where the
    build failure is the evidence
  * every unittest selection must execute a non-zero number of tests; a key
    that matches nothing is reported as a STALE KEY and not as a result
  * a must-fail outcome must be a GENUINE ASSERTION FAILURE: for a unittest
    selection, `failures=` must appear, because `errors=` alone means the test
    could not run; for a tool, its own FAIL verdict must appear and there must
    be no traceback
  * must-pass outcomes are run, inspected and reported
  * NO control passes merely because a command returned non-zero
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/overlay-controls")
RUN_ID = os.getpid()


class Check:
    """One half of a control: what must fail, or what must pass."""

    def __init__(self, kind, spec, pattern=None, want=None, root="tests"):
        self.kind = kind          # "unit" | "tool" | "static" | "mesen"
        self.spec = spec
        self.pattern = pattern
        #: For a "mesen" check, the TEXT the intended failing assertion must
        #: contain. The overlay set's two controls both fail through one
        #: rendering-safety assertion, so it was hardcoded in the main loop;
        #: BPI-001's fail through their own, so it belongs on the check. The
        #: default preserves the overlay driver's behaviour exactly.
        self.want = want
        #: The test tree a "unit" check discovers from. `tests/` for the
        #: engine suite; the game-owned suites live outside it, and BPI-001's
        #: pose-precedence oracle is one of them.
        self.root = root

    def __str__(self):
        return f"{self.kind}:{self.spec}"


def unit(key, pattern="test_emulated_overlay.py"):
    return Check("unit", key, pattern)


def host(key):
    return Check("unit", key, "test_host_world.py")


def battle(key):
    return Check("unit", key, "test_emulated_battle.py")


def refemu(key):
    """A selection from `test_host_reference_emulator.py`.

    `HostHarnessHygiene` lives there, not in `test_host_world.py`; routing it
    through `host()` selected zero tests and the driver's stale-key guard
    said so.
    """
    return Check("unit", key, "test_host_reference_emulator.py")


def lifecycle(key):
    return Check("unit", key, "test_emulated_overlay_lifecycle.py")


def tool(script):
    return Check("tool", script)


def mesen(item):
    """A pinned-Mesen qualification item, run in the mutated worktree.

    The visibility oracle is a Mesen item rather than a unittest case, so its
    control cannot be driven by a `-k` selection. The item's own exit code is
    the outcome, and the driver additionally requires the failure name the
    intended assertion rather than any failure at all.
    """
    return Check("mesen", item)


def static(message):
    return Check("static", message)


#: name -> (patch, make target, must_fail, must_pass)
#
# THE MUST-PASS HALF IS AS LOAD BEARING AS THE MUST-FAIL HALF. A control that
# broke everything would prove only that the suite notices a broken build.
CONTROLS = {
    "bounds": (
        "break_overlay_bounds.py", "overlay-fixture",
        [static("bov_last is above the approved overlay range")],
        [],
    ),
    "party": (
        "break_overlay_party.py", "overlay-fixture",
        [unit("test_the_party_survives_every_transition")],
        # NARROW ON PURPOSE. Diverting the writer's second chunk means the
        # overlay's upper 32 bytes are never written, so the probe's own
        # coverage checks fail too -- a first version used the whole
        # `EmulatedOverlayBattleSideWrites` class and reported the control as
        # too broad when it was the must-pass set that was wrong.
        # Reconstruction is genuinely unaffected: chunk A still writes the
        # shadow and the mirror.
        [unit("test_the_attribute_shadow_is_rebuilt_after_every_transition")],
    ),
    # THE CORRECTED OWNERSHIP ORACLE'S OWN CONTROL. The check used to bound
    # every writing PC to 512 bytes below `ovp_tick`, which `battle_entry.s`
    # sits inside -- `battle_init_state` is at $EFB2 -- so a FIXED-BANK
    # routine that is not the probe could write the overlay freely and pass.
    # The mutation does exactly that and the foreign writer lands at $EEDA,
    # measured, INSIDE the old window: the correction is stricter, not looser,
    # and this is the evidence for saying so.
    "foreign_writer": (
        "break_overlay_foreign_writer.py", "overlay-fixture",
        [unit("test_no_exploration_write_lands_in_the_overlay_during_a_battle")],
        # The probe's own coverage is untouched: the mutation ADDS a write
        # rather than diverting one, so every byte the probe establishes is
        # still established.
        [unit("test_the_overlay_is_not_read_between_release_and_reconstruction")],
    ),
    "early_claim": (
        "break_overlay_early_claim.py", "overlay-fixture",
        [tool("qualify_overlay_ownership.py")],
        [unit("EmulatedOverlayRestoration")],
    ),
    # §8.2 ATTACHES A SPECIFIC REQUIREMENT HERE. The control must fail
    # through the execution-lifecycle oracle, AND a MATCHED POISONED-MEMORY
    # workload must be exercised on the broken build and shown to pass --
    # demonstrating that the independent oracle detects the violation where
    # the memory-integrity and visual-restoration oracles do not. The poison
    # class injects all five patterns on exactly the scenarios the 021-A
    # trace showed produce no overlay access on the continuation frame.
    "no_boundary": (
        "break_overlay_no_boundary.py", "world",
        [tool("qualify_scene_lifecycle.py"),
         host("test_battle_restore_leaves_the_phase_set_and_asks_for_a_reload"),
         # A SECOND, INDEPENDENT CONSEQUENCE, found by running the sweep and
         # moved here from the must-pass set rather than explained away.
         # Without the boundary, `battle_restore` clears `bt_phase`
         # immediately -- so there is a window in which `bt_phase` reads OFF
         # and rendering is ON while `battle_fade_out`'s palette is still
         # installed. Measured on the broken build: the first frame matching
         # "exploration is back" has a UNIFORM $0F background, a black
         # screen. The corrected build holds the phase until reconstruction
         # finishes, so the same readiness condition identifies a real
         # restored frame. This is a lifecycle defect with a visible
         # consequence, not a memory one, which is why the memory and
         # displayed-palette oracles below still pass.
         lifecycle("EmulatedOverlayFirstRestoredFrame")],
        [battle("EmulatedBattleReturnLifecycle"),
         unit("EmulatedOverlayPoisonInstrumented"),
         lifecycle("EmulatedOverlayClampLifecycle")],
    ),
    "no_shadow_rebuild": (
        "break_overlay_no_shadow_rebuild.py", "overlay-fixture",
        [tool("qualify_overlay_reconstruction.py"),
         unit("test_the_attribute_shadow_is_rebuilt_after_every_transition")],
        [unit("EmulatedOverlayBattleSideWrites")],
    ),
    "stale_staging": (
        "break_overlay_stale_staging.py", "overlay-fixture",
        [tool("qualify_overlay_reconstruction.py"),
         unit("test_the_staging_arrays_are_invalidated_not_merely_left")],
        [unit("EmulatedOverlayBattleSideWrites")],
    ),
    "shared_service": (
        "break_overlay_shared_service.py", "overlay-fixture",
        [tool("qualify_overlay_ownership.py")],
        [unit("EmulatedOverlayBattleSideWrites")],
    ),
    # THE MUST-FAIL HAS TO RUN ON THE FIXTURE. The patch is in
    # `overlay_probe.s`, which only the fixture links, so a selection from
    # `test_emulated_battle.py` -- which boots the PRODUCTION ROM -- would
    # pass whatever the patch did. `EmulatedOverlayArrivalRecord` is the
    # fixture-side return test.
    "arrival": (
        "break_overlay_arrival.py", "overlay-fixture",
        [unit("EmulatedOverlayArrivalRecord")],
        [unit("test_nothing_immediately_outside_the_range_is_overwritten")],
    ),
    # ---- THE 29th CONTROL OBJECTIVE (021-C.2 §4) ----
    # The corrected visibility oracle, and its two reproductions. The first
    # leaves the destination black forever; the second RECOVERS, so only the
    # register criterion fires and the control proves the oracle catches a
    # TRANSIENT one-frame defect rather than only a permanent one.
    #
    # `make build` is needed in the worktree as well as `make world`: the
    # Mesen driver stats the diagnostic ROM.
    "visibility_black_frame": (
        "break_visibility_black_frame.py", "world",
        [mesen("world-visibility")],
        [refemu("HostHarnessHygiene")],
    ),
    "visibility_transient_black": (
        "break_visibility_transient_black.py", "world",
        [mesen("world-visibility")],
        [refemu("HostHarnessHygiene")],
    ),

    "uninitialised": (
        "break_overlay_uninitialised.py", "overlay-fixture",
        [unit("test_the_probe_runs_and_reports_no_mismatch"),
         unit("test_the_whole_range_holds_the_pattern_the_probe_reports")],
        # ON THE FIXTURE, not the production ROM: a production selection
        # would pass trivially because the production build links no probe.
        #
        # NARROWED, because this control REMOVES THE PREMISE of one test in
        # `EmulatedOverlayRestoration`.
        # `test_the_attribute_shadow_is_rebuilt_after_every_transition`
        # asserts the 256 reconstructed bytes CHANGED across the return, and
        # that only means something if the battle left a hostile pattern
        # there. With the write pass gone nothing poisons the overlay, so the
        # before and after samples are legitimately identical and the
        # assertion fails on correct bytes -- verified by dumping them. The
        # three tests below keep their premises: the staging gate, the party
        # block and the streamer do not depend on the probe having written
        # anything.
        [unit("test_the_staging_arrays_are_invalidated_not_merely_left"),
         unit("test_the_party_survives_every_transition"),
         unit("test_exploration_is_controllable_and_streams_after_every_round")],
    ),
}


def sh(cmd, cwd=None, log=None, timeout=5400):
    r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str),
                       capture_output=True, text=True, timeout=timeout)
    text = r.stdout + r.stderr
    if log:
        log.write_text(text)
    return r.returncode, text


def run_unit(wt, check, log):
    root = getattr(check, "root", "tests")
    rc, text = sh(["python3", "-I", "-m", "unittest", "discover",
                   "-s", root, "-t", root, "-p", check.pattern,
                   "-k", check.spec, "-v"], cwd=wt, log=log)
    ran = re.search(r"^Ran (\d+) test", text, re.M)
    n = int(ran.group(1)) if ran else 0
    failures = 0
    m = re.search(r"failures=(\d+)", text)
    if m:
        failures = int(m.group(1))
    errors = 0
    m = re.search(r"errors=(\d+)", text)
    if m:
        errors = int(m.group(1))
    return {"rc": rc, "ran": n, "failures": failures, "errors": errors,
            "text": text}


def run_mesen(wt, check, log, expect_text=None):
    rc, text = sh(["python3", "-I", "tools/container/qualify.py",
                   "--out", "/tmp/ctl-mesen-" + check.spec,
                   "--only", check.spec], cwd=wt, log=log, timeout=3600)
    fails = [ln.strip() for ln in text.splitlines()
             if ln.strip().startswith("FAIL ")]
    return {"rc": rc, "ran": 1, "fails": fails,
            "attributed": any(expect_text in f for f in fails)
                          if expect_text else None,
            "traceback": "Traceback (most recent call last)" in text,
            "text": text}


def run_tool(wt, check, log):
    rc, text = sh(["python3", "-I", f"tools/{check.spec}"], cwd=wt, log=log)
    return {"rc": rc, "ran": 1,
            "verdict_fail": bool(re.search(r"^FAIL", text, re.M)),
            "traceback": "Traceback (most recent call last)" in text,
            "text": text}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("revision", nargs="?", default="HEAD")
    ap.add_argument("--only")
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    names = [a.only] if a.only else list(CONTROLS)
    results = {}

    for name in names:
        patch, target, must_fail, must_pass = CONTROLS[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        # A UNIQUE PATH PER RUN, because a fixed one is not reliably
        # reclaimable. `isolated_build.sh` refuses an existing directory by
        # design, and an aborted Mesen run leaves
        # `build/mesen/*/.mesen-home/.config/Mesen2/Debugger` without owner
        # write permission -- so `git worktree remove --force` reports "is not
        # a working tree" (it was already deregistered) and `shutil.rmtree`
        # raises PermissionError. With `ignore_errors=True` that failure was
        # SILENT and every later run of the same control reported
        # `BUILD FAILED` / `NOT PROVEN` for a reason that had nothing to do
        # with the control. The run id makes a stale directory unable to
        # block anything; cleanup is still attempted, and now reported.
        wt = pathlib.Path(f"/tmp/overlay-control-{name}-{RUN_ID}")
        if wt.exists():
            subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                           cwd=REPO, capture_output=True)
            try:
                shutil.rmtree(wt)
            except OSError as exc:
                print(f"  cannot reclaim {wt}: {exc}", flush=True)

        verdicts = []
        rc, text = sh([str(REPO / "tools" / "isolated_build.sh"),
                       a.revision, str(wt), str(REPO / "tools" / patch),
                       target], log=OUT / f"{name}.build")
        static_checks = [c for c in must_fail if c.kind == "static"]

        if static_checks:
            # THE BUILD FAILURE *IS* THE EVIDENCE, and it must be the NAMED
            # assertion rather than any build failure at all.
            for c in static_checks:
                if rc == 0:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     "the build SUCCEEDED; the static guard "
                                     "did not reject it"))
                elif c.spec in text:
                    verdicts.append((True, "MUST FAIL", str(c),
                                     "rejected by the NAMED assertion"))
                else:
                    verdicts.append((False, "MUST FAIL", str(c),
                                     "the build failed WITHOUT the named "
                                     "assertion -- a generic build failure "
                                     "is not evidence"))
            # A static control still has to prove the patch applied.
            if "negative control applied" not in text:
                verdicts.append((False, "PATCH", patch,
                                 "the patch script did not report applying"))
        elif rc != 0:
            verdicts.append((False, "BUILD", target,
                             "the mutated artifact did not build"))
            print("  BUILD FAILED"); print("\n".join(text.splitlines()[-12:]))
        else:
            sha = re.search(r"^sha256\s+(\S+)", text, re.M)
            print(f"  built: {sha.group(1)[:16] if sha else '?'}...")
            # test_emulated_world reads build/generated/world_defs.inc at
            # import time and a fixture-only build never produces it.
            sh(["make", "world-assets"], cwd=wt,
               log=OUT / f"{name}.assets")
            if target != "world":
                sh(["make", "world"], cwd=wt, log=OUT / f"{name}.prod")
            if any(c.kind == "mesen" for c in must_fail + must_pass):
                # The Mesen driver stats the diagnostic ROM even for a
                # production item, so a world-only worktree cannot run one.
                sh(["make", "build"], cwd=wt, log=OUT / f"{name}.diag")

            for c, expect_fail in ([(c, True) for c in must_fail
                                    if c.kind != "static"]
                                   + [(c, False) for c in must_pass]):
                log = OUT / f"{name}.{c.kind}.{c.spec.replace('/', '_')}.log"
                label = "MUST FAIL" if expect_fail else "MUST PASS"
                if c.kind == "unit":
                    r = run_unit(wt, c, log)
                    if r["ran"] == 0:
                        verdicts.append((False, label, str(c),
                                         "SELECTED NO TESTS -- STALE KEY"))
                    elif expect_fail:
                        ok = r["failures"] > 0
                        why = (f"{r['failures']} genuine assertion "
                               f"failure(s) of {r['ran']}" if ok else
                               (f"{r['errors']} ERROR(s) but no assertion "
                                f"failure -- not a genuine discriminating "
                                f"failure" if r["errors"] else
                                f"all {r['ran']} passed -- NOT "
                                f"DISCRIMINATING"))
                        verdicts.append((ok, label, str(c), why))
                    else:
                        ok = r["rc"] == 0
                        verdicts.append((ok, label, str(c),
                                         f"{r['ran']} test(s) "
                                         + ("passed" if ok else
                                            f"FAILED -- too broad "
                                            f"({r['failures']}f/"
                                            f"{r['errors']}e)")))
                elif c.kind == "mesen":
                    # Both visibility controls must fail through the SAME
                    # named assertion, not through any failure at all.
                    want = (c.want or
                            "drawn with the PPUMASK rendering bits "
                            "enabled")
                    r = run_mesen(wt, c, log, want)
                    if expect_fail:
                        ok = (r["rc"] != 0 and r["attributed"]
                              and not r["traceback"])
                        why = (f"failed through the intended assertion "
                               f"({len(r['fails'])} failing check(s))" if ok
                               else ("the item CRASHED" if r["traceback"]
                                     else "did not fail through the intended "
                                          "rendering-safety assertion"))
                        verdicts.append((ok, label, str(c), why))
                    else:
                        ok = r["rc"] == 0
                        verdicts.append((ok, label, str(c),
                                         "the item passed" if ok else
                                         "the item FAILED -- too broad"))
                else:
                    r = run_tool(wt, c, log)
                    if expect_fail:
                        ok = (r["rc"] != 0 and r["verdict_fail"]
                              and not r["traceback"])
                        why = ("the oracle reported FAIL" if ok else
                               ("the oracle CRASHED rather than failing"
                                if r["traceback"] else
                                "the oracle did not report FAIL -- NOT "
                                "DISCRIMINATING"))
                        verdicts.append((ok, label, str(c), why))
                    else:
                        ok = r["rc"] == 0
                        verdicts.append((ok, label, str(c),
                                         "the oracle passed" if ok else
                                         "the oracle FAILED -- too broad"))

        for ok, label, what, why in verdicts:
            mark = "ok " if ok else "***"
            print(f"  {mark} {label}  {what}: {why}", flush=True)
        results[name] = all(ok for ok, _, _, _ in verdicts) and bool(verdicts)
        print(f"  -> {'DISCRIMINATING' if results[name] else 'NOT PROVEN'}")
        print(f"  worktree kept at {wt}\n", flush=True)

    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)
    for name in names:
        print(f"  {name:20s} "
              f"{'DISCRIMINATING' if results[name] else '*** NOT PROVEN ***'}")
    bad = [n for n in names if not results[n]]
    print()
    if bad:
        print(f"{len(bad)} of {len(names)} control(s) not proven: {bad}")
        return 1
    print(f"all {len(names)} controls discriminate, both halves.")
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# run_table -- the per-control orchestration, shared.
#
# **ADDED BY 025-E, AND `run_m2f4_controls.py` KEEPS ITS OWN COPY.** That copy
# predates this function and is not touched, because the anchor test parses
# that driver's source and a refactor there buys nothing a qualification needs.
# What this prevents is a THIRD copy: every driver written from here on calls
# this one.
#
# Each control is (patch, make target, must_fail, must_pass). A unique worktree
# path per run, because an aborted run leaves a directory `isolated_build.sh`
# correctly refuses, and a driver that reuses one path reports BUILD FAILED for
# a reason unrelated to the control.
# ---------------------------------------------------------------------------
def run_table(controls, out, rev, repo, tag, only=None):
    import os
    names = [only] if only else list(controls)
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in names:
        patch, target, must_fail, must_pass = controls[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        wt = pathlib.Path(f"/tmp/{tag}-ctl-{name}-{os.getpid()}")
        log = out / f"{name}.build.log"
        rc = sh(["bash", str(repo / "tools" / "isolated_build.sh"), rev,
                 str(wt), f"tools/{patch}", target], log=log)
        rc = rc[0] if isinstance(rc, tuple) else rc
        if rc != 0:
            print(f"  BUILD FAILED -- see {log}")
            results[name] = (False, "build failed")
            sh(["git", "worktree", "remove", "--force", str(wt)], cwd=repo)
            continue
        verdicts = []
        for c, expect_fail in ([(c, True) for c in must_fail]
                               + [(c, False) for c in must_pass]):
            clog = out / f"{name}.{c.spec.replace('/', '_')}.log"
            r = run_unit(wt, c, clog)
            if r["ran"] == 0:
                # A KEY THAT MATCHES NOTHING EXITS NON-ZERO UNDER DISCOVERY,
                # which a naive driver reads as "FAILED as required".
                verdicts.append((False, str(c),
                                 "SELECTED NO TESTS -- STALE KEY"))
            elif expect_fail:
                ok = r["failures"] > 0
                verdicts.append((ok, str(c),
                                 f"{r['failures']} assertion failure(s) of "
                                 f"{r['ran']}" if ok else
                                 "no assertion failure -- NOT "
                                 "DISCRIMINATING"))
            else:
                ok = r["failures"] == 0 and r["errors"] == 0
                verdicts.append((ok, str(c),
                                 f"{r['ran']} passed" if ok else
                                 f"{r['failures']}f/{r['errors']}e in a "
                                 f"MUST-PASS selection"))
        for ok, what, why in verdicts:
            print(f"  {'PASS' if ok else '**FAIL**':10} {what:56} {why}")
        # **A CONTROL WITH NO MUST-FAIL HALF DISCRIMINATES NOTHING, AND THE
        # SUMMARY MUST NOT SAY IT DOES.** A patch whose defect is masked by an
        # earlier check is a real finding -- the inner check is defence in
        # depth -- but reporting it as DISCRIMINATING alongside controls that
        # actually broke an oracle is the kind of summary 020-G §4 forbids.
        results[name] = (all(v[0] for v in verdicts),
                         "" if must_fail else "must-pass only: the defect is "
                                              "MASKED by an earlier check")
        sh(["git", "worktree", "remove", "--force", str(wt)], cwd=repo)
    print("=" * 70)
    bad = [n for n, (ok, _w) in results.items() if not ok]
    for n, (ok, why) in sorted(results.items()):
        label = ("*** NOT PROVEN" if not ok
                 else "MASKED" if why.startswith("must-pass only")
                 else "DISCRIMINATING")
        print(f"  {label:18} {n}  {why}")
    print(f"\n  {len(results)} control(s), {len(results) - len(bad)} "
          f"discriminating, {len(bad)} not proven")
    print("\n  READ THE PER-CONTROL HALVES, NOT THIS SUMMARY.")
    return 1 if bad else 0
