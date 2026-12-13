"""Negative control 2: window B is left holding the battle resource bank after the return.

`world_configure_banks` is the one place exploration re-asserts its banks,
and this removes its window-B write. The battle's explicit restore in
`battle_restore` is left alone deliberately: the point of the control is that
exploration must not DEPEND on the battle having been polite.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/renderer.s")
t = p.read_text()
a = '        lda #WORLD_BANK_MAPS\n        jsr mmc3_set_prg_b          ; bank 1 -> window B ($A000)'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        ; NEGATIVE CONTROL: window B is not re-asserted here', 1)
p.write_text(t)
print("negative control applied: world_configure_banks no longer maps the map bank into window B")
