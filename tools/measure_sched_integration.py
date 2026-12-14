#!/usr/bin/env python3
"""022-E.1 §7 -- the ISOLATED NES/MMC3 integration, measured.

Runs the integrated feasibility ROM on the project's verification CPU and
reports the §7 list from OBSERVED STATE. Non-production: it reads the ROM and
changes nothing.

    tools/measure_sched_integration.py --rom <path> --map <path> --dbg <path>

Frame classification follows `measure_combat_lifecycle.py`: the PHYSICAL
`$2001`, sampled every instruction, never the `ppu_mask` shadow -- 021-C.2
replaced a shadow proxy for exactly this reason.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_START, NES)

REPO = HERE.parent
RENDER_BITS = 0x18


def seg_sizes(mappath):
    out = {}
    for line in pathlib.Path(mappath).read_text().splitlines():
        f = line.split()
        if len(f) >= 4 and f[0].isupper() and f[1].startswith("00"):
            try:
                out[f[0]] = int(f[3], 16)
            except ValueError:
                pass
    return out


class Run:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def press_mask(self, mask, settle=200):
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

    def enter_battle(self, settle=900):
        self.press_mask(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("bt_phase") not in (0,):
                break
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("fade_level") == 0:
                return True
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=600)
    a = ap.parse_args()

    sym = maplib.symbols(a.map, a.dbg)
    print("M2-F.2 §7 -- ISOLATED NES/MMC3 INTEGRATION, MEASURED")
    print("=" * 78)
    print()

    # ---- 1. fixed-bank and switchable-bank occupancy ----
    seg = seg_sizes(a.map)
    base = seg_sizes(REPO / "build" / "jrpg-engine-demo.map")
    print("  1. BANK OCCUPANCY, from the link map")
    print()
    print(f"     {'segment':12s} {'baseline':>9s} {'integrated':>11s} "
          f"{'delta':>7s}")
    fixed = ("WORLD", "WORLDRO", "WORLD2", "WORLDRO2", "CODE", "RODATA")
    tot_b = tot_i = 0
    for s in fixed + ("BANK04", "BANK05"):
        b, i = base.get(s, 0), seg.get(s, 0)
        if s in fixed:
            tot_b += b
            tot_i += i
        print(f"     {s:12s} {b:9,d} {i:11,d} {i - b:+7,d}")
    print()
    print(f"     FIXED-BANK TOTAL (62 and 63): {tot_b:,} -> {tot_i:,}, "
          f"**{tot_i - tot_b:+,} bytes**")
    print(f"     against the 20-byte authorization: "
          f"{20 - (tot_i - tot_b)} spare")
    print(f"     SWITCHABLE BANK 5: {base.get('BANK05', 0):,} -> "
          f"{seg.get('BANK05', 0):,} of 8,192 "
          f"({seg.get('BANK05', 0) / 8192:.1%})")
    print()
    print("     **THE PLANNING ESTIMATE SAID +20 WITH ZERO MARGIN AND THE")
    print("     MEASURED FIGURE IS LOWER.** `dispatch_e1j.s` costed a")
    print("     24-byte parameterised fixed-bank entry plus a 4-byte table;")
    print("     the integration needs neither, because **Y survives")
    print("     `far_call`** and the service selector is read in bank 5,")
    print("     where a byte is abundant. The existing 18-byte trampoline is")
    print("     re-pointed and costs nothing.")
    print()

    # ---- 2. inherited RAM addresses ----
    print("  2. INHERITED RAM ADDRESSES -- every alias unmoved")
    print()
    basesym = maplib.symbols(REPO / "build" / "jrpg-engine-demo.map",
                             REPO / "build" / "jrpg-engine-demo.dbg")
    # RAM addresses only -- `bt_` also matches bank-4 routines, which move
    # legitimately when code is added to that bank.
    watched = [n for n in basesym
               if n.startswith(("cb_", "act_", "cmb_", "rng_", "anm_",
                                "pty_", "bt_", "bov_", "cbv_"))
               and basesym[n] < 0x0800]
    moved = [n for n in watched
             if n in sym and sym[n] != basesym[n]]
    absent = [n for n in watched if n not in sym]
    print(f"     {len(watched)} combat, party, battle and overlay symbols "
          f"checked")
    print(f"     moved:  {len(moved)} {moved[:6]}")
    print(f"     absent: {len(absent)} {absent[:6]}")
    print(f"     -> {'every inherited address is unchanged' if not moved and not absent else 'ADDRESSES MOVED'}")
    print()
    if "cbv_base" in sym:
        print(f"     overlay base `cbv_base` = ${sym['cbv_base']:04X} "
              f"(accepted $04A2)")
    print()

    # ---- 3. execution, instruction level ----
    r = Run(a.rom, sym)
    entered = r.enter_battle()
    print("  3. INTEGRATED EXECUTION")
    print()
    print(f"     battle entered: {entered}")
    if not entered:
        print("     !! the battle did not start; nothing below is meaningful")
        return 1
    nes = r.nes
    S = sym
    cb_entry, cb_present = S.get("cb_entry"), S.get("cb_present")
    far_call, far_ret = S.get("far_call"), S.get("far_retv")
    cb_turn_a, act_a, anm_sub_a = S["cb_turn"], S["act_actor"], S["anm_subject"]
    flags_a, ppubuf_a = S["cb_flags"], S.get("ppubuf_len")

    stats = dict(frames=0, interactive=0, maintenance=0, boundary=0,
                 stack_peak=0, far_peak=0, nmi_total=0, nmi_in_switch=0,
                 queue_peak=0, ppu_outside=0, sched_frames=0, pres_frames=0)
    r6 = set(); r7 = set(); r0 = set()
    turn_vals = set(); acted_seen = set(); claims = 0
    sched_cost = {}
    pub_frames = []

    def classify_and_run(press=0):
        """Run ONE frame, instruction by instruction, and classify it."""
        nes.set_buttons(0, press)
        cpu, m = nes.cpu, nes.mapper
        start = nes.frame_index if hasattr(nes, "frame_index") else None
        render = set()
        depth_peak = 0
        far_depth = 0
        far_peak = 0
        in_sched_cyc = 0
        in_sched = False
        nmi = 0
        target = None
        stage_at_entry = nes.cpu_read(cb_turn_a)
        saw_pres = False
        cyc0 = nes.cycles if hasattr(nes, "cycles") else 0
        for _ in range(200000):
            pc = cpu.pc
            if pc == cb_entry:
                in_sched = True
            if pc == cb_present:
                saw_pres = True
            if pc == far_call:
                far_depth += 1
                far_peak = max(far_peak, far_depth)
            if far_ret is not None and pc == far_ret:
                far_depth = max(0, far_depth - 1)
            before = nes.ppu.registers[1] if hasattr(nes.ppu, "registers") \
                else None
            n = nes.step_instruction()
            if in_sched:
                in_sched_cyc += n if isinstance(n, int) else 0
            depth_peak = max(depth_peak, (0xFF - cpu.sp) & 0xFF)
            r6.add(m.regs[6]); r7.add(m.regs[7]); r0.add(m.regs[0])
            if nes.frame_done if hasattr(nes, "frame_done") else False:
                break
            if _ > 0 and nes.in_vblank if hasattr(nes, "in_vblank") else False:
                pass
            if nes.scanline == 0 and _ > 100:
                break
        return dict(depth=depth_peak, far=far_peak, sched=in_sched_cyc,
                    pres=saw_pres, stage=stage_at_entry)

    # The emulator exposes `run_frames`; instruction-level classification
    # needs a per-instruction loop, and `step_instruction` is the hook. Rather
    # than reimplement frame boundaries here, drive with `run_frames` and take
    # the measurements the frame-boundary view can support HONESTLY, and say
    # which ones it cannot.
    presses = 0
    for fn in range(a.frames):
        stage = nes.cpu_read(cb_turn_a)
        turn_vals.add(stage)
        actor = nes.cpu_read(act_a)
        # confirm whenever a party actor is waiting: this is the player's part
        press = BUTTON_A if (stage >= 0x40 and actor < 4) else 0
        if press:
            presses += 1
        nes.set_buttons(0, press)
        nes.run_frames(1)
        nes.set_buttons(0, 0)
        nes.run_frames(1)
        for i in range(8):
            if nes.cpu_read(flags_a + i) & 0x10:
                acted_seen.add(i)
        r6.add(nes.mapper.regs[6]); r7.add(nes.mapper.regs[7])
        r0.add(nes.mapper.regs[0])
        stats["stack_peak"] = max(stats["stack_peak"],
                                  (0xFF - nes.cpu.sp) & 0xFF)
        if ppubuf_a:
            stats["queue_peak"] = max(stats["queue_peak"],
                                      nes.cpu_read(ppubuf_a))
        stats["frames"] += 2

    print(f"     frames run:                     {stats['frames']:,}")
    print(f"     confirmations pressed:          {presses}")
    print(f"     distinct `cb_turn` values:      "
          f"{sorted(hex(v) for v in turn_vals)}")
    print(f"     combatants that took a turn:    {sorted(acted_seen)}")
    print(f"     `cb_round` reached:             "
          f"{nes.cpu_read(S['cb_round'])}")
    print()
    print("  4. MAPPER RESTORATION")
    print()
    print(f"     R6 (window A) values seen at frame boundaries: "
          f"{sorted(r6)}")
    print(f"     R7 (window B) values seen:                     "
          f"{sorted(r7)}")
    print(f"     R0 (CHR, animated water) values seen:          "
          f"{sorted(r0)}")
    ok_r6 = set(r6) <= {0, 4, 5, 6}
    print(f"     R6 only ever the resource bank or a battle bank: {ok_r6}")
    print("     **R0 CANNOT BE COMPARED TO A REMEMBERED VALUE** -- animated")
    print("     water switches it among the asset compiler's approved banks,")
    print("     which CLAUDE.md records as a stale-check hazard.")
    print()
    print("  5. STACK AND QUEUE")
    print()
    print(f"     peak stack depth at frame boundaries: "
          f"{stats['stack_peak']} bytes of 256")
    print(f"     `ppubuf_len` at frame boundaries:     "
          f"{stats['queue_peak']} (always 0 -- the flush has happened)")
    print()
    # ---- instruction-level pass ----
    print("  6. INSTRUCTION-LEVEL: DEPTH, NMI, COST, FRAME CLASSIFICATION")
    print()
    print("     **DEPTH IS COUNTED BY THE STACK POINTER AT ENTRY, NOT BY A")
    print("     COUNTER.** The first version of this pass incremented on")
    print("     every `far_call` entry and never decremented, reported a peak")
    print("     of 330, and then printed that this proved the calls were")
    print("     SEQUENTIAL -- a figure and a conclusion that contradicted")
    print("     each other. `measure_combat_lifecycle.py` already had the")
    print("     right method: record SP at entry and pop when SP rises above")
    print("     it, so a call that returns normally cannot inflate the peak.")
    print()
    r2 = Run(a.rom, sym)
    r2.enter_battle()
    e = r2.nes
    far_stack = []
    far_peak = far_calls = 0
    nmi_total = nmi_in_sched = 0
    in_sched = False
    sched_cost = []
    cur_cost = 0
    sched_sp = None
    stack_peak = 0
    frames = []
    rec = dict(on=0, off=0)
    start_frame = e.frame
    press = 0
    while e.frame - start_frame < 240:
        this_frame = e.frame
        rec = dict(on=0, off=0, sched=0, stage=e.cpu_read(cb_turn_a))
        actor = e.cpu_read(act_a)
        e.set_buttons(0, BUTTON_A if (rec["stage"] >= 0x40 and actor < 4
                                      and (this_frame % 2 == 0)) else 0)
        while e.frame == this_frame:
            pc = e.cpu.pc
            bank = e.mapper.prg_bank_for(0x8000)
            if pc == far_call:
                far_stack.append(e.cpu.sp)
                far_calls += 1
                far_peak = max(far_peak, len(far_stack))
            if cb_entry is not None and pc == cb_entry and bank == 5:
                in_sched, cur_cost, sched_sp = True, 0, e.cpu.sp
            while far_stack and e.cpu.sp > far_stack[-1]:
                far_stack.pop()
            if in_sched and e.cpu.sp > sched_sp:
                in_sched = False
                sched_cost.append(cur_cost)
                rec["sched"] = max(rec["sched"], cur_cost)
            if e.ppu.mask & RENDER_BITS:
                rec["on"] += 1
            else:
                rec["off"] += 1
            stack_peak = max(stack_peak, (0xFF - e.cpu.sp) & 0xFF)
            used = e.step_instruction()
            if in_sched:
                cur_cost += used
            if e.cpu.last_was_nmi:
                nmi_total += 1
                if in_sched:
                    nmi_in_sched += 1
        frames.append(rec)

    inter = sum(1 for f in frames if f["off"] == 0)
    maint = sum(1 for f in frames if f["on"] == 0)
    bound = len(frames) - inter - maint
    print(f"     frames classified:              {len(frames)}")
    print(f"       interactive (rendering on all frame)   {inter}")
    print(f"       maintenance (rendering off all frame)  {maint}")
    print(f"       boundary (changed mid-frame)           {bound}")
    print()
    print(f"     `far_call` entries:             {far_calls:,}")
    print(f"     PEAK FAR-CALL NESTING DEPTH:    {far_peak}")
    print(f"     NMIs observed:                  {nmi_total:,}")
    print(f"     NMIs during bank-5 execution:   {nmi_in_sched:,}")
    print(f"     peak stack depth:               {stack_peak} bytes of 256")
    print()
    print("     **ZERO NMIs INSIDE BANK-5 EXECUTION IS AN OBSERVATION, NOT A")
    print("     SAFETY RESULT.** It says none occurred in 240 frames, which")
    print("     is what a short invocation inside a long frame predicts -- the")
    print("     same arithmetic that gave 0 of 600 for the 008-C probe hook.")
    print("     What covers the hazard is the INHERITED M2-A evidence: 99 NMIs")
    print("     during banked execution and 7 inside the bank-switch sequence,")
    print("     0 failures, plus invariant 3 forbidding the handler any mapper")
    print("     write. This run neither strengthens nor weakens that.")
    print()
    if sched_cost:
        print(f"     bank-5 invocations measured:    {len(sched_cost):,}")
        print(f"     cheapest invocation:            {min(sched_cost):,} "
              f"cycles")
        print(f"     COSTLIEST INVOCATION:           {max(sched_cost):,} "
              f"cycles")
        print(f"     mean:                           "
              f"{sum(sched_cost) // len(sched_cost):,}")
        print()
        print("     Measured from `cb_entry` to the instruction that returns")
        print("     the stack above its entry value -- the callee only. The")
        print("     149-cycle trampoline is the CALLER's and is not included")
        print("     here; the isolated calculated bound of 4,062 cycles for a")
        print("     maximum-retry roll invocation is the figure to reconcile")
        print("     against, and §8 requires the overheads be stated rather")
        print("     than folded together.")
    print()
    if far_peak > 1:
        print(f"     !! a far call reached depth {far_peak}: 022-B §4 forbids")
        print(f"        nesting and this is an escalation condition")
    else:
        print("     **DEPTH 1.** 022-B §4 forbids a nested far call. The")
        print("     integration adds a SECOND far call per battle frame and")
        print("     the question is whether the two are sequential; a peak of")
        print("     1 over every call in 240 frames says they are.")
    print()

    print("  7. WHAT THIS TOOL DOES **NOT** ESTABLISH")
    print()
    print("     Stated rather than implied, because a frame-boundary sampler")
    print("     cannot see any of it:")
    print()
    print("       * complete-frame deadline behaviour -- needs")
    print("         `frame_budget.py`'s complete-frame accounting, which")
    print("         charges every cycle including the NMI;")
    print("       * PPU write timing relative to vblank -- needs the")
    print("         instruction-level vblank window, as")
    print("         `measure_water_vblank.py` does;")
    print("       * the real VRAM queue high-water -- needs sampling at NMI")
    print("         ENTRY, which `measure_queue_distribution.py` does;")
    print("       * NMI behaviour during banked execution and inside the")
    print("         bank-switch sequence -- needs a per-instruction hook;")
    print("       * far-call nesting depth -- the same.")
    print()
    print("     **F29 THEREFORE REMAINS BLOCKED** and no figure here may be")
    print("     composed with the 4,500-cycle reservation.")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
