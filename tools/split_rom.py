#!/usr/bin/env python3
"""Split the .nes image into raw PRG and CHR programming artifacts.

The .prg and .chr files contain exactly the bytes that would be written to the
cartridge's PRG and CHR memory devices: no NES header, no padding, no
transformation of any kind.
"""
import argparse
import json
import pathlib
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--prg", required=True)
    ap.add_argument("--chr", required=True)
    a = ap.parse_args()

    cfg = json.loads(pathlib.Path(a.config).read_text())
    hdr = cfg["header_size"]
    prg_len = cfg["prg_rom_bytes"]
    chr_len = cfg["chr_rom_bytes"]

    data = pathlib.Path(a.rom).read_bytes()
    expected = hdr + prg_len + chr_len
    if len(data) != expected:
        print(f"error: {a.rom} is {len(data)} bytes, expected {expected}",
              file=sys.stderr)
        return 1

    prg = data[hdr:hdr + prg_len]
    chrom = data[hdr + prg_len:]
    pathlib.Path(a.prg).write_bytes(prg)
    pathlib.Path(a.chr).write_bytes(chrom)
    return 0


if __name__ == "__main__":
    sys.exit(main())
