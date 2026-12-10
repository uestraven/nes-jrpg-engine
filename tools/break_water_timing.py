"""Negative control: the bank change is mistimed.

Assignment 014 §9 -- "negative controls for ... mistimed bank changes".

`water_tick` is called immediately AFTER `wait_frame`, which returns inside
vertical blank -- measured, with hundreds of cycles to spare. This moves the
call to immediately BEFORE `wait_frame`, which is one line earlier in the
source and a whole frame earlier in time: that position is the END of the
previous iteration's work, in the middle of the visible frame.

THIS IS NOT A HYPOTHETICAL. The first implementation had the call there, and
measurement found the bank-data write landing at frame cycle 3,700 to 19,200 --
squarely in the visible region. Reading the code did not catch it.

WHAT MUST FAIL: `tools/measure_water.py`'s vblank check, which reports every
write that lands outside the window. The Mesen water qualification's
off-cadence rendered-change check can also fail, because a pattern change part
way down the screen makes the frame differ from both its neighbours.

WHAT MUST STILL PASS: the cost measurements and the pattern-memory checks --
the bytes are right, only the moment is wrong. A control that broke the values
too would not isolate timing.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()
a = "        jsr water_tick\n"
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, "", 1)
b = "        jsr wait_frame\n"
assert t.count(b) == 1, f"wait_frame call not found exactly once ({t.count(b)})"
# DELIBERATELY WRONG: before the wait, so the write lands mid-visible-frame.
t = t.replace(b, "        jsr water_tick\n" + b, 1)
p.write_text(t)
print("negative control applied: the bank change happens before wait_frame, "
      "mid-visible-frame")
