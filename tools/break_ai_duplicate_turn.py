#!/usr/bin/env python3
"""024 §10 / 024-F -- DUPLICATE TURN CONSUMPTION, reached at last.

**THIS CONTROL WAS RETIRED AND IS NOW RESTORED, BECAUSE THE ORACLE WAS THE
PROBLEM RATHER THAN THE REACHABILITY.** M2-F.4 tried three targets and
measured every one unreachable -- `cb_enemy_turn`'s `act_committed` guard (0
frames in 4,000 with an ACTIVE enemy turn, `act_stage` zero and
`act_committed` set), its `act_stage` guard (`cb_schedule` routes to the
RESOLVER whenever `act_stage` is non-zero, so the ACTIVE arm is only entered
with it already zero) and `complete_turn`'s ACTED test (the success path
writes CB_EMPTY to `act_actor` first, so a second call returns at the opening
compare). All three findings stand.

What none of them addressed is the ORACLE:
`test_an_enemy_turn_retires_exactly_once` counts ACTED 0 -> 1 TRANSITIONS, so
a second consumption of an ALREADY-ACTED actor was invisible to it whether or
not one was reachable. 024-F closed that with
`EmulatedEnemyDuplicateTurn.test_no_action_is_ever_published_for_an_already_
acted_combatant`, which watches the PUBLICATION -- the 0 -> non-zero
transition of `act_stage` -- and checks the actor's eligibility at that
moment.

So the patch now targets the one place that decides eligibility rather than
the three that merely re-check it: `schedulable` stops testing CB_F_ACTED, and
the scheduler is free to hand a second turn to a combatant that has already
taken one.

**THE ROUND STILL ADVANCES AND THE ORDER IS STILL INTERNALLY CONSISTENT**,
which is why the counters do not see it: nothing is corrupted, a combatant
simply acts twice.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda cb_flags, x
        and #CB_F_ACTED
        bne no
        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
"""
BROKEN = """        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
"""

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"schedulable's ACTED test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: schedulable ignores CB_F_ACTED, so a "
      "combatant may take a second turn in one round")
