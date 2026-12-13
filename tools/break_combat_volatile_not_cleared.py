"""Negative control 5: the per-round fields are left as they were.

Statuses, marks, initiative and the limit gauge survive, which is exactly
the state a later milestone will put there and exactly what a formation
replacement must clear. M2-F.1 has no mechanic that writes them, so only
an INJECTED value can catch this -- which is why the tests inject.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '.proc clear_volatile\n        lda #0\n'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '.proc clear_volatile\n        rts\n        lda #0\n', 1)
p.write_text(t)
print("negative control applied: clear_volatile does nothing")
