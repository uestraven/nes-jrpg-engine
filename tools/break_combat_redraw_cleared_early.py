"""Negative control 9: BT_F_REDRAW is cleared before the recomposition.

The accepted M2-D order, restored. `cb_initialize` tells a recomposition
from a battle ENTRY by that bit, so clearing it first makes EVERY
recomposition look like an entry -- the party is reinitialized from `pty_*`
mid-battle and the scene scalars are reset, including the round counter and
the RNG. The scene still looks right.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/battle_entry.s')
t = p.read_text()
a = '        jsr battle_compose\n        lda bt_flags\n        and #<~BT_F_REDRAW\n        sta bt_flags\nno_reload:'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda bt_flags\n        and #<~BT_F_REDRAW\n        sta bt_flags\n        jsr battle_compose\nno_reload:', 1)
p.write_text(t)
print("negative control applied: BT_F_REDRAW is cleared before battle_compose runs")
