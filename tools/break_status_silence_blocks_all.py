#!/usr/bin/env python3
"""NEGATIVE CONTROL: let Silence gate physical abilities too.

ST03's "without unauthorized restrictions": Silence gates MAGICAL abilities
alone. Dropping the kind test makes it refuse a physical skill as well -- a
restriction the design does not grant, and one that reads as a correct
Silence from the magical side.

**THE MAGICAL HALF OF EVERY ORACLE STILL PASSES**, which is the point: a test
that only checked "Silence blocked the spell" would report the build as
correct.

What must FAIL: the physical half of the Silence oracle.
What must still PASS: Blind, the durations and the round tick.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"
ANCHOR = "        lda bt_abil_kind, y\n        cmp #AK_MAGICAL\n        beq yes\nno:     clc\n        rts\nyes:    sec\n        rts\n.endproc\n\n;: A = combatant X's accuracy penalty, in accuracy points. ST04."
REPLACE = "        ; CONTROL: every ability kind is gated, not only the magical one.\n        jmp yes\nno:     clc\n        rts\nyes:    sec\n        rts\n.endproc\n\n;: A = combatant X's accuracy penalty, in accuracy points. ST04."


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
    print(f"negative control applied to {TARGET}: Silence blocks physical abilities too")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
