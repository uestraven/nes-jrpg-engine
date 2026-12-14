"""NC19 control B -- EXCESSIVE scene-level far calls per frame.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** The accepted convention is ONE scene-level far call per frame,
plus M2-F.2's conditional scheduler dispatch -- two. Each costs 149 cycles and
four MMC3 writes, and `BANKED_EXECUTION.md` records that ten per frame is not
qualified.

This issues the scene call four times per frame instead of once, which is
sequential rather than nested and therefore invisible to a depth check alone.

Runs with the throwaway worktree as its working directory. **022-E.2 moved
the integration into production source**, so it no longer needs a patch
applied ahead of it -- `src/world/combat_sched.s`, `combat_adapt.s` and
the four production edits are committed.
"""
import pathlib

p = pathlib.Path('src/world/battle_entry.s')
t = p.read_text()
# **ANCHORED ON THE PRODUCTION TEXT, WHICH IS NOT THE FEASIBILITY TEXT.**
# 022-E.2 wrote `may follow` and a capitalised header when the dispatch moved
# into `battle_entry.s` for good; the inherited anchor matched neither and
# would have reported BUILD FAILED an hour into a sweep.
a = """        jsr far_call            ; was `jmp`: a second call may follow

        ; ---- THE CONDITIONAL SCHEDULER DISPATCH ----"""
assert t.count(a) == 1, f"battle_frame dispatch not found exactly once ({t.count(a)})"
t = t.replace(a, """        jsr far_call            ; was `jmp`: a second call may follow
        jsr far_call            ; CONTROL: excessive scene-level far calls
        jsr far_call            ; CONTROL
        jsr far_call            ; CONTROL

        ; ---- THE CONDITIONAL SCHEDULER DISPATCH ----""", 1)
p.write_text(t)
print("negative control applied (NC19-B): four scene-level far calls per "
      "frame instead of one")
