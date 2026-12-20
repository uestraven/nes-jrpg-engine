#!/usr/bin/env python3
"""NEGATIVE CONTROL: a mark applies on a FULLY NEGATED attack.

The same guard covers both, and the delegation names them
separately because they are different claims: a miss never touched the target
and a negation touched it for zero. Dropping `AF_NEGATED` from the guard lets
a negated entry reach `hp_path`, where `damage` has already zeroed the
magnitude -- so HP does not move and a mark applies anyway. **A damage oracle
cannot see this; only a mark oracle can.**
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
ANCHOR = '        and #AF_MISSED | AF_NEGATED\n        bne finish'
REPLACE = '        and #AF_MISSED          ; DEFECT: a negation still marks\n        bne finish'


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
    print(f"negative control applied to {path}: a fully negated entry applies a mark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
