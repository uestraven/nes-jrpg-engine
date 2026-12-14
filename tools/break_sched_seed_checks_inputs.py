"""Scheduler control S7: the non-zero fallback tests the INPUTS, not the state.

The plausible alternative, and the one a reader reaches for first: if all the
entropy inputs are zero, install the literal seed. It is cheaper by a byte and
reads as equivalent.

It is not equivalent. Solving the four mixing equations shows **256 input
combinations assemble to a zero state and 255 of them have non-zero inputs** --
`frame_count` high = 0, player y = 0, player x = `frame_count` low =
`demo_map`. An input-conditioned fallback passes all 255 straight through to a
zero generator state, which is a fixed point of xorshift32: the battle deals
the same order forever and nothing downstream can tell.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """        ; ---- the deterministic non-zero fallback ----
        ; Tested on the ASSEMBLED STATE, not on the inputs.
        lda rng_state + 0
        ora rng_state + 1
        ora rng_state + 2
        ora rng_state + 3
        bne ok"""
assert t.count(a) == 1, f"fallback test not found exactly once ({t.count(a)})"
t = t.replace(a, """        ; ---- the deterministic non-zero fallback ----
        ; CONTROL: tested on the INPUTS instead of the assembled state.
        lda seed_fc_lo
        ora seed_fc_hi
        ora seed_map
        ora seed_px
        ora seed_py
        bne ok""", 1)
p.write_text(t)
print("scheduler control applied: the seed fallback tests the inputs, so 255 "
      "of 256 zero-producing combinations pass through")
