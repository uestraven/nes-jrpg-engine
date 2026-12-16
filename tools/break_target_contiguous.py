#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore the "enemies are contiguous" assumption.

negative control applied to src/world/battle.s: enemy targets treated as always eligible

BPI-001-A's correction rests on one predicate, `bt_target_ok`, treating a
DEFEATED enemy as a hole. This puts back what it replaced: the enemy arm
reports every slot eligible, exactly as `bt_target_settle` and
`bt_target_step` behaved before 023-D made the resolver production.

What must FAIL: the regression suites that stalled on it -- the target
pointer rests on a defeated enemy, confirmation is silently refused, and the
round cannot advance.

What must still PASS: everything about composition, artwork, palettes and
geometry. The defect is reachable only once an enemy has actually been
killed, so a scene that never resolves an action is unaffected -- which is
precisely why it survived until the resolver was adopted.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh, which
invokes it with no arguments and the worktree as its working directory.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
OLD = """        lda cb_flags + CB_ENEMY_BASE, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        eor #(CB_F_LIVE | CB_F_ALIVE)
        beq yes                     ; both bits were set
        clc
        rts
"""
NEW = """        jmp yes                     ; CONTROL: every enemy slot is eligible
"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(OLD) != 1:
        print(f"FATAL: {TARGET} contains {text.count(OLD)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(OLD, NEW))
    print("negative control applied to src/world/battle.s: enemy targets "
          "treated as always eligible")
    return 0


if __name__ == "__main__":
    sys.exit(main())
