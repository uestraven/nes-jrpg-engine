"""Negative control 3: Candidate B dispatches EVERY playback frame to bank 5.

This is the hang the first draft of Candidate B actually had: in M2-D the
non-interactive phase is entirely presentation work, so handing every frame of
it to bank 5 removes the only thing that advances `bt_timer`. Measured on that
draft: the timer froze at 31 and the phase never left ANIM.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = '        lda cp_resolve\n        beq present_b\n        dec cp_resolve'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda bt_phase\n        cmp #BT_PHASE_ANIM\n        bne present_b', 1)
p.write_text(t)
print("negative control applied: Candidate B now spends the WHOLE playback phase in bank 5")
