"""Negative control 2: window B is left holding the battle resource bank.

**THE PROPERTY IS DOUBLE-PROTECTED, SO THIS CONTROL REMOVES BOTH GUARDS.** The
first version removed only `world_configure_banks`'s window-B write and the
oracle reported no defect -- correctly, because `battle_restore` restores the
map bank explicitly as well. A control that removes one of two independent
guards proves nothing about the oracle; it proves the other guard works.

That redundancy is deliberate (022-B.2: exploration must not DEPEND on the
battle having been polite), and the consequence for a control is that the
stale-mapping defect is only reachable with both removed. With both gone,
exploration reads battlefield tiles as map data: `world_load_map` takes a
header from bank 6, and the map that renders is whatever those bytes decode to.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

n = 0

p = pathlib.Path("src/world/renderer.s")
t = p.read_text()
a = ("        lda #WORLD_BANK_MAPS\n"
     "        jsr mmc3_set_prg_b          ; bank 1 -> window B ($A000)")
assert t.count(a) == 1, f"renderer anchor not found exactly once ({t.count(a)})"
t = t.replace(a, "        ; NEGATIVE CONTROL: window B is not re-asserted here", 1)
p.write_text(t)
n += 1

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
b = ("        lda #WORLD_BANK_MAPS\n"
     "        jsr mmc3_set_prg_b\n")
assert t.count(b) == 1, f"battle_entry anchor not found exactly once ({t.count(b)})"
t = t.replace(b, "        ; NEGATIVE CONTROL: the battle does not restore window B\n", 1)
p.write_text(t)
n += 1

print(f"negative control applied: both window-B restores removed ({n} sites) -- "
      "exploration now reads the battle resource bank as map data")
