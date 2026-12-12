"""Negative control: a TRANSIENT black frame that recovers.

ASSIGNMENT 021-C.2 §4. The corrected visibility oracle must detect "a
transient one-frame rendering defect, rather than only a destination that
remains permanently black", and this is the narrowly scoped variant that
demonstrates it.

THE DIFFERENCE FROM `break_visibility_black_frame.py`. That control leaves the
destination black forever, so the inherited `became` and `lateFlat` checks fail
too and the result does not isolate the new assertion. This one RECOVERS: the
palettes are installed black, rendering is enabled over them for a frame, and
then the real palettes are queued. The destination becomes visible and stays
visible, so `became` passes and `lateFlat` is zero -- and ONLY the
register-based criterion fires.

HOW. On the diagnostic selector's direct-load branch:

  * `fade_level` is set to its DARKEST instead of cleared, so `load_scene`
    installs every palette black -- the M2-D black-return mechanism;
  * `load_scene` ends by ENABLING RENDERING, so the next frame is drawn, with
    rendering on, over black palettes;
  * one `wait_frame` lets exactly that frame complete;
  * `fade_level` is cleared and `fade_apply` QUEUES the real palettes, which
    the next vertical blank installs, so the picture appears.

`fade_apply` is used rather than `world_load_palettes` because it goes through
`stream_queue_bytes` and is therefore safe to call with rendering enabled --
invariant 4. A control that violated the queue contract as well would be
demonstrating two things at once.

WHAT MUST FAIL: `visibility: pass N ... completed flat frame(s) were drawn
with the PPUMASK rendering bits enabled`, and nothing else.
WHAT MUST STILL PASS: `became`, `lateFlat`, `demo_redraw`, `mapChanged`,
`missed_count` and the fade-level check -- because the defect is transient and
the destination really does arrive.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/demo.s")
t = p.read_text()

a = """        lda #0
        sta fade_level              ; before load_scene, not after
        jmp no_fade_out
"""
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, """        lda #FADE_MAX_LEVEL         ; DEFECT: install every palette BLACK,
        sta fade_level              ; then let one frame render over them
        jmp no_fade_out
""", 1)

b = """        jsr load_scene
"""
assert t.count(b) == 1, f"second target not found exactly once ({t.count(b)})"
t = t.replace(b, """        jsr load_scene

        ; DEFECT, CONTINUED: exactly one completed frame is drawn with
        ; rendering ENABLED over the black palettes, and then the real ones
        ; are queued so the destination recovers. `fade_apply` queues through
        ; stream_queue_bytes, so this is safe with rendering on.
        jsr wait_frame
        lda #0
        sta fade_level
        jsr fade_apply
""", 1)

p.write_text(t)
print("negative control applied: one frame renders black with rendering "
      "enabled, then the destination recovers")
