import sys; REPO = "/local/home/paulcoh/workplace/jrpg-engine"
import os; os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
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
