#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore the held attack pose.

negative control applied to src/world/battle.s: the action sequencer removed

BPI-001-C §5 replaced the static pose displacement with a state-driven
sequence. This removes the sequencer, so the pose set at confirmation is held
across the whole advance and return -- exactly the CH002-L02 behaviour the
commission was raised to fix.

What must FAIL: the sequence assertions -- the action pose must cover part of
the animation and WALK must appear. What must still PASS: the displacement
triangle, DEFEND's formation hold, the resolution, the damage and the turn
consumption, because this touches only which pose is displayed.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
# Anchored on the trailing comment, which is what distinguishes this
# DEFEND test from the one in the displacement code a few lines below it.
ANCHOR = ("        lda bt_cmd\n"
          "        cmp #BT_CMD_DEFEND\n"
          "        beq pose_done               ; the guard is held; it is "
          "not a move\n")


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(ANCHOR) != 1:
        print(f"FATAL: {TARGET} contains {text.count(ANCHOR)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    # Jump straight past the whole sequencer to the displacement code.
    path.write_text(text.replace(ANCHOR, "        jmp pose_done\n", 1))
    print("negative control applied to src/world/battle.s: the action "
          "sequencer removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
