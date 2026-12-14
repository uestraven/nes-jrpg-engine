"""NC16 -- FORMATION REPLACEMENT RETAINS OBSOLETE SCHEDULING STATE.

022-E.3 §4 B1. A formation replacement must invalidate the obsolete initiative
order, the actor publication, the completion claim and every ACTED bit, and
establish a fresh round -- otherwise the incoming combatants inherit the
outgoing formation's schedule.

This makes `cb_recompose` take the environment-only path for a formation
replacement as well, so nothing is invalidated: the order, the stage, the
cursor, `act_actor`, `anm_subject` and the ACTED bits all survive into the new
formation.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        and #BT_F_NEWFORM
        beq env_only            ; set without NEWFORM: environment only"""
BROKEN = """        and #BT_F_NEWFORM
        jmp env_only            ; NC16: a formation change invalidates nothing"""

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the recomposition branch was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: a formation replacement invalidates no "
      "obsolete scheduling state")
