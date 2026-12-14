#!/usr/bin/env python3
"""NEGATIVE CONTROL (022-E.3-R2 §6, RC12) -- remove the counter maintenance.

    python3 -I tools/break_prod_rng_accounting.py [module]

Deletes **only** the two `inc rng_calls` instructions 022-E.3-R2 §4 added to
`roll_one`, replacing each with three `nop`s so the patch is **size-neutral**:
every other instruction keeps its address, so nothing in the resulting ROM
differs except the counter maintenance itself. That is what makes the control
answer the question it is asked -- "would the accounting assertions notice if
the counter went dormant again?" -- rather than the broader question "does
moving code break something".

The mutated build therefore reproduces the **previous** candidate's behaviour:
the counter stays at whatever `cb_initialize` left it, which is 0.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** `isolated_build.sh` runs a patch with no arguments from the
worktree root, so the production module is the default.
"""
import pathlib
import sys

DEFAULT = "src/world/combat_sched.s"
#: `inc rng_calls` is three bytes; three `nop`s keep every later address.
ANCHORS = (
    ("the initiative range sample's count",
     "        inc rng_calls\n        ldx roll_slot\n        jsr init_one",
     "        nop\n        nop\n        nop\n        ldx roll_slot\n"
     "        jsr init_one"),
    ("the tie sample's count",
     "        inc rng_calls\n        sec\n        rts",
     "        nop\n        nop\n        nop\n        sec\n        rts"),
)


def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    p = pathlib.Path(sys.argv[1] if len(sys.argv) == 2 else DEFAULT)
    t = p.read_text()
    for name, anchor, repl in ANCHORS:
        n = t.count(anchor)
        assert n == 1, f"{name}: matched {n} times, expected 1"
        t = t.replace(anchor, repl, 1)
    assert "inc rng_calls" not in t, "a counter increment survived the patch"
    p.write_text(t)
    print("negative control applied: both completed-logical-sample counts "
          "removed, size-neutrally, so the counter goes dormant again")


if __name__ == "__main__":
    main()
