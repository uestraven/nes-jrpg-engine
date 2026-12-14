"""Negative control 7: a formation change does not raise the signal.

The selector changes `bt_sel` and asks for a recomposition, so the scene
recomposites correctly and every composition test passes -- while
`cb_initialize` reads the change as ENVIRONMENT-ONLY and preserves the
outgoing formation's combatants. The new enemies are the old ones.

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
a = '        lda bt_flags\n        ora #BT_F_NEWFORM\n        sta bt_flags\n\nask_reload:'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, 'ask_reload:', 1)
p.write_text(t)
print("negative control applied: bt_next_form no longer raises BT_F_NEWFORM")
