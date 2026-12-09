#!/usr/bin/env python3
"""Generate the Mesen NPC qualification's data table. Assignment 010 §15.

    python3 -I tools/gen_npc_itinerary.py \
        --out tools/container/harness/qualify_world_npcs_data.lua

WHY GENERATED. The harness needs, for every map: how many NPCs it authors,
each one's behaviour classification, and a walkable route to the next map.
Hand-writing any of that is how M1-D.1 collected six false failures -- a map
edit silently invalidated a button sequence and the test failed for a reason
that had nothing to do with the ROM.

Everything here comes from the authored JSON and from world.inc, so the
harness and the ROM cannot disagree about what was authored.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import world_routes as WR  # noqa: E402
import gen_world_assets as G  # noqa: E402

REPO = HERE.parent


def lua_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    maps, _ts, walkable = WR.load()
    ent_max = WR.engine_const("ENT_MAX")
    itinerary = WR.chained_itinerary(maps, walkable)

    # The map whose authored population exceeds the slot table -- the one
    # that exercises bounded activation. Chosen from the data, not named.
    # THE BUSIEST MAP, not a bounded one. M1-D.2 ships no map whose
    # population exceeds the slot table: the bounded activation tier was
    # measured and withdrawn because it misses frame deadlines during row
    # streaming. The harness walks the busiest tier-1 map instead, which is
    # where the camera genuinely moves past NPCs.
    busiest = max(maps.items(),
                  key=lambda kv: len(kv[1].get("npcs") or []))[0]
    bounded = [busiest]
    over = [n for n, m in maps.items() if len(m.get("npcs") or []) > ent_max]
    if over:
        raise SystemExit(
            f"map(s) {over} author more NPCs than the {ent_max}-slot table, "
            f"which would select the withdrawn bounded activation tier")

    lines = [
        "-- GENERATED FILE -- do not edit.",
        "-- Produced by tools/gen_npc_itinerary.py from the authored maps.",
        "--",
        "-- Carries, for every map: its authored NPC count, each NPC's",
        "-- behaviour classification, and a walkable chained route to the",
        "-- next map. The Mesen NPC qualification replays these rather than",
        "-- holding button sequences a map edit would silently invalidate.",
        "WORLD_NPC_PLAN = {",
        f"  ent_max = {ent_max},",
        f"  bounded_map = {lua_str(bounded[0])},",
        "  map_names = {",
    ]
    for name, m in sorted(maps.items(), key=lambda kv: kv[1]["id"]):
        lines.append(f"    [{lua_str(m['id'])}] = {lua_str(name)},")
    lines.append("  },")

    lines.append("  maps = {")
    for name, m in sorted(maps.items(), key=lambda kv: kv[1]["id"]):
        npcs = m.get("npcs") or []
        beh = ", ".join(
            f"[{lua_str(i)}] = {G.BEHAVIOURS[n.get('behaviour', 'still')]}"
            for i, n in enumerate(npcs))
        lines.append(
            f"    [{lua_str(name)}] = {{ name = {lua_str(name)}, "
            f"count = {len(npcs)}, beh = {{{beh}}} }},")
    lines.append("  },")

    lines.append("  itinerary = {")
    for leg in itinerary:
        legs = ", ".join(f'{{"{d}", {n}}}' for d, n in leg["legs"])
        # A direction to walk while watching the camera move past this map's
        # NPCs, before leaving it. Away from the trigger, so the walk does
        # not cross the connection early.
        watch = "up" if leg["legs"] and leg["legs"][0][0] == "down" else "down"
        lines.append(
            f'    {{ from_map = {lua_str(leg["from"])}, '
            f'to_map = {lua_str(leg["to"])}, '
            f'watch_dir = {lua_str(watch)}, legs = {{{legs}}} }},')
    lines.append("  },")
    lines.append("}")

    out = pathlib.Path(args.out)
    out.write_text("\n".join(lines) + "\n")
    print(f"written to {out}")
    print(f"  ent_max {ent_max}, busiest map {bounded[0]!r}, "
          f"{len(itinerary)} itinerary legs")
    for name, m in sorted(maps.items(), key=lambda kv: kv[1]["id"]):
        n = len(m.get("npcs") or [])
        if n:
            print(f"  {name:<12}{n:>3} authored"
                  + ("  (bounded)" if n > ent_max else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
