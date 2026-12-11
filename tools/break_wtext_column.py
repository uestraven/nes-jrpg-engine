"""Negative control: the cursor's column validation is removed.

ASSIGNMENT 018-A §2's discriminating control, against §1's defect.

`wtext_cursor` refuses a column of 32..255 and leaves an invalid-cursor
sentinel in `cnt0`, because the column is FOLDED INTO the nametable address
and `wtext_check` recovers it with `and #31` -- a recovery that is only
correct for a column already in range. This removes that check, restoring
b8e8ece's behaviour exactly.

WHAT MUST FAIL: every test in `EmulatedProductionTextColumnBounds` that names
an invalid column, and `tools/reproduce_wtext_column.py`. With the check gone,
column 32 at row 29 computes `$23C0` -- THE ATTRIBUTE TABLE -- and is
accepted: measured 8 attribute bytes changed by one `wtext_clear` and 15 by a
16-character `wtext_write`.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `test_one_character_at_column_31_row_29_is_accepted` and the other valid
    edges. Column 31 row 29 was legal before and after, so this control
    cannot be mistaken for one that merely broke the renderer.
  * `test_an_invalid_row_is_still_refused` and the two row-boundary cases.
    Those live in `wtext_check` and are untouched -- which is the point: the
    column defect was invisible to them, and that is why it survived M2-B's
    gate of 951 tests.
  * every ordinary rendering test, because the probe never makes an illegal
    request.
  * `EmulatedProductionTextFillBudget`, which is §3 and unrelated.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/wtext.s")
t = p.read_text()

a = """        cmp #NT_TILES_W
        bcs invalid                 ; column 32..255 -- see above
        sta tmp1                    ; column"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the column bound. An out-of-range column is
        ; folded into the address and wtext_check's `and #31` reads it back as
        ; a legal one -- the 018-A defect, restored.
        sta tmp1                    ; column"""
t = t.replace(a, b, 1)

# The sentinel tail is now unreachable. It is left in place on purpose: the
# control must change exactly one decision, so that a failure cannot be the
# assembler's opinion about dead code.
p.write_text(t)
print("negative control applied: wtext_cursor no longer validates the column, "
      "so column 32 aliases column 0 of the following row")
