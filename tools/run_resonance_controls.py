#!/usr/bin/env python3
"""The M2-F.6 Resonance negative controls, with both halves reported.

    python3 -I tools/run_resonance_controls.py [revision] [--only NAME]

**THE RUNNER IS `run_overlay_controls`'s, IMPORTED, NOT COPIED** -- it already
makes a disposable worktree, applies a patch, builds a named target, runs a
`unittest -k` selection and, critically, reports `SELECTED NO TESTS -- STALE
KEY` rather than reading a key that matches nothing as "FAILED as required".
Two M2-D controls were reported as discriminating while running zero tests.

`HostPythonDriverControlAnchors` parses the `CONTROLS` table below, so every
patch is applied to a copy of the current sources FROM THE GATE rather than an
hour into a sweep -- and `HostNegativeControlAnchors` additionally requires
that a control on disk be either listed here or RETIRED with a reason. A
control that quietly vanishes from a driver is indistinguishable from one
nobody noticed was stale.

**READ THE PER-CONTROL HALVES, NOT THE SUMMARY LINE.** 020-G §4, and M2-D paid
an hour twice to learn it: "19 controls" was true and three of them verified
nothing.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import main as _main       # noqa: E402


def unit(name):
    return ("test_emulated_enemy_ai", name)


def battle(name):
    return ("test_emulated_battle", name)


def host(name):
    return ("test_host_world", name)


#: name -> (patch, make target, must-FAIL selections, must-PASS selections)
CONTROLS = {
    # ---- 026-D: the two defects `range_reject`'s X clobber produced -------
    "randomside": (
        "break_random_target_side.py", "world",
        [unit("test_a_random_target_ability_strikes_the_opposing_side")],
        # **THE MUST-PASS HALF IS THE POINT OF THIS CONTROL.** Every state
        # oracle passes under the defect: the entry resolves, applies and
        # retires exactly as it should, against the wrong combatant. If these
        # ever FAIL, a state oracle has started seeing it and the claim that
        # only a side-reading oracle can is no longer true.
        [unit("EmulatedEnemyAction"), unit("EmulatedEnemyRngAccounting")],
    ),
    "statusslot": (
        "break_status_target_slot.py", "world",
        [unit("test_a_probabilistic_status_lands_only_on_a_target_of_the_"
              "action")],
        [unit("EmulatedEnemyTurnDiscipline")],
    ),
}

#: Controls retired with the thing they tested, named with the reason. Nothing
#: is deleted: a qualification that cites a count must cite this table with it.
RETIRED = {}

if __name__ == "__main__":
    raise SystemExit(_main(CONTROLS, sys.argv[1:], retired=RETIRED))
