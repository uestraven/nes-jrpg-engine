"""NC32 -- RESTORE THE RETIRED MANUAL ACTOR CYCLE.

022-E.2-R B1's control. P06 makes the scheduler the exclusive
active-combatant authority, and `bt_input`'s LEFT/RIGHT arm is retired in
place: `jmp bt_names_dirty` stands ahead of the inherited
`jsr bt_next_actor`, which is retained unreferenced because deleting
inherited presentation code is not authorized.

This removes the `jmp`, so the press reaches `bt_next_actor` again and a
second actor-selection authority exists. **A player could then move the
acting member away from the combatant whose turn the scheduler published.**

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        jmp bt_names_dirty
        jsr bt_next_actor"""
BROKEN = """        ; NC32: the retirement removed -- the manual cycle is live again.
        jsr bt_next_actor"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the retired actor-cycle arm was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: the manual actor cycle reaches "
      "bt_next_actor again, so a press can alter scheduled ownership")
