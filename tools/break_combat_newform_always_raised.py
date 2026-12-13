"""Negative control 8: an environment change raises the signal too.

The mirror of control 7, and the case the interim review §1 names
explicitly: an environment change must PRESERVE every combatant gameplay
field. With the signal raised by both selectors the two become
indistinguishable and SELECT wipes the battle.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/battle.s')
t = p.read_text()
a = '        jsr bt_next_env\n        jmp ask_reload'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        jsr bt_next_env\n        lda bt_flags\n        ora #BT_F_NEWFORM\n        sta bt_flags\n        jmp ask_reload', 1)
p.write_text(t)
print("negative control applied: bt_next_env raises BT_F_NEWFORM as well")
