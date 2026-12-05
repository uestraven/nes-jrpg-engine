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


EXPORT_RE = re.compile(r"(\w+)\s+([0-9A-F]{6})\s+R?L?[AZ]")


def parse_exports(map_path) -> dict:
    """Return {symbol_name: address} from the 'Exports list by name' section."""
    text = pathlib.Path(map_path).read_text()
    try:
        body = text.split("Exports list by name:", 1)[1]
    except IndexError:
        raise ValueError(f"{map_path}: no exports section")
    body = body.split("Exports list by value:", 1)[0]
    return {m.group(1): int(m.group(2), 16) for m in EXPORT_RE.finditer(body)}


# Only `type=lab` entries are addresses; `type=equ` entries are constants and
# must not be mistaken for them.
DBG_SYM_RE = re.compile(
    r'^sym\s+id=\d+,name="(?P<name>[^"]+)",[^\n]*?val=0x(?P<val>[0-9A-Fa-f]+)'
    r'[^\n]*?type=lab',
    re.MULTILINE)


def parse_dbg_symbols(dbg_path) -> dict:
    """Return {symbol_name: address} for every uniquely named symbol in a ld65
    debug file. Names that occur more than once (module-local labels that happen
    to share a name) are omitted, because they are ambiguous."""
    text = pathlib.Path(dbg_path).read_text()
    seen = {}
    duplicated = set()
    for m in DBG_SYM_RE.finditer(text):
        name = m.group("name")
        value = int(m.group("val"), 16)
        if name in seen and seen[name] != value:
            duplicated.add(name)
        seen[name] = value
    for name in duplicated:
        seen.pop(name, None)
    return seen


def symbols(map_path, dbg_path=None) -> dict:
    """Exported symbols, augmented with unambiguous debug-file symbols."""
    table = dict(parse_exports(map_path))
    if dbg_path is not None and pathlib.Path(dbg_path).exists():
        for name, value in parse_dbg_symbols(dbg_path).items():
            table.setdefault(name, value)
    return table
