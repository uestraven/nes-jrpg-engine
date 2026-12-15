import os
import pathlib
import sys

# REPO IS DERIVED, NOT HARDCODED. 023-D section 6: a checked-in driver may not
# carry a machine-specific absolute path -- it makes the file unusable on any
# other clone and silently measures the wrong tree if one exists at that path.
#
# **AND IT MUST BE DEFINED BEFORE ITS FIRST USE**, which took three attempts:
# inserting it after the LAST import put it below the `os.chdir(REPO)` that
# needs it, inserting it after a line that imports AND chdirs at once put it
# after the use on that same line, and the repair pass skipped every file
# because its own guard matched a word in the comment it had just written.
REPO = str(pathlib.Path(__file__).resolve().parent.parent)

os.chdir(REPO)
sys.path.insert(0, REPO + "/tests")
import support
class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)

def msg(s):
    """The message line as text, read from the NAMETABLE -- a visual claim
    needs a visual oracle, and a variable read is not one."""
    row = support.BT_MSG_ROW + 1
    span = s.nt_span(1, row, 28)
    out = []
    for t in span:
        if t == 0: out.append(' ')
        elif 128 <= t < 128 + 63: out.append(chr(t - 128 + 32))
        else: out.append('?')
    return ''.join(out).rstrip()

s = R(); u = s.u8
s.enter_battle(); s.wait_for_a_turn()
print(f"  actor={u('act_actor')}  message: {msg(s)!r}")
s.chord(support.BUTTON_A)              # ATTACK -> TARGET
s.chord(support.BUTTON_A)              # confirm
for i in range(60):
    s.nes.run_frames(1)
    if u('act_stage') in (6, 7) or u('act_stage') == 0:
        break
hp = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
print(f"  after ATTACK  stage={u('act_stage')} flags=${u('act_flags'):02X} "
      f"dmg={u('act_dmg_lo')|(u('act_dmg_hi')<<8)} enemyHP={hp}")
print(f"  MESSAGE LINE: {msg(s)!r}")
s.nes.run_frames(40)
print(f"  after playback: phase={u('bt_phase')} stage={u('act_stage')} "
      f"committed={u('act_committed')} message={msg(s)!r}")
# DEFEND
s.wait_for_a_turn()
for _ in range(3): s.chord(support.BUTTON_DOWN)
print(f"  cmd={u('bt_cmd')} (3 = DEFEND)")
s.chord(support.BUTTON_A)
s.nes.run_frames(8)
a = u('act_actor')
print(f"  after DEFEND  stage={u('act_stage')} "
      f"DEFEND bit={bool(u('cb_flags', a) & 0x08) if a < 8 else 'n/a'} "
      f"rng={u('rng_calls')}")
print(f"  MESSAGE LINE: {msg(s)!r}")
