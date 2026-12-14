"""Scheduler control S10: the discard returns without consuming the edge.

The obvious way to write a discard -- return early and do nothing -- and it is
wrong for one reason: `pad_prev` is not updated, so the edge is still an edge
on the next interactive frame. A button held across a phase boundary then
confirms the moment the boundary is crossed, which is a stale confirmation
replay: the player pressed A during a round's construction and the first
actor's command is chosen for them.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """        lda tmp4
        and #(PAD_A | PAD_B | PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)
        beq done
        inc in_discard

done:   lda pad_cur
        sta pad_prev            ; the edge is consumed either way
        rts"""
assert t.count(a) == 1, f"discard tail not found exactly once ({t.count(a)})"
t = t.replace(a, """        lda tmp4
        and #(PAD_A | PAD_B | PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)
        beq done
        inc in_discard
        rts                     ; CONTROL: return without consuming the edge

done:   lda pad_cur
        sta pad_prev
        rts""", 1)
p.write_text(t)
print("scheduler control applied: a discarded edge is left intact and replays "
      "on the next interactive frame")
