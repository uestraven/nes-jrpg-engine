"""Negative control: PREMATURE DISPATCH -- the attempt runs mid-step.

Assignment 012-A §10 -- the tests must detect "premature dispatch".

The standing gate is what makes a buffered request wait for the
movement-completion boundary. Without it the attempt runs on the frame the
press was made, resolving against the SOURCE tile and the facing of a step
still in flight -- which §4 forbids: "Do not resolve against the source tile
or a speculative destination before movement completes."

THIS CHANGES EFFECTIVE BEHAVIOUR:
`test_resolution_uses_the_committed_arrival_metatile` lines the player up two
tiles from the NPC, so the source tile's forward neighbour is EMPTY -- a
premature resolution finds nothing and the test fails. The no-target buffered
test also changes shape.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda player_step
        bne done                    ; mid-step: the request waits"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the attempt no longer waits for the
        ; movement-completion boundary, so it resolves against the source
        ; tile of a step still in flight."""
p.write_text(t.replace(a, b, 1))
print("negative control applied: dispatch is no longer deferred to arrival")
