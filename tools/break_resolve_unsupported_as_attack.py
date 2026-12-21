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
# RE-ANCHORED AT 025-C: the branch goes through the `rej` trampoline and the
# comment on the `jmp` changed, because MAGIC and SKILL no longer take
# "inherited behaviour" -- they execute. The defect is unchanged: an
# unsupported kind falls through to the attack path instead of being
# refused, and it is STRICTER now, because the attack path it falls into
# would resolve real damage for a command that has no target validation.
# RE-ANCHORED AT 027-B: FLEE now RESOLVES, so it left the inert set and the
# comment on the `jmp` changed with it. The defect is unchanged and is stricter
# again for the same reason as before.
ANCHOR = '        cmp #BT_CMD_COUNT\n        bcs rej                 ; an UNKNOWN kind is rejected outright\n        jmp k_inert             ; MAGIC/SKILL execute; ITEM is inert'
REPLACE = '        cmp #BT_CMD_COUNT\n        bcs rej\n        ; DEFECT: unsupported kinds fall through to the attack path'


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
