"""F08 -- BATTLE stack high-water.

tools/measure_stack_depth.py's workloads are EXPLORATION ONLY -- the
production route and synthetic states 0, 1 and 9 -- so its 12-byte figure
says nothing about the resolver. This samples the stack pointer at every
instruction across a battle that resolves an attack.
"""
import sys, os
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

os.chdir(REPO); sys.path.insert(0, REPO + "/tests")
import support

class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)

s = R()
cpu = s.nes.cpu
state = {"min": 0xFF, "n": 0}
orig = cpu.step

def hooked(*a, **k):
    sp = cpu.sp
    if sp < state["min"]:
        state["min"] = sp
    state["n"] += 1
    return orig(*a, **k)

s.enter_battle(); s.wait_for_a_turn()
cpu.step = hooked                       # instrument only the measured span
s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
for _ in range(40):
    s.nes.run_frames(1)
    if s.u8('act_committed'): break
for _ in range(160):
    s.nes.run_frames(1)
    if s.u8('act_stage') == 0 and s.u8('act_committed') == 0: break
cpu.step = orig

used = 255 - state["min"]
print("F08 -- BATTLE STACK HIGH-WATER")
print("=" * 70)
print(f"  instructions sampled        {state['n']:,}")
print(f"  MINIMUM stack pointer       ${state['min']:02X}")
print(f"  bytes in use at the deepest {used} of 256")
print()
print("  THE SPAN: a battle from the first published turn through an")
print("  authentic ATTACK -- commitment, accuracy and critical sampling,")
print("  the damage pipeline, application, playback and retirement -- so it")
print("  covers every resolver call chain an ordinary action reaches,")
print("  including the far-call trampoline and an NMI landing inside it.")
print()
print("  **tools/measure_stack_depth.py DOES NOT COVER THIS.** Its workloads")
print("  are the production exploration route and synthetic states 0, 1 and")
print("  9; none enters a battle, so its 12-byte figure is an EXPLORATION")
print("  measurement and says nothing about the resolver.")
print()
print(f"  SAMPLED, NOT EXHAUSTIVE: a call chain this battle does not reach")
print(f"  is not represented, and 6502 stack overflow wraps within the page")
print(f"  with no fault. {256 - used} bytes were untouched in this span and that")
print(f"  is NOT free memory -- assignment 017 decided against reusing any of it.")
print()
print(f"  VERDICT: {used} bytes, against the R4 reference observation of 23.")
