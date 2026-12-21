#!/usr/bin/env python3
"""NEGATIVE CONTROL: halve the agility difference with a LOGICAL shift.

**THE DEFECT THE APPROVED FORMULA'S WORDING EXISTS TO PREVENT.** `lsr` shifts a
zero into bit 7, so a difference of -5 becomes +125 rather than -3 -- and a
character slower than every living enemy is handed a near-certain escape
instead of the floor. The clamp then caps it at 90, which is exactly what makes
the defect quiet: every value is in range and nothing refuses.

**NO STATE ORACLE CAN SEE IT.** The draw still happens, exactly one RNG call is
still consumed, `cb_outcome` is still written correctly on success and the turn
is still consumed on failure. What changes is the PROBABILITY, which only the
arithmetic itself can be asked about -- which is why the must-fail key names
the host oracle that re-derives the formula from its specification.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
ANCHOR = ("        cmp #$80                ; the sign into the carry\n"
          "        ror a                   ; an ARITHMETIC shift: floors downward\n")
REPLACE = ("        lsr a                   ; DEFECT: a LOGICAL shift, so a\n"
           "                                ; negative difference reads as large\n")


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
    print(f"negative control applied to {path}: the agility difference is "
          f"halved logically, so a slower character escapes almost always")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
