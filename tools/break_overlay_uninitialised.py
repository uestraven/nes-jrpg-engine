"""Negative control 9: battle-specific overlay contents are never initialised.

The battle-side writer's WRITE pass is removed and its READ pass is kept, so
the consumer reads 288 bytes it never wrote -- which is exactly what a battle
subsystem would do if it assumed the overlay arrived zeroed.

§7's MANDATORY CLARIFICATION: "Control 9 must be exercised through the
qualification-only battle consumer. Do not create functional combat merely to
provide a consumer." That is what this does: the existing fixture writer is the
consumer, and nothing resembling combat is added.

WHY IT DISCRIMINATES. The overlay does NOT arrive zeroed -- it arrives holding
exploration's attribute machinery: `attr_shadow`'s 128 bytes of real palette
data, `attr_mirror`'s copy, and whatever the last streamed column staged. So
the read pass finds the exploration data instead of the pattern it expects and
reports mismatches through its own result block.

WHAT MUST FAIL: the fixture's write/read verification -- the probe's own
mismatch count, and the test that recomputes the expected pattern
independently.

WHAT MUST STILL PASS: every production test. The production ROM has no
battle-side consumer at all, so nothing there changes.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/overlay_probe.s")
t = p.read_text()

# Both write chunks, constant and address-dependent, between the index
# bookkeeping and the `verify:` label.
start = t.index("        ; ---- the write pass ----")
end = t.index("verify:")
removed = t[start:end]
assert removed.count("sta bov_base") == 4, \
    f"expected four stores in the write pass, found " \
    f"{removed.count('sta bov_base')}"
t = t[:start] + """        ; DEFECT: no write pass. The consumer reads 288 bytes it never
        ; initialised, on the assumption that the overlay arrives zeroed.
        lda tmp0
        cmp #OVP_PATTERNS - 1
        beq :+
        tax
        lda ovp_pattern, x
        sta tmp2
:
""" + t[end:]

p.write_text(t)
print("negative control applied: the battle-side consumer reads the overlay "
      "without initialising it")
