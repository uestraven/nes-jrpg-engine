#!/usr/bin/env python3
"""NEGATIVE CONTROL (025-F-R2) -- the damage reaction arms during resolution.

    python3 -I tools/break_seq_premature_reaction.py [module]

INTENDED INVARIANT: the attack animation precedes the damage reactions.

This restores F5-PRES-002 exactly: the producer tests `act_stage != 0` instead
of `== ACT_STAGE_PLAY`, so a multi-entry action -- which walks one entry per
frame and raises AF_APPLIED on the first -- arms the reaction while the phase
is still TARGET, eleven frames before `bt_begin_anim` runs.

**EVERY STATE-LEVEL ORACLE STILL PASSES WITH THIS APPLIED.** `anm_kind`,
`anm_timer`, `bt_ehit` and `q_which` are all internally consistent; the whole
struck set is still accumulated and every struck enemy still blanks and
returns. What is wrong is only WHEN, which is why the oracles watch the phase
against the rendered nametable rather than the flags.

A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

DEFAULT = 'src/world/battle.s'
ANCHOR = """        lda act_stage
        cmp #ACT_STAGE_PLAY
        beq live_action"""
BROKEN = """        lda act_stage
        bne live_action         ; NC: any resolution stage arms the reaction"""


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
    print(f"negative control applied to {path}: the damage reaction arms "
          f"during resolution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
