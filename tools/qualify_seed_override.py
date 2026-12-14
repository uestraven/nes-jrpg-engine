"""022-E.2 §7.3 -- the DETERMINISTICALLY SEEDED qualification build.

Defines `CB_QUALIFY_SEED` so the module's `.ifdef` block is assembled. The
production counterpart of `integrate_sched_e1g_qualify.py`, which also had to
apply the isolated integration first; 022-E.2 moved the integration into
committed production source, so this does one thing.

**THE DEFINE IS A BUILD-TIME ASSEMBLER SYMBOL, NOT A RUNTIME FLAG.** The
ordinary build does not define it and the override's instructions are absent
from its ROM entirely; there is no byte in either ROM that selects between the
two paths, so nothing a running game could set. `HostSchedulerDiscipline.
test_the_qualification_override_is_an_assembler_symbol` asserts the module
never defines it itself.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/combat_sched.s")
t = p.read_text()
a = '        .include "world.inc"\n'
assert t.count(a) == 1, f"include not found exactly once ({t.count(a)})"
t = t.replace(
    a, "CB_QUALIFY_SEED = 1     ; QUALIFICATION VARIANT: the seed override\n" + a,
    1)
assert ".ifdef CB_QUALIFY_SEED" in t, "the override block is absent from the module"
p.write_text(t)
print("qualification variant: CB_QUALIFY_SEED defined; the deterministic "
      "seed override is assembled")
