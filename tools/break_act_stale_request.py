"""Negative control: STALE REQUESTS -- the flag is never consumed.

Assignment 012-A §10 -- the tests must detect "stale requests", and §4: "The
request must expire after that resolution attempt, regardless of its
outcome" and "Do not extend the request across multiple movement steps."

Removing the consumption leaves `act_pending` set for ever, so one press
dispatches on every subsequent standing frame -- including the completion
frame of every later step.

THIS CHANGES EFFECTIVE BEHAVIOUR:
`test_several_presses_in_one_step_coalesce_into_one_dispatch` counts
dispatches and sees many; `test_a_buffered_request_with_no_target...` finds
the flag still set; and the held-button test's exactly-once guarantee breaks.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda #0
        sta act_pending

        ; ---- the target tile, and the terrain contract ----"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the request is never consumed, so it
        ; fires again on every later standing frame.

        ; ---- the target tile, and the terrain contract ----"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: requests never expire")
