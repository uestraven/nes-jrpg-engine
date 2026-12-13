"""Negative control 3: the party slots are never established.

The enemy slots are still correct, so the battle composes and plays; the
party half of the model holds attribute data.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        jsr init_party\n'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '', 1)
p.write_text(t)
print("negative control applied: init_party is never called")
