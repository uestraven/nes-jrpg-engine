"""Negative control 2: the scene scalars are never established.

The per-slot arrays are still written, so every per-combatant test passes
and only the turn order, the action singletons, the guards, the RNG and the
presentation group are left holding exploration data. A test suite that
checked only the combatants would not notice.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        jsr init_scalars\n'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '', 1)
p.write_text(t)
print("negative control applied: init_scalars is never called")
