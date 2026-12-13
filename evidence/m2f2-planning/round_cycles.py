#!/usr/bin/env python3
"""M2-F.2 planning: the MEASURED cost of one whole round's scheduling.

§14.2 requires the maximum scheduled workload calculated for eight eligible
combatants, sixteen logical samples, worst rejection behaviour, both numerical
extremes, maximum sorting comparisons and actor selection through unavailable
entries. §14.3 forbids assuming it fits in one frame merely because it is
smaller than a sampled idle figure.

The candidate routines are assembled AND LINKED to a flat image, then executed
on the project's own verification CPU, so these are measurements of real 6502
code rather than instruction-count guesses.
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
LOAD = 0x0200

# Stand-ins clear of the linked code image; see scheduler_candidates.s.
CB_FLAGS, CB_EAGI, CB_INIT, CB_TIE = 0x0600, 0x0610, 0x0620, 0x0628
CB_ORDER, CB_TURN, CB_ROUND, ACT_ACTOR = 0x0630, 0x0640, 0x0641, 0x0642
STATE = 0x0100

LIVE, ALIVE, ACTED, FLED = 0x01, 0x04, 0x10, 0x20


class FlatBus:
    def __init__(self, image):
        self.mem = bytearray(0x10000)
        self.mem[LOAD:LOAD + len(image)] = image

    def cpu_read(self, addr):
        return self.mem[addr]

    def cpu_write(self, addr, value):
        self.mem[addr] = value


def build():
    """-> (image, {proc: address}) from ld65's DEBUG FILE.

    **THE ADDRESSES COME FROM THE LINKER, NOT FROM ARITHMETIC.** A first
    version derived them by adding per-proc listing sizes to segment starts
    and put `init_one` inside the next segment -- the verification CPU then
    executed `$7C`, an undocumented opcode, and raised. That is the CPU model
    doing its job, and it is also the reason `maplib` reads the debug file
    rather than reconstructing layout.
    """
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        objs = []
        for src in ("rng_candidates.s", "scheduler_candidates.s"):
            o = d / (src + ".o")
            # -g, or the debug file has no symbols at all: the first run of
            # this produced an empty `sym` section and a KeyError.
            subprocess.run([CA65, "--cpu", "6502", "-g", "-t", "none",
                            "-o", str(o), str(HERE / src)],
                           check=True, capture_output=True)
            objs.append(str(o))
        img, dbg = d / "plan.bin", d / "plan.dbg"
        subprocess.run([LD65, "-C", str(HERE / "plan.cfg"), "-o", str(img),
                        "--dbgfile", str(dbg)] + objs,
                       check=True, capture_output=True)
        addr = {}
        for line in dbg.read_text().splitlines():
            if not line.startswith("sym"):
                continue
            m = re.search(r'name="([^"]+)".*?val=0x([0-9A-Fa-f]+)', line)
            if m and "type=lab" in line:
                # setdefault, not assignment: a name can appear more than
                # once and last-wins picked a later duplicate, which sent
                # execution into the next segment and raised on `$7C`.
                addr.setdefault(m.group(1), int(m.group(2), 16))
        return img.read_bytes(), addr


def call(bus, cpu, at, a=0, x=0, y=0):
    cpu.sp = 0xFD
    bus.mem[0x01FE] = 0xFE
    bus.mem[0x01FF] = 0xFF
    cpu.pc = at
    cpu.a, cpu.x, cpu.y = a, x, y
    cpu.p = cpu_mod.FLAG_U
    used = 0
    for _ in range(300000):
        used += cpu.step()
        if cpu.pc == 0xFFFF:
            return used, cpu.a, bool(cpu.p & 0x01)
    raise AssertionError(f"routine at ${at:04X} did not return")


def setup(bus, agis, flags):
    for i in range(8):
        bus.mem[CB_EAGI + i] = agis[i]
        bus.mem[CB_FLAGS + i] = flags[i]
        bus.mem[CB_INIT + i] = 0
        bus.mem[CB_TIE + i] = 0
        bus.mem[CB_ORDER + i] = 0xFF
    for i, b in enumerate((0x7B, 0xA1, 0x9E, 0x2C)):
        bus.mem[STATE + i] = b
    bus.mem[CB_TURN] = 0
    bus.mem[ACT_ACTOR] = 0xFF


def main():
    img, addr = build()
    print("M2-F.2 PLANNING -- MEASURED COST OF ONE ROUND'S SCHEDULING")
    print("=" * 74)
    print()
    print("Assembled, LINKED and executed on the verification CPU. The NTSC")
    print("frame is 29,781 cycles; the worst sampled M2-F.1 battle frame left")
    print("19,873 idle, which §14.1 says is not a budget available for reuse.")
    print()

    scenarios = [
        ("eight combatants, agi 100 (mid range)", [100] * 8,
         [LIVE | ALIVE] * 8),
        ("eight combatants, agi 255 (upper saturation)", [255] * 8,
         [LIVE | ALIVE] * 8),
        ("eight combatants, agi 1 (lower saturation)", [1] * 8,
         [LIVE | ALIVE] * 8),
        ("eight combatants, agi 84 (worst spread 42)", [84] * 8,
         [LIVE | ALIVE] * 8),
        ("four live, four empty", [100, 0, 100, 0, 100, 0, 100, 0],
         [LIVE | ALIVE, 0] * 4),
        ("one live only", [100] + [0] * 7, [LIVE | ALIVE] + [0] * 7),
        ("none eligible", [0] * 8, [0] * 8),
        ("all present, all KO", [100] * 8, [LIVE] * 8),
        ("four live, four FLED", [100] * 8,
         [LIVE | ALIVE, LIVE | ALIVE | FLED] * 4),
    ]

    print("  %-44s %9s %9s %9s" %
          ("scenario", "roll", "build+sort", "select+done"))
    print("  " + "-" * 74)
    worst = 0
    for name, agis, flags in scenarios:
        bus = FlatBus(img)
        cpu = cpu_mod.CPU(bus)
        setup(bus, agis, flags)

        roll = call(bus, cpu, addr["round_begin"])[0]
        # EIGHT initiative-range samples and EIGHT unrestricted tie bytes,
        # in ascending slot order, for ELIGIBLE combatants only (§6.5).
        #
        # **THE CARRY IS HONOURED.** An exhausted budget yields no sample: no
        # initiative is computed from the rejected byte, the roll cursor does
        # not advance and the tie byte is not drawn. The slice simply resumes
        # at the same slot, which is what makes resumption unbiased.
        exhausted = 0
        for slot in range(8):
            f = bus.mem[CB_FLAGS + slot]
            if not (f & LIVE) or not (f & ALIVE) or (f & FLED):
                continue
            agi = bus.mem[CB_EAGI + slot]
            spread = max(4, min(48, agi // 2))
            while True:
                c, got, carry = call(bus, cpu, addr["range_reject"],
                                     a=spread + 1)
                roll += c
                if carry:
                    break
                exhausted += 1          # resume: no sample was produced
            roll += call(bus, cpu, addr["init_one"], a=got, x=slot)[0]
            c, tie, _f = call(bus, cpu, addr["xorshift32_c"])
            roll += c
            bus.mem[CB_TIE + slot] = tie

        bs = call(bus, cpu, addr["build_order"])[0]
        bs += call(bus, cpu, addr["sort_order"])[0]

        sel = 0
        for _ in range(9):
            c, carry, _h = call(bus, cpu, addr["next_actor"])
            sel += c
            if not carry:
                break
            # the presentation claims the actor before completing it
            bus.mem[0x0664] = bus.mem[ACT_ACTOR]
            sel += call(bus, cpu, addr["complete_turn"])[0]
        total = roll + bs + sel
        worst = max(worst, total)
        print("  %-44s %9d %9d %9d" % (name, roll, bs, sel))

    print()
    print("  %-44s %9s" % ("WORST MEASURED WHOLE ROUND", f"{worst:,}"))
    print()
    print("  As a share of one NTSC frame: %.1f%%" % (100.0 * worst / 29781))
    print("  As a share of the worst sampled battle-frame idle: %.1f%%"
          % (100.0 * worst / 19873))
    print()
    print("  **THIS FITS IN THE SAMPLED IDLE AND THAT IS NOT PERMISSION TO")
    print("  PUT IT IN ONE FRAME.** §14.1 says the sampled figures are not")
    print("  budgets available for unconditional reuse and §14.3 forbids")
    print("  exactly that inference. Three further costs are NOT in the")
    print("  figure above:")
    print("    - the scheduler state machine and its dispatch, which do not")
    print("      exist yet;")
    print("    - the far-call overhead, 149 cycles per crossing, which a")
    print("      multi-slice design pays once per slice;")
    print("    - the rejection tail, which has no unconditional bound.")
    print()
    print("  A bounded-slice design is therefore the recommendation, and the")
    print("  natural slice boundaries are the three columns above: they are")
    print("  separately measured here because they are separately schedulable.")


if __name__ == "__main__":
    main()
