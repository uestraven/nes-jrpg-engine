#!/usr/bin/env python3
"""022-E.2 §13.3 -- NC01-NC29, RECONCILED AGAINST THE PRODUCTION MODULE.

**THE FEASIBILITY CONTROLS PATCHED FEASIBILITY SOURCES.** `break_sched_nc.py`
targeted `evidence/m2f2-feasibility/scheduler_e1g.s` and
`evidence/m2f2-planning/rng_candidates.s`, so "NC02 discriminates" was a claim
about the prototype. §13.3 requires each objective reconciled against the
actual production implementation, and the honest way to do that is to apply
the same defect to the shipping routine and watch the production oracles.

**19 OF THE 22 ANCHORS APPLY TO `src/world/combat_sched.s` VERBATIM**, because
the scheduler and the range mapper were transferred unchanged. The three that
do not are recorded below with the reason, not dropped.

Each objective is applied to a COPY of the module -- no worktree, no ROM
build -- and judged by the two production harnesses that drive the module
directly:

  `qualify_production_rng.py`         R1-R5
  `qualify_production_scheduler.py`   S1-S8

A control is DISCRIMINATING when at least one named must-fail check fails and
every named must-pass check still passes. Three objectives are expected NOT to
fire, and that expectation is recorded as `CONDITION CANNOT ARISE` rather than
as a pass -- the feasibility measured why in `nc_redundancy.txt` and this run
reconfirms the condition is still unreachable in production.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
MODULE = REPO / "src" / "world" / "combat_sched.s"
RNG = "qualify_production_rng.py"
SCHED = "qualify_production_scheduler.py"

#: objective -> (harness, must-fail check ids, must-pass check ids)
#: An empty must-fail list means the condition is expected not to arise.
OBJECTIVES = {
    # ---- 022-E.3 §4 B1: the mandatory outstanding objectives ----
    "NC01": (RNG, ["R3"], ["R1", "R2"]),
    "NC24": (SCHED, ["S5", "S9"], ["S4"]),
    # NC25 needs TWO textual edits, so it has its own script rather than a
    # table entry; `SCRIPTED` names it.
    "NC25": (SCHED, ["S12"], ["S4"], "break_prod_index_bounds.py"),
    "NC26": (SCHED, ["S11"], ["S4", "S7"]),
    # NC05's SECOND half: duplicate consumption without nontermination, so
    # bounded execution and duplicate prevention are separate objectives with
    # separate mutations, as §4 B3 requires.
    # **S7 IS NOT AN UNAFFECTED MUST-PASS HERE.** A duplicated order entry
    # produces duplicate CONSUMPTION, which S7 legitimately detects -- so
    # naming it would make the verdict unreadable. S4 and S6 are blind to the
    # duplicate: one drives the predicates and the other invalid indices.
    "NC05B": (SCHED, ["S5"], ["S4", "S6"]),
    "NC02": (RNG, ["R2"], ["R1", "R3"]),
    "NC21": (RNG, ["R2"], ["R1", "R3"]),
    "NC28": (RNG, ["R2"], ["R1", "R3"]),
    "NC03": (SCHED, ["S1"], ["S4", "S6"]),
    "NC27": (SCHED, ["S1"], ["S4", "S6"]),
    "NC22": (SCHED, ["S2", "S3"], ["S4"]),
    # **THESE MUST-FAIL SELECTIONS WERE CORRECTED ONCE, AND THE FIRST
    # SELECTION WAS THE FAULT RATHER THAN THE ORACLES.** Ten objectives
    # applied cleanly and reported NOT PROVEN because the check named could
    # not reach the defect: S5's population has DISTINCT initiatives so it
    # never exercises the tie comparison, and S7's has no holes, no KO slot
    # and no entry that becomes ineligible after the order is built. S9 and
    # S10 add exactly those populations; 020-G §4's rule applies to a
    # must-fail key that names something the defect cannot break.
    "NC04": (SCHED, ["S9"], ["S4"]),
    "NC23": (SCHED, ["S9"], ["S4"]),
    # NC05 stops `build_order`'s scan cursor, so the routine never returns:
    # the harness raises "cb_schedule did not return" during the first drive
    # that builds an order. The must-pass half is the PREDICATE check, which
    # does not construct one.
    # **NC05's INTENDED INVARIANT IS BOUNDED EXECUTION.** Stopping
    # `build_order`'s scan cursor leaves `inx` unexecuted, so X never reaches
    # CB_MAX and the scan loops for ever: `Sched.call`'s instruction budget
    # raises "cb_schedule did not return". The precise assertion and the
    # workload that reached it are printed. **The must-pass half is an
    # INDEPENDENTLY APPLICABLE check** -- S4 drives `participates` and
    # `schedulable` directly and constructs no order, so it is unaffected by
    # the defect and executes to completion.
    #
    # Duplicate-order protection is a SEPARATE claim and is reconciled
    # separately: S5 asserts the order holds eligible indices only and S7
    # that no combatant is consumed twice in a round. Neither can be reached
    # on this build, which is why NC05's disposition is bounded execution and
    # not duplicate insertion.
    "NC05": (SCHED, ["BOUNDED"], ["S4"]),
    "NC06": (SCHED, ["S10"], ["S4"]),
    "NC08": (SCHED, ["S10"], ["S1"]),
    "NC11": (SCHED, ["S10"], ["S4"]),
    # **NC29's CONDITION IS PREVENTED BY A SECOND CHECK, MEASURED.**
    # Removing `do_select`'s `bcs round_done` lets the cursor walk past a
    # sentinel -- and the loop's own `cpy #CB_MAX / bcs round_done` at the top
    # then ends the round anyway, with no actor published and the stage back
    # at ROUND_INIT. S6 drives a wholly sentinel-filled order and observes
    # exactly that. Defence in depth, like NC12: the guard is correct and its
    # necessity cannot be demonstrated while the second bound holds.
    "NC29": (SCHED, [], ["S4", "S6", "S10"]),
    "NC07": (SCHED, ["S5", "S7"], ["S1"]),
    "NC15": (SCHED, ["S8"], ["S4"]),
    # **NC09 AND NC10 ARE REACHABLE AFTER ALL, AND THAT IS A CORRECTION TO
    # THE FEASIBILITY DISPOSITION.** 022-E.1 recorded both as conditions that
    # cannot arise, measured at the SCHEDULER level -- the cursor is
    # monotonic, and no mechanic sets REVIVED. S4 drives `schedulable` over
    # all 256 flag values, which is strictly stronger: removing either check
    # is detected at the PREDICATE. §7.2 says not to assume a condition
    # remains unreachable, and this is that assumption failing.
    "NC09": (SCHED, ["S4"], ["S1"]),
    "NC10": (SCHED, ["S4"], ["S1"]),
    # ---- the one whose condition genuinely cannot arise ----
    "NC12": (SCHED, [], ["S4", "S5", "S7"]),
}

#: Objectives that cannot be reconciled by patching this module, with the
#: reason. **RECORDED, NOT DROPPED** -- a control that quietly vanishes is
#: indistinguishable from one nobody noticed was stale.
NOT_APPLICABLE = {
    "_NC01_superseded": "the zero-state RNG defect is an INPUT-conditioned fallback, and "
            "the production fallback is tested on the ASSEMBLED state. "
            "`qualify_production_rng.py` R3 drives non-zero inputs that "
            "assemble to zero, which is the discriminating case, and needs no "
            "patch to make the point",
    "NC13": "patched the RETIRED feasibility presentation (`cb_present`'s "
            "cancellation arm). The inherited `bt_input` and `bt_anim_tick` "
            "own cancellation now; `qualify_integrated_lifecycle.py` L04 is "
            "the production oracle and the ROM-level control is "
            "`break_integ_input_gate.py`",
    "NC14": "patched the retired feasibility presentation's party path. The "
            "production oracle is `qualify_integrated_lifecycle.py` L05 and "
            "`EmulatedSchedulerActorAuthority."
            "test_an_enemy_actor_never_becomes_a_party_array_index`",
    "NC16": "formation replacement retaining an obsolete order is a LIFECYCLE "
            "claim spanning both banks and the recomposition machinery, which "
            "a module-level harness cannot reach. Reconciled on the ROM by "
            "`EmulatedCombatFormationReplacement.assert_round_invalidated` -- "
            "sentinel-filled order, ROUND_INIT stage, no published actor, no "
            "surviving ACTED bit -- and by `qualify_diag_sort_instrumented.py` "
            "S08's nine-field preservation comparison",
    "NC19": "far-call nesting and excess are ROM-level, not module-level. "
            "Reconciled by `break_integ_far_nesting.py` and "
            "`break_integ_far_excess.py` in `run_production_controls.py`",
    "NC17": "environment-only recomposition is a lifecycle claim about "
            "`cb_recompose` and `cb_initialize` together. Reconciled on the "
            "ROM by `qualify_integrated_lifecycle.py` and "
            "`EmulatedSchedulerRecomposition`",
    "NC18": "input-edge lifetime is a ROM-level claim. Reconciled by "
            "`qualify_input_ownership.py` and the two production controls "
            "`break_integ_input_gate.py` and "
            "`break_prod_edge_on_refusal_only.py`",
    "NC20": "presentation ownership is a two-bank claim. Reconciled by "
            "`qualify_phase_authority.py` -- 105 `act_actor` writes, all from "
            "bank 5, 0 from bank 4",
    "_NC24_superseded": "a split construction/sort is a prototype shape; production builds "
            "and sorts in one stage. `qualify_production_scheduler.py` S5 "
            "asserts the order is never published partially constructed",
    "_NC25_superseded": "actor-index protection is reconciled by "
            "`qualify_production_scheduler.py` S6 -- 37 invalid values across "
            "$08-$FE, 0 published",
    "_NC26_superseded": "stale-completion migration is a two-bank claim. Reconciled by "
            "`qualify_phase_authority.py` and `qualify_integrated_lifecycle."
            "py` L02",
}


def run(script, module, log):
    r = subprocess.run(
        [sys.executable, "-I", str(REPO / "tools" / script),
         "--module", str(module)],
        cwd=REPO, capture_output=True, text=True)
    log.write_text(r.stdout + r.stderr)
    failed = set()
    current = None
    text = r.stdout + r.stderr
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("R", "S")) and "." in s[:4]:
            current = s.split(".")[0]
        if s == "-> FAIL":
            failed.add(current)
    # **AN ARBITRARY EXCEPTION MAY NOT SATISFY A MUST-FAIL SELECTION.**
    # The first version credited ANY traceback to every named must-fail
    # check, which would let an import error, a missing symbol or a typo in
    # the harness read as "the control discriminated". 022-E.2 §3 rejects
    # that, and 020-G §4 already forbids a control that fails for the wrong
    # reason.
    #
    # Only ONE exception is accepted, and only as the specific bounded-
    # execution assertion it is: `Sched.call`'s instruction budget, raised as
    # "<routine> did not return". That is a real invariant -- the scheduler's
    # routines are bounded by construction -- and a control that makes one
    # loop for ever has broken exactly it. The routine named and the workload
    # that reached it are both recorded.
    bounded = re.search(r"AssertionError: (\w+) did not return", text)
    if r.returncode and bounded:
        failed.add("__BOUNDED__")
        failed.add(f"__bounded__ {bounded.group(1)} did not return, during "
                   f"the drive after {current or 'the first check'}")
    elif r.returncode and "Traceback" in text:
        tail = [l for l in text.strip().splitlines() if l.strip()][-1]
        failed.add(f"__unexpected__ the harness raised and it is NOT a "
                   f"bounded-execution assertion: {tail[:90]}")
    return r.returncode, failed, text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append")
    ap.add_argument("--outdir", default="/tmp/nc-production")
    a = ap.parse_args()
    out = pathlib.Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    names = a.only or list(OBJECTIVES)

    # ---- the unpatched baseline, first ----
    # A sweep that never establishes the clean state cannot tell "the oracle
    # noticed the defect" from "the oracle fails on everything".
    print("=" * 72)
    print("BASELINE -- the unpatched production module")
    print("=" * 72, flush=True)
    base_ok = True
    for script in (RNG, SCHED):
        rc, failed, _t = run(script, MODULE, out / f"baseline.{script}.log")
        print(f"  {script:38s} rc={rc} failed={sorted(failed) or 'none'}")
        base_ok = base_ok and rc == 0 and not failed
    if not base_ok:
        print("  *** THE BASELINE ITSELF FAILS -- every verdict below would "
              "be meaningless")
        return 1
    print("  baseline clean", flush=True)
    print()

    results = {}
    for nc in names:
        spec = OBJECTIVES[nc]
        script, must_fail, must_pass = spec[0], spec[1], spec[2]
        patcher = spec[3] if len(spec) > 3 else None
        print("=" * 72)
        print(f"OBJECTIVE: {nc}  ({script})")
        print("=" * 72, flush=True)
        with tempfile.TemporaryDirectory() as d:
            copy = pathlib.Path(d) / "combat_sched.s"
            shutil.copy(MODULE, copy)
            cmd = ([sys.executable, "-I", str(REPO / "tools" / patcher),
                    str(copy)] if patcher else
                   [sys.executable, "-I",
                    str(REPO / "tools" / "break_sched_nc.py"), nc, str(copy)])
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode:
                print(f"  *** THE PATCH DID NOT APPLY: "
                      f"{(p.stderr or p.stdout).strip()[-160:]}")
                results[nc] = False
                continue
            print(f"  {p.stdout.strip()}", flush=True)
            rc, failed, _t = run(script, copy, out / f"{nc}.log")

        raised = []
        bounded = [f for f in failed if str(f).startswith("__bounded__")]
        unexpected = [f for f in failed if str(f).startswith("__unexpected__")]
        failed = {f for f in failed
                  if not str(f).startswith(("__bounded__", "__unexpected__",
                                            "__BOUNDED__"))}
        for msg in bounded + unexpected:
            print(f"  {msg}")
        if unexpected:
            print("  *** AN UNEXPECTED EXCEPTION DOES NOT SATISFY A MUST-FAIL "
                  "SELECTION")
        hit = sorted(failed & set(must_fail))
        for msg in raised:
            print(f"  {msg}")
        broke = sorted(failed & set(must_pass))
        if must_fail == ["BOUNDED"]:
            # **THE INTENDED INVARIANT IS BOUNDED EXECUTION**, so the
            # must-fail half is the bounded-execution assertion itself rather
            # than an S-check: the defect prevents any check from completing.
            # The harness runs ONCE per objective, so the must-pass verdict
            # comes from that same run -- a named check passed if it is not in
            # `failed` -- and no second execution is implied.
            good = bool(bounded) and not unexpected and not broke
            print(f"  [{'OK ' if bounded and not unexpected else '!! '}] "
                  f"MUST FAIL  bounded execution  "
                  f"{'the routine did not return' if bounded else 'NOT RAISED'}")
            print(f"  [{'OK ' if not broke else '!! '}] MUST PASS  "
                  f"{','.join(must_pass):12s} "
                  f"{'executed to completion' if not broke else f'ALSO FAILED {broke}'}")
            print(f"  => {nc}: "
                  f"{'DISCRIMINATING' if good else 'NOT PROVEN'}", flush=True)
        elif must_fail:
            good = bool(hit) and not broke
            print(f"  [{'OK ' if hit else '!! '}] MUST FAIL  "
                  f"{','.join(must_fail):12s} failed: {hit or 'NONE'}")
            print(f"  [{'OK ' if not broke else '!! '}] MUST PASS  "
                  f"{','.join(must_pass):12s} "
                  f"{'all passed' if not broke else f'ALSO FAILED {broke}'}")
            print(f"  => {nc}: "
                  f"{'DISCRIMINATING' if good else 'NOT PROVEN'}", flush=True)
        else:
            good = not failed
            print(f"  [{'OK ' if good else '!! '}] CONDITION CANNOT ARISE  "
                  f"nothing failed: {good} {sorted(failed) or ''}")
            print(f"  => {nc}: "
                  f"{'CONDITION CANNOT ARISE (reconfirmed)' if good else 'UNEXPECTED FAILURE'}",
                  flush=True)
        results[nc] = good
        print()

    print("=" * 72)
    print("SUMMARY -- READ THE PER-OBJECTIVE HALVES ABOVE, NOT THIS LINE")
    print("=" * 72)
    fired = [n for n in names if OBJECTIVES[n][1] and results.get(n)]
    quiet = [n for n in names if not OBJECTIVES[n][1] and results.get(n)]
    bad = [n for n in names if not results.get(n)]
    print(f"  discriminating on the production module   {len(fired)}: "
          f"{', '.join(sorted(fired))}")
    print(f"  condition cannot arise, reconfirmed        {len(quiet)}: "
          f"{', '.join(sorted(quiet))}")
    print(f"  not proven                                {len(bad)}: "
          f"{', '.join(sorted(bad)) or 'none'}")
    print(f"  reconciled by a ROM-level oracle instead   "
          f"{len(NOT_APPLICABLE)}: {', '.join(sorted(NOT_APPLICABLE))}")
    print(f"  TOTAL OBJECTIVES ACCOUNTED FOR             "
          f"{len(set(names) | set(NOT_APPLICABLE))} of 29")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
