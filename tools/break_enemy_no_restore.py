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
# **RETARGETED BY 025-B's PAINTER SAFEGUARD**, which restructured the pass
# start so the direction is CAPTURED in bit 7 of `anm_shake` rather than
# re-read at completion. The arms are the same two and the DEFECT is
# unchanged: a blanked enemy is never repainted.
# **RETARGETED AGAIN BY F5-PRES-001.** `bt_enemy_tick` decides between the
# two MASKS now rather than between the want and one subject, so the arm
# that starts a repaint is the NONE want finding a non-empty `q_which`. The
# DEFECT is unchanged and still the same one word: a blanked enemy is never
# repainted. Breaking the hidden-set test is the precise equivalent of
# breaking the old `anm_shake` test -- it is the branch that reaches the
# repaint pass, and nothing else does.
# **RETARGETED BY 027-C.** The repaint arm no longer asks whether ANYTHING is
# hidden -- a defeated enemy is legitimately hidden for the rest of the battle,
# so repainting `q_which`'s lowest member would put the first casualty back on
# screen. It asks for the EXCESS: hidden, and no longer wanted. That is still
# the one branch that reaches the repaint pass, and this is still the same one
# word: a blanked enemy is never repainted.
ANCHOR = """        and q_which                 ; hidden, and no longer wanted
        beq done                    ; nothing to restore
        jsr bt_lowest_bit           ; -> A = its index"""
BROKEN = """        and q_which                 ; hidden, and no longer wanted
        beq done                    ; nothing to restore
        jmp done                    ; NC: a blanked enemy is never repainted
        jsr bt_lowest_bit           ; -> A = its index"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the reaction tail test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: a struck enemy is never repainted")
