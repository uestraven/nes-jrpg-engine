"""Scheduler control S2: the dispatcher's anonymous-label control flow.

The defect as it was first written. ca65's anonymous labels are FILE-scoped,
not `.proc`-scoped, so a `bne :+` with no further `:` in the routine resolves
to the next one ANYWHERE LATER IN THE FILE -- here, inside `do_init`. It
assembles with no diagnostic.

Every stage-3 invocation then restarts the round: the order is rebuilt from
sentinels and no actor is ever published, so the machine cycles
INIT -> ROLL -> SORT -> SELECT -> ROLL without end.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """        bcc not_active
        clc                     ; stage 4: presentation owns the frame
        rts
not_active:
        cmp #ST_INIT
        bne try_roll
        jmp do_init
try_roll:
        cmp #ST_ROLL
        bne try_sort
        jmp do_roll
try_sort:
        cmp #ST_SORT
        bne stage_select
        jmp do_sort
stage_select:
        jmp do_select"""
b = """        bcc :+
        clc                     ; stage 4: presentation owns the frame
        rts
:       cmp #ST_INIT
        bne :+
        jmp do_init
:       cmp #ST_ROLL
        bne :+
        jmp do_roll
:       cmp #ST_SORT
        bne :+
        jmp do_sort
        ; stage 3
        jmp do_select"""
assert t.count(a) == 1, f"named dispatch not found exactly once ({t.count(a)})"
t = t.replace(a, b, 1)
p.write_text(t)
print("scheduler control applied: the dispatcher uses anonymous labels and "
      "stage 3 branches out of the routine")
