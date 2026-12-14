"""NC19 control B -- EXCESSIVE scene-level far calls per frame.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** The accepted convention is ONE scene-level far call per frame,
plus M2-F.2's conditional scheduler dispatch -- two. Each costs 149 cycles and
four MMC3 writes, and `BANKED_EXECUTION.md` records that ten per frame is not
qualified.

This issues the scene call four times per frame instead of once, which is
sequential rather than nested and therefore invisible to a depth check alone.

Runs with the throwaway worktree as its working directory; apply AFTER
`integrate_sched_e1g.py`.
"""
import pathlib

p = pathlib.Path('src/world/battle_entry.s')
t = p.read_text()
a = """        jsr far_call            ; was `jmp`: a second call follows
        ; ---- the conditional scheduler dispatch ----"""
assert t.count(a) == 1, f"battle_frame dispatch not found exactly once ({t.count(a)})"
t = t.replace(a, """        jsr far_call            ; was `jmp`: a second call follows
        jsr far_call            ; CONTROL: excessive scene-level far calls
        jsr far_call            ; CONTROL
        jsr far_call            ; CONTROL
        ; ---- the conditional scheduler dispatch ----""", 1)
p.write_text(t)
print("NC19 control B applied: four scene-level far calls per frame instead "
      "of one")
