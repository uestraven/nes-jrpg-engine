#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- let a MISS reach the HP-writing path.

    python3 -I tools/break_resolve_miss_applies.py [module]

INTENDED INVARIANT: a miss never enters an HP-writing path

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'

# **THE FIRST VERSION OF THIS CONTROL WAS INERT AND REPORTED NOT PROVEN.** It
# dropped AF_MISSED from the HP-write guard alone -- but `do_acc`'s miss branch
# zeroes the magnitude and jumps straight to APPLY, so what reached the HP path
# was a write of ZERO and no oracle could see it. The defect is one concept --
# a miss is no longer treated as a miss -- and it needs both adjacent sites:
# the pipeline must continue into the damage computation, and the HP-write
# guard must stop refusing.
EDITS = [
    ('        lda #0\n        sta act_dmg_lo          ; A MISS CARRIES NO MAGNITUDE\n'
     '        sta act_dmg_hi\n        lda #ACT_STAGE_APPLY\n        sta act_stage\n        rts',
     '        lda #ACT_STAGE_CRIT     ; DEFECT: a miss continues into the\n'
     '        sta act_stage           ; damage computation\n        rts'),
    ('        lda act_flags\n        and #AF_MISSED | AF_NEGATED\n'
     '        bne finish              ; missed or negated: NO HP WRITE AT ALL',
     '        lda act_flags\n        and #AF_NEGATED\n'
     '        bne finish              ; DEFECT: AF_MISSED no longer guards'),
]
ANCHOR = EDITS[0][0]
REPLACE = EDITS[0][1]


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    for anchor, replace in EDITS:
        n = src.count(anchor)
        if n != 1:
            print(f"FATAL: {n} match(es) for an anchor in {path}; expected "
                  f"exactly one. The control is STALE and must be repointed "
                  f"before it can prove anything.", file=sys.stderr)
            return 1
        src = src.replace(anchor, replace)
    path.write_text(src)
    # THE DRIVER GREPS FOR THIS EXACT PHRASE and treats its absence as a
    # failed patch; `HostPythonDriverControlAnchors` enforces it.
    print(f"negative control applied to {path}: let a MISS reach the HP-writing path")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
