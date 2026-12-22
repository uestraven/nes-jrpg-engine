#!/usr/bin/env python3
"""F7-PRES-001 -- A LETHALLY STRUCK ENEMY VANISHES BEFORE ITS ANIMATION.

Restores the 027-C expression of `bt_enemy_want`: the defeated set is wanted
unconditionally, from the frame `cb_flags` loses ALIVE -- which is inside
`do_apply`, before playback begins. The creature is therefore blanked by the
first paint frame of the attack that killed it, and the player watches the
animation, the damage figure and the outcome line play out against empty
ground.

**EVERY PER-CELL ORACLE PASSES ON THIS**, which is the whole reason the
control exists. The cells really do hold the battlefield's own tiles, in the
right places, with nothing written outside the creature's own range: the
removal is correct in every respect except WHEN. Only
`EmulatedEnemyRemovalSequence`, which records the state per frame against the
phase and the reaction latch, can see it -- and the Executive saw it in a few
seconds of play, which is how it was found.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

DEFAULT = "src/world/battle.s"

#: The permanence term and the catch-up, replaced by the unconditional want.
#: Anchored on the instructions rather than on the comments among them, so a
#: comment edit does not make this report BUILD FAILED.
#: The term, replaced by the unconditional want.
#: **REPOINTED WITHIN ITS OWN REVISION**, which is the hazard CLAUDE.md
#: records: the three bytes the latch gate needed were recovered by making the
#: catch-up STORE rather than accumulate, and this anchor still carried the
#: `ora tmp4`. The gate's own host anchor check caught it in a second.
#: **REPOINTED BY 027-R2**, which inserted the reaction-suspension three-way
#: between the permanence term and the catch-up. The anchor is narrowed to the
#: three instructions that ESTABLISH permanence, and the defect is unchanged:
#: `tmp4` becomes the whole defeated set unconditionally, so a creature is
#: blanked from the frame its HP reached zero -- during PLAYBACK, where
#: `anm_kind` is 0 and the suspension below does not fire, so the premature
#: removal reproduces exactly as it did before.
ANCHOR = """        jsr bt_enemy_dead
        sta tmp3                    ; D, the defeated set
        and q_which
        sta tmp4                    ; permanence: a casualty already removed"""
BROKEN = """        jsr bt_enemy_dead
        sta tmp3                    ; NC: wanted from the frame HP reached 0
        sta tmp4"""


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
    print(f"negative control applied to {path}: a defeated enemy is removed "
          f"the instant its HP reaches zero, before the attack animation "
          f"that killed it has played")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
