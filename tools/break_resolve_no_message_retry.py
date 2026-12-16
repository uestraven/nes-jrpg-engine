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
ANCHOR = """        lda act_flags
        and #AF_MSG_PENDING
        beq no_retry
        jsr cb_outcome_msg
no_retry:
        jmp do_retire"""
REPLACE = """        ; DEFECT: a refused outcome message is never retried
        jmp do_retire"""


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
