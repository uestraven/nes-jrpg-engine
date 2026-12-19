#!/usr/bin/env python3
"""The twelve M2-F.3 resolver negative controls, with both halves reported.

    python3 -I tools/run_resolver_controls.py [revision] [--only NAME]

023-D section 6 requires these controls be registered with automated anchor
validation. Until now their only driver was `023c2-evidence/F07_sweep.py`,
OUTSIDE the repository -- and a driver outside the repository is the one thing
no anchor check can see, which is the gap `F13_control_anchors.txt` documents.
`HostPythonDriverControlAnchors` parses this file, so every patch is applied to
a copy of the current sources from the GATE rather than an hour into a sweep.

**THE RUNNER IS `run_overlay_controls`'s, IMPORTED, NOT COPIED.** It already
knows how to make a disposable worktree, apply a patch, build a named target,
run a `unittest -k` selection and -- critically -- report `SELECTED NO TESTS
-- STALE KEY` rather than reading a key that matches nothing as "FAILED as
required". Two M2-D controls were reported as discriminating while running
zero tests. A second copy of that logic is the same defect as a second copy of
an oracle, which this project has paid for four times.

**THIS TABLE IS THE AUTHORITY, AND `tools/resolver_f07_sweep.py` CROSS-CHECKS
AGAINST IT.** The two have different shapes -- this one names `unittest -k`
selections so the gate can anchor-check them, the sweep names the probe each
control is measured by -- so they are deliberately not merged. The sweep
refuses to run any control this table does not name, and prints the ones this
table names that it does not measure (NC-A01's oracle is a suite test, not a
sweep probe). An equality check was tried first and failed immediately on
exactly that asymmetry.

**WHY THE ORACLES ARE NOW IN THE SUITE.** Before 023-D the resolver was
fixture-only and its oracles lived in the sweep's own probes, so no control
could name a test. Adoption put `combat_resolve.s` in `WORLD_OWN`, so the
oracles are `tests/test_emulated_resolver.py` and the controls break them by
name.
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import (Check, run_tool, run_unit,  # noqa: E402
                                  sh)

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/resolver-controls")


def unit(key):
    """A selection from the production resolver's own test module."""
    return Check("unit", key, "test_emulated_resolver.py")


def battle(key):
    """An unaffected must-pass selection from the inherited battle suite."""
    return Check("unit", key, "test_emulated_battle.py")


def combat(key):
    """An unaffected must-pass selection from the inherited combat suite."""
    return Check("unit", key, "test_emulated_combat.py")


