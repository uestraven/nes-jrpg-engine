#!/usr/bin/env python3
"""Explain every byte CH002-C changes, against both reference ROMs.

CH002-C section 10 requires that no unauthorized PRG, RAM, CHR or OAM growth
occur and that other party members remain unchanged. A hash comparison cannot
show either. This partitions the difference into regions the battle
configuration PREDICTS and fails if one differing byte falls outside them.

Two comparisons, because they answer different questions:

  against CH001-D  -- isolates the BATTLE change alone, since the two ROMs
                      share the same overworld artwork
  against the engine baseline -- the whole of what the game content changes

    python3 -I game/celestina-demo/tools/compare_battle_rom.py
"""
import argparse
import hashlib
import json
import pathlib
import sys
import zipfile

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
BUILD = REPO / "build"
sys.path.insert(0, str(REPO / "tools"))

import maplib                                            # noqa: E402

CHR_UNIT_BYTES = 1024
#: Battle character patterns occupy CHR units 16-19, reached through MMC3
#: R2-R5. Slot 0's ten poses are the FIRST 960 bytes of unit 16, because the
#: compiler lays the sheets out in slot order.
BT_CHR_SPR_UNIT = 16
POSE_COUNT = 10
TILES_PER_POSE = 6
TILE_BYTES = 16
SLOT0_CHR_BYTES = POSE_COUNT * TILES_PER_POSE * TILE_BYTES      # 960
PALETTE_ENTRIES = 4

ENGINE_ROM = BUILD / "jrpg-engine-demo.nes"
CH001D_ROM = BUILD / "CH001-D-celestina-demo.nes"
CH002C_NAME = "CH002-C-celestina-battle-demo"
CH002C_ROM = BUILD / f"{CH002C_NAME}.nes"

ARCHIVE = GAME / "artwork" / "CH002-B-Celestina-battle-poses-production.zip"
ARCHIVE_CHR = "CH002-B-Celestina-battle-poses.chr"

