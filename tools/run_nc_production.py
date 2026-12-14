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
    "NC02": (RNG, ["R2"], ["R1", "R3"]),
    "NC21": (RNG, ["R2"], ["R1", "R3"]),
    "NC28": (RNG, ["R2"], ["R1", "R3"]),
    "NC03": (SCHED, ["S1"], ["S4", "S6"]),
    "NC27": (SCHED, ["S1"], ["S4", "S6"]),
    "NC22": (SCHED, ["S2", "S3"], ["S4"]),
    "NC04": (SCHED, ["S5"], ["S4"]),
    "NC05": (SCHED, ["S5"], ["S4"]),
    "NC23": (SCHED, ["S5"], ["S4"]),
    "NC29": (SCHED, ["S6"], ["S4"]),
    "NC06": (SCHED, ["S3", "S7"], ["S4"]),
    "NC07": (SCHED, ["S5", "S7"], ["S1"]),
    "NC08": (SCHED, ["S5", "S7"], ["S1"]),
    "NC11": (SCHED, ["S7"], ["S4"]),
    "NC15": (SCHED, ["S8"], ["S4"]),
    "NC16": (SCHED, ["S7"], ["S4"]),
    # ---- the three whose condition cannot arise, reconfirmed ----
    "NC09": (SCHED, [], ["S4", "S5", "S7"]),
    "NC10": (SCHED, [], ["S4", "S5", "S7"]),
    "NC12": (SCHED, [], ["S4", "S5", "S7"]),
}

#: Objectives that cannot be reconciled by patching this module, with the
#: reason. **RECORDED, NOT DROPPED** -- a control that quietly vanishes is
#: indistinguishable from one nobody noticed was stale.
NOT_APPLICABLE = {
    "NC01": "the zero-state RNG defect is an INPUT-conditioned fallback, and "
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
    "NC24": "a split construction/sort is a prototype shape; production builds "
            "and sorts in one stage. `qualify_production_scheduler.py` S5 "
            "asserts the order is never published partially constructed",
    "NC25": "actor-index protection is reconciled by "
            "`qualify_production_scheduler.py` S6 -- 37 invalid values across "
            "$08-$FE, 0 published",
    "NC26": "stale-completion migration is a two-bank claim. Reconciled by "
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
    for line in (r.stdout + r.stderr).splitlines():
        s = line.strip()
        if s.startswith(("R", "S")) and "." in s[:4]:
            current = s.split(".")[0]
        if s == "-> FAIL":
            failed.add(current)
    return r.returncode, failed, r.stdout + r.stderr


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
        script, must_fail, must_pass = OBJECTIVES[nc]
        print("=" * 72)
        print(f"OBJECTIVE: {nc}  ({script})")
        print("=" * 72, flush=True)
        with tempfile.TemporaryDirectory() as d:
            copy = pathlib.Path(d) / "combat_sched.s"
            shutil.copy(MODULE, copy)
            p = subprocess.run(
                [sys.executable, "-I", str(REPO / "tools" / "break_sched_nc.py"),
                 nc, str(copy)], capture_output=True, text=True)
            if p.returncode:
                print(f"  *** THE PATCH DID NOT APPLY: "
                      f"{(p.stderr or p.stdout).strip()[-160:]}")
                results[nc] = False
                continue
            print(f"  {p.stdout.strip()}", flush=True)
            rc, failed, _t = run(script, copy, out / f"{nc}.log")

        hit = sorted(failed & set(must_fail))
        broke = sorted(failed & set(must_pass))
        if must_fail:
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
