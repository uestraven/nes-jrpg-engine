"""Negative control: the nametable range check is removed.

ASSIGNMENT 018 §8, third control, against §4's "Prevent writes beyond valid
nametable regions."

`wtext_check` refuses a request whose row is past 29 -- which would land in
the attribute table at `$23C0` -- or whose column plus length passes 32,
which would wrap into the next row. This removes both tests.

WHAT MUST FAIL: `EmulatedProductionTextLimits`'s row-30 and wrapping cases.
With the check gone a row-30 write lands in the ATTRIBUTE TABLE and changes
the palettes of the whole bottom of the screen; a wrapping write corrupts the
line below the one the caller asked for.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `test_a_legal_request_at_the_very_edge_is_accepted`. Column 24 plus 8 is
    exactly 32 and row 29 is the last tile row; both were legal before and
    are legal after, so this control cannot be mistaken for one that simply
    broke the renderer.
  * every ordinary rendering test, because the probe never makes an illegal
    request.
  * the length bound, which is a separate test inside `wtext_check` and is
    left in place -- so a 20-character string is still refused.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/wtext.s")
t = p.read_text()
a = """        lda cnt0
        cmp #NT_ROWS
        bcs refuse                  ; row 30+ would be the attribute table
        ; column + length must not pass 32. The column is the low five bits
        ; of the cursor's low byte, because the cursor is row * 32 + column.
        lda tmp1
        and #(NT_TILES_W - 1)
        clc
        adc tmp3
        cmp #NT_TILES_W + 1
        bcs refuse                  ; would wrap into the next row
        clc
        rts"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the row and column-wrap checks. Only the
        ; length bound survives, so an out-of-range position is accepted and
        ; written wherever the arithmetic lands it.
        clc
        rts"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: wtext_check no longer validates the "
      "nametable region")
