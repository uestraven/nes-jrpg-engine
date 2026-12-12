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


# `type=lab` entries are addresses. `type=equ` entries are MOSTLY constants and
# must not be mistaken for addresses -- but not all of them are, and assuming
# so hid a symbol for three milestones.
#
# AN `=` ALIAS ONTO STORAGE IS AN ADDRESS-VALUED EQUATE, and the project has
# had one since M1-B: `chr_readback = scene_tmp`. It exports from ld65 with
# map type `REA`, which `EXPORT_RE` below does not match, and it is
# `type=equ` here, which the old pattern did not match either -- so
# `chr_readback` was absent from `symbols()` entirely. Nothing noticed because
# only the diagnostic ROM uses it. M2-E's approved architecture (decision D1)
# declares a 288-byte scene overlay as exactly this kind of alias, and
# `tools/container/gen_lua_symbols.py` builds the Mesen Lua prelude from this
# table -- a Mesen script RAISES on a symbol that is not in the prelude, so
# every overlay alias would have been silently unreadable.
# M2E_ARCHITECTURAL_ASSESSMENT.md risk R7.
#
# THE DISCRIMINATOR IS `seg=`, AND IT IS NARROW BY MEASUREMENT RATHER THAN BY
# HOPE. An equate that names an address belongs to a segment and ld65 records
# `seg=` for it; a numeric constant has no segment and no `seg=` field. On the
# production build there are 8,313 `type=equ` records and exactly FIVE carry
# `seg=` -- `chr_readback`, `bov_base`, `bov_last`, `BOV_END` and `app_main`,
# all genuinely addresses. `BOV_SIZE` (288), `PTY_MAX` (4), `ENT_MAX` (8) and
# `Q_BUDGET_BYTES` (96) have none, which is what keeps a constant from being
# published as though it were storage -- `PTY_MAX` would have read as address
# $0004. Assignment 021-B §4.3 asks for the narrowest reliable mechanism and
# forbids the indiscriminate one; this is the former.
DBG_SYM_RE = re.compile(
    r'^sym\s+id=\d+,name="(?P<name>[^"]+)",[^\n]*?val=0x(?P<val>[0-9A-Fa-f]+)'
    r'[^\n]*?type=lab',
    re.MULTILINE)

#: An address-valued equate: `type=equ` AND carrying a segment.
DBG_ALIAS_RE = re.compile(
    r'^sym\s+id=\d+,name="(?P<name>[^"]+)",[^\n]*?val=0x(?P<val>[0-9A-Fa-f]+)'
    r',seg=\d+,type=equ',
    re.MULTILINE)


def parse_dbg_symbols(dbg_path) -> dict:
    """Return {symbol_name: address} for every uniquely named symbol in a ld65
    debug file. Names that occur more than once (module-local labels that happen
    to share a name) are omitted, because they are ambiguous."""
    text = pathlib.Path(dbg_path).read_text()
    seen = {}
    duplicated = set()
    for pattern in (DBG_SYM_RE, DBG_ALIAS_RE):
        for m in pattern.finditer(text):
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


# ---------------------------------------------------------------------------
# Benchmark population labels.
#
# THERE WERE THREE COPIES OF THIS LIST, in frame_budget.py,
# benchmark_entities.py and measure_entities.py, and all three went stale when
# Assignment 008-C.1 added the moving fixture: `frame_budget.py --states 8,9`
# died with an IndexError after printing a complete and correct state-8 table.
# That is the fourth time in this project a duplicated copy of a ROM constant
# has produced a wrong result or a false failure, so the count now comes from
# the source and the labels are checked against it.
BENCH_LABELS = [
    "player only", "+2 NPCs", "+4 NPCs", "+6 NPCs", "+8 NPCs", "+12 NPCs",
    "+8 crowded", "+12 crowded", "8 active / 3 rendered",
    "8 active / 3 rendered, moving",
]

