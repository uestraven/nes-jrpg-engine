#!/usr/bin/env python3
"""NEGATIVE CONTROL: treat a physical skill as a restorative ability.

**A DEFECT THAT WAS REAL.** `damage`'s ability arm branched only on
AK_MAGICAL and sent everything else down the restorative path, which stores
`abil_magnitude`'s result -- and for a kind that is neither magical nor a heal
that result is ZERO. LUNGE and FLURRY therefore paid their cost, committed,
animated, published an outcome and struck nothing.

**EVERY STAGE OF THE PIPELINE REPORTS SUCCESS ON THE PATCHED BUILD.**
`act_flags` reaches AF_APPLIED, the turn retires, the message appears, and the
HP cost is deducted exactly once -- measured: actor HP 999 -> 994, target HP
9999 -> 9999, act_dmg 0. So the cost oracles, the retirement oracles and the
outcome oracles all pass.

**AND THE TEST MEANT TO CATCH IT PASSED TOO**, which is why this control
exists: it asserted only that a skill's magnitude DIFFERED from an ordinary
attack's, and zero differs from everything. The oracle now asserts the
magnitude is non-zero FIRST.

What must FAIL: the physical-skill magnitude oracle.
What must still PASS: magical damage, healing, the cost latch and the HP
floor -- none of which this touches.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
ANCHOR = """        cmp #AK_PHYSICAL
        beq physical
        pha                     ; the kind, across the magnitude computation"""
REPLACE = """        ; CONTROL: a physical skill falls through to the restorative arm.
        pha                     ; the kind, across the magnitude computation"""


def main(argv):
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {TARGET}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE, 1))
    print(f"negative control applied to {TARGET}: a physical skill is "
          f"resolved as a restorative ability")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
