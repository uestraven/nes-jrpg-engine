#!/usr/bin/env python3
"""M2-F.2 planning: the itemized PRG estimate, MEASURED where possible.

§13.2 requires a revised itemized estimate and says the earlier ~900-byte
figure predates M2-F.1 and cannot be treated as occupancy. Every component
below that could be written out as planning assembly was, and ca65 measured
it; the rest are named as ESTIMATES and marked.
"""
import pathlib
import re
import subprocess
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"


def sizes(src):
    with tempfile.TemporaryDirectory() as d:
        lst = pathlib.Path(d) / "p.lst"
        subprocess.run([CA65, "--cpu", "6502", "-t", "none",
                        "-o", str(pathlib.Path(d) / "p.o"), "-l", str(lst),
                        str(HERE / src)], check=True, capture_output=True)
        out, cur = {}, None
        for line in lst.read_text().splitlines():
            m = re.match(r"^([0-9A-F]{6})r?\s+(\d)\s+([0-9A-F ]*)\s*(.*)$",
                         line)
            if not m:
                continue
            _a, _d, byt, src_txt = m.groups()
            s = src_txt.strip()
            pm = re.match(r"\.proc\s+(\w+)", s)
            if pm:
                cur = pm.group(1)
                out[cur] = 0
            if cur and byt.strip():
                out[cur] += len(byt.split())
            if s.startswith(".endproc"):
                cur = None
        return out


def main():
    rng = sizes("rng_candidates.s")
    sch = sizes("scheduler_candidates.s")

    print("M2-F.2 PLANNING -- ITEMIZED PRG ESTIMATE")
    print("=" * 74)
    print()
    print("MEASURED means ca65 assembled a written-out candidate and this")
    print("counted its bytes. ESTIMATE means no code exists yet and the figure")
    print("is a judgement. The two are never added without saying which is")
    print("which, because §13.2 exists precisely because an older estimate got")
    print("quoted as occupancy.")
    print()

    measured = [
        ("RNG: xorshift32 (8,9,23)", rng["xorshift32_c"]),
        ("unbiased range mapper, bounded retries", rng["range_reject"]),
        ("bounded subtract-shift reduction", rng["reduce"]),
        ("eligibility: participate", sch["eligible"]),
        ("eligibility: schedulable", sch["schedulable"]),
        ("initiative arithmetic, 16-bit signed", sch["init_one"]),
        ("order construction", sch["build_order"]),
        ("insertion sort", sch["sort_order"]),
        ("total-order comparator", sch["before"]),
        ("actor selection with skip", sch["next_actor"]),
        ("turn completion, single-consume", sch["complete_turn"]),
        ("round-boundary maintenance", sch["round_begin"]),
    ]
    print("  %-46s %8s %10s" % ("component", "bytes", "class"))
    print("  " + "-" * 68)
    tm = 0
    for name, n in measured:
        tm += n
        print("  %-46s %8d %10s" % (name, n, "MEASURED"))
    print("  %-46s %8d %10s" % ("subtotal, measured", tm, ""))
    print()

    estimates = [
        ("round-roll driver loop (16 samples, resumable)", 90),
        ("scheduler state machine in bank 5", 180),
        ("party/enemy actor publication to bank 4", 70),
        ("empty-population safe hold (§10.2)", 60),
        ("formation-replacement order invalidation (§10.3)", 40),
        ("bank 4: consume published actor, drop the manual selector", 60),
    ]
    print("  %-46s %8s %10s" % ("component", "bytes", "class"))
    print("  " + "-" * 68)
    te = 0
    for name, n in estimates:
        te += n
        print("  %-46s %8d %10s" % (name, n, "ESTIMATE"))
    print("  %-46s %8d %10s" % ("subtotal, estimated", te, ""))
    print()
    print("  %-46s %8d" % ("TOTAL (measured + estimated)", tm + te))
    print()
    print("  Bank 5 holds 530 of 8,192 bytes today, so 7,662 are free in one")
    print("  contiguous run. The whole figure above fits with room to spare,")
    print("  and bank 5 is where §12.1 puts all of it except the last row.")
    print()
    print("  THE EARLIER ~900-BYTE ASSESSMENT FIGURE IS IN THE SAME REGION,")
    print("  which is reassuring and is not confirmation: that figure was for")
    print("  a different design on a different baseline, and this one is")
    print("  itemized against the accepted field layout.")
    print()
    print("FIXED BANK -- THE ACTUAL DECISION GATE (§13.3)")
    print()
    print("  Bank 63 world-code occupancy is 4,290 of the ratified 4,295")
    print("  ceiling: FIVE BYTES, and §13.3 says they are not automatically")
    print("  authorized.")
    print()
    print("  The M2-F.1 precedent is exact and is the reason to expect this to")
    print("  be tight: `battle_init_combat` is an 18-byte trampoline plus one")
    print("  3-byte `jsr` = 21 bytes, and a variant taking a mode in Y needed")
    print("  two call sites at 28 bytes, which would have breached the")
    print("  ceiling. A SECOND far-call target in bank 5 -- the scheduler")
    print("  entry, distinct from the initializer -- costs the same shape:")
    print()
    print("    18 bytes  a second trampoline, or")
    print("     ~8 bytes a parameterised entry reusing the existing one")
    print("              (set far_addr from a table indexed by a mode byte)")
    print("     +3 bytes per call site")
    print()
    print("  **EVEN THE CHEAPEST ARRANGEMENT EXCEEDS FIVE BYTES.** An explicit")
    print("  additional fixed-bank authorization request is therefore expected")
    print("  to be necessary, and §13.3 requires it be submitted rather than")
    print("  worked around. The alternative §13.3 lists -- reusing the")
    print("  existing transition infrastructure -- is the one worth costing")
    print("  first, because `battle_compose` already calls bank 5 and a")
    print("  scheduler tick could be dispatched through a mode byte the")
    print("  callee reads, at a cost of roughly 8 fixed bytes rather than 21.")
    print()
    print("  No arrangement is recommended here. §20 D7 and D10 reserve both")
    print("  the execution architecture and the resource authorization.")


if __name__ == "__main__":
    main()
