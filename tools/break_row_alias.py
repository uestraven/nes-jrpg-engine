"""Negative control: the row-pointer index aliases at 64 instead of 128.

ASSIGNMENT 015-A SECTION 6 AND 7. The capacity fixture exists to prove that
row 127 -- the last row an 8-bit row-table offset can reach -- really does
address its own data rather than row 0's. A passing test is only evidence if
it could have failed, so this control makes the aliasing happen.

HOW. Every map-row lookup computes the offset as `lda <row>` / `asl a` / `tay`
and then `lda (ptr), y`. The aliasing it is vulnerable to is the carry out of
that `asl` being discarded, which folds row 128 onto row 0. There is no map
with 129 rows to demonstrate that with -- the compiler refuses one, which is
the point of the cap. So this control narrows the fold to 64 by masking the
row before the shift, in `world_render_row` and in the four `stream.s` sites:
row 127 then renders row 63's data, row 100 renders row 36's, and the
capacity fixture's rows 64-127 all render as rows 0-63.

THE FIXTURE'S TERRAIN IS WHAT MAKES THIS VISIBLE. Row 127 is wall at palette
2 and row 63 is water at palette 1. A fixture that was uniform at both ends
would pass this control as happily as it passes the shipped build, which is
exactly the vacuity M1-E-A was.

WHAT MUST FAIL, built with `capacity-fixture`:
  * `EmulatedCapacityLimits.test_the_last_addressable_row_is_not_row_zero`
  * `EmulatedCapacityLimits.test_both_horizontal_clamps_on_a_sixty_wide_map`,
    because the spawn is on row 64 and row 64 folds onto row 0

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:
  * `EmulatedCapacityLimits.test_returning_to_row_zero_is_correct` -- rows
    0-63 are unaffected by a mask at 64, so the fold shows only in the
    bottom half. A control that broke every row would not establish that the
    test is sensitive to the HIGH rows specifically.
  * the whole production suite and both axis fixtures: no authored map and
    neither axis fixture has a row above 59, so masking at 64 changes nothing
    anywhere else. That is the sharpest statement this control makes -- the
    row-addressing limit is invisible to every existing test, which is why
    the capacity fixture had to be built.

Runs with the throwaway worktree as its working directory; asserts every
target exists before patching.
"""
import pathlib
import re

# THE ROW-LOOKUP SIGNATURE, anchored on `map_rows_ptr`. An earlier version of
# this control anchored on `lda` / `asl a` / `tay`: it matched ZERO sites in
# renderer.s, whose row index is `lda view_mt_y / clc / adc rend_row / asl a`,
# and TWO in player.s, one of which indexes the sprite frame table and has
# nothing to do with rows. The pointer load is what makes a site a row lookup.
PATTERN = re.compile(
    r"(?P<asl>^[ \t]*asl a[^\n]*\n)"
    r"(?P<between>(?:[ \t]*(?:;[^\n]*)?\n|[ \t]*tay\b[^\n]*\n)*)"
    r"(?P<ptr>[ \t]*lda map_rows_ptr\s*\n)", re.M)

EXPECTED = {
    "src/world/renderer.s": 1,
    "src/world/player.s": 1,
    "src/world/stream.s": 4,
}

for rel, want in EXPECTED.items():
    p = pathlib.Path(rel)
    t = p.read_text()
    hits = list(PATTERN.finditer(t))
    assert len(hits) == want, \
        f"{rel}: found {len(hits)} row-offset sites, expected {want}"
    out = []
    last = 0
    for h in hits:
        out.append(t[last:h.start("asl")])
        out.append("        and #63                     "
                   "; NEGATIVE CONTROL: fold rows at 64\n")
        out.append(t[h.start("asl"):h.end()])
        last = h.end()
    out.append(t[last:])
    p.write_text("".join(out))
    print(f"negative control applied: {rel}, {want} row lookup(s) now mask "
          f"the row to 6 bits")
