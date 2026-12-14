"""NC31 -- THE INPUT EDGE CONSUMED ONLY WHEN THE GATE REFUSES.

This is the FEASIBILITY arrangement, and 022-E.2's P03 is why production does
not keep it. `pad1_new` is recomputed once per NMI and stays set for a whole
video frame, while the battle loop can complete more than one logical
iteration inside one frame. Clearing it only on the refused path leaves an
ACCEPTED press free to be consumed a second time -- the same defect wearing
the other outcome, so a press could move the phase twice in one frame.

The gate itself is untouched: an unowned stage is still refused, so every
ownership oracle still passes. Only the accepted-edge half changes, which is
what makes this control say something a bypass control cannot.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path("src/world/battle.s")
t = p.read_text()

# The common clear, with its reasoning, goes back onto the refusal arm.
# **REPOINTED BY 022-E.2-R §4.** The gate's unowned branch no longer handles
# START inline: it delegates to `cb_diag_request`, the one definition of all
# three diagnostic transitions. The anchor follows that delegation.
a = """        jsr cb_diag_request
        jmp after_input
ordinary_input:
        jsr bt_input
after_input:"""
n = t.count(a)
assert n == 1, f"the input gate's rejoin was not found exactly once ({n})"
t = t.replace(a, """        jsr cb_diag_request
        lda #0                  ; NC31: consumed ONLY on the refusal
        sta pad1_new
        jmp after_input
ordinary_input:
        jsr bt_input
after_input:""", 1)

# and the production clear on the COMMON path is removed
b = """        lda #0
        sta pad1_new"""
i = t.rindex(b)
t = t[:i] + "        ; NC31: the common-path clear is removed\n" + t[i + len(b):]
p.write_text(t)
print("negative control applied: the input edge is consumed only when the "
      "gate refuses, so an accepted press survives into a later iteration")
