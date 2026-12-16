#!/usr/bin/env python3
"""Explain every byte that differs between the engine baseline ROM and the
CH001-D demonstration ROM.

CH001-D work package F requires that all binary differences be explained and
that the engine's executable code be shown unchanged. A hash comparison
cannot do either: it says the files differ and stops. This tool partitions
the difference into regions the configuration and the symbol map PREDICT,
and fails if a single differing byte falls outside them.

    python3 -I game/celestina-demo/tools/compare_rom.py \
        --baseline build/jrpg-engine-demo.nes \
        --demo build/CH001-D-celestina-demo.nes \
        --artwork-chr /tmp/ch001d/archive/CH001-C-R3.chr
"""
import argparse
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))

import maplib                                           # noqa: E402

CHR_UNIT_BYTES = 1024
PLAYER_CHR_UNIT = 4
SPRITE_CHR_BYTES = 768
PALETTE_ENTRIES = 4
BASELINE_PALETTE = ["0F", "12", "27", "07"]
CELESTINA_PALETTE = ["0F", "22", "0C", "37"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--demo", required=True)
    ap.add_argument("--artwork-chr", required=True)
    ap.add_argument("--demo-map", help="the demonstration build's ld65 map")
    args = ap.parse_args()

    base = pathlib.Path(args.baseline).read_bytes()
    demo = pathlib.Path(args.demo).read_bytes()
    art = pathlib.Path(args.artwork_chr).read_bytes()

    cfg = json.loads((REPO / "config" / "engine-demo.json").read_text())
    header = cfg["header_size"]
    prg = cfg["prg_rom_bytes"]

    failures = []

    print(f"baseline      {args.baseline}  {len(base)} bytes")
    print(f"demonstration {args.demo}  {len(demo)} bytes")
    if len(base) != len(demo):
        print("FAIL  the two ROMs are different sizes")
        return 1
    print(f"PASS  ROM capacity unchanged: {len(demo)} bytes, "
          f"{prg} PRG + {cfg['chr_rom_bytes']} CHR + {header} header")

    if base[:header] != demo[:header]:
        failures.append("the NES 2.0 header differs")
        print("FAIL  header differs")
    else:
        print(f"PASS  NES 2.0 header byte-identical (mapper "
              f"{cfg['mapper']}, {cfg['mapper_name']})")

    # ---- the two regions the configuration predicts -------------------
    chr_base = header + prg
    chr_lo = chr_base + PLAYER_CHR_UNIT * CHR_UNIT_BYTES
    chr_hi = chr_lo + SPRITE_CHR_BYTES

    # The sprite palette's file offset comes from the SYMBOL MAP, not from a
    # remembered address: the palette lives in compiled resources whose
    # layout a future asset change may move.
    syms = maplib.symbols(pathlib.Path(args.demo_map)) if args.demo_map \
        else None
    pal_lo = pal_hi = None
    if syms and "player_sprite_palette" in syms:
        addr = syms["player_sprite_palette"]
        # Bank 0 is linked at $8000 and is the first PRG bank in the file.
        pal_lo = header + (addr - 0x8000)
        pal_hi = pal_lo + PALETTE_ENTRIES
        print(f"      player_sprite_palette at ${addr:04X} -> file offset "
              f"0x{pal_lo:06X}")

    diff = [i for i in range(len(base)) if base[i] != demo[i]]
    print(f"      {len(diff)} differing bytes in total")

    regions = []
    if pal_lo is not None:
        regions.append(("sprite palette 0", pal_lo, pal_hi))
    regions.append((f"CHR unit {PLAYER_CHR_UNIT} (player patterns)",
                    chr_lo, chr_hi))

    unexplained = [i for i in diff
                   if not any(lo <= i < hi for _n, lo, hi in regions)]
    for name, lo, hi in regions:
        n = sum(1 for i in diff if lo <= i < hi)
        print(f"PASS  {n} of {hi - lo} bytes differ in {name} "
              f"[0x{lo:06X}-0x{hi - 1:06X}]")
    if unexplained:
        failures.append(f"{len(unexplained)} differing bytes outside the "
                        f"predicted regions")
        print(f"FAIL  {len(unexplained)} unexplained differing bytes, first "
              f"at 0x{unexplained[0]:06X}")
    else:
        print("PASS  no differing byte lies outside those regions -- every "
              "other byte of PRG and CHR, which is the whole of the engine's "
              "executable code, every map, every tileset, the font, the "
              "roster and all battle resources, is byte-identical")

    # ---- the player CHR is the approved artwork ------------------------
    if demo[chr_lo:chr_hi] == art:
        print(f"PASS  the demonstration ROM's CHR unit {PLAYER_CHR_UNIT} is "
              f"byte-identical to the approved {len(art)}-byte artwork")
    else:
        failures.append("the compiled player CHR is not the approved artwork")
        print("FAIL  compiled player CHR differs from the approved artwork")

    tail_lo, tail_hi = chr_hi, chr_base + (PLAYER_CHR_UNIT + 1) * CHR_UNIT_BYTES
    if set(demo[tail_lo:tail_hi]) <= {0x00}:
        print(f"PASS  the remaining {tail_hi - tail_lo} bytes of CHR unit "
              f"{PLAYER_CHR_UNIT} are zero -- 12 frames fill 768 of 1024")
    else:
        print(f"note  CHR unit {PLAYER_CHR_UNIT} tail is not all zero")

    # ---- the palette bytes themselves ----------------------------------
    if pal_lo is not None:
        got = [f"{b:02X}" for b in demo[pal_lo:pal_hi]]
        was = [f"{b:02X}" for b in base[pal_lo:pal_hi]]
        if was != BASELINE_PALETTE:
            failures.append(f"the baseline palette reads {was}")
            print(f"FAIL  baseline sprite palette is {was}, expected "
                  f"{BASELINE_PALETTE}")
        if got != CELESTINA_PALETTE:
            failures.append(f"the demonstration palette reads {got}")
            print(f"FAIL  demonstration sprite palette is {got}, expected "
                  f"{CELESTINA_PALETTE}")
        else:
            print(f"PASS  sprite palette 0 is "
                  f"{' '.join('$' + c for c in got)} (was "
                  f"{' '.join('$' + c for c in was)}); entry 0 unchanged at "
                  f"$0F, which $3F10 mirrors from the backdrop")

    print()
    if failures:
        for f in failures:
            print(f"FAILURE: {f}")
        return 1
    print("every binary difference is accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
