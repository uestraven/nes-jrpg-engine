#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- accept an ineligible actor by dropping the schedulable test.

    python3 -I tools/break_resolve_no_eligibility.py [module]

INTENDED INVARIANT: an ACTED, FLED, REVIVED, absent or KO'd actor cannot commit

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
# RE-ANCHORED AT 025-C: five early branches to `reject` went out of range
# when the ability arm was added, so they go through a three-byte `rej`
# trampoline. The test being removed is the same one.
ANCHOR = '        jsr schedulable         ; X = slot; C set iff eligible\n        bcc rej'
REPLACE = '        ; DEFECT: the inherited eligibility contract is not consulted'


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
    print(f"negative control applied to {path}: accept an ineligible actor by dropping the schedulable test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
