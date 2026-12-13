#!/usr/bin/env python3
"""The formation-replacement path, frame by frame -- 022-C interim review §4.

WHAT §4 ASKS FOR, in its words: measure frame boundaries, rendering state,
mapper state and call depth across the COMPLETE replacement path, and
distinguish

    interactive -> transition initiation -> forced-blank maintenance
                -> return to interactive

**AND DO NOT RELABEL AN INTERACTIVE FRAME AS MAINTENANCE.** That is the
sentence this tool is built around. A recomposition is cheap to describe
loosely -- "it happens in forced blank" -- and the loose description is how a
cost lands on a frame the player is looking at. So the classification here is
derived from OBSERVED STATE, not from where the tool thinks it is:

  * a frame is MAINTENANCE only if the PHYSICAL `$2001` register showed
    rendering DISABLED for the whole frame;
  * a frame is INTERACTIVE only if it showed rendering ENABLED for the whole
    frame;
  * a frame that CHANGED mid-frame is reported as a BOUNDARY frame in its own
    class and is never counted as either.

The register, not the `ppu_mask` shadow. 021-C.2 replaced a frame-granular
shadow proxy with the physical register for exactly this reason: the shadow
is deliberately on for half a frame inside forced blank -- measured at a
15,133-cycle, 0.5081-frame delay that crosses no frame boundary -- so a
shadow-based classifier counts a blanked frame as rendering.

WHAT IT MEASURES PER FRAME

  | column | from |
  |---|---|
  | rendering | the physical `$2001`, sampled every instruction |
  | R6 / R7 | the MMC3 window A and window B bank, from the mapper |
  | depth | 6502 stack depth, `$FF - SP`, peak over the frame |
  | far | `far_call` entries not yet returned -- the NESTING figure |
  | init | did `cb_initialize` execute in this frame |
  | load | did `bt_load` execute in this frame |

**THE NESTING COLUMN IS THE POINT OF THE CALL-DEPTH HALF.** 022-B §4 forbids
a nested far call and nesting has never executed -- 6,374 calls all at depth
1. M2-F.1 adds a SECOND far call to `battle_compose`, sequential rather than
nested, and "sequential" is a claim about observed depth rather than about
reading the source.

NON-PRODUCTION. This tool reads the ROM and changes nothing. It is
qualification evidence from the VERIFICATION EMULATOR, which does not model
PPU rendering timing beyond vblank; what it does model exactly is register
writes, mapper state and instruction cycles, which is what is claimed here.
"""

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT, NES)  # noqa: E402

REPO = HERE.parent

#: PPUMASK bits that mean something is being drawn.
RENDER_BITS = 0x18          # background enable | sprite enable