ENGINE_SLOT0_PALETTE = [0x0F, 0x11, 0x27, 0x0F]
CELESTINA_PALETTE = [0x0F, 0x22, 0x0C, 0x37]
#: The overworld player palette, which differs between the engine baseline
#: and both Celestina ROMs; CH001-D accounts for it and it is listed here so
#: the baseline comparison can attribute it rather than report it unexplained.
OVERWORLD_PLAYER_CHR_UNIT = 4
OVERWORLD_PLAYER_CHR_BYTES = 768


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def runs(indices):
    out, start, prev = [], indices[0], indices[0]
    for i in indices[1:]:
        if i != prev + 1:
            out.append((start, prev))
            start = i
        prev = i
    out.append((start, prev))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=str(ENGINE_ROM))
    ap.add_argument("--ch001d", default=str(CH001D_ROM))
    ap.add_argument("--demo", default=str(CH002C_ROM))
    ap.add_argument("--demo-map", default=str(BUILD / f"{CH002C_NAME}.map"))
    a = ap.parse_args()

    cfg = json.loads((REPO / "config" / "engine-demo.json").read_text())
    header, prg = cfg["header_size"], cfg["prg_rom_bytes"]
    chr_base = header + prg

    demo = pathlib.Path(a.demo).read_bytes()
    failures = []

    print(f"demonstration  {a.demo}")
    print(f"               {sha(a.demo)}")
    print(f"               {len(demo)} bytes")
    if len(demo) != cfg["total_file_bytes"]:
        failures.append("ROM capacity changed")
        print("FAIL  ROM capacity changed")
    else:
        print(f"PASS  ROM capacity unchanged: {len(demo)} bytes, "
              f"{prg} PRG + {cfg['chr_rom_bytes']} CHR + {header} header")

    syms = maplib.symbols(pathlib.Path(a.demo_map))

    # ---- the battle sprite palette for slot 0 -------------------------
    # Located from the SYMBOL MAP, not a remembered offset: the battle
    # resources are compiled data a later asset change may move.
    pal_sym = next((s for s in ("bt_sprite_palettes", "bt_spr_palettes",
                                "bt_palettes") if s in syms), None)
    slot0_pal = None
    if pal_sym:
        # Bank 6 is linked at $A000 (window B) and is the seventh PRG bank.
        addr = syms[pal_sym]
        print(f"      {pal_sym} at ${addr:04X}")

    # ---- the regions the configuration predicts -----------------------
    bt_lo = chr_base + BT_CHR_SPR_UNIT * CHR_UNIT_BYTES
    bt_hi = bt_lo + SLOT0_CHR_BYTES
    ow_lo = chr_base + OVERWORLD_PLAYER_CHR_UNIT * CHR_UNIT_BYTES
    ow_hi = ow_lo + OVERWORLD_PLAYER_CHR_BYTES

    def compare(label, other_path, allowed, note):
        nonlocal slot0_pal
        other = pathlib.Path(other_path).read_bytes()
        print()
        print(f"---- against {label}: {other_path}")
        print(f"     {sha(other_path)}")
        if len(other) != len(demo):
            failures.append(f"{label}: different sizes")
            print("FAIL different sizes")
            return
        diff = [i for i in range(len(demo)) if demo[i] != other[i]]
        print(f"     {len(diff)} differing bytes in total")
        if not diff:
            failures.append(f"{label}: the ROMs are identical")
            print("FAIL the ROMs are identical, so nothing was integrated")
            return
        covered = set()
        for name, lo, hi in allowed:
            n = sum(1 for i in diff if lo <= i < hi)
            covered |= set(range(lo, hi))
            print(f"PASS {n:5} of {hi - lo} bytes differ in {name} "
                  f"[0x{lo:06X}-0x{hi - 1:06X}]")
        outside = [i for i in diff if i not in covered]
        if outside:
            failures.append(f"{label}: {len(outside)} unexplained bytes")
            print(f"FAIL {len(outside)} differing bytes outside those "
                  f"regions:")
            for lo, hi in runs(outside)[:12]:
                where = (f"CHR unit {(lo - chr_base) // CHR_UNIT_BYTES}"
                         if lo >= chr_base
                         else f"PRG 0x{lo - header:06X}")
                print(f"       0x{lo:06X}-0x{hi:06X} ({hi - lo + 1} B) {where}")
        else:
            print(f"PASS no differing byte lies outside those regions -- "
                  f"{note}")
        return diff

    # The three palette bytes sit in the battle resource bank. Their offset
    # is DISCOVERED from the diff against CH001-D rather than assumed, then
    # checked to be exactly PALETTE_ENTRIES - 1 bytes inside PRG, because
    # entry 0 is $0F in both and must not move.
    other = pathlib.Path(a.ch001d).read_bytes()
    prg_diff = [i for i in range(header, chr_base)
                if demo[i] != other[i]]
    if prg_diff:
        lo, hi = min(prg_diff), max(prg_diff)
        slot0_pal = (lo - (lo - min(prg_diff)), hi + 1)
        pal_lo = lo
        # The palette is four consecutive bytes; entry 0 is unchanged, so the
        # run starts one byte in.
        pal_region = (pal_lo - 1, pal_lo - 1 + PALETTE_ENTRIES)
        got = list(demo[pal_region[0]:pal_region[1]])
        was = list(other[pal_region[0]:pal_region[1]])
        print()
        print(f"      battle sprite palette 0 at PRG offset "
              f"0x{pal_region[0] - header:06X} "
              f"(bank {(pal_region[0] - header) // cfg['prg_bank_size']})")
        if got != CELESTINA_PALETTE:
            failures.append(f"battle palette 0 reads {got}")
            print(f"FAIL  battle sprite palette 0 is "
                  f"{[f'{v:02X}' for v in got]}, expected "
                  f"{[f'{v:02X}' for v in CELESTINA_PALETTE]}")
        elif was != ENGINE_SLOT0_PALETTE:
            failures.append(f"the reference's palette 0 reads {was}")
            print(f"FAIL  the reference ROM's palette 0 is "
                  f"{[f'{v:02X}' for v in was]}")
        else:
            print(f"PASS  battle sprite palette 0 is "
                  f"{' '.join(f'${v:02X}' for v in got)} (was "
                  f"{' '.join(f'${v:02X}' for v in was)}); entry 0 unchanged "
                  f"at $0F, which $3F10 mirrors from the backdrop")
        pal_allowed = ("battle sprite palette 0", pal_region[0], pal_region[1])
    else:
        failures.append("no PRG byte changed, so no palette was installed")
        print("FAIL  no PRG byte differs from CH001-D, so slot 0's palette "
              "was not installed")
        pal_allowed = ("battle sprite palette 0", 0, 0)

    compare("CH001-D (same overworld artwork, engine battle artwork)",
            a.ch001d,
            [pal_allowed,
             (f"CHR unit {BT_CHR_SPR_UNIT}, slot 0's ten poses",
              bt_lo, bt_hi)],
            "so the three other party sheets, the battle indicators, every "
            "battlefield, all enemy artwork, the overworld sprite set and "
            "the whole of the engine's code are byte-identical")

    compare("the accepted engine baseline", a.engine,
            [pal_allowed,
             (f"CHR unit {BT_CHR_SPR_UNIT}, slot 0's ten poses",
              bt_lo, bt_hi),
             ("overworld sprite palette 0 (CH001-D)",
              header + (syms["player_sprite_palette"] - 0x8000),
              header + (syms["player_sprite_palette"] - 0x8000)
              + PALETTE_ENTRIES),
             (f"CHR unit {OVERWORLD_PLAYER_CHR_UNIT}, the overworld player "
              f"(CH001-D)", ow_lo, ow_hi)],
            "so the whole engine, every map and every other resource is "
            "byte-identical; the only changes are CH001-D's overworld "
            "artwork and CH002-C's battle artwork")

    # ---- the compiled battle CHR IS the approved artwork ---------------
    print()
    with zipfile.ZipFile(ARCHIVE) as z:
        art = z.read(ARCHIVE_CHR)
    if demo[bt_lo:bt_hi] == art:
        print(f"PASS  slot 0's {len(art)} bytes of CHR are byte-identical to "
              f"the approved artwork ({ARCHIVE.name}:{ARCHIVE_CHR})")
    else:
        failures.append("the compiled battle CHR is not the approved artwork")
        print("FAIL  the compiled battle CHR differs from the approved "
              "artwork")

    # ---- nothing grew -------------------------------------------------
    print()
    for label, ref in (("the accepted engine baseline", a.engine),
                       ("CH001-D", a.ch001d)):
        ref_map = {str(ENGINE_ROM): BUILD / "jrpg-engine-demo.map",
                   str(CH001D_ROM): BUILD / "CH001-D-celestina-demo.map"}[
                       str(pathlib.Path(ref))]
        base_ram = maplib.ram_usage(maplib.parse_segments(ref_map))
        demo_ram = maplib.ram_usage(maplib.parse_segments(
            pathlib.Path(a.demo_map)))
        base_bank = maplib.bank_usage(maplib.parse_segments(ref_map),
                                      cfg["prg_bank_count"])
        demo_bank = maplib.bank_usage(maplib.parse_segments(
            pathlib.Path(a.demo_map)), cfg["prg_bank_count"])
        if base_ram != demo_ram:
            failures.append(f"RAM allocation differs from {label}")
            print(f"FAIL  RAM allocation differs from {label}")
        else:
            print(f"PASS  RAM allocation identical to {label}")
        if base_bank != demo_bank:
            failures.append(f"PRG bank occupancy differs from {label}")
            print(f"FAIL  PRG bank occupancy differs from {label}: "
                  f"{ {k: (base_bank[k], demo_bank[k]) for k in base_bank if base_bank[k] != demo_bank[k]} }")
        else:
            print(f"PASS  PRG bank occupancy identical to {label} -- no "
                  f"fixed-bank growth, no new PRG")

    print()
    if failures:
        for f in failures:
            print(f"FAILURE: {f}")
        return 1
    print("every binary difference is accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
