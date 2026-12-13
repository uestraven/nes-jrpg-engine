#!/usr/bin/env python3
"""M2-F.2 E.1-E (§10): EXHAUSTIVE raw-byte range-mapper qualification.

Every bound 5..49 plus the future-use 86 and 100 -- 47 bounds -- against all
256 possible raw input bytes: 12,032 bound/input combinations, each one
executed through the ACTUAL assembly acceptance and reduction paths.

§10 is explicit that the planning harness's output coverage and aggregate
rejection frequencies do NOT establish this: it let the generator supply the
byte, so it saw whatever the sequence happened to produce.

Exit status is non-zero on any mismatch.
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
LOAD = 0x0200
BOUNDS = list(range(5, 50)) + [86, 100]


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
        o = d / "s.o"
        subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none", "-o",
                        str(o), str(HERE / "sampler_e1e.s")], check=True,
                       capture_output=True)
        cfg = d / "s.cfg"
        cfg.write_text(
            "MEMORY { RAM: start = $0200, size = $0E00, file = %O, "
            "fill = yes, fillval = $00; }\n"
            "SEGMENTS { SAMP1: load = RAM, type = ro; }\n")
        img, dbg = d / "s.bin", d / "s.dbg"
        subprocess.run([LD65, "-C", str(cfg), "-o", str(img),
                        "--dbgfile", str(dbg), str(o)], check=True,
                       capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if line.startswith("sym") and "type=lab" in line:
                m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
                if m:
                    addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


def main():
    img, addr = build()
    bus = Bus(img)
    cpu = cpu_mod.CPU(bus)
    entry = addr["range_decide"]

    def decide(raw, n):
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc, cpu.a, cpu.x = entry, raw, n
        cpu.p = cpu_mod.FLAG_U
        for _ in range(4000):
            cpu.step()
            if cpu.pc == 0xFFFF:
                return bool(cpu.p & 0x01), cpu.a
        raise AssertionError("range_decide did not return")

    print("M2-F.2 E.1-E -- EXHAUSTIVE RANGE-MAPPER QUALIFICATION")
    print("=" * 78)
    print()
    print(f"  {len(BOUNDS)} bounds x 256 raw bytes = {len(BOUNDS) * 256:,} "
          f"combinations")
    print("  executed through the assembled 6502 acceptance and reduction")
    print("  paths, compared against an independent Python oracle.")
    print()
    print("  THE ORACLE (§10.2):")
    print("    threshold = floor(256 / n) * n        # may equal 256")
    print("    accepted  = raw < threshold")
    print("    result    = raw % n")
    print()

    bad_accept = bad_value = bad_range = 0
    bad_uniform = []
    pow2_rejects = 0
    print("  %5s %6s %10s %9s %9s %12s %10s" %
          ("n", "pow2", "threshold", "accepted", "rejected", "preimages",
           "verdict"))
    print("  " + "-" * 74)
    for n in BOUNDS:
        thr = (256 // n) * n
        pow2 = (n & (n - 1)) == 0
        counts = Counter()
        acc = rej = 0
        for raw in range(256):
            got_acc, got_val = decide(raw, n)
            want_acc = raw < thr
            if got_acc != want_acc:
                bad_accept += 1
            if got_acc:
                acc += 1
                counts[got_val] += 1
                if got_val != raw % n:
                    bad_value += 1
                if got_val >= n:
                    bad_range += 1
            else:
                rej += 1
                if pow2:
                    pow2_rejects += 1
        # equal preimage counts for every result
        uniform = len(set(counts.values())) == 1 and len(counts) == n
        if not uniform:
            bad_uniform.append(n)
        if n in (5, 6, 8, 16, 17, 32, 33, 43, 48, 49, 86, 100):
            print("  %5d %6s %10d %9d %9d %12s %10s"
                  % (n, "yes" if pow2 else "", thr, acc, rej,
                     f"{min(counts.values())}..{max(counts.values())}",
                     "ok" if uniform else "SKEWED"))
    print()
    print("  RESULTS")
    print(f"    wrong accept/reject decisions ............ {bad_accept}")
    print(f"    wrong reduced values .................... {bad_value}")
    print(f"    accepted values out of range ............ {bad_range}")
    print(f"    bounds with unequal preimage counts ..... "
          f"{bad_uniform or 'none'}")
    print(f"    rejections for bounds dividing 256 ...... {pow2_rejects}")
    print()
    print("  **THE THRESHOLD IS 256 FOR THREE BOUNDS AND THE ASSEMBLY NEVER")
    print("  REPRESENTS IT.** For n = 8, 16 and 32 the oracle's threshold is")
    print("  exactly 256, which cannot be held in a byte; the assembly takes")
    print("  a separate unconditional-acceptance path and reduces by masking,")
    print("  so acceptance semantics are preserved without the truncation")
    print("  that made the first prototype reject every draw for exactly")
    print("  those bounds.")
    print()
    ok = not (bad_accept or bad_value or bad_range or bad_uniform
              or pow2_rejects)
    print(f"  VERDICT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
