"""Scheduler control S8 / NC25: the invalid-index guard is removed.

022-E.1 §4 requires a discriminating control that removes the guard and
reproduces invalid actor publication or out-of-range access. This restores the
pre-guard test -- `cmp #CB_EMPTY / beq round_done` -- which recognises the
sentinel and nothing else, so `$08`-`$FE` falls straight through to `tax`.

What then happens is not a wrong answer. The entry subscripts `cb_flags, x`
beyond the eight-byte array, reads whatever is there, and if that byte happens
to look eligible the index is published as `act_actor` -- measured at `$FE` --
which the party and enemy tables then index in turn.

**The substitution is size- and cycle-neutral in both directions**, so this
control changes behaviour only, never layout.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """        lda cb_order, y
        cmp #CB_MAX
        bcs round_done
        tax"""
assert t.count(a) == 1, f"guard not found exactly once ({t.count(a)})"
t = t.replace(a, """        lda cb_order, y
        cmp #CB_EMPTY
        beq round_done
        tax""", 1)
p.write_text(t)
print("scheduler control applied: the order entry is tested against the "
      "sentinel only, so $08-$FE reaches the combatant arrays")
