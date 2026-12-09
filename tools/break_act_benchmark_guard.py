"""Negative control: the benchmark-population guard is removed.

Assignment 012 §4 -- "When a synthetic benchmark population replaces the
authored population, suppress authored-reference dispatch. Verify that no
fixture slot index can accidentally resolve an unrelated map-authored NPC
record."

A synthetic entity stores its SLOT INDEX in `ent_def` (entity.s), so without
this guard a fixture in slot 3 resolves authored record 3 of whatever map is
loaded -- an unrelated NPC, with an unrelated reference.

THIS CHANGES EFFECTIVE BEHAVIOUR: `test_a_benchmark_population_dispatches_
nothing` switches to a synthetic population and presses A in all four
directions; it goes from 0 publications to some.

NOTE WHAT SURVIVES: interact_pick still bounds ent_def against
map_npc_count, so only fixture slots BELOW the authored count resolve. That
second, independent check is why this control weakens the guard rather than
removing the protection outright -- which is the point of having two.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda ent_state
        bne done"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: a synthetic benchmark population is no
        ; longer suppressed, so a fixture's slot index is read as an
        ; authored identity.
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the benchmark population guard is gone")
