"""Negative control 1: the combatant model is never established.

The one call site is removed, so every model byte keeps whatever
exploration left in the overlay -- attribute-streaming state, which is
perfectly capable of reading as a plausible combatant. This is the defect
the whole of 022-C exists to prevent.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/battle_entry.s')
t = p.read_text()
a = '        jsr battle_init_combat\n'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '', 1)
p.write_text(t)
print("negative control applied: the combatant model is never initialized")