#: name -> (patch, make target, must_fail, must_pass)
#
# THE MUST-PASS HALF IS AS LOAD BEARING AS THE MUST-FAIL HALF. A control that
# broke everything would prove only that the suite notices a broken build.
# **EVERY CONTROL BUILDS `world`, NOT `resolver-fixture`, AND THAT IS THE
# `abil-feasibility` RETIREMENT APPLIED HERE.** M2-F.3 adopted
# `combat_resolve.s` into `WORLD_OWN` and removed every
# `.ifdef ::RESOLVER_FEASIBILITY` gate, so the resolver IS the production
# ROM -- but the controls still built the isolated fixture while their
# oracles load `build/jrpg-engine-demo.nes`. The fixture build never
# produces that artifact, so every selected test SKIPPED:
#
#     skipped 'run `make world` first; missing: .../jrpg-engine-demo.nes'
#
# `Ran 1 test` satisfied the stale-key guard and zero failures was read as
# "no assertion failure -- NOT DISCRIMINATING". So the whole driver reported
# a correct implementation as an unproven control -- had it reported
# anything at all, which it could not: `sh` returns `(returncode, text)` and
# `built != 0` is true for every tuple, so the first thing it printed was
# always `BUILD FAILED`. Two defects stacked, and the outer one hid the
# inner one.
CONTROLS = {
    "rawtarget": (
        "break_resolve_raw_target.py", "world",
        [unit("test_the_published_target_is_translated_to_a_combatant_slot")],
        [battle("EmulatedBattleInterface")],
    ),
    "doubleapply": (
        "break_resolve_double_apply.py", "world",
        [unit("test_damage_is_applied_exactly_once_per_entry")],
        [combat("EmulatedCombatInitialization")],
    ),
    "missapplies": (
        "break_resolve_miss_applies.py", "world",
        [unit("test_a_miss_changes_no_hp")],
        [unit("test_damage_is_applied_exactly_once_per_entry")],
    ),
    "noselectrelease": (
        "break_resolve_no_select_release.py", "world",
        [unit("test_retirement_requires_the_select_release")],
        [combat("EmulatedCombatInitialization")],
    ),
    "noeligibility": (
        "break_resolve_no_eligibility.py", "world",
        [unit("test_an_acted_actor_cannot_commit")],
        [unit("test_damage_is_applied_exactly_once_per_entry")],
    ),
    "playbackearly": (
        "break_resolve_playback_early.py", "world",
        [unit("test_playback_begins_only_after_the_resolution_applied")],
        [combat("EmulatedCombatInitialization")],
    ),
    "duplicaterequest": (
        "break_resolve_duplicate_request.py", "world",
        [unit("test_a_duplicate_request_does_not_restart_the_action")],
        [combat("EmulatedCombatInitialization")],
    ),
    "noviability": (
        "break_resolve_no_viability.py", "world",
        [unit("test_no_actionable_actor_while_a_side_is_exhausted")],
        [combat("EmulatedCombatInitialization")],
    ),
    "defendlateexpiry": (
        "break_resolve_defend_late_expiry.py", "world",
        [unit("test_defend_expires_when_the_turn_is_reached")],
        [combat("EmulatedCombatInitialization")],
    ),
    "unsupportedasattack": (
        "break_resolve_unsupported_as_attack.py", "world",
        [unit("test_an_unsupported_command_resolves_nothing")],
        [battle("EmulatedBattleInterface")],
    ),
    # 023-D's correction directive found this one: a refused outcome message
    # was discarded, so a single contended frame suppressed it permanently.
    # The oracle is a TOOL rather than a `-k` selection, because what it
    # establishes -- the whole row, the queue length across the refusal, the
    # rendered result after the drain, and eventual publication -- needs
    # forced contention held across several frames.
    "nomessageretry": (
        "break_resolve_no_message_retry.py", "world",
        [Check("tool", "resolver_f18_queue_contention.py")],
        [unit("test_damage_is_applied_exactly_once_per_entry")],
    ),
}

#: RETIRED, NOT DELETED -- the same discipline 022-C.1 applied to the seven
#: dispatcher controls. A control that quietly vanishes from a driver is
#: indistinguishable from one nobody noticed was stale.
RETIRED = {
    "costtwice": (
        "break_resolve_cost_twice.py",
        "MASKED by `commit`'s own cost latch, and the mask is measured "
        "rather than assumed. This is the `abil_pay` shape M2-F.5 already "
        "recorded: the patch removes the `act_cost_paid` test inside the "
        "payment, and `commit` does not reach the payment a second time for "
        "one action -- so the cost is still paid exactly once and the "
        "fixture's injected HP cost of 5 still leaves the payer down "
        "exactly 5. Measured on the patched fixture build: "
        "`test_the_cost_is_paid_exactly_once` RAN and PASSED, 1 of 1, with "
        "the patch applied and verified present. Retained because the patch "
        "still applies and must keep applying: if a future change gives "
        "`commit` a second route to the payment, this entry is what says "
        "the latch was once unreachable. The cost mechanism itself is "
        "qualified by the must-pass half and by M2-F.5's own twelve "
        "ability-cost controls.",
    ),
    "nopresentationinvalidation": (
        "break_resolve_no_presentation_invalidation.py",
        "MASKED, and the mask is measured rather than assumed. The patch "
        "removes `cb_invalidate`'s writes to `bt_timer`, `bt_adv` and "
        "`bt_phase`; `battle_init_state` writes all three unconditionally "
        "AFTER `cb_recompose`, so the defect cannot change observable state. "
        "Sentinels poked into all three are restored on this build, and the "
        "mutated build ends with the same MENU/0/0. The invalidation's "
        "presentation half is defence in depth on this path. Evidence: "
        "evidence/m2f3-resolver/F11_invalidate_mask.txt. Retained because the "
        "patch still applies and must keep applying: if a future change makes "
        "the defect observable, this entry is what says it was once not.",
    ),
}


