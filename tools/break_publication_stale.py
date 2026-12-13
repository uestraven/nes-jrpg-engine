"""Negative control 8: the resolve window extends into the interactive phases.

Candidate B's window is armed on the edge into playback. Arming it on every
phase change makes the presentation skip frames while the player is choosing,
so OAM holds a stale sprite buffer and the nametable a stale cursor. The
nametable and OAM equality oracle is what sees it; a logical state check does
not, because `bt_cmd` is still right.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = '        cmp #BT_PHASE_ANIM\n        bne same_phase\n        lda #CP_RESOLVE_FRAMES'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda #CP_RESOLVE_FRAMES', 1)
p.write_text(t)
print("negative control applied: the resolve window now arms on EVERY phase change, including interactive ones")
