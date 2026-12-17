#!/usr/bin/env python3
"""NEGATIVE CONTROL: let the AI select a knocked-out party member.

024 §10 requires discriminating illegal target selection, and a KO'd member is
the case §5.3 names explicitly -- "living and knocked-out state". This drops
the ALIVE half of `ai_target`'s eligibility test, so an incapacitated member
can be chosen.

**IT ALSO BREAKS THE COUNT/WALK AGREEMENT IF ONLY ONE SIDE IS PATCHED**, which
is why both scans change together: the count would find more eligible slots
than the walk could reach, and the walk would fall through to `none` and hold
every turn -- a different defect discriminating different tests.

What must FAIL: the assertion that every enemy target is a LIVING member, and
PC11's traversal check once a member is down.

What must still PASS: the player's targeting, and the KO presentation itself,
which is `bt_pose_rest`'s and is untouched.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
OLD = """count:
        lda cb_flags, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #(CB_F_LIVE | CB_F_ALIVE)
        bne count_next"""
NEW = """count:
        lda cb_flags, x
        and #CB_F_LIVE          ; CONTROL: ALIVE is no longer required
        cmp #CB_F_LIVE
        bne count_next"""
OLD2 = """walk:
        lda cb_flags, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #(CB_F_LIVE | CB_F_ALIVE)
        bne walk_next"""
NEW2 = """walk:
        lda cb_flags, x
        and #CB_F_LIVE          ; CONTROL: and the walk agrees with it
        cmp #CB_F_LIVE
        bne walk_next"""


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
          "target a knocked-out member")
    return 0


if __name__ == "__main__":
    sys.exit(main())
