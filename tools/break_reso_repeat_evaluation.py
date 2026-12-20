#!/usr/bin/env python3
"""NEGATIVE CONTROL: the evaluation runs again for the same combatant.

R13: once per combatant per action, which `act_res_done` makes
structural by being tested and set BEFORE anything is qualified. Without the
test a multi-hit ability evaluates on every hit -- so a second hit can react to
a mark the first hit applied, or roll a second application against a target
that already refused one. **A single-target ability never shows it**, which is
why the oracle drives a multi-hit one.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_reso.s"
ANCHOR = '        jsr reso_claim          ; C SET when an earlier entry already claimed\n        bcs done'
REPLACE = '        jsr reso_claim          ; DEFECT: the verdict is discarded'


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
    print(f"negative control applied to {path}: the Resonance evaluation repeats within one action")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
