"""022-E.1 §5 build B -- the DETERMINISTICALLY SEEDED qualification build.

Applies the same integration as `integrate_sched_e1g.py` and then defines
`CB_QUALIFY_SEED`, so the module's `.ifdef` block is assembled.

**THE DEFINE IS A BUILD-TIME ASSEMBLER SYMBOL, NOT A RUNTIME FLAG.** Build A
does not define it and the override instructions are absent from its ROM
entirely; there is no byte in either ROM that selects between the two paths,
so nothing a running game could set.

Runs with the throwaway worktree as its working directory.
"""
import pathlib
import runpy
import sys

HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
a = '        .include "world.inc"\n'
assert t.count(a) == 1, f"include not found exactly once ({t.count(a)})"
t = t.replace(a, "CB_QUALIFY_SEED = 1     ; BUILD B: the qualification override\n" + a, 1)
assert ".ifdef CB_QUALIFY_SEED" in t, "the override block is absent from the module"
p.write_text(t)
print("build B: CB_QUALIFY_SEED defined; the deterministic seed override is "
      "assembled")
