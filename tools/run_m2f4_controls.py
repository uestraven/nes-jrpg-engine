#!/usr/bin/env python3
"""M2-F.4's enemy-AI negative controls, with both halves reported.

    python3 -I tools/run_m2f4_controls.py [revision] [--only NAME]

024 §10 names twelve defect classes a qualification must discriminate. Six of
them are the AI's own and are here; the other six -- duplicate damage
application, direct HP mutation bypassing the resolver, damage reactions on
misses, stale hurt retriggering, false victory and exhaustion failure -- target
resolver and presentation paths whose controls belong with those modules, and
several are already covered by the resolver set 023-D registered.

**THE RUNNER IS `run_overlay_controls`'s, IMPORTED, NOT COPIED**, for the
reason that driver's own header gives: a second copy of a runner is the same
defect as a second copy of an oracle, which this project has paid for four
times. It already knows how to make a disposable worktree, apply a patch,
build a named target, run a `unittest -k` selection and report
`SELECTED NO TESTS -- STALE KEY` rather than reading a key that matches
nothing as "FAILED as required".

**EVERY MUST-FAIL KEY NAMES SOMETHING THE DEFECT CAN ACTUALLY REACH.** M2-D
reported a control as non-discriminating because its key named a test the
defect could not touch, and that is a reporting error rather than a finding.
The mapping below is written from what each patch changes, not from what
sounds related.
"""
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from run_overlay_controls import Check, run_unit, sh            # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/m2f4-controls")


