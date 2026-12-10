"""Negative control: the bank sequence is traversed by arithmetic.

Assignment 014 §9 -- "negative controls for incorrect bank selection".

This replaces the generated bank TABLE lookup with the increment-by-two the
feasibility investigation proposed and the architect rejected. The approved
sequence is 0, 8, 10, 12 and it is NOT an arithmetic progression: units 2-3
are MMC3 R1's window and units 4-7 are the sprite set and its reservation, so
adding two walks straight into them.

WHAT MUST FAIL: the Mesen water qualification's "every background byte outside
the animated tiles must be identical across animation banks" check, because
bank 2 maps R1's window -- 2 KiB of zeros -- into the background pattern
table, so EVERY tile goes blank. The scene-load reset check fails too, because
the mapped pattern is then not one of the animation frames.

WHAT MUST STILL PASS: the cost measurements. The defect is a wrong VALUE, not
a wrong amount of work, and a control that also changed the timing would not
isolate bank selection.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/water.s")
t = p.read_text()
a = """        and #WATER_FRAME_MASK
        tax
        lda water_banks, x
        rts"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY WRONG: the sequence is traversed by arithmetic
        ; instead of by table lookup, so the second frame selects CHR unit 2
        ; -- R1's unused window -- and blanks the whole background.
        and #WATER_FRAME_MASK
        asl a
        rts"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: the bank sequence is computed, not looked up")
