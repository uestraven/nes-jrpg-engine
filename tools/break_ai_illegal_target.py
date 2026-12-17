#!/usr/bin/env python3
"""NEGATIVE CONTROL: let the AI target its own side.

024 §10 requires a control that discriminates illegal target selection.
`ai_target` scans `0 .. PTY_MAX-1`, so an enemy can only ever name a party
slot; this widens the scan to CB_MAX, letting an enemy select another enemy.

**THE RESOLVER WOULD REFUSE IT, AND THAT IS THE POINT.** `k_attack` compares
the actor's `CB_F_ENEMY` bit against the target's and rejects a same-side
pair, so the defect produces a REFUSED action rather than friendly fire -- an
enemy turn that commits nothing, applies nothing and still consumes its
turn, which is the deterministic no-effect turn 024-C1 exists to remove.
A test that only checked "party HP did not rise" would pass on it.

What must FAIL: the assertions that every published enemy target is a party
slot and that an enemy action applies damage.

What must still PASS: the player's own targeting, which uses `bt_target_ok`
and is untouched, and combatant initialization.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"

#: The two bounds in `ai_target`'s scans. Both must move, or the count and
#: the walk disagree and the walk falls through to `none` -- which would hold
#: every enemy turn instead of mis-targeting one, a different defect that
#: would discriminate different tests.
OLD = """count_next:
        inx
        cpx #PTY_MAX
        bcc count"""
NEW = """count_next:
        inx
        cpx #CB_MAX             ; CONTROL: the enemy side is eligible too
        bcc count"""

OLD2 = """walk_next:
        inx
        cpx #PTY_MAX
        bcc walk"""
NEW2 = """walk_next:
        inx
        cpx #CB_MAX             ; CONTROL: and the walk follows it
        bcc walk"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    for name, anchor in (("the count", OLD), ("the walk", OLD2)):
        if text.count(anchor) != 1:
            print(f"FATAL: {TARGET} contains {text.count(anchor)} copies of "
                  f"{name}'s anchor, expected exactly 1; the control is stale",
                  file=sys.stderr)
            return 1
    text = text.replace(OLD, NEW, 1).replace(OLD2, NEW2, 1)
    path.write_text(text)
    print("negative control applied to src/world/combat_sched.s: the AI may "
          "target its own side")
    return 0


if __name__ == "__main__":
    sys.exit(main())
