"""Negative control 15: every party member enters ALIVE, whatever their HP.

**THE A16 PATH NO EXISTING CONTROL REACHED.** `break_combat_party_absent`
removes `init_party` entirely, which makes the KO test fail for the wrong
reason -- the slot is never written at all. This breaks only the liveness
DECISION, leaving identity, HP and the six statistics correct, so the model
looks right in every respect except the one bit that says whether a member
at zero HP can act.

NOTHING IN M2-F.1 READS CB_F_ALIVE, so the only thing that can see this is a
test that injects a zero-HP member and asserts the bit. That is exactly what
`test_a_member_at_zero_hp_enters_incapacitated` does, and this control is
what proves it discriminates rather than merely passing.

Runs with the throwaway worktree as its working directory.
"""
import pathlib

p = pathlib.Path('src/world/combat.s')
t = p.read_text()
a = '        lda pty_hp_lo, x\n        ora pty_hp_hi, x\n        beq down\n        lda #CB_F_LIVE | CB_F_ALIVE\n        jmp store_flags'
assert t.count(a) == 1, f"patch target not found exactly once ({t.count(a)})"
t = t.replace(a, '        lda #CB_F_LIVE | CB_F_ALIVE\n        jmp store_flags', 1)
p.write_text(t)
print("negative control applied: a party member at zero HP enters the battle ALIVE")
