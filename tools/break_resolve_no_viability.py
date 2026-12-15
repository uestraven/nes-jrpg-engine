#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- remove the D21 opposing-side viability check.

    python3 -I tools/break_resolve_no_viability.py [module]

INTENDED INVARIANT: no actionable actor is published while a side is exhausted

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_sched.s'
ANCHOR = '        jsr both_sides_live\n        bcs viable\n        lda #ST_INIT\n        sta cb_turn\n        lda #CB_EMPTY\n        sta act_actor\n        sta anm_subject\n        rts\nviable:'
REPLACE = '        ; DEFECT: viability is not established before publication'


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
    print(f"negative control applied to {path}: remove the D21 opposing-side viability check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
