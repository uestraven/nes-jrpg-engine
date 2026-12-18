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

**AND THE CURSOR ADVANCE ALONE IS NOT ENOUGH EITHER -- A FIFTH UNREACHABLE
TARGET.** Freezing the cursor was tried and also measured NOT DISCRIMINATING,
because the two guards COMPENSATE FOR EACH OTHER: with the cursor frozen,
`schedulable`'s ACTED test rejects the acted entry and `do_select`'s `iny`
skips past it, so the selection advances anyway. That is the masking shape
CLAUDE.md records -- one patch bypassing a check that the next check covers --
and it is why a single-site patch cannot reach this class at all.

**SO THE PATCH REMOVES BOTH, AND THAT IS THE HONEST SHAPE OF THE DEFECT.**
Duplicate turn consumption is prevented by an interlock, not by one test:
`schedulable` stops testing CB_F_ACTED **and** `do_select` stops advancing the
cursor, after which the scheduler re-selects the same entry and publishes a
second action for a combatant that has already acted. Reporting this as a
two-site patch is more truthful than claiming a one-line defect: the engine
genuinely has no single point of failure here.

**THE ROUND STILL ADVANCES AND THE ORDER IS STILL INTERNALLY CONSISTENT**,
which is why the counters do not see it: nothing is corrupted, a combatant
simply acts twice.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

CURSOR = """found:  iny
        tya
        ora #ST_SELECT
        sta cb_turn             ; the cursor advances; the stage stays 3
"""
CURSOR_BROKEN = """found:  tya
        ora #ST_SELECT
        sta cb_turn             ; NC: the cursor does NOT advance
"""

ACTED = """        lda cb_flags, x
        and #CB_F_ACTED
        bne no
        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
"""
ACTED_BROKEN = """        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
"""

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
for a, what in ((CURSOR, "the cursor advance"),
                (ACTED, "schedulable's ACTED test")):
    n = t.count(a)
    assert n == 1, f"{what} was not found exactly once ({n})"
t = t.replace(CURSOR, CURSOR_BROKEN, 1).replace(ACTED, ACTED_BROKEN, 1)
p.write_text(t)
print("negative control applied: the cursor does not advance AND schedulable "
      "ignores CB_F_ACTED, so one combatant takes a second turn in a round")
