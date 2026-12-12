"""Negative control: the menu cursor survives into targeting and animation.

THE CONTROL FOR 020-E §4.3 and §4.6. `bt_menu_selected` returns carry clear
outside a menu phase, which is what makes the menu cursor disappear while a
battlefield cursor is up. This makes it always answer from `bt_cmd`.

So the scene shows TWO selection cursors at once -- the thing §1 of 020-E
called clutter and §4 exists to prevent -- and one of them survives the action
animation, where §4.6 requires none.

WHAT MUST FAIL: `EmulatedBattleCommandCursor`'s targeting and animation
cases, and the Mesen `iface-target-menu-hidden` / `iface-anim-menu-hidden`
checks.

WHAT MUST STILL PASS:

  * the BATTLEFIELD cursor's own tests -- placement, orientation, the
    single/all toggle. It is drawn by a different routine and is unaffected,
    so a suite that only checked the pointer would see nothing wrong.
  * `EmulatedBattleInterface` -- every navigation assertion. `bt_cmd`,
    `bt_sub` and `bt_phase` are all still correct; this is a DRAWING defect
    and no variable reveals it.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
a = """.proc bt_menu_selected
        lda bt_phase
        cmp #BT_PHASE_MENU
        beq on_cmd
        cmp #BT_PHASE_SUBMENU
        beq on_sub
        clc
        rts"""
assert a in t, "bt_menu_selected was not found"
t = t.replace(a, """.proc bt_menu_selected
        ; DEFECT RESTORED: the phase is ignored, so the command cursor is
        ; drawn in every phase -- including while a battlefield cursor is up
        ; and during the action animation.
        lda bt_phase
        cmp #BT_PHASE_SUBMENU
        beq on_sub
        jmp on_cmd""", 1)
p.write_text(t)
print("negative control applied: the menu cursor is drawn in every phase")
