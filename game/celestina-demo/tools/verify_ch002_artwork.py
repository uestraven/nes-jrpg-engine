#!/usr/bin/env python3
"""Independent verification of the approved CH002-B battle pose sheet.

CH002-C section 10 requires the ten poses, the frame order, the relative tile
bases, the CHR bytes and the palette all be verified against the authorized
asset. This tool re-derives each from the delivered bytes.

It does NOT re-implement the engine's battle sprite encoder.
`parse_pose_sheet` and `encode_battle_frame` are imported from
`tools/gen_world_assets.py`, so the CHR check is a check of the ENGINE's
encoder against the Art Agent's `.chr` -- the comparison that matters. A
transcribed encoder would qualify itself and leave the shipping code
unexamined, which is a defect class this project has recorded five times.

    python3 -I game/celestina-demo/tools/verify_ch002_artwork.py

`--archive` defaults to the committed archive and accepts the `.zip` or an
already-extracted directory.
"""
import argparse
import contextlib
import hashlib
import json
import pathlib
import sys
import tempfile
import zipfile

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
sys.path.insert(0, str(REPO / "tools"))
# `python3 -I` drops the script's own directory from sys.path, so the sibling
# verifier has to be put back deliberately. Reusing its PNG decoder is the
# point: a second copy of a filter-type loop is a second place to be wrong.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from gen_world_assets import (                           # noqa: E402
    parse_pose_sheet, encode_battle_frame,
)
from verify_ch001_artwork import png_rgba, rgba_to_index, Fail  # noqa: E402

DEFAULT_ARCHIVE = GAME / "artwork" / "CH002-B-Celestina-battle-poses-production.zip"
ARCHIVE_SHA = ("60540bfcabf6b9ac945b98a7bf0755f6dccc8da5c1972064"
               "d28f3e8281d17d2f")

#: CH002-C section 5, written out as literals rather than computed. The point
#: of the check is to catch a disagreement between the commission and the
#: data, which a computed expectation could not.
MANDATORY = [
    ("idle_a", 0), ("idle_b", 6), ("walk", 12), ("attack", 18),
    ("cast", 24), ("defend", 30), ("hurt", 36), ("weak", 42),
    ("ko", 48), ("victory", 54),
]
PALETTE_NES = ["0F", "22", "0C", "37"]
FRAME_W, FRAME_H = 16, 24
TILES_PER_POSE = 6
CHR_PER_POSE = 96
CHR_TOTAL = 960
ATLAS_COLS, ATLAS_ROWS = 5, 2


def resolve(given, stack):
    path = pathlib.Path(given)
    if path.is_dir():
        return path, None
    if not path.exists():
        raise Fail(f"{path}: no such archive")
    tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="ch002c-"))
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp)
    return pathlib.Path(tmp), path


