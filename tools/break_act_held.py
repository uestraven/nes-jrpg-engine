"""Negative control: A is read as HELD instead of newly pressed.

Assignment 012 §4 -- "Use a newly pressed button rather than continuous
held-button activation. One deliberate press must produce at most one
interaction."

`interact_update` reads `pad1_new`, which input_poll computes in the NMI as
the rising edge. This reads `pad1` instead, so every frame the button is down
dispatches again.

THIS CHANGES EFFECTIVE BEHAVIOUR: `test_a_held_button_dispatches_exactly_once`
holds A for 60 frames and counts publications; it goes from 1 to roughly 60.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("src/world/interact.s")
t = p.read_text()
a = """        lda pad1_new
        and #PAD_A
        beq done"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """        ; DELIBERATELY WEAKENED: pad1 instead of pad1_new, so a held
        ; button dispatches on every frame it is down.
        lda pad1
        and #PAD_A
        beq done"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: A is read as held, not newly pressed")
