"""Negative control: the target cursor is not bounded by the formation.

ASSIGNMENT 020 §11's third control -- "invalid resource or interface
boundaries".

Target selection wraps the cursor at the formation's own enemy count, which
comes from the compiled `bt_form_cursor_*` table. This removes the bound, so
the cursor walks past the last enemy -- and `bt_enemy_cursor` then indexes
past the table.

**THE INDEX IS STILL CHECKED AT THE POINT OF USE**, deliberately, so this
control demonstrates a BOUNDARY defect rather than uncontrolled execution:
`bt_enemy_cursor` draws the indicator off screen for an out-of-range target
instead of reading past the table. That is the honest consequence and it is
what the test observes.

WHAT MUST FAIL: `test_the_target_cursor_stays_inside_the_formation` and
`test_the_four_enemy_formation_is_supported`.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `test_the_command_cursor_moves_and_wraps` -- the COMMAND cursor's bound
    is a separate decision and is untouched;
  * `test_magic_opens_a_submenu_and_b_cancels_it` -- navigation and
    cancellation still work;
  * `test_a_dispatch_changes_no_party_state` -- an out-of-range target still
    writes nothing to party state, because nothing in the scene ever does.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
a = """        sta tmp6                    ; the candidate
        jsr bt_target_count
        cmp tmp6
        bne t_store                 ; still inside the formation
        lda #0
        sta tmp6                    ; past the end: wrap to the first
t_store:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        sta tmp6                    ; the candidate
        ; DELIBERATELY REMOVED: the formation bound. The cursor walks past
        ; the last enemy instead of wrapping.
t_store:"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the target cursor is unbounded")
