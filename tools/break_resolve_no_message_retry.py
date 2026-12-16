#!/usr/bin/env python3
"""NEGATIVE CONTROL -- discard the refusal, as the code did before 023-D.

    python3 -I tools/break_resolve_no_message_retry.py [module]

INTENDED INVARIANT: an outcome message refused under queue contention is
RETRIED and eventually published.

This restores the original defect exactly: the retry arm in the PLAY dispatch
is removed, so `AF_MSG_PENDING` is set and never acted on. The emitter runs
once, on the READY path, and a single contended frame suppresses the outcome
permanently. `resolver_f18_queue_contention.py` must fail with this applied --
and the FIRST version of that tool would have PASSED, because it looked at 16
of 28 columns, never measured the queue across the refusal, and invoked the
emitter only once.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.**
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
# REPOINTED BY 023-D.1a, which rewrote the PLAY arm to carry the two-phase
# kill message: the `beq no_retry` this named became `beq second_half`.
# `HostPythonDriverControlAnchors` caught it from the GATE, which is why the
# controls are registered there.
ANCHOR = """        lda act_flags
        and #AF_MSG_PENDING
        beq second_half
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq no_retry            ; still moving: not yet
        jsr cb_outcome_msg
        jmp no_retry"""
REPLACE = """        ; DEFECT: a refused outcome message is never retried, and
        ; since 023-D.1 deferred the FIRST publication to this same arm, the
        ; outcome never appears at all. That is the same defect seen from one
        ; step further back: the emission has no second chance.
        jmp second_half"""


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
    # THE DRIVER GREPS FOR THIS EXACT PHRASE.
    print(f"negative control applied to {path}: a refused outcome message is "
          f"never retried")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
