"""Negative control 16: the HP copy runs BACKWARDS, into persistent state.

**THE A15 DIRECTION NO EXISTING CONTROL REACHED.** Every other test compares
`cb_*` against `pty_*`, which is SYMMETRIC: it passes equally whether the
model was derived from the party or the party was overwritten to match the
model. Nothing in the suite distinguished the two until
`EmulatedCombatPartyPersistence` was added, and this is what proves that test
discriminates.

The defect reverses the direction of the HP copy. `cb_hp_*` keeps whatever
exploration left in the overlay and the PERSISTENT array is overwritten with
it -- so the two still agree, every symmetric comparison still passes, and
the player's saved HP is gone.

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
a = '        lda pty_hp_lo, x\n        sta cb_hp_lo, x\n        lda pty_hp_hi, x\n        sta cb_hp_hi, x'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
b = '        lda cb_hp_lo, x\n        sta pty_hp_lo, x\n        lda cb_hp_hi, x\n        sta pty_hp_hi, x'
assert len(a.replace(" ","").replace("\n","")) or True
t = t.replace(a, b, 1)
p.write_text(t)
print("negative control applied: the HP copy runs backwards, overwriting persistent party HP")
