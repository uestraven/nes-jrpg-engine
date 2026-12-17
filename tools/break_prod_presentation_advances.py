"""NC20 (second obligation) -- THE PRESENTATION ADVANCES THE SCHEDULER.

022-E.3 §4 B2 requires NC20's two obligations qualified separately, and
forbids using manual actor-cycle retirement as a substitute for either. This
control is for the SECOND: presentation processing may not independently
advance the scheduler.

`cb_sync_actor` reads `act_actor` and copies it into `bt_actor`. This makes it
write `act_actor` as well, so bank 4 -- the presentation -- is republishing
the active combatant on its own authority. Nothing visible changes, which is
the point: only an oracle that attributes the WRITE to a bank can see it.

**THE FIRST OBLIGATION HAS NO EQUIVALENT MUTATION, AND THAT IS STRUCTURAL.**
`xorshift32_c` lives in bank 5, so bank 4 cannot reach it without a far call --
which 022-B §4 forbids and `HostSchedulerDiscipline.test_neither_module_makes_
a_far_call` asserts is absent. A mutation that consumed RNG from the
presentation would have to introduce a prohibited nested far call first, and
that is a different objective's defect (NC19). P1 is therefore qualified
positively, with the structural argument recorded rather than a mutation.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

# **RETARGETED BY 024-E-R2**, which moved the interactive-phase test ahead of
# the actor edge in `cb_sync_actor` -- the old order wrote `bt_actor` and then
# cleared it again on every frame of every playback. The DEFECT is unchanged:
# the presentation republishes the active combatant on its own authority.
ANCHOR = """        cmp bt_actor
        beq allow               ; unchanged: no redraw needed
        sta bt_actor"""
BROKEN = """        cmp bt_actor
        beq allow               ; unchanged: no redraw needed
        sta bt_actor
        sta act_actor           ; NC20: bank 4 republishes the actor"""

p = pathlib.Path("src/world/combat_adapt.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the actor sync was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: the presentation writes act_actor, "
      "advancing the scheduler on its own authority")
