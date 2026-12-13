"""Negative control 10: THE REJECTED DESIGN, reintroduced.

**THIS IS THE DESIGN THE 022-C INTERIM REVIEW §1 REJECTED**, and it is the
sharpest control here. An enemy slot whose `cb_id` already equals the
incoming definition id is left alone, on the reasoning that the same
creature in the same slot needs no work. Two instances may share a
definition AND a slot and differ in every mutable field, so the outgoing
instance's depleted HP, expired mark and applied statuses are carried
forward under the incoming one's identity: the player sees a fresh
formation that is in fact the wounded previous one.

Every composition test, every tile-index oracle and every rendered frame is
unaffected.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        cpy #CB_EMPTY\n        beq empty\n\n        ; ---- a live instance ----\n        tya\n        sta cb_id, x'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        cpy #CB_EMPTY\n        beq empty\n        tya\n        cmp cb_id, x\n        bne :+\n        jmp next                    ; same definition, same slot: skip it\n:\n        ; ---- a live instance ----\n        tya\n        sta cb_id, x', 1)
p.write_text(t)
print("negative control applied: an enemy slot whose definition id is unchanged is not reinitialized")
