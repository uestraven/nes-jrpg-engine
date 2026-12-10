"""Negative control: the eastern boundary guard is removed.

Assignment 014-A §6 -- "The negative control must remove the boundary
correction and reproduce the original eight-pixel palette artifact."

`stream_column` refuses a crossing whose streamed world column lies outside
the map. This removes that refusal, so the crossing at the eastern clamp once
again stages world column c0+32 -- one past the end of the map -- into the
aliased physical column, whose attribute quadrant is shared with the leftmost
VISIBLE column. `column_metatile`'s blank path clears `str_partpal` as well as
its own fields, so the valid partner's palette is destroyed too.

WHAT MUST FAIL: `EmulatedClampedCameraPalettes`, with 26 wrong displayed
regions at screen x 8 -- palette 0 where the river wants 1 -- and the Mesen
`world-clamp` item's rendered left-edge check.

WHAT MUST STILL PASS, AND THIS IS THE DISCRIMINATING HALF:

  * every UNCLAMPED attribute and tile test, including
    `EmulatedWorldAttributePalettes` and `EmulatedWorldNametableTiles`. The
    guard fires at one camera position and nowhere else, so a control that
    broke the unclamped cases would not show that.
  * the tile oracles even at the clamp. The defect is palette-only; the
    skipped column is inside the 8-pixel mask.
  * the map-4 oracles and the stability runs, which never clamp -- and which
    is exactly why this went unnoticed for four milestones.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/stream.s")
t = p.read_text()
a = """        lda tmp0
        cmp map_width
        bcc column_in_map
column_off_map:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        lda tmp0
        cmp map_width
        bcc column_in_map
        ; DELIBERATELY REMOVED: fall through into the guard's body and then on
        ; into the streaming path, so an out-of-map column is staged again.
        jmp column_in_map
column_off_map:"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the eastern boundary guard no longer refuses "
      "an out-of-map column")
