"""Negative control 9: the resolve window re-arms every playback frame.

Re-arming inside playback rather than on its edge makes the window never
expire, so playback advances only on the frames the countdown happens to let
through -- the animation's duration becomes a function of the dispatcher rather
than of `bt_timer`. 022-B §8 requires animation durations have a defined time
base; this removes it.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = '        lda bt_phase\n        cmp cp_prev_phase\n        beq same_phase\n        sta cp_prev_phase'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda bt_phase', 1)
p.write_text(t)
print("negative control applied: the window re-arms on every playback frame instead of on the edge into it")
