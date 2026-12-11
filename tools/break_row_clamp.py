"""Negative control: every streamed ROW publishes the blank palette.

ASSIGNMENT 015-A SECTION 7 -- each new fixture oracle's discrimination has to
be demonstrated, not assumed. M1-E-A is why: on map 4 the clamped left-edge
column is palette 0, the same value an out-of-map lookup leaves, so an
eight-pixel permanent artifact was present and measured at ZERO mismatches
there through 36,230-frame runs.

WHAT THIS PROVES. That `EmulatedSingleAxisVerticalScroll`'s oracle SEES a
row-streaming palette error, and that `EmulatedSingleAxisHorizontalScroll`'s
cannot -- because the corridor is fifteen metatiles tall, `stream_row` never
crosses on it, and no row is ever streamed there to break. That asymmetry is
the whole G1 claim: each fixture exercises one streaming cursor with the other
unable to move.

WHAT IT IS NOT, AND AN EARLIER VERSION OF THIS FILE GOT IT WRONG. It is not a
reproduction of the out-of-map row hazard at the clamp. `stream_column` has
the M1-E-A boundary guard and `break_clamp_guard.py` removes it; `stream_row`
has no equivalent guard to remove. The first version of this control forced
the blank palette only when `cam_y == cam_max_y`, reasoning that this
reproduced the clamp case -- and the vertical fixture PASSED all eight tests
with it applied. The reason is now measured, by
`tools/measure_row_clamp_hazard.py`: at the vertical clamp `stream_row` really
does ask for world tile row 60 of a 60-row map, once, for all sixteen quadrant
columns, and it stages the answer into PHYSICAL ROW 0 -- which is not on
screen there, because the viewport shows tile rows 30..59. The northward
traverse rewrites that row before it becomes visible. So the condition fired,
the staged value was wrong, and nothing displayed it. A control whose effect
is invisible proves nothing about the oracle, which is why this one is
unconditional on the streaming path instead.

WHAT MUST FAIL, built with `axis-fixture`:
  * `EmulatedSingleAxisVerticalScroll` -- the shaft scrolls vertically, so
    reaching either clamp streams rows.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:
  * `EmulatedSingleAxisHorizontalScroll` in full. The corridor's `cam_max_y`
    is 0 and `stream_row` never crosses, so this patch cannot change a single
    byte of what it renders. If it ever did, the horizontal fixture would not
    be a single-axis fixture.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/stream.s")
t = p.read_text()

a = """pal:
        jsr world_palette_at
        sta str_sel_pal
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"

b = """pal:
        jsr world_palette_at
        sta str_sel_pal

        ; ---- NEGATIVE CONTROL, NOT ENGINE CODE ----------------------------
        ; Every quadrant of every streamed row publishes the blank palette --
        ; what an out-of-map row lookup leaves behind. Unconditional on this
        ; path, because a condition narrowed to the clamp is invisible: the
        ; row the clamp stages is not displayed there. See this control's
        ; header and tools/measure_row_clamp_hazard.py.
        lda #0
        sta str_sel_pal
        ; ---- END NEGATIVE CONTROL ----------------------------------------
"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: every streamed row now publishes palette 0")
