"""§4 control: a SECOND bank-4 scene call inside one loop iteration.

Invisible to both other execution assertions by construction: the two calls are
sequential so nesting depth stays 1, and neither is a bank-5 entry so the
phase-sensitive assertion stays satisfied. Only a per-ITERATION count sees it.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.**

Runs with the throwaway worktree as its working directory; apply AFTER
`integrate_sched_e1g.py`.
"""
import pathlib

p = pathlib.Path('src/world/battle_entry.s')
t = p.read_text()
a = """        jsr far_call            ; was `jmp`: a second call follows
        ; ---- the conditional scheduler dispatch ----"""
assert t.count(a) == 1, f"battle_frame dispatch not found once ({t.count(a)})"
t = t.replace(a, """        jsr far_call            ; was `jmp`: a second call follows
        jsr far_call            ; CONTROL: a SECOND scene call, same iteration
        ; ---- the conditional scheduler dispatch ----""", 1)
p.write_text(t)
print("control applied: bt_update is far-called twice per loop iteration")
