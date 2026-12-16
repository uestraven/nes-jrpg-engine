#!/usr/bin/env python3
"""NEGATIVE CONTROL: recouple the travel distance to the animation duration.

BPI-001-R1 §2 required the two be decoupled. Before R1 the displacement was
the triangle phase shifted left once, so the reach was DEFINED as twice the
half-duration; raising `BT_ANIM_FRAMES` from 32 to 48 would have carried the
acting member 48 pixels instead of 32 -- half again as far, into the enemy
ranks of a composition the Executive has already approved.

This restores the shift on both sides of the triangle. The duration stays at
the approved 48, so the ONLY thing that changes is the reach: 48 pixels
instead of 32.

**IT IS THE CONTROL FOR AN ABSOLUTE ASSERTION, WHICH IS WHY IT WAS WRITTEN.**
Every pose and sequencing check in the pose harness is RELATIVE -- the action
pose covers some frames but not all, WALK appears, the strike lands at peak --
and all of them pass on a 48-pixel build, because the shape of the sequence is
unchanged and only its amplitude is wrong. So does the emulated test's
original "it advanced, then it returned". Nothing in the suite saw amplitude
before R1 added the three checks this control exists to prove.

What must FAIL: the peak-reach assertions -- `bt_adv` reaching 48 where §1
holds it at 32 -- and the host test that requires both sides of the triangle
to read the same ramp, since this removes both reads.

What must still PASS: the duration, the pose sequence, DEFEND's formation
hold, the resolution, the damage and the turn consumption. This touches only
how far the actor travels, not how long it takes or what it looks like, and a
control that broke everything would prove nothing about which check caught it.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "battle.s"

#: The advance's ramp lookup. Anchored from `advancing:` so it cannot match
#: the return's, which is the two-`.proc`s-differing-only-in-a-comment hazard
#: -- `break_combat_empty_slot_skipped.py` patched the wrong one of a pair and
#: reported NOT PROVEN while both the implementation and the test were right.
ADVANCE = ("advancing:\n"
           "        tay\n"
           "        lda bt_adv_ramp, y\n"
           "        sta bt_adv\n")
ADVANCE_BROKEN = ("advancing:\n"
                  "        asl a\n"
                  "        sta bt_adv\n")

#: And the return's, anchored from `returning:` for the same reason.
RETURN = ("returning:\n"
          "        ldy bt_timer                ; falls BT_ADV_HALF-1 .. 0\n"
          "        lda bt_adv_ramp, y\n"
          "        sta bt_adv\n")
RETURN_BROKEN = ("returning:\n"
                 "        lda bt_timer\n"
                 "        asl a\n"
                 "        sta bt_adv\n")


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    for name, anchor in (("the advance", ADVANCE), ("the return", RETURN)):
        if text.count(anchor) != 1:
            print(f"FATAL: {TARGET} contains {text.count(anchor)} copies of "
                  f"{name}'s anchor, expected exactly 1; the control is stale",
                  file=sys.stderr)
            return 1
    text = text.replace(ADVANCE, ADVANCE_BROKEN, 1)
    text = text.replace(RETURN, RETURN_BROKEN, 1)
    path.write_text(text)
    print("negative control applied to src/world/battle.s: the reach is "
          "recoupled to the duration -- 48 pixels, not 32")
    return 0


if __name__ == "__main__":
    sys.exit(main())
