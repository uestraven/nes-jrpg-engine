"""Negative control 6: the Resonance mark is "cleared" to zero.

**THIS IS 020-E.2's DEFECT, REPRODUCED IN THE NEW MODEL.** `bt_mark` was
cleared to 0, which is ENEMY 0 rather than none, and the icon appeared over
an unrelated creature. Every mark byte now reads as a live mark on the
first enemy. A test that asserted "the mark is cleared" without naming the
sentinel would pass.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        lda #CB_NO_MARK\n        sta cb_mark, x'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda #0\n        sta cb_mark, x', 1)
p.write_text(t)
print("negative control applied: cb_mark is cleared to 0, which names enemy 0")
