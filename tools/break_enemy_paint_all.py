#!/usr/bin/env python3
"""024-E-R2 §B -- NEIGHBOURING ENEMIES ARE DISTURBED BY THE ANIMATION.

`bt_enemy_want` names ONE enemy. This makes `bt_enemy_cells` establish the
WHOLE formation's triple list instead of the subject's sub-range, so painting
the subject blanks and repaints every enemy in the formation at once.

**IT IS A PLAUSIBLE IMPLEMENTATION, WHICH IS THE POINT.** The effect still
animates, the cadence is unchanged, the subject still disappears and returns,
nothing is written out of range and no cell ever holds an unexpected tile --
so every claim except the one §4 actually makes still holds. Only an oracle
that watches the OTHER enemies sees it.

**AND IT IS WHAT AN ATTRIBUTE TINT OR A CHR SWAP WOULD HAVE DONE** -- the two
mechanisms 024-E-R2 rejected on measurement both move every enemy sharing a
palette or a composited pattern, so this control stands for them too.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda (ptr), y                ; the enemy's composited cell count
        sta anm_eleft"""
BROKEN = """        lda (ptr), y                ; the enemy's composited cell count
        sta anm_eleft
        jsr bt_scene_ptr            ; NC: the WHOLE formation, not the enemy
        ldy #0
        lda (ptr), y
        sta anm_eleft
        lda #1
        sta tmp4
        lda #0
        sta tmp5
        jmp nc_done"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the cell-count read was not found exactly once ({n})"
t = t.replace(ANCHOR, BROKEN, 1)

# `nc_done` rejoins at the pointer arithmetic, which is already correct for
# an offset in tmp4/tmp5 -- so the only thing the patch changes is WHICH
# range is established.
TAIL = """        jsr bt_scene_ptr            ; ptr -> bt_scene_tiles_<env>_<form>
        lda ptr"""
assert t.count(TAIL) == 1, "the scene pointer tail moved"
t = t.replace(TAIL, """nc_done:
        jsr bt_scene_ptr            ; ptr -> bt_scene_tiles_<env>_<form>
        lda ptr""", 1)

p.write_text(t)
print("negative control applied: the animation paints the whole formation")
