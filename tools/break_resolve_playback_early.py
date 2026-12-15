#!/usr/bin/env python3
"""NEGATIVE CONTROL (023-C.2 §10) -- begin playback before resolution readiness.

    python3 -I tools/break_resolve_playback_early.py [module]

INTENDED INVARIANT: playback begins only after resolution-ready publication

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION**, and it applies only to the isolated feasibility configuration.
"""
import pathlib
import sys

DEFAULT = 'src/world/battle.s'
ANCHOR = '        lda act_stage\n        cmp #ACT_STAGE_READY\n        bne anim_refuse\n        lda #ACT_STAGE_PLAY\n        sta act_stage'
REPLACE = '        lda #ACT_STAGE_PLAY     ; DEFECT: any stage may start playback\n        sta act_stage'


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
    print(f"negative control applied to {path}: begin playback before resolution readiness")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
