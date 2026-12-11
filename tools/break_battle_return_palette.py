"""Negative control: the direct-load path clears fade_level too late.

ASSIGNMENT 020's M2-D review, and the control for the BLACK-RETURN defect.

`main_loop`'s direct-load path sets `fade_level = 0` BEFORE `load_scene`, so
the destination's palettes are installed at full brightness. This restores the
defective ordering -- cleared AFTER the load -- which is exactly the state
`8f781b9` shipped in.

WHAT THE DEFECT LOOKS LIKE. `load_scene` installs every palette through
`fade_colour` at whatever `fade_level` holds. The battle exit fades out and
leaves it at maximum, so the returned exploration palettes are written BLACK;
clearing the variable afterwards changes the variable and does not rewrite the
PPU. **Rendering is enabled, the nametable is correct and sprites are
composed -- and the screen is black.**

WHAT MUST FAIL: `test_the_returned_palette_is_restored_byte_for_byte`,
`test_the_returned_sprite_palette_zero_is_restored` and
`test_the_scene_load_runs_at_full_brightness_on_the_direct_path`.

WHAT MUST STILL PASS, AND THIS IS THE WHOLE POINT OF THE CONTROL:

  * `test_every_preserved_field_is_identical_after_one_battle` -- every
    logical return assertion. Map, tile, facing, both camera axes, the
    suppression triple, act_pending, the render mask, party state, entity
    identities and five mapper registers are ALL still correct with the
    screen black. That is why the defect reached an Executive review.
  * `test_repeated_transitions_are_stable` -- it is stable, and black.
  * `EmulatedBattleEntryExit` -- entry is unaffected; the battle itself is
    visibly correct.

A control that broke the logical checks too would have hidden the lesson.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()
a = """        lda trans_was_walk
        bne walked_out
        lda #0
        sta fade_level              ; before load_scene, not after
        jmp no_fade_out
walked_out:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        lda trans_was_walk
        beq no_fade_out             ; DEFECT RESTORED: no brightness reset
                                    ; before the palettes are installed"""
t = t.replace(a, b, 1)

a2 = """        lda trans_was_walk
        beq faded                   ; a direct load is ALREADY at full
                                    ; brightness -- set above, before the
                                    ; palettes were installed
        jsr fade_in
faded:"""
assert t.count(a2) == 1, f"second target not found exactly once ({t.count(a2)})"
b2 = """        lda trans_was_walk
        beq no_fade_in
        jsr fade_in
        jmp faded
no_fade_in:
        ; DEFECT RESTORED: the variable is cleared here, AFTER load_scene has
        ; already installed every palette darkened.
        lda #0
        sta fade_level
faded:"""
t = t.replace(a2, b2, 1)
p.write_text(t)
print("negative control applied: the direct-load path clears fade_level "
      "after the palettes are installed")
