"""Scheduler control S9: environment-only recomposition resets the round too.

The "just be safe" error. An environment change repaints the battlefield; the
combatants and the scheduling state are untouched by it. Falling through to the
fresh-round arm looks defensive and silently discards the order, the cursor,
the published actor and every ACTED bit -- so a battle restarts its round every
time the environment is recomposed, and the combatant in mid-playback loses its
turn.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
a = """        lda bt_flags
        and #BT_F_NEWFORM
        beq env_only            ; set without NEWFORM: environment only"""
assert t.count(a) == 1, f"env arm not found exactly once ({t.count(a)})"
t = t.replace(a, """        lda bt_flags
        and #BT_F_NEWFORM
        nop                     ; CONTROL: the env-only branch is gone
        nop""", 1)
p.write_text(t)
print("scheduler control applied: environment-only recomposition falls "
      "through to the fresh-round arm")
