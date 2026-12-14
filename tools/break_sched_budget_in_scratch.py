"""Scheduler control S1: the roll budget lives in `tmp2` again.

The defect as it was first written. `do_roll` counts its two-combatant
allowance down in `tmp2`, and `roll_one` calls the generator -- which owns
`tmp0`-`tmp3` and clobbers all four. The counter is reset on every sample, so
`bne next` never terminates on the budget and ONE invocation samples every
participant in the table.

**NOTHING FUNCTIONAL BREAKS.** The round still runs, the order is still
correct and every slot still acts exactly once; only the per-invocation bound
disappears, which is the figure the whole frame budget rests on.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = '        sta roll_left           ; combatants remaining this invocation'
b = '        dec roll_left\n'
assert t.count(a) == 1, f"budget store not found exactly once ({t.count(a)})"
assert t.count(b) == 1, f"budget decrement not found exactly once ({t.count(b)})"
t = t.replace(a, '        sta tmp2                ; combatants remaining this invocation', 1)
t = t.replace(b, '        dec tmp2\n', 1)
p.write_text(t)
print("scheduler control applied: the roll budget is back in tmp2, which the "
      "generator clobbers")
