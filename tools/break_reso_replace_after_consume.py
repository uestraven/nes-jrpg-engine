#!/usr/bin/env python3
"""NEGATIVE CONTROL: a reacting action applies a replacement mark to its own target.

R09. The reaction arm deliberately does NOT raise the pending bit,
so a consumed mark cannot be replaced by the action that consumed it --
otherwise a reactor that also applies would consume and immediately re-mark,
making the combination self-sustaining and the mark permanent. Raising the bit
on the reaction arm restores exactly that.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_reso.s"
# RE-ANCHORED AT 026-F-R1, for the reason `break_reso_reaction_draws.py`
# records: the `jsr abil_current ; Y again` is gone.
ANCHOR = '        lda bt_abil_rbonus, y\n        jmp reso_bonus'
REPLACE = ('        lda cb_mark_meta, x     ; DEFECT: re-mark the target\n'
           '        ora #RESO_PENDING\n'
           '        sta cb_mark_meta, x\n'
           '        lda bt_abil_rbonus, y\n'
           '        jmp reso_bonus')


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
    print(f"negative control applied to {path}: a reaction re-marks the target it just cleared")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
