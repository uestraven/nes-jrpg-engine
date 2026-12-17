#!/usr/bin/env python3
"""024-E-R2 §B -- THE PAINT TAKES THE BUDGET BEFORE THE TEXT DOES.

`bt_enemy_tick` runs after every text writer and only on a frame whose
`ppubuf_len` is still zero. This moves it to the TOP of `bt_update`'s draw
section and drops the gate, so a 30-byte GRUB paint precedes a 66-byte menu
column or an 84-byte status panel.

**`stream_queue_bytes` REFUSES A COMMAND WHOLE**, so the consequence is not a
truncated paint -- it is a menu row or a status field that does not appear at
all, and the engine's own `wtext_refused` counter is the oracle. The animation
itself is unaffected and every one of its claims still holds.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

GATE = """        lda ppubuf_len
        bne drawn
        lda bt_flags
        and #BT_F_CURSOR"""
MOVED = """        jsr bt_enemy_tick           ; NC: before every text writer
        lda bt_flags
        and #BT_F_CURSOR"""
LATE = """        jsr bt_enemy_tick
        jsr bt_compose"""
WITHOUT = """        jsr bt_compose"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
for a in (GATE, LATE):
    n = t.count(a)
    assert n == 1, f"a patch target was not found exactly once ({n})"
t = t.replace(GATE, MOVED, 1).replace(LATE, WITHOUT, 1)
# and the tick's own empty-frame gate goes with it
TICK = """        lda ppubuf_len
        bne done                    ; a text update owns this frame's budget
        lda anm_eleft"""
assert t.count(TICK) == 1, "the tick's own gate moved"
t = t.replace(TICK, """        lda anm_eleft""", 1)
p.write_text(t)
print("negative control applied: the enemy paint outranks the text")
