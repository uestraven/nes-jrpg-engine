#!/usr/bin/env python3
"""Assemble the BPI-002 Celestina playtest package.

    python3 -I tools/make_bpi002_package.py

**A CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS RUN RECORDED, NOT BY ITS MTIME.**
Every Mesen item writes its own `rom_sha256`; this compares that and PRINTS the
number excluded rather than hiding it. The M2-F.1 packager shipped 78 frames
from runs against ROMs that no longer existed while its README called them
frames of the item under test, and the mtime guard that replaced it was also
wrong, because `make validate` performs a complete second build and makes the
ROM newer than captures that are perfectly valid for it.

**THE HARNESS NAMES ITS CAPTURES AFTER THE ENGINE DEMONSTRATION'S ROSTER.**
`qualify_world_battle.lua` slugs its per-actor screenshots `rowan`, `sable`,
`briar`, `wren`, hard-coded, so a Celestina run writes `iface-command-rowan.png`
for CELESTINA. The harness is deliberately LEFT ALONE --
`M2F_EXECUTION_ARCHITECTURE_QUALIFICATION.md` cites those CRCs by name and
editing an accepted record to tidy a label is the wrong direction -- so the
package renames them by PARTY SLOT instead.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
GAME = REPO / "game" / "celestina-demo"
NAME = "celestina-jrpg"

#: The harness's hard-coded engine-roster slug -> the party slot it really is.
SLOT_OF = {"rowan": 0, "sable": 1, "briar": 2, "wren": 3}


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def collect(src, out, digest, keys):
    """-> (kept names, foreign count, orphan count).

    **ONE ITEM'S STEM IS ANOTHER'S PREFIX, SO A NAIVE COUNT DOUBLE-COUNTS.**
    `world-battle`, `world-battle-poses` and `world-battle-anim` all exist,
    and `world-battle-*.png` matches the other two items' captures as well --
    so the first run reported 39 captures kept with 34 files in the package.
    Nothing was lost and nothing was misattributed: each PNG is copied from
    its own path and is checked against ITS OWN item's recorded ROM hash
    under whichever stem matched. `kept` is a SET so the printed figure is
    the number of files a reader will actually find.
    """
    kept, foreign, orphan = set(), 0, 0
    if not src.is_dir():
        return kept, foreign, orphan
    for meta in sorted(src.glob("*.json")):
        try:
            rec = json.loads(meta.read_text())
        except (OSError, ValueError):
            continue
        pngs = sorted(src.glob(f"{meta.stem}-*.png"))
        if not pngs:
            continue
        if rec.get("rom_sha256") != digest:
            foreign += len(pngs)
            continue
        if not rec.get("ok"):
            continue
        for png in pngs:
            if not any(k in png.name for k in keys):
                continue
            name = png.name
            for slug, slot in SLOT_OF.items():
                if name.endswith(f"iface-command-{slug}.png"):
                    name = f"command-column-party-slot-{slot}.png"
                    break
            shutil.copy2(png, out / name)
            kept.add(name)
    known = {m.stem for m in src.glob("*.json")}
    for png in src.glob("*.png"):
        if not any(png.name.startswith(k + "-") for k in known):
            orphan += 1
    return sorted(kept), foreign, orphan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="release-celestina-bpi002")
    ap.add_argument("--evidence",
                    default=str(GAME / "evidence-bpi002" / "mesen"))
    # `fx-` is BPI-002's: the sequential captures of each effect
    # step, which are the rendered demonstration the delegation asks
    # for.
    ap.add_argument("--capture-keys",
                    default="battle-,iface-,abilities-,fx-")
    a = ap.parse_args()

    rom = REPO / "build" / f"{NAME}.nes"
    manifest = REPO / "build" / f"{NAME}-manifest.json"
    if not rom.exists():
        print(f"error: {rom} not built -- run "
              f"game/celestina-demo/build-game.sh qualify first",
              file=sys.stderr)
        return 1
    digest = sha(rom)

    out = REPO / a.out
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rom, out / rom.name)
    if manifest.exists():
        shutil.copy2(manifest, out / manifest.name)

    keys = [k for k in a.capture_keys.split(",") if k]
    kept, foreign, orphan = collect(
        pathlib.Path(a.evidence) / "authentic", out, digest, keys)

    lines = []
    for p in sorted(out.iterdir()):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            lines.append(f"{sha(p)}  {p.name}")
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")

    print(f"ROM          {digest}")
    print(f"package      {out}")
    print(f"captures     {len(kept)} kept, {foreign} from another ROM, "
          f"{orphan} unattributable")
    print("README.md is written by hand and is NOT generated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
