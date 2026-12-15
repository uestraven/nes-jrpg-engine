"""F11 -- why NC-A06 cannot discriminate.

`break_resolve_no_presentation_invalidation.py` removes the last four lines of
`cb_invalidate`: the writes to `bt_timer`, `bt_adv` and `bt_phase`. The control
reported NOT PROVEN on three successive probes, including one that injected an
obsolete animation outright, so the question is whether the oracle is weak or
whether the defect changes nothing.

**WHAT WAS TRIED AND DID NOT WORK, recorded because it cost the most time.** An
instruction-level attribution -- watch `bt_phase`, `bt_timer` and `bt_adv`,
record the PC of every write, and show `battle_init_state` writing them after
`cb_invalidate` -- failed three times for three different reasons, and the
third is the one worth keeping:

  1. A VALUE-CHANGE watch sees nothing, because every one of the three writes
     writes the value the byte already holds: MENU over MENU, 0 over 0.
  2. A fixed instruction count is not a button press, and the gesture is
     ignored outside the safe hold.
  3. **A rewrite of the tool sliced out `s.enter_battle()` along with the
     watch it was replacing**, so three runs measured a session sitting in
     exploration -- where B+SELECT cycles the MAP and `cb_invalidate` is never
     called at all. The tool said "nothing is established", which was true; it
     did not say it had never looked.

So the attribution is made from TWO MEASURED OBSERVATIONS instead, neither of
which needs instruction stepping:

  A. On this build, sentinels poked into all three bytes are RESTORED by a
     formation replacement -- so something on that path writes all three
     unconditionally. (Measured here.)
  B. On the MUTATED build, where `cb_invalidate` no longer writes any of them,
     the same three bytes still read MENU/0/0 after a replacement. (Measured
     in the F07 sweep, NC-A06.)

A and B together mean the writer is not `cb_invalidate`. `battle_init_state`
writes all three (`battle_entry.s`) and `cb_entry` calls `cb_recompose` before
it (`combat_sched.s:100`), which names the writer -- **from the source, not
from an observed write**, and that distinction is the point of this file.
"""
import os, sys, pathlib, pathlib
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

os.chdir(REPO)
sys.path.insert(0, "tests")
import support

# **AN INVALID PHASE BLOCKS THE GESTURE THAT THE TEST DEPENDS ON.** A $5A
# sentinel in `bt_phase` left the selector inert and the run established
# nothing -- the sentinel broke the mechanism it was measuring. `bt_phase`
# therefore carries ANIM, which is valid, is what an obsolete animation
# actually looks like, and is distinguishable from the MENU the
# recomposition installs. The other two bytes take arbitrary values.
SENTINEL = {"bt_phase": 5, "bt_timer": 0x5B, "bt_adv": 0x5C}


class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)


s = R(); nes = s.nes


def poke(name, off, v): nes.ram[(s.addr(name) + off) & 0x07FF] = v


# the safe hold, which is the only state the selector responded from
s.enter_battle(); s.wait_for_a_turn()
for i in (5, 6, 7):
    poke('cb_flags', i, 0)
poke('cb_hp_lo', 4, 1); poke('cb_hp_hi', 4, 0)
s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
for _ in range(200):
    nes.run_frames(1)
    if s.u8('act_stage') == 0 and s.u8('act_committed') == 0:
        break
held = s.u8('act_actor')

for name, v in SENTINEL.items():
    poke(name, 0, v)
before = {n: s.u8(n) for n in SENTINEL}

was = s.u8("bt_sel")
recomposed = False
for _ in range(8):
    if s.u8("bt_sel") != was:
        recomposed = True
        break
    s.chord(support.BUTTON_B | support.BUTTON_SELECT)
    for _ in range(120):
        nes.run_frames(1)
        if s.u8("bt_sel") != was:
            recomposed = True
            break
nes.run_frames(60)
after = {n: s.u8(n) for n in SENTINEL}

print("F11 -- THE PRESENTATION-INVALIDATION MASK")
print("=" * 74)
print(f"  safe hold engaged (act_actor)      {held}")
print(f"  formation replacement observed     {recomposed}")
print()
print("  byte        sentinel  as poked  after the replacement")
for n, v in SENTINEL.items():
    print(f"  {n:10s}  ${v:02X}       {before[n]:3d}       {after[n]:3d}"
          f"{'   RESTORED' if after[n] != v else '   SURVIVED'}")
poked_ok = all(before[n] == v for n, v in SENTINEL.items())
restored = all(after[n] != v for n, v in SENTINEL.items())
print()
if not recomposed:
    print("  the formation never changed -- THIS RUN ESTABLISHES NOTHING")
elif not poked_ok:
    print("  the sentinels did not take -- THIS RUN ESTABLISHES NOTHING")
elif restored:
    print("  OBSERVATION A: all three presentation bytes are rewritten")
    print("  unconditionally by the formation-replacement path.")
    print()
    print("  Together with the F07 sweep's NC-A06 result -- the MUTATED build,")
    print("  with cb_invalidate's presentation writes removed, ends with the")
    print("  same MENU/0/0 -- the writer is NOT cb_invalidate. NC-A06 is")
    print("  MASKED: its defect cannot change observable state, and the")
    print("  invalidation's presentation half is defence in depth on this")
    print("  path. The writer is named from the source (battle_init_state,")
    print("  battle_entry.s), NOT from an observed write.")
else:
    print("  the sentinels SURVIVED -- nothing rewrites the three bytes, so")
    print("  NC-A06's null result is NOT explained by masking and the oracle")
    print("  is the thing to suspect.")
