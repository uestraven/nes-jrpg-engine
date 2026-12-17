#!/usr/bin/env python3
"""024-E-R2 §B -- THE PAINT WALKER STARTS TWO BYTES INTO THE TRIPLE.

The defect found by measurement during implementation, restored. The
triple-list offset is held in tmp6/tmp7 again -- and `bt_scene_index` uses
tmp6 for its `env * BT_FORM_COUNT` product, so asking for the scene pointer
destroys the offset's low byte.

**THE SIGNATURE IS A +33-STRIDE DIAGONAL**, measured on the uncorrected
build: the walker read a composited TILE index as a column, so the blank wrote
battlefield tiles across the battlefield at (col+1, row+1) steps -- the same
signature `bt_formation`'s own comment records for an 8-bit cursor, from an
entirely different cause.

Every state variable still transitions exactly as designed: `anm_shake`
alternates, `anm_eleft` reaches zero, the cadence is right and nothing is
refused. Only an oracle that classifies each CELL against both of its two
legitimate values sees it.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda (ptr), y                ; the triple-list offset, low
        sta tmp4
        iny
        lda (ptr), y                ; and high
        sta tmp5"""
BROKEN = """        lda (ptr), y                ; the triple-list offset, low
        sta tmp6                    ; NC: bt_scene_index overwrites this
        iny
        lda (ptr), y                ; and high
        sta tmp7"""
TAIL_OK = """        lda ptr
        clc
        adc tmp4
        sta anm_epos
        lda ptr + 1
        adc tmp5
        sta anm_epos + 1"""
TAIL_BROKEN = """        lda ptr
        clc
        adc tmp6
        sta anm_epos
        lda ptr + 1
        adc tmp7
        sta anm_epos + 1"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
for a in (ANCHOR, TAIL_OK):
    n = t.count(a)
    assert n == 1, f"a patch target was not found exactly once ({n})"
t = t.replace(ANCHOR, BROKEN, 1).replace(TAIL_OK, TAIL_BROKEN, 1)
p.write_text(t)
print("negative control applied: the paint walker's offset is clobbered")