def ai(key):
    """A selection from the enemy-AI suite."""
    return Check("unit", key, "test_emulated_enemy_ai.py")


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
CONTROLS = {
    # ---- §10: duplicate turn consumption, RESTORED FROM RETIREMENT ----
    # **THE ORACLE WAS THE PROBLEM, NOT THE REACHABILITY.** M2-F.4 measured
    # all three of this control's candidate targets unreachable and retired
    # it; those findings stand. What none of them addressed is that
    # `test_an_enemy_turn_retires_exactly_once` counts ACTED 0 -> 1
    # TRANSITIONS, so a second consumption of an already-ACTED actor was
    # invisible to it whether or not one was reachable. 024-F closed that with
    # an oracle that watches the PUBLICATION and checks eligibility at that
    # moment, so the patch now targets the ONE place that decides eligibility
    # -- `schedulable`'s ACTED test -- rather than the three that merely
    # re-check it. The round still advances and the order is still internally
    # consistent, which is why the counters do not see it.
    "aidupeturn": (
        "break_ai_duplicate_turn.py", "world",
        [ai("test_no_action_is_ever_published_for_an_already_acted_"
            "combatant")],
        # **THE MUST-PASS HALF NAMES WHAT THE DEFECT LEAVES ALONE, AND MY
        # FIRST CHOICE DID NOT.** A two-site patch that removes an interlock
        # breaks round discipline outright, so the target and retirement
        # tests FAIL on it -- and a control that breaks everything proves only
        # that the suite notices a broken build. Composition and
        # initialization do not depend on turn selection at all, which is
        # what makes them the right half here.
        [battle("EmulatedBattleComposition"),
         combat("EmulatedCombatInitialization")],
    ),
    # ---- §10: illegal target selection ----
    # The scan widens to CB_MAX, so an enemy may name its own side. **The
    # resolver REFUSES that**, so the defect produces a no-effect turn rather
    # than friendly fire -- a test checking only "party HP did not rise"
    # passes on it, which is why the target test checks the slot AND its
    # liveness.
    "aitarget": (
        "break_ai_illegal_target.py", "world",
        [ai("test_the_enemy_target_is_a_living_party_member")],
        [battle("EmulatedBattleTargetMode")],
    ),
    # **THE KEY WAS WRONG, NOT THE CONTROL.** The patch drops ALIVE from the
    # eligibility pair, and the plain target census never notices because
    # across twenty enemy actions no party member is ever incapacitated --
    # the party casts MAGIC and takes damage slowly. The test that supplies
    # that precondition is the one this control breaks.
    "aikotarget": (
        "break_ai_ko_target.py", "world",
        [ai("test_a_downed_member_is_never_chosen_as_a_target")],
        [battle("EmulatedBattleTargetMode"),
         ai("test_the_enemy_target_is_a_living_party_member")],
    ),
    # ---- §10: premature action retirement ----
    # **RETARGETED AT BANK 4's STAGE RELEASE**, which is the change that
    # actually created the one-frame enemy turn. Restoring `do_select`'s
    # witness claim was tried first and is MASKED: `cb_enemy_turn` publishes
    # on the same ACTIVE frame and `cb_schedule` then routes to the resolver,
    # so `complete_turn` is not reached until the action finishes whoever
    # claimed the witness -- measured, `anm_subject` is $FF through every
    # publication frame.
    #
    # The defect is **silent to every counter**: rounds still advance,
    # ordering still holds, at-most-once still holds, and the enemies simply
    # do nothing -- the exact state the milestone was raised to replace.
    "aiplaceholder": (
        "break_ai_placeholder_claim.py", "world",
        [ai("test_an_enemy_publishes_a_request_through_the_shared_lifecycle"),
         ai("test_every_enemy_action_lands_or_misses_correctly"),
         ai("test_successive_rounds_need_no_memory_injection")],
        [battle("EmulatedBattleInterface")],
    ),
    # ---- §10: incorrect RNG accounting ----
    # **THE DRAW STILL HAPPENS**, so selection and damage are unchanged and
    # only the accounting is wrong. Every behavioural key must pass; only the
    # reconciliation sees it.
    "airngcount": (
        "break_ai_rng_accounting.py", "world",
        [ai("test_the_target_draw_is_counted_as_one_logical_sample")],
        [ai("test_the_enemy_target_is_a_living_party_member"),
         ai("test_an_enemy_turn_retires_exactly_once")],
    ),
    # ---- 024-E-R1 §7: STALE OR INCORRECT STATUS-PANEL HP ----
    # **REQUIRED EXPLICITLY, AND IT IS THE ONE THE ORIGINAL QUALIFICATION
    # NEEDED.** It restores the defect the Executive rejected: the panel
    # reads the PERSISTENT party copy, which no battle writes, so the figures
    # freeze while the resolver damages combatant HP. Every
    # authoritative-state oracle passes on that build -- the damage, the
    # hurt, the pose precedence and the message figure are all correct -- and
    # only an oracle that decodes the RENDERED DIGITS can see it.
    "panelstalehp": (
        "break_panel_stale_hp.py", "world",
        [ai("test_the_rendered_digits_follow_every_applied_attack")],
        [ai("test_every_enemy_action_lands_or_misses_correctly"),
         ai("test_the_enemy_target_is_a_living_party_member")],
    ),
    # ===================== 024-E-R2: THE ENEMY ANIMATION ==================
    # ---- §4: only the acting enemy animates ----
    # **IT STANDS FOR THE TWO MECHANISMS R2 REJECTED ON MEASUREMENT.** An
    # attribute tint recolours the terrain inside an enemy's own bounding box
    # and a CHR swap moves every enemy sharing a composited pattern; this
    # patch produces the same observable -- a neighbour changing -- from a
    # plausible implementation of the mechanism that was chosen.
    "enemypaintall": (
        "break_enemy_paint_all.py", "world",
        [ai("test_no_other_enemy_changes_while_one_reacts")],
        [ai("test_the_struck_enemy_disappears_and_returns"),
         ai("test_no_cell_ever_holds_an_unexpected_tile")],
    ),
    # ---- 020-E.1 §4: no unexplained graphic may remain ----
    # The disappearance still happens, so every "did the artwork leave"
    # oracle passes. Only the residue test sees it.
    # **RETARGETED AT THE RESTORE ARM ITSELF.** The first version removed
    # `bt_enemy_want`'s reaction-tail test, and that STOPPED WORKING when
    # §6.3 made the reaction's expiry release `bt_ehit`: the want then falls
    # through to the attack arm and returns NONE anyway, so the enemy is
    # repainted and nothing is broken. A control stale against a later fix in
    # the same revision, found by running it.
    "enemynorestore": (
        "break_enemy_no_restore.py", "world",
        [ai("test_every_enemy_is_composited_again_once_the_action_is_over")],
        [battle("EmulatedBattleInterface")],
    ),
    # ---- the scratch collision measurement found during implementation ----
    # **EVERY STATE VARIABLE STILL TRANSITIONS CORRECTLY**: `anm_shake`
    # alternates, `anm_eleft` reaches zero, the cadence is right and nothing
    # is refused. The walker simply starts two bytes into the triple and
    # writes battlefield tiles down a +33-stride diagonal. Only an oracle
    # that classifies each CELL against BOTH of its legitimate values sees it.
    # **AND IT FOUND AN ORACLE GAP, WHICH IS WHAT CONTROLS ARE FOR.** The
    # first two keys were `test_no_cell_ever_holds_an_unexpected_tile` and
    # the residue test, and BOTH PASSED COMPLETELY -- because the defect
    # writes to the wrong PLACE, so every enemy's own cells stay untouched
    # and therefore perfectly correct. Measured on the patched build: **0
    # cells changed inside the enemies and 8 changed outside them.** The
    # keys are the two oracles that can see that: the whole-battlefield
    # invariant added for it, and the disappearance test, which fails
    # because the enemy never blanks at all.
    "enemywalker": (
        "break_enemy_walker_scratch.py", "world",
        [ai("test_nothing_outside_the_enemies_own_cells_is_ever_written"),
         ai("test_the_struck_enemy_disappears_and_returns")],
        [battle("EmulatedBattleComposition")],
    ),
    # ---- §4: an enemy's DEFEND must be distinguishable ----
    "enemydefend": (
        "break_enemy_defend_pulses.py", "world",
        [ai("test_a_defending_enemy_does_not_look_like_an_attacker")],
        [ai("test_the_acting_enemy_pulses_during_its_attack"),
         ai("test_no_cell_ever_holds_an_unexpected_tile")],
    ),
    # ---- §A2: the ordering defect R2's own measurement found ----
    # **EVERY OWNERSHIP ORACLE PASSES ON IT.** `bt_actor` is correct on the
    # frames a highlight is drawn, the prompt still follows ownership and the
    # scheduler is untouched; what breaks is the QUEUE -- 84 bytes requested
    # on 47 consecutive frames and four panel fields refused whole.
    "enemyoscillate": (
        "break_enemy_actor_oscillation.py", "world",
        [ai("test_the_paint_never_costs_a_text_update_its_place")],
        [battle("EmulatedBattleActiveCharacter")],
    ),
    # ---- the stale-actor animation defect 024-C1 found by measurement ----
    # The index-only guard, restored. **The index is still IN RANGE**, which
    # is exactly why the original guard passed and why a bounds test cannot
    # see this.
    "aistalepose": (
        "break_ai_stale_actor_pose.py", "world",
        [ai("test_no_party_artwork_moves_during_an_enemy_action")],
        [battle("EmulatedBattleInterface"),
         combat("EmulatedCombatInitialization")],
    ),
}

