"""Negative control 8: an environment change raises the signal too.

The mirror of control 7, and the case the interim review §1 names
explicitly: an environment change must PRESERVE every combatant gameplay
field. With the signal raised by both selectors the two become
indistinguishable and SELECT wipes the battle.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

# **REPOINTED BY 022-E.2-R §4.** The diagnostic transitions moved out of
# `bt_input`'s menu arm into `cb_diag_request` in `combat_adapt.s`, which is
# now the ONE definition of all three -- so this anchor stopped matching
# `battle.s` entirely. `HostPythonDriverControlAnchors` caught it in about a
# second, which is the whole reason that check applies every driver's patch to
# a copy of the sources inside the GATE rather than only in the sweep.
p = pathlib.Path('src/world/combat_adapt.s')
t = p.read_text()
a = '        jsr bt_next_env\n        jmp ask_reload'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        jsr bt_next_env\n        lda bt_flags\n        ora #BT_F_NEWFORM\n        sta bt_flags\n        jmp ask_reload', 1)
p.write_text(t)
print("negative control applied: bt_next_env raises BT_F_NEWFORM as well")
