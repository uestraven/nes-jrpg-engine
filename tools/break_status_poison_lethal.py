#!/usr/bin/env python3
"""NEGATIVE CONTROL: let round-boundary Poison kill.

ST01 and §9's "no unapproved lethal round-boundary effect". `POISON_STEP` is
charged only while the victim is above the floor; removing that test lets
Poison take a combatant to zero between turns -- a death with no action, no
animation and no outcome message.

**IT STILL CANNOT WRAP**, because the 16-bit subtract borrows correctly, so an
oracle watching for an absurd HP value would pass. What changes is that a
combatant at 1 HP does not survive the boundary.

What must FAIL: the Poison floor oracle.
What must still PASS: the duration tick and the expiry ordering.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"
ANCHOR = '        lda cb_hp_lo, x\n        cmp #POISON_STEP + 1\n        bcc next                    ; at or below the floor already\nhurt:'
REPLACE = '        ; CONTROL: the 1 HP floor is not tested.\nhurt:'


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
    print(f"negative control applied to {TARGET}: Poison can reduce a combatant to zero")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
