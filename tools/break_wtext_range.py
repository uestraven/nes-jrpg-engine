"""Negative control: the nametable range check is removed.

ASSIGNMENT 018 §8, third control, against §4's "Prevent writes beyond valid
nametable regions."

`wtext_check` refuses a request whose row is past 29 -- which would land in
the attribute table at `$23C0` -- or whose column plus length passes 32,
which would wrap into the next row. This removes both tests.

WHAT MUST FAIL: `EmulatedProductionTextLimits`'s row-30 and wrapping cases,
and 018-A's `test_an_invalid_row_is_still_refused` and the two row-boundary
cases. With the check gone a row-30 write lands in the ATTRIBUTE TABLE and
changes the palettes of the whole bottom of the screen; a wrapping write
corrupts the line below the one the caller asked for.

IT MUST NOT BREAK THE COLUMN CASES, and that separates the two controls.
018-A put the column bound in `wtext_cursor`, which this control leaves
alone -- so `EmulatedProductionTextColumnBounds`'s column-32 and column-255
tests must still PASS here and must FAIL under
`tools/break_wtext_column.py`. Each control therefore names exactly one
decision. The `cnt0` comparison is kept as a test against the SENTINEL alone
so the cursor's refusal still works while the documented row bound is gone.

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
#: ANCHORED ON THE INSTRUCTIONS, NOT THE COMMENTS. The first version of this
#: control quoted the whole block including its comment text, and 018-A
#: rewrote those comments -- which would have made the control fail to find
#: its target rather than fail to discriminate. A control that cannot apply
#: reports nothing useful, so the target is now the two tests themselves.
a = """        lda cnt0
        cmp #NT_ROWS
        bcs refuse"""
assert t.count(a) == 1, f"row-check target not found exactly once ({t.count(a)})"
a2 = """        lda tmp1
        and #(NT_TILES_W - 1)
        clc
        adc tmp3
        cmp #NT_TILES_W + 1
        bcs refuse                  ; would wrap into the next row
        clc
        rts"""
assert t.count(a2) == 1, f"wrap-check target not found exactly once ({t.count(a2)})"
b = """        lda cnt0
        cmp #$FF                    ; CONTROL: only the cursor sentinel, not
        beq refuse                  ; the documented row bound"""
b2 = """        ; DELIBERATELY REMOVED: the column-wrap check, so a request is
        ; accepted and written wherever the arithmetic lands it.
        clc
        rts"""
p.write_text(t.replace(a, b, 1).replace(a2, b2, 1))
print("negative control applied: wtext_check no longer validates the "
      "nametable region")
