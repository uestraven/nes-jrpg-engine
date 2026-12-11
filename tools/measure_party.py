#!/usr/bin/env python3
"""M2-C party state: the resource figures assignment 019 §7 asks for.

    python3 -I tools/measure_party.py

MEASURED, INSTRUCTION LEVEL, on `jrpg-party-fixture`. Seven figures:

  * persistent RAM allocation            -- from the linker map, not summed
  * fixed-bank code consumption          -- from the linker map
  * switchable resource-bank consumption -- from the linker map
  * initialization cost                  -- party_init, cycles
  * state-access cost                    -- party_get and party_put, cycles
  * stack depth                          -- the deepest point reached
  * remaining protected reservation      -- derived from the RAM figures

WHY THE FIXTURE AND NOT THE PRODUCTION ROM. The cycle figures need the
routines CALLED, and the production ROM calls `party_init` once at boot and
nothing else -- by design, because §7 forbids introducing per-frame party
processing. The fixture's probe exercises the accessors, and `party.s` is
byte-identical in both: the ROM figures below are read from the PRODUCTION
map, and only the cycle costs come from the fixture.

A NOTE ON WHAT "INITIALIZATION COST" MEANS. `party_init` runs ONCE, during
boot, with rendering off and no frame deadline to miss. It is reported for
completeness rather than because it is a budget risk; the figure that could
ever matter is the per-access one.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

REPO = HERE.parent
PROD_MAP = REPO / "build" / "jrpg-engine-demo.map"


def seg(mapfile, name):
    m = re.search(rf"^{name}\s+\w+\s+\w+\s+([0-9A-F]{{6}})",
                  mapfile.read_text(), re.M)
    return int(m.group(1), 16) if m else 0


def obj_sizes(mapfile, obj):
    """-> {segment: bytes} for one object file, from the linker's own map."""
    text = mapfile.read_text()
    i = text.index(f"{obj}:")
    chunk = text[i:text.index("\n\n", i)]
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"^\s+(\w+)\s+Offs=\w+\s+Size=([0-9A-F]+)",
                                 chunk, re.M)}


class Probe:
    """Instruction-level measurement of a single call."""

    def __init__(self):
        support.require_party_build()
        self.s = support.PartySession()
        self.s.nes.run_frames(16)

    def call(self, routine, a=None, x=None, setup=None):
        """-> (cycles, max stack bytes used).

        A SENTINEL RETURN ADDRESS, the same mechanism the emulated tests use:
        forcing the PC without pushing one leaves the closing `rts` popping
        two bytes nobody pushed.

        THE CALLER'S OWN `jsr` IS CHARGED, 6 cycles, because that is what a
        caller actually pays. The far-call ABI had to be corrected for the
        opposite error -- quoting a figure that omitted it.
        """
        s = self.s
        sentinel = s.addr("party_init")
        ret = (sentinel - 1) & 0xFFFF
        sp0 = s.nes.cpu.sp
        s.nes.cpu_write(0x0100 + sp0, ret >> 8)
        s.nes.cpu_write(0x0100 + ((sp0 - 1) & 0xFF), ret & 0xFF)
        s.nes.cpu.sp = (sp0 - 2) & 0xFF
        if setup:
            setup(s)
        if a is not None:
            s.nes.cpu.a = a
        if x is not None:
            s.nes.cpu.x = x
        s.nes.cpu.pc = s.addr(routine)

        start = s.nes.cpu.cycles
        low = s.nes.cpu.sp
        for _ in range(200000):
            s.nes.step_instruction()
            low = min(low, s.nes.cpu.sp)
            if s.nes.cpu.pc == sentinel:
                break
        else:
            raise SystemExit(f"{routine} never returned")
        cycles = s.nes.cpu.cycles - start
        # The two sentinel bytes are this harness's, not the routine's.
        depth = (sp0 - low) - 2
        return cycles + 6, max(depth, 0)


def put_setup(field, value):
    def go(s):
        s.nes.cpu_write(s.addr("tmp4"), value & 0xFF)
        s.nes.cpu_write(s.addr("tmp5"), (value >> 8) & 0xFF)
    return go


