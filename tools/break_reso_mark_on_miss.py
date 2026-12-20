#!/usr/bin/env python3
"""NEGATIVE CONTROL: a mark applies on a MISS.

R07 is structural: `do_apply` returns at `finish` for
`AF_MISSED | AF_NEGATED` before the damage arm exists, so a miss cannot reach
`reso_evaluate` or `reso_mark` at all. Dropping `AF_MISSED` from the guard lets
a missed entry fall into `hp_path`.

**IT BREAKS TWO THINGS AND BOTH ARE LISTED AS MUST-FAIL.** A missed entry then
applies its magnitude as well as its mark, so `test_a_miss_changes_no_hp` goes
with it. That is honest rather than tidy: a patch that reintroduces a
structural guarantee's removal removes everything the structure guaranteed, and
claiming otherwise would be the "a must-fail key that names a test the defect
could not reach" mistake in reverse.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
ANCHOR = '        and #AF_MISSED | AF_NEGATED\n        bne finish'
REPLACE = '        and #AF_NEGATED         ; DEFECT: a miss reaches the arm\n        bne finish'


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
    print(f"negative control applied to {path}: a missed entry applies a mark")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
