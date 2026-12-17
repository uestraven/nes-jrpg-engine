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

# **RETARGETED AT THE RESTORE ARM.** The first version removed
# `bt_enemy_want`'s reaction-tail test, and that stopped breaking anything
# once the reaction's expiry released `bt_ehit`: the want falls through to the
# attack arm, returns NONE, and the enemy is repainted. This breaks the
# repaint itself -- a blanked enemy is never restored, whatever the want says.
ANCHOR = """        ldx anm_shake
        inx
        beq begin                   ; nothing is blanked: blank the wanted one
        lda anm_shake               ; something is: repaint it first
begin:  jsr bt_enemy_cells"""
BROKEN = """        ldx anm_shake
        inx
        bne done                    ; NC: a blanked enemy is never repainted
        jsr bt_enemy_cells"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the reaction tail test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: a struck enemy is never repainted")
