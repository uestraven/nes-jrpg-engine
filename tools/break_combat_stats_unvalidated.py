"""Negative control 14: the compiler accepts an enemy with no statistics.

The §10 validation is removed, so an enemy with artwork and no combat
object builds -- and `cb_initialize` copies whatever `bt_edef_*` happens to
hold. The ROM composites, renders and plays perfectly. Combat does not
exist yet, so nothing would reveal it for two milestones.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('tools/gen_world_assets.py')
t = p.read_text()
a = '        cmb = e.get("combat")\n        if not isinstance(cmb, dict):'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        cmb = e.get("combat") or {f: 1 for f in BT_ENEMY_STATS}\n        cmb.setdefault("ai", "passive")\n        if False:', 1)
p.write_text(t)
print("negative control applied: the asset compiler no longer validates enemy combat definitions")
