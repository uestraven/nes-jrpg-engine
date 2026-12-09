"""Negative control: the published result survives a scene load.

Assignment 012 §6 and §10 -- "Clear the result context during initialization,
scene loading and population replacement", and an interaction must not
dispatch against the previous map's identity or reference.

`load_scene` calls `interact_clear`. Removing that call leaves the previous
map's authored identity and reference published, together with the previous
map's id -- which is exactly the confusion `act_map` exists to make
detectable.

THIS CHANGES EFFECTIVE BEHAVIOUR: `test_a_dispatch_does_not_survive_a_scene_
change` interacts, selects another map, and requires every byte cleared; the
identity and reference stay behind.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()
a = """        ; counting a bit that is no longer set.
        jsr interact_clear"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; counting a bit that is no longer set.
        ; DELIBERATELY REMOVED: the previous map's result survives the load."""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the dispatch context survives a scene load")
