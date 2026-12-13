"""Negative control 4: the enemy slots are never established.

The mirror of control 3. The party is right and the enemies are whatever
was there, which at a formation replacement is the PREVIOUS formation.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        jmp init_enemies\n.endproc\n\n; ------'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        rts\n.endproc\n\n; ------', 1)
p.write_text(t)
print("negative control applied: init_enemies is never called from the entry path")
