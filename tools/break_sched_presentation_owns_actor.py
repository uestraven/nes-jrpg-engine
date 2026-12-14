"""Scheduler control S5: the presentation writes `act_actor` as well.

The ownership split is the FIRST step of §3's structural freshness argument:
`act_actor` is scheduler-owned, `anm_subject` is presentation-owned, and a
stale claim cannot match because the presentation cannot move the target.

This control gives bank 4 the extra write -- one `sta act_actor` on the
publication edge, the single most plausible "helpful" addition, since the
value it writes is the actor it just finished and therefore looks correct.
With it applied a publication can match a claim the scheduler never made, and
the freshness argument collapses at step 1.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """playing:
        dec pres_left
        bne done                ; still animating
        ; ---- the single publication point ----
        lda pres_actor
        sta anm_subject
"""
assert t.count(a) == 1, f"publication point not found exactly once ({t.count(a)})"
t = t.replace(a, """playing:
        dec pres_left
        bne done                ; still animating
        ; ---- the single publication point ----
        lda pres_actor
        sta anm_subject
        sta act_actor           ; CONTROL: a field the presentation must not own
""", 1)
p.write_text(t)
print("scheduler control applied: the presentation writes act_actor, so a "
      "claim can match a selection that never happened")
