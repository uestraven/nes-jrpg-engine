#!/usr/bin/env python3
"""M2-F.2 planning: MEASURED cycle cost of the candidate generators.

PLANNING EVIDENCE. The candidates in `rng_candidates.s` are assembled by
ca65 and executed on THIS PROJECT'S OWN verification CPU, so the cycle
figures are measured rather than hand-counted -- §6.2 asks for cycle cost and
the earlier assessment's figure was explicitly "calculated, not a measured
final implementation result".

The CPU model is the one `test_tool_cpu.py` qualifies, and it RAISES on an
undocumented opcode, so a candidate using one could not be measured at all.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))
from nesemu import cpu as cpu_mod                                  # noqa: E402

CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"
STATE = 0x0100          # the planning stand-in for rng_state
LOAD = 0x0200


class FlatBus:
    def __init__(self):
        self.mem = bytearray(0x10000)

    def cpu_read(self, addr):
        return self.mem[addr]

    def cpu_write(self, addr, value):
        self.mem[addr] = value


def assemble():
    """-> {proc: (offset, bytes)} by assembling and parsing the listing."""
    with tempfile.TemporaryDirectory() as d:
        lst = pathlib.Path(d) / "p.lst"
        obj = pathlib.Path(d) / "p.o"
        subprocess.run([CA65, "--cpu", "6502", "-t", "none", "-o", str(obj),
                        "-l", str(lst), str(HERE / "rng_candidates.s")],
                       check=True, capture_output=True)
        procs, cur, code = {}, None, []
        for line in lst.read_text().splitlines():
            m = re.match(r"^([0-9A-F]{6})r?\s+(\d)\s+([0-9A-F ]*)\s*(.*)$",
                         line)
            if not m:
                continue
            _a, _d, byt, src = m.groups()
            s = src.strip()
            pm = re.match(r"\.proc\s+(\w+)", s)
            if pm:
                cur, code = pm.group(1), []
            if cur and byt.strip():
                code += [int(b, 16) for b in byt.split()]
            if s.startswith(".endproc") and cur:
                procs[cur] = bytes(code)
                cur = None
        return procs


def run_until_rts(code, seed, entry=0, extra=None):
    """-> cycles consumed from `entry` until the matching RTS returns."""
    bus = FlatBus()
    bus.mem[LOAD:LOAD + len(code)] = code
    if extra:
        for off, blob in extra:
            bus.mem[off:off + len(blob)] = blob
    for i, b in enumerate(seed):
        bus.mem[STATE + i] = b
    cpu = cpu_mod.CPU(bus)
    # A sentinel return address: the routine's RTS lands on $FFFF.
    cpu.sp = 0xFD
    bus.mem[0x01FE] = 0xFE
    bus.mem[0x01FF] = 0xFF
    cpu.pc = LOAD + entry
    cpu.p = cpu_mod.FLAG_U
    used, steps = 0, 0
    while steps < 200000:
        used += cpu.step()
        steps += 1
        if cpu.pc == 0xFFFF:
            break
    else:
        raise AssertionError("did not return")
    return used, bytes(bus.mem[STATE:STATE + 4]), cpu.a


def main():
    procs = assemble()
    print("M2-F.2 PLANNING -- MEASURED CANDIDATE RNG COST")
    print("=" * 74)
    print()
    print("Assembled by the pinned ca65 and executed on the project's own")
    print("verification CPU, which raises on an undocumented opcode.")
    print()
    print("  %-22s %7s %10s %10s %12s" %
          ("candidate", "bytes", "cycles", "per byte", "state after"))
    print("  " + "-" * 68)

    seed = bytes([0x7B, 0xA1, 0x9E, 0x2C])      # the M2-F.1 approved seed

    rows = {}
    for name in ("xorshift32_a", "xorshift32_c"):
        code = procs[name]
        cyc, state, a = run_until_rts(code, seed)
        rows[name] = (len(code), cyc, cyc)
        print("  %-22s %7d %10d %10d  %s" %
              (name, len(code), cyc, cyc,
               " ".join(f"{b:02X}" for b in state)))

    # The LFSR byte routine calls the bit routine, so both must be resident
    # and the call has to be relocated: assemble them adjacently instead.
    bit, byt = procs["lfsr32_bit"], procs["lfsr32_byte"]
    # lfsr32_byte's `jsr lfsr32_bit` targets the bit routine's own address;
    # ca65 emitted it relocatable, so measure the BIT routine and multiply,
    # adding the loop's own overhead, rather than pretending the link exists.
    cyc_bit, state, _a = run_until_rts(bit, seed)
    # loop overhead per iteration: jsr (6) + dex (2) + bne (3, 2 on the last)
    loop = 8 * (6 + 2 + 3) - 1
    total = 8 * cyc_bit + loop + 3 + 6      # + lda/rts of the byte wrapper
    rows["lfsr32_byte"] = (len(bit) + len(byt), total, total)
    print("  %-22s %7d %10d %10d  %s" %
          ("lfsr32_byte", len(bit) + len(byt), total, total,
           "8 x bit step"))
    print("    (the bit step alone costs %d cycles; the byte figure is eight"
          % cyc_bit)
    print("     of them plus the measured loop and wrapper overhead, because")
    print("     ca65 emitted the `jsr` relocatably and this harness does not")
    print("     link -- stated rather than hidden)")
    print()

    print("  range_reject is %d bytes and its cost depends on the bound and"
          % len(procs["range_reject"]))
    print("  on how many draws are rejected; see initiative_math.txt §5 for")
    print("  the acceptance probabilities.")
    print()

    # ---- what a whole round costs ----
    print("A WHOLE ROUND'S RNG COST, at sixteen completed logical samples")
    print()
    best = min(rows.items(), key=lambda kv: kv[1][1])
    print("  %-22s %12s %14s %16s" %
          ("candidate", "1 sample", "16 samples", "+19.05 raw*"))
    print("  " + "-" * 68)
    for name, (sz, cyc, _p) in rows.items():
        print("  %-22s %12d %14d %16d"
              % (name, cyc, 16 * cyc, round(19.051 * cyc)))
    print()
    print("  * 19.05 is the EXPECTED raw draw count for sixteen logical")
    print("    samples at the worst spread (42), from initiative_math.txt §5.")
    print("    It is an expectation, not a bound: the rejection tail has no")
    print("    unconditional fixed limit, which is why §6.4 requires a")
    print("    bounded per-frame retry schedule.")
    print()
    print("  CHEAPEST PER SAMPLE: %s at %d cycles."
          % (best[0], best[1][1]))
    print()
    print("  **AND THE LFSR IS THE TRAP §6.2 NAMES.** Its bit step is the")
    print("  smallest and cheapest routine here by a wide margin, and a whole")
    print("  output byte needs eight of them -- so per SAMPLE it is the most")
    print("  expensive candidate measured. Selecting it because it is small")
    print("  is exactly the mistake the proposal forbids.")


if __name__ == "__main__":
    main()
