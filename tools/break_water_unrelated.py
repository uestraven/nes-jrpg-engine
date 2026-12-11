"""Negative control: an animation bank changes an UNRELATED tile.

Assignment 014 §9 -- "negative controls for ... modified unrelated graphics".

The asset compiler emits each animation bank as a byte-for-byte copy of frame
0 with only the three water tiles replaced, and `verify_animation_banks` reads
the finished CHR image back to prove it. This patch makes the emitter corrupt
one byte of `grass_a` -- tile index 1, nowhere near water -- in every
animation bank.

WHAT MUST FAIL: the compiler's own `verify_animation_banks`, at BUILD time,
naming the offending offset and tile index. That is the point: the check is
meant to make this unbuildable rather than merely detectable afterwards. If
the build is forced past it, the Mesen qualification's unrelated-byte digest
fails too.

WHAT MUST STILL PASS: nothing needs to -- a build failure is the correct
outcome, and the control exists to prove the check is not vacuous.

Runs with the throwaway worktree as its working directory; asserts its target
exists before patching.
"""
import pathlib

p = pathlib.Path("tools/gen_world_assets.py")
t = p.read_text()
a = """            for index, pattern in sorted(patch.items()):
                at = index * TILE_BYTES
                window[at:at + TILE_BYTES] = pattern"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = """            for index, pattern in sorted(patch.items()):
                at = index * TILE_BYTES
                window[at:at + TILE_BYTES] = pattern
            # DELIBERATELY WRONG: corrupt one byte of grass_a, tile index 1,
            # which the animation has no business touching.
            window[1 * TILE_BYTES] ^= 0xFF"""
p.write_text(t.replace(a, b, 1))
print("negative control applied: animation banks also modify grass_a")
