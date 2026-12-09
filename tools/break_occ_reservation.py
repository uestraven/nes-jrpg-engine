"""Negative control: the DESTINATION-reservation half of the query is removed.

Assignment 011's approval §8.

`tile_occupied` refuses a tile a mover has reserved -- its metatile plus its
facing's delta, held for the sixteen frames of the step. This removes that
test for entity slots, leaving only source occupancy.

THIS CHANGES EFFECTIVE BEHAVIOUR: two entities may then commit to the same
destination in the same frame, because neither sees the other's claim until
the step completes and the metatile moves. A position exchange also stops
being refused in one direction. `test_no_two_solid_movers_reserve_the_same_
destination` and `test_no_two_solid_entities_ever_share_a_metatile` fail.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/occupancy.s")
t = p.read_text()
a = """ent_dest:
        lda ent_step, x
        beq next
        inc tmp7"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """ent_dest:
        ; DELIBERATELY REMOVED: a mover's destination is no longer reserved,
        ; so two entities can claim one tile in the same frame.
        jmp next
        lda ent_step, x
        beq next
        inc tmp7"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: destination reservations are not checked")
