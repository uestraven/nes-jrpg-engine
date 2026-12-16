#!/usr/bin/env python3
"""Assemble CH002-C-integration-review.zip for the Executive.

    python3 -I game/celestina-demo/tools/make_ch002c_package.py

A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS RUN RECORDED, NOT BY ITS MTIME.
Every Mesen item writes its own `rom_sha256`; this compares that and prints
the number excluded rather than hiding it. The M2-F.1 packager shipped 78
frames from runs against ROMs that no longer existed while its README called
them frames of the item under test, and the mtime guard that replaced it was
also wrong because a second build makes the ROM newer than captures that are
perfectly valid for it.

AUTHENTIC AND INSTRUMENTED EVIDENCE GO TO SEPARATE DIRECTORIES IN THE
PACKAGE, because CH002-C section 9 requires they stay distinct: the
pose-review captures describe the RENDERER and must never be read as
gameplay.
"""
import argparse
import hashlib
import json
import pathlib
import sys
import zipfile

GAME = pathlib.Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
BUILD = REPO / "build"
NAME = "CH002-C-celestina-battle-demo"
ARCHIVE = GAME / "artwork" / "CH002-B-Celestina-battle-poses-production.zip"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="CH002-C-integration-review.zip")
    a = ap.parse_args()

    rom = BUILD / f"{NAME}.nes"
    if not rom.exists():
        print(f"error: {rom} not built", file=sys.stderr)
        return 1
    rom_sha = sha(rom)
    out = pathlib.Path(a.out)
    ev = GAME / "evidence-ch002c"

    kept, excluded = {"authentic": [], "instrumented": []}, {}
    for mode in ("authentic", "instrumented"):
        d = ev / "mesen" / mode
        if not d.exists():
            continue
        reports = {r.stem: json.loads(r.read_text())
                   for r in sorted(d.glob("*.json"))}
        # EACH CAPTURE BELONGS TO THE LONGEST MATCHING ITEM NAME. A plain
        # prefix match attributes `world-battle-poses-*.png` to BOTH
        # `world-battle` and `world-battle-poses`, which shipped the same five
        # frames twice and -- worse -- would have credited an item's captures
        # to a different item's ROM hash.
        for png in sorted(d.glob("*.png")):
            owner = max((s for s in reports if png.name.startswith(s + "-")),
                        key=len, default=None)
            if owner is None:
                continue
            if reports[owner].get("rom_sha256") == rom_sha:
                kept[mode].append(png)
            else:
                k = f"{mode}/{owner}"
                n, h = excluded.get(
                    k, (0, str(reports[owner].get("rom_sha256"))[:16]))
                excluded[k] = (n + 1, h)

    manifest = {
        "commission": "CH002-C",
        "asset": "CH002 Celestina battle poses, CH002-B (CH002-A-R2 master)",
        "demonstration_rom": {"file": f"{NAME}.nes", "sha256": rom_sha,
                              "bytes": rom.stat().st_size},
        "accepted_engine_baseline": {
            "tag": "m2f3-complete",
            "rom_sha256": sha(BUILD / "jrpg-engine-demo.nes")},
        "ch001d_overworld_rom_sha256": sha(BUILD / "CH001-D-celestina-demo.nes"),
        "approved_artwork_archive_sha256": sha(ARCHIVE),
        "captures_authentic": len(kept["authentic"]),
        "captures_instrumented": len(kept["instrumented"]),
        "captures_excluded_wrong_rom": excluded,
        "evidence_note": ("instrumented captures describe the RENDERER and "
                          "are not gameplay evidence; CH002-C section 9"),
    }

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(rom, f"{NAME}.nes")
        z.write(GAME / "CONTROLS-CH002C.md", "CONTROLS.md")
        z.write(GAME / "CH002-C_INTEGRATION_REPORT.md",
                "CH002-C_INTEGRATION_REPORT.md")

        z.write(GAME / "build-ch002c.sh", "game-source/build-ch002c.sh")
        z.write(GAME / "resources-ch002c" / "battle" / "battle.json",
                "game-source/resources-ch002c/battle/battle.json")
        z.write(GAME / "resources-ch002c" / "battle"
                / "celestina.battlesprites",
                "game-source/resources-ch002c/battle/celestina.battlesprites")
        for p in sorted((GAME / "tests").glob("*.py")):
            z.write(p, f"game-source/tests/{p.name}")
        for p in sorted((GAME / "tools").glob("*.py")):
            z.write(p, f"game-source/tools/{p.name}")
        for n in ("qualify_world_battle_poses.lua", "review_battle_poses.lua"):
            z.write(REPO / "tools" / "container" / "harness" / n,
                    f"game-source/engine-test-infrastructure/{n}")

        z.write(ARCHIVE, f"approved-artwork/{ARCHIVE.name}")

        for p in sorted(ev.glob("*.txt")):
            z.write(p, f"evidence/{p.name}")
        summary = ev / "mesen" / "qualification-summary.json"
        if summary.exists():
            z.write(summary, "evidence/mesen-qualification-summary.json")
        for mode in ("authentic", "instrumented"):
            d = ev / "mesen" / mode
            for p in sorted(d.glob("*.json")) if d.exists() else []:
                z.write(p, f"evidence/mesen-reports-{mode}/{p.name}")
            for p in kept[mode]:
                sub = ("captures" if mode == "authentic"
                       else "pose-review-INSTRUMENTED")
                z.write(p, f"evidence/{sub}/{p.name}")
        for p in sorted((ev / "magnified").glob("*.png")):
            z.write(p, f"evidence/magnified/{p.name}")

        z.writestr("PACKAGE_MANIFEST.json", json.dumps(manifest, indent=2))

    print(f"wrote {out} ({out.stat().st_size} bytes)")
    print(f"  demonstration ROM       {rom_sha}")
    print(f"  authentic captures      {len(kept['authentic'])}")
    print(f"  instrumented captures   {len(kept['instrumented'])}"
          f"   (RENDERER evidence, not gameplay)")
    if excluded:
        print("  captures EXCLUDED, recorded against another ROM:")
        for k, (n, h) in excluded.items():
            print(f"    {k}: {n} capture(s), rom {h}...")
    else:
        print("  captures excluded       0")
    print(f"  package SHA-256         {sha(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
