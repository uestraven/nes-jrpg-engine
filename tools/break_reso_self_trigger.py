#!/usr/bin/env python3
"""NEGATIVE CONTROL: a combatant reacts to its OWN mark.

R06 requires the compatible follow-up to come from a DIFFERENT
combatant: the point of Resonance is a combination, and a single actor
applying and then consuming its own mark is a solo damage multiplier. The
creator comparison is the whole check and this removes it.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_reso.s"
ANCHOR = '        cmp act_actor\n        beq pending             ; **A COMBATANT CANNOT REACT TO ITS OWN MARK.**'
REPLACE = '        cmp act_actor\n        nop                     ; DEFECT: self-reaction permitted\n        nop                     ; (two bytes, exactly the branch they replace)'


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
    print(f"negative control applied to {path}: a combatant may react to its own mark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
