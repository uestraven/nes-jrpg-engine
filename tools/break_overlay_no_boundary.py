"""Negative control 4: the structural scene-return boundary is reverted.

`battle_restore` clears `bt_phase` to `BT_PHASE_OFF` again, exactly as it did
on the accepted baseline `fad70a8`. The guard in `world_main` then never fires,
and a complete frame of exploration simulation runs after the battle has
released the scene and before `load_scene` reconstructs it.

§7's MANDATORY CLARIFICATION: "Control 4 must fail through the
execution-lifecycle oracle. On the measured baseline scenarios, retain the
independent memory and displayed-palette checks as must-pass outcomes,
demonstrating the distinction between a lifecycle violation and observable
corruption."

WHAT MUST FAIL:
  * `tools/qualify_scene_lifecycle.py` -- 11 prohibited routine entries in the
    transfer window, measured on the baseline.
  * `HostSceneReturnBoundary.test_battle_restore_leaves_the_phase_set...`

WHAT MUST STILL PASS, AND THIS IS THE WHOLE POINT:
  * the memory-isolation tests, including every poison pattern
  * the displayed-palette and restoration tests

Because the continuation frame reads NONE of the 288 bytes: entry at a
completed step leaves `cam_x` a multiple of 8, and one pixel of movement
crosses neither a tile boundary nor an attribute-ownership boundary. A
corruption oracle answers "no defect" on this build. That asymmetry is the
reason condition C7 requires an oracle that reads the execution lifecycle
instead.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()

a = """        ; ---- ask the exploration loop to reload ----"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, """        ; DEFECT RESTORED: the phase is cleared here, so the guard in
        ; world_main cannot see the transfer window.
        lda #BT_PHASE_OFF
        sta bt_phase

        ; ---- ask the exploration loop to reload ----""", 1)

p.write_text(t)
print("negative control applied: battle_restore clears bt_phase, so the "
      "scene-return boundary never fires")
