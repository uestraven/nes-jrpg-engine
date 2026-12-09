"""Negative control: the asking entity is no longer excluded from the scan.

Assignment 011's approval §8, and §1's requirement that the query exclude its
caller.

`tile_occupied` skips the slot that asked, so an entity is not blocked by
itself. Removing that makes the test meaningless in a specific and
instructive way: an NPC's own SOURCE tile is never its destination, so the
source test does not catch it -- but the moment the NPC has a step in
progress it reserves its own destination, and any later re-query refuses.
More simply, a mover sees its own reservation.

THIS CHANGES EFFECTIVE BEHAVIOUR: NPC movement decisions start refusing
themselves, so `test_an_npc_step_into_the_player_is_refused_and_counted`
loses the movement it depends on and the movement-coverage assertions stop
seeing completed steps in every direction.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/occupancy.s")
t = p.read_text()
a = """        cpx tmp6
        beq next                    ; the asker never blocks itself"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the asking entity is no longer excluded,
        ; so an entity can be blocked by its own reservation.
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: self-exclusion removed")
