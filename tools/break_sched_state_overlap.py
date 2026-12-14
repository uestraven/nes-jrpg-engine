"""Scheduler control S3: the state stand-ins overlap the code image again.

The defect as it was first written. The prototype links into RAM at $0200 and
its image reaches $0615; the stand-ins sat at $0600, so `init_one` ran off its
own end into `cb_flags` -- which the driver fills with flag bytes -- and the
verification CPU raised on an undocumented opcode.

A RAM-linked prototype has ONE segment, so there is no segment boundary for
ld65 to check and nothing but arithmetic between a stand-in and the code.

Runs with the throwaway worktree as its working directory.
"""
import pathlib
import re

p = pathlib.Path('evidence/m2f2-feasibility/scheduler_e1g.s')
t = p.read_text()
moved = 0
for name in ("cb_flags", "cb_eagi", "cb_init", "cb_tie", "cb_order",
             "cb_round", "cb_turn", "act_actor", "anm_subject", "cb_outcome",
             "pty_id", "pty_hp_lo", "pty_hp_hi", "cmb_a"):
    pat = re.compile(rf"^({re.escape(name)}\s*=\s*)\$0A", re.M)
    t, k = pat.subn(r"\g<1>$06", t)
    assert k == 1, f"{name} stand-in not found exactly once ({k})"
    moved += k
p.write_text(t)
# The driver mirrors the addresses, so it must move with them or the test
# would be reading bytes the ROM never touches -- which passes vacuously.
d = pathlib.Path('evidence/m2f2-feasibility/scheduler_drive.py')
s = d.read_text()
a = """CB_FLAGS, CB_EAGI, CB_INIT, CB_TIE = 0x0A00, 0x0A10, 0x0A20, 0x0A28
CB_ORDER, CB_ROUND, CB_TURN = 0x0A30, 0x0A41, 0x0A42
ACT_ACTOR, ANM_SUBJECT = 0x0A43, 0x0A44"""
assert s.count(a) == 1, "driver mirror not found exactly once"
s = s.replace(a, """CB_FLAGS, CB_EAGI, CB_INIT, CB_TIE = 0x0600, 0x0610, 0x0620, 0x0628
CB_ORDER, CB_ROUND, CB_TURN = 0x0630, 0x0641, 0x0642
ACT_ACTOR, ANM_SUBJECT = 0x0643, 0x0644""", 1)
d.write_text(s)
print(f"scheduler control applied: {moved} stand-ins moved back onto the "
      f"code image at $0600")
