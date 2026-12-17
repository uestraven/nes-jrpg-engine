"""Negative control: bt_formation walks its triple list with an 8-bit index.

THE CONTROL FOR A DEFECT 020-C's 80x80 ENEMY EXPOSED. `bt_formation` reads a
(col, row, tile) triple list; this restores the original `(ptr), y` / `iny`
cursor, which reaches 256 bytes.

WHY THAT IS A DEFECT AT ALL. A 10x10-tile enemy is 100 triples = 301 bytes, so
Y wraps at triple 85 and the loop re-reads the structure FROM ITS START --
interpreting the count byte and the following triples as coordinates. Measured
on the defective build: **83 of 100 cells correct and 12 stray tiles on a
+33-stride diagonal across the battlefield.** The same 8-bit-offset class as
the 128-row map limit.

WHAT MUST FAIL:

  * `test_no_formation_writes_a_tile_outside_its_enemies` -- the stray writes
    land on the FIELD, where a cell holds a tile its authored code does not
    hold anywhere else;
  * `test_every_repeated_enemy_cell_uses_one_tile_index` -- the misplaced
    cells read indices that belong to other patterns.

WHAT MUST STILL PASS, AND THIS IS THE POINT:

  * `test_every_formation_composites_its_authored_tiles` -- the check that
    existed before 020-C. It asserts every enemy cell is non-backdrop, and
    the stray writes are non-zero, so it passes with 17 cells wrong. A weak
    oracle is how this would have shipped.
  * every formation with fewer than 86 triples -- FOUR GRUBS, MIXED and THE
    WARDEN are all inside 256 bytes and are completely unaffected. Only the
    80x80 crosses the boundary, which is why no earlier milestone could have
    found it.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()

a = """        jsr bt_adv_ptr              ; past the count byte
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, "        iny                         ; DEFECT RESTORED\n", 1)

# **RETARGETED BY 024-E-R2**, which factored `bt_formation`'s nametable
# address arithmetic into `bt_cell_offset` -- shared with the enemy animation,
# because the figure is both a VRAM address and an index into the
# battlefield's own nametable -- and moved the triple's three fields from
# tmp4/tmp5/tmp6 to tmp6/tmp7/tmp4 with it. The DEFECT is unchanged: the
# cursor becomes an 8-bit Y again.
b = """        ldy #0
        lda (ptr), y                ; col
        sta tmp6
        jsr bt_adv_ptr
        lda (ptr), y                ; row
        sta tmp7
        jsr bt_adv_ptr
        lda (ptr), y                ; tile
        sta tmp4
        jsr bt_adv_ptr
"""
assert t.count(b) == 1, f"second target not found exactly once ({t.count(b)})"
t = t.replace(b, """        lda (ptr), y                ; col
        sta tmp6
        iny
        lda (ptr), y                ; row
        sta tmp7
        iny
        lda (ptr), y                ; tile
        sta tmp4
        iny
        sty cnt1                    ; DEFECT RESTORED: an 8-bit cursor
""", 1)

c = """        lda tmp4
        sta PPUDATA

        dec cnt0
"""
assert t.count(c) == 1, f"third target not found exactly once ({t.count(c)})"
t = t.replace(c, """        lda tmp4
        sta PPUDATA

        ldy cnt1
        dec cnt0
""", 1)

p.write_text(t)
print("negative control applied: bt_formation's triple cursor is 8-bit again")
