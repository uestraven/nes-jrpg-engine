#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore X where the status is WRITTEN, not after the draw.

**THIS IS THE DEFECT 026-F-R2 FOUND, AND IT IS 026-D's OWN FIX PUT ONE LABEL
TOO LATE.** `range_reject` leaves X at zero; 026-D stashed it and reloaded at
`have_dur`, which protects every `sta cb_st_*, x` in the routine and leaves the
two post-roll refusals -- a spent retry budget, and the common "the roll
missed" -- returning to the caller with X = 0.

`do_apply` calls `reso_mark` on the next line. So a probabilistic status that
MISSED sent the mark application to combatant 0: it read a party member's
`cb_mark_meta`, found no pending bit, and returned -- leaving the real target's
bit raised and no mark rolled for at all.

**NOTHING IN THE STATUS MACHINERY SEES IT.** The status landed correctly
whenever it landed, and the failing roll is supposed to do nothing, so every
status oracle passes with this applied. What discriminates is the pending
bit's own lifecycle on the TARGET, which is why the must-fail key names the
Resonance rules rather than anything about statuses.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_abil.s"
ANCHOR = ("        jsr range_reject\n"
          "        ldx cmb_a + 2           ; the target, which the roll DID "
          "destroy --\n")
REPLACE = ("        jsr range_reject\n"
           "        ; DEFECT: the reload moves to `have_dur`, which a refused\n"
           "        ; roll never reaches, so X returns as 0\n")
TAIL_ANCHOR = ("have_dur:\n"
               "        and #$0F                    ; a nibble, so 15 is the "
               "ceiling\n")
TAIL_REPLACE = ("have_dur:\n"
                "        ldx cmb_a + 2\n"
                "        and #$0F                    ; a nibble, so 15 is the "
                "ceiling\n")


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    for anchor in (ANCHOR, TAIL_ANCHOR):
        n = src.count(anchor)
        if n != 1:
            print(f"FATAL: {n} match(es) for an anchor in {path}; expected "
                  f"exactly one. The control is STALE and must be repointed "
                  f"before it can prove anything.", file=sys.stderr)
            return 1
    src = src.replace(ANCHOR, REPLACE).replace(TAIL_ANCHOR, TAIL_REPLACE)
    path.write_text(src)
    print(f"negative control applied to {path}: a status roll that misses "
          f"returns X = 0, so the mark application reaches combatant 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
