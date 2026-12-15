#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2-R1 §5) -- restore the RAW target publication.

    python3 -I tools/break_resolve_raw_target.py [module]

Reverts the formation-index translation in `bt_demo_dispatch`, republishing
`bt_target` directly as `act_target`. That is the defect 023-C.2 found: the
inherited cursor counts 0..3 WITHIN the side `BT_F_TSIDE` selects, so the raw
index names PARTY SLOT 0..3 for an enemy attack.

WHAT MUST DETECT IT: the independent oracle's party-HP expectation. With the
defect restored, an ordinary ATTACK either damages a party member or is
refused by the same-side check -- and either way the committed target is not
the enemy the player selected.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING.**
"""
import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = """        lda bt_target
        ldy bt_flags
        tya
        and #BT_F_TSIDE
        bne same_side           ; set: the PARTY side, index == slot
        lda bt_target
        clc
        adc #CB_ENEMY_BASE
        jmp store_target
same_side:
        lda bt_target
store_target:
        sta act_target"""
REPLACE = """        lda bt_target
        sta act_target"""


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    if ANCHOR not in src:
        print(f"FATAL: the translation anchor is absent from {path}; the "
              f"control is STALE and must be repointed before it can prove "
              f"anything.", file=sys.stderr)
        return 1
    if src.count(ANCHOR) != 1:
        print(f"FATAL: {src.count(ANCHOR)} matches; expected exactly one.",
              file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE))
    # THE DRIVER GREPS FOR THIS EXACT PHRASE and treats its absence as a
    # failed patch; `HostPythonDriverControlAnchors` enforces it.
    print(f"negative control applied to {path}: the raw formation index is "
          f"published as a "
          f"combatant slot again")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
