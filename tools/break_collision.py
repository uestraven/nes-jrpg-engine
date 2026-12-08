"""Negative control: compare the raw mt_flags byte instead of its class.

This is the exact defect that stopped every benchmark NPC from moving through
M1-D.0, 008-A and 008-B. Runs with the throwaway worktree as its working
directory; asserts its target exists before patching.
"""
import pathlib
p = pathlib.Path("src/world/entity.s")
t = p.read_text()
a = """        jsr player_terrain_at
        mt_collision                ; world.inc -- the shared contract, and
                                    ; the same instruction the player uses
        bne blocked"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        jsr player_terrain_at
        cmp #COLL_OPEN              ; DELIBERATELY WRONG: the raw byte, not
                                    ; its collision class
        bne blocked"""
t = t.replace(a, b, 1)
p.write_text(t)
print("negative control applied: can_step compares the raw flags byte")
