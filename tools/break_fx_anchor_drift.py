#!/usr/bin/env python3
"""BPI-002 -- THE CELL ANCHOR DRIFTS, AS THE FEASIBILITY PROTOTYPE'S DID.

The prototype added each cell's offset to `tmp0`/`tmp1` and stored the result
back, so cell 1 was placed relative to cell 0 rather than relative to the
target: a four-cell burst walked diagonally off the creature. This restores
exactly that.

**EVERY TILE INDEX IS STILL CORRECT AND IN THE RIGHT ORDER**, which is the
class of defect `break_enemy_walker_scratch.py` already records: the effect
animates, shows all three frames, uses all four flips and draws the right
number of cells. Only an oracle that compares the cells' POSITIONS against the
authored layout sees it.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda cnt0
        clc
        adc bt_fx_layout, x
        sta tmp0
        lda cnt1
        clc
        adc bt_fx_layout + 1, x
        sta tmp1"""
BROKEN = """        lda tmp0                        ; NC: the PREVIOUS cell, not the anchor
        clc
        adc bt_fx_layout, x
        sta tmp0
        lda tmp1                        ; NC: likewise
        clc
        adc bt_fx_layout + 1, x
        sta tmp1"""

p = pathlib.Path("src/world/battle_fx.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the cell placement was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: each cell is placed relative to the last")
