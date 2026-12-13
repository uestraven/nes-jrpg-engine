"""Negative control 1: the battle maps the WRONG bank into window B.

Instead of BATTLE_BANK_RES it maps WORLD_BANK_MAPS, so every read of a
relocated battle resource returns MAP data. The scene still composes -- it
reads plausible bytes and draws plausible tiles -- which is exactly why the
oracle has to assert the BANK and not merely that something rendered.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle_entry.s")
t = p.read_text()
a = '        lda #BATTLE_BANK_RES\n        jsr mmc3_set_prg_b'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda #WORLD_BANK_MAPS\n        jsr mmc3_set_prg_b', 1)
p.write_text(t)
print("negative control applied: window B now holds the MAP bank throughout the battle")
