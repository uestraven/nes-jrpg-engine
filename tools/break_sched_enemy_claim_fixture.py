"""Scheduler control S4: the unclaimed-completion fixture takes any actor.

**THIS CONTROL BREAKS A TEST, NOT THE IMPLEMENTATION**, and that is the point.
The freshness check must reach an actor whose turn is genuinely unclaimed. The
first entry of the acting order is an ENEMY, and the scheduler self-claims an
enemy placeholder by design, so `anm_subject` already equals `act_actor` there
and 'no claim' is unreachable.

With this applied, the fixture samples whatever actor comes first and reports a
correct implementation as consuming an unclaimed turn -- the false FAILURE a
badly placed fixture produces, which is harder to notice than a false pass only
because somebody then goes looking for a bug that is not there.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_drive.py')
t = p.read_text()
a = """                if s.u8(ACT_ACTOR) < 4:
                    return s.u8(ACT_ACTOR)
                s.bus.mem[CB_TURN] = 0x30 | s.cursor   # release the enemy
                continue"""
assert t.count(a) == 1, f"party-actor filter not found exactly once ({t.count(a)})"
t = t.replace(a, """                return s.u8(ACT_ACTOR)""", 1)
# The assertion that the actor starts unclaimed would catch it first and
# report an AssertionError rather than the finding, so it goes too.
b = '    assert s.u8(ANM_SUBJECT) == EMPTY, "a party actor must start unclaimed"\n'
assert t.count(b) == 1, "unclaimed precondition not found exactly once"
t = t.replace(b, "", 1)
p.write_text(t)
print("scheduler control applied: the unclaimed-completion fixture accepts an "
      "enemy actor, which the scheduler self-claims")
