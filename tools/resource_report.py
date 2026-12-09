#!/usr/bin/env python3
"""Final linked RAM and ROM allocation for the production ROM.

    python3 -I tools/resource_report.py

Assignment 009's final approval §6: "Report the final linked RAM and ROM
allocations."

READ FROM THE LINKER'S OWN MAP, never summed by hand. That is not a
preference: this project's review document described the fade as costing
nineteen bytes of RAM for a fortnight after the code was changed to four,
because the figure had been added up by a person. A hand-sum is a claim; the
linker map is the allocation.

RAM and ROM are reported separately and the internal-RAM total is checked
against the M1-D.0 reservation, which promises at least a quarter of the
2 KiB stays unallocated.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402

REPO = HERE.parent
INTERNAL_RAM = 2048
STACK_PAGE = 256
RESERVE_FRACTION = 0.25

# Which linked segments live in the NES's 2 KiB of internal RAM. Anything
# else is ROM (PRG or CHR) and must not be counted against it.
RAM_SEGMENTS = ("ZEROPAGE", "BSS", "OAM", "PPUQUEUE")
CHR_SEGMENTS = ("CHR",)


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    segs = maplib.parse_segments(pathlib.Path(args.map))
    unknown = set(segs) - set(RAM_SEGMENTS) - set(CHR_SEGMENTS) - {
        "HEADER", "VECTORS", "CODE", "RODATA", "DMCSAMPLE",
        "WORLD", "WORLDRO", "WORLD2", "WORLDRO2",
        "RESTILE", "RESSPR", "RESMAP"}
    # A NEW SEGMENT MUST BE CLASSIFIED DELIBERATELY. Falling through to "ROM"
    # would quietly stop counting a new RAM segment against the reservation,
    # which is the one number this report exists to protect.
    if unknown:
        raise SystemExit(
            f"unclassified segment(s) {sorted(unknown)}: decide whether they "
            f"live in internal RAM and add them to RAM_SEGMENTS or to the "
            f"ROM list in this tool")

    print("INTERNAL RAM -- 2 KiB, from the build's own ld65 map")
    ram_total = STACK_PAGE
    for name in RAM_SEGMENTS:
        size = segs.get(name, {"size": 0})["size"]
        ram_total += size
        print(f"  {name:<12}{size:>7}")
    print(f"  {'stack page':<12}{STACK_PAGE:>7}")
    free = INTERNAL_RAM - ram_total
    print(f"  {'committed':<12}{ram_total:>7} of {INTERNAL_RAM}")
    print(f"  {'unallocated':<12}{free:>7}"
          f"   ({100.0 * free / INTERNAL_RAM:.1f}%)")

    need = int(INTERNAL_RAM * RESERVE_FRACTION)
    ok = free >= need
    print(f"\n  M1-D.0 reservation: at least {need} bytes "
          f"({int(RESERVE_FRACTION * 100)}%) must stay unallocated -- "
          f"{'HELD' if ok else 'VIOLATED'}, margin {free - need} bytes")

    print("\nPRG ROM -- linked code and data")
    prg = 0
    for name in ("HEADER", "VECTORS", "CODE", "RODATA", "DMCSAMPLE",
                 "WORLD", "WORLDRO", "WORLD2", "WORLDRO2",
                 "RESTILE", "RESSPR", "RESMAP"):
        size = segs.get(name, {"size": 0})["size"]
        if not size:
            continue
        prg += size
        print(f"  {name:<12}{size:>7}")
    print(f"  {'total used':<12}{prg:>7}")

    chr_size = segs.get("CHR", {"size": 0})["size"]
    print(f"\nCHR ROM        {chr_size:>7}")

    rom = pathlib.Path(args.rom)
    if rom.is_file():
        print(f"\nROM file       {rom.stat().st_size:>7} bytes "
              f"({rom.name})")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"ram": {n: segs.get(n, {"size": 0})["size"]
                     for n in RAM_SEGMENTS},
             "ram_committed": ram_total, "ram_free": free,
             "reservation_held": ok, "prg_used": prg,
             "chr": chr_size}, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
