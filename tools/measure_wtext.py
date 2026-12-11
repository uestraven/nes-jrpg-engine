#!/usr/bin/env python3
"""The production text renderer's measured cost.

    python3 -I tools/measure_wtext.py

ASSIGNMENT 018 §5 asks for eight figures to be ESTABLISHED, and §5 is
explicit that the diagnostic renderer's 326-byte footprint must not be assumed
to be the complete production integration cost. This measures what the
production integration actually costs, on the `jrpg-text-fixture` ROM.

WHAT IT MEASURES

  * **text formatting cost** -- cycles from each emitter's entry to its `rts`,
    separately for a 16-character string, `dec8`, `dec16` and `clear`. The
    four are different code paths and a single "text costs N" figure would
    hide that `clear` is a fill and `dec16` is five rounds of repeated
    subtraction;
  * **VRAM queue consumption** -- the `ppubuf_len` delta each emitter
    appends, and the per-frame peak, against the 84-byte `Q_BUDGET_WORLD`;
  * **NMI duration** on frames that carry a text update, compared with frames
    that do not, because a queued text run is bytes the handler has to move;
  * **stack depth** inside the renderer, including the NMI's contribution --
    and the two are reported separately, because an interrupted call's depth
    includes the handler's frame and that is the handler's cost;
  * **refusals**, which must be zero in this fixture: §4 forbids silently
    truncating or discarding a required update, so a refusal is either back
    pressure the caller must retry or a caller bug.

WHAT IT DOES NOT MEASURE. Fixed-bank code, CHR allocation and persistent RAM
are LINKER facts, not runtime ones; they come from the map file and are in
`M2B_REPORT.md` §4 rather than here.

SAMPLED, NOT EXHAUSTIVE. M1-D.0's fourth acceptance condition applies.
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

Q_BUDGET_WORLD = 84

#: The emitters, by the `wtp_phase` the probe sets before calling them. The
#: probe's script is a pure function of `frame_count`, which is what makes a
#: measurement attributable to a particular emitter.
PHASE_NAME = {
    0: "wtext_write, 16 chars",
    1: "wtext_write, 15 chars",
    2: "wtext_dec8, 3 digits",
    3: "wtext_dec16, 5 digits",
    4: "wtext_write, 8 chars",
    5: "wtext_clear, 8 tiles",
    6: "wtext_write, 6 chars",
    7: "wtext_write, 6 chars at column 16",
}


def percentile(values, q):
    if not values:
        return None
    v = sorted(values)
    k = max(0, min(len(v) - 1, int(round((q / 100.0) * (len(v) - 1)))))
    return v[k]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=240)
    a = ap.parse_args()

    import support
    support.require_text_build()
    s = support.TextSession()

    prg = support.TEXT_ROM.with_suffix(".prg").read_bytes()
    nmi_entry = prg[-6] | (prg[-5] << 8)
    tick = s.addr("wtp_tick")
    banks = s.addr("mmc3_banks")

    print("PRODUCTION TEXT RENDERER: measured cost")
    print(f"  ROM          {support.TEXT_ROM.name}  (TEST-ONLY BUILD)")
    print(f"  wtp_tick     ${tick:04X}   NMI ${nmi_entry:04X}")
    print(f"  budget       Q_BUDGET_WORLD = {Q_BUDGET_WORLD} bytes per frame")
    print(f"  {a.frames} frames, one queued text update per frame")
    print()

    # ---- per-emitter cost, queue bytes and stack ----
    by_phase = collections.defaultdict(
        lambda: {"cycles": [], "queue": [], "own": [], "own_nmi": []})
    nmi_with_text, nmi_without = [], []
    peak_queue = 0
    in_tick = False
    t0 = sp0 = sp_min = phase = None
    nmis = 0
    q_before = None
    in_nmi, nmi_sp, nmi_t0 = False, None, None
    frame_had_text = False

    target = s.nes.frame + a.frames
    frame = s.nes.frame
    while s.nes.frame < target:
        pc, sp = s.nes.cpu.pc, s.nes.cpu.sp

        if s.nes.frame != frame:
            frame = s.nes.frame
            frame_had_text = False

        if pc == nmi_entry and not in_nmi:
            in_nmi, nmi_sp, nmi_t0 = True, sp, s.nes.cpu.cycles
            if in_tick:
                nmis += 1

        if pc == tick and not in_tick:
            in_tick = True
            t0, sp0, sp_min = s.nes.cpu.cycles, sp, sp
            nmis = 0
            q_before = s.u8("ppubuf_len")
            phase = None

        if in_tick:
            sp_min = min(sp_min, sp)

        s.nes.step_instruction()

        if in_nmi and s.nes.cpu.sp > nmi_sp:
            in_nmi = False
            dur = s.nes.cpu.cycles - nmi_t0
            (nmi_with_text if frame_had_text else nmi_without).append(dur)

        if in_tick and s.nes.cpu.sp > sp0:
            in_tick = False
            frame_had_text = True
            # THE PHASE IS READ AT EXIT, NOT AT ENTRY. `wtp_tick` writes
            # `wtp_phase` as its first action, so reading it on the entry
            # instruction gets the PREVIOUS frame's step -- which attributed
            # every cost figure to the wrong emitter and reported a 16-
            # character write as costing what a 6-character one does.
            phase = s.u8("wtp_phase")
            q_after = s.u8("ppubuf_len")
            e = by_phase[phase]
            if nmis == 0:
                e["cycles"].append(s.nes.cpu.cycles - t0)
                e["own"].append(sp0 - sp_min)
                e["queue"].append(q_after - q_before)
            else:
                e["own_nmi"].append(sp0 - sp_min)
            peak_queue = max(peak_queue, q_after)

    failures = []
    print("-- TEXT FORMATTING COST, by emitter --")
    print(f"   {'emitter':34}{'cycles':>8}{'queue':>7}{'stack':>7}{'n':>6}")
    for ph in sorted(by_phase):
        e = by_phase[ph]
        if not e["cycles"]:
            continue
        print(f"   {PHASE_NAME.get(ph, '?'):34}"
              f"{min(e['cycles']):8}{min(e['queue']):7}"
              f"{max(e['own']):7}{len(e['cycles']):6}")
    allc = [c for e in by_phase.values() for c in e["cycles"]]
    allq = [q for e in by_phase.values() for q in e["queue"]]
    allsp = [x for e in by_phase.values() for x in e["own"]]
    sp_nmi = [x for e in by_phase.values() for x in e["own_nmi"]]
    if not allc:
        failures.append("no uninterrupted emitter call was measured")
        print("   *** nothing measured ***")
        print()
    else:
        print(f"   {'ALL emitters, min / max cycles':34}"
              f"{min(allc):8}{max(allc):7}")
        print()
        print("-- VRAM QUEUE --")
        print(f"   bytes appended per update          "
              f"min {min(allq)}, max {max(allq)}")
        print(f"   peak ppubuf_len in any frame       "
              f"{peak_queue} of {Q_BUDGET_WORLD}")
        print("     A byte run costs its payload PLUS 4 in ppubuf_len -- the")
        print("     four header bytes. The terminator is written past the")
        print("     length and overwritten by the next command, so it is not")
        print("     charged. A FILL costs 5 whatever the count, which is why")
        print("     clearing is cheaper than writing.")
        if peak_queue > Q_BUDGET_WORLD:
            failures.append(f"the queue reached {peak_queue}, over the "
                            f"{Q_BUDGET_WORLD}-byte budget")
        print()
        print("-- STACK --")
        print(f"   renderer's own depth               {max(allsp)} bytes")
        print("     measured as (SP at wtp_tick entry) - (deepest SP inside)")
        if sp_nmi:
            print(f"   with an NMI in flight              "
                  f"{max(sp_nmi)} bytes")
            print(f"     the extra {max(sp_nmi) - max(allsp)} are the "
                  f"handler's, not the renderer's")
        print()

    print("-- NMI DURATION --")
    for label, vals in (("frames carrying a text update", nmi_with_text),
                        ("frames without one", nmi_without)):
        if vals:
            print(f"   {label:34}min {min(vals)}, median "
                  f"{percentile(vals, 50)}, max {max(vals)} cycles")
        else:
            print(f"   {label:34}none observed")
    if nmi_with_text and nmi_without:
        d = percentile(nmi_with_text, 50) - percentile(nmi_without, 50)
        print(f"   median difference                  {d:+} cycles")
        print("     THE WHOLE HANDLER, which overstates the vertical-blank")
        print("     cost by about 610 cycles: input_poll, apu_tick and the")
        print("     frame counters run after the last PPU register write.")
    print()

    print("-- REFUSALS --")
    wr, wb = s.u8("wtext_refused"), s.u8("wtext_bad")
    print(f"   wtext_refused (queue budget)       {wr}")
    print(f"   wtext_bad (out of range)           {wb}")
    print(f"   the probe's own refusal count      {s.u8('wtp_refused')}")
    print(f"   successful emitters                {s.u16('wtp_writes')}")
    if wr:
        failures.append(f"wtext_refused is {wr}: the budget refused a "
                        f"required update")
    if wb:
        failures.append(f"wtext_bad is {wb}: an out-of-range request, which "
                        f"is a caller bug")
    if s.u16("wtp_writes") < a.frames // 2:
        failures.append("the probe emitted almost nothing; the hook may not "
                        "be running")
    print()

    print("-- MAPPER, unchanged by text --")
    r = [s.u8_at(banks + i) for i in range(8)]
    defs = support.world_defs(support.TEXT_GEN)
    approved = {defs[f"WATER_BANK{i}"] for i in range(defs["WATER_FRAMES"])}
    print(f"   R0 now {r[0]} (approved {sorted(approved)}), R1 {r[1]}, "
          f"R2-R5 {r[2:6]}, R6 {r[6]}, R7 {r[7]}")
    if r[0] not in approved:
        failures.append(f"R0 is {r[0]}, not an approved water bank")
    if r[1] != 2:
        failures.append(f"R1 is {r[1]}, not 2: the font's window moved")
    print("     R1 IS THE FONT'S WINDOW and must never drift -- that is what")
    print("     makes the glyphs identical under every water bank.")
    print()

    print("=" * 70)
    if failures:
        print("VERDICT: FAIL")
        for f in failures:
            print(f"  * {f}")
        return 1
    print("VERDICT: every observed text update was accepted, the queue stayed")
    print("         inside Q_BUDGET_WORLD, and R1 did not move.")
    print("         SAMPLED, NOT EXHAUSTIVE: these are the frames measured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
