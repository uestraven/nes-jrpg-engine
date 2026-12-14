#!/usr/bin/env python3
"""NEGATIVE CONTROL (022-E.7 §8) -- restore the retired ready displacement.

    python3 -I tools/break_prod_ready_displacement.py [module]

§8 requires "discriminating evidence that restoration of the obsolete
displacement behavior would fail the new resting-position qualification". This
puts the displacement back: the acting member steps `BT_READY_OFFSET` pixels
toward the enemies again, exactly as it did before 022-E.7.

**IT RESTORES THE BEHAVIOUR WITHOUT RESTORING THE PREDICATE**, deliberately. A
faithful revert would also reinstate `bt_ready_offset`, whose job was to
withdraw the offset during the animation so it could not compound with
`bt_adv` -- and a control that reproduced the whole accepted design would be a
revert, not a probe. What the resting-position assertions must catch is a
member standing anywhere other than its authored column while choosing, and
this produces exactly that, in the selection phases that matter, with three
instructions.

**A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** `isolated_build.sh` runs a patch with no arguments from the
worktree root, so the production module is the default.
"""
import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = """        cpx bt_actor
        bne no_adv
        sec
        sbc bt_adv
        sta tmp0
no_adv:"""
REPLACEMENT = """        cpx bt_actor
        bne no_adv
        sec
        sbc bt_adv
        sec
        sbc #BT_READY_OFFSET
        sta tmp0
no_adv:"""


def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    p = pathlib.Path(sys.argv[1] if len(sys.argv) == 2 else DEFAULT)
    t = p.read_text()
    n = t.count(ANCHOR)
    assert n == 1, f"the composition anchor matched {n} times, expected 1"
    p.write_text(t.replace(ANCHOR, REPLACEMENT, 1))
    print("negative control applied: the acting member is displaced toward "
          "the enemies again, so no build should pass the resting-position "
          "qualification")


if __name__ == "__main__":
    main()
