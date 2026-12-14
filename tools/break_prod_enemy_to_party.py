"""NC14 -- AN ENEMY INDEX REACHES THE PARTY PRESENTATION PATH.

022-E.3 §4 B1. `bt_actor` indexes `pty_id`, `bt_pose` and the name highlight,
all `PTY_MAX` entries long, so an enemy slot (4..7) written into it reads past
every one of them -- no fault, plausible values. `cb_sync_actor` branches to
`enemy` before the write for exactly that reason.

This removes the branch, so a published enemy actor is copied into `bt_actor`
and the inherited presentation indexes its four-entry arrays with it.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        cmp #CB_ENEMY_BASE
        bcs enemy"""
BROKEN = """        cmp #CB_ENEMY_BASE
        nop                     ; NC14: the enemy branch is gone
        nop"""

p = pathlib.Path("src/world/combat_adapt.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the enemy branch was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: an enemy actor is written into bt_actor and "
      "indexes the party presentation arrays")
