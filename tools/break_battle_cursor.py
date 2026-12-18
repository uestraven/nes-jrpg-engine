"""Negative control: nothing consumes BT_F_CURSOR, so the menu is invisible.

THE CONTROL FOR THE EXECUTIVE'S PLAYTEST FINDING on item 8 -- "there is no
cursor telling me my current selection." This restores exactly the shipped
state: `BT_F_CURSOR` is still DEFINED and still SET on every cursor move, and
nothing reads it.

WHY THAT SHAPE OF DEFECT IS WORTH A CONTROL. `bt_cmd` was always correct, the
flag was always set, and the composition drew every label perfectly. A test
that reads `bt_cmd` -- which is the obvious way to test a menu, and what
`EmulatedBattleInterface.test_the_command_cursor_moves_and_wraps` does --
passes throughout. Only a test that reads the NAMETABLE can see it.

WHAT MUST FAIL: every test in `EmulatedBattleCommandCursor` that asserts the
glyph's position, and the Mesen `world-battle` cursor checks.

WHAT MUST STILL PASS, and this is the point:

  * `EmulatedBattleInterface` entire -- every navigation, wrap, submenu,
    targeting, toggle and dispatch assertion. The interface WORKS; it is
    merely not drawn.
  * `EmulatedBattleComposition` -- the labels, the panels, the names, the
    attribute table. Nothing about the composition is wrong.
  * `EmulatedBattleVramBudget` -- a steady frame still queues nothing and the
    ceiling still holds, because the only write that is gone is the one that
    should have happened.

A control that also broke navigation would have hidden why eight test classes
and 44 Mesen checks passed over a missing cursor.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()

# **RETARGETED BY 024-E-R2**, which moved the NAMES ahead of the menu column
# in `bt_update`'s draw chain: with the menu serviced first the names waited a
# frame and a stale highlight survived TWO, where the gate's nametable oracle
# allows the one-frame queue lag and no more. The arm is the same and its
# fall-through label is now `try_message`; the DEFECT is unchanged -- the
# cursor flag is set and consumed by nothing.
a = """        lda bt_flags
        and #BT_F_CURSOR
        beq try_message
        lda bt_flags
        and #<~BT_F_CURSOR
        sta bt_flags
        jsr bt_menu_draw
        jmp drawn
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, "        ; DEFECT RESTORED: BT_F_CURSOR is set and never read.\n", 1)

# And the composition's column, so a freshly entered scene has none either.
b = """        jsr bt_menu_draw

"""
assert t.count(b) == 1, f"second target not found exactly once ({t.count(b)})"
t = t.replace(b, "        ; DEFECT RESTORED: the composition draws no column.\n\n", 1)

p.write_text(t)
print("negative control applied: BT_F_CURSOR is set and consumed by nothing")
