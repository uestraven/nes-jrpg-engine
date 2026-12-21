#!/usr/bin/env python3
"""NEGATIVE CONTROL: evaluate the terminal outcome per ENTRY, not per action.

**THIS IS THE REJECTED PLACEMENT, AND IT IS THE OBVIOUS ONE.** `do_apply` is
where damage lands and where a combatant dies, so evaluating the outcome there
looks right -- and it is right for a single-target action. A GROUP attack that
defeats the last two enemies walks ONE ENTRY PER FRAME, so the first entry
concludes the battle before the second enemy has taken its damage: the outcome
is published, the scene begins leaving, and a living combatant is still owed a
hit it will never receive.

027-B requires the evaluation happen once after the COMPLETE committed action
including every secondary effect, which is why it lives at retirement -- after
`act_sec_done` clears.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
ANCHOR = ("        jsr reso_mark\n"
          "applied:\n")
REPLACE = ("        jsr reso_mark\n"
           "        jsr cb_terminal         ; DEFECT: per ENTRY, not per action\n"
           "applied:\n")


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
    print(f"negative control applied to {path}: the outcome is evaluated per "
          f"entry, so a group kill concludes the battle mid-action")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
