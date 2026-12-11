"""Negative control: ENT_F_SOLID is ignored, so every entity obstructs.

Assignment 011's approval §8, and §2's symmetric non-solid contract: a
non-solid NPC must obstruct no entity and be obstructed by none.

`tile_occupied` requires BOTH ENT_F_ACTIVE and ENT_F_SOLID before an entity
claims a tile. This drops the solidity half, so an active non-solid NPC
obstructs exactly like a solid one -- solidity inferred from being present
rather than read from the flag, which §5 of the assignment forbids.

THIS CHANGES EFFECTIVE BEHAVIOUR: the village's one non-solid NPC starts
blocking the player, so `test_a_non_solid_npc_obstructs_nothing` fails. Note
that it does NOT change anything about the solid population, which is the
point of a control that isolates one rule.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/occupancy.s")
t = p.read_text()
a = """        lda ent_flags, x
        and #(ENT_F_ACTIVE | ENT_F_SOLID)
        cmp #(ENT_F_ACTIVE | ENT_F_SOLID)
        bne next                    ; inactive or non-solid: claims nothing"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY WEAKENED: ENT_F_SOLID is ignored, so every ACTIVE
        ; entity obstructs whether or not it was authored solid.
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: solidity is ignored; all entities obstruct")
