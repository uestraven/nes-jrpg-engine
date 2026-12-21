#!/usr/bin/env python3
"""NEGATIVE CONTROL: a reaction consumes an RNG draw.

R11 and R12: a reaction needs no accuracy or Resonance roll, so
`rng_calls` must not move for it. A draw here is not merely an accounting
error -- the generator's state advances, so every later roll in the battle
differs, and a build that draws where it should not is a build whose combat is
not reproducible against the reference. Measured on the correct build: +2 draws
across a reacting action, both the accuracy and critical rolls the action would
have taken anyway.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_reso.s"
# RE-ANCHORED AT 026-F-R1: `reso_claim` stopped clobbering Y, so the
# `jsr abil_current ; Y again` this used to anchor on is gone. The anchor is
# now the table read alone, which occurs exactly once.
ANCHOR = '        lda bt_abil_rbonus, y'
REPLACE = ('        inc rng_calls           ; DEFECT: the reaction draws\n'
           '        lda bt_abil_rbonus, y')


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
    print(f"negative control applied to {path}: a reaction consumes an RNG draw")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
