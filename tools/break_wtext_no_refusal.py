"""Negative control: a queue refusal is swallowed instead of reported.

ASSIGNMENT 018 §8, second control, and it targets §4's requirement directly:
"Do not silently truncate or discard required text updates."

`wtext_emit` calls `stream_queue_bytes`, which refuses a command WHOLE when it
would carry the frame past `Q_BUDGET_WORLD`, and returns the refusal in the
carry. This discards that carry and returns success -- which is precisely
what `src/runtime/text.s` does, and one of the three reasons it could not be
reused.

WHAT MUST FAIL: `EmulatedProductionTextQueuePressure`, which fills the queue
until the budget refuses a text update and asserts the refusal is BOTH
returned to the caller and counted. With the carry discarded the caller is
told the text was drawn and `wtext_refused` stays zero -- the text is simply
missing from the screen.

WHAT MUST STILL PASS:

  * every ordinary rendering test. Under one update per frame the queue never
    comes close to 84, so nothing is refused and nothing changes. **That is
    the point**: this defect is invisible until the queue is under pressure,
    which is why a test has to create the pressure deliberately.
  * `EmulatedProductionTextLimits`, whose refusals are range checks and take
    a different path.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/wtext.s")
t = p.read_text()
a = """        jsr stream_queue_bytes
        bcs refused
        clc
        rts"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        jsr stream_queue_bytes
        ; DELIBERATELY REMOVED: the refusal check. The carry the budget gate
        ; returned is discarded and the caller is told the text was drawn.
        clc
        rts"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: wtext_emit discards the queue's refusal")
