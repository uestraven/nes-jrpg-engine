"""Negative control 5: Candidate A does not latch input on a compute frame.

Without the latch, an edge made on a frame the presentation does not run is
gone before `bt_input` could read it: `input_poll` rewrites `pad1_new` every
frame. This is the defect the latch exists to prevent, and it is invisible to
any test that only presses on presentation frames.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/combat_probe.s")
t = p.read_text()
a = '        jsr cp_latch_input\n        jmp cp_tick'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        jmp cp_tick', 1)
p.write_text(t)
print("negative control applied: Candidate A no longer captures edges on a compute frame")
