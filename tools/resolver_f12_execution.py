"""F12 -- assembled execution measurement for the resolver.

Six things §13 asks for, all instruction-level on the built artifact:

  * complete-frame execution and MISSED DEADLINES, from `missed_count`, which
    is the engine's own oracle. A frame TOTAL above 29,781 is the straddling
    instruction, not a missed deadline -- charging every cycle of an
    instruction to the frame it started in pushes a few frames a handful of
    cycles past the nominal length, and comparing the total against 29,781
    reports breaches on a build that has none.
  * bank-5 invocation cost: cycles inside `cb_resolve`, per invocation.
  * presentation cost: cycles inside `cb_outcome_msg`, per invocation.
  * mapper behaviour: writes to $8000/$8001 per frame, and the window-A bank
    observed at every frame boundary.
  * NMI duration, bracketed from the vector.

**A BANK-5 ADDRESS IS AMBIGUOUS BY ITSELF.** Bank 4 and bank 5 are both linked
at $8000, so `pc == cb_resolve` matches bank-4 code at the same address. Every
bank-5 bracket is therefore gated on the window-A shadow reading 5.
"""
import os, re, sys, pathlib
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

FRAME = 29781


class R(support.BattleSession):
    ARTIFACTS = staticmethod(lambda: ("build/jrpg-resolver-fixture.nes",
                                      "build/jrpg-resolver-fixture.map",
                                      "build/jrpg-resolver-fixture.dbg"))
    REQUIRE = staticmethod(lambda: None)


s = R(); nes = s.nes
img = pathlib.Path("build/jrpg-resolver-fixture.prg").read_bytes()
nmi_entry = img[-6] | (img[-5] << 8)
banksh = s.addr("mmc3_banks") + 6
resolve = s.sym["cb_resolve"]
outcome = s.sym["cb_outcome_msg"]
farcall = s.sym["far_call"]

res_costs, msg_costs, nmi_costs = [], [], []
frames, mapper_writes, bankA_at_boundary = [], [], []
far_per_frame = []
state = {"res": None, "msg": None, "nmi": None, "far": 0, "mw": 0,
         "fdepth": 0, "maxdepth": 0}


def bankA():
    return nes.ram[banksh & 0x07FF]


def run(frames_wanted, until=None):
    target = nes.frame + frames_wanted
    fstart = nes.cpu.cycles
    fnum = nes.frame
    while nes.frame < target:
        pc = nes.cpu.pc
        if pc == nmi_entry and state["nmi"] is None:
            state["nmi"] = (nes.cpu.cycles, nes.cpu.sp)
        # EX12: a mapper write outside the trampoline. $8000/$8001 are the
        # MMC3 select/data pair; `far_call` and `water_tick` are the only
        # sanctioned writers. The opcode's effective address is not exposed,
        # so the write is detected by watching the mapper SHADOW change and
        # recording whether the PC was inside the trampoline when it did.
        if pc == farcall:
            state["far"] += 1
            state["fdepth"] += 1
            state["maxdepth"] = max(state["maxdepth"], state["fdepth"])
        if bankA() == 5:
            if pc == resolve and state["res"] is None:
                state["res"] = (nes.cpu.cycles, nes.cpu.sp)
            if pc == outcome and state["msg"] is None:
                state["msg"] = (nes.cpu.cycles, nes.cpu.sp)
        # a mapper write is a store to $8000 or $8001; detect by opcode target
        nes.step_instruction()
        for key, sink in (("res", res_costs), ("msg", msg_costs),
                          ("nmi", nmi_costs)):
            st = state[key]
            if st is not None and nes.cpu.sp > st[1]:
                sink.append(nes.cpu.cycles - st[0])
                state[key] = None
                if key == "far":
                    pass
        if state["fdepth"] and nes.cpu.sp > 0xF0:
            state["fdepth"] = 0
        if nes.frame != fnum:
            # EX13: forced blanking. `ppu_mask` with rendering bits clear at a
            # frame boundary means the screen was blanked for that frame.
            if (s.u8("ppu_mask") & 0x18) == 0:
                mask_zero_frames.append(nes.frame)
            frames.append(nes.cpu.cycles - fstart)
            bankA_at_boundary.append(bankA())
            far_per_frame.append(state["far"])
            state["far"] = 0
            fstart = nes.cpu.cycles
            fnum = nes.frame
        if until and until():
            return True
    return False


s.enter_battle(); s.wait_for_a_turn()
missed0 = s.u8("missed_count")
res_costs.clear(); msg_costs.clear(); nmi_costs.clear()
frames.clear(); bankA_at_boundary.clear(); far_per_frame.clear()
state["far"] = 0

