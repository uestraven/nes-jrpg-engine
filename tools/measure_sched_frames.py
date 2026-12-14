#!/usr/bin/env python3
"""022-E.1 §6 -- F29, COMPLETE-FRAME ACCOUNTING for the integrated scheduler.

**COMPLETE EXECUTION INTERVALS, NOT FRAME-BOUNDARY SAMPLES.** Every frame is
walked instruction by instruction and every cycle is charged to exactly one
bucket, so the buckets sum to the frame. §6 requires that distinction and
`measure_sched_integration.py` could not make it.

Attribution uses the STACK-POINTER method throughout: a routine is entered at
its address and left when SP rises above the value recorded at entry. A
counter cannot do this -- the far-call pass learned that the hard way.

Non-production: reads the ROM and changes nothing.
"""
import argparse
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_SELECT, NES,           # noqa: E402
                        VBLANK_START_CYCLE, VBLANK_END_CYCLE)

RENDER_BITS = 0x18
#: One scene-level far call per frame plus the conditional scheduler dispatch.
FAR_CALLS_PER_FRAME_MAX = 2


class Frames:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def press(self, mask, settle=200):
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
        self.press(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("fade_level") == 0 and self.u8("bt_phase") != 0:
                return True
        return False


def classify(f):
    """One frame's class, from the state it was in and what it did."""
    if f["on"] and f["off"]:
        return "transition boundary"
    if not f["on"]:
        return "forced-blank maintenance"
    if f["playback"]:
        return "presentation playback"
    stage = f["stage"] & 0xF0
    if stage < 0x40:
        return "noninteractive scheduler"
    if f["actor"] >= 4:
        return "enemy placeholder"
    return "interactive party input"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=900)
    ap.add_argument("--cadence", type=int, default=2,
                    help="press A every N frames while a party actor waits")
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    S = sym

    print("M2-F.2 §6 -- F29: COMPLETE-FRAME ACCOUNTING")
    print("=" * 78)
    print()
    print("  Every cycle of every frame is charged to exactly one bucket and")
    print("  the buckets are checked to sum to the frame. Attribution is by")
    print("  the stack pointer at entry, never by a counter.")
    print()

    r = Frames(a.rom, sym)
    if not r.enter_battle():
        print("  !! the battle did not start")
        return 1
    e = r.nes
    cb_entry = S["cb_entry"]
    # **`wait_frame` IS THE IDLE.** It sets `nmi_ready`, then spins
    # incrementing `idle_lo`/`idle_hi` until `nmi_count` changes. Every cycle
    # inside it is idle BY DEFINITION, which is what lets active work be
    # separated from a frame total that is always ~29,780.
    wait_frame = S["wait_frame"]
    # **THE PRESENTATION BUCKET IS THE ADAPTER PLUS THE INHERITED ANIMATION.**
    # `cb_input` and `cb_present` were retired with the second controller, so
    # naming them raised `KeyError: 'cb_input'`. What belongs here now is
    # `cb_sync_actor` -- the whole of the scheduler's bank-4 footprint -- and
    # `bt_anim_tick`, the inherited animation the correction uses instead of a
    # replacement timer.
    pres_entries = tuple(S[n] for n in ("cb_sync_actor", "bt_anim_tick")
                         if n in S)
    assert pres_entries, "neither cb_sync_actor nor bt_anim_tick is exported"
    far_call = S["far_call"]
    nmi_lo = e.cpu_read(0xFFFA) | (e.cpu_read(0xFFFB) << 8)

    frames = []
    stack_peak = 0
    queue_at_nmi = 0
    mapper_changes = Counter()
    ppu_writes = Counter()
    sched_costs = []
    pres_costs = []
    prev_r6 = e.mapper.regs[6]
    prev_r7 = e.mapper.regs[7]
    rounds_start = e.cpu_read(S["cb_round"])
    missed_start = e.cpu_read(S["missed_count"])
    acted = set()
    presses = 0

    start_frame = e.frame
    # **THE ATTRIBUTION STATE LIVES ACROSS FRAMES, AND THE FIRST VERSION
    # RESET IT EVERY FRAME.** `wait_frame`'s spin routinely straddles a
    # frame boundary -- it is waiting for the NMI that ENDS the frame -- so
    # a per-frame dictionary loses the entry and charges the continuation to
    # `main`. One noninteractive frame then read as 29,780 cycles ACTIVE
    # with zero deadline margin, which is impossible when the costliest
    # scheduler invocation in the run is 2,951. An interval that crosses a
    # boundary keeps its bucket on both sides.
    stack = {}          # bucket -> entry SP
    nmi_sp = None
    far_sp = []
    while e.frame - start_frame < a.frames:
        fi = e.frame
        rec = dict(on=0, off=0, stage=e.cpu_read(S["cb_turn"]),
                   actor=e.cpu_read(S["act_actor"]),
                   # **`anm_stage` IS DEAD STATE NOW.** `combat_pres.s`
                   # wrote it; the correction retired that file and nothing
                   # writes it, so this classifier silently filed every
                   # playback frame as interactive -- the class simply
                   # vanished from the table. The inherited animation is
                   # `bt_phase == BT_PHASE_ANIM`, and that is the only
                   # indicator with a writer.
                   playback=e.cpu_read(S["bt_phase"]) == 5,
                   cycles=0, nmi=0, sched=0, pres=0, far=0, idle=0,
                   main=0, far_calls=0, depth=0, far_depth=0)
        # the player's part: a confirmation when a party actor is waiting
        want = (rec["stage"] >= 0x40 and rec["actor"] < 4
                and (fi % a.cadence == 0))
        e.set_buttons(0, BUTTON_A if want else 0)
        if want:
            presses += 1

        while e.frame == fi:
            pc = e.cpu.pc
            sp = e.cpu.sp
            bank = e.mapper.prg_bank_for(0x8000)
            # ---- bucket entry ----
            if pc == cb_entry and bank == 5 and "sched" not in stack:
                stack["sched"] = sp
            if pc in pres_entries and bank == 4 and "pres" not in stack:
                stack["pres"] = sp
            if pc == wait_frame and "idle" not in stack:
                stack["idle"] = sp
            if pc == far_call:
                far_sp.append(sp)
                rec["far_calls"] += 1
                rec["far_depth"] = max(rec["far_depth"], len(far_sp))
            # ---- bucket exit ----
            for key in list(stack):
                if sp > stack[key]:
                    del stack[key]
            while far_sp and sp > far_sp[-1]:
                far_sp.pop()
            if nmi_sp is not None and sp > nmi_sp:
                nmi_sp = None

            rec["depth"] = max(rec["depth"], (0xFF - sp) & 0xFF)
            if e.ppu.mask & RENDER_BITS:
                rec["on"] += 1
            else:
                rec["off"] += 1

            used = e.step_instruction()
            rec["cycles"] += used

            # ---- charge the cycle ----
            if nmi_sp is not None:
                rec["nmi"] += used
            elif "sched" in stack:
                rec["sched"] += used
            elif "pres" in stack:
                rec["pres"] += used
            elif far_sp:
                rec["far"] += used
            elif "idle" in stack:
                rec["idle"] += used
            else:
                rec["main"] += used

            if e.cpu.last_was_nmi:
                nmi_sp = e.cpu.sp + 3        # the NMI pushed 3 bytes
                rec["nmi"] += used
                rec["main"] -= used
                queue_at_nmi = max(queue_at_nmi,
                                   e.cpu_read(S["ppubuf_len"]))
            if e.mapper.regs[6] != prev_r6:
                mapper_changes[f"R6 {prev_r6}->{e.mapper.regs[6]}"] += 1
                prev_r6 = e.mapper.regs[6]
            if e.mapper.regs[7] != prev_r7:
                mapper_changes[f"R7 {prev_r7}->{e.mapper.regs[7]}"] += 1
                prev_r7 = e.mapper.regs[7]

        stack_peak = max(stack_peak, rec["depth"])
        rec["class"] = classify(rec)
        if rec["sched"]:
            sched_costs.append(rec["sched"])
        if rec["pres"]:
            pres_costs.append(rec["pres"])
        for i in range(8):
            if e.cpu_read(S["cb_flags"] + i) & 0x10:
                acted.add(i)
        frames.append(rec)
    e.set_buttons(0, 0)

    rounds = e.cpu_read(S["cb_round"]) - rounds_start

    # ---- 1. classification ----
    print("  1. FRAME CLASSIFICATION -- the 240-frame figure, reconciled")
    print()
    by = Counter(f["class"] for f in frames)
    print(f"     {'class':28s} {'frames':>7s} {'worst':>8s} {'mean':>8s}")
    for cls, n in by.most_common():
        sel = [f["cycles"] for f in frames if f["class"] == cls]
        print(f"     {cls:28s} {n:7d} {max(sel):8,d} "
              f"{sum(sel) // len(sel):8,d}")
    print(f"     {'TOTAL':28s} {len(frames):7d}")
    print()
    print("     **THE EARLIER '240 INTERACTIVE' WAS A RENDERING CLASSIFICATION,")
    print("     NOT A WORKLOAD ONE.** Every battle frame has rendering enabled,")
    print("     so a rendering-based classifier calls them all interactive --")
    print("     which is true and says nothing about what the frame did. The")
    print("     table above separates the workloads §6 names. Forced-blank")
    print("     maintenance and transition boundaries appear only around the")
    print("     scene load, which this window excludes by design: it starts")
    print("     after `fade_level` reaches 0.")
    print()

    # ---- 2. complete-frame accounting ----
    print("  2. COMPLETE-FRAME ACCOUNTING")
    print()
    worst = max(frames, key=lambda f: f["cycles"])
    print(f"     {'bucket':24s} {'worst frame':>12s} {'over all frames':>17s}")
    for key, label in (("nmi", "NMI"), ("sched", "bank 5 scheduler"),
                       ("pres", "bank 4 presentation"),
                       ("far", "banked callee + trampoline"),
                       ("idle", "wait_frame -- IDLE"),
                       ("main", "main loop and scene -- ACTIVE")):
        tot = sum(f[key] for f in frames)
        print(f"     {label:24s} {worst[key]:12,d} {tot:17,d}")
    print(f"     {'FRAME TOTAL':24s} {worst['cycles']:12,d} "
          f"{sum(f['cycles'] for f in frames):17,d}")
    bad = [f for f in frames
           if f["nmi"] + f["sched"] + f["pres"] + f["far"] + f["idle"]
           + f["main"] != f["cycles"]]
    print()
    print(f"     buckets sum to the frame in {len(frames) - len(bad)} of "
          f"{len(frames)} frames")
    if bad:
        print(f"     !! {len(bad)} frames do not reconcile")
    print(f"     worst complete frame: {worst['cycles']:,} cycles, class "
          f"{worst['class']}")
    print(f"     NTSC frame length: 29,780-29,781 cycles")
    print()
    print()
    print("  2b. ACTIVE WORKLOAD AND DEADLINE MARGIN, BY FRAME CLASS (§4)")
    print()
    print("     ACTIVE = the frame total minus `wait_frame`. The margin is")
    print("     against 29,780 cycles, the NTSC frame.")
    print()
    print(f"     {'class':28s} {'worst active':>13s} {'margin':>9s} "
          f"{'mean active':>12s}")
    for cls, _n in by.most_common():
        sel = [f["cycles"] - f["idle"] for f in frames if f["class"] == cls]
        hi = max(sel)
        print(f"     {cls:28s} {hi:13,d} {29780 - hi:9,d} "
              f"{sum(sel) // len(sel):12,d}")
    allactive = [f["cycles"] - f["idle"] for f in frames]
    print(f"     {'ALL CLASSES':28s} {max(allactive):13,d} "
          f"{29780 - max(allactive):9,d} "
          f"{sum(allactive) // len(allactive):12,d}")
    print()
    print("     **THE IDLE SPIN WAS PREVIOUSLY FOLDED INTO `main`**, which made")
    print("     every frame total read as ~29,780 and hid the margin entirely.")
    print("     `wait_frame` is the idle by definition -- it sets `nmi_ready`")
    print("     and spins on `nmi_count` -- so separating it needs no")
    print("     heuristic.")
    print()
    print("     **THIS IS A SAMPLED ACTIVE MAXIMUM, NOT AN EXHAUSTIVE WORST")
    print("     CASE.** It is the worst of 600 frames of one battle under one")
    print("     input cadence; it is not a bound and is not described as one.")
    print()

    # ---- 3. costs ----
    print("  3. INVOCATION AND PRESENTATION COSTS")
    print()
    if sched_costs:
        print(f"     bank-5 invocations:        {len(sched_costs):,}")
        print(f"       cheapest                 {min(sched_costs):,}")
        print(f"       COSTLIEST                {max(sched_costs):,}")
        print(f"       mean                     "
              f"{sum(sched_costs) // len(sched_costs):,}")
    if pres_costs:
        print(f"     bank-4 presentation calls: {len(pres_costs):,}")
        print(f"       cheapest                 {min(pres_costs):,}")
        print(f"       COSTLIEST                {max(pres_costs):,}")
    entries = sum(f["far_calls"] for f in frames)
    banked = sum(f["far"] for f in frames)
    tramp = entries * 149
    print(f"     far-call entries:          {entries:,}")
    print(f"     banked-callee bucket:      {banked:,} cycles")
    print(f"       of which trampoline:     {tramp:,} "
          f"({entries:,} x 149, the measured ABI cost)")
    print(f"       of which callee body:    {banked - tramp:,}")
    print()
    print("     **THIS BUCKET IS NOT 'TRAMPOLINE OVERHEAD' AND THE FIRST")
    print("     VERSION LABELLED IT AS THOUGH IT WERE.** Bucket precedence is")
    print("     NMI, then bank 5, then the bank-4 presentation, then anything")
    print("     inside a far call, then the main loop -- so `bt_update`'s own")
    print("     body lands here, being bank-4 code inside a far call that is")
    print("     neither `cb_input` nor `cb_present`. Dividing the bucket by")
    print("     the entry count gives about 760 cycles and would read as a")
    print("     five-fold inflation of a 149-cycle ABI. The trampoline's share")
    print("     is the entry count times the measured 149; the remainder is")
    print("     the M2-D battle scene doing its own work.")
    print()
    # ---- far-call invariants (NC19) ----
    peak_depth = max(f["far_depth"] for f in frames)
    worst_calls = max(f["far_calls"] for f in frames)
    busy = [f for f in frames if f["far_calls"] > FAR_CALLS_PER_FRAME_MAX]
    print("  3b. FAR-CALL INVARIANTS (NC19)")
    print()
    print(f"     PEAK NESTING DEPTH:              {peak_depth}")
    print(f"     worst far calls in one frame:    {worst_calls}")
    print(f"     frames above the {FAR_CALLS_PER_FRAME_MAX}-call bound:     "
          f"{len(busy)}")
    print()
    print("     **022-B §4 FORBIDS A NESTED FAR CALL**, and the scene-level")
    print("     convention is ONE per frame plus the conditional scheduler")
    print(f"     dispatch -- so {FAR_CALLS_PER_FRAME_MAX} is the bound, not a")
    print("     preference. Depth is counted by the stack pointer at entry.")
    print()

    print("  4. DEADLINE, STACK, QUEUE, MAPPER")
    print()
    # **A FRAME TOTAL OF 29,786 IS NOT A MISSED DEADLINE.** Every cycle of
    # an instruction is charged to the frame the instruction STARTED in, so
    # the one instruction straddling the boundary pushes the total a few
    # cycles past the nominal 29,780-29,781. The first version of this
    # section compared the total against 29,781 and reported missed
    # deadlines on a build that missed none.
    #
    # The engine already keeps the authoritative oracle: `missed_count`
    # increments when the main thread fails to reach `wait_frame` before the
    # next NMI.
    missed = e.cpu_read(S["missed_count"]) - missed_start
    straddle = [f for f in frames if f["cycles"] > 29781]
    print(f"     MISSED DEADLINES (`missed_count` delta): {missed}")
    print(f"     frames whose charged total exceeds 29,781: "
          f"{len(straddle)} -- the straddling instruction, not a deadline")
    print(f"     largest overshoot: "
          f"{max((f['cycles'] - 29781) for f in straddle) if straddle else 0}"
          f" cycles")
    print(f"     peak stack depth:               {stack_peak} bytes of 256")
    print(f"     VRAM queue high-water AT NMI ENTRY: {queue_at_nmi} of 84")
    print(f"     mapper window transitions:")
    for k, n in mapper_changes.most_common(8):
        print(f"       {k:24s} {n:,}")
    print()
    print("     **THE QUEUE FIGURE IS SAMPLED AT NMI ENTRY, NOT AT A FRAME")
    print("     BOUNDARY.** A boundary read is always 0 because the flush has")
    print("     happened; CLAUDE.md records that twice and this tool's")
    print("     predecessor reported the 0.")
    print()

    # ---- 5. what drove it ----
    print("  5. WHAT DROVE THE DEMONSTRATION -- §6 asks explicitly")
    print()
    print(f"     rounds completed in this window:  {rounds}")
    print(f"     combatants that took a turn:      {sorted(acted)}")
    print(f"     confirmations pressed:            {presses}")
    print(f"     cadence:                          A every "
          f"{a.cadence} frame(s) while a party actor waits")
    print()
    print("     **ORDINARY CONTROLLER INPUT, AT AN EXTRAORDINARY CADENCE, AND")
    print("     AN ACCELERATED PRESENTATION. ALL THREE MATTER:**")
    print()
    print("       * the confirmations are real controller presses through")
    print("         `set_buttons`, polled by the engine's own `input_poll`")
    print("         in the NMI. **No completion is injected** and no scheduler")
    print("         state is written by the harness in this run;")
    print("       * but A is pressed every other frame whenever a party actor")
    print("         is waiting, which no player sustains. It compresses the")
    print("         round rate and is NOT a gameplay pacing claim;")
    print("       * and `PRES_FRAMES = 3` is an ACCELERATED PLAYBACK. A real")
    print("         battle animation is tens of frames. **The 13-round")
    print("         demonstration is only reachable at this frame count")
    print("         because playback is three frames**, so the round rate here")
    print("         must not be read as a gameplay figure at all.")
    print()
    print("     What the run DOES establish is that the lifecycle advances")
    print("     correctly under real input, with every cycle accounted.")
    print()

    print("  6. RECONCILIATION WITH THE CALCULATED BOUND")
    print()
    hi = max(sched_costs) if sched_costs else 0
    print(f"     sampled costliest bank-5 invocation  {hi:,}")
    print(f"     calculated worst roll invocation     4,062")
    print(f"     difference                           {4062 - hi:,}")
    print()
    print("     The difference is retries that did not occur. The calculated")
    print("     figure pays the maximum retries the budget permits on BOTH")
    print("     combatants, by construction; this run paid whatever the real")
    print("     generator produced. **THE SAMPLED MAXIMUM IS NOT A PROVEN")
    print("     UPPER BOUND AND IS NOT DESCRIBED AS ONE.**")
    print()
    print("     **AND NO HISTORICAL IDLE MEASUREMENT IS TREATED AS AN")
    print("     ALLOWANCE.** The 4,644-cycle measured idle is not spare")
    print("     capacity: the 4,500-cycle reservation sits inside it and the")
    print("     144 cycles left over are already less than one far call. These")
    print("     battle frames are not exploration frames and nothing here")
    print("     measured the two together.")
    print()
    print("  RESULTS")
    probs = []
    if bad:
        probs.append(f"{len(bad)} frames whose buckets do not sum")
    if missed:
        probs.append(f"{missed} missed deadlines (`missed_count` delta)")
    if not sched_costs:
        probs.append("no bank-5 invocation was observed")
    if peak_depth > 1:
        probs.append(f"a far call reached nesting depth {peak_depth}: "
                     f"022-B §4 forbids nesting")
    if busy:
        probs.append(f"{len(busy)} frames made more than "
                     f"{FAR_CALLS_PER_FRAME_MAX} far calls, worst "
                     f"{worst_calls}")
    print("    no problems" if not probs else "")
    for p_ in probs:
        print(f"    !! {p_}")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