def run(args, stack):
    root, zip_path = resolve(args.archive, stack)
    checks, failures = [], []

    def check(name, fn):
        try:
            checks.append((name, "PASS", fn()))
        except Fail as exc:
            checks.append((name, "FAIL", str(exc)))
            failures.append(name)

    if zip_path:
        def identity():
            got = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            if got != ARCHIVE_SHA:
                raise Fail(f"archive SHA-256 is {got}, expected {ARCHIVE_SHA}")
            return got[:16] + "... matches the declared identity"
        check("archive identity", identity)

    manifest = json.loads(
        (root / "CH002-B-Celestina-battle-poses-manifest.json").read_text())
    sheet = parse_pose_sheet(root / "celestina.battlesprites")
    frames_json = json.loads((root / "frames.json").read_text())

    def count():
        if len(sheet) != len(MANDATORY):
            raise Fail(f"the sheet defines {len(sheet)} poses, expected "
                       f"{len(MANDATORY)}")
        return f"{len(MANDATORY)} poses in celestina.battlesprites"
    check("ten poses present", count)

    def order():
        got = list(sheet)
        want = [n for n, _ in MANDATORY]
        if got != want:
            raise Fail(f"the sheet's pose order is {got}, not {want}")
        if [str(n) for n in manifest["pose_order"]] != want:
            raise Fail("the manifest's pose_order disagrees with the contract")
        for i, (name, base) in enumerate(MANDATORY):
            if i * TILES_PER_POSE != base:
                raise Fail(f"{name}: index {i} implies tile base "
                           f"{i * TILES_PER_POSE}, the contract says {base}")
        return ("the mandated sequence, and each pose's relative tile base is "
                "6 * index -- 0, 6, ... 54")
    check("pose order and relative tile bases", order)

    def dimensions():
        for name, rows in sheet.items():
            if len(rows) != FRAME_H:
                raise Fail(f"{name}: {len(rows)} rows, expected {FRAME_H}")
            for y, row in enumerate(rows):
                if len(row) != FRAME_W:
                    raise Fail(f"{name} row {y}: {len(row)} pixels")
        return f"every pose is exactly {FRAME_W}x{FRAME_H}"
    check("frame dimensions", dimensions)

    def indices():
        used = set()
        for rows in sheet.values():
            for row in rows:
                used.update(row)
        if used - {0, 1, 2, 3}:
            raise Fail(f"indices {sorted(used - {0, 1, 2, 3})} out of range")
        if {1, 2, 3} - used:
            raise Fail(f"index {sorted({1, 2, 3} - used)} is never drawn, so "
                       f"the artwork does not use three visible colours")
        if 0 not in used:
            raise Fail("index 0 never appears; there is no transparency")
        return "indices 0,1,2,3 all present -- three visible plus transparency"
    check("three visible colors plus transparency", indices)

    def palette():
        got = [str(c).upper() for c in manifest["palette_nes"]]
        if got != PALETTE_NES:
            raise Fail(f"the manifest palette is {got}, expected "
                       f"{PALETTE_NES}")
        slot = json.loads((root / "proposed-slot0.json").read_text())
        if [str(c).upper() for c in slot["sprite_palettes_value"]] \
                != PALETTE_NES:
            raise Fail("proposed-slot0.json disagrees with the contract")
        return " ".join("$" + c for c in PALETTE_NES)
    check("approved NES palette, exact index order", palette)

    def manifest_parity():
        entries = manifest["frames"]
        if len(entries) != len(MANDATORY):
            raise Fail(f"the manifest lists {len(entries)} poses")
        # The manifest records position by ORDER plus tile_base, chr_offset
        # and atlas_xy -- there is no `index` key. All four are checked
        # against the contract rather than against each other.
        for i, (name, base) in enumerate(MANDATORY):
            e = entries[i]
            if e.get("name") != name:
                raise Fail(f"manifest entry {i} is {e.get('name')!r}, not "
                           f"{name!r}")
            if e.get("tile_base") != base:
                raise Fail(f"{name}: manifest tile_base {e.get('tile_base')}, "
                           f"contract {base}")
            if e.get("chr_offset") != i * CHR_PER_POSE:
                raise Fail(f"{name}: manifest chr_offset "
                           f"{e.get('chr_offset')}, expected "
                           f"{i * CHR_PER_POSE}")
            want_xy = [(i % ATLAS_COLS) * FRAME_W,
                       (i // ATLAS_COLS) * FRAME_H]
            if list(e.get("atlas_xy") or []) != want_xy:
                raise Fail(f"{name}: manifest atlas_xy {e.get('atlas_xy')}, "
                           f"expected {want_xy}")
            rows = [[int(c) for c in r] for r in e["pixels"]]
            if rows != sheet[name]:
                raise Fail(f"{name}: the manifest matrix and the sheet "
                           f"disagree")
        return ("all 10 matrices equal the sheet, and every tile_base, "
                "chr_offset and atlas_xy matches the contract")
    check("manifest and sheet parity", manifest_parity)

    def frames_parity():
        for name, _ in MANDATORY:
            rows = [[int(c) for c in r] for r in frames_json[name]]
            if rows != sheet[name]:
                raise Fail(f"{name}: frames.json and the sheet disagree")
        return "all 10 frames.json matrices equal the sheet"
    check("frames.json and sheet parity", frames_parity)

    lut = {tuple(v): i for i, v in enumerate(manifest["preview_rgba"])}

    def png_parity():
        for name, _ in MANDATORY:
            w, h, rows = png_rgba(root / "frames" / f"{name}.png")
            if (w, h) != (FRAME_W, FRAME_H):
                raise Fail(f"{name}.png is {w}x{h}")
            if rgba_to_index(rows, lut, f"{name}.png") != sheet[name]:
                raise Fail(f"{name}.png disagrees with the sheet")
        return "all 10 pose PNGs decode to the sheet, alpha binary"
    check("individual pose PNGs", png_parity)

    def atlas_parity():
        w, h, rows = png_rgba(root / "CH002-B-Celestina-battle-poses-atlas.png")
        if (w, h) != (ATLAS_COLS * FRAME_W, ATLAS_ROWS * FRAME_H):
            raise Fail(f"the atlas is {w}x{h}, expected "
                       f"{ATLAS_COLS * FRAME_W}x{ATLAS_ROWS * FRAME_H}")
        grid = rgba_to_index(rows, lut, "atlas")
        for i, (name, _) in enumerate(MANDATORY):
            cy, cx = divmod(i, ATLAS_COLS)
            cell = [r[cx * FRAME_W:(cx + 1) * FRAME_W]
                    for r in grid[cy * FRAME_H:(cy + 1) * FRAME_H]]
            if cell != sheet[name]:
                raise Fail(f"atlas cell (row {cy}, column {cx}) is not {name}")
        return (f"{w}x{h} atlas is the ten poses, "
                f"{ATLAS_COLS} columns x {ATLAS_ROWS} rows")
    check("atlas and pose consistency", atlas_parity)

    def chr_parity():
        want = (root / "CH002-B-Celestina-battle-poses.chr").read_bytes()
        if len(want) != CHR_TOTAL:
            raise Fail(f"the delivered CHR is {len(want)} bytes, expected "
                       f"{CHR_TOTAL}")
        got = b"".join(encode_battle_frame(sheet[n]) for n, _ in MANDATORY)
        if got != want:
            at = next(i for i in range(len(want)) if got[i] != want[i])
            raise Fail(f"the ENGINE's own encoder disagrees with the "
                       f"delivered CHR at byte {at}")
        return (f"{CHR_TOTAL} bytes, byte-identical to the ENGINE's "
                f"encode_battle_frame over the sheet")
    check("native CHR encoding", chr_parity)

    def per_pose_chr():
        data = (root / "CH002-B-Celestina-battle-poses.chr").read_bytes()
        for i, (name, base) in enumerate(MANDATORY):
            lo = i * CHR_PER_POSE
            if data[lo:lo + CHR_PER_POSE] != encode_battle_frame(sheet[name]):
                raise Fail(f"{name}: bytes {lo}-{lo + CHR_PER_POSE - 1} are "
                           f"not its six tiles")
            if lo // 16 != base:
                raise Fail(f"{name}: byte offset {lo} is tile {lo // 16}, "
                           f"not the contract's base {base}")
        return (f"each pose occupies exactly {CHR_PER_POSE} contiguous bytes "
                f"at tile 6 * index, {TILES_PER_POSE} tiles in TL TR ML MR "
                f"BL BR order")
    check("per-pose CHR placement", per_pose_chr)

    def distinct():
        seen = {}
        for name, _ in MANDATORY:
            key = tuple(tuple(r) for r in sheet[name])
            if key in seen:
                raise Fail(f"{name} is pixel-identical to {seen[key]}")
            seen[key] = name
        return "all 10 poses are distinct artwork"
    check("no duplicated poses", distinct)

    def facing():
        """THE HORIZONTAL MASS SKEW IS NOT A FACING ORACLE, AND THIS CHECK
        SAYS SO RATHER THAN PRETENDING OTHERWISE.

        The first version of this check asserted that a left-facing figure
        must carry more opaque pixels left of centre. Celestina measures 879
        left against 1223 right, so it failed -- and the measurement that
        settles it is the ENGINE'S OWN four sheets, which are left-facing by
        construction (the party stands at x 176/200 on a 256-pixel screen and
        faces the enemies) and skew THREE RIGHT to ONE LEFT. The heuristic
        carries no facing information at all; asserting on it would have
        reported approved artwork as wrong.

        So this reports the distribution beside the engine's own sheets, as
        context, and asserts only what a pixel count honestly can: that the
        artwork is not horizontally symmetric, i.e. that it HAS a facing to
        get wrong. The facing itself is verified by looking at the rendered
        battle frame -- CLAUDE.md's rule that artwork is verified on screen
        and not in the authored grid, which is how M2-D shipped a creature
        that was correct in the grid and a black box on the NES.
        """
        left = right = 0
        for name, _ in MANDATORY:
            for row in sheet[name]:
                left += sum(1 for v in row[:FRAME_W // 2] if v)
                right += sum(1 for v in row[FRAME_W // 2:] if v)
        mirrored = 0
        for name, _ in MANDATORY:
            if all(row == row[::-1] for row in sheet[name]):
                mirrored += 1
        if mirrored:
            raise Fail(f"{mirrored} pose(s) are horizontally symmetric, so "
                       f"they encode no facing")
        return (f"{left} opaque pixels left of centre, {right} right; NOT a "
                f"facing oracle -- the engine's own left-facing sheets skew "
                f"3 right to 1 left. No pose is symmetric, so each has a "
                f"definite facing; the facing itself is checked on the "
                f"rendered frame")
    check("facing is present and asymmetric", facing)

    def master():
        """The idle_a identity claim, reported honestly.

        CH002-C section 5 requires idle_a be pixel- and CHR-identical to the
        CH002-A Revision 2 master. The manifest asserts it and names the
        master archive's digest -- an object NOT in this archive, so the
        claim cannot be closed from the delivered bytes. What IS checkable is
        asserted above: idle_a is pose 0, occupies CHR bytes 0-95, and
        round-trips through the engine's encoder.
        """
        claim = manifest.get("idle_a_equal_to_approved_indices_and_chr")
        ref = manifest.get("approved_master_zip_sha256")
        if claim is not True:
            raise Fail(f"the manifest does not assert the idle_a identity "
                       f"(it says {claim!r})")
        return (f"manifest asserts idle_a == CH002-A-R2 master "
                f"(master archive {str(ref)[:16]}..., NOT in this archive -- "
                f"see the report)")
    check("idle_a master identity claim", master)

    width = max(len(n) for n, _, _ in checks)
    for name, verdict, detail in checks:
        print(f"{verdict:4}  {name.ljust(width)}  {detail}")
    print()
    print(f"{len(checks) - len(failures)} of {len(checks)} checks passed")
    return 1 if failures else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", default=str(DEFAULT_ARCHIVE))
    args = ap.parse_args()
    with contextlib.ExitStack() as stack:
        try:
            return run(args, stack)
        except Fail as exc:
            print(f"FAIL  {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
