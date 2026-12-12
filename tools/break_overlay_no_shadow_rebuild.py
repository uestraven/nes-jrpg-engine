"""Negative control 5: reconstruction stops rebuilding the attribute mirror.

`stream_prepare_scene`'s `copy_mirror` loop is removed, so `attr_mirror`'s 128
bytes keep whatever the battle left in them while `attr_shadow`'s 128 are
rebuilt correctly.

WHY THE MIRROR AND NOT THE SHADOW. The mirror is "what VRAM is KNOWN to hold",
and the skip-if-unchanged test compares the shadow against it. A mirror full of
the battle's pattern makes that comparison answer "already sent" for bytes that
were never sent, so later attribute writes are SKIPPED and the palette error is
permanent -- the same mechanism that made an unaligned attribute byte
unrepairable in M1-C.

WHAT MUST FAIL:
  * `tools/qualify_overlay_reconstruction.py` -- attr_mirror 0 of 128
  * `test_the_attribute_shadow_is_rebuilt_after_every_transition`, which
    asserts the two halves are equal after a load

WHAT MUST STILL PASS: the battle scene entire. Nothing about the battle is
wrong; the defect is in the return.

THIS CONTROL IS UNCONDITIONAL rather than return-specific. §12 sketched it as
"on a returning load only", which would need a flag to distinguish a returning
load from a boot load, and §4.5 forbids adding machinery to make a test
convenient. The must-pass set carries the discrimination instead.

Runs with the throwaway worktree as its working directory.
"""
import pathlib
import re

p = pathlib.Path("src/world/stream.s")
t = p.read_text()

m = re.search(r"\ncopy_mirror:\n(.*?)\n(\w+:|\.endproc)", t, re.S)
assert m, "copy_mirror loop not found"
body = m.group(1)
assert "attr_mirror" in body, f"unexpected copy_mirror body: {body[:200]}"
t = t[:m.start(1)] + \
    "        ; DEFECT: attr_mirror is no longer reconstructed." + \
    t[m.end(1):]

p.write_text(t)
print("negative control applied: stream_prepare_scene no longer copies "
      "attr_shadow into attr_mirror")
