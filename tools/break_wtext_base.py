"""Negative control: the font's tile-index base is wrong.

ASSIGNMENT 018 §8, first control. The production font lives at tile 128 and
`wtext_write` adds `WTEXT_TILE_BASE` to every character; the diagnostic ROM's
own renderer adds nothing, because its font is at tile 0. This removes the
base, which is exactly the mistake §9 of assignment 017 warned M2-B about.

WHAT MUST FAIL: every rendered-text comparison. `support.wtext_expected`
computes the tile from the documented contract, so a renderer that drew
`ascii - 32` would produce 33 where 161 is required for 'A'. In particular
`EmulatedProductionText.test_alphabetic_text` and
`test_forced_blank_initialization`.

AND IT WOULD RENDER THE TILESET. Tiles 0..62 are the world's own metatile
graphics, so text drawn with no base appears as grass, water and roof
fragments -- which is why the font base is a correctness matter and not a
cosmetic one.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * `EmulatedProductionTextLimits` in full. The range checks are about
    coordinates, not glyphs, and a control that broke them too would not
    separate the two concerns.
  * the queue tests: a wrong tile index is still a legal 16-byte run, so the
    budget behaviour is unchanged.
  * every test of the PRODUCTION ROM, which draws no text.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/wtext.s")
t = p.read_text()
a = """        clc
        adc #WTEXT_TILE_BASE        ; THE PRODUCTION BASE, not 0"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY REMOVED: the production tile base. The renderer now
        ; uses the diagnostic encoding, which addresses the TILESET.
        clc
        adc #0"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: wtext_write no longer adds the font's tile "
      "base")
