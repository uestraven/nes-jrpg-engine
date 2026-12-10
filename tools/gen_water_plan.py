#!/usr/bin/env python3
"""Generate the Mesen water-animation plan.

    python3 -I tools/gen_water_plan.py \
        --out tools/container/harness/qualify_world_water_data.lua

Assignment 014 §9. The rendered-frame qualification has to know how many
animation frames the build declares, how many game frames separate them, and
WHICH TILE INDICES are allowed to differ between banks -- and all three come
from the authored tileset, so a hand-written copy in the Lua script would be a
second source that a tileset edit silently invalidates. `run.py` picks up
`<script>_data.lua` automatically.

THE TILE INDICES ARE THE POINT. §9 asks for "unrelated background tiles remain
unchanged", and that check is only as good as its idea of which tiles are
related. Taking the indices from the compiler means the harness cannot be
fooled by an animation that quietly touched a fourth tile.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import gen_world_assets as G  # noqa: E402


def build() -> str:
    root = REPO / "assets" / "world"
    ts = G.load_tileset(root, "village")
    tiles = G.parse_tile_sheet(root / ts["tile_sheet"])
    G.validate_tileset(ts, tiles)
    anim = G.load_water_animation(ts, tiles)

    lines = [
        "-- GENERATED FILE -- do not edit.",
        "-- Produced by tools/gen_water_plan.py from the authored tileset.",
        "--",
        "-- Carries the animation's frame count, its cadence and the TILE",
        "-- INDICES that are permitted to differ between animation banks.",
        "-- The Mesen water qualification reads the mapped PPU pattern table",
        "-- and requires every byte outside these tiles to be identical, so",
        "-- the index list is what makes that check meaningful.",
        "WATER_PLAN = {",
    ]
    if anim is None:
        lines += [
            "  -- The STATIC build: the tileset declares no animation.",
            "  frames = 0,",
            "  distinct_patterns = 0,",
            "  period = 0,",
            "  animated_tiles = {},",
            "  animated_names = {},",
            "  banks = {},",
        ]
    else:
        # DISTINCT PATTERNS IS NOT THE FRAME COUNT. The four-frame sequence
        # uses offsets 0, 1, 2, 1 -- a sway rather than a drift -- so frames 1
        # and 3 are the SAME artwork in two different banks. A harness that
        # expected four distinct patterns failed on a correct ROM.
        distinct = len({bytes(b"".join(
            patch[i] for i in sorted(patch))) if patch else b""
            for patch in anim["frames"]})
        lines += [
            f"  frames = {len(anim['banks'])},",
            f"  distinct_patterns = {distinct},",
            f"  period = {anim['period']},",
            "  animated_tiles = { "
            + ", ".join(str(i) for i in anim["indices"]) + " },",
            "  animated_names = { "
            + ", ".join(f'"{n}"' for n in anim["animated"]) + " },",
            "  banks = { " + ", ".join(str(b) for b in anim["banks"]) + " },",
        ]
    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--also", action="append", default=[],
                    help="a second consumer that needs the same plan; written "
                         "from ONE pass, so two harnesses cannot disagree")
    ap.add_argument("--check", action="store_true",
                    help="exit non-zero if the file on disk is stale")
    a = ap.parse_args()
    text = build()
    targets = [pathlib.Path(a.out)] + [pathlib.Path(x) for x in a.also]
    if a.check:
        stale = [t for t in targets
                 if not t.exists() or t.read_text() != text]
        if stale:
            print(f"stale; regenerate: {', '.join(str(t) for t in stale)}",
                  file=sys.stderr)
            return 1
        return 0
    for t in targets:
        t.write_text(text)
        print(f"written to {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
