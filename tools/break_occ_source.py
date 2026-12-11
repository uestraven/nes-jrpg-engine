"""Negative control: the SOURCE-occupancy half of the query is removed.

Assignment 011's approval §8 -- "Include negative controls for source
occupancy, destination reservation, solidity and self-exclusion."

`tile_occupied` refuses a tile an entity is STANDING on. This removes that
test for every entity slot, leaving only the destination-reservation test.
A stationary solid NPC therefore stops obstructing anything, because a
stationary entity has no step in progress and so reserves nothing.

THIS CHANGES EFFECTIVE BEHAVIOUR: the player walks straight through every
still and anim NPC, so `test_the_player_cannot_enter_a_solid_npcs_tile` and
`test_no_two_solid_entities_ever_share_a_metatile` both fail.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/occupancy.s")
t = p.read_text()
a = """        lda ent_mt_x, x
        cmp tmp4
        bne ent_dest
        lda ent_mt_y, x
        cmp tmp5
        beq refuse_src
ent_dest:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: an entity standing on the tile no longer
        ; claims it. Only a destination reservation does, so nothing that is
        ; not mid-step obstructs at all.
ent_dest:"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: source occupancy is no longer checked")
