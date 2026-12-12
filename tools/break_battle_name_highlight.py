"""Negative control: the active-character name is never highlighted.

THE CONTROL FOR 020-E.1 §2. `bt_name_emit` picks the highlight glyph set for
the acting member; this makes it always pick the plain one.

WHY IT MATTERS. The highlight is the PRIMARY active-character identification
mechanism -- 020-E.1 §2 says so -- and it is drawn with an alternate glyph
set rather than a palette change, so nothing about the attribute table or the
sprite composition reveals its absence. `bt_actor` is still correct, the ready
position still works, and every variable reads exactly right.

WHAT MUST FAIL: `test_exactly_one_name_is_highlighted_and_it_is_the_actor`,
`test_the_highlight_survives_every_selection_phase`.

WHAT MUST STILL PASS, and this is the point:

  * `test_the_acting_member_stands_forward_and_no_other_does` -- the SECOND
    cue is unaffected, so a build with no highlight at all still identifies
    the actor by displacement. A test suite that only checked the ready
    position would see nothing wrong.
  * `test_the_figures_are_never_highlighted` -- trivially, since nothing is.
  * `test_no_attribute_byte_differs_between_a_highlighted_row_and_a_plain_one`
    -- also trivially. A palette-based implementation would have failed this
    one and a glyph-based one passes it either way, which is why the
    highlight needs its own positive test.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
a = """.proc bt_name_emit
        jsr bt_highlight_on
        beq plain"""
assert a in t, "bt_name_emit was not found"
t = t.replace(a, """.proc bt_name_emit
        jmp plain                   ; DEFECT RESTORED: never highlight
        jsr bt_highlight_on
        beq plain""", 1)
p.write_text(t)
print("negative control applied: the acting member's name is drawn in the "
      "plain glyph set")
