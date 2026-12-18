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

**AND `schedulable`'s ACTED TEST IS ITSELF DEFENCE IN DEPTH.** Removing it was
tried and measured NOT DISCRIMINATING, for the reason M2-F.2 already recorded:
the selection cursor is MONOTONIC, so within a round it never revisits an
entry and the ACTED test is never the thing that excludes one. That is a
fourth unreachable target, and it is recorded rather than quietly replaced.

So the patch targets what MAKES the cursor monotonic: `do_select` stops
advancing it on the frame it publishes an actor, so the next selection starts
at the same entry and hands the same combatant a second turn in the same
round.

**THE ROUND STILL ADVANCES AND THE ORDER IS STILL INTERNALLY CONSISTENT**,
which is why the counters do not see it: nothing is corrupted, a combatant
simply acts twice.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """found:  iny
        tya
        ora #ST_SELECT
        sta cb_turn             ; the cursor advances; the stage stays 3
"""
BROKEN = """found:  tya
        ora #ST_SELECT
        sta cb_turn             ; NC: the cursor does NOT advance
"""

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the cursor advance was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: do_select does not advance the cursor, so "
      "the same combatant is handed a second turn in one round")
