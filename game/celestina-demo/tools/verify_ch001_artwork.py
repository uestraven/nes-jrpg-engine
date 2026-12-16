#!/usr/bin/env python3
"""Independent verification of the approved CH001-C Revision 3 artwork.

CH001-D work package A requires that engineering inspect the delivered
artwork itself rather than relying on the Art Agent's qualification report.
This tool therefore re-derives every claim from the delivered bytes.

What it deliberately does NOT do is re-implement the engine's sprite
encoder. `encode_sprite_frame` and `parse_sprite_sheet` are imported from
`tools/gen_world_assets.py`, because a transcribed copy of an encoder is
exactly the defect class CLAUDE.md records four times over: a parallel
implementation qualifies itself and the shipping code goes unexamined. The
CHR check below is therefore a check of the ENGINE's encoder against the
Art Agent's `.chr`, which is the comparison that matters.

    python3 -I game/celestina-demo/tools/verify_ch001_artwork.py
    python3 -I game/celestina-demo/tools/verify_ch001_artwork.py \
        --archive /some/extracted/directory

`--archive` defaults to the COMMITTED archive and accepts either the `.zip`
or an already-extracted directory. A zip is extracted into a fresh temporary
directory for the run and removed afterwards, which is also why nothing here
is executed or imported from inside it: an archive's contents are data.

Exit status 0 if every check passes, 1 otherwise. Every check prints its own
line so a reader can see what was examined, not merely that something was.
"""
import argparse
import contextlib
import hashlib
import json
import pathlib
import struct
import sys
import tempfile
import zipfile
import zlib

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))

from gen_world_assets import (                          # noqa: E402
    encode_sprite_frame, parse_sprite_sheet, sprite_frame_order,
)

# The mandatory frame order and first native tile, from CH001-D section 6.
# Written out as literals rather than computed, because the point of the
# check is to catch a disagreement between the assignment and the data.
MANDATORY = [
    ("down_stand", 0), ("down_step_a", 4), ("down_step_b", 8),
    ("up_stand", 12), ("up_step_a", 16), ("up_step_b", 20),
    ("left_stand", 24), ("left_step_a", 28), ("left_step_b", 32),
    ("right_stand", 36), ("right_step_a", 40), ("right_step_b", 44),
]
PALETTE_NES = ["0F", "22", "0C", "37"]
ARCHIVE_SHA = ("38a4da3cca22d325d5112a508f12a28e133b7d0646dea2"
               "9f159edad8feeb396a")
#: The committed approved archive. Three committed tools take it as input and
#: its non-engine contents -- the twelve frame PNGs, the atlas, the previews,
#: the native CHR -- exist nowhere else in the repository, so it is a build
#: and verification input rather than a loose attachment.
DEFAULT_ARCHIVE = (pathlib.Path(__file__).resolve().parents[1] / "artwork"
                   / "CH001-C-R3-production.zip")
FRAME_PX = 16
CHR_BYTES = 768


class Fail(Exception):
    pass


def png_rgba(path):
    """Decode a non-interlaced 8-bit PNG -> (w, h, [[(r,g,b,a)]]).

    Colour type 6 (RGBA) and colour type 3 (PALETTE) are both read, because
    the two artwork commissions deliver different ones: CH001-C's frames are
    RGBA and CH002-B's are genuinely indexed. A palette image is resolved
    through PLTE and tRNS to the same RGBA tuples, so every caller sees one
    representation and there is only ever ONE filter-reconstruction loop to
    be wrong.

    Narrow otherwise, on purpose: it raises on anything it was not written
    for rather than guessing, because a silently mis-decoded frame would be
    worse than no frame at all.
    """
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise Fail(f"{path}: not a PNG")
    pos, idat, header = 8, bytearray(), None
    plte, trns = None, b""
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"PLTE":
            plte = payload
        elif kind == b"tRNS":
            trns = payload
        elif kind == b"IDAT":
            idat += payload
        elif kind == b"IEND":
            break
        pos += 12 + length
    if header is None:
        raise Fail(f"{path}: no IHDR")
    w, h, depth, colour, _comp, _filt, interlace = header
    if depth != 8 or interlace != 0 or colour not in (3, 6):
        raise Fail(f"{path}: depth {depth} colour {colour} interlace "
                   f"{interlace}; only 8-bit RGBA or palette, "
                   f"non-interlaced, is read")
    if colour == 3 and plte is None:
        raise Fail(f"{path}: palette image with no PLTE chunk")
    raw = zlib.decompress(bytes(idat))
    channels = 4 if colour == 6 else 1
    stride = w * channels
    rows, prev = [], bytearray(stride)
    at = 0
    for _y in range(h):
        ft = raw[at]
        line = bytearray(raw[at + 1:at + 1 + stride])
        at += 1 + stride
        for i in range(stride):
            # The filter's `a` and `c` neighbours are one PIXEL back, which is
            # `channels` bytes and not a constant 4. Hard-coding 4 for a
            # palette image reads three bytes past the previous pixel and
            # reconstructs rubbish from filter types 1, 3 and 4.
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if ft == 0:
                pass
            elif ft == 1:
                line[i] = (line[i] + a) & 0xFF
            elif ft == 2:
                line[i] = (line[i] + b) & 0xFF
            elif ft == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 0xFF
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
            else:
                raise Fail(f"{path}: filter type {ft}")
        if colour == 6:
            rows.append([tuple(line[x * 4:x * 4 + 4]) for x in range(w)])
        else:
            out = []
            for x in range(w):
                idx = line[x]
                if idx * 3 + 2 >= len(plte):
                    raise Fail(f"{path}: pixel ({x},{_y}) names palette entry "
                               f"{idx}, past the PLTE chunk")
                r, g, b_ = plte[idx * 3:idx * 3 + 3]
                # tRNS for a palette image is one alpha byte per entry, and
                # entries past its end are fully opaque.
                alpha = trns[idx] if idx < len(trns) else 255
                out.append((r, g, b_, alpha))
            rows.append(out)
        prev = line
    return w, h, rows


