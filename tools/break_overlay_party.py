"""Negative control 2: the overlay's writer corrupts persistent party state.

The battle-side writer's second chunk is re-based from `bov_base + 256` onto
`pty_id`, so 32 bytes of the 81-byte persistent party block take the poison
pattern instead of the overlay's upper 32 bytes.

WHAT MUST FAIL: the party-integrity checks -- all 81 bytes compared across a
battle.

WHAT MUST STILL PASS, and this is what makes the control discriminating: the
battle interface. Navigation, targeting, composition and the return all work;
the party's numbers are simply wrong afterwards. A test that only looked at the
scene would never see it, which is why §11B asks for all 81 bytes by name
rather than a spot check.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/overlay_probe.s")
t = p.read_text()

n = t.count("bov_base + 256, y")
assert n == 4, f"expected four chunk-B references, found {n}"
t = t.replace("bov_base + 256, y", "pty_id, y")

p.write_text(t)
print("negative control applied: the writer's second chunk lands on pty_id, "
      "so 32 bytes of persistent party state are overwritten")
