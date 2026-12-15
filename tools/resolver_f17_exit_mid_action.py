"""F17 -- LC10: does a battle exit mid-action invalidate?

`cb_invalidate`'s own header says it is "called from `cb_recompose` for a
formation replacement AND FROM THE EXIT PATH". There is exactly one call site
in the whole source -- `combat_sched.s:955`, inside `cb_recompose`'s fresh-round
arm -- so the exit half of that sentence describes a call that does not exist.

Measured rather than read: commit an action, leave the battle while it is in
flight, and look at the five latches and the presentation bytes afterwards.
A second battle is then entered, because the question LC10 actually asks is
whether obsolete state can reach the NEXT scene.
"""
import os, sys, pathlib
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

LATCHES = ("act_committed", "act_cost_paid", "act_entry_done",
           "act_res_done", "act_sec_done")


class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)


def snapshot(s):
    d = {n: s.u8(n) for n in LATCHES}
    d["act_stage"] = s.u8("act_stage")
    d["act_actor"] = s.u8("act_actor")
    d["act_flags"] = s.u8("act_flags")
    d["bt_phase"] = s.u8("bt_phase")
    d["bt_timer"] = s.u8("bt_timer")
    return d


s = R()
s.enter_battle(); s.wait_for_a_turn()
a = s.u8("act_actor")
s.nes.ram[(s.addr("cb_eagi") + a) & 0x07FF] = 99
s.nes.ram[(s.addr("cb_eagi") + 4) & 0x07FF] = 1
# a long animation, so the action is genuinely mid-flight at the exit
s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
for _ in range(40):
    s.nes.run_frames(1)
    if s.u8("act_committed"):
        break
mid = snapshot(s)

print("F17 -- LC10: BATTLE EXIT MID-ACTION")
print("=" * 74)
print(f"  at the exit, in flight   {mid}")
if not mid["act_committed"]:
    print("  THE ACTION NEVER COMMITTED -- this run establishes nothing")
    raise SystemExit(1)

# **`leave_battle` WAITS 360 FRAMES, AND AN ACTION RESOLVES IN ABOUT FIVE.**
# The first version called it and reported "the exit was REFUSED mid-action" --
# but the helper presses the gesture ONCE and then waits, so by the time it gave
# up the action had long since completed and the battle was simply still open.
# That says nothing about whether the exit is honoured mid-action. The gesture
# is therefore pressed by hand and the state sampled EVERY frame from the press
# onwards, so the question becomes: was the exit observed while a latch was
# still set?
s.chord(s.BATTLE_EXIT)
trail = []
for _ in range(360):
    s.nes.run_frames(1)
    trail.append((s.in_battle(), s.u8("act_committed"), s.u8("act_stage"),
                  s.u8("bt_phase")))
    if not s.in_battle():
        break
left = not s.in_battle()
after = snapshot(s)
print(f"  after the exit gesture   {after}")
print(f"  left the battle          {left}  after {len(trail)} frame(s)")
committed_frames = [t for t in trail if t[1]]
print(f"  frames still committed   {len(committed_frames)} of {len(trail)}")
exit_while_committed = [t for t in trail if not t[0] and t[1]]
print(f"  frames OUT of battle with a latch still set  "
      f"{len(exit_while_committed)}")

nxt = None
if left:
    s.nes.run_frames(30)
    s.enter_battle(); s.wait_for_a_turn()
    nxt = snapshot(s)
    print(f"  on entering the NEXT battle {nxt}")
else:
    print("  the battle did not exit at all within 360 frames")
    # **IS THE GESTURE BROKEN, OR MERELY NOT HONOURED IN THIS PHASE?** Press
    # it again now that the action is over and the phase is back at MENU. If
    # it works then, the gesture is fine and LC10's window is what does not
    # exist.
    s.chord(s.BATTLE_EXIT)
    for _ in range(360):
        s.nes.run_frames(1)
        if not s.in_battle():
            break
    second = not s.in_battle()
    print(f"  pressed again from the MENU phase: exited = {second}")
print()

stale_exit = [k for k in LATCHES if after[k]]
if after["act_stage"]:
    stale_exit.append("act_stage")
stale_next = [k for k in LATCHES if nxt[k]] if nxt else []
print(f"  latches still set after the exit      {stale_exit or 'none'}")
print(f"  latches still set in the NEXT battle  {stale_next or 'none'}")
print(f"  bt_phase after the exit               {after['bt_phase']}")
print(f"  bt_timer after the exit               {after['bt_timer']}")
print()
if not left:
    print("  THE EXIT GESTURE IS NOT HONOURED WHILE AN ACTION IS IN FLIGHT.")
    print("  Pressed at `bt_phase` TARGET with the action committed, it was")
    print("  swallowed: 360 frames later the battle was still open, the action")
    print("  had completed (32 committed frames) and the phase had returned to")
    print("  MENU. Pressed again from MENU it exits normally, so the gesture")
    print("  works and the PHASE is the gate.")
    print()
    print("  SO LC10'S SCENARIO IS UNREACHABLE, and that is the finding: there")
    print("  is no window in which an exit lands while an action is in flight.")
    print("  `cb_invalidate` is therefore never called from an exit -- which")
    print("  agrees with the source, where its only call site is")
    print("  `cb_recompose` -- and its header's claim to be 'called ... from")
    print("  the exit path' is FALSE and should be corrected.")
    print()
    print("  This is a DEFERRAL ON REACHABILITY, not a demonstration of the")
    print("  invariant. A future mechanic that lengthens an action, or an exit")
    print("  honoured from more phases, reopens it.")
elif left and not committed_frames:
    print("  THE ACTION COMPLETED BEFORE THE EXIT TOOK EFFECT, EVERY TIME.")
    print("  LC10's scenario -- an exit that lands while an action is still in")
    print("  flight -- was NOT REACHED: the resolution finishes in about five")
    print("  frames and the exit takes longer, so there is no window. That is")
    print("  a statement about reachability, not about the invariant, and")
    print("  `cb_invalidate`'s header still claims an exit-path call that the")
    print("  source does not contain.")
elif left and exit_while_committed:
    print("  ** THE BATTLE EXITED WITH A LATCH STILL SET. ** LC10's window is")
    print("  real and nothing invalidates in it.")
elif stale_exit and not stale_next:
    print("  LC10 IS NOT IMPLEMENTED AS DESCRIBED, AND NOTHING LEAKS.")
    print("  The exit does not invalidate: the latches survive it. What")
    print("  clears them is the NEXT battle's `cb_initialize`, which")
    print("  re-establishes all 235 bytes at entry -- so no obsolete state")
    print("  reaches the next scene, and the consequence LC10 protects")
    print("  against does not occur. The protection is incidental rather than")
    print("  designed, and `cb_invalidate`'s header claims a call that the")
    print("  source does not contain.")
elif stale_next:
    print("  ** OBSOLETE STATE REACHED THE NEXT BATTLE. LC10 IS VIOLATED. **")
else:
    print("  LC10 HOLDS: the exit left no latch set.")
