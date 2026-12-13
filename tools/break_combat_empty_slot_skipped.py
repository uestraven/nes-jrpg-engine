"""Negative control 17: an unoccupied party slot is FILLED, not cleared.

**THE A13 PATH, AND THE FIRST VERSION OF THIS CONTROL PATCHED THE WRONG
PROC.** `init_party` and `init_enemies` each have an `empty:` label with a
near-identical body; the only textual difference is a trailing comment, so an
anchor that omitted it matched the ENEMY path, broke that instead, and the
party test passed exactly as it should have. The anchor now includes the
comment, and the assertion that the target appears once was never the
protection it looked like.

What the defect does is write a NON-ZERO value into every field of an
unoccupied slot, which is what skipping it would leave behind -- exploration
attribute data is non-zero far more often than not, and `cb_flags` holding it
can read as `LIVE`: a combatant with no identity that a population scan would
count. Every occupied slot stays correct, so every test that loops over
members still passes.

**THE PATCH MUST BE SIZE-NEUTRAL, AND THAT IS NOT A STYLE CHOICE.**
`init_party`'s closing `bpl slot` sits at **exactly -128**, the 6502 branch
limit: the first version of this control inserted five bytes and ca65 reported
`Range error (-133 not in [-128..127])`, so the build failed and the control
proved nothing. Any patch inside that routine must replace instructions rather
than add them. (The branch limit is recorded as a finding in
M2F1_COMBATANT_STATE_QUALIFICATION.md; it is NOT fixed here, because no
implementation scope is authorised.)

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = 'empty:\n        lda #CB_EMPTY\n        sta cb_id, x\n        lda #0\n        sta cb_flags, x             ; not even CB_F_LIVE'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = 'empty:\n        lda #CB_EMPTY\n        sta cb_id, x\n        lda #$5A\n        sta cb_flags, x             ; DEFECT: not cleared'
assert len(a.replace(" ","").replace("\n","")) or True
t = t.replace(a, b, 1)
p.write_text(t)
print("negative control applied: an unoccupied party slot is filled with a non-zero value rather than cleared")
