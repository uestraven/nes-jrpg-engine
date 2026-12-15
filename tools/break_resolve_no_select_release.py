#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- drop the SELECT-release condition from the acceptance predicate.

    python3 -I tools/break_resolve_no_select_release.py [module]

INTENDED INVARIANT: retirement requires the legitimate SELECT release

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
ANCHOR = '        lda cb_turn\n        and #CB_STAGE_MASK\n        cmp #CB_STAGE_SELECT\n        bne refuse'
REPLACE = '        lda cb_turn             ; DEFECT: the SELECT release is no\n        and #CB_STAGE_MASK      ; longer required'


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
    print(f"negative control applied to {path}: drop the SELECT-release condition from the acceptance predicate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
