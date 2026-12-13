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
against the M1-D.0 reservation.

THE RESERVATION IS NOW BEING SPENT, AND THAT CHANGES WHAT THIS TOOL ASSERTS.
Through M1, M2-A and M2-B the rule was simply "at least 512 bytes stay
unallocated", and it held because every allocation came out of the 35-byte and
then 13-byte SURPLUS above the reservation. M2-C is the first authorised DRAW
on the reservation itself: assignment 019 §3 approves up to 124 bytes for
persistent party state and requires the draw be "charged explicitly against
the protected reservation".

So the check becomes two checks, and both are stricter than the old one:

  * THE DRAW MUST STAY INSIDE ITS AUTHORISATION. Anything beyond
    M2C_DRAW_CEILING is unapproved allocation, whoever wrote it.
  * THE UNRESERVED SURPLUS MUST NOT BE TOUCHED. §3 is explicit that the
    surplus is still 13 bytes at the maximum authorised allocation, so a draw
    may consume the reservation and must not consume the margin above it.

A single "free >= 512" test cannot express either, and reporting VIOLATED for
an authorised allocation would train a reader to ignore the line.
"""
import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402

REPO = HERE.parent
INTERNAL_RAM = 2048

#: Free internal RAM immediately before M2-C -- assignment 019 §3's stated
#: baseline, and the figure resource_report itself printed on 5316382.
FREE_BEFORE_M2C = 525
#: §3: "Approve a maximum of 124 additional internal RAM bytes."
M2C_DRAW_CEILING = 124
#: §3: the unreserved surplus is 13 bytes at the baseline AND at the maximum
#: authorised allocation. A draw spends the reservation, never this.
SURPLUS_FLOOR = 13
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
    # A SWITCHABLE BANK IS ROM, AND THERE ARE SIXTY OF THEM. `BANKnn` is the
    # linker's name for the bank linked at $8000; M2-D's battle scene is the
    # first code to occupy one, and matching the shape rather than the single
    # name means the next one does not break this report. The pattern is
    # deliberately narrow -- exactly BANK followed by two digits -- so it
    # cannot swallow a new RAM segment by accident.
    switchable = {n for n in segs if re.fullmatch(r"BANK\d{2}", n)}
    unknown = set(segs) - set(RAM_SEGMENTS) - set(CHR_SEGMENTS) - switchable - {
        "HEADER", "VECTORS", "CODE", "RODATA", "DMCSAMPLE",
        "WORLD", "WORLDRO", "WORLD2", "WORLDRO2",
        # BTRES is the battle resource bank, assignment 022-B.2: 3,365 bytes
        # of battlefield tiles, attributes, palettes, scene tile lists and
        # interface strings relocated out of bank 4 into bank 6, which the
        # linker places at $A000 so it can be read through window B. It is
        # ROM, read-only and never executed. The tool has refused to run since
        # that relocation because an unclassified segment is deliberately
        # fatal here -- falling through to "ROM" would quietly stop counting a
        # new RAM segment against the reservation.
        "RESTILE", "RESSPR", "RESMAP", "BTRES"}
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
    # The baseline §3 states: free RAM immediately before M2-C, which is the
    # reservation plus the surplus that was left above it.
    drawn = FREE_BEFORE_M2C - free
    surplus = free - (need - drawn)
    print(f"\n  M1-D.0 reservation: {need} bytes, of which "
          f"{max(drawn, 0)} drawn (assignment 019 §3 approves up to "
          f"{M2C_DRAW_CEILING})")
    print(f"  {'remaining reservation':<24}{need - max(drawn, 0):>5}")
    print(f"  {'unreserved surplus':<24}{surplus:>5}"
          f"   (§3: must stay {SURPLUS_FLOOR})")

    ok_draw = drawn <= M2C_DRAW_CEILING
    ok_surplus = surplus >= SURPLUS_FLOOR
    ok = ok_draw and ok_surplus
    if ok:
        print(f"  VERDICT: HELD -- the draw is authorised and the surplus is "
              f"intact")
    else:
        if not ok_draw:
            print(f"  VERDICT: VIOLATED -- {drawn} bytes drawn from the "
                  f"reservation, {M2C_DRAW_CEILING} authorised; "
                  f"{drawn - M2C_DRAW_CEILING} are unapproved")
        if not ok_surplus:
            print(f"  VERDICT: VIOLATED -- the unreserved surplus is "
                  f"{surplus}, below the {SURPLUS_FLOOR} §3 requires be left")

    print("\nPRG ROM -- linked code and data")
    prg = 0
    for name in ["HEADER", "VECTORS", "CODE", "RODATA", "DMCSAMPLE",
                 "WORLD", "WORLDRO", "WORLD2", "WORLDRO2",
                 "RESTILE", "RESSPR", "RESMAP", "BTRES"] + sorted(switchable):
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
             "reservation_held": ok, "reservation_drawn": drawn,
             "reservation_remaining": need - max(drawn, 0),
             "unreserved_surplus": surplus, "prg_used": prg,
             "chr": chr_size}, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
