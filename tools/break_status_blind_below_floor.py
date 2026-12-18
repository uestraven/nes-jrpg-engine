#!/usr/bin/env python3
"""NEGATIVE CONTROL: apply the Blind penalty after the accuracy floor.

ST04. The penalty is subtracted BEFORE the floor, so a blinded combatant
still has `ACC_FLOOR` and the action stays possible. Moving it after the
clamp lets the chance fall below the floor and reach zero -- an action that
can never land, which the design does not grant.

**BLIND STILL REDUCES ACCURACY**, so the half of the oracle that checks "the
hit rate fell" passes. The half that sees it is the one requiring a blinded
attacker to hit at least once.

What must FAIL: the Blind-cannot-make-an-action-impossible oracle.
What must still PASS: ordinary accuracy, criticality and damage.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
ANCHOR = '        pha\n        jsr status_blind_penalty\n        sta tmp6\n        pla\n        sec\n        sbc tmp6\n        bcs not_negative\n        lda #0                  ; the floor below raises it to ACC_FLOOR\nnot_negative:\n        cmp #ACC_FLOOR\n        bcs not_low\n        lda #ACC_FLOOR\nnot_low:'
REPLACE = '        cmp #ACC_FLOOR\n        bcs not_low\n        lda #ACC_FLOOR\nnot_low:\n        ; CONTROL: the penalty is applied AFTER the floor, so it can pass it.\n        pha\n        jsr status_blind_penalty\n        sta tmp6\n        pla\n        sec\n        sbc tmp6\n        bcs not_negative\n        lda #0\nnot_negative:'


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
    print(f"negative control applied to {TARGET}: Blind can push accuracy below the floor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