#: **RETIRED, WITH THE REASON MEASURED RATHER THAN ASSUMED.** A control that
#: quietly vanishes from a driver is indistinguishable from one nobody
#: noticed was stale, so it is recorded here with what was measured and its
#: first-sweep evidence stands.
RETIRED = {
    "enemypaintfirst": (
        "break_enemy_paint_first.py",
        "THE CONTENTION THE GATE PREVENTS IS NOT REACHABLE IN ANY MEASURED "
        "WORKLOAD. The patch moves `bt_enemy_tick` ahead of every text writer "
        "and removes both empty-frame gates, so a 30-byte paint precedes a "
        "66-byte menu column or an 84-byte panel refresh -- and "
        "`stream_queue_bytes` refuses a command WHOLE, so a menu row or a "
        "status field should simply not appear. **Measured on the patched "
        "build across 10 enemy-animation events: `wtext_refused` 0, "
        "`str_overflow` 0, and the cadences identical to the shipped "
        "build's.** The paint transitions and the dirty-bit services land on "
        "different frames, because a flag raised by `bt_hurt_tick` or "
        "`cb_sync_actor` -- both of which run AFTER the chain -- is serviced "
        "on the following frame. The gate is RETAINED as defence in depth "
        "with that reason recorded, and the queue-contention CLASS is "
        "covered by `enemyoscillate`, which does discriminate: it produced "
        "19 refusals in 900 frames and four panel fields refused whole."),

}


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
        patch, target, must_fail, must_pass = CONTROLS[name]
        print("=" * 70)
        print(f"CONTROL: {name}  ({patch} -> {target})")
        print("=" * 70, flush=True)
        # A UNIQUE WORKTREE PATH PER RUN: an aborted run leaves a directory
        # `isolated_build.sh` then correctly refuses, and a driver that reuses
        # one path reports BUILD FAILED for a reason unrelated to the control.
        wt = pathlib.Path(f"/tmp/m2f4-ctl-{name}-{os.getpid()}")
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
        for c, expect_fail in ([(c, True) for c in must_fail]
                               + [(c, False) for c in must_pass]):
            clog = OUT / f"{name}.{c.spec.replace('/', '_')}.log"
            r = run_unit(wt, c, clog)
            if r["ran"] == 0:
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
        results[name] = (all(v[0] for v in verdicts), "")
        sh(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO)

    print("=" * 70)
    bad = [n for n, (ok, _w) in results.items() if not ok]
    for n, (ok, why) in sorted(results.items()):
        print(f"  {'DISCRIMINATING' if ok else '*** NOT PROVEN':18} {n}  {why}")
    print(f"\n  {len(results)} control(s), {len(results) - len(bad)} "
          f"discriminating, {len(bad)} not proven")
    print("\n  READ THE PER-CONTROL HALVES, NOT THIS SUMMARY.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
