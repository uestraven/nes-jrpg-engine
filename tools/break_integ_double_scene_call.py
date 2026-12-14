"""§4 control: a SECOND bank-4 scene call inside one loop iteration.

Invisible to both other execution assertions by construction: the two calls are
sequential so nesting depth stays 1, and neither is a bank-5 entry so the
phase-sensitive assertion stays satisfied. Only a per-ITERATION count sees it.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.**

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
assert t.count(a) == 1, f"battle_frame dispatch not found once ({t.count(a)})"
t = t.replace(a, """        jsr far_call            ; was `jmp`: a second call may follow
        jsr far_call            ; CONTROL: a SECOND scene call, same iteration

        ; ---- THE CONDITIONAL SCHEDULER DISPATCH ----""", 1)
p.write_text(t)
print("negative control applied: bt_update is far-called twice per loop iteration")
