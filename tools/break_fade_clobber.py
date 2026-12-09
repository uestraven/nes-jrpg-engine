"""Negative control: restore the fade's register-ownership defect.

Assignment 009's pre-artistic-review correction §2 asks for a control proving
the original defect is detected. The defect: fade_colour counted down in X,
and fade_apply holds its ROM offset in X across the call -- so the `inx` after
it incremented a register fade_colour had just loaded with fade_level, and
entries 2 and 3 of every background palette were staged from the wrong
address.

IT STILL LOOKED LIKE A FADE, which is why blackness and OAM checks missed it
for an entire qualification round. Only comparing palette CONTENTS against the
authored data catches it.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/fade.s")
t = p.read_text()
a = """        pha                         ; the colour
        lda fade_level
        sta tmp7
        pla                         ; the colour, back in A
loop:
        dec tmp7
        bmi finish                  ; every level applied (or there were none)
        cmp #$10
        bcc black                   ; already in the darkest row
        sec
        sbc #$10
        jmp loop
finish:"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ldx fade_level              ; DELIBERATELY WRONG: owns X, which
        beq finish                  ; every caller uses as a palette index
loop:
        cmp #$10
        bcc black
        sec
        sbc #$10
        dex
        bne loop
finish:"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: fade_colour counts down in X again")
