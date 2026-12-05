#!/usr/bin/env python3
"""Parser for ld65 map files, plus the segment-to-PRG-bank mapping.

Shared by tools/make_manifest.py, tools/validate_rom.py and tests/.
"""
import pathlib
import re

SEG_RE = re.compile(
    r"^(?P<name>\S+)\s+(?P<start>[0-9A-F]{6})\s+(?P<end>[0-9A-F]{6})\s+"
    r"(?P<size>[0-9A-F]{6})\s+(?P<align>[0-9A-F]{5})\s*$"
)

# Segments that are not part of the ROM image.
RAM_SEGMENTS = ("ZEROPAGE", "OAM", "PPUQUEUE", "BSS", "SRAMDATA")

# Fixed-bank segments.
FIXED_BANK_SEGMENTS = {
    "BANK62": 62, "DIAG": 62, "DIAGRO": 62,
    "BANK63": 63, "CODE": 63, "RODATA": 63,
    "DMCSAMPLE": 63, "VECTORS": 63,
}


def parse_segments(map_path) -> dict:
    """Return {segment_name: {'start','end','size','align'}} from a ld65 map."""
    text = pathlib.Path(map_path).read_text()
    try:
        body = text.split("Segment list:", 1)[1]
    except IndexError:
        raise ValueError(f"{map_path}: no 'Segment list:' section")
    body = body.split("Exports list", 1)[0]
    segs = {}
    for line in body.splitlines():
        m = SEG_RE.match(line.strip())
        if not m:
            continue
        segs[m.group("name")] = {
            "start": int(m.group("start"), 16),
            "end": int(m.group("end"), 16),
            "size": int(m.group("size"), 16),
            "align": int(m.group("align"), 16),
        }
    if not segs:
        raise ValueError(f"{map_path}: segment list contained no entries")
    return segs


def segment_bank(name: str):
    """PRG bank number a ROM segment belongs to, or None if it is not PRG."""
    if name in FIXED_BANK_SEGMENTS:
        return FIXED_BANK_SEGMENTS[name]
    m = re.fullmatch(r"BANK(\d{2})", name)
    if m:
        return int(m.group(1))
    return None


def bank_usage(segments: dict, bank_count: int) -> dict:
    """Return {bank: used_bytes} summed over the segments linked into each bank."""
    usage = {b: 0 for b in range(bank_count)}
    for name, info in segments.items():
        bank = segment_bank(name)
        if bank is not None:
            usage[bank] += info["size"]
    return usage


def ram_usage(segments: dict) -> dict:
    return {name: segments[name]["size"] for name in RAM_SEGMENTS if name in segments}
