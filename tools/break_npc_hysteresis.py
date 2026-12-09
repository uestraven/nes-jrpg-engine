"""Negative control: activation and retention share one boundary.

Assignment 010 §8 -- "establish appropriate activation and retention
boundaries to prevent repeated slot churn near the boundary."

Makes the retention margin equal the activation margin, so there is no
hysteresis. A camera resting on the boundary then deactivates an NPC and
re-activates it on alternate frames: the NPC's position, pose and behaviour
timer are discarded and re-read from its definition each time, which looks
like a visibly stuttering NPC and multiplies the activation cost.

THIS CHANGES EFFECTIVE BEHAVIOUR: the churn is observable as activation and
deactivation counts far above the number of NPCs the walk passes, and
`src/world/world.inc` carries a build-time assertion that the two margins
differ -- so this control also proves that assertion fires.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/world.inc")
t = p.read_text()
a = "NPC_RETAIN_MARGIN   = 4         ; never deactivate while it is still visible"
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = ("NPC_RETAIN_MARGIN   = NPC_ACTIVATE_MARGIN  ; DELIBERATELY WRONG: no "
     "hysteresis")
p.write_text(t.replace(a, b, 1))
print("negative control applied: retention margin equals activation margin")
