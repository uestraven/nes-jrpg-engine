#!/usr/bin/env python3
"""The M2-F.2 scheduler-prototype negative controls (022-E.1 §1).

Four controls over the E.1-G prototype. Each reintroduces a defect that was
actually made and actually found during 022-E.1, and each must make a named
feasibility script FAIL while leaving a named half of the evidence PASSING --
so a control that breaks everything, or nothing, is visible as such.

**THE TWO MANDATORY CHECKS RUN FIRST, EVERY TIME.** 020-G §4 requires that
every control's patch still apply to the current sources and that every key
select a non-zero number of checks. This driver is NOT in
`HostPythonDriverControlAnchors.DRIVERS`, deliberately: that class applies
patches to PRODUCTION sources and requires every key to name a unittest class
or method, and these controls patch an evidence-tree prototype and select
sections of a standalone script. So the checks are performed HERE, before any
patch is applied, and the run refuses to proceed if either fails.

**When the prototype becomes production code in E.2, these controls must move
into a gate-anchored driver.** A control driver outside the gate is exactly the
condition `HostPythonDriverControlAnchors` was written to end, and leaving one
outside is acceptable only while what it patches is not shipped.

Usage:
    python3 tools/run_scheduler_controls.py [name ...]
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
#: The prototype tree a control may patch. Nothing outside it is touched, and
#: `src/` is deliberately absent: 022-E.1 §6 forbids production-source change.
#:
#: **`tools/nesemu` TRAVELS WITH IT, AND LEAVING IT OUT MADE EVERY CONTROL
#: LIE.** The copied scripts resolve the repository from their OWN location, so
#: without the emulator package in the tree every one of them died with
#: `ModuleNotFoundError: No module named 'nesemu'` -- and the sweep read four
#: non-zero exits as four controls doing their job. It is copied, not
#: symlinked, so a control cannot reach back into the real tree.
TREE = ("evidence/m2f2-feasibility", "evidence/m2f2-planning",
        "tools/nesemu")
DRIVE = "evidence/m2f2-feasibility/scheduler_drive.py"
BUDGET = "evidence/m2f2-feasibility/scheduler_budget.py"
FRESH = "evidence/m2f2-feasibility/scheduler_freshness.py"
SEED = "evidence/m2f2-feasibility/seed_qualification.py"
ORDER = "evidence/m2f2-feasibility/ordering_extended.py"
LIFE = "evidence/m2f2-feasibility/lifecycle_recomposition.py"
INPUT = "evidence/m2f2-feasibility/input_policy.py"
AUTH = "evidence/m2f2-feasibility/freshness_authoritative.py"


class Control:
    """One control: a patch, a script that must fail, a section that must pass.

    `must_fail` names the script whose exit status must become non-zero and a
    substring that must appear among its reported problems -- a control that
    fails a script for an unrelated reason proves nothing about the oracle it
    is aimed at.

    `must_pass` names a section heading that must still be reported without a
    problem, so the patch is shown to be targeted rather than destructive.
    """

    def __init__(self, name, patch, must_fail, expect, must_pass, why,
                 raises=False):
        self.name = name
        self.patch = patch
        self.must_fail = must_fail
        #: **NO CONTROL MAY HAVE AN EMPTY EXPECTATION.** `overlap` was written
        #: with one, so `matched` was unconditionally true and it reported
        #: DISCRIMINATING on a `ModuleNotFoundError` that had nothing to do
        #: with the defect -- while the three controls with expectations
        #: correctly reported FAILED FOR THE WRONG REASON. An empty expect is
        #: the same shape as a must-fail key that selects no tests.
        assert expect, f"{name}: a control with no expectation proves nothing"
        self.expect = expect
        #: True when the defect stops the prototype EXECUTING rather than
        #: producing a wrong answer, so the expected text is an emulator
        #: diagnostic and cannot appear in the script's source.
        self.raises = raises
        self.must_pass = must_pass
        self.why = why


CONTROLS = {
    "budget": Control(
        "budget", "break_sched_budget_in_scratch.py", BUDGET,
        "budget is 2",
        "FUNCTIONAL CORRECTNESS IS UNAFFECTED: scheduler_drive.py still passes",
        "the per-invocation bound vanishes while every functional result "
        "stays correct"),
    "anonlabel": Control(
        "anonlabel", "break_sched_anonymous_label.py", DRIVE,
        "acting order",
        "the budget qualification's roll sections still pass",
        "stage 3 branches into do_init and no actor is ever published"),
    "overlap": Control(
        "overlap", "break_sched_state_overlap.py", DRIVE,
        "undocumented opcode",
        #: **NO MUST-PASS HALF, DECLARED RATHER THAN FAKED.** This defect stops
        #: the prototype EXECUTING, so every script fails and nothing can be
        #: shown to survive it. That makes it a WEAKER control than the other
        #: three -- it cannot demonstrate that the patch is targeted -- and
        #: saying so is the point. Reporting the second script's correct
        #: failure as "UNEXPECTED FAILURE" dressed a complete break up as a
        #: half-passing one.
        None,
        "the state stand-ins overlap the code image and execution runs off "
        "the end of init_one",
        raises=True),
    "presowner": Control(
        "presowner", "break_sched_presentation_owns_actor.py", FRESH,
        "turn it was never selected for",
        "the functional driver is unaffected: it never reads the ownership "
        "split",
        "the presentation writes act_actor, collapsing step 1 of the "
        "structural freshness argument"),
    "splitsort": Control(
        "splitsort", "break_sched_split_sort.py", FRESH,
        "partial orders observed",
        "the functional driver still passes: it samples cb_order only at "
        "stage transitions, never mid-sort",
        "construction and sorting split across invocations, so a built but "
        "unsorted order is visible at a frame boundary"),
    "seedinputs": Control(
        "seedinputs", "break_sched_seed_checks_inputs.py", SEED,
        "fallback not installed for",
        "the functional driver is unaffected: it seeds directly, never "
        "through cb_seed",
        "the non-zero fallback tests the inputs, letting 255 of 256 "
        "zero-producing combinations reach a fixed-point generator state"),
    "indexguard": Control(
        "indexguard", "break_sched_no_index_guard.py", ORDER,
        "was not contained",
        "the functional driver still passes: a well-formed order never "
        "contains an invalid entry",
        "the invalid-index guard removed, so $08-$FE reaches the combatant "
        "arrays and can be published as an actor"),
    "envresets": Control(
        "envresets", "break_sched_env_resets_round.py", LIFE,
        "changed",
        "the functional driver never recomposes, so it is unaffected",
        "environment-only recomposition falls through and resets the round"),
    "inputreplay": Control(
        "inputreplay", "break_sched_input_replay.py", INPUT,
        "edges were accepted",
        "the functional driver plays the presentation's part itself and "
        "never calls cb_input",
        "a discarded edge is not consumed and replays as a stale "
        "confirmation on the next interactive frame"),
    "enemyfixture": Control(
        "enemyfixture", "break_sched_enemy_claim_fixture.py", DRIVE,
        "an unclaimed completion",
        "the budget qualification is untouched: it drives no completion",
        "a fixture placed on a self-claimed enemy reports a correct "
        "implementation as broken"),
}


def anchor_checks():
    """The two mandatory checks. -> list of failures, empty when sound."""
    bad = []
    for key, c in CONTROLS.items():
        patch = REPO / "tools" / c.patch
        if not patch.exists():
            bad.append(f"{key}: {c.patch} does not exist")
            continue
        # 1. the patch must still apply to the current sources
        with tempfile.TemporaryDirectory() as d:
            work = pathlib.Path(d) / "tree"
            for sub in TREE:
                (work / sub).parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(REPO / sub, work / sub)
            r = subprocess.run([sys.executable, "-I", str(patch)],
                               cwd=work, capture_output=True, text=True)
            if r.returncode != 0:
                first = (r.stderr.strip().splitlines() or ["(no output)"])[-1]
                bad.append(f"{key}: PATCH DOES NOT APPLY -- {first}")
        # 2. the key must select a non-zero number of checks
        script = REPO / c.must_fail
        if not script.exists():
            bad.append(f"{key}: target script {c.must_fail} does not exist")
        elif not c.raises and c.expect not in script.read_text():
            bad.append(f"{key}: SELECTS NO CHECKS -- the expected text "
                       f"{c.expect!r} appears nowhere in {c.must_fail}; "
                       f"STALE KEY")
    return bad


def run_script(work, rel):
    return subprocess.run([sys.executable, "-I", str(work / rel)],
                          cwd=work, capture_output=True, text=True,
                          timeout=1800)


def sweep(names):
    print("M2-F.2 SCHEDULER PROTOTYPE -- NEGATIVE CONTROL SWEEP")
    print("=" * 78)
    print()
    print("  MANDATORY ANCHOR CHECKS (020-G §4)")
    bad = anchor_checks()
    if bad:
        for b in bad:
            print(f"    !! {b}")
        print()
        print("  REFUSING TO SWEEP. A control whose patch no longer applies, "
              "or whose")
        print("  key selects nothing, reports as discriminating while "
              "verifying nothing.")
        return 2
    print(f"    {len(CONTROLS)} controls: every patch applies to the current "
          f"sources,")
    print(f"    every key selects at least one check.")
    print()
    print("  BASELINE -- the unpatched prototype must PASS")
    print()
    print("    Without this a control cannot attribute a failure to its own")
    print("    patch. The first sweep read four `ModuleNotFoundError` exits")
    print("    as four working controls; a baseline run would have shown the")
    print("    tree was broken before any patch touched it.")
    print()
    with tempfile.TemporaryDirectory() as d:
        work = pathlib.Path(d) / "tree"
        for sub in TREE:
            (work / sub).parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(REPO / sub, work / sub)
        for rel in (DRIVE, BUDGET, FRESH, SEED, ORDER, LIFE,
                    INPUT, AUTH):
            b = run_script(work, rel)
            mark = "PASS" if b.returncode == 0 else "FAILED"
            print(f"    {pathlib.Path(rel).name:24s} exit={b.returncode} "
                  f"-> {mark}")
            if b.returncode != 0:
                last = (b.stderr.strip().splitlines() or ["(no output)"])[-1]
                print(f"      {last}")
                bad.append(f"baseline: {rel} does not pass unpatched")
    if bad:
        for b in bad:
            print(f"    !! {b}")
        print()
        print("  REFUSING TO SWEEP on a tree that does not pass unpatched.")
        return 2
    print()

    results = []
    for key in names:
        c = CONTROLS[key]
        print("-" * 78)
        print(f"  CONTROL {key} -- {c.why}")
        print()
        with tempfile.TemporaryDirectory() as d:
            work = pathlib.Path(d) / "tree"
            for sub in TREE:
                (work / sub).parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(REPO / sub, work / sub)
            r = subprocess.run(
                [sys.executable, "-I", str(REPO / "tools" / c.patch)],
                cwd=work, capture_output=True, text=True)
            print(f"    patch: {r.stdout.strip() or r.stderr.strip()}")
            if r.returncode != 0:
                print("    !! PATCH FAILED -- control proves nothing")
                results.append((key, "BUILD FAILED", ""))
                continue

            # ---- the must-FAIL half ----
            f = run_script(work, c.must_fail)
            out = f.stdout + f.stderr
            failed = f.returncode != 0
            matched = (c.expect in out) if c.expect else True
            if failed and matched:
                verdict = "DISCRIMINATING"
            elif failed:
                verdict = "FAILED FOR THE WRONG REASON"
            else:
                verdict = "NOT PROVEN"
            prob = [ln.strip() for ln in out.splitlines()
                    if ln.strip().startswith("!!")]
            # **THE EXPECTED TEXT ITSELF MUST BE IN THE FILTER.** The first
            # version looked only for "Error"/"error", and
            # `nesemu.cpu.IllegalOpcode: undocumented opcode $07 at $0605`
            # contains neither -- so the one control whose whole evidence is
            # that diagnostic printed "(no reported problem and no error
            # line)" while matching correctly.
            tb = [ln for ln in out.splitlines()
                  if "Error" in ln or "error" in ln or c.expect in ln]
            print(f"    must FAIL: {pathlib.Path(c.must_fail).name} "
                  f"exit={f.returncode} -> {verdict}")
            for ln in (prob or tb)[-3:]:
                print(f"      {ln.strip()}")
            if not prob and not tb and failed:
                print("      (no reported problem and no error line)")

            # ---- the must-PASS half ----
            passed = "n/a -- breaks everything"
            if c.must_pass:
                other = DRIVE if c.must_fail != DRIVE else BUDGET
                g = run_script(work, other)
                ok = g.returncode == 0
                passed = "PASS" if ok else "UNEXPECTED FAILURE"
                print(f"    must PASS: {pathlib.Path(other).name} "
                      f"exit={g.returncode} -> {passed}")
                print(f"      {c.must_pass}")
                if not ok:
                    for ln in g.stdout.splitlines():
                        if ln.strip().startswith("!!"):
                            print(f"      {ln.strip()}")
            else:
                print(f"    must PASS: NONE DECLARED -- {passed}")
                print("      this defect stops execution, so no half of the "
                      "evidence can survive it")
            results.append((key, verdict, passed))
        print()

    print("=" * 78)
    print("  SUMMARY -- read the halves above, not this line (020-G §4)")
    print()
    print(f"    {'control':16s} {'must-fail':30s} {'must-pass':s}")
    for key, verdict, passed in results:
        print(f"    {key:16s} {verdict:30s} {passed}")
    print()
    good = sum(1 for _k, v, p in results
               if v == "DISCRIMINATING"
               and p in ("PASS", "n/a -- breaks everything"))
    targeted = sum(1 for _k, v, p in results
                   if v == "DISCRIMINATING" and p == "PASS")
    print(f"    {good} of {len(results)} discriminating")
    print(f"    {targeted} of {len(results)} ALSO shown to be targeted, by a "
          f"must-pass half")
    print()
    print("    `overlap` is the exception and is reported as one: it stops the")
    print("    prototype executing, so there is no half of the evidence left")
    print("    to pass. It proves the hazard is real; it does NOT prove the")
    print("    oracle is specific.")
    return 0 if good == len(results) else 1


def main():
    names = sys.argv[1:] or list(CONTROLS)
    unknown = [n for n in names if n not in CONTROLS]
    if unknown:
        print(f"unknown control(s): {', '.join(unknown)}")
        print(f"available: {', '.join(CONTROLS)}")
        return 2
    return sweep(names)


if __name__ == "__main__":
    sys.exit(main())
