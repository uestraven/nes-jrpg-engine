"""Negative control 2 of 3: the wrong field of the record is copied.

§9.2 -- "Incorrect behaviour byte copied from the definition record". Reads
ENT_DEF_MT_X instead of ENT_DEF_BEH, so the cached "classification" is the
record's signed spawn offset.

THIS CHANGES EFFECTIVE BEHAVIOUR. The offsets are values like $F2 and $0A,
which are neither STILL, ANIM, PACE_H nor PACE_V, so `behaviour` falls through
to `done` and `anim_advance` takes the POSE_STAND path: a population that
should pace stands frozen in the standing pose. It is a different wrong answer
from control 1 -- that one produced STILL, this one produces values outside
the enumeration entirely, which is the case a `cmp`-chain handles by accident
rather than by design.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/entity.s")
t = p.read_text()
a = """        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ldy #ENT_DEF_MT_X           ; DELIBERATELY WRONG FIELD
        lda (ptr), y
        sta ent_beh, x
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: ent_beh is copied from ENT_DEF_MT_X")
