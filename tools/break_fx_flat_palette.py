#!/usr/bin/env python3
"""BPI-002 -- EVERY ELEMENT IS DRAWN IN ONE PALETTE.

BPI05's elemental distinction is a per-sprite palette selected from the
element, because colour 2 is $27 in all four sprite palettes and colour 1 is
the only entry that differs. This pins the palette to a constant, so fire, ice
and the neutral families all render identically.

**NOTHING ABOUT THE SHAPES CHANGES.** Every family draws its own artwork, its
own cell count, its own offsets and all of its frames; the burst is still a
burst and the slash is still a slash. What is lost is the only axis that tells
one spell from another, which is what BPI05 asks for -- so an oracle that
checks that an effect appeared, or that it is the right shape, passes
completely.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        lda bt_fx_elem_pal, x
        sta tmp6                        ; BPI05: the element IS the colour"""
# **A LITERAL, NOT `BT_ICON_PALETTE`.** That constant is emitted to the DATA
# include, which only `battle.s` may include -- the first version of this
# control used it and the build was refused with "Symbol 'BT_ICON_PALETTE' is
# undefined", which reports as BUILD FAILED and proves nothing about the
# oracle. 3 is a real sprite palette that no element the content applies maps
# to, so both the fire oracle and the neutral one see the wrong colour.
BROKEN = """        lda #3                          ; NC: one palette for every element
        sta tmp6"""

p = pathlib.Path("src/world/battle_fx.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the element palette lookup was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: every element shares one palette")
