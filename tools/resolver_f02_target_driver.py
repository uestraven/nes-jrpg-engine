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

fails = []
def chk(cond, msg):
    if not cond: fails.append(msg)

print("F02 -- TARGET-INDEX TRANSLATION, ASSEMBLED QUALIFICATION")
print("=" * 70)

# ---- every selectable enemy position ----
for idx in range(4):
    s = R(); u = s.u8
    s.enter_battle(); s.wait_for_a_turn()
    party0 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
    e0 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
    s.chord(support.BUTTON_A)                       # -> TARGET
    for _ in range(idx):
        s.chord(support.BUTTON_RIGHT)
    sel = u('bt_target')
    s.chord(support.BUTTON_A)
    for _ in range(70):
        s.nes.run_frames(1)
        if u('act_stage') == 0 and u('act_committed') == 0: break
    e1 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4, 8)]
    p1 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
    hit = [i for i in range(4) if e1[i] < e0[i]]
    print(f"  formation index {sel} -> enemy HP {e0} -> {e1}  damaged={hit}")
    chk(p1 == party0, f"index {sel}: a PARTY member took damage: {party0}->{p1}")
    chk(hit == [sel] or not hit,
        f"index {sel}: damage landed on {hit}, expected [{sel}]")
    if hit:
        chk(hit == [sel], f"index {sel}: wrong combatant slot damaged")

# ---- the committed sequence retains the intended identity ----
s = R(); u = s.u8
s.enter_battle(); s.wait_for_a_turn()
s.chord(support.BUTTON_A); s.chord(support.BUTTON_RIGHT)
sel = u('bt_target')
s.chord(support.BUTTON_A)
s.nes.run_frames(1)
seq, tgt = u('act_tseq'), u('act_target')
did = u('cb_id', seq) if seq < 8 else None
print(f"  committed: bt_target={sel} -> act_target={tgt} act_tseq[0]={seq} "
      f"definition id={did}")
chk(tgt == sel + 4, f"act_target {tgt} != CB_ENEMY_BASE + {sel}")
chk(seq == sel + 4, f"act_tseq[0] {seq} != CB_ENEMY_BASE + {sel}")

# ---- a LATE act_target overwrite after commitment ----
s.nes.ram[s.addr("act_target") & 0x07FF] = 0   # INSTRUMENTED
p0 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
for _ in range(70):
    s.nes.run_frames(1)
    if u('act_stage') == 0 and u('act_committed') == 0: break
p1 = [u('cb_hp_lo', j) | (u('cb_hp_hi', j) << 8) for j in range(4)]
print(f"  late act_target overwrite to 0: party HP {p0} -> {p1}")
chk(p0 == p1, "a late act_target overwrite damaged a party member -- "
              "act_tseq did not protect the committed identity")

print()
print(f"  {len(fails)} failure(s)")
for f in fails: print(f"    *** {f}")
