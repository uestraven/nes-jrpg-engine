#!/usr/bin/env python3
"""Assemble CH001-D-integration-review.zip for the Executive.

    python3 -I game/celestina-demo/tools/make_review_package.py
    python3 -I game/celestina-demo/tools/make_review_package.py \
        --archive /some/extracted/directory --out somewhere.zip

`--archive` defaults to the COMMITTED approved archive and accepts either the
`.zip` or an already-extracted directory, so the package rebuilds from a
fresh clone with no manual extraction step.

A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS RUN RECORDED, NOT BY ITS MTIME.
The M2-F.1 packager took every PNG in an evidence directory and shipped 78
frames from runs against ROMs that no longer existed, while its README
called them frames rendered as the item passed. The mtime guard that
replaced it was no better: `make validate` performs a complete second build,
so the ROM becomes newer than captures that are perfectly valid for it. Every
Mesen item writes its own `rom_sha256`; this compares that, and prints the
number excluded rather than hiding it.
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
BUILD = REPO / "build"
DEMO_NAME = "CH001-D-celestina-demo"
DEFAULT_ARCHIVE = GAME / "artwork" / "CH001-C-R3-production.zip"


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", default=str(DEFAULT_ARCHIVE),
                    help="the approved archive: the committed .zip (default) "
                         "or a directory it was extracted into")
    ap.add_argument("--zip",
                    help="override which file is recorded as the approved "
                         "archive; normally inferred from --archive")
    ap.add_argument("--out", default="CH001-D-integration-review.zip")
    a = ap.parse_args()
    with contextlib.ExitStack() as stack:
        return build(a, stack)


def build(a, stack):
    rom = BUILD / f"{DEMO_NAME}.nes"
    if not rom.exists():
        print(f"error: {rom} not built", file=sys.stderr)
        return 1
    rom_sha = sha(rom)

    # Accept the committed zip or an extracted directory; a zip is unpacked
    # into a fresh temporary directory for this run only. Nothing is executed
    # or imported from inside it -- an archive's contents are data.
    given = pathlib.Path(a.archive)
    zip_path = pathlib.Path(a.zip) if a.zip else None
    if given.is_dir():
        archive = given
    else:
        if not given.exists():
            print(f"error: {given}: no such archive", file=sys.stderr)
            return 1
        tmp = stack.enter_context(
            tempfile.TemporaryDirectory(prefix="ch001d-pkg-"))
        with zipfile.ZipFile(given) as z:
            z.extractall(tmp)
        archive = pathlib.Path(tmp)
        zip_path = zip_path or given
    out = pathlib.Path(a.out)

    ev = GAME / "evidence"
    mesen = ev / "mesen" / "authentic"

    # ---- captures, attributed by the ROM hash their own run recorded ----
    kept, excluded = [], {}
    for report in sorted(mesen.glob("*.json")):
        data = json.loads(report.read_text())
        item_rom = data.get("rom_sha256")
        prefix = report.stem + "-"
        shots = sorted(mesen.glob(prefix + "*.png"))
        if item_rom == rom_sha:
            kept += shots
        elif shots:
            excluded[report.stem] = (len(shots), str(item_rom)[:16])

    manifest = {
        "assignment": "CH001-D",
        "asset": "CH001 Celestina, revision CH001-C-R3",
        "demonstration_rom": {
            "file": f"{DEMO_NAME}.nes",
            "sha256": rom_sha,
            "bytes": rom.stat().st_size,
        },
        "accepted_engine_baseline": {
            "tag": "m2f3-complete",
            "rom_sha256": sha(BUILD / "jrpg-engine-demo.nes")
            if (BUILD / "jrpg-engine-demo.nes").exists() else None,
        },
        "approved_artwork_archive_sha256": sha(zip_path) if zip_path else None,
        "captures_included": len(kept),
        "captures_excluded_wrong_rom": excluded,
    }

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        # ---- playable deliverable ----
        z.write(rom, f"{DEMO_NAME}.nes")
        z.write(GAME / "CONTROLS.md", "CONTROLS.md")

        # ---- report and provenance ----
        z.write(GAME / "CH001-D_INTEGRATION_REPORT.md",
                "CH001-D_INTEGRATION_REPORT.md")
        z.write(GAME / "PROVENANCE.md", "PROVENANCE.md")
        z.write(GAME / "README.md", "game-source/README.md")

        # ---- game-owned source and build ----
        z.write(GAME / "build.sh", "game-source/build.sh")
        for p in sorted((GAME / "resources" / "sprites").glob("*")):
            z.write(p, f"game-source/resources/sprites/{p.name}")
        for p in sorted((GAME / "tests").glob("*.py")):
            z.write(p, f"game-source/tests/{p.name}")
        for p in sorted((GAME / "tools").glob("*.py")):
            z.write(p, f"game-source/tools/{p.name}")
        z.write(REPO / "tools" / "container" / "harness"
                / "qualify_world_sprites.lua",
                "game-source/engine-test-infrastructure/"
                "qualify_world_sprites.lua")

        # ---- approved artwork, verified contents ----
        for p in sorted(archive.rglob("*")):
            if p.is_file():
                z.write(p, f"approved-artwork/{p.relative_to(archive)}")

        # ---- technical evidence ----
        for p in sorted(ev.glob("*.txt")):
            z.write(p, f"evidence/{p.name}")
        summary = ev / "mesen" / "qualification-summary.json"
        if summary.exists():
            z.write(summary, "evidence/mesen-qualification-summary.json")
        for p in sorted(mesen.glob("*.json")):
            z.write(p, f"evidence/mesen-reports/{p.name}")

        # ---- visual evidence ----
        for p in kept:
            z.write(p, f"evidence/captures/{p.name}")
        for p in sorted((ev / "magnified").glob("*.png")):
            z.write(p, f"evidence/magnified/{p.name}")

        z.writestr("PACKAGE_MANIFEST.json", json.dumps(manifest, indent=2))

    print(f"wrote {out} ({out.stat().st_size} bytes)")
    print(f"  demonstration ROM  {rom_sha}")
    print(f"  captures included  {len(kept)}")
    if excluded:
        print(f"  captures EXCLUDED, recorded against another ROM:")
        for name, (n, h) in excluded.items():
            print(f"    {name}: {n} capture(s), rom {h}...")
    else:
        print("  captures excluded  0")
    print(f"  package SHA-256    {sha(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
