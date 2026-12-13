#!/usr/bin/env python3
"""M2-F.2 planning §1: the range sampler, VERIFIED rather than assumed.

The first version of this harness ignored the returned carry flag, so an
exhausted retry budget was indistinguishable from an accepted sample -- which
is precisely how the threshold-256 defect survived: for n = 8, 16 and 32 the
assembly rejected every draw and the harness recorded the exhausted value as
a sample.

This one checks C, reduces independently in Python, and compares.
"""
import pathlib
import re
import subprocess
import sys
import tempfile
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
from nesemu import cpu as cpu_mod                                  # noqa: E402

CA65 = "/home/paulcoh/.local/cc65-2.19/bin/ca65"
LD65 = "/home/paulcoh/.local/cc65-2.19/bin/ld65"
STATE, LOAD = 0x0100, 0x0200
MASK = 0xFFFFFFFF


def ref_step(x):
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
        for src in ("rng_candidates.s", "scheduler_candidates.s"):
            o = d / (src + ".o")
            subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none",
                            "-o", str(o), str(HERE / src)], check=True,
                           capture_output=True)
            objs.append(str(o))
        img, dbg = d / "p.bin", d / "p.dbg"
        subprocess.run([LD65, "-C", str(HERE / "plan.cfg"), "-o", str(img),
                        "--dbgfile", str(dbg)] + objs, check=True,
                       capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if line.startswith("sym") and "type=lab" in line:
                m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
                if m:
                    addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


def call(bus, cpu, at, a=0, x=0, y=0, limit=20000):
    cpu.sp = 0xFD
    bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
    cpu.pc, cpu.a, cpu.x, cpu.y = at, a, x, y
    cpu.p = cpu_mod.FLAG_U
    used = 0
    for _ in range(limit):
        used += cpu.step()
        if cpu.pc == 0xFFFF:
            return used, cpu.a, bool(cpu.p & 0x01)
    raise AssertionError(f"${at:04X} did not return")


def state_of(bus):
    return sum(bus.mem[STATE + i] << (8 * i) for i in range(4))


def set_state(bus, x):
    for i in range(4):
        bus.mem[STATE + i] = (x >> (8 * i)) & 0xFF


def main():
    img, addr = build()
    print("M2-F.2 PLANNING §1 -- RANGE SAMPLER VERIFICATION")
    print("=" * 78)
    print()

    # ---- 1. the generator matches an independent reference ----------------
    print("1. THE EXECUTED 6502 AGAINST AN INDEPENDENT REFERENCE (§5)")
    print()
    print("   The GF(2) period proof is about a transition; it says nothing")
    print("   about whether the assembly implements that transition. Checked")
    print("   here over several seeds and long sequences.")
    print()
    bad = 0
    for seed in (0x2C9EA17B, 0x00000001, 0xFFFFFFFF, 0x80000000, 0x0000FF00,
                 0xDEADBEEF):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        set_state(bus, seed)
        ref = seed
        mism = 0
        for _ in range(2000):
            _c, a, _f = call(bus, cpu, addr["xorshift32_c"])
            ref = ref_step(ref)
            if state_of(bus) != ref or a != (ref & 0xFF):
                mism += 1
        bad += mism
        print(f"   seed ${seed:08X}: 2,000 steps, {mism} mismatch(es)")
    print()
    print(f"   TOTAL MISMATCHES: {bad}")
    print("   The returned A is the low byte of the new state in every case,")
    print("   which is the output-byte selection the proposal recommends.")
    print()

    # ---- 2. every supported bound, with the carry checked -----------------
    print("2. EVERY SUPPORTED BOUND, CARRY CHECKED, OUTPUT VERIFIED")
    print()
    print("   Bounds n = spread + 1 for spread in 4..48, plus the future")
    print("   n = 86 and n = 100 cases §1 names. 20,000 attempts each.")
    print()
    print("   %5s %7s %9s %9s %9s %9s %10s" %
          ("n", "pow2", "accepted", "rejected", "min", "max", "verdict"))
    print("   " + "-" * 70)
    problems = []
    for n in sorted({s + 1 for s in range(4, 49)} | {86, 100}):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        set_state(bus, 0x2C9EA17B)
        acc, rej = 0, 0
        seen = Counter()
        for _ in range(20000):
            _c, a, carry = call(bus, cpu, addr["range_reject"], a=n)
            if carry:
                acc += 1
                seen[a] += 1
            else:
                rej += 1
        pow2 = (n & (n - 1)) == 0
        lo = min(seen) if seen else -1
        hi = max(seen) if seen else -1
        ok = acc > 0 and lo == 0 and hi == n - 1 and len(seen) == n
        if not ok:
            problems.append(f"n={n}: accepted {acc}, values {lo}..{hi}, "
                            f"{len(seen)} distinct of {n}")
        if n in (5, 6, 8, 16, 17, 32, 33, 43, 49, 86, 100):
            print("   %5d %7s %9d %9d %9d %9d %10s"
                  % (n, "yes" if pow2 else "", acc, rej, lo, hi,
                     "ok" if ok else "PROBLEM"))
    print()
    if problems:
        print("   PROBLEMS")
        for p in problems:
            print(f"     !! {p}")
    else:
        print("   Every bound 5..49 plus 86 and 100 produced the complete")
        print("   value range with no gaps and no out-of-range value.")
    print()

    # ---- 3. uniformity of the reduced value -------------------------------
    print("3. UNIFORMITY OF THE REDUCED VALUE")
    print()
    print("   %5s %12s %12s %14s" % ("n", "samples", "chi-square", "verdict"))
    print("   " + "-" * 50)
    for n in (5, 8, 16, 32, 43, 49, 86, 100):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        set_state(bus, 0x2C9EA17B)
        seen = Counter()
        tries = 0
        while sum(seen.values()) < 60000 and tries < 200000:
            tries += 1
            _c, a, carry = call(bus, cpu, addr["range_reject"], a=n)
            if carry:
                seen[a] += 1
        tot = sum(seen.values())
        e = tot / n
        chi = sum((seen[v] - e) ** 2 / e for v in range(n))
        # a rough 99.9% upper bound for n-1 d.o.f.
        import math
        k = n - 1
        crit = k + 3.09 * math.sqrt(2 * k) + 2
        print("   %5d %12d %12.1f %14s"
              % (n, tot, chi, "uniform" if chi <= crit else "SKEWED"))
    print()

    # ---- 4. the exhausted-budget contract ---------------------------------
    print("4. THE EXHAUSTED-BUDGET CONTRACT (§1)")
    print()
    print("   An exhausted budget must produce no completed sample. With the")
    print("   threshold defect present it exhausted on EVERY call for n = 8,")
    print("   16 and 32; with it corrected those bounds cannot reject at all.")
    print()
    worst = 43
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    set_state(bus, 0x2C9EA17B)
    acc = rej = 0
    for _ in range(200000):
        _c, _a, carry = call(bus, cpu, addr["range_reject"], a=worst)
        if carry:
            acc += 1
        else:
            rej += 1
    print(f"   n = {worst} (worst bound), 200,000 calls:")
    print(f"     accepted {acc:,}   budget-exhausted {rej:,}   "
          f"({100.0 * rej / (acc + rej):.4f}%)")
    print(f"   Expected exhaustion with a 4-draw budget: "
          f"{100.0 * (1 - 215 / 256) ** 4:.4f}%")
    print()
    for n in (8, 16, 32):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        set_state(bus, 0x2C9EA17B)
        rej = sum(0 if call(bus, cpu, addr["range_reject"], a=n)[2] else 1
                  for _ in range(5000))
        print(f"   n = {n:3d} (power of two): {rej} rejection(s) in 5,000 "
              f"-- must be 0")
    print()

    # ---- 5. cost, measured ------------------------------------------------
    print("5. COST, MEASURED -- SUBTRACT-SHIFT AGAINST THE OLD O(256/n)")
    print()
    print("   %5s %14s %14s" % ("n", "cycles (accept)", "note"))
    print("   " + "-" * 44)
    for n in (5, 8, 16, 32, 43, 49, 86, 100):
        bus = Bus(img)
        cpu = cpu_mod.CPU(bus)
        set_state(bus, 0x2C9EA17B)
        best = None
        for _ in range(200):
            c, _a, carry = call(bus, cpu, addr["range_reject"], a=n)
            if carry:
                best = c if best is None else min(best, c)
        note = "mask path" if (n & (n - 1)) == 0 else ""
        print("   %5d %14d %14s" % (n, best, note))
    print()
    print("   THE COST STILL RISES AS n FALLS, BUT FAR LESS. The ladder's")
    print("   up-phase shifts n left until doubling would exceed the value,")
    print("   so a small n needs more shifts -- seven for n = 5 against two")
    print("   for n = 43. Measured, n = 5 costs 675 cycles against n = 43's")
    print("   541: a 25% spread, where repeated subtraction produced a 2x")
    print("   spread at the ROUND level (12,555 cycles at agility 1 against")
    print("   6,958 at agility 100). The power-of-two bounds are cheapest")
    print("   because they skip both the threshold and the ladder.")
    print()
    print("   AN EARLIER DRAFT OF THIS LINE SAID THE COST NO LONGER RISES AS")
    print("   n FALLS, WHICH THE TABLE ABOVE IT CONTRADICTS. Corrected.")
    return 1 if (problems or bad) else 0


if __name__ == "__main__":
    sys.exit(main())
