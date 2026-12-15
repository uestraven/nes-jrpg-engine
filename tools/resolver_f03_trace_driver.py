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
s = R(); u = s.u8
s.enter_battle(); s.wait_for_a_turn()
print(f"  rows: {[bool(u('cb_flags', i) & 0x40) for i in range(4)]}  "
      f"(expect [F, T, F, T])")
hp0 = [u('cb_hp_lo', i) | (u('cb_hp_hi', i) << 8) for i in range(4, 8)]
print(f"  actor={u('act_actor')} enemy HP={hp0}")
s.chord(support.BUTTON_A)
print(f"  A -> phase={u('bt_phase')}")
s.chord(support.BUTTON_A)
for i in range(40):
    st, cm, ph = u('act_stage'), u('act_committed'), u('bt_phase')
    hp = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
    if i < 12 or hp != hp0:
        print(f"   f{i:>2} stage={st} cmt={cm} phase={ph} "
              f"turn=${u('cb_turn'):02X} flags=${u('act_flags'):02X} "
              f"dmg={u('act_dmg_lo')|(u('act_dmg_hi')<<8)} rng={u('rng_calls')} hp={hp}")
    if hp != hp0: break
    s.nes.run_frames(1)
