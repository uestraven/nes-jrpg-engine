#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- resolve an unsupported demonstration command as an attack.

    python3 -I tools/break_resolve_unsupported_as_attack.py [module]

INTENDED INVARIANT: known demonstration commands stay nonfunctional

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
ANCHOR = '        cmp #BT_CMD_COUNT\n        bcs reject              ; an UNKNOWN kind is rejected outright\n        jmp k_inert             ; MAGIC/SKILL/ITEM/FLEE: inherited behaviour'
REPLACE = '        cmp #BT_CMD_COUNT\n        bcs reject\n        ; DEFECT: unsupported kinds fall through to the attack path'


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
    print(f"negative control applied to {path}: resolve an unsupported demonstration command as an attack")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
