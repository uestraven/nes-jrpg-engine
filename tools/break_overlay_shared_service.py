"""Negative control 7: a shared service reads the overlay while the battle
owns it.

`stream_queue_bytes` -- which the battle reaches on every queued text update,
through `wtext_emit` -- is made to read `bov_base` and fold it into nothing.
The read is harmless arithmetically and changes no behaviour at all.

WHY THIS IS THE SHAPE THAT MATTERS. §9 of the architectural assessment warns
that "a routine located in an exploration module is not necessarily
exploration-exclusive", and `stream_queue_bytes` is the example: it lives in
`stream.s`, the overlay's owning module, and the BATTLE calls it. A shared
service that read overlaid storage would be reading exploration's state while
the battle owns those bytes, and nothing about the output would look wrong.

WHAT MUST FAIL: `tools/qualify_overlay_ownership.py`, which classifies the
access by phase and by side -- the program counter is outside
`overlay_probe.o`'s extent, so it is an exploration-side access during the
battle: INCOMPATIBLE ACCESS.

WHAT MUST STILL PASS: everything else, including the exploration tests, where
the same read is legitimate because exploration owns the bytes. The asymmetry
IS the finding.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/stream.s")
t = p.read_text()

a = """.proc stream_queue_bytes
        lda ppubuf_len"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, """.proc stream_queue_bytes
        ; DEFECT: a shared service reads overlaid storage. Harmless
        ; arithmetically; an ownership violation during a battle.
        lda bov_base
        and #0
        lda ppubuf_len""", 1)

p.write_text(t)
print("negative control applied: stream_queue_bytes reads the overlay, so a "
      "shared service touches it while the battle owns it")