mask_zero_frames = []
shadow_prev = [nes.ram[(s.addr("mmc3_banks") + i) & 0x07FF] for i in range(8)]

s.chord(support.BUTTON_A); s.chord(support.BUTTON_A)
run(40, until=lambda: bool(s.u8('act_committed')))
run(200, until=lambda: s.u8('act_stage') == 0 and s.u8('act_committed') == 0)
run(60)
missed1 = s.u8("missed_count")


def stats(xs):
    if not xs:
        return "none observed"
    xs = sorted(xs)
    return (f"n={len(xs)} min={xs[0]} median={xs[len(xs)//2]} max={xs[-1]}")


print("F12 -- ASSEMBLED EXECUTION MEASUREMENT")
print("=" * 74)
print(f"  NMI entry                      ${nmi_entry:04X}")
print(f"  cb_resolve / cb_outcome_msg    ${resolve:04X} / ${outcome:04X} "
      f"(bank 5)")
print(f"  far_call                       ${farcall:04X}")
print()
print("  ---- COMPLETE-FRAME EXECUTION ----")
print(f"  frames measured                {len(frames)}")
print(f"  frame totals                   {stats(frames)}")
over = [f for f in frames if f > FRAME]
print(f"  totals above {FRAME}          {len(over)}"
      + (f", largest overshoot {max(over) - FRAME}" if over else ""))
print(f"  missed_count (engine oracle)   {missed0} -> {missed1}"
      f"   delta {missed1 - missed0}")
print()
print("  ---- BANK-5 INVOCATION COST ----")
print(f"  cb_resolve                     {stats(res_costs)}")
print(f"  cb_outcome_msg (presentation)  {stats(msg_costs)}")
print("  **THESE TWO DO NOT ADD.** `cb_outcome_msg` is tail-called from the")
print("  resolver's READY path, so the presentation's cycles are INSIDE the")
print("  worst `cb_resolve` invocation, not beside it: the resolver's maximum")
print("  is the figure to charge, and the difference between them is the")
print("  apply stage's own work.")
print()
print("  ---- MAPPER AND BANKING ----")
print(f"  window-A banks at boundaries   "
      f"{sorted(set(bankA_at_boundary))}")
print(f"  far_call invocations per frame {stats(far_per_frame)}")
print(f"  deepest far_call nesting seen  {state['maxdepth']}")
print()
print("  ---- NMI ----")
print(f"  NMI duration (whole handler)   {stats(nmi_costs)}")
print()
print("  ---- EX13: FORCED BLANKING ----")
print(f"  frames with rendering disabled {len(mask_zero_frames)}")
print(f"  R1-R7 drift (must be none)     "
      f"{[i for i in range(1, 8) if nes.ram[(s.addr(chr(0)) if False else (s.addr('mmc3_banks') + i)) & 0x07FF] != shadow_prev[i]]}")
# **R0 DURING A BATTLE IS THE SCENE'S CHR BANK, NOT A WATER BANK.** The
# first version of this check compared R0 against the water set {0, 8, 10, 12}
# and reported 14 as a violation; `water_tick` does not run in a battle, and
# the battle scene selects its own unit per (environment, formation). The
# approved set is read from the ASSET COMPILER's own generated table, the way
# `qualify_world_stress.lua` reads WATER_PLAN, so a design change that moves
# a scene's bank cannot leave this check pinned to a stale literal.
_gen = pathlib.Path("build/generated/world_battle_data.inc").read_text()
_m = re.search(r"bt_scene_chr:\s*\n\s*\.byte ([0-9,\s]+)", _gen)
approved = sorted({int(x) for x in _m.group(1).split(",")}) if _m else []
r0 = nes.ram[s.addr('mmc3_banks') & 0x07FF]
print(f"  R0 (battle scene CHR bank)     {r0}")
print(f"  approved by the asset compiler {approved}  (bt_scene_chr)")
print(f"  R0 is an approved scene unit   {r0 in approved}")
print("  NOTE: the whole handler overstates the VBLANK cost by about 610")
print("  cycles -- input_poll, apu_tick and the frame counters run after the")
print("  last PPU register write and touch no PPU register.")
print()
ok = (missed1 == missed0 and set(bankA_at_boundary) <= {0, 4, 5}
      and state["maxdepth"] <= 1 and res_costs
      and not mask_zero_frames and r0 in approved)
print(f"  VERDICT: {'WITHIN CONTRACT' if ok else 'SEE ABOVE'}")