def main():
    args = [a for a in sys.argv[1:]]
    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1]
    rev = next((a for a in args if not a.startswith("--")
                and a != only), "HEAD")
    names = [only] if only else list(CONTROLS)
    OUT.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in names:
        patch, target, must_fail, must_pass = CONTROLS[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        # A UNIQUE WORKTREE PATH PER RUN. An aborted run leaves a directory
        # that `isolated_build.sh` then correctly refuses, and a driver that
        # reuses one path reports BUILD FAILED for a reason that has nothing
        # to do with the control.
        wt = pathlib.Path(f"/tmp/resolver-ctl-{name}-{os.getpid()}")
        log = OUT / f"{name}.build.log"
        built = sh(["bash", str(REPO / "tools" / "isolated_build.sh"), rev,
                    str(wt), f"tools/{patch}", target], log=log)
        # **`sh` RETURNS `(returncode, text)` AND A TUPLE IS NEVER `== 0`, SO
        # THIS DRIVER REPORTED `BUILD FAILED` FOR EVERY CONTROL, ALWAYS.**
        # The build succeeded every time -- the log ends with the fixture's
        # own sha256 and "the repository's own build/ directory was NOT
        # touched" -- and the driver then printed BUILD FAILED and NOT PROVEN
        # over the top of it. The other three drivers already normalise the
        # tuple on the line after the call; this one did not, which is the
        # `HostPythonDriverControlAnchors` lesson again: the anchors were
        # checked and the DRIVER's own arithmetic was not. A control sweep
        # that cannot report anything but failure verifies nothing.
        built = built[0] if isinstance(built, tuple) else built
        if built != 0:
            print(f"  BUILD FAILED -- see {log}")
            results[name] = (False, "build failed")
            continue
        verdicts = []
        for c, expect_fail in ([(c, True) for c in must_fail]
                               + [(c, False) for c in must_pass]):
            log_c = OUT / f"{name}.{c.spec}.log"
            # **A `tool` CHECK MUST NOT GO THROUGH `run_unit`, AND THIS ONE
            # DID.** `Check("tool", ...)` carries no `pattern`, so
            # `unittest discover -p None` raised
            # `TypeError: expected str, bytes or os.PathLike object, not
            # NoneType` and the sweep ABORTED at `nomessageretry` -- every
            # control after it never ran at all. The overlay driver has
            # dispatched on `kind` since 021-B; this one assumed every check
            # was a unit selection. A crash mid-sweep is not a verdict.
            if c.kind == "tool":
                r = run_tool(wt, c, log_c)
                ok = (r["rc"] != 0 and r["verdict_fail"]
                      and not r["traceback"]) if expect_fail \
                    else r["rc"] == 0
                verdicts.append((ok, str(c),
                                 ("the oracle reported FAIL" if ok else
                                  ("the oracle CRASHED rather than failing"
                                   if r["traceback"] else
                                   "the oracle did not report FAIL -- NOT "
                                   "DISCRIMINATING")) if expect_fail
                                 else ("the oracle passed" if ok else
                                       "the oracle FAILED -- too broad")))
                continue
            r = run_unit(wt, c, log_c)
            if r["ran"] == 0:
                verdicts.append((False, str(c), "SELECTED NO TESTS -- STALE KEY"))
            elif expect_fail:
                ok = r["failures"] > 0
                verdicts.append((ok, str(c),
                                 f"{r['failures']} assertion failure(s) of "
                                 f"{r['ran']}" if ok else
                                 "no assertion failure -- NOT DISCRIMINATING"))
            else:
                ok = r["failures"] == 0 and r["errors"] == 0
                verdicts.append((ok, str(c),
                                 f"{r['ran']} passed" if ok else
                                 f"{r['failures']} failure(s) in a MUST-PASS "
                                 f"selection"))
        for ok, what, why in verdicts:
            print(f"  {'PASS' if ok else '**FAIL**':10} {what:60} {why}")
        results[name] = (all(v[0] for v in verdicts), "")
        sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)
    print("=" * 70)
    bad = [n for n, (ok, _w) in results.items() if not ok]
    for n, (ok, why) in sorted(results.items()):
        print(f"  {'DISCRIMINATING' if ok else '*** NOT PROVEN':18} {n}  {why}")
    print(f"\n  {len(results)} control(s), {len(results) - len(bad)} "
          f"discriminating, {len(bad)} not proven")
    print(f"  {len(RETIRED)} retired (see the RETIRED table and its reasons)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
