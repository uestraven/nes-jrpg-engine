"""Negative control 11: the formation signal is never consumed.

A latch nothing clears. The first formation change is handled correctly;
every LATER recomposition, including an environment change, then reads the
stale bit and reinitializes the enemies -- which is the one case that must
preserve them.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '.proc consume_newform\n        lda bt_flags\n'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '.proc consume_newform\n        rts\n        lda bt_flags\n', 1)
p.write_text(t)
print("negative control applied: BT_F_NEWFORM is never cleared")