def rgba_to_index(rows, lut, where):
    """RGBA pixels -> palette indices, enforcing binary transparency."""
    out = []
    for y, row in enumerate(rows):
        line = []
        for x, px in enumerate(row):
            if px[3] not in (0, 255):
                raise Fail(f"{where}: pixel ({x},{y}) alpha {px[3]} is "
                           f"neither 0 nor 255; transparency is not binary")
            key = (0, 0, 0, 0) if px[3] == 0 else px
            if key not in lut:
                raise Fail(f"{where}: pixel ({x},{y}) is {px}, which is not "
                           f"one of the four approved colours")
            line.append(lut[key])
        out.append(line)
    return out


def resolve_archive(given, stack):
    """-> (extracted directory, the .zip it came from or None).

    Accepts the committed zip, another zip, or an already-extracted
    directory, so a fresh clone needs no manual extraction step.
    """
    path = pathlib.Path(given)
    if path.is_dir():
        return path, None
    if not path.exists():
        raise Fail(f"{path}: no such archive")
    tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="ch001d-"))
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp)
    return pathlib.Path(tmp), path


def run(args, stack):
    root, zip_path = resolve_archive(args.archive, stack)
    if args.zip:
        zip_path = pathlib.Path(args.zip)

    checks, failures = [], []

    def check(name, fn):
        try:
            detail = fn()
            checks.append((name, "PASS", detail))
        except Fail as exc:
            checks.append((name, "FAIL", str(exc)))
            failures.append(name)

    if zip_path:
        def archive_identity():
            got = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            if got != ARCHIVE_SHA:
                raise Fail(f"archive SHA-256 is {got}, expected {ARCHIVE_SHA}")
            return got[:16] + "... matches the declared identity"
        check("archive identity", archive_identity)
    else:
        print("note  --archive named a directory, so the archive's own "
              "identity could not be checked")

    manifest = json.loads((root / "CH001-C-R3-manifest.json").read_text())
    sheet = parse_sprite_sheet(root / "sprites" / "celestina.sprites")
    ss = json.loads((root / "sprites" / "celestina.json").read_text())

    def frame_count():
        if len(sheet) != 12:
            raise Fail(f"the sheet defines {len(sheet)} frames, expected 12")
        return "12 frames in sprites/celestina.sprites"
    check("twelve frames present", frame_count)

    def dimensions():
        for name, rows in sheet.items():
            if len(rows) != FRAME_PX:
                raise Fail(f"{name}: {len(rows)} rows")
            for y, row in enumerate(rows):
                if len(row) != FRAME_PX:
                    raise Fail(f"{name} row {y}: {len(row)} pixels")
        return f"every frame is exactly {FRAME_PX}x{FRAME_PX}"
    check("frame dimensions", dimensions)

    def visible_indices():
        used = set()
        for rows in sheet.values():
            for row in rows:
                used.update(row)
        if used - {0, 1, 2, 3}:
            raise Fail(f"indices {sorted(used - {0, 1, 2, 3})} are out of range")
        if {1, 2, 3} - used:
            raise Fail(f"index {sorted({1, 2, 3} - used)} is never drawn, so "
                       f"the artwork does not use three visible colours")
        if 0 not in used:
            raise Fail("index 0 never appears; there is no transparency")
        return "indices 0,1,2,3 all present -- three visible plus transparency"
    check("three visible indices plus transparency", visible_indices)

    def order():
        declared = sprite_frame_order(ss)
        want = [n for n, _ in MANDATORY]
        if declared != want:
            raise Fail(f"the engine would index {declared}, not {want}")
        for i, (name, base) in enumerate(MANDATORY):
            if i * 4 != base:
                raise Fail(f"{name}: index {i} implies tile base {i * 4}, "
                           f"the assignment says {base}")
        return ("facing*3+pose yields the mandated order and each frame's "
                "first native tile is 4*index")
    check("directional and pose order", order)

    def palette():
        got = [str(c).upper() for c in ss.get("palette", [])]
        if got != PALETTE_NES:
            raise Fail(f"sprite set palette is {got}, expected {PALETTE_NES}")
        if [str(c).upper() for c in manifest["palette_nes"]] != PALETTE_NES:
            raise Fail("the manifest's palette disagrees with the contract")
        if ss.get("chr_unit") != 4:
            raise Fail(f"chr_unit is {ss.get('chr_unit')!r}, expected 4")
        return f"{' '.join('$' + c for c in PALETTE_NES)}, CHR unit 4"
    check("approved palette and CHR unit", palette)

    def manifest_parity():
        by_name = {f["name"]: f for f in manifest["frames"]}
        for i, (name, base) in enumerate(MANDATORY):
            entry = by_name.get(name)
            if entry is None:
                raise Fail(f"the manifest has no frame {name!r}")
            if entry["index"] != i or entry["tile_base"] != base:
                raise Fail(f"{name}: manifest says index {entry['index']} "
                           f"tile_base {entry['tile_base']}")
            rows = [[int(c) for c in r] for r in entry["pixels"]]
            if rows != sheet[name]:
                raise Fail(f"{name}: the manifest matrix and the indexed "
                           f"source disagree")
        return "all 12 manifest matrices equal the indexed source"
    check("manifest and indexed source parity", manifest_parity)

    lut = {}
    for idx, rgba in enumerate(manifest["preview_rgba"]):
        lut[tuple(rgba)] = idx

    def png_parity():
        for name, _ in MANDATORY:
            w, h, rows = png_rgba(root / "frames" / f"{name}.png")
            if (w, h) != (FRAME_PX, FRAME_PX):
                raise Fail(f"{name}.png is {w}x{h}")
            if rgba_to_index(rows, lut, f"{name}.png") != sheet[name]:
                raise Fail(f"{name}.png disagrees with the indexed source")
        return "all 12 native PNGs decode to the indexed source, alpha binary"
    check("native PNG and indexed source consistency", png_parity)

    def atlas_parity():
        w, h, rows = png_rgba(root / "CH001-C-R3-atlas.png")
        if (w, h) != (48, 64):
            raise Fail(f"the atlas is {w}x{h}, expected 48x64")
        grid = rgba_to_index(rows, lut, "atlas")
        # 3 columns x 4 rows: a row per facing, a column per pose, which is
        # the only layout a 48x64 canvas and the mandated order admit.
        for i, (name, _) in enumerate(MANDATORY):
            cy, cx = divmod(i, 3)
            cell = [row[cx * 16:(cx + 1) * 16]
                    for row in grid[cy * 16:(cy + 1) * 16]]
            if cell != sheet[name]:
                raise Fail(f"atlas cell (row {cy}, column {cx}) is not "
                           f"{name}")
        return "48x64 atlas is the 12 frames, a row per facing"
    check("atlas and individual frame consistency", atlas_parity)

    def chr_parity():
        want = (root / "CH001-C-R3.chr").read_bytes()
        if len(want) != CHR_BYTES:
            raise Fail(f"the delivered CHR is {len(want)} bytes, expected "
                       f"{CHR_BYTES}")
        got = b"".join(encode_sprite_frame(sheet[n]) for n, _ in MANDATORY)
        if got != want:
            at = next(i for i in range(len(want)) if got[i] != want[i])
            raise Fail(f"the engine's own encoder disagrees with the "
                       f"delivered CHR at byte {at}")
        return (f"{CHR_BYTES} bytes, byte-identical to the ENGINE's encoder "
                f"over the indexed source")
    check("native CHR encoding consistency", chr_parity)

    def distinct():
        seen = {}
        for name, _ in MANDATORY:
            key = tuple(tuple(r) for r in sheet[name])
            if key in seen:
                raise Fail(f"{name} is pixel-identical to {seen[key]}")
            seen[key] = name
        return "all 12 frames are distinct artwork"
    check("no duplicated frames", distinct)

    def reference():
        want = manifest.get("approved_reference_sha256")
        got = hashlib.sha256(
            (root / "sprites" / "celestina.sprites").read_bytes()).hexdigest()
        return (f"indexed source SHA-256 {got[:16]}..., manifest reference "
                f"{str(want)[:16]}..."
                + ("" if got == want else " (different objects, see report)"))
    check("indexed source digest recorded", reference)

    width = max(len(n) for n, _, _ in checks)
    for name, verdict, detail in checks:
        print(f"{verdict:4}  {name.ljust(width)}  {detail}")
    print()
    print(f"{len(checks) - len(failures)} of {len(checks)} checks passed")
    return 1 if failures else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", default=str(DEFAULT_ARCHIVE),
                    help="the approved archive: the committed .zip (default) "
                         "or a directory it was extracted into")
    ap.add_argument("--zip",
                    help="override which file is hashed for the archive's "
                         "identity; normally inferred from --archive")
    args = ap.parse_args()
    with contextlib.ExitStack() as stack:
        try:
            return run(args, stack)
        except Fail as exc:
            print(f"FAIL  {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
