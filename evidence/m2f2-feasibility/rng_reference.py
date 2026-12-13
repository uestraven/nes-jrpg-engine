#!/usr/bin/env python3
"""M2-F.2 E.1-D (§9): executed RNG against an independent reference.

§9.2: "Compare the entire updated 32-bit state and returned output byte after
every step. A matching output byte without a matching full state is
insufficient." Hard assertions; non-zero exit on any mismatch.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
from nesemu import cpu as cpu_mod                                  # noqa: E402

CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"
LD65 = "/home/paulcoh/.local/cc65-2.19/bin/ld65"
LOAD, STATE = 0x0200, 0x0100
MASK = 0xFFFFFFFF
PLAN = REPO / "evidence" / "m2f2-planning"


def reference(x):
    """§9.1's transition, unsigned 32-bit, masked where the language needs it."""
    x ^= (x << 8) & MASK
    x ^= x >> 9
    x ^= (x << 23) & MASK
    return x & MASK


class Bus:
    def __init__(self, img):
        self.mem = bytearray(0x10000)
        self.mem[LOAD:LOAD + len(img)] = img

    def cpu_read(self, a):
        return self.mem[a]

    def cpu_write(self, a, v):
        self.mem[a] = v


def build():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        objs = []
        for src in (PLAN / "rng_candidates.s", PLAN / "scheduler_candidates.s"):
            o = d / (src.name + ".o")
            subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none",
                            "-o", str(o), str(src)], check=True,
                           capture_output=True)
            objs.append(str(o))
        img, dbg = d / "p.bin", d / "p.dbg"
        subprocess.run([LD65, "-C", str(PLAN / "plan.cfg"), "-o", str(img),
                        "--dbgfile", str(dbg)] + objs, check=True,
                       capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if line.startswith("sym") and "type=lab" in line:
                m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
                if m:
                    addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


SEEDS = [
    ("the accepted M2-F.1 fixed seed", 0x2C9EA17B),
    ("single bit, lowest",             0x00000001),
    ("single bit, byte 1",             0x00000100),
    ("single bit, byte 2",             0x00010000),
    ("single bit, highest",            0x80000000),
    ("all ones",                       0xFFFFFFFF),
    ("high byte only",                 0xFF000000),
    ("low byte only",                  0x000000FF),
    ("mixed A",                        0xDEADBEEF),
    ("mixed B",                        0x13579BDF),
]


def main():
    img, addr = build()
    entry = addr["xorshift32_c"]
    print("M2-F.2 E.1-D -- EXECUTED RNG AGAINST AN INDEPENDENT REFERENCE")
    print("=" * 78)
    print()
    print("  x ^= x << 8 ; x ^= x >> 9 ; x ^= x << 23   (unsigned 32-bit)")
    print("  returns the LOW BYTE of the updated state")
    print()
    print("  FULL STATE compared after EVERY step, not just the output byte.")
    print()

    failures = []
    print("  %-32s %7s %10s %12s" %
          ("seed", "steps", "mismatches", "verdict"))
    print("  " + "-" * 66)
    for label, seed in SEEDS:
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        for i in range(4):
            bus.mem[STATE + i] = (seed >> (8 * i)) & 0xFF
        ref = seed
        mism = 0
        STEPS = 1500
        for _ in range(STEPS):
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc, cpu.p = entry, cpu_mod.FLAG_U
            # poison the registers and the generator's scratch, so a routine
            # that depended on an incoming value would be caught
            cpu.a, cpu.x, cpu.y = 0x5A, 0xA5, 0x3C
            for s in range(0x10, 0x14):
                bus.mem[s] = 0x5A
            for _ in range(4000):
                cpu.step()
                if cpu.pc == 0xFFFF:
                    break
            ref = reference(ref)
            got = sum(bus.mem[STATE + i] << (8 * i) for i in range(4))
            if got != ref or cpu.a != (ref & 0xFF):
                mism += 1
        if mism:
            failures.append((label, mism))
        print("  %-32s %7d %10d %12s"
              % (label, STEPS, mism, "ok" if not mism else "MISMATCH"))
    print()

    # ---- zero state ----
    print("  ZERO STATE: a linear map sends 0 to 0, so a seed of zero is a")
    print("  fixed point and must be prevented at seeding, not detected later.")
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    for i in range(4):
        bus.mem[STATE + i] = 0
    for n in range(5):
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc, cpu.p = entry, cpu_mod.FLAG_U
        for _ in range(4000):
            cpu.step()
            if cpu.pc == 0xFFFF:
                break
    stuck = all(bus.mem[STATE + i] == 0 for i in range(4))
    print(f"    five steps from a zero state leave it zero: {stuck} "
          f"(must be True -- it is the defect NC01 demonstrates)")
    print()

    # ---- scratch and register clobbers ----
    print("  REGISTER AND SCRATCH CLOBBERS (§9.2)")
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    for i, b in enumerate((0x7B, 0xA1, 0x9E, 0x2C)):
        bus.mem[STATE + i] = b
    for s in range(0x10, 0x20):
        bus.mem[s] = 0xC3
    cpu.sp = 0xFD
    bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
    cpu.pc, cpu.p = entry, cpu_mod.FLAG_U
    cpu.a, cpu.x, cpu.y = 0x11, 0x22, 0x33
    for _ in range(4000):
        cpu.step()
        if cpu.pc == 0xFFFF:
            break
    clob = [f"${s:02X}" for s in range(0x10, 0x20)
            if bus.mem[s] != 0xC3]
    print(f"    zero-page bytes clobbered: {', '.join(clob)}")
    print(f"    Y preserved: {cpu.y == 0x33}   X preserved: {cpu.x == 0x22}")
    print("    The generator owns tmp0-tmp3 ($10-$13). **NO CALLER MAY KEEP")
    print("    STATE THERE** -- the first planning mapper did and its modulo")
    print("    loop spun on rubbish.")
    print()

    ok = not failures and stuck
    print(f"  VERDICT: {'PASS' if ok else 'FAIL'}")
    if failures:
        for label, n in failures:
            print(f"    !! {label}: {n} mismatches")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
