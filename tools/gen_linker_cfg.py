#!/usr/bin/env python3
"""Generate the ld65 linker configuration for the MMC3 512 KiB PRG / 256 KiB CHR ROM.

Deterministic: the output depends only on config/rom.json. Run via `make`.
"""
import argparse
import json
import pathlib
import sys

HEADER_COMMENT = """# GENERATED FILE -- do not edit.
# Produced by tools/gen_linker_cfg.py from config/rom.json.
#
# PRG layout (MMC3 PRG mode 0):
#   $8000-$9FFF  switchable  (MMC3 R6)   -> banks 0..61 are linked for this window
#   $A000-$BFFF  switchable  (MMC3 R7)   -> data-only access, see BANKING_CONTRACT.md
#   $C000-$DFFF  fixed       bank 62     -> diagnostic application code
#   $E000-$FFFF  fixed       bank 63     -> boot, runtime, interrupt handlers, vectors
#
# Every switchable bank is linked at $8000. Code inside a switchable bank may only
# be executed while that bank is mapped into window A ($8000-$9FFF). Window B is
# used for data reads through computed pointers only.
"""


def build(cfg: dict) -> str:
    bank_size = cfg["prg_bank_size"]
    bank_count = cfg["prg_bank_count"]
    chr_bytes = cfg["chr_rom_bytes"]
    switchable = bank_count - 2  # banks 0..61

    out = [HEADER_COMMENT, "MEMORY {"]
    out.append("    # ---- internal CPU RAM (2 KiB, $0000-$07FF) ----")
    out.append("    ZP:      start $0000 size $0100 type rw define yes;")
    out.append("    CPUSTACK:start $0100 size $0100 type rw define yes;")
    out.append("    OAMBUF:  start $0200 size $0100 type rw define yes;")
    out.append("    PPUBUF:  start $0300 size $0100 type rw define yes;")
    out.append("    BSS:     start $0400 size $0400 type rw define yes;")
    out.append("")
    out.append("    # ---- cartridge PRG NVRAM (not part of the ROM image) ----")
    out.append("    SRAM:    start $6000 size $2000 type rw define yes;")
    out.append("")
    out.append("    # ---- ROM image ----")
    out.append(f"    HEADER:  start $0000 size ${cfg['header_size']:04X} "
               "file %O fill yes fillval $00;")
    for b in range(switchable):
        out.append(
            f"    PRG{b:02d}:   start $8000 size ${bank_size:04X} "
            f"file %O fill yes fillval $FF;")
    out.append(
        f"    PRG{bank_count - 2:02d}:   start $C000 size ${bank_size:04X} "
        "file %O fill yes fillval $FF;")
    out.append(
        f"    PRG{bank_count - 1:02d}:   start $E000 size $1F00 "
        "file %O fill yes fillval $FF;")
    out.append("    DMCSAMP: start $FF00 size $00FA "
               "file %O fill yes fillval $FF;")
    out.append("    VECTORS: start $FFFA size $0006 file %O fill yes fillval $FF;")
    out.append(f"    CHR:     start $0000 size ${chr_bytes:05X} "
               "file %O fill yes fillval $00;")
    out.append("}")
    out.append("")
    out.append("SEGMENTS {")
    out.append("    ZEROPAGE: load = ZP      type = zp;")
    out.append("    OAM:      load = OAMBUF  type = bss align = $100;")
    out.append("    PPUQUEUE: load = PPUBUF  type = bss;")
    out.append("    BSS:      load = BSS     type = bss;")
    out.append("    SRAMDATA: load = SRAM    type = bss;")
    out.append("    HEADER:   load = HEADER  type = ro;")
    for b in range(switchable):
        out.append(f"    BANK{b:02d}:   load = PRG{b:02d}   type = ro optional = yes;")
    out.append(f"    BANK{bank_count - 2:02d}:   load = PRG{bank_count - 2:02d}   type = ro;")
    out.append(f"    DIAG:     load = PRG{bank_count - 2:02d}   type = ro;")
    out.append(f"    DIAGRO:   load = PRG{bank_count - 2:02d}   type = ro;")
    out.append(f"    BANK{bank_count - 1:02d}:   load = PRG{bank_count - 1:02d}   type = ro;")
    out.append(f"    CODE:     load = PRG{bank_count - 1:02d}   type = ro;")
    out.append(f"    RODATA:   load = PRG{bank_count - 1:02d}   type = ro;")
    # The two fixed banks together are the only always-mapped code space, so
    # the diagnostic application spills from bank 62 into the spare room in
    # bank 63 via DIAG2/DIAGRO2. Both are fixed, so calls between them are
    # ordinary jsr/jmp with no banking involved.
    out.append(f"    DIAG2:    load = PRG{bank_count - 1:02d}   type = ro;")
    out.append(f"    DIAGRO2:  load = PRG{bank_count - 1:02d}   type = ro;")
    out.append("    DMCSAMPLE:load = DMCSAMP type = ro;")
    out.append("    VECTORS:  load = VECTORS type = ro;")
    out.append("    CHR:      load = CHR     type = ro;")
    out.append("}")
    out.append("")
    out.append("SYMBOLS {")
    out.append(f"    PRG_BANK_COUNT:      type = export, value = {bank_count};")
    out.append(f"    PRG_SWITCHABLE_BANKS:type = export, value = {switchable};")
    out.append(f"    CHR_UNIT_COUNT:      type = export, value = {cfg['chr_unit_count']};")
    out.append("}")
    out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(pathlib.Path(a.config).read_text())
    text = build(cfg)
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    if not outp.exists() or outp.read_text() != text:
        outp.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
