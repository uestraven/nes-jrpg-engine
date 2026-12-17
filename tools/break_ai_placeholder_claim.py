#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore the enemy placeholder claim.

024 §10 requires discriminating premature action retirement, and this is the
exact defect 024-C1 removed: `do_select` used to claim `anm_subject` for an
enemy actor, and `complete_turn` requires `act_actor == anm_subject`, so the
turn retired on the very next invocation with no action, no resolution and no
presentation.

**THE RESTORED DEFECT IS SILENT IN EVERY WAY THAT MATTERS TO A COUNTER.** The
scheduler still progresses, rounds still advance, no assertion about ordering
or at-most-once participation fails -- the enemies simply do nothing, which is
precisely the state the milestone was raised to replace and precisely what a
"rounds advanced" test cannot see.

What must FAIL: every authentic enemy-action assertion -- party HP changing,
hurt reaching the screen, an enemy committing an action at all.

What must still PASS: initiative ordering, at-most-once participation, the
player's own actions and the exhaustion hold.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
ANCHOR = """        lda cb_turn
        and #CB_CURSOR_MASK
        ora #ST_ACTIVE
        sta cb_turn"""
REPLACEMENT = """        ; CONTROL: the pre-M2-F.4 placeholder claim, restored. The
        ; scheduler claims its own witness for an enemy, so the turn retires
        ; with no action.
        cpx #CB_ENEMY_BASE
        bcc ctl_party
        stx anm_subject
ctl_party:
        lda cb_turn
        and #CB_CURSOR_MASK
        ora #ST_ACTIVE
        sta cb_turn"""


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
    print("negative control applied to src/world/combat_sched.s: the enemy "
          "placeholder claim is restored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
