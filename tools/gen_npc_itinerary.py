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
    ap.add_argument("--also", action="append", default=[],
                    help="additional identical outputs; see the note in "
                         "main() about Mesen's missing `require`")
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
        "-- behaviour classification, SOLIDITY and authored metatile, and a",
        "-- walkable chained route to the next map. The Mesen NPC and",
        "-- collision qualifications replay these rather than holding button",
        "-- sequences a map edit would silently invalidate.",
        "--",
        "-- SOLIDITY IS CARRIED FROM THE AUTHORED JSON because the collision",
        "-- qualification's whole subject is which NPCs obstruct. Asking the",
        "-- ROM which of its entities are solid and then checking that those",
        "-- were the ones that blocked would pass whatever the ROM did.",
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
        solid = ", ".join(
            f"[{lua_str(i)}] = "
            f"{'true' if 'solid' in (n.get('flags') or []) else 'false'}"
            for i, n in enumerate(npcs))
        at = ", ".join(
            f"[{lua_str(i)}] = {{{n['at'][0]}, {n['at'][1]}}}"
            for i, n in enumerate(npcs))
        # THE AUTHORED INTERACTION REFERENCE, carried for M1-D.4. The
        # collision and interaction qualifications check the ROM's published
        # reference against THIS, the authored source -- asking the ROM what
        # it resolved and then checking it against the ROM would pass
        # whatever the ROM did. Zero is the reserved no-interaction value.
        inter = ", ".join(
            f"[{lua_str(i)}] = {n.get('interact', 0)}"
            for i, n in enumerate(npcs))
        n_solid = sum(1 for n in npcs if "solid" in (n.get("flags") or []))
        lines.append(
            f"    [{lua_str(name)}] = {{ name = {lua_str(name)}, "
            f"count = {len(npcs)}, solid_count = {n_solid}, "
            f"beh = {{{beh}}}, solid = {{{solid}}}, at = {{{at}}}, "
            f"interact = {{{inter}}} }},")
    lines.append("  },")

    # ---- collision approach routes, from each map's SPAWN ----------------
    #
    # VALID BECAUSE CYCLING MAPS WITH A RELOADS THE SCENE, and load_scene
    # calls player_init, which places the player on the authored spawn. So a
    # route generated from the spawn is exactly what the Mesen harness can
    # replay after it selects a map -- unlike a route from wherever a
    # transition happened to deposit the player.
    #
    # For each map: one SOLID stationary NPC to walk into and be refused by,
    # and the NON-SOLID NPC to walk through. The solid approach tile is a
    # walkable neighbour of the NPC, and `push` is the direction from it onto
    # the NPC -- the step that must be refused.
    lines.append("  collision = {")
    for name, m in sorted(maps.items(), key=lambda kv: kv[1]["id"]):
        npcs = m.get("npcs") or []
        if not npcs:
            continue
        spawn = tuple(m["spawn"])
        parked = WR.parked_tiles(npcs)
        grid = WR.grid_of(m, walkable)
        parts = []

        solid_entry = None
        for i, n in enumerate(npcs):
            if "solid" not in (n.get("flags") or []):
                continue
            if n.get("behaviour") not in ("still", "anim"):
                continue        # a pacer leaves the tile; not a stable test
            tx, ty = n["at"]
            for (dx, dy), d in (((0, -1), "down"), ((0, 1), "up"),
                                ((-1, 0), "right"), ((1, 0), "left")):
                stand = (tx + dx, ty + dy)
                if stand not in grid or stand in parked:
                    continue
                legs = WR.tile_path(m, walkable, spawn, stand,
                                    parked - {stand})
                if legs is None:
                    continue
                solid_entry = (i, n["at"], stand, d, legs)
                break
            if solid_entry:
                break
        if solid_entry:
            i, at, stand, push, legs = solid_entry
            steps = ", ".join(f'{{{x}, {y}}}' for x, y in legs)
            # AN ESCAPE DIRECTION THAT IS ACTUALLY WALKABLE.
            #
            # The harness checks that movement resumes under a still-HELD
            # button once the direction changes. Taking the opposite of
            # `push` fails on the village, where the player stands at (3,0)
            # and "up" is off the top of the map: a TERRAIN refusal, reported
            # as the input path being stuck. The same mistake was made in the
            # Python test first and fixed the same way.
            escape = None
            for (dx, dy), d in (((0, -1), "up"), ((0, 1), "down"),
                                ((-1, 0), "left"), ((1, 0), "right")):
                cand = (stand[0] + dx, stand[1] + dy)
                if cand == tuple(at) or cand in parked:
                    continue
                if cand in grid:
                    escape = (d, cand)
                    break
            esc = (f', escape = {lua_str(escape[0])}, '
                   f'escape_to = {{{escape[1][0]}, {escape[1][1]}}}'
                   if escape else "")
            parts.append(
                f'solid = {{ npc = {i}, at = {{{at[0]}, {at[1]}}}, '
                f'stand = {{{stand[0]}, {stand[1]}}}, '
                f'push = {lua_str(push)}, path = {{{steps}}}{esc} }}')

        soft = None
        for i, n in enumerate(npcs):
            if "solid" in (n.get("flags") or []):
                continue
            goal = tuple(n["at"])
            legs = WR.tile_path(m, walkable, spawn, goal, parked)
            if legs is None:
                continue
            soft = (i, goal, legs)
            break
        if soft:
            i, goal, legs = soft
            steps = ", ".join(f'{{{x}, {y}}}' for x, y in legs)
            parts.append(
                f'nonsolid = {{ npc = {i}, at = {{{goal[0]}, {goal[1]}}}, '
                f'path = {{{steps}}} }}')

        if parts:
            lines.append(f'    [{lua_str(name)}] = {{ '
                         + ", ".join(parts) + " },")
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

    # ONE PASS, SEVERAL OUTPUTS. Mesen's Lua sandbox has no `require`, so
    # tools/container/run.py concatenates `<script>_data.lua` before each
    # harness -- which means a second harness reading the same plan needs a
    # second file with the same name stem. Writing both from one pass keeps
    # them one source of truth; HostNpcItineraryCopies asserts they are
    # byte-identical, so a regeneration that updated only one is a failure
    # rather than a silent divergence.
    body = "\n".join(lines) + "\n"
    targets = [pathlib.Path(args.out)] + [pathlib.Path(x)
                                          for x in (args.also or [])]
    for out in targets:
        out.write_text(body)
        print(f"written to {out}")
    out = targets[0]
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
