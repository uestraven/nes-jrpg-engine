#!/usr/bin/env python3
"""NEGATIVE CONTROL: announce from `AF_REACTION` instead of `act_react_src`.

**THIS IS THE REJECTED DESIGN, AND IT IS THE OBVIOUS ONE.** A reaction sets
`AF_REACTION`, so testing that flag in `cb_outcome_msg` looks exactly right --
and it is right for a single-entry action. `AF_REACTION` is in `AF_PER_ENTRY`,
which the top of every entry clears, so a MULTI-ENTRY action whose first entry
reacted arrives at the reading hold with the bit gone and announces nothing.
The multi-hit and group case 026-F-R1 §D.3 asks for is exactly the case the
obvious design misses.

**THE SINGLE-TARGET ORACLE PASSES UNDER IT**, which is why both halves are
listed: a control whose must-pass half is empty cannot distinguish "the right
trigger" from "any trigger at all".
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
ANCHOR = ("        lda act_react_src\n"
          "        cmp #CB_EMPTY\n"
          "        bne m_reso\n")
REPLACE = ("        lda act_flags           ; DEFECT: a per-entry flag\n"
           "        and #AF_REACTION\n"
           "        bne m_reso\n")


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
    print(f"negative control applied to {path}: the announcement reads a "
          f"per-entry flag, so a multi-entry reaction says nothing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
