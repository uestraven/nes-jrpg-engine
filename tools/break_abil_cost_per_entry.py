#!/usr/bin/env python3
"""NEGATIVE CONTROL: deduct an ability's cost once per ENTRY, not per ACTION.

CT02 and CT10. `act_cost_paid` makes the deduction exactly once per action,
so a three-hit FLURRY or an all-target BLAZE pays what one hit does. Removing
the latch test makes it pay per entry.

**A SINGLE-HIT, SINGLE-TARGET ABILITY CANNOT SEE THIS**, which is why the
oracle uses the authored multi-hit ability and asserts its hit count really
exceeds one. Every other cost assertion -- affordability, the HP floor, the
limited-use nibble -- is satisfied on the patched build, because each
deduction on its own is correct.

What must FAIL: the exactly-once deduction oracle.
What must still PASS: affordability, the HP floor and the charge counter.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"
ANCHOR = '        lda act_cost_paid\n        bne done                    ; already paid for this action\n        lda bt_abil_ckind, y'
REPLACE = '        ; CONTROL: the per-action latch is not consulted, so every entry pays.\n        lda bt_abil_ckind, y'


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
    print(f"negative control applied to {TARGET}: an ability pays its cost once per ENTRY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
