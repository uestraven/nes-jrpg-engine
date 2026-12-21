#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore the probabilistic-status target defect.

`status_apply` stashed Y across `range_reject` and not X, and every write at
`have_dur` is `sta cb_st_*, x`. `range_reject` returns X = 0, so a status whose
chance is below 100 landed on COMBATANT 0 rather than on the target -- three of
the four authored statuses (FROST's slow at 40, SPORE's poison at 60, DAZE's
sleep at 45). An enemy's poison and sleep always afflicted party slot 0; a
party FROST slowed its own slot 0 rather than the enemy it struck.

**THE `certain:` PATH NEVER TOOK A DRAW AND WAS ALWAYS CORRECT**, which is why
a 100%-chance status looked like proof the whole path worked.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_abil.s"
#: **REPOINTED BY 026-F-R2, WHICH MOVED THE RELOAD.** 026-D put `ldx cmb_a + 2`
#: at `have_dur`; that protected this routine's own stores and left the two
#: post-roll refusals returning X = 0 to the caller, so the reload is now
#: immediately after the draw. Removing it there reintroduces the SAME defect
#: this control was written for -- a probabilistic status landing on combatant
#: 0 -- and `break_status_x_restore_site.py` is the companion that reintroduces
#: only the half 026-D left behind.
ANCHOR = ("        jsr range_reject\n"
          "        ldx cmb_a + 2           ; the target, which the roll DID "
          "destroy --\n")
REPLACE = ("        jsr range_reject\n"
           "        ; DEFECT: X is left at 0 and every store below is "
           "`sta cb_st_*, x`\n")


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
    print(f"negative control applied to {path}: a probabilistic status lands "
          f"on combatant 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
