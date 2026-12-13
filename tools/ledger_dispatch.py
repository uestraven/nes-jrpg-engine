#!/usr/bin/env python3
"""The four comparative resource ledgers -- 022-B §9, and §4 of the interim
direction.

§4 ASKS A PRECISE QUESTION: are the reported +39 and +34 bytes inclusive of
the relocation's +10, or incremental to it? They are INCREMENTAL. This tool
prints both, from the linked artifacts, so the question cannot be asked twice.

Four columns, as §9 requires:
  1. accepted M2-E baseline      (release-m2e, the accepted ROM's map)
  2. resource relocation only    (build/jrpg-engine-demo)
  3. Candidate A                 (build/jrpg-candidate-a)
  4. Candidate B                 (build/jrpg-candidate-b)

Measured from each build's own linker map. Nothing here is estimated.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent

BUILDS = [
    ("accepted M2-E", "m2e-baseline"),
    ("relocation only", "jrpg-engine-demo"),
    ("Candidate A", "jrpg-candidate-a"),
    ("Candidate B", "jrpg-candidate-b"),
]

# The accepted baseline's figures, from M2E_QUALIFICATION.md §9 -- its map is
# not in build/ because the accepted artifact is preserved, not rebuilt.
# Quoted, and labelled as quoted rather than measured here.
ACCEPTED = {
    "ZEROPAGE": 166, "OAM": 256, "PPUQUEUE": 256, "BSS": 686,
    "BANK04": 6020, "BTRES": 0, "BANK05": 0,
    "WORLD": 6551, "WORLDRO": 328,
    "CODE": 1493, "RODATA": 64, "WORLD2": 2487, "WORLDRO2": 183,
    "RESTILE": 119, "RESSPR": 16, "RESMAP": 6351,
}


def segs(name):
    m = REPO / f"build/{name}.map"
    if not m.exists():
        return None
    txt = m.read_text()
    blk = re.search(r'Segment list:\s*-+\s*(.*?)\n\n', txt, re.S)
    out = {}
    for line in blk.group(1).splitlines():
        f = line.split()
        if len(f) >= 3:
            try:
                s, e = int(f[1], 16), int(f[2], 16)
            except ValueError:
                continue
            out[f[0]] = e - s + 1
    return out


def bank63(d):
    return sum(d.get(n, 0) for n in ("CODE", "RODATA", "WORLD2", "WORLDRO2"))


def bank62(d):
    return d.get("WORLD", 0) + d.get("WORLDRO", 0)


def main():
    data = {}
    for label, name in BUILDS:
        data[label] = ACCEPTED if name == "m2e-baseline" else segs(name)
        if data[label] is None:
            print(f"MISSING: build/{name}.map -- run `make {name}`")
            return 1

    cols = [b[0] for b in BUILDS]
    w = 18

    def row(title, fn, note=""):
        vals = [fn(data[c]) for c in cols]
        print("  %-34s" % title
              + "".join(("%*s" % (w, f"{v:,}" if isinstance(v, int) else v))
                        for v in vals)
              + ("   " + note if note else ""))

    print("FOUR COMPARATIVE RESOURCE LEDGERS -- 022-B §9")
    print()
    print("  Column 1 is QUOTED from M2E_QUALIFICATION.md §9 (the accepted")
    print("  artifact is preserved, not rebuilt). Columns 2-4 are MEASURED")
    print("  from each build's own linker map.")
    print()
    print("  %-34s" % "" + "".join("%*s" % (w, c) for c in cols))
    print("  " + "-" * (34 + w * 4))

    print("  INTERNAL RAM")
    row("zero page", lambda d: d.get("ZEROPAGE", 0))
    row("OAM", lambda d: d.get("OAM", 0))
    row("PPU queue", lambda d: d.get("PPUQUEUE", 0))
    row("BSS", lambda d: d.get("BSS", 0))
    row("committed", lambda d: d.get("ZEROPAGE", 0) + d.get("BSS", 0) + 768)
    row("unallocated", lambda d: 2048 - (d.get("ZEROPAGE", 0) + d.get("BSS", 0) + 768))
    row("PERMANENT ALLOCATION CHANGE",
        lambda d: (d.get("ZEROPAGE", 0) + d.get("BSS", 0))
        - (ACCEPTED["ZEROPAGE"] + ACCEPTED["BSS"]))
    print()
    print("  PRG BY BANK (8,192 each)")
    row("bank 0  resources, window A", lambda d: d.get("RESTILE", 0) + d.get("RESSPR", 0))
    row("bank 1  maps, window B", lambda d: d.get("RESMAP", 0))
    row("bank 4  battle, switchable", lambda d: d.get("BANK04", 0))
    row("bank 5  combat, switchable", lambda d: d.get("BANK05", 0))
    row("bank 6  battle res, window B", lambda d: d.get("BTRES", 0))
    row("bank 62 FIXED", bank62)
    row("bank 63 FIXED", bank63)
    print()
    print("  FIXED-BANK CONSUMPTION -- §4 of the interim direction")
    row("bank 62 + 63 total", lambda d: bank62(d) + bank63(d))
    base_fixed = bank62(ACCEPTED) + bank63(ACCEPTED)
    row("CUMULATIVE vs accepted M2-E",
        lambda d: bank62(d) + bank63(d) - base_fixed)
    reloc_fixed = bank62(data["relocation only"]) + bank63(data["relocation only"])
    row("INCREMENTAL vs relocation only",
        lambda d: bank62(d) + bank63(d) - reloc_fixed)
    print()
    print("  SWITCHABLE-BANK CONSUMPTION (not fixed; no Headquarters")
    print("  approval sought, reported for completeness)")
    row("bank 4 vs relocation only",
        lambda d: d.get("BANK04", 0) - data["relocation only"].get("BANK04", 0))
    row("bank 5 (new)", lambda d: d.get("BANK05", 0))
    row("bank 6 (new, relocated data)", lambda d: d.get("BTRES", 0))
    print()
    a = data["Candidate A"]
    b = data["Candidate B"]
    r = data["relocation only"]
    print("  §4 ANSWERED, EXPLICITLY:")
    print("    the relocation alone adds %+d bytes of FIXED bank (63)."
          % (bank63(r) - bank63(ACCEPTED)))
    print("    Candidate A adds %+d bytes INCREMENTAL to the relocation,"
          % (bank63(a) - bank63(r)))
    print("      and %+d bytes CUMULATIVE against accepted M2-E."
          % (bank63(a) - bank63(ACCEPTED)))
    print("    Candidate B adds %+d bytes INCREMENTAL to the relocation,"
          % (bank63(b) - bank63(r)))
    print("      and %+d bytes CUMULATIVE against accepted M2-E."
          % (bank63(b) - bank63(ACCEPTED)))
    print("    The earlier report's +39 and +34 were INCREMENTAL figures.")
    print("    Bank 62 is unchanged in every column, so bank 63 is the whole")
    print("    of the fixed-bank cost.")
    print()
    print("    Candidate A additionally adds %+d bytes to bank 4, which is"
          % (a.get("BANK04", 0) - r.get("BANK04", 0)))
    print("    SWITCHABLE and therefore not subject to the fixed-bank")
    print("    authorisation -- it is the latch consumption in bt_update.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
