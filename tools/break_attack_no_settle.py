#!/usr/bin/env python3
"""NEGATIVE CONTROL: remove ATTACK's settle, keeping the predicate.

negative control applied to src/world/battle.s: the ATTACK path no longer settles

The two halves of BPI-001-A's fix are separable and this control proves the
second is load bearing on its own. `bt_target_ok` and `bt_target_step` keep
the corrected predicate -- so moving the pointer still skips a corpse -- but
the ATTACK command enters target selection without settling, as it did
before. The pointer therefore STARTS on a defeated enemy whenever enemy 0 is
the one that died, and the player must press a direction before A will do
anything.

What must FAIL: the regression suites, for the same reason as the other
control. What must still PASS: directional navigation, because the predicate
is intact -- which is what makes this control a statement about the settle
specifically rather than about the predicate.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
OLD = """        jsr bt_target_settle
        lda #BT_PHASE_TARGET
        sta bt_phase"""
NEW = """        lda #BT_PHASE_TARGET
        sta bt_phase"""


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
    print("negative control applied to src/world/battle.s: the ATTACK path "
          "no longer settles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
