#!/usr/bin/env python3
"""NEGATIVE CONTROL: let WEAK outrank KO.

negative control applied to src/world/battle.s: the KO test moved below WEAK

BPI-001-B §4 requires KO override idle, movement and weakened states. This
reorders `bt_pose_rest` so the weak threshold is tested first, which is the
obvious and wrong way to write it: a member at zero HP is both knocked out
and below a quarter, so whichever test comes first wins.

What must FAIL: the precedence tests, and only those. The threshold itself is
untouched, the restoration path is untouched, the sequence is untouched and
the panel is untouched -- so a control that broke anything else would be
telling us about something other than the priority.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"
# **RETARGETED FOR BPI-001-R2.** The anchor used to include
# `jsr bt_enemies_alive / bcc victory`, the victory arm the ruling removed, so
# this control stopped applying the moment the trigger went -- caught by
# `HostPythonDriverControlAnchors` in the GATE rather than an hour into a
# sweep, which is exactly what that check exists for. The defect it injects is
# unchanged: the KO test moves below the weak threshold, so a member at zero
# HP reports WEAK and never KO.
OLD = """        lda cb_flags, x
        and #CB_F_ALIVE
        beq ko
        ; ---- WEAK: current HP <= maximum / 4 ----"""
NEW = """        ; CONTROL: the KO test is gone from in front of the threshold, so a
        ; member at zero HP reports WEAK and never KO.
        lda cb_flags, x
        and #CB_F_ALIVE
        beq ko_later
        ; ---- WEAK: current HP <= maximum / 4 ----"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(OLD) != 1:
        print(f"FATAL: {TARGET} contains {text.count(OLD)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    text = text.replace(OLD, NEW)
    # `ko_later` has to resolve: send it to the weak arm, which is the whole
    # point -- a knocked-out member is reported weak.
    text = text.replace("weak:\n        lda #BT_POSE_WEAK",
                        "ko_later:\nweak:\n        lda #BT_POSE_WEAK", 1)
    path.write_text(text)
    print("negative control applied to src/world/battle.s: the KO test moved "
          "below WEAK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
