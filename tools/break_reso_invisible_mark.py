#!/usr/bin/env python3
"""NEGATIVE CONTROL: a mark is held in state and never drawn.

R18. **THIS IS THE `BT_F_CURSOR` DEFECT AIMED AT RESONANCE**: a
flag that is set and never read is invisible to every test that reads the
variable, and the battle menu navigated correctly while drawing no cursor at
all for a whole milestone. Withholding the sprite leaves `cb_mark`,
`cb_mark_meta`, the expiry and every reaction exactly correct, so every state
oracle passes and only a rendered-frame oracle sees it.
"""

import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = "        lda #BT_ICON_PALETTE\n        sta tmp3\n        jsr ms_draw_8x8\n        ldy cnt0\n        jsr bt_enemy_bit        ; A = 1 << Y; the slot's bit, not an enemy's"
REPLACE = "        lda #BT_ICON_PALETTE\n        sta tmp3\n                                ; DEFECT: the sigil is not drawn\n        ldy cnt0\n        jsr bt_enemy_bit        ; A = 1 << Y; the slot's bit, not an enemy's"


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {path}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE))
    print(f"negative control applied to {path}: a marked combatant shows no sigil")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
