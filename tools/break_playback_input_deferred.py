"""Negative control 7: input made during playback is deferred instead of rejected.

Input during non-interactive playback is INTENTIONALLY rejected. This holds
the latched edge until the menu returns, so a press made during an animation
fires afterwards -- which looks like responsiveness and is actually an action
the player did not ask for at that moment. 022-B §7 requires intentional
rejection be distinguished from incorrect deferral, and this is the control for
the second.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
a = '        lda cp_latch\n        beq :+\n        ora pad1_new'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda bt_phase\n        cmp #BT_PHASE_MENU\n        bne :+\n        lda cp_latch\n        beq :+\n        ora pad1_new', 1)
p.write_text(t)
print("negative control applied: a latched edge now survives playback and fires on the menu's return")
