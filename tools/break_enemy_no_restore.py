#!/usr/bin/env python3
"""024-E-R2 §C2 -- THE STRUCK ENEMY NEVER COMES BACK.

`bt_enemy_want` returns BT_ENEMY_NONE once the reaction's visible tail is
reached, which is what drives the repaint. This makes it keep naming the
struck enemy for the whole action, so the creature is blanked and stays
blanked until the next composition.

**THE DISAPPEARANCE STILL HAPPENS**, so a test that only asks whether the
artwork left the screen passes completely. 020-E.1 §4 -- no unexplained
graphic may remain after action execution -- is the claim this breaks, and
the residue oracle is the one that sees it.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        ldx anm_timer
        cpx #BT_HURT_HIDE + 1
        bcc none                    ; the reaction's visible tail
        rts                         ; A is still the struck enemy"""
BROKEN = """        rts                         ; NC: never releases the subject"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the reaction tail test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: a struck enemy is never repainted")
