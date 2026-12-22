#!/usr/bin/env python3
"""NEGATIVE CONTROL (025-F) -- the struck set names ONE enemy again.

    python3 -I tools/break_pres_single_victim.py [module]

INTENDED INVARIANT: every enemy a group ability damages also reacts.

This reintroduces F5-PRES-001's OBSERVABLE behaviour: the painter considers
only the struck set's lowest member, so one creature of four animates and
the other three stay put. That was the Executive's finding, measured at four
damaged and one reacting.

**EVERY DAMAGE ORACLE STILL PASSES WITH THIS APPLIED**, which is the point:
the defect is entirely in which VICTIMS the presentation can name, and the
magnitudes, the costs, the turn accounting and the outcome message are all
untouched. Only an oracle that watches more than one creature's artwork can
see it.

A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

DEFAULT = 'src/world/battle.s'
# **RETARGETED AT THE PAINTER, AND THE FIRST TARGET IS A MEASUREMENT.** The
# obvious patch was to make `do_apply` OVERWRITE `bt_ehit` instead of
# accumulating into it -- and it does not reproduce the finding. Entries
# resolve on SEPARATE FRAMES, so successive overwrites still name each victim
# in turn and `bt_enemy_tick` visits every one: measured on that build,
# `bt_ehit` seen as 0b1111 across the window and 4 of 4 enemies reacting.
# So the single BYTE was never the whole cause -- the producer reading
# `act_target`, which names one target for a four-entry action, was.
#
# What this breaks instead is the painter's WALK: only the set's lowest
# member is ever considered, so one creature of four animates and the rest
# stay put, which is exactly what the Executive saw.
#: **REPOINTED BY 027-C, WHICH MADE THE WANTED SET WIDER THAN `bt_ehit`.** A
#: defeated enemy must be hidden permanently, so the set that should be hidden
#: is the struck mask ORed with the derived defeated mask and is held in `tmp4`.
#: The defect this reintroduces is unchanged -- only enemy 0 is ever blanked --
#: and it now also suppresses a defeated enemy's removal, which is strictly
#: more than it broke before.
#: **REPOINTED AGAIN BY 027-C's SECOND DRAFT.** The want is now a SET with
#: three independent contributors -- defeated, struck and the acting enemy's
#: pulse -- so the blank arm reads the complement of the hidden set against
#: the wanted one rather than the other way round. The defect is unchanged.
ANCHOR = """        lda q_which
        eor #$FF
        and tmp4                    ; wanted hidden AND is not yet"""
BROKEN = """        lda q_which
        eor #$FF
        and #1                      ; NC: only enemy 0 is ever blanked"""


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {path}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, BROKEN))
    print(f"negative control applied to {path}: only the struck set's lowest "
          f"member ever animates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
