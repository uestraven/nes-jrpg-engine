#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- clear DEFEND after the schedulability filter instead of on the visit.

    python3 -I tools/break_resolve_defend_late_expiry.py [module]

INTENDED INVARIANT: DEFEND expires when the turn is REACHED, acted on or not

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_sched.s'
# REPOINTED BY 023-D. The anchor used to include the `.endif` of the
# `.ifdef ::RESOLVER_FEASIBILITY` block that wrapped this clear; adoption
# removed the gate, so the anchor named text that no longer exists and the
# control would have reported BUILD FAILED rather than discriminating.
# `HostPythonDriverControlAnchors` caught it from the gate, which is the whole
# point of registering these controls.
ANCHOR = '        lda cb_flags, x\n        and #<~CB_F_DEFEND\n        sta cb_flags, x\n        sty tmp0\n        jsr schedulable'
REPLACE = '        sty tmp0\n        jsr schedulable'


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
    print(f"negative control applied to {path}: clear DEFEND after the schedulability filter instead of on the visit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