WORLD_INC = pathlib.Path(__file__).resolve().parent.parent / "src" / "world" \
    / "world.inc"


def bench_state_count(inc_path=None) -> int:
    """ENT_BENCH_STATES, read from the assembly source that defines it."""
    text = pathlib.Path(inc_path or WORLD_INC).read_text()
    m = re.search(r"^ENT_BENCH_STATES\s*=\s*(\d+)", text, re.MULTILINE)
    if not m:
        raise ValueError(f"ENT_BENCH_STATES not found in {inc_path or WORLD_INC}")
    return int(m.group(1))


def bench_labels(inc_path=None) -> list:
    """One label per benchmark population, as many as the ROM actually has.

    A state beyond the labelled ones is named rather than crashing, so adding
    a population to the ROM can never again stop a measurement tool dead.
    """
    n = bench_state_count(inc_path)
    labels = list(BENCH_LABELS[:n])
    while len(labels) < n:
        labels.append(f"state {len(labels)} (unlabelled)")
    return labels


# ---------------------------------------------------------------------------
# M1-D.4: the diagnostic map selector is `B held + A`.
#
# A alone became the production interaction button, so every world-ROM tool
# that cycles `demo_map` has to use the modifier. ONE definition, here --
# assignment 012 §1 requires it centralised, and there were about seventy
# call sites across tests, harnesses and measurement tools.
#
# BOTH BITS GO DOWN TOGETHER on purpose. `handle_input` tests A first and
# returns, so a simultaneous press cycles the map and never reaches B's
# region handler: one scene reload, and no region advance to be undone.
#
# THIS IS THE WORLD ROM ONLY. The M0 diagnostic ROM's controller contract is
# untouched -- A is still its menu button -- and tools/measure_timing.py
# drives that ROM, so it must keep using BUTTON_A alone.
# ---------------------------------------------------------------------------
WORLD_MAP_SELECT = 0xC0         # BUTTON_A | BUTTON_B


def world_map_select_mask():
    """The button mask that advances `demo_map` in the production ROM."""
    from nesemu.nes import BUTTON_A, BUTTON_B
    mask = BUTTON_A | BUTTON_B
    assert mask == WORLD_MAP_SELECT, (
        f"the pad bit values moved: BUTTON_A|BUTTON_B is 0x{mask:02X} but "
        f"WORLD_MAP_SELECT is 0x{WORLD_MAP_SELECT:02X}")
    return mask


# ---------------------------------------------------------------------------
# THE RING-TO-ATTRIBUTE-QUADRANT MAPPING, DEFINED ONCE.
#
# A world tile at ring position (vcol, vrow) is served by one 2-bit field of
# one attribute byte. `vrow >= 30` is the second physical nametable, whose
# shadow bytes are offset by 64 and whose VRAM base is $2BC0 rather than
# $23C0. Within a nametable an attribute byte covers 4x4 tiles and its four
# fields are (top-left, top-right, bottom-left, bottom-right) in bit order.
#
# IT LIVES HERE BECAUSE THREE PLACES NEED IT: the emulated oracle
# (`displayed_palette_mismatches`), the row-clamp hazard measurement, and the
# Mesen symbol profile's consumers. `HostPaletteOracleSingleSource` forbids a
# private copy of the shift expression -- it caught one in
# `tools/measure_row_clamp_hazard.py` within an hour of that tool being
# written, which is the whole reason this function exists rather than a
# comment asking people to be careful.
# ---------------------------------------------------------------------------
ATTR_VRAM_BASE = (0x23C0, 0x2BC0)


def attr_quadrant(vcol: int, vrow: int):
    """-> (shadow index 0..127, field shift 0..6, which nametable 0 or 1)."""
    page = 0 if vrow < 30 else 1
    r = vrow if vrow < 30 else vrow - 30
    index = page * 64 + (r // 4) * 8 + (vcol // 4)
    shift = (((r % 4) // 2) * 2 + ((vcol % 4) // 2)) * 2
    return index, shift, page
