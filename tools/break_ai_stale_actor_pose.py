#!/usr/bin/env python3
"""NEGATIVE CONTROL: animate the stale party actor during an enemy turn.

024 §10 requires discriminating damage reactions on misses and stale hurt
retriggering; this is the adjacent defect 024-C1 found by measurement, and it
is the one a pose test is most likely to miss. `cb_sync_actor` deliberately
leaves `bt_actor` naming the last PARTY actor during an enemy turn, so the
sequencer's guard must test `act_actor` -- the combatant actually being
resolved for. This restores the index-only test.

**THE INDEX IS STILL IN RANGE, WHICH IS WHY THE OLD GUARD PASSED.** `bt_actor`
is a valid party slot; it is simply the wrong combatant. The result is a party
member walking forward and sliding across the enemy's attack -- measured as
`walk idle_a idle_a idle_a` before the correction.

What must FAIL: the assertion that no party artwork moves during an enemy
action.

What must still PASS: the player's own action sequencing, DEFEND's formation
hold, the hurt reaction and the damage itself.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
ANCHOR = """        lda act_actor
        cmp #PTY_MAX
        bcs no_advance              ; an ENEMY is acting: no party artwork moves"""
REPLACEMENT = """        ; CONTROL: the actor test is gone, so the stale `bt_actor` animates
        ; the enemy's attack.
"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(ANCHOR) != 1:
        print(f"FATAL: {TARGET} contains {text.count(ANCHOR)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(ANCHOR, REPLACEMENT, 1))
    print("negative control applied to src/world/battle.s: the stale party "
          "actor animates an enemy turn")
    return 0


if __name__ == "__main__":
    sys.exit(main())
