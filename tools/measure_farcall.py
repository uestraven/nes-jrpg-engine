#!/usr/bin/env python3
"""The far-call convention's measured cost and safety, instruction by
instruction.

    python3 -I tools/measure_farcall.py

ASSIGNMENT 017 §7 asks for six figures and §5 asks for two safety conditions
to be *exercised* rather than argued. This measures all of it on the
`jrpg-probe-fixture` ROM, which is the production engine plus one far call per
frame into PRG bank 2.

WHAT IT MEASURES

  * **the complete round-trip cost** -- from `far_call`'s first instruction to
    the instruction after its `rts`, which includes both bank switches, the
    thunk, the callee and the restore. Reported twice: over round trips with
    **no NMI inside**, which is the convention's own cost, and over all of
    them, which is what a frame actually pays. Conflating the two would blame
    the convention for the handler's 1,275 cycles;
  * **stack depth**, the deepest point reached inside a far call, and
    separately the deepest reached while an NMI was in flight inside one --
    because that sum is the figure a nesting budget needs;
  * **mapper-write overhead**: MMC3 register writes per frame, and how many of
    them the far call is responsible for;
  * **R6 residency**: PROBE_BANK while the callee runs, the tileset bank
    afterwards. §5 calls that the difference between intentional temporary
    residency and mapper drift, and it is checked at both moments rather than
    only at the end;
  * **R0, R1-R5 and R7**, which the convention must not disturb.

WHAT IT EXERCISES, §5

  * **an NMI during banked execution** -- while PROBE_BANK is resident;
  * **an NMI during the bank-switching sequence itself** -- between the write
    to `$8000` (bank select) and the write to `$8001` (bank data). That is the
    window invariant 3 exists to make safe, and a run that never hit it would
    not have tested it. The tool FAILS if either count is zero.

THE RETURN VALUE IS CHECKED AGAINST AN INDEPENDENT ORACLE. `probe_entry`
returns `probe_table[tmp0 & 7] EOR (Y EOR $5A)` where the table lives in bank
2. The expectation is recomputed here from the table read out of the PRG image
-- not through the mapper, which would change what the running ROM sees, and
not from anything the ROM reports about itself.

SAMPLED, NOT EXHAUSTIVE. M1-D.0's fourth acceptance condition applies: these
are the frames measured.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tests"))

import maplib  # noqa: E402
from nesemu.nes import (VBLANK_END_CYCLE,  # noqa: E402
                        VBLANK_START_CYCLE)

MMC3_BANK_SELECT = 0x8000
MMC3_BANK_DATA = 0x8001
MMC3_MIRROR = 0xA000
MMC3_RAM_PROT = 0xA001
MMC3_IRQ = (0xC000, 0xC001, 0xE000, 0xE001)
R_PRG_A, R_PRG_B = 6, 7
WORLD_BANK_TILESET, WORLD_BANK_MAPS = 0, 1
PROBE_BANK = 2
PROBE_XOR = 0x5A


class FarCallTrace:
    """Every far call, with its cost, its stack depth and its interruptions."""

    def __init__(self, s, nmi_entry):
        self.s = s
        self.nes = s.nes
        self.nmi_entry = nmi_entry
        self.far_call = s.addr("far_call")
        self.set_bank = s.addr("mmc3_set_bank")
        self.banks = s.addr("mmc3_banks")

        self.calls = []                 # one dict per completed round trip
        self.mapper_writes = collections.Counter()   # address -> count
        self.frames_seen = 0
        self.nmi_in_call = 0
        self.nmi_in_switch = 0
        self.resident_during = collections.Counter()
        self.resident_after = collections.Counter()
        self.r0_seen = set()
        self.r1_r5_seen = {i: set() for i in range(1, 6)}
        self.r7_seen = set()

        # state for the call in flight
        self._depth = None              # SP at far_call entry
        self._start = None              # cycles at far_call entry
        self._nmis = 0                  # NMIs inside this call
        self._sp_min = 0xFF
        self._sp_min_nmi = None
        self._in_nmi = False
        self._nmi_sp = None
        self._between = False           # between $8000 and $8001
        self._select = None             # last index written to $8000
        # R0 ANIMATION WRITES, tracked in the same run. The stress burst eats
        # the frame's idle slack, which is exactly the thing that could push
        # `water_tick`'s bank write out of vertical blank -- so it is measured
        # here rather than asserted. `measure_water_vblank.py` cannot be
        # pointed at this ROM: its production workload routes the player, and
        # the burst's missed deadlines desynchronise the walk.
        self.r0_writes = []
        # ASSIGNMENT 018 §1: the 184-cycle round trip INCLUDES the callee's
        # own execution and EXCLUDES the caller's `jsr far_call`. Trampoline
        # overhead and probe round trip are different figures and the first
        # version of this tool reported only the second. Decomposed here:
        #   prologue  far_call entry -> the callee's first instruction
        #   callee    the callee's own work
        #   epilogue  the callee's `rts` -> far_call's `rts` completing
        self.probe_entry = s.addr("probe_entry")
        self._t_entry = None
        self._t_callee_in = None
        self._t_callee_out = None
        self.parts = []

        orig = self.nes.cpu_write

        def hooked(addr, value):
            if addr in (MMC3_BANK_SELECT, MMC3_BANK_DATA, MMC3_MIRROR,
                        MMC3_RAM_PROT) or addr in MMC3_IRQ:
                self.mapper_writes[addr] += 1
                if addr == MMC3_BANK_SELECT:
                    self._between = True
                    self._select = value & 0x07
                elif addr == MMC3_BANK_DATA:
                    self._between = False
                    if self._select == 0:
                        c = self.nes.frame_cycle
                        self.r0_writes.append({
                            "cycle": c,
                            "value": value,
                            "rendering": bool(self.nes.ppu.mask & 0x18),
                            "in_vblank": (VBLANK_START_CYCLE <= c
                                          < VBLANK_END_CYCLE),
                            "remaining": VBLANK_END_CYCLE - c,
                            "in_call": self._depth is not None,
                        })
            return orig(addr, value)

        self.nes.cpu_write = hooked
        self.nes.cpu.write = hooked

    # -------------------------------------------------------------- stepping
    def step(self):
        nes = self.nes
        pc, sp = nes.cpu.pc, nes.cpu.sp

        # ---- NMI entry ----
        if pc == self.nmi_entry and not self._in_nmi:
            self._in_nmi = True
            self._nmi_sp = sp
            if self._depth is not None:
                self._nmis += 1
                self.nmi_in_call += 1
                # §5's second condition: an NMI between the bank-select and
                # bank-data writes. Invariant 3 is what makes it safe.
                if self._between:
                    self.nmi_in_switch += 1

        # ---- far_call entry ----
        if pc == self.far_call and self._depth is None:
            self._depth = sp
            self._start = nes.cpu.cycles
            self._nmis = 0
            self._sp_min = sp
            self._sp_min_nmi = None
            # THE INPUTS AT THE MOMENT OF THE CALL. Reading frame_count from
            # outside, before stepping, reads it one frame early: the NMI
            # increments it and only then does the main loop reach the call.
            # That produced 60 of 60 false oracle mismatches.
            self._tmp0 = self.s.u8("tmp0")
            self._frame = self.s.u8("frame_count")
            self._t_entry = nes.cpu.cycles
            self._t_callee_in = None
            self._t_callee_out = None

        if self._depth is not None:
            # §1's decomposition. THE CALLEE'S EXIT IS "BACK INSIDE far_call",
            # not "outside window A": the callee itself calls a FIXED-BANK
            # service, so the first excursion out of window A is that service
            # and not the return. The first version of this measurement used
            # the window test and produced no figures at all.
            if pc == self.probe_entry and self._t_callee_in is None:
                self._t_callee_in = nes.cpu.cycles
            elif (self._t_callee_in is not None
                    and self._t_callee_out is None
                    and self.far_call <= pc < self.far_call + 32):
                self._t_callee_out = nes.cpu.cycles
            if sp < self._sp_min:
                self._sp_min = sp
            if self._in_nmi and (self._sp_min_nmi is None
                                 or sp < self._sp_min_nmi):
                self._sp_min_nmi = sp
            # R6 while the callee is resident, sampled every instruction
            if 0x8000 <= pc <= 0x9FFF:
                self.resident_during[self.s.u8_at(self.banks + R_PRG_A)] += 1

        nes.step_instruction()

        if self._in_nmi and nes.cpu.sp > self._nmi_sp:
            self._in_nmi = False
            self._nmi_sp = None

        # ---- far_call return: SP back above its entry level ----
        if self._depth is not None and nes.cpu.sp > self._depth:
            self.calls.append({
                "cycles": nes.cpu.cycles - self._start,
                "nmis": self._nmis,
                "sp_min": self._sp_min,
                "sp_min_nmi": self._sp_min_nmi,
                "depth": 0xFF - self._sp_min,
                # THE CONVENTION'S OWN CONTRIBUTION, which is what a nesting
                # budget needs: total depth includes the caller's frame.
                "own": self._depth - self._sp_min,
                "own_nmi": (self._depth - self._sp_min_nmi
                            if self._sp_min_nmi is not None else None),
                "prologue": (self._t_callee_in - self._t_entry
                             if self._t_callee_in is not None else None),
                "callee": (self._t_callee_out - self._t_callee_in
                           if None not in (self._t_callee_in,
                                           self._t_callee_out) else None),
                "epilogue": (nes.cpu.cycles - self._t_callee_out
                             if self._t_callee_out is not None else None),
                "frame": self._frame,
                # THE CALLEE'S A, FROM THE CPU, NOT FROM `probe_last`.
                # `probe_tick` writes probe_last on the instruction AFTER
                # `jsr far_call` returns, so reading the variable here gets
                # the PREVIOUS call's value -- and `probe_stress` never
                # writes it at all. `rts` does not touch A, so at the moment
                # the stack unwinds past far_call's entry level A still holds
                # what the callee returned.
                "retv": nes.cpu.a,
                "carry": bool(nes.cpu.p & 0x01),
            })
            self._depth = None
            self.resident_after[self.s.u8_at(self.banks + R_PRG_A)] += 1
            self.r7_seen.add(self.s.u8_at(self.banks + R_PRG_B))
            self.r0_seen.add(self.s.u8_at(self.banks + 0))
            for i in range(1, 6):
                self.r1_r5_seen[i].add(self.s.u8_at(self.banks + i))

    def run(self, frames):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()
        self.frames_seen += frames


def percentile(values, q):
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, int(round((q / 100.0) * (len(v) - 1)))))
    return v[k]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=600)
    a = ap.parse_args()

    import support
    support.require_probe_build()
    s = support.ProbeSession()

    prg = support.PROBE_ROM.with_suffix(".prg")
    if not prg.exists():
        raise SystemExit(f"{prg} is missing; it carries the vectors")
    img = prg.read_bytes()
    nmi_entry = img[-6] | (img[-5] << 8)

    table = [s.bank_read(PROBE_BANK, s.addr("probe_table") + i)
             for i in range(8)]
    resident_sig = s.bank_read(PROBE_BANK, s.addr("probe_resident"))

    print("FAR-CALL CONVENTION: measured cost and safety")
    print(f"  ROM            {support.PROBE_ROM.name}  (TEST-ONLY BUILD)")
    print(f"  far_call       ${s.addr('far_call'):04X}  (fixed bank 63)")
    print(f"  probe_entry    ${s.addr('probe_entry'):04X}  "
          f"(switchable bank {PROBE_BANK})")
    print(f"  NMI handler    ${nmi_entry:04X}, from the vector")
    print(f"  bank-{PROBE_BANK} table read from the PRG IMAGE: "
          f"{[hex(x) for x in table]}")
    print(f"  bank-{PROBE_BANK} signature byte: ${resident_sig:02X}")
    print(f"  {a.frames} frames, one far call per frame")
    print()

    t = FarCallTrace(s, nmi_entry)
    t.run(a.frames)

    failures = []
    if not t.calls:
        print("*** NO FAR CALL WAS OBSERVED. The probe hook is not running "
              "and this measures nothing. ***")
        return 1

    clean = [c["cycles"] for c in t.calls if c["nmis"] == 0]
    allc = [c["cycles"] for c in t.calls]

    # ------------------------------------------------- round-trip cost
    print("-- ROUND-TRIP COST --")
    print(f"   far calls completed                {len(t.calls)}")
    print(f"   of those, interrupted by an NMI    "
          f"{sum(1 for c in t.calls if c['nmis'])}")
    if clean:
        print(f"   UNINTERRUPTED round trip           "
              f"min {min(clean)}, median {percentile(clean, 50)}, "
              f"max {max(clean)} cycles")
        print(f"     this is THE CONVENTION'S OWN COST: two bank switches, "
              f"the thunk,")
        print(f"     the callee and the restore.")
    else:
        failures.append("every far call was interrupted, so the "
                        "convention's own cost was never measured")
    print(f"   INCLUDING interruptions            "
          f"min {min(allc)}, median {percentile(allc, 50)}, "
          f"max {max(allc)} cycles")
    print("     an interrupted round trip carries the NMI handler's own "
          "1,275-2,049")
    print("     cycles; that is the handler's cost, not the convention's.")
    print()
    # ---- §1: THE TRAMPOLINE'S OWN OVERHEAD, separated from the callee ----
    # Assignment 018 §1: "The 184-cycle measurement includes probe execution
    # and excludes the caller's JSR. Distinguish actual trampoline overhead
    # from the complete measured probe round trip."
    cl = [c for c in t.calls if c["nmis"] == 0
          and None not in (c["prologue"], c["callee"], c["epilogue"])]
    if cl:
        pro = min(c["prologue"] for c in cl)
        cal = min(c["callee"] for c in cl)
        epi = min(c["epilogue"] for c in cl)
        print(f"   DECOMPOSED, over {len(cl)} uninterrupted calls --")
        print(f"     prologue: far_call entry -> the callee     {pro} cycles")
        print("       lda/pha of the outgoing bank, lda far_bank, the first")
        print("       bank switch, jsr far_thunk and its jmp (far_addr)")
        print(f"     THE CALLEE's own execution                 {cal} cycles")
        print("       this probe's work, not the convention's")
        print(f"     epilogue: the callee's rts -> far_call's    {epi} cycles")
        print("       sta far_retv, pla, the second bank switch, lda, rts")
        print(f"     TRAMPOLINE OVERHEAD (prologue + epilogue)  "
              f"{pro + epi} cycles")
        print("     + the caller's own `jsr far_call`           6 cycles")
        print(f"     = WHAT A CALLER PAYS FOR THE CONVENTION    "
              f"{pro + epi + 6} cycles")
        print(f"     complete probe round trip, for comparison  "
              f"{pro + cal + epi} cycles")
        print("     THE TWO FIGURES ARE NOT INTERCHANGEABLE. Only the")
        print("     overhead generalises to another callee; the round trip is")
        print("     specific to this probe.")
        print()

    # ------------------------------------------------- stack
    depths = [c["depth"] for c in t.calls]
    with_nmi = [0xFF - c["sp_min_nmi"] for c in t.calls
                if c["sp_min_nmi"] is not None]
    print("-- STACK --")
    print(f"   deepest inside a far call          {max(depths)} bytes "
          f"of 256")
    print(f"     SP points at the next free byte, so this is 255 - SP.")
    if with_nmi:
        print(f"   deepest with an NMI in flight      {max(with_nmi)} bytes")
    else:
        failures.append("no NMI was ever in flight inside a far call, so the "
                        "combined depth was not measured")
    # THE TWO FIGURES MUST NOT BE CONFLATED, for the same reason the cycle
    # figures must not: an interrupted call's depth includes the NMI
    # handler's own frame, which is the handler's cost and not the
    # convention's.
    own_clean = [c["own"] for c in t.calls if c["nmis"] == 0]
    own_nmi = [c["own"] for c in t.calls if c["nmis"]]
    if own_clean:
        print(f"   THE CONVENTION'S OWN CONTRIBUTION  {max(own_clean)} bytes "
              f"per nesting level")
        print("     uninterrupted, measured as (SP at far_call entry) minus")
        print("     (deepest SP inside), so it excludes the caller's frame:")
        print("     the saved bank, the jsr to the thunk and the callee's own")
        print("     jsr to a fixed-bank service.")
    if own_nmi:
        print(f"   with an NMI in flight              {max(own_nmi)} bytes")
        print(f"     THE FIGURE A NESTING BUDGET NEEDS. The extra "
              f"{max(own_nmi) - max(own_clean)} bytes are the")
        print("     handler's: 3 for the interrupt frame, 3 for its A/X/Y")
        print("     pushes and its own internal nesting on top.")
    print()

    # ------------------------------------------------- §5 safety
    print("-- INTERRUPT SAFETY, EXERCISED (section 5) --")
    print(f"   NMIs during banked execution       {t.nmi_in_call}")
    print(f"   NMIs inside the SWITCH SEQUENCE    {t.nmi_in_switch}")
    print("     between the write to $8000 and the write to $8001. This is "
          "the")
    print("     window invariant 3 makes safe by forbidding the handler any")
    print("     MMC3 write at all.")
    if t.nmi_in_call == 0:
        failures.append("no NMI landed inside a far call; §5's first "
                        "condition was not exercised")
    if t.nmi_in_switch == 0:
        failures.append("no NMI landed between the bank-select and bank-data "
                        "writes; §5's second condition was not exercised")
    print()

    # ------------------------------------------------- residency vs drift
    print("-- R6 RESIDENCY: INTENTION vs DRIFT (section 5) --")
    during = dict(t.resident_during)
    after = dict(t.resident_after)
    print(f"   R6 while executing in window A     {during}")
    print(f"   R6 after every far call returned   {after}")
    if set(during) != {PROBE_BANK}:
        failures.append(f"R6 was {sorted(during)} while banked code ran; it "
                        f"must be only {PROBE_BANK}")
    if set(after) != {WORLD_BANK_TILESET}:
        failures.append(f"R6 was {sorted(after)} after a far call returned; "
                        f"it must be restored to {WORLD_BANK_TILESET}. That "
                        f"is mapper DRIFT, not temporary residency")
    print(f"   R7 (window B, the maps)            {sorted(t.r7_seen)}")
    if set(t.r7_seen) != {WORLD_BANK_MAPS}:
        failures.append(f"R7 drifted to {sorted(t.r7_seen)}; the convention "
                        f"must not touch window B")
    print(f"   R0 (animated water)                {sorted(t.r0_seen)}")
    defs = support.world_defs(support.PROBE_GEN)
    approved = {defs[f"WATER_BANK{i}"] for i in range(defs["WATER_FRAMES"])}
    if not t.r0_seen <= approved:
        failures.append(f"R0 took unapproved banks "
                        f"{sorted(t.r0_seen - approved)}")
    for i in range(1, 6):
        seen = t.r1_r5_seen[i]
        if len(seen) != 1:
            failures.append(f"R{i} drifted: {sorted(seen)}")
    print(f"   R1-R5 (CHR mapping)                "
          f"{{{', '.join(f'R{i}: {sorted(t.r1_r5_seen[i])}' for i in range(1, 6))}}}")
    print()

    # ------------------------------------------------- mapper writes
    print("-- MAPPER-WRITE OVERHEAD --")
    total = sum(t.mapper_writes.values())
    print(f"   MMC3 register writes, total        {total} over "
          f"{a.frames} frames")
    for addr in sorted(t.mapper_writes):
        print(f"     ${addr:04X}  {t.mapper_writes[addr]}")
    print(f"   attributable to far calls          "
          f"{2 * len(t.calls)} select/data PAIRS "
          f"({4 * len(t.calls)} writes: two switches, each a $8000 and "
          f"an $8001)")
    print(f"   per far call                       4 writes")
    print()

    # ------------------------------------------------- the ROM's own counters
    print("-- THE PROBE BUILD'S WATER TIMING (NOT the production ROM's) --")
    r0 = t.r0_writes
    live = [w for w in r0 if w["rendering"]]
    outside = [w for w in live if not w["in_vblank"]]
    print(f"   R0 animation writes observed       {len(r0)}")
    print(f"   with rendering ENABLED             {len(live)}")
    print(f"   inside vblank                      "
          f"{len(live) - len(outside)} of {len(live)}")
    if live:
        ins = [w["remaining"] for w in live if w["in_vblank"]]
        if ins:
            print(f"   minimum remaining vblank           {min(ins)} cycles "
                  f"of {VBLANK_END_CYCLE - VBLANK_START_CYCLE}")
    print(f"   written while a far call was open  "
          f"{sum(1 for w in r0 if w['in_call'])}")
    print("     THE STRESS BURST CONSUMES THE IDLE SLACK, so this figure is a")
    print("     property of the probe build and must NOT be compared with the")
    print("     production ROM's 111-cycle sampled margin. The production ROM")
    print("     contains neither probe hook and its timing is unchanged --")
    print("     evidence/m1f-timing/water_vblank.txt is that measurement.")
    if outside:
        print(f"   *** {len(outside)} RENDERING-ENABLED R0 WRITE(S) OUTSIDE "
              f"VBLANK in this build ***")
        for w in outside[:3]:
            print(f"       frame cycle {w['cycle']}, bank {w['value']}, "
                  f"inside a far call: {w['in_call']}")
    print()

    print("-- WHAT THE ROM PUBLISHED --")
    calls = s.u16("probe_calls")
    ok = s.u16("probe_ok")
    bad = s.u16("probe_bad")
    r6bad = s.u16("probe_r6_bad")
    print(f"   probe_calls                        {calls}")
    print(f"   probe_ok                           {ok}")
    print(f"   probe_bad                          {bad}")
    print(f"   probe_r6_bad                       {r6bad}")
    print(f"   probe_burst                        {s.u16('probe_burst')}"
          f"   (the stress burst's calls; probe_calls counts the")
    print(f"                                      "
          f"one-per-frame hook only)")
    if bad:
        failures.append(f"the ROM counted {bad} failed far call(s)")
    if r6bad:
        failures.append(f"the ROM counted {r6bad} unrestored bank(s)")
    if ok != calls:
        failures.append(f"{calls - ok} far call(s) did not satisfy every "
                        f"check the ROM makes")
    if s.u16("probe_burst") == 0:
        failures.append("the stress burst made no far calls, so the NMI "
                        "coincidence of §5 could not have been exercised")
    if calls < a.frames // 2:
        failures.append(f"the ROM completed {calls} far calls in "
                        f"{a.frames} frames; the hook may not be running "
                        f"every frame")
    print()

    # ------------------------------------------------- the independent oracle
    # probe_entry returns table[tmp0 & 7] EOR (Y EOR $5A), with tmp0 and Y
    # both the low byte of frame_count at the call. Recomputed from the table
    # read out of the PRG IMAGE.
    print("-- THE RETURN VALUE, AGAINST AN INDEPENDENT ORACLE --")
    # probe_entry returns table[tmp0 & 7] EOR (Y EOR $5A), with tmp0 and Y
    # both the low byte of frame_count AT THE CALL -- captured at far_call
    # entry, not read from outside, because the NMI increments frame_count
    # before the main loop reaches the call.
    checked = mismatched = 0
    shown = 0
    for c in t.calls:
        f = c["frame"]
        want = table[f & 7] ^ ((f ^ PROBE_XOR) & 0xFF)
        got = c["retv"]
        checked += 1
        if got != want:
            mismatched += 1
            if shown < 3:
                shown += 1
                print(f"     frame_count ${f:02X}: got ${got:02X}, "
                      f"want ${want:02X}")
    print(f"   calls checked                      {checked}")
    print(f"   mismatched                         {mismatched}")
    print("     the expectation comes from the bank-2 table read out of the")
    print("     PRG image, so it cannot agree with the ROM by construction.")
    nocarry = sum(1 for c in t.calls if not c["carry"])
    print(f"   calls returning with C clear       {nocarry}")
    print("     `probe_entry` ends with `sec`, and the convention promises C")
    print("     survives the bank restore, so every one must return C set.")
    if nocarry:
        failures.append(f"{nocarry} far call(s) lost the callee's carry "
                        f"through the restore sequence")
    if checked == 0:
        failures.append("no return value was checked against the oracle")
    if mismatched:
        failures.append(f"{mismatched} return value(s) disagreed with the "
                        f"independent oracle")
    print()

    print("=" * 70)
    if failures:
        print("VERDICT: FAIL")
        for f in failures:
            print(f"  * {f}")
        return 1
    print("VERDICT: the far-call convention held on every observed call.")
    print("         Bank restored, window B untouched, R0 approved, R1-R5")
    print("         stable, return values correct against an independent")
    print("         oracle, and an NMI was exercised both during banked")
    print("         execution and inside the bank-switching sequence.")
    print("         SAMPLED, NOT EXHAUSTIVE: these are the frames measured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