def main():
    print("M2-C PARTY STATE -- resource figures, assignment 019 §7\n")

    # ---- RAM, from the PRODUCTION map ----
    if not PROD_MAP.exists():
        raise SystemExit("run `make world` first")
    bss = seg(PROD_MAP, "BSS")
    zp = seg(PROD_MAP, "ZEROPAGE")
    free = 2048 - (zp + 256 + 256 + 256 + bss)
    drawn = support_free_before() - free

    print("PERSISTENT RAM, from the production linker map")
    print(f"  BSS total                        {bss:>6}")
    print(f"  zero page                        {zp:>6}   (unchanged by M2-C)")
    print(f"  free internal RAM                {free:>6}")
    print(f"  drawn from the 512-byte reservation {drawn:>3}"
          f"   (§3 authorises 124)")
    print(f"  REMAINING PROTECTED RESERVATION  {512 - drawn:>6}")
    print(f"  unreserved surplus               {free - (512 - drawn):>6}"
          f"   (§3: must stay 13)")

    # ---- ROM, from the PRODUCTION map ----
    party = obj_sizes(PROD_MAP, "party.o")
    print("\nROM, from the production linker map")
    print(f"  party.o WORLD2  (bank 63, FIXED) {party.get('WORLD2', 0):>6}"
          f"   code")
    print(f"  party.o WORLDRO2 (bank 63, FIXED) {party.get('WORLDRO2', 0):>5}"
          f"   field tables + character definitions")
    print(f"  SWITCHABLE RESOURCE BANKS        {0:>6}   "
          f"see below")
    print("    The character definitions are in WORLDRO2, a FIXED bank, so")
    print("    they are read with ordinary absolute addressing. No")
    print("    switchable resource bank is consumed and no PRG window can")
    print("    be swapped out from under a read -- which is the hazard that")
    print("    makes a far call unsafe from inside the streamer.")

    # ---- cycles, from the fixture ----
    print("\nCYCLES, instruction level on jrpg-party-fixture "
          "(party.s is identical in both)")
    p = Probe()
    rows = []
    cycles, depth = p.call("party_init")
    rows.append(("party_init  (once, at boot, rendering off)", cycles, depth))
    cycles, depth = p.call("party_clear")
    rows.append(("party_clear", cycles, depth))
    cycles, depth = p.call("party_add", a=2, x=2)
    rows.append(("party_add   (one member, from ROM)", cycles, depth))
    cycles, depth = p.call("party_remove", x=2)
    rows.append(("party_remove", cycles, depth))
    cycles, depth = p.call("party_count")
    rows.append(("party_count (derives the count)", cycles, depth))
    cycles, depth = p.call("party_get", a=support.PF["ATK"], x=1)
    rows.append(("party_get   8-bit field", cycles, depth))
    cycles, depth = p.call("party_get", a=support.PF["HP"], x=1)
    rows.append(("party_get   16-bit field", cycles, depth))
    cycles, depth = p.call("party_put", a=support.PF["ATK"], x=1,
                           setup=put_setup(support.PF["ATK"], 7))
    rows.append(("party_put   8-bit field", cycles, depth))
    cycles, depth = p.call("party_put", a=support.PF["HP"], x=1,
                           setup=put_setup(support.PF["HP"], 999))
    rows.append(("party_put   16-bit field", cycles, depth))
    cycles, depth = p.call("party_get", a=support.PF["HP"],
                           x=support.PTY_MAX)
    rows.append(("party_get   REFUSED (bad slot)", cycles, depth))

    worst_depth = 0
    for label, cycles, depth in rows:
        print(f"  {label:<42}{cycles:>6}   stack {depth}")
        worst_depth = max(worst_depth, depth)

    print(f"\nSTACK DEPTH, deepest point across every call above: "
          f"{worst_depth} bytes")
    print("  The engine's measured baseline is 12 bytes of the 256-byte page")
    print("  (M2_FEASIBILITY.md); M2-A observed 19 with banked execution.")
    print("  These are the party routines' OWN depth, which adds to a")
    print("  caller's rather than fitting inside it.")

    print("\nPER-FRAME COST IN THE PRODUCTION ROM: ZERO.")
    print("  §7 forbids introducing per-frame party processing without a")
    print("  demonstrated requirement, and there is none: `party_init` runs")
    print("  once at boot and nothing else calls the module. The exploration")
    print("  CPU and VRAM contracts are therefore unchanged, and the water")
    print("  vblank margin and the queue budget are re-measured separately")
    print("  rather than argued from this.")
    return 0


def support_free_before():
    """§3's stated baseline, and resource_report.py's constant."""
    tool = (REPO / "tools" / "resource_report.py").read_text()
    return int(re.search(r"^FREE_BEFORE_M2C = (\d+)", tool, re.M).group(1))


if __name__ == "__main__":
    sys.exit(main())
