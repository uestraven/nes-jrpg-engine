"""Negative control 1 of 3: the cache is never initialized.

§9.1 -- "Missing cache initialization". Removes the three instructions
ent_set_state adds, so every slot keeps whatever ent_init left: zero, which is
ENT_BEH_STILL. Every entity then stands still and nothing animates, whatever
its ROM record says.

THIS CHANGES EFFECTIVE BEHAVIOUR, which §9 requires: state 9's eight entities
are three PACE_H, three PACE_V and one ANIM, and none of them is STILL, so the
corrupted value differs from the correct one in every single slot.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/entity.s")
t = p.read_text()
a = """        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the cache is never initialized, so every
        ; slot keeps ent_init's zero -- ENT_BEH_STILL.
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: ent_beh is never initialized")
