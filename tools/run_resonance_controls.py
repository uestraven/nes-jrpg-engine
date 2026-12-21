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

# **THE SWEEP LOOP IS `run_resolver_controls`'s, REUSED, NOT COPIED.** It is
# about a hundred lines -- the disposable worktree, the patch, the named build,
# the `unittest -k` selection, the `tool` dispatch and the `SELECTED NO TESTS
# -- STALE KEY` guard -- and every one of those lines exists because a sweep
# once reported something it had not measured. A fifth copy of it is the
# second-copy defect this project has paid for six times, so this module
# supplies the TABLE and borrows the loop by rebinding the two globals the loop
# reads. The adapter is three lines and is visible; a copy would not be.
import run_resolver_controls as _rc                 # noqa: E402
from run_overlay_controls import Check              # noqa: E402,F401


#: **THE HELPERS BUILD `Check` OBJECTS, NOT TUPLES.** The borrowed loop reads
#: `c.kind`, `c.spec` and the module pattern off them; a plain tuple raised
#: `'tuple' object has no attribute 'spec'` on the first control, which is the
#: price of reusing a loop without reading what it expects. Reported as a
#: crash rather than as a verdict, which is exactly the failure mode the shared
#: loop exists to avoid -- so the lesson applies to the adapter too.
def unit(name):
    """A selection from the enemy-AI suite, which owns the X-clobber oracles."""
    return Check("unit", name, "test_emulated_enemy_ai.py")


def battle(name):
    """A selection from the battle suite, which owns the Resonance rules."""
    return Check("unit", name, "test_emulated_battle.py")


def host(name):
    return Check("unit", name, "test_host_world.py")


def resolver(name):
    return Check("unit", name, "test_emulated_resolver.py")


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

    # ---- 026-F: the ten the delegation names ----------------------------
    "markonmiss": (
        "break_reso_mark_on_miss.py", "world",
        # BOTH, because the patch removes a structural guarantee and therefore
        # everything that guarantee provided. Hiding the second would be the
        # "a must-fail key that names a test the defect could not reach"
        # mistake in reverse.
        [battle("test_a_missed_action_applies_no_mark"),
         resolver("test_a_miss_changes_no_hp")],
        [battle("EmulatedResonanceOccupancy")],
    ),
    "markonnegated": (
        "break_reso_mark_on_negated.py", "world",
        [battle("test_a_missed_action_applies_no_mark")],
        [battle("EmulatedResonanceOccupancy")],
    ),
    "selftrigger": (
        "break_reso_self_trigger.py", "world",
        [battle("test_a_combatant_cannot_react_to_its_own_mark")],
        [battle("test_a_mark_from_another_combatant_does_react")],
    ),
    "remarkafter": (
        "break_reso_replace_after_consume.py", "world",
        [battle("test_a_reacting_action_does_not_remark_its_own_target")],
        [battle("test_a_mark_from_another_combatant_does_react")],
    ),
    "expirywrap": (
        "break_reso_expiry_wrap.py", "world",
        [battle("test_the_expiry_age_is_correct_across_the_round_counter_"
                "wrap")],
        # **THE ORDINARY EXPIRY MUST STILL PASS**, which is what makes this a
        # control about the WRAP rather than about expiry in general: the
        # unmasked subtraction is correct for 254 rounds in 256.
        [battle("test_a_mark_expires_two_round_boundaries_after_it_was_"
                "applied")],
    ),
    "repeateval": (
        "break_reso_repeat_evaluation.py", "world",
        [battle("test_a_reacting_action_does_not_remark_its_own_target")],
        [battle("test_a_mark_from_another_combatant_does_react")],
    ),
    "reactiondraws": (
        "break_reso_reaction_draws.py", "world",
        [battle("test_a_reaction_consumes_no_rng_draw")],
        [battle("test_a_mark_from_another_combatant_does_react")],
    ),
    "invisiblemark": (
        "break_reso_invisible_mark.py", "world",
        # **THE SHARPEST OF THE TEN.** `cb_mark`, `cb_mark_meta`, the expiry
        # and every reaction stay exactly correct, so every state oracle
        # passes; only something that reads OAM sees it. That is the
        # `BT_F_CURSOR` defect aimed at Resonance.
        [battle("EmulatedResonanceOccupancy"),
         battle("test_an_injected_mark_renders_its_own_elements_sigil")],
        [battle("test_a_mark_from_another_combatant_does_react"),
         battle("test_a_mark_expires_two_round_boundaries_after_it_was_"
                "applied")],
    ),
}

#: Controls retired with the thing they tested, named with the reason. Nothing
#: is deleted: a qualification that cites a count must cite this table with it.
RETIRED = {
    # **TWO OF THE DELEGATION'S TEN HAVE NO PATCH, AND THE REASON IS RECORDED
    # RATHER THAN THE COUNT SOFTENED.**
    "recursivesecondary": (
        "no patch: `act_sec_done` guards a secondary effect PER RECIPIENT PER "
        "ENTRY and NOTHING AUTHORS A SECONDARY EFFECT, so there is no "
        "producer to make recurse. R15 is satisfied by an absent producer, "
        "not by a guard that fires -- the same disposition M2-F.2 recorded for "
        "its revived check. A patch would break a path no fixture reaches."),
    "prematurereaction": (
        "already covered by `break_seq_premature_reaction.py`, 025-F-R2's "
        "control, which restores `bt_hurt_tick` arming before "
        "`ACT_STAGE_PLAY`. A second patch at the same site would be a second "
        "copy of one control; `EmulatedActionSequencing` is its oracle and it "
        "is in the gate."),
}

if __name__ == "__main__":
    _rc.CONTROLS = CONTROLS
    _rc.RETIRED = RETIRED
    _rc.OUT = pathlib.Path(__file__).resolve().parent.parent / \
        "evidence" / "m2f6-resonance" / "controls"
    raise SystemExit(_rc.main())
