#!/usr/bin/env python3
"""024-E-R2 §B -- A DEFENDING ENEMY LOOKS EXACTLY LIKE AN ATTACKING ONE.

§4 requires an enemy's DEFEND be distinguishable from an offensive action.
This removes the `act_kind` test from `bt_enemy_want`, so a defending creature
pulses with the attack cadence.

Nothing else changes: the cadence is right, the subject is right, no
neighbour moves and no cell is unexpected. What the player loses is the
ability to tell a blow from a guard, which is a presentation claim and needs a
presentation oracle.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda act_kind
        cmp #BT_CMD_DEFEND
        beq none
        lda bt_phase
        cmp #BT_PHASE_ANIM"""
BROKEN = """        lda bt_phase
        cmp #BT_PHASE_ANIM"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the DEFEND test was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: DEFEND pulses like an attack")
