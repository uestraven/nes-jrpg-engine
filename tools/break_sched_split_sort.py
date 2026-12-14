"""Scheduler control S6: construction and sorting split across invocations.

The obvious way to shorten the SORT crossing, and the reason F13 exists.
`do_sort` builds `cb_order` and sorts it in ONE invocation; this control
returns between the two, so the frame boundary falls on a built-but-unsorted
order.

`do_select` reads `cb_order` without knowing which it is looking at, so the
turn order becomes slot order -- a correct-looking battle in which the fastest
combatant does not go first.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """.proc do_sort
        jsr build_order
        jsr sort_order
        lda #ST_SELECT
        sta cb_turn             ; cursor 0
        sec
        rts
.endproc"""
assert t.count(a) == 1, f"do_sort not found exactly once ({t.count(a)})"
# Bit 3 of the cursor nibble is free at stage 2 (the cursor is unused there),
# so the split needs no new storage -- which is exactly why it is tempting.
t = t.replace(a, """.proc do_sort
        lda cb_turn
        and #$0F
        bne finish              ; second visit: sort what was built
        jsr build_order
        lda #ST_SORT | 1
        sta cb_turn             ; CONTROL: a built, UNSORTED order is visible
        sec
        rts
finish: jsr sort_order
        lda #ST_SELECT
        sta cb_turn             ; cursor 0
        sec
        rts
.endproc""", 1)
p.write_text(t)
print("scheduler control applied: do_sort returns between building and "
      "sorting, exposing a partial order at a frame boundary")
