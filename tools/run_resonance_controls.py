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
        [battle("test_a_missed_action_applies_no_mark")],
        # **`test_a_miss_changes_no_hp` IS IN THE MUST-PASS HALF, AND IT WAS
        # IN THE MUST-FAIL HALF FIRST.** The reasoning was that removing a
        # structural guard removes everything the structure guaranteed; the
        # sweep measured otherwise -- "no assertion failure" -- and the reason
        # is that a MISSED entry never computes a magnitude at all, so
        # `apply_hp` subtracts nothing however far down the path it gets. A
        # must-fail key must name something the defect actually breaks;
        # otherwise it belongs here, where it says something: the mark guard
        # and the HP guarantee are independent, and only the first is removed.
        [battle("EmulatedResonanceOccupancy"),
         resolver("test_a_miss_changes_no_hp")],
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
    "announceperentry": (
        "break_reso_announce_per_entry.py", "world",
        [battle("test_a_multi_entry_reaction_still_announces")],
        # **THE SINGLE-ENTRY ORACLE MUST STILL PASS**, or the control would
        # only show that the announcement broke, not that it broke in the one
        # case the rejected trigger cannot see.
        [battle("test_a_reaction_announces_itself_on_the_message_line"),
         battle("test_no_stale_announcement_survives_into_the_next_action")],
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

    # ---- 026-F-R2: the incomplete half of 026-D's X-clobber fix ----------
    "statusxsite": (
        "break_status_x_restore_site.py", "world",
        [battle("test_the_application_pending_bit_never_survives_an_"
                "applying_action")],
        # **EVERY STATUS ORACLE PASSES UNDER IT.** The status lands correctly
        # whenever it lands and a failed roll is meant to do nothing, so the
        # defect is invisible from the status side entirely -- it is only the
        # CALLER that was handed a destroyed X.
        [unit("EmulatedEnemyTurnDiscipline"),
         battle("test_a_mark_from_another_combatant_does_react")],
    ),

    # ---- 027-B/D: the battle's terminal outcomes -------------------------
    "outcomeperentry": (
        "break_outcome_per_entry.py", "world",
        # **THE ORDER IS WHAT SEES IT, NOT THE VALUES.** The first sweep
        # reported NOT DISCRIMINATING against the reward oracle, and the
        # reason is measured: the shipped drive is SINGLE-TARGET, so a
        # per-entry evaluation and a per-action one coincide on the reward --
        # every figure stays correct. What moves is WHEN the conclusion is
        # published: inside `do_apply`, so VICTORY is rendered before the
        # damage line that caused it. The victory oracle records the message
        # SEQUENCE for exactly this.
        [battle("test_a_battle_won_concludes_announces_and_waits_to_be_dismissed")],
        # Single-target victory still works completely, which is what makes
        # this a control about the PLACEMENT rather than about the mechanism.
        [host("HostBattleOutcomes"),
         battle("test_a_successful_escape_ends_the_battle_and_earns_"
                "nothing")],
    ),
    "earlyremoval": (
        "break_enemy_early_removal.py", "world",
        # **THE MUST-FAIL HALF IS THE ONLY ORACLE THAT CAN SEE IT, AND THE
        # MUST-PASS HALF IS THE REASON IT EXISTS.** With the patch applied
        # every per-cell claim still holds completely -- the creature's cells
        # hold the battlefield's own tiles, in the right places, with nothing
        # written outside its range -- because the removal is correct in
        # every respect except WHEN. `EmulatedEnemyArtwork` is therefore in
        # the must-PASS half deliberately, the same placement
        # `break_battle_cursor.py` gives the variable-reading test.
        [unit("EmulatedEnemyRemovalSequence")],
        [unit("EmulatedEnemyArtwork"),
         host("test_the_two_cadences_come_from_existing_countdowns")],
    ),
    "escapeshift": (
        "break_escape_logical_shift.py", "world",
        # **ONLY THE ARITHMETIC ITSELF CAN BE ASKED.** The draw still happens,
        # one RNG call is still consumed, the outcome is still written and the
        # turn is still consumed on failure -- the PROBABILITY is what moves,
        # and the clamp keeps every value in range so nothing refuses.
        [host("test_the_runtime_implements_the_approved_arithmetic")],
        [battle("test_a_successful_escape_ends_the_battle_and_earns_"
                "nothing"),
         host("test_the_clamp_binds_at_both_ends")],
    ),
    "defeatwriteback": (
        "break_defeat_writes_back.py", "world",
        [battle("test_a_wiped_party_publishes_defeat_and_writes_nothing_"
                "back"),
         host("test_a_defeat_writes_no_persistent_party_state")],
        # victory's write-back is untouched, which is the distinction: the
        # defect is about WHICH outcomes reconcile, not about whether the
        # interface works.
        [battle("test_the_surviving_party_is_written_back")],
    ),

    # ---- 026-G-R1: the compacted command column -------------------------
    "cmdcursorrow": (
        "break_cmd_cursor_row.py", "world",
        # **ONLY THE RENDERED CURSOR SEES IT.** `bt_cmd` is correct, the arms
        # skip correctly, the clamp works and A executes the right command --
        # so the key names the one oracle that compares the MARKED ROW
        # against the row the command occupies.
        # **TWO DETECTORS, AND LISTING THE WHOLE HOST CLASS AS MUST-PASS WAS
        # WRONG.** The rendered oracle sees the glyph on the wrong row -- 3
        # assertion failures of 1 -- and `HostCommandVisibility`'s
        # source-level check sees the resolution itself disappear, because the
        # patch removes the very `cmp bt_cmd` it pins. The first sweep
        # reported NOT PROVEN for that reason: a must-pass key the defect
        # legitimately breaks is a misclassification, not a weak oracle.
        [battle("test_every_displayed_row_executes_the_command_it_shows"),
         host("test_the_runtime_never_treats_bt_cmd_as_a_row")],
        # The labels, the compaction, the navigation and the COMPILER side are
        # untouched, and must stay passing or the control would only show that
        # something broke rather than that THIS broke. The compiler-side tests
        # are named individually rather than by class, for the reason above.
        [battle("test_each_character_is_offered_only_the_commands_it_has"),
         battle("test_the_cursor_skips_an_omitted_command_in_both_"
                "directions"),
         host("test_the_emitted_tables_match_the_derivation"),
         host("test_a_character_with_no_skills_is_not_offered_skill")],
    ),

    # ---- 026-F-R2 / F6-UI-001: the filtered row -> ability mapping -------
    "menucategory": (
        "break_menu_category_offset.py", "world",
        # **THE MUST-FAIL HALF READS THE RENDERED NAMETABLE**, which is the
        # only place the defect exists: `bt_sub` is a correct row number
        # throughout and the published id is a legal ability the resolver
        # accepts, pays for and commits -- as the wrong action.
        # **THE EMPTY-CATEGORY KEY IS GONE, AND NOT BECAUSE IT WENT STALE.**
        # 026-G-R1 superseded UI04: a category the character has none of is
        # not OFFERED, and that absence is decided by the asset compiler --
        # which this control does not touch. The renamed oracle therefore
        # passes under the defect and would have reported it as
        # non-discriminating, so it belongs in the must-pass half below.
        [battle("test_each_command_displays_only_its_own_category")],
        # **AND THE HOST TIER MUST STILL PASS.** The compiler's split is
        # untouched, so `HostAbilityCategories` is perfect with the defect
        # applied -- which is the whole claim: the classification being right
        # at build time says nothing about the row resolving through it.
        [host("HostAbilityCategories"),
         battle("test_an_empty_category_is_not_offered_at_all")],
    ),
}

