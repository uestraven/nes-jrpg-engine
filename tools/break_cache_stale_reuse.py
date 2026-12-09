"""Negative control 3 of 3: the cache goes stale on slot reuse.

§9.3 -- "Stale classification after entity-slot reuse or population change".
Initializes the cache only for slot 0, so a slot reused by a later population
keeps the previous population's classification.

THIS IS THE DEFECT THE DESIGN IS MOST EXPOSED TO, because the cache has one
initialization point and NO invalidation point: if initialization is ever
incomplete, the wrong value is permanent and nothing in the rendered output
says so.

THE CHOSEN TRANSITION MATTERS. State 8 -> state 9 changes the classification
of SEVEN of its EIGHT slots, so a stale cache is wrong in seven of them and
the one it gets right (slot 2, ANIM in both) is not enough to hide it. Going
the other way, state 9 -> state 8, a stale cache leaves entities pacing in a
population that should be entirely stationary -- an observable movement
consequence, which §9 asks for in addition to the direct cache-versus-ROM
disagreement.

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
b = """        ; DELIBERATELY INCOMPLETE: only slot 0 is initialized, so every
        ; other slot keeps the previous population's classification.
        cpx #0
        bne :+
        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x
:
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: only slot 0's cache is initialized")
