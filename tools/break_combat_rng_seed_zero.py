"""Negative control 13: the combat RNG is seeded with zero.

A zero LFSR state is a FIXED POINT: every draw returns zero for ever, so
every "random" outcome in the battle is the same one. Nothing about the
scene looks wrong, and with no mechanic drawing yet nothing would until
M2-F.2.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        lda #<CB_RNG_SEED_LO16\n        sta rng_state + 0\n        lda #>CB_RNG_SEED_LO16\n        sta rng_state + 1\n        lda #<CB_RNG_SEED_HI16\n        sta rng_state + 2\n        lda #>CB_RNG_SEED_HI16\n        sta rng_state + 3'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda #0\n        sta rng_state + 0\n        sta rng_state + 1\n        sta rng_state + 2\n        sta rng_state + 3', 1)
p.write_text(t)
print("negative control applied: rng_state is seeded with zero, a fixed point")
