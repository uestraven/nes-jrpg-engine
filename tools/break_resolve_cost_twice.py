#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- pay the cost twice by dropping the act_cost_paid latch test.

    python3 -I tools/break_resolve_cost_twice.py [module]

INTENDED INVARIANT: the cost is paid exactly once per action

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
ANCHOR = '        lda act_cost_paid\n        bne already\n'
REPLACE = '        ; DEFECT: the cost latch is not tested\n'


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
    # THE DRIVER GREPS FOR THIS EXACT PHRASE and treats its absence as a
    # failed patch; `HostPythonDriverControlAnchors` enforces it.
    print(f"negative control applied to {path}: pay the cost twice by dropping the act_cost_paid latch test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
