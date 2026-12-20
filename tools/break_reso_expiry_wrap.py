#!/usr/bin/env python3
"""NEGATIVE CONTROL: the expiry age is computed without the modular mask.

`cb_round` is one byte and `inc` wraps at 256. The age is a MASKED
difference, which makes modular subtraction exact in any modulus dividing 256;
comparing the raw difference instead is correct for 254 rounds out of 256 and
wrong across the wrap, where a fresh mark reads as ancient and expires the
round it was applied. **That is why the control exists even though the shipped
build cannot be played for 256 rounds** -- the arithmetic is what is being
qualified, not the reachability.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_reso.s"
ANCHOR = '        sbc cmb_a + 1\n        and #RESO_ROUND_MASK    ; the age, scaled by eight'
REPLACE = '        sbc cmb_a + 1\n                                ; DEFECT: no modular mask'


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
    print(f"negative control applied to {path}: the expiry age ignores the round counter's wrap")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
