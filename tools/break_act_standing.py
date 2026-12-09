"""Negative control: the standing-player requirement is removed.

Assignment 012 §2 -- "Require player_step == 0 at the interaction decision
point. Drop mid-step A presses rather than buffering them."

Without it an interaction resolves from a tile the player is already leaving,
and `player_dir` may differ from the direction the step is travelling.

THIS CHANGES EFFECTIVE BEHAVIOUR: `test_a_press_during_a_step_is_dropped`
presses A while a step is in flight and counts publications; it goes from 0
to at least 1. `test_simultaneous_direction_and_a_suppresses_the_interaction`
fails for the same reason.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda player_step
        bne done"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: an interaction may now resolve mid-step,
        ; from a tile the player is already leaving.
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: mid-step presses are no longer dropped")