#: **THREE CONTROLS DO NOT FIRE, AND EACH REASON IS MEASURED RATHER THAN
#: ASSUMED.** CLAUDE.md's rule is that a control that does not fire is a result
#: about REACHABILITY, but only once the reason is measured -- M2-F.2 recorded
#: exactly this for three of its objectives and was right to. These stay LIVE
#: rather than retired: the patch still applies, and the day the content makes
#: the defect reachable the control starts discriminating. The host tests named
#: beside each are what fail if that day comes silently.
UNREACHABLE = {
    "outcomeperentry": (
        "the shipped drive is SINGLE-TARGET, and for a single-target kill the "
        "entry's completion and the action's completion coincide -- there is "
        "no later entry to cut short, so neither a value nor the announcement "
        "ORDER changes. Measured twice: against the reward oracle (every "
        "figure correct) and against the victory oracle's message SEQUENCE "
        "(VICTORY still last). The defect needs a GROUP ability that defeats "
        "the last two enemies in one action, and `validate_abilities` refuses "
        "a group-target ability in a behaviour list while the party's drive "
        "here is ATTACK -- so nothing reaches it. The placement is instead "
        "asserted at the SOURCE by `HostResonanceControlReachability."
        "test_the_terminal_evaluation_is_still_per_action`, which is the "
        "sentry: the day the evaluation moves into the entry walk, or a group "
        "kill becomes drivable, this control starts discriminating."),
    "markonnegated": (
        "no authored path sets AF_NEGATED. Its ONE producer is `do_entry`'s "
        "post-commit re-validation, which fires when a committed target is no "
        "longer LIVE and ALIVE -- and nothing in the shipped content can do "
        "that between commitment and resolution: each entry of a group action "
        "has a distinct target, and poison floors at 1 HP. So dropping "
        "AF_NEGATED from `do_apply`'s guard changes nothing observable. "
        "`HostResonanceControlReachability."
        "test_af_negated_still_has_exactly_one_producer` is the sentry."),
    "remarkafter": (
        "NO AUTHORED ABILITY BOTH APPLIES A MARK AND REACTS TO ONE -- "
        "measured over the whole set: the three appliers are FLAME, BLAZE and "
        "FROST plus DRAIN, and the four reactors are LUNGE, FLURRY, SPORE and "
        "DAZE, with no overlap. So re-raising the pending bit on the reaction "
        "arm reaches `reso_mark`, which returns at `bt_abil_mbase == 0`, and "
        "nothing is re-applied. R09 is a guarantee about a combination the "
        "content does not yet contain. `HostResonanceControlReachability."
        "test_no_authored_ability_both_applies_and_reacts` is the sentry."),
    "repeateval": (
        "a repeated evaluation needs a SECOND qualifying hit with something "
        "left to act on, and the content has neither half: the only "
        "multi-hit ability is FLURRY at three hits and it REACTS, so its "
        "first hit consumes the mark and the second and third find nothing; "
        "and no multi-hit ability APPLIES, so there is no second roll to "
        "double. Discarding `reso_claim`'s verdict is therefore "
        "unobservable. `HostResonanceControlReachability."
        "test_no_multi_hit_ability_applies_a_mark` is the sentry."),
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
