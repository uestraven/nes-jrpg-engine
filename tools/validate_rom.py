#!/usr/bin/env python3
"""Structural validation of the built ROM.

Fails loudly on anything that would make the image unusable on real hardware:
wrong size, wrong header, missing vectors, memory-region overflow, a segment
placed in the internal RAM mirrors, or an undersized bank signature.

This is the `make validate` gate. It is a host-side check of the ROM image; it
proves nothing about execution. See docs/milestones/M0A_REPORT.md for the
distinction between host-side, emulated and physical evidence.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import romsig  # noqa: E402

FAILURES = []


def check(cond, msg):
    if not cond:
        FAILURES.append(msg)
    return cond


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--manifest", required=False)
    a = ap.parse_args()

    cfg = json.loads(pathlib.Path(a.config).read_text())
    rom = pathlib.Path(a.rom).read_bytes()
    hdr_len = cfg["header_size"]
    prg_len = cfg["prg_rom_bytes"]
    chr_len = cfg["chr_rom_bytes"]

    # ---- file length -------------------------------------------------------
    check(len(rom) == cfg["total_file_bytes"],
          f"ROM is {len(rom)} bytes, expected {cfg['total_file_bytes']}")
    if len(rom) != cfg["total_file_bytes"]:
        report()
        return 1

    hdr = rom[:hdr_len]
    prg = rom[hdr_len:hdr_len + prg_len]

    # ---- NES 2.0 header ----------------------------------------------------
    check(hdr[0:4] == b"NES\x1a", "header magic is not 'NES\\x1a'")
    check(hdr[4] == prg_len // 16384, "header PRG size field mismatch")
    check(hdr[5] == chr_len // 8192, "header CHR size field mismatch")
    mapper = (hdr[6] >> 4) | (hdr[7] & 0xF0) | ((hdr[8] & 0x0F) << 8)
    check(mapper == cfg["mapper"],
          f"header mapper field is {mapper}, expected {cfg['mapper']}")
    check(bool(hdr[6] & 0x02) == cfg["battery"], "header battery bit mismatch")
    check(not hdr[6] & 0x04, "header declares a trainer")
    check(not hdr[6] & 0x08, "header declares four-screen mirroring")
    check((hdr[7] & 0x0C) == 0x08, "header is not marked NES 2.0")
    check((hdr[7] & 0x03) == cfg["console_type"], "header console type mismatch")
    check((hdr[8] & 0x0F) == 0, "header mapper high bits are non-zero")
    check((hdr[8] >> 4) == cfg["submapper"], "header submapper mismatch")
    check(hdr[9] == 0, "header PRG/CHR size MSB nibbles are non-zero")
    nvram_shift = hdr[10] >> 4
    nvram = 0 if nvram_shift == 0 else 64 << nvram_shift
    check(nvram == cfg["prg_nvram_bytes"],
          f"header PRG-NVRAM is {nvram} bytes, expected {cfg['prg_nvram_bytes']}")
    check((hdr[10] & 0x0F) == 0, "header declares volatile PRG-RAM")
    check(hdr[11] == 0, "header declares CHR-RAM")
    check(hdr[12] == cfg["timing"], "header CPU/PPU timing is not NTSC")
    check(hdr[14] == 0, "header declares miscellaneous ROMs")
    check(hdr[15] == cfg["expansion_device"], "header expansion device mismatch")

    # ---- interrupt vectors -------------------------------------------------
    vectors = prg[prg_len - 6:]
    nmi = vectors[0] | (vectors[1] << 8)
    reset = vectors[2] | (vectors[3] << 8)
    irq = vectors[4] | (vectors[5] << 8)
    for name, addr in (("NMI", nmi), ("RESET", reset), ("IRQ", irq)):
        check(0xE000 <= addr <= 0xFFF9,
              f"{name} vector ${addr:04X} is outside the fixed bank $E000-$FFF9")

    segments = maplib.parse_segments(a.map)
    exported = {name: info for name, info in segments.items()}

    # ---- memory region boundaries -----------------------------------------
    limits = {
        "ZEROPAGE": (0x0000, 0x00FF),
        "OAM": (0x0200, 0x02FF),
        "PPUQUEUE": (0x0300, 0x03FF),
        "BSS": (0x0400, 0x07FF),
        "SRAMDATA": (0x6000, 0x7FFF),
        "HEADER": (0x0000, 0x000F),
        "VECTORS": (0xFFFA, 0xFFFF),
        "DMCSAMPLE": (0xFF00, 0xFFF9),
    }
    profile = cfg.get("link_profile", "diagnostic")

    # Segments a ROM target need not populate. The production engine declares
    # no save-RAM storage (the production save format is later-milestone work)
    # and plays no DMC sample, so neither segment is required of it. Requiring
    # them would be requiring the production ROM to carry the diagnostic's
    # features, which Assignment 005 section 6 forbids.
    optional = {"SRAMDATA", "DMCSAMPLE"} if profile == "world" else set()
    for name, (lo, hi) in limits.items():
        if name not in exported:
            if name not in optional:
                FAILURES.append(f"segment {name} is missing from the map file")
            continue
        s = exported[name]
        check(s["start"] >= lo and s["end"] <= hi,
              f"segment {name} ${s['start']:04X}-${s['end']:04X} escapes "
              f"${lo:04X}-${hi:04X}")

    # No segment may live in the $0800-$1FFF internal RAM mirrors.
    for name, s in exported.items():
        if name in ("CHR",):
            continue
        check(not (0x0800 <= s["start"] <= 0x1FFF),
              f"segment {name} starts in the internal RAM mirrors at "
              f"${s['start']:04X}")

    # Switchable banks must be linked at $8000; fixed banks at $C000/$E000.
    #
    # The world profile has one deliberate exception: bank 1 is linked at
    # $A000 so it can be mapped into window B and read at its real addresses
    # while bank 0 stays in window A. See PRODUCTION_RUNTIME.md section 3.
    world_window_b_bank = 1 if profile == "world" else None
    for b in range(cfg["prg_bank_count"] - 2):
        name = f"BANK{b:02d}"
        if name in exported:
            want = 0xA000 if b == world_window_b_bank else 0x8000
            check(exported[name]["start"] == want,
                  f"{name} is linked at ${exported[name]['start']:04X}, "
                  f"not ${want:04X}")
    # The fixed-bank segments exist only when a module populates them. The
    # world ROM carries no per-bank signature blocks, so it has no BANK62 or
    # BANK63 segment; what matters there is that its code segments land in the
    # fixed windows, which the checks below cover.
    for name, want in (("BANK62", 0xC000), ("BANK63", 0xE000)):
        if name in exported:
            check(exported[name]["start"] == want,
                  f"{name} is not linked at ${want:04X}")
    if profile == "world":
        for name, want in (("WORLD", 0xC000), ("CODE", 0xE000)):
            check(name in exported, f"the world ROM has no {name} segment")
            if name in exported:
                check(exported[name]["start"] == want,
                      f"{name} is linked at ${exported[name]['start']:04X}, "
                      f"not ${want:04X}")

    # ---- bank allocation does not overflow --------------------------------
    usage = maplib.bank_usage(exported, cfg["prg_bank_count"])
    for bank, used in usage.items():
        check(used <= cfg["prg_bank_size"],
              f"PRG bank {bank} holds {used} bytes, over the "
              f"{cfg['prg_bank_size']}-byte bank size")

    # ---- per-bank signatures ----------------------------------------------
    # Only the diagnostic ROM carries them: they exist so the PRG bank test can
    # prove a bank is really distinct. The production ROM has no bank test, so
    # requiring signature blocks of it would be requiring it to carry the
    # diagnostic's data -- which Assignment 005 section 6 forbids.
    size = cfg["prg_bank_size"]
    if profile == "diagnostic":
        for b in range(cfg["prg_bank_count"]):
            off = b * size
            expect = romsig.prg_sig_block(b)
            got = prg[off:off + len(expect)]
            check(got == expect, f"PRG bank {b} signature block mismatch")
            ident = prg[off + romsig.PRG_IDENTITY_OFFSET:
                        off + romsig.PRG_IDENTITY_OFFSET + 3]
            check(ident == romsig.prg_identity_code(b),
                  f"PRG bank {b} identity routine mismatch: {ident.hex()}")

    # ---- every PRG bank must be distinct ----------------------------------
    # Diagnostic only, and for the same reason as the signature blocks above:
    # distinctness is what the PRG bank test proves, and it is established by
    # the signature blocks. The production ROM's unallocated banks are all $FF
    # filler and are *supposed* to be identical.
    if profile == "diagnostic":
        seen = {}
        for b in range(cfg["prg_bank_count"]):
            key = prg[b * size:b * size + 36]
            if key in seen:
                FAILURES.append(f"PRG banks {seen[key]} and {b} have identical "
                                "signature blocks")
            seen[key] = b

    report()
    return 1 if FAILURES else 0


def report():
    if FAILURES:
        print("ROM VALIDATION FAILED", file=sys.stderr)
        for f in FAILURES:
            print(f"  - {f}", file=sys.stderr)
    else:
        print("ROM validation passed")


if __name__ == "__main__":
    sys.exit(main())