class Lifecycle:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)     # boot, then the first scene load
        self.sym = sym
        # **KEYED ON (BANK, PC), AND THAT IS NOT A REFINEMENT.**
        # `cb_initialize` is at $8000 in bank 5 and `bt_load` is at $8000 in
        # bank 4 -- every switchable bank is linked at $8000, which is
        # invariant 11 -- so a PC-only map has ONE entry for the two and the
        # later assignment wins. The first run of this tool reported
        # "cb_initialize never executed" and "bt_load ran in frames [1, 2]"
        # on a build where frame 1's hit was the initializer, in bank 5.
        # The fixed-bank routines are keyed on PC alone because they are
        # mapped whatever the window holds.
        self.banked = {}            # (bank, pc) -> name
        self.fixed = {}             # pc -> name
        for name, bank in (("cb_initialize", 5), ("bt_load", 4)):
            if name in sym:
                self.banked[(bank, sym[name])] = name
        for name in ("far_call", "battle_init_combat", "battle_compose"):
            if name in sym:
                self.fixed[sym[name]] = name

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    # ---- driving ---------------------------------------------------------

    def press_mask(self, mask, settle=200):
        """Press a combination on ONE frame and wait for the pad to clear.

        `H.selectMap`'s lesson: `input_poll` runs in the NMI, which is OFF
        during a forced-blank scene load, so `pad1` keeps its stale value
        across one -- and a probe that waits only for "non-zero" mistakes the
        stale value for its own press.
        """
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def enter_battle(self, settle=600):
        self.press_mask(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("bt_phase") not in (0, 1):
                break
        else:
            raise SystemExit("the battle never started")
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("fade_level") == 0:
                return
        raise SystemExit("the battle never faded in")

    # ---- the traced window ----------------------------------------------

    def trace(self, frames, press=None):
        """Step instruction by instruction across `frames` PPU frames.

        -> a list of per-frame records. The press, if given, is applied on
        the FIRST traced frame, so the frame that initiates the replacement
        is inside the window rather than before it.
        """
        out = []
        nes = self.nes
        if press is not None:
            nes.set_buttons(0, press)
        pressed_for = 0
        for _ in range(frames):
            start_frame = nes.frame
            rec = {"render_on": 0, "render_off": 0, "depth": 0, "far": 0,
                   "far_peak": 0, "ran": set(),
                   "r6": None, "r7": None, "r0": None,
                   "phase_in": self.u8("bt_phase"),
                   "flags_in": self.u8("bt_flags")}
            far_stack = []
            while nes.frame == start_frame:
                pc = nes.cpu.pc
                name = self.fixed.get(pc)
                if name is None and 0x8000 <= pc < 0xA000:
                    name = self.banked.get(
                        (nes.mapper.prg_bank_for(0x8000), pc))
                if name:
                    if name == "cb_initialize":
                        # THE PRECISE CLAIM: was rendering off AT the
                        # instruction, not merely somewhere in the frame.
                        rec["init_render"] = bool(nes.ppu.mask & RENDER_BITS)
                    rec["ran"].add(name)
                    if name == "far_call":
                        # DEPTH IS COUNTED BY THE STACK POINTER AT ENTRY, not
                        # by a counter: a call that returns normally pops to
                        # the same SP, so comparing against the recorded SP
                        # is what makes "sequential" distinguishable from
                        # "nested" rather than merely plausible.
                        far_stack.append(nes.cpu.sp)
                        rec["far"] += 1
                        rec["far_peak"] = max(rec["far_peak"],
                                              len(far_stack))
                while far_stack and nes.cpu.sp > far_stack[-1]:
                    far_stack.pop()
                rec["depth"] = max(rec["depth"], (0xFF - nes.cpu.sp) & 0xFF)
                if nes.ppu.mask & RENDER_BITS:
                    rec["render_on"] += 1
                else:
                    rec["render_off"] += 1
                nes.step_instruction()
            rec["r6"] = nes.mapper.prg_bank_for(0x8000)
            rec["r7"] = nes.mapper.prg_bank_for(0xA000)
            rec["r0"] = self.u8("mmc3_banks", 0)
            rec["phase_out"] = self.u8("bt_phase")
            rec["flags_out"] = self.u8("bt_flags")
            out.append(rec)
            if press is not None:
                pressed_for += 1
                if pressed_for >= 3:
                    nes.set_buttons(0, 0)
                    press = None
        nes.set_buttons(0, 0)
        return out


    # ---- cycle cost of one initialization ---------------------------------

    def cost_of_next_init(self, limit=600000):
        """Run until `cb_initialize` is entered, then charge its cycles.

        -> (cycles, instructions) for the callee ALONE, or None if it was not
        reached inside `limit` instructions.

        **THE CALLEE ALONE, NOT THE ROUND TRIP.** The far-call trampoline
        costs a measured 149 cycles and that is the price of the
        ARCHITECTURE, not of initialization -- 022-A made the same
        distinction when the 184-cycle figure turned out to include 41 cycles
        of the probe's own work. The trampoline is reported separately.
        """
        nes = self.nes
        target = self.sym["cb_initialize"]
        for _ in range(limit):
            pc = nes.cpu.pc
            if (pc == target
                    and nes.mapper.prg_bank_for(0x8000) == 5):
                entry_sp = nes.cpu.sp
                cyc0 = nes.cpu.cycles
                instrs = 0
                # The callee has returned when SP is back ABOVE the value it
                # held at entry -- the `rts` pops the return address. A fixed
                # instruction count would stop mid-routine on the cheap path
                # and overrun on the expensive one.
                while True:
                    nes.step_instruction()
                    instrs += 1
                    if nes.cpu.sp > entry_sp:
                        break
                    if instrs > limit:
                        return None
                return nes.cpu.cycles - cyc0, instrs
            nes.step_instruction()
        return None

    def trampoline_cost(self, limit=600000):
        """-> cycles from `jsr battle_init_combat` to the callee's first
        instruction, plus the return, measured as the round trip minus the
        callee."""
        nes = self.nes
        site = self.sym["battle_init_combat"]
        for _ in range(limit):
            if nes.cpu.pc == site:
                entry_sp = nes.cpu.sp
                cyc0 = nes.cpu.cycles
                inner = 0
                target = self.sym["cb_initialize"]
                while True:
                    if (nes.cpu.pc == target
                            and nes.mapper.prg_bank_for(0x8000) == 5):
                        isp = nes.cpu.sp
                        c0 = nes.cpu.cycles
                        while True:
                            nes.step_instruction()
                            if nes.cpu.sp > isp:
                                break
                        inner = nes.cpu.cycles - c0
                        continue
                    nes.step_instruction()
                    if nes.cpu.sp > entry_sp:
                        break
                return nes.cpu.cycles - cyc0, inner
            nes.step_instruction()
        return None


def classify(rec):
    """-> the frame class, FROM THE OBSERVED PHYSICAL REGISTER.

    **A FRAME THAT CHANGED MID-FRAME IS ITS OWN CLASS.** Folding it into
    either neighbour is how an interactive frame gets relabelled as
    maintenance, which §4 forbids by name.
    """
    if rec["render_on"] and rec["render_off"]:
        return "boundary"
    return "interactive" if rec["render_on"] else "maintenance"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build/jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build/jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build/jrpg-engine-demo.dbg"))
    ap.add_argument("--frames", type=int, default=60,
                    help="frames to trace across the replacement")
    a = ap.parse_args()

    sym = maplib.symbols(a.map, a.dbg)
    for need in ("cb_initialize", "bt_load", "far_call", "bt_phase",
                 "bt_flags", "bt_sel", "mmc3_banks", "pad1", "fade_level"):
        if need not in sym:
            raise SystemExit(f"{need} is not exported; this build cannot be "
                             f"measured")

    print("M2-F.1 FORMATION-REPLACEMENT LIFECYCLE -- 022-C interim review §4")
    print("Verification emulator, instruction-level. Rendering is the "
          "PHYSICAL $2001.")
    print()

    L = Lifecycle(a.rom, sym)
    L.enter_battle()
    form_before = L.u8("bt_sel") >> 4
    print(f"entered the battle: phase {L.u8('bt_phase')}, "
          f"formation {form_before}, window A bank "
          f"{L.nes.mapper.prg_bank_for(0x8000)}, window B bank "
          f"{L.nes.mapper.prg_bank_for(0xA000)}")
    print()

    # ---- a quiet interactive baseline, BEFORE the press ----
    # Without it there is nothing to compare the replacement against, and
    # "the recomposition is in forced blank" would be unfalsifiable.
    base = L.trace(8)
    print("BASELINE -- eight interactive frames, no input")
    print("  frame  class        render  R6  R7  R0  depth  far  ran")
    for i, r in enumerate(base):
        print(f"  {i:>5}  {classify(r):<12} "
              f"{'on' if r['render_on'] and not r['render_off'] else 'mixed' if r['render_on'] else 'off':>6} "
              f"{r['r6']:>3} {r['r7']:>3} {r['r0']:>3} {r['depth']:>6} "
              f"{r['far_peak']:>4}  {','.join(sorted(r['ran'])) or '-'}")
    print()

    # ---- the replacement ----
    # B held + SELECT, the production formation selector.
    recs = L.trace(a.frames, press=BUTTON_B | BUTTON_SELECT)
    form_after = L.u8("bt_sel") >> 4

    print(f"REPLACEMENT -- B held + SELECT, formation {form_before} -> "
          f"{form_after}")
    if form_after == form_before:
        raise SystemExit("THE FORMATION DID NOT CHANGE: this trace measures "
                         "nothing. Widen --frames.")
    print("  frame  class        render  R6  R7  R0  depth  far  ran")
    for i, r in enumerate(recs):
        ran = ','.join(sorted(r["ran"])) or '-'
        mark = ""
        if "cb_initialize" in r["ran"]:
            mark = "   <-- combatant initialization"
        print(f"  {i:>5}  {classify(r):<12} "
              f"{'on' if r['render_on'] and not r['render_off'] else 'mixed' if r['render_on'] else 'off':>6} "
              f"{r['r6']:>3} {r['r7']:>3} {r['r0']:>3} {r['depth']:>6} "
              f"{r['far_peak']:>4}  {ran}{mark}")
    print()

    # ---- the claims, checked ----
    init = [i for i, r in enumerate(recs) if "cb_initialize" in r["ran"]]
    load = [i for i, r in enumerate(recs) if "bt_load" in r["ran"]]
    problems = []

    print("FINDINGS")
    if not init:
        problems.append("cb_initialize never executed in the traced window")
    else:
        print(f"  cb_initialize ran in frame(s) {init} of "
              f"{len(recs)} traced")
        for i in init:
            cls = classify(recs[i])
            if cls == "interactive":
                problems.append(
                    f"frame {i} ran cb_initialize with rendering ENABLED for "
                    f"the whole frame: the cost is on a frame the player is "
                    f"looking at, which §4 forbids relabelling")
            print(f"    frame {i}: {cls}, "
                  f"{recs[i]['render_off']} instruction(s) with rendering "
                  f"off, {recs[i]['render_on']} with it on")
            at = recs[i].get("init_render")
            if at is None:
                problems.append(f"frame {i} did not record the rendering "
                                f"state at the initializer")
            elif at:
                problems.append(
                    f"frame {i} entered cb_initialize with rendering "
                    f"ENABLED: the model is established on a frame the "
                    f"player is looking at")
            else:
                print(f"      rendering was OFF at the instruction "
                      f"cb_initialize was entered, which is the claim -- "
                      f"the frame as a whole is a {cls} frame and is NOT "
                      f"relabelled")
    if not load:
        problems.append("bt_load never executed: no recomposition happened")
    else:
        print(f"  bt_load ran in frame(s) {load}")
        if init and load and set(init) != set(load):
            print(f"    NOTE: initialization and composition are in "
                  f"DIFFERENT frames ({init} vs {load})")
        elif init:
            print(f"    initialization and composition share frame(s) "
                  f"{sorted(set(init) & set(load))}, which is the intended "
                  f"single forced-blank maintenance frame")

    peak_far = max(r["far_peak"] for r in recs + base)
    print(f"  far-call NESTING peak across the whole trace: {peak_far}")
    if peak_far > 1:
        problems.append(
            f"a far call reached depth {peak_far}: 022-B §4 forbids nesting "
            f"and no nested call has ever executed")
    total_far = sum(r["far"] for r in recs)
    print(f"  far calls made during the replacement window: {total_far}")

    peak_depth = max(r["depth"] for r in recs + base)
    print(f"  6502 stack depth peak: {peak_depth} bytes of 256")
    if peak_depth > 32:
        problems.append(f"stack depth reached {peak_depth}; the engine's "
                        f"measured figure is 19 and M2-A budgets 15 per "
                        f"nesting level")

    banks_a = sorted({r["r6"] for r in recs})
    banks_b = sorted({r["r7"] for r in recs})
    print(f"  window A banks seen: {banks_a}")
    print(f"  window B banks seen: {banks_b}")
    if banks_b != [6]:
        problems.append(
            f"window B held {banks_b} during the battle; the battle resource "
            f"bank must be mapped there for the whole scene, which is what "
            f"makes the enemy definitions readable")
    # **BANK 0 IN WINDOW A DURING A BATTLE IS CORRECT, AND A TEST ALREADY
    # BLAMED `far_call` FOR IT ONCE.** `far_call` restores window A from
    # `mmc3_banks + 6`, which is the exploration RESOURCE bank -- so between
    # far calls the window legitimately holds bank 0, and a frame boundary
    # can fall anywhere including inside a call. What must hold is that it is
    # only ever the resource bank, the battle bank or the combat bank.
    for b in banks_a:
        if b not in (0, 4, 5):
            problems.append(
                f"window A held bank {b} during a battle; only the "
                f"exploration resource bank 0, the battle bank 4 and the "
                f"combat bank 5 are legitimate")
    if 5 not in banks_a:
        problems.append("window A never held the combat bank, so the "
                        "initializer cannot have executed")

    counts = {}
    for r in recs:
        counts[classify(r)] = counts.get(classify(r), 0) + 1
    print(f"  frame classes across the replacement: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    # ---- §3: THE THREE INITIALIZATION COSTS, IN CYCLES ----
    print()
    print("INITIALIZATION COST -- 022-C §3, cycles of the CALLEE alone")
    print("  The far-call trampoline's 149 cycles are the price of the")
    print("  ARCHITECTURE and are reported separately, for the reason 022-A")
    print("  separated the 184-cycle round trip from the 149 that generalises.")
    print()
    costs = {}
    C = Lifecycle(a.rom, sym)

    # **THE BUTTONS ARE SET AND THEN THE STEPPER RUNS.** A `press_mask` here
    # would advance whole frames and step straight past the initialization it
    # is trying to measure -- the first version of this block did exactly
    # that and reported all three costs as "never observed" on a build where
    # the trace above plainly shows the initializer running. `pad1_new` is
    # edge-triggered, so holding a button fires once.
    C.nes.set_buttons(0, BUTTON_SELECT | BUTTON_A)
    got = C.trampoline_cost(limit=4_000_000)
    C.nes.set_buttons(0, 0)
    if got:
        roundtrip, inner = got
        costs["entry"] = inner
        print(f"  BATTLE ENTRY        {inner:>8,} cycles in cb_initialize")
        print(f"    round trip        {roundtrip:>8,} cycles including the "
              f"trampoline")
        print(f"    trampoline        {roundtrip - inner:>8,} cycles")
    else:
        problems.append("the entry initialization was never observed")

    # Finish entering before asking for a replacement.
    for _ in range(600):
        C.nes.run_frames(1)
        if C.u8("fade_level") == 0 and C.u8("bt_phase") not in (0, 1):
            break
    for _ in range(200):
        C.nes.run_frames(1)
        if C.u8("pad1") == 0:
            break
    C.nes.run_frames(4)

    was_form = C.u8("bt_sel") >> 4
    C.nes.set_buttons(0, BUTTON_B | BUTTON_SELECT)
    got = C.cost_of_next_init(limit=4_000_000)
    C.nes.set_buttons(0, 0)
    if got:
        costs["formation"] = got[0]
        print(f"  FORMATION REPLACE   {got[0]:>8,} cycles, {got[1]:,} "
              f"instructions")
    else:
        problems.append("a formation replacement's initialization was never "
                        "observed")

    # Let the recomposition finish and the pad clear, then change only the
    # environment. A held B would make this a second formation change.
    for _ in range(600):
        C.nes.run_frames(1)
        if C.u8("ppu_mask") and not (C.u8("bt_flags") & 0x08):
            break
    for _ in range(200):
        C.nes.run_frames(1)
        if C.u8("pad1") == 0:
            break
    C.nes.run_frames(4)
    if (C.u8("bt_sel") >> 4) == was_form:
        problems.append("the formation never changed, so the replacement "
                        "cost above is not a replacement's")

    was_env = C.u8("bt_sel") & 0x0F
    C.nes.set_buttons(0, BUTTON_SELECT)
    got = C.cost_of_next_init(limit=4_000_000)
    C.nes.set_buttons(0, 0)
    if got:
        costs["environment"] = got[0]
        print(f"  ENVIRONMENT ONLY    {got[0]:>8,} cycles, {got[1]:,} "
              f"instructions")
        if "formation" in costs and got[0] >= costs["formation"]:
            problems.append(
                f"an environment change cost {got[0]} cycles against a "
                f"formation replacement's {costs['formation']}: the "
                f"preserve path is supposed to write NOTHING")
    else:
        problems.append("an environment-only change's initialization was "
                        "never observed")
    for _ in range(600):
        C.nes.run_frames(1)
        if C.u8("ppu_mask") and not (C.u8("bt_flags") & 0x08):
            break
    if (C.u8("bt_sel") & 0x0F) == was_env:
        problems.append("the environment never changed, so the cost above is "
                        "not an environment change's")

    if "entry" in costs and "formation" in costs:
        if costs["formation"] >= costs["entry"]:
            problems.append(
                f"a formation replacement cost {costs['formation']} against "
                f"an entry's {costs['entry']}: the replacement path is "
                f"supposed to skip the party and the scene scalars")

    print()
    if problems:
        print("PROBLEMS")
        for p in problems:
            print(f"  !! {p}")
        return 1
    print("No problems: initialization ran in forced blank, no far call "
          "nested, window B held the resource bank throughout, and no "
          "interactive frame carried the replacement.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
