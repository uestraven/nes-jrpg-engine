#!/usr/bin/env python3
"""BPI-002 -- THE DISPATCH ASKS ONE QUESTION INSTEAD OF TWO.

**THIS IS THE DEFECT THIS MODULE ACTUALLY SHIPPED IN ITS FIRST BUILD**, not a
hypothetical. `act_ability` is zeroed at battle initialization and cleared to
ZERO at retirement -- a value that is IN RANGE -- so a dispatch that consults
the index without first asking whether the command kind is MAGIC or SKILL
reads ability 0, which on this content is FLAME. Measured on that build: every
ordinary ATTACK drew fire magic's bloom in red, for 47 frames, with every
table in the package correct.

`abil_current`'s own header predicts it in as many words -- "an ATTACK that
consulted it alone would read ability 0 -- FLAME -- and pay 4 MP for a sword
swing" -- and it was reproduced anyway, which is why the control exists rather
than a note.

**EVERY SHAPE ORACLE STILL PASSES.** The bloom animates perfectly, draws its
four cells at the authored offsets, shows its three frames in order and uses
all four flips. Only an oracle that asks WHICH artwork an ATTACK drew sees it.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda act_kind
        cmp #BT_CMD_MAGIC
        beq by_index
        cmp #BT_CMD_SKILL
        bne have_family                 ; neither: X and Y are already 0
by_index:"""
BROKEN = """                                        ; NC: the command kind is not asked
by_index:"""

p = pathlib.Path("src/world/battle_fx.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the command-kind test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: an ATTACK draws ability 0's effect")
