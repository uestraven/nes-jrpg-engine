#!/usr/bin/env python3
"""M2-F.5's ability, cost, status and enemy-behaviour negative controls.

    python3 -I tools/run_abil_controls.py [revision] [--only NAME]

**THE RUNNER IS `run_overlay_controls`'s, IMPORTED, NOT COPIED.** A second copy
of a runner is the same defect as a second copy of an oracle, and this project
has paid for that five times. It already knows how to make a disposable
worktree, apply a patch, build a named target, run a `unittest -k` selection,
and report `SELECTED NO TESTS -- STALE KEY` rather than reading a key that
matches nothing as "FAILED as required".

TWO OF THESE CONTROLS ARE DEFECTS THAT WERE REAL. `aiorder` and `aiactor`
reintroduce the two faults 025-C actually shipped into a test run --- the
behaviour lists emitted in the wrong order, and the enemy actor cached in a
byte `range_reject` destroys. Both are kept because each is a case where every
legality oracle passed and only one specific oracle saw the fault:

  * the ordering defect left every published command legal, correctly sided,
    correctly alive and costing exactly one sample. The enemies simply always
    DEFENDED, because the passive list's only rule is DEFEND.
  * the actor-cache defect published an ability no behaviour list names, which
    an enemy cannot afford, so the resolver refused it and the publisher
    republished --- a LIVELOCK that presents as "the round counter never
    advanced", with `cb_ai` reading correctly throughout.

**EVERY MUST-FAIL KEY NAMES SOMETHING THE DEFECT CAN ACTUALLY REACH**, and
every must-pass key names something it leaves alone. M2-D reported a control as
non-discriminating because its key named a test the defect could not touch,
which is a reporting error rather than a finding; the mapping below is written
from what each patch changes.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import Check, run_table            # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/m2f5-controls")


def ab(key):
    """A selection from the ability, cost and status suite."""
    return Check("unit", key, "test_emulated_abilities.py")


def sched(key):
    """A selection from the scheduler suite."""
    return Check("unit", key, "test_emulated_scheduler.py")


def combat(key):
    """An unaffected must-pass selection from the combatant-model suite."""
    return Check("unit", key, "test_emulated_combat.py")


def resolver(key):
    """A selection from the core resolution suite."""
    return Check("unit", key, "test_emulated_resolver.py")


#: name -> (patch, make target, must_fail, must_pass)
CONTROLS = {
    # ---- CT02 / CT10: the deduction is per ACTION ----
    # A single-hit ability cannot discriminate this: each deduction on its own
    # is correct, so affordability, the HP floor and the charge counter all
    # pass. Only the multi-hit workload sees it.
    # **MEASURED NOT DISCRIMINATING, AND THE REASON IS A RESULT.** `commit`
    # tests `act_cost_paid` BEFORE it calls `abil_pay`, and `commit` is called
    # once per action -- `do_entry` does not call it -- so once-per-action
    # payment is guaranteed STRUCTURALLY and `abil_pay`'s own latch guards
    # nothing. Removing it changed no observable behaviour: the multi-hit
    # deduction stayed at exactly the authored cost.
    #
    # This is the "one patch bypassed a check that the next check masked"
    # shape CLAUDE.md records, and the right disposition is the one 024-F
    # applied to `aidupeturn`'s unreachable targets: the key moves to the
    # MUST-PASS half, where it says something true -- that the inner latch is
    # defence in depth and its removal breaks nothing -- rather than being
    # reported as a non-discriminating control.
    "abilcostentry": (
        "break_abil_cost_per_entry.py", "world",
        [],
        [ab("test_an_mp_cost_is_deducted_exactly_once_for_a_multi_hit_ability"),
         ab("test_an_hp_cost_cannot_reduce_the_payer_below_one"),
         ab("test_a_limited_use_ability_spends_a_charge_and_runs_out")]),

    # ---- CT06: affordability is revalidated AT commitment ----
    # The pool still cannot go negative, because `abil_pay` saturates -- so a
    # test watching for an impossible value would pass. What changes is that
    # the turn is consumed and the effect applied for an unpayable action.
    "abilunafford": (
        "break_abil_unaffordable_commits.py", "world",
        [ab("test_an_unaffordable_ability_is_refused_and_deducts_nothing")],
        [ab("test_a_heal_saturates_at_maximum_and_never_exceeds_it"),
         ab("test_a_cleanse_removes_its_own_status_and_leaves_the_other_one")]),

    # ---- FA04 / §5.3: a heal never revives ----
    # The must-pass half is the REVIVAL, which needs `cb_heal_hp` to work:
    # a control that broke healing outright would prove only that the suite
    # notices a broken build.
    "abilhealrevive": (
        "break_abil_heal_revives.py", "world",
        [ab("test_a_heal_refuses_a_knocked_out_ally_rather_than_reviving_it")],
        [ab("test_a_revival_restores_a_knocked_out_ally_and_holds_it_a_round"),
         ab("test_a_heal_saturates_at_maximum_and_never_exceeds_it")]),

    # ---- FA07 / §5.4: a cleanse masks its nibble ----
    # The intended status is still removed correctly, so an oracle on a target
    # carrying only that status would pass completely.
    "abilcleansebyte": (
        "break_abil_cleanse_whole_byte.py", "world",
        [ab("test_a_cleanse_removes_its_own_status_and_leaves_the_other_one")],
        [ab("test_a_duration_ticks_once_per_round_and_expires")]),

    # ---- §5.2: magic reads MAG and RES, and no row penalty ----
    # Every magnitude stays plausible -- positive, floored, clamped,
    # minimum-one -- so a smoke test passes. Independent variation sees it.
    "abilmagicrows": (
        "break_abil_magic_takes_rows.py", "world",
        [ab("test_magical_damage_reads_magic_and_resistance_not_attack_and_defence"),
         ab("test_resistance_mitigates_magic_and_defence_does_not")],
        [ab("test_a_heal_saturates_at_maximum_and_never_exceeds_it"),
         ab("test_a_physical_skill_scales_the_same_attack_by_its_power")]),

    # ---- ST01 / §9: Poison cannot kill ----
    "statuspoislethal": (
        "break_status_poison_lethal.py", "world",
        [ab("test_poison_damages_at_the_round_boundary_and_cannot_kill")],
        [ab("test_a_duration_ticks_once_per_round_and_expires")]),

    # ---- §2.6: once per ROUND, not per turn ----
    # Every status still expires and still clears its kind, so an oracle that
    # only checked "it eventually goes away" would pass.
    "statustickrate": (
        "break_status_tick_per_turn.py", "world",
        [ab("test_a_duration_ticks_once_per_round_and_expires")],
        [ab("test_poison_damages_at_the_round_boundary_and_cannot_kill")]),

    # ---- 025-A D1: the tick precedes the charge ----
    # Nothing else moves: ordinary Poison damage, magnitude and floor are
    # identical. Only the EXPIRING round shows it.
    "statuspoisorder": (
        "break_status_poison_before_tick.py", "world",
        [ab("test_an_expiring_poison_does_not_also_damage_in_that_round")],
        [ab("test_poison_damages_at_the_round_boundary_and_cannot_kill"),
         ab("test_an_exclusive_group_clears_its_kind_with_its_duration")]),

    # ---- ST03: Silence gates MAGICAL abilities alone ----
    # The magical half of the oracle still passes on the patched build, which
    # is exactly why the physical half has to exist.
    "statussilenceall": (
        "break_status_silence_blocks_all.py", "world",
        [ab("test_silence_blocks_a_magical_ability_and_not_a_physical_one")],
        [ab("test_blind_reduces_accuracy_and_cannot_make_an_action_impossible")]),

    # ---- ST04: Blind is subtracted BEFORE the floor ----
    # Blind still reduces the hit rate, so the "it fell" half passes; the half
    # that sees it requires a blinded attacker to hit at least once.
    "statusblindfloor": (
        "break_status_blind_below_floor.py", "world",
        [ab("test_blind_reduces_accuracy_and_cannot_make_an_action_impossible")],
        [ab("test_silence_blocks_a_magical_ability_and_not_a_physical_one"),
         resolver("test_damage_is_applied_exactly_once_per_entry")]),

    # ---- FA03: a physical skill takes the MELEE path ----
    # A DEFECT THAT WAS REAL, and every stage reported success on it: the cost
    # was deducted, the turn retired, the outcome published and AF_APPLIED set
    # -- with a magnitude of zero.
    "abilskillrest": (
        "break_abil_skill_as_restorative.py", "world",
        [ab("test_a_physical_skill_scales_the_same_attack_by_its_power")],
        [ab("test_magical_damage_reads_magic_and_resistance_not_attack_and_"
            "defence"),
         ab("test_a_heal_saturates_at_maximum_and_never_exceeds_it"),
         ab("test_an_hp_cost_cannot_reduce_the_payer_below_one")]),

    # ---- EA01 / EA02: a behaviour list is indexed by cb_ai ----
    # A DEFECT THAT WAS REAL. Every legality oracle passes on it.
    # ---- 025-F: the two Executive playtest corrections ----
    # **THE DAMAGE ORACLES PASS ON BOTH OF THESE**, which is the whole
    # reason they exist. `presonevictim` leaves every magnitude, cost and
    # turn correct and breaks only which victims the presentation can name;
    # `uicostsuffix` leaves every variable correct and breaks only what is
    # on the screen. Each must-pass half names an oracle the defect cannot
    # reach, so a key that fires there would say the patch is too broad.
    "presonevictim": (
        "break_pres_single_victim.py", "world",
        [Check("unit", "test_every_enemy_a_group_ability_damages_also_reacts",
               "test_emulated_enemy_ai.py")],
        [resolver("test_damage_is_applied_exactly_once_per_entry"),
         combat("EmulatedCombatInitialization")]),

    "uicostsuffix": (
        "break_ui_cost_suffix.py", "world",
        [Check("unit", "test_every_ability_row_shows_its_authored_resource_cost",
               "test_emulated_battle.py")],
        [Check("unit", "test_magic_opens_a_submenu_and_b_cancels_it",
               "test_emulated_battle.py"),
         ab("test_an_mp_cost_is_deducted_exactly_once_for_a_multi_hit_ability")]),

    # ---- 025-F-R2: F5-PRES-002, the premature group reaction ----
    # **EVERY STATE-LEVEL ORACLE PASSES WITH THIS APPLIED** -- the flags and
    # the masks stay internally consistent and every struck enemy still
    # blanks and returns. Only the frame ORDER is wrong, so the must-fail
    # half names the oracles that watch the phase against the rendered
    # nametable, and the must-pass half names ones the defect cannot reach.
    "seqpremature": (
        "break_seq_premature_reaction.py", "world",
        [Check("unit",
               "test_group_target_animation_precedes_the_damage_reactions",
               "test_emulated_battle.py")],
        [Check("unit", "test_every_damaged_enemy_reacts_and_the_set_is_"
                       "preserved", "test_emulated_battle.py"),
         combat("EmulatedCombatInitialization")]),

    "aiorder": (
        "break_ai_behaviour_order.py", "world",
        [ab("test_an_enemy_does_use_an_ability_and_not_only_the_fallback")],
        [ab("test_an_enemy_never_publishes_a_target_on_its_own_side"),
         ab("test_an_enemy_turn_costs_exactly_one_logical_sample")]),

    # ---- the actor may not be cached where range_reject writes ----
    # A DEFECT THAT WAS REAL, and it LIVELOCKS the round.
    # **THE MUST-FAIL KEYS WERE WRONG AT FIRST AND THE MEASUREMENT SAYS WHY.**
    # They named the executable-action and round-advance oracles, because the
    # defect as it originally occurred LIVELOCKED the round. The patch
    # poisons `ai_rules_ptr`'s actor index alone, so what it reliably produces
    # is the ORDERING defect's signature -- a wild behaviour-list pointer and
    # an enemy that never casts -- while the livelock depended on what
    # `cb_ai + 55` happened to hold, which is build-dependent. Measured: both
    # original keys PASSED. The keys now name the oracle the defect reliably
    # breaks; the livelock is recorded as an observed consequence of the same
    # root cause rather than as something a control can be relied on to
    # reproduce.
    "aiactor": (
        "break_ai_actor_scratch.py", "world",
        [ab("test_an_enemy_does_use_an_ability_and_not_only_the_fallback")],
        [combat("test_battle_local_mp_exists_and_persistent_mp_is_still_untouched")]),
}


def main(argv):
    args = list(argv[1:])
    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1]
    rev = next((a for a in args if not a.startswith("--") and a != only),
               "HEAD")
    return run_table(CONTROLS, OUT, rev, REPO, "m2f5", only)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
