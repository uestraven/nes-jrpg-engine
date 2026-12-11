"""Negative control: MISSING BUFFERING -- a request cannot survive a frame.

Assignment 012-A §10 -- the tests must "demonstrate the tests would detect
missing buffering".

`act_pending` is deliberately NOT cleared in interact_update's per-frame
block: it is the one thing that must survive from a press to its attempt.
This adds it to that block, so a request lives for exactly the frame it was
made on.

WHY THAT IS THE PRECISE CONTROL. Removing the `sta act_pending` that RECORDS
a request would break every dispatch, including the stationary one, and prove
nothing about buffering specifically. Clearing it each frame leaves the
stationary case working -- the press is recorded and consumed in the same
frame -- and removes only the ability to hold one across a step. That is
exactly the Executive's decision, undone.

THIS CHANGES EFFECTIVE BEHAVIOUR: every mid-step press is discarded, so
`test_a_press_early_midway_or_late_in_a_step_all_resolve`,
`test_resolution_uses_the_committed_arrival_metatile` and
`test_a_mid_step_press_is_buffered_and_resolves_on_arrival` all fail, while
the stationary tests keep passing.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda #0
        sta act_id
        sta act_map

        ; ==================================================================="""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        lda #0
        sta act_id
        sta act_map
        sta act_pending             ; DELIBERATELY ADDED: no request can
                                    ; survive the frame it was made on

        ; ==================================================================="""
p.write_text(t.replace(a, b, 1))
print("negative control applied: buffering removed, requests last one frame")
