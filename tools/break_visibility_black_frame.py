"""Negative control: a GENUINELY RENDERED BLACK FRAME after a scene load.

ASSIGNMENT 021-C.1 §5. The replacement visibility oracle must "fail against a
deliberate reproduction of the rendering defect it is intended to detect", and
this is that reproduction.

THE DEFECT, RESTORED IN THE PATH THE ORACLE WATCHES. M2-D shipped a black
screen past a passing qualification: `load_scene` installs palettes through
`fade_colour`, so the brightness at the moment of the load decides what is
installed, and clearing `fade_level` afterwards changes the variable without
rewriting the PPU. The original instance was reachable only from the battle
exit -- the one producer of "fade_out, then a direct load" -- and the
diagnostic selector path always had `fade_level` at zero, so the selector
could not exhibit it.

This control makes the selector exhibit it: the direct-load branch sets
`fade_level` to its DARKEST instead of clearing it, so `load_scene` installs
every palette black and `ppu_render_on` then enables rendering over them. The
result is a frame that is **flat AND drawn with the PPUMASK rendering bits
enabled** -- a real rendered black frame, which is precisely what
`shadowOnWhileFlat` was a proxy for and what the proposed oracle measures
directly.

WHAT MUST FAIL: the proposed oracle's `registerOnWhileFlat == 0`.
WHAT MUST ALSO FAIL, and this is worth recording: the inherited oracle's
`became` check, because the destination never becomes non-flat. The inherited
item is therefore not blind to this defect -- its `shadowOnWhileFlat` bound is
the part that is unsound, not the item.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()

a = """        lda #0
        sta fade_level              ; before load_scene, not after
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, """        lda #FADE_MAX_LEVEL         ; DEFECT: install every palette BLACK
        sta fade_level              ; and then enable rendering over them
""", 1)

p.write_text(t)
print("negative control applied: the direct-load path installs black "
      "palettes and enables rendering over them")
