"""Negative control: the battle scene does not restore exploration.

ASSIGNMENT 020 §11's first control -- "broken scene restoration".

`battle_restore` copies the live player position into the `entry_*` arrival
record so `load_scene` can replay it. This removes that copy, leaving
`entry_valid` clear -- so `player_init` falls through to `use_spawn` and the
player is returned to the MAP'S AUTHORED SPAWN instead of where they left.

WHAT MUST FAIL: `EmulatedBattleReturnLifecycle`'s position, camera and
suppression tests. The player comes back somewhere else, the camera follows
it there, and the suppression is armed on the wrong tile.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `EmulatedBattleEntryExit` -- entry and exit still work, and the scene
    still composes. This control breaks WHERE the player returns to, not
    whether a battle runs.
  * `EmulatedBattleComposition` and `EmulatedBattleCharacterRendering` --
    the battle itself is untouched.
  * `test_no_interaction_survives_a_battle` -- that clear is a separate
    decision in the same routine and is left in place.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = """        lda player_mt_x
        sta entry_mt_x
        lda player_mt_y
        sta entry_mt_y
        lda player_dir
        sta entry_dir
        lda #1
        sta entry_valid"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the arrival record. entry_valid stays clear,
        ; so player_init takes its use_spawn branch and the player is
        ; returned to the map's authored spawn rather than where they left.
        """
p.write_text(t.replace(a, b, 1))
print("negative control applied: the battle does not restore the player's "
      "position")
