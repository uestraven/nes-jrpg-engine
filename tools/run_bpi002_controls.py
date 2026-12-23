#!/usr/bin/env python3
"""BPI-002's negative controls, with both halves reported.

    python3 -I tools/run_bpi002_controls.py [revision] [--only NAME]

**ALL THREE BREAK SOMETHING NO TILE-READING ORACLE CAN SEE**, which is the
whole reason they exist. Under each one the effect still appears, still
animates through all of its frames, still draws the authored number of cells
and still uses the authored flips -- every tile index correct and in the right
order. What changes is WHICH artwork an attack chose, WHERE the cells landed,
or WHAT COLOUR the element was drawn in, and each needs its own oracle.

The first of them is not hypothetical: `break_fx_ability_without_kind.py`
restores the defect this module shipped in its first build, where every
ordinary sword swing drew fire magic's bloom in red for 47 frames while every
table in the package was correct.

`run_overlay_controls`' primitives are imported rather than copied, for the
reason `run_bpi001_controls.py` records: a second copy of a runner is the same
defect as a second copy of an oracle, and this project has paid for four of
those.
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import Check, run_mesen, run_unit, sh  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/bpi002-controls")


def battle(key):
    """A selection from the battle suite."""
    return Check("unit", key, "test_emulated_battle.py")


def host(key):
    """A selection from the host suite."""
    return Check("unit", key, "test_host_world.py")


def combat(key):
    """An unaffected must-pass selection from the combat suite."""
    return Check("unit", key, "test_emulated_combat.py")


#: name -> (patch, make target, must_fail, must_pass, needs_game)
#
# THE MUST-PASS HALF IS AS LOAD BEARING AS THE MUST-FAIL HALF, and here it is
# the point: each must-pass selection is an oracle that CANNOT see the defect,
# named so the report says which claims survive it.
CONTROLS = {
    # ---- the dispatch asks one question instead of two ----
    # **THE DEFECT THIS MODULE SHIPPED.** `act_ability` reads 0 rather than
    # out of range for an ATTACK, so the index alone names FLAME.
    "fxabilkind": (
        "break_fx_ability_without_kind.py", "world",
        [battle("test_an_ordinary_attack_draws_the_slash_and_not_a_spell")],
        # The bloom animates perfectly: the frame order, the flips, the cell
        # positions and the scanline bound are all untouched, and so is every
        # mechanic -- an ATTACK still resolves as an ATTACK, because this
        # changes only what is DRAWN.
        [battle("test_a_four_cell_family_draws_all_four_flips"),
         battle("test_the_cells_sit_at_their_authored_offsets_from_the_target"),
         combat("EmulatedCombatInitialization")],
        False,
    ),
    # ---- the cell anchor drifts, as the prototype's did ----
    "fxanchor": (
        "break_fx_anchor_drift.py", "world",
        [battle("test_the_cells_sit_at_their_authored_offsets_from_the_target")],
        # Every tile index is still correct and in order, which is the class
        # of defect `break_enemy_walker_scratch.py` already records.
        [battle("test_every_frame_of_the_shape_is_shown_in_order"),
         battle("test_an_ordinary_attack_draws_the_slash_and_not_a_spell"),
         battle("test_a_four_cell_family_draws_all_four_flips")],
        False,
    ),
    # ---- every element is drawn in one palette ----
    "fxpalette": (
        "break_fx_flat_palette.py", "world",
        [battle("test_fire_and_the_neutral_families_are_drawn_in_different_"
                "palettes"),
         battle("test_an_ordinary_attack_draws_the_slash_and_not_a_spell")],
        # **THE SHAPES ARE UNTOUCHED AND THAT IS WHAT THIS PROVES.** BPI05 is
        # the only claim a flat palette breaks, and nothing that reads tiles,
        # positions or frames can tell.
        [battle("test_every_frame_of_the_shape_is_shown_in_order"),
         battle("test_the_cells_sit_at_their_authored_offsets_from_the_target"),
         host("HostBattleEffects")],
        False,
    ),
}

#: Nothing is retired. The table exists so a future retirement is recorded
#: with its reason rather than quietly vanishing -- a control that disappears
#: from a driver is indistinguishable from one nobody noticed was stale.
RETIRED = {}


def main():
    args = list(sys.argv[1:])
    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1]
    rev = next((a for a in args if not a.startswith("--") and a != only),
               "HEAD")
    names = [only] if only else list(CONTROLS)
    OUT.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in names:
        patch, target, must_fail, must_pass, _needs_game = CONTROLS[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        # A UNIQUE WORKTREE PATH PER RUN. An aborted run leaves a directory
        # `isolated_build.sh` then correctly refuses, and a driver that reuses
        # one path reports BUILD FAILED for a reason unrelated to the control.
        wt = pathlib.Path(f"/tmp/bpi002-ctl-{name}-{os.getpid()}")
        log = OUT / f"{name}.build.log"
        rc = sh(["bash", str(REPO / "tools" / "isolated_build.sh"), rev,
                 str(wt), f"tools/{patch}", target], log=log)
        rc = rc[0] if isinstance(rc, tuple) else rc
        if rc != 0:
            print(f"  BUILD FAILED -- see {log}")
            results[name] = (False, "build failed")
            sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)
            continue

        verdicts = []
        runnable = ([(c, True) for c in must_fail]
                    + [(c, False) for c in must_pass])
        for c, expect_fail in runnable:
            clog = OUT / f"{name}.{c.kind}.{c.spec.replace('/', '_')}.log"
            if c.kind == "unit":
                r = run_unit(wt, c, clog)
                if r["ran"] == 0:
                    # A must-PASS key that selects nothing is as stale as a
                    # must-fail one: `unittest -k` exits non-zero on an empty
                    # selection and a driver that read that as "FAILED as
                    # required" is the ninth vacuous shape found here.
                    verdicts.append((False, str(c),
                                     "SELECTED NO TESTS -- STALE KEY"))
                elif expect_fail:
                    ok = r["failures"] > 0
                    verdicts.append((ok, str(c),
                                     f"{r['failures']} assertion failure(s) "
                                     f"of {r['ran']}" if ok else
                                     "no assertion failure -- NOT "
                                     "DISCRIMINATING"))
                else:
                    ok = r["failures"] == 0 and r["errors"] == 0
                    verdicts.append((ok, str(c),
                                     f"{r['ran']} passed" if ok else
                                     f"{r['failures']}f/{r['errors']}e in a "
                                     f"MUST-PASS selection"))
            else:                                   # mesen
                r = run_mesen(wt, c, clog, c.want or None)
                if expect_fail:
                    ok = (r["rc"] != 0 and not r["traceback"]
                          and (r["attributed"] is not False))
                    verdicts.append((ok, str(c),
                                     f"failed through the intended assertion "
                                     f"({len(r['fails'])} failing check(s))"
                                     if ok else
                                     ("the item CRASHED" if r["traceback"]
                                      else "did not fail through the intended "
                                           "assertion")))
                else:
                    ok = r["rc"] == 0
                    verdicts.append((ok, str(c), "the item passed" if ok else
                                     "the item FAILED -- too broad"))

        for ok, what, why in verdicts:
            print(f"  {'PASS' if ok else '**FAIL**':10} {what:52} {why}")
        results[name] = (bool(verdicts) and all(v[0] for v in verdicts), "")
        sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)

    print("=" * 70)
    bad = [n for n, (ok, _w) in results.items() if not ok]
    for n, (ok, why) in sorted(results.items()):
        print(f"  {'DISCRIMINATING' if ok else '*** NOT PROVEN':18} {n}  {why}")
    print(f"\n  {len(results)} control(s), {len(results) - len(bad)} "
          f"discriminating, {len(bad)} not proven")
    print(f"  {len(RETIRED)} retired")
    print("\n  READ THE PER-CONTROL HALVES, NOT THIS SUMMARY. \"19 controls\" "
          "was true\n  of M2-D and three of them verified nothing.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
