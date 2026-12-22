#!/usr/bin/env python3
"""NEGATIVE CONTROL: write the party back on DEFEAT as well as victory.

**IT LOOKS LIKE CONSISTENCY AND IT IS UNRECOVERABLE.** 027-D requires the
defeated-party outcome and the final combat state be RETAINED for the future
defeat handler rather than reconciled by a policy this milestone would have to
invent. Writing a wiped party's zero HP into `pty_hp` is exactly such a policy,
and nothing in the game heals -- so every later battle starts with a dead party
and the only remedy is a new game.

Nothing refuses it: `party_put` accepts zero, the write is counted as a success,
the outcome is still DEFEAT and the scene still returns. What sees it is the
persistent array, which is why the must-fail key names the defeat oracle's
write-back assertion.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_resolve.s"
# **REPOINTED WITHIN ITS OWN REVISION, WHICH IS THE 024-E-R2 LESSON AGAIN.**
# The branch target changed from `done` to `announce` when it turned out that
# skipping the write-back was also skipping the announcement and the reading
# hold -- so a defeat was never announced at all. The DEFECT this reintroduces
# is unchanged: the branch goes away entirely and a wiped party is persisted.
ANCHOR = ("        beq announce                ; the final state is retained, not written\n"
          "        jsr cb_export_party\n")
REPLACE = ("                                    ; DEFECT: defeat writes back too\n"
           "        jsr cb_export_party\n")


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
    print(f"negative control applied to {path}: a defeat writes the wiped "
          f"party's HP into the persistent arrays")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
