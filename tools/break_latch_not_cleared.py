"""Negative control 6: the input latch is never cleared, so an edge is consumed repeatedly.

`bt_update` folds `cp_latch` into `pad1_new` and clears it. Without the
clear the same edge is re-applied on every later presentation frame, so one tap
walks the cursor continuously -- a DUPLICATE consumption rather than a lost
one, which is why the oracle counts both.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
a = '        sta pad1_new\n        lda #0\n        sta cp_latch'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        sta pad1_new', 1)
p.write_text(t)
print("negative control applied: the latch is folded in every frame and never cleared")
