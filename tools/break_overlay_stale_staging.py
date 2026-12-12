"""Negative control 6: stale staging data is consumed after restoration.

`stream_prepare_scene` sets `str_staged` NON-ZERO instead of clearing it, so
after a battle return `attr_track_owner` believes `attr_stage` and
`attr_stage_part` hold a real staged column -- when in fact they hold whatever
the battle's working memory left there.

THIS IS THE DEFECT THE OVERLAY MAKES REACHABLE, and `ram_world.s` already
describes its signature from the other direction: "a scene load leaves the
staging arrays zeroed, and a spurious rewrite from them clobbers NINE
attribute bytes of a freshly drawn scene -- measured as 15 wrong palette
fields and 9 extra $2007 writes per scene load." With the overlay in place the
arrays hold battle data rather than zeroes, so the same spurious rewrite writes
arbitrary palettes.

WHAT MUST FAIL:
  * `tools/qualify_overlay_reconstruction.py` -- str_staged non-zero after
    reconstruction
  * `test_the_staging_arrays_are_invalidated_not_merely_left`

WHAT MUST STILL PASS: the non-scrolling cases. A 16x15 map never streams a
column, so `attr_stage` is never consulted there however the flag reads -- the
same asymmetry §7 of the 021-A assessment measured, and the reason a
scrolling map is mandatory in the lifecycle matrix.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/stream.s")
t = p.read_text()

proc = t.index(".proc stream_prepare_scene")
end = t.index(".endproc", proc)
head = t[proc:end]
a = "        sta str_staged\n"
assert head.count(a) == 1, \
    f"str_staged clear not found exactly once in stream_prepare_scene " \
    f"({head.count(a)})"
patched = head.replace(a, "        lda #$FF        ; DEFECT: claim the "
                          "staging arrays are real\n        sta str_staged\n",
                       1)
t = t[:proc] + patched + t[end:]

p.write_text(t)
print("negative control applied: stream_prepare_scene marks the staging "
      "arrays valid, so a battle's data is consumed after restoration")
