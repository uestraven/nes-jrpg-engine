#!/usr/bin/env python3
"""Generate the ld65 linker configuration for the MMC3 512 KiB PRG / 256 KiB CHR ROM.

Deterministic: the output depends only on the input config. Run via `make`.

Two link profiles share one MEMORY layout, because both ROMs run on the same
machine under the same hardware contract. They differ only in which SEGMENTS
exist:

  diagnostic  the accepted M0 application. 62 signature banks, the diagnostic
              application in banks 62 and 63, the DMC sample at $FF00.
  world       the M1-A production engine. Compiled world resources in banks 0
              and 1, the world engine in bank 62, shared runtime in bank 63.

The profile comes from the config's `link_profile` key and defaults to
`diagnostic`, so config/rom.json produces byte-identical output to before.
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

WORLD_HEADER_COMMENT = """# GENERATED FILE -- do not edit.
# Produced by tools/gen_linker_cfg.py from config/engine-demo.json.
#
# PRG layout (MMC3 PRG mode 0), production world engine:
#   $8000-$9FFF  switchable  (MMC3 R6)   -> compiled world resources, data reads
#   $A000-$BFFF  switchable  (MMC3 R7)   -> second resource window, data reads
#   $C000-$DFFF  fixed       bank 62     -> world engine: renderer and decoders
#   $E000-$FFFF  fixed       bank 63     -> boot, runtime, hardware services, vectors
#
# The entire engine lives in the two FIXED banks, so every engine routine is
# callable with an ordinary jsr no matter which resource bank is mapped. Nothing
# in a switchable bank is ever executed -- resources are read through a mapped
# window only, which is what invariant 11 of CLAUDE.md requires.
#
# Bank 0 holds tilesets, palettes and metatile tables; bank 1 holds maps.
# Banks 2-61 are unallocated and fill with $FF.
"""


def build(cfg: dict) -> str:
    bank_size = cfg["prg_bank_size"]
    bank_count = cfg["prg_bank_count"]
    chr_bytes = cfg["chr_rom_bytes"]
    switchable = bank_count - 2  # banks 0..61

    profile = cfg.get("link_profile", "diagnostic")
    comment = WORLD_HEADER_COMMENT if profile == "world" else HEADER_COMMENT
    out = [comment, "MEMORY {"]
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
        # World profile only: banks 1 and 6 are linked at $A000 rather than
        # $8000, so that they can be mapped into window B and read with
        # correct absolute addresses while bank 0 (or bank 4) stays in window
        # A. That lets the engine hold the tileset and the maps addressable at
        # the same time, with no pointer fixup and no bank switch per lookup.
        # Every other bank is linked at $8000 as the banking contract
        # requires.
        #
        # BANK 6 IS THE BATTLE RESOURCE BANK (022-B.2). Linking it at $A000 is
        # what makes the relocation nearly free: an absolute `lda label, x` in
        # bank 4 resolves to an $A0xx address, so the EXISTING reads work
        # unchanged once bank 6 is in window B. Relocating the same data into
        # a bank linked at $8000 would have needed a pointer rewrite at every
        # access site, which is the ~200 bytes of "relocation overhead" the
        # M2-F assessment estimated and this layout avoids entirely.
        origin = 0xA000 if (profile == "world" and b in (1, 6)) else 0x8000
        out.append(
            f"    PRG{b:02d}:   start ${origin:04X} size ${bank_size:04X} "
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
    fixed_c = bank_count - 2       # 62
    fixed_d = bank_count - 1       # 63

    out.append("SEGMENTS {")
    out.append("    ZEROPAGE: load = ZP      type = zp;")
    out.append("    OAM:      load = OAMBUF  type = bss align = $100;")
    out.append("    PPUQUEUE: load = PPUBUF  type = bss;")
    out.append("    BSS:      load = BSS     type = bss;")
    # The production engine defines no save-RAM storage yet -- the production
    # save format is later-milestone work -- so the segment is optional there.
    # A warning on every link is a warning everyone learns to ignore.
    out.append("    SRAMDATA: load = SRAM    type = bss"
               + (" optional = yes;" if profile == "world" else ";"))
    out.append("    HEADER:   load = HEADER  type = ro;")
    for b in range(switchable):
        out.append(f"    BANK{b:02d}:   load = PRG{b:02d}   type = ro optional = yes;")
    out.append(f"    BANK{fixed_c:02d}:   load = PRG{fixed_c:02d}   type = ro"
               + (" optional = yes;" if profile == "world" else ";"))

    if profile == "diagnostic":
        out.append(f"    DIAG:     load = PRG{fixed_c:02d}   type = ro;")
        out.append(f"    DIAGRO:   load = PRG{fixed_c:02d}   type = ro;")
        out.append(f"    BANK{fixed_d:02d}:   load = PRG{fixed_d:02d}   type = ro;")
        out.append(f"    CODE:     load = PRG{fixed_d:02d}   type = ro;")
        out.append(f"    RODATA:   load = PRG{fixed_d:02d}   type = ro;")
        # The two fixed banks together are the only always-mapped code space, so
        # the diagnostic application spills from bank 62 into the spare room in
        # bank 63 via DIAG2/DIAGRO2. Both are fixed, so calls between them are
        # ordinary jsr/jmp with no banking involved.
        out.append(f"    DIAG2:    load = PRG{fixed_d:02d}   type = ro;")
        out.append(f"    DIAGRO2:  load = PRG{fixed_d:02d}   type = ro;")
        out.append("    DMCSAMPLE:load = DMCSAMP type = ro;")
    elif profile == "world":
        # The world engine lives in the two fixed banks, so every engine
        # routine is callable with an ordinary jsr regardless of which resource
        # bank is currently mapped. Resources live in switchable banks and are
        # only ever READ through a mapped window -- never executed -- which is
        # what invariant 11 of CLAUDE.md requires.
        out.append(f"    WORLD:    load = PRG{fixed_c:02d}   type = ro;")
        out.append(f"    WORLDRO:  load = PRG{fixed_c:02d}   type = ro optional = yes;")
        out.append(f"    BANK{fixed_d:02d}:   load = PRG{fixed_d:02d}   type = ro optional = yes;")
        out.append(f"    CODE:     load = PRG{fixed_d:02d}   type = ro;")
        out.append(f"    RODATA:   load = PRG{fixed_d:02d}   type = ro;")
        out.append(f"    WORLD2:   load = PRG{fixed_d:02d}   type = ro optional = yes;")
        out.append(f"    WORLDRO2: load = PRG{fixed_d:02d}   type = ro optional = yes;")
        # Compiled world resources. Banks 0 and 1 are linked at $8000 like
        # every other switchable bank; the engine maps whichever it needs into
        # window A or B before reading.
        out.append("    RESTILE:  load = PRG00   type = ro;")
        out.append("    RESSPR:   load = PRG00   type = ro;")
        out.append("    RESMAP:   load = PRG01   type = ro;")
        # BATTLE RESOURCES, bank 6, linked at $A000 (022-B.2). They were in
        # BANK04 beside the battle code and occupied 3,365 of that bank's
        # 6,020 bytes -- 55.9% of an EXECUTABLE bank holding no code. Bank 6
        # is mapped into window B for the whole battle and is never executed,
        # so invariant 11 is satisfied by construction. `optional = yes`
        # because the diagnostic and fixture profiles link no battle module.
        out.append("    BTRES:    load = PRG06   type = ro optional = yes;")
        # COMBAT EXECUTION is bank 5 (022-B §3). No segment line is needed:
        # the generic loop above already emits BANK00..BANK61 as optional
        # read-only segments, one per switchable bank, which is also how
        # BANK04 has always been declared. Adding one here produced
        # "Segment 'BANK05' defined twice".
        # apu.s asserts the sample length and references it, so the
        # segment must exist even though M1-A plays no DMC sample. It
        # occupies 250 bytes of a bank that is otherwise $FF filler.
        out.append("    DMCSAMPLE:load = DMCSAMP type = ro;")
    else:
        raise SystemExit(f"error: unknown link_profile {profile!r}")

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
