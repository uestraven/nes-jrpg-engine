"""Negative control 8: the arrival and transition-suppression state is lost.

The battle-side writer's FIRST chunk is re-based from `bov_base` onto
`entry_valid`, so the 256-byte pass runs across the arrival record
(`entry_valid`, `entry_mt_x`, `entry_mt_y`, `entry_dir`), the transition
suppression (`trans_sup_*`), `trans_pending`, the fade state, the APU driver's
bytes, the far-call ABI, the text renderer's buffer and the whole party block.

WHY THE ARRIVAL RECORD IS THE RIGHT TARGET. M2-D's return costs ZERO RAM
precisely because `battle_restore` writes the live player position into the
EXISTING `entry_*` record and lets `load_scene` replay it. The 021-A assessment
recorded that an overlay which clobbered `entry_*` or `trans_sup_*` "breaks the
return itself", and this is that defect made real.

WHAT MUST FAIL: the return-position and preserved-field checks -- the player
comes back somewhere else, or the transition suppression is wrong and the
arrival tile re-triggers.

WHAT MUST STILL PASS: the battle scene's own interface tests. The battle is
fine; the return is not.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/overlay_probe.s")
t = p.read_text()

n = t.count("bov_base, y")
assert n == 4, f"expected four chunk-A references, found {n}"
t = t.replace("bov_base, y", "entry_valid, y")

p.write_text(t)
print("negative control applied: the writer's first chunk lands on "
      "entry_valid, destroying the arrival record the return depends on")
