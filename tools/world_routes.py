#!/usr/bin/env python3
"""Shortest walkable routes through the compiled map set, as button presses.

    python3 -I tools/world_routes.py                 # every connection
    python3 -I tools/world_routes.py --from village --to interior

WHY THIS EXISTS. Assignment 009 §13 and §16 need the demonstration traversed
by ordinary controller input, in both directions, for every connection. The
village is deliberately not an open field -- row 7 is fence except at two
columns, and row 6 is blocked in the middle -- so "hold DOWN for ninety
frames" does not reach a door. Hand-reading the grids to write button
sequences is exactly the sort of thing that produces a test which passes for
the wrong reason.

So routes are COMPUTED from the authored maps, by breadth-first search over
the metatiles the collision contract says are walkable, and emitted as the
(button, frames) legs a test or a Mesen script can replay. The search uses
the SAME collision classification the compiler validates with, so a route it
produces is walkable by construction.

MOVE_STEP_FRAMES frames per metatile, because movement is one pixel per frame
and a metatile is sixteen pixels. That is read from the engine's own
configuration, not assumed.
"""
import argparse
import collections
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

REPO = HERE.parent
ASSETS = REPO / "assets" / "world"

# The four directions, as the engine numbers them and as a controller drives
# them. DIR_* comes from world.inc; the names are what nesemu's buttons use.
DIRS = {
    "up":    (0, -1, "DIR_UP"),
    "down":  (0, 1, "DIR_DOWN"),
    "left":  (-1, 0, "DIR_LEFT"),
    "right": (1, 0, "DIR_RIGHT"),
}


def engine_const(name, path=None):
    """An assembly-time constant, read from world.inc."""
    src = (path or (REPO / "src" / "world" / "world.inc")).read_text()
    m = re.search(rf"^{name}\s*=\s*(\d+)", src, re.M)
    if not m:
        raise SystemExit(f"{name} is not declared in world.inc")
    return int(m.group(1))


def load():
    """-> (maps by name, the tileset, walkable metatile-name set)."""
    ts = json.loads((ASSETS / "tilesets" / "village.json").read_text())
    # The collision vocabulary, as the asset pipeline defines it. Only `open`
    # is walkable; `water` and `solid` are not.
    walkable = {mt["name"] for mt in ts["metatiles"]
                if mt["collision"] in ("open", "floor", "path")}
    # The pipeline aliases some names; resolve by asking for the class the
    # generator would compute.
    sys.path.insert(0, str(HERE))
    import gen_world_assets as G
    walkable = set()
    for mt in ts["metatiles"]:
        name = G.TERRAIN_ALIASES.get(mt["collision"], mt["collision"])
        if G.COLLISION[name] == G.COLLISION["open"]:
            walkable.add(mt["name"])
    maps = {}
    for p in sorted((ASSETS / "maps").glob("*.json")):
        m = json.loads(p.read_text())
        maps[m["name"]] = m
    return maps, ts, walkable


def grid_of(m, walkable):
    """-> a set of (x, y) the player can stand on."""
    legend = m["legend"]
    ok = set()
    for y, row in enumerate(m["rows"]):
        for x, ch in enumerate(row):
            if legend[ch] in walkable:
                ok.add((x, y))
    return ok


def route(m, walkable, start, goal):
    """Shortest walkable route from `start` to `goal`. -> [(dir, steps)].

    BFS, not a heuristic: these maps are at most 32x30 and a shortest route
    is what a reviewer would walk.
    """
    ok = grid_of(m, walkable)
    if goal not in ok:
        raise SystemExit(f"{m['name']}: goal {goal} is not walkable")
    if start not in ok:
        raise SystemExit(f"{m['name']}: start {start} is not walkable")
    prev = {start: None}
    q = collections.deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for name, (dx, dy, _) in DIRS.items():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt in ok and nxt not in prev:
                prev[nxt] = (cur, name)
                q.append(nxt)
    if goal not in prev:
        return None
    # Walk back, then compress runs of the same direction into legs.
    steps = []
    cur = goal
    while prev[cur] is not None:
        cur, name = prev[cur]
        steps.append(name)
    steps.reverse()
    legs = []
    for name in steps:
        if legs and legs[-1][0] == name:
            legs[-1][1] += 1
        else:
            legs.append([name, 1])
    return [(d, n) for d, n in legs]


def connections(maps):
    """Every authored transition, as (source, trigger, dest, entry, facing)."""
    out = []
    for name, m in maps.items():
        for tr in m.get("transitions") or []:
            dest = tr["to"] if isinstance(tr["to"], str) else None
            if dest is None:
                dest = next(k for k, v in maps.items()
                            if v["id"] == tr["to"])
            out.append({
                "from": name, "at": tuple(tr["at"]), "to": dest,
                "enter": tuple(tr["enter"]),
                "facing": tr.get("facing", "down"),
                "note": tr.get("note", ""),
            })
    return out


#: The demonstration itinerary: both directions of every connection, in an
#: order that leaves the player where the next leg starts. Assignment 009 §13.
ITINERARY = [("village", "overworld"), ("overworld", "village"),
             ("village", "interior"), ("interior", "village"),
             ("village", "storeroom"), ("storeroom", "village")]


def chained_itinerary(maps, walkable, plan=None):
    """The itinerary as routes that chain: each leg starts where the previous
    transition deposits the player.

    ONE DEFINITION, TWO CONSUMERS. The Mesen harness's generated route table
    and tools/investigate_sprite_flash.py both need this, and emitting one
    route per connection with a fixed start is NOT equivalent -- a consumer
    would replay legs from the wrong place, which is the fault that produced
    six false failures in the Python harness. It lived inside the --lua
    branch until the sprite-flash investigation needed it too; copying it
    would have been this project's seventh duplicated-definition defect.
    """
    plan = plan or ITINERARY
    conns = connections(maps)
    by_pair = {(c["from"], c["to"]): c for c in conns}
    chained = []
    at = (maps["village"]["spawn"][0], maps["village"]["spawn"][1])
    cur = "village"
    for src, dst in plan:
        if cur != src:
            raise SystemExit(f"itinerary: at {cur}, expected {src}")
        c = by_pair.get((src, dst))
        if c is None:
            raise SystemExit(f"itinerary: no connection {src} -> {dst}")
        legs = route(maps[src], walkable, tuple(at), c["at"])
        if legs is None:
            raise SystemExit(f"itinerary: {src} {at} -> {c['at']} "
                             f"is unroutable")
        chained.append({**c, "start": list(at),
                        "legs": [[d, n] for d, n in legs]})
        at, cur = c["enter"], dst
    return chained


#: THE INTEGRATED EXPLORATION ROUTE. Assignment 013 §4 and §6.
#:
#: ONE definition, and it is deliberately richer than `ITINERARY`: that one
#: only crosses connections, and §6 asks for a route that also walks up to
#: NPCs, passes through a non-solid one, returns from each interior's NPC to
#: its exit and crosses the new river crossing in BOTH directions.
#:
#: Each step is ("walk", goal, note) within the current map, or
#: ("cross", destination, note). It starts where the ROM starts -- the
#: village spawn -- not at an arbitrary tile, because §4 requires the route
#: to be verified from the actual scene-entry and player positions.
EXPLORATION = [
    ("walk",  (9, 11),     "walk INTO the stray cat -- the only non-solid NPC"),
    ("walk",  (7, 1),      "face the pace_h merchant from the north"),
    ("cross", "interior",  "the west house door"),
    ("walk",  (13, 3),     "beside the pace_v sweeper -- the only vertical pacer"),
    ("cross", "village",   "the RETURN JOURNEY from the interior NPC to its exit"),
    ("walk",  (13, 12),    "face the still guard"),
    ("cross", "storeroom", "the east house door"),
    ("walk",  (3, 6),      "beside the pace_h porter"),
    ("cross", "village",   "the RETURN JOURNEY from the storeroom NPC to its exit"),
    ("cross", "overworld", "out to the overworld"),
    ("walk",  (29, 13),    "EASTBOUND over the river crossing, beside o3"),
    ("walk",  (29, 3),     "north through the eastern half, beside o5"),
    ("walk",  (2, 3),      "WESTBOUND over the river crossing, beside o0"),
    ("cross", "village",   "back into the village -- connection used again"),
    ("cross", "overworld", "and out again -- repeated traversal"),
]


def chained_exploration(maps, walkable, plan=None):
    """`EXPLORATION` as routes that chain. -> [step dicts].

    Each step records where it starts, the legs to walk, and -- for a cross --
    the trigger, the arrival tile and the facing the engine imposes there.
    Walk steps avoid the tiles a stationary solid NPC holds for the life of
    the scene, because a route through one can never complete the step. They
    do NOT avoid a pacer's segment.

    THAT MAKES EACH LEG A CANDIDATE ROUTE, NOT A GUARANTEE -- see
    `route_obstacles` for why the four claims about a pacer must be kept
    apart. A replayed walk must therefore RETRY a refused step within a bound
    and VERIFY arrival, which is what `EmulatedIntegratedTraversal` does; it
    must not assume the step succeeds.
    """
    plan = plan or EXPLORATION
    conns = connections(maps)
    by_pair = {(c["from"], c["to"]): c for c in conns}
    cur = "village"
    at = tuple(maps["village"]["spawn"])
    out = []

    def obstacles(name, keep=None):
        return route_obstacles(maps[name], keep)

    for kind, target, note in plan:
        if kind == "walk":
            goal = tuple(target)
            legs = tile_path_legs(maps[cur], walkable, at, goal,
                                  avoid=obstacles(cur))
            if legs is None:
                raise SystemExit(f"exploration: {cur} {at} -> {goal} "
                                 f"is unroutable")
            out.append({"kind": "walk", "map": cur, "start": list(at),
                        "goal": list(goal), "legs": legs, "note": note})
            at = goal
        else:
            c = by_pair.get((cur, target))
            if c is None:
                raise SystemExit(f"exploration: no connection "
                                 f"{cur} -> {target}")
            legs = tile_path_legs(maps[cur], walkable, at, c["at"],
                                  avoid=obstacles(cur, keep=c["at"]))
            if legs is None:
                raise SystemExit(f"exploration: {cur} {at} -> trigger "
                                 f"{c['at']} is unroutable")
            out.append({"kind": "cross", "map": cur, "start": list(at),
                        "trigger": list(c["at"]), "to": target,
                        "enter": list(c["enter"]), "facing": c["facing"],
                        "legs": legs, "note": note})
            at, cur = tuple(c["enter"]), target
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    ap.add_argument("--lua", default="",
                    help="emit a Lua route table for the Mesen harness")
    args = ap.parse_args()

    step_frames = engine_const("MOVE_STEP_FRAMES")
    maps, ts, walkable = load()
    conns = connections(maps)

    print(f"MOVE_STEP_FRAMES = {step_frames} (one metatile per leg step)\n")
    print(f"{len(conns)} authored connection(s):\n")
    out = []
    for c in conns:
        src = maps[c["from"]]
        # From where the player ARRIVES in the source map -- or its spawn if
        # they got there another way -- to the trigger.
        arrivals = [x["enter"] for x in conns if x["to"] == c["from"]]
        starts = [tuple(src["spawn"])] + [tuple(a) for a in arrivals]
        best = None
        for s in starts:
            r = route(src, walkable, s, c["at"])
            if r is not None and (best is None
                                  or sum(n for _d, n in r)
                                  < sum(n for _d, n in best[1])):
                best = (s, r)
        if best is None:
            print(f"  !! {c['from']} {c['at']} is UNREACHABLE from the spawn "
                  f"or from any arrival point")
            continue
        start, legs = best
        frames = [(d, n * step_frames) for d, n in legs]
        total = sum(f for _d, f in frames)
        print(f"  {c['from']:<10} {str(start):<9} -> trigger {str(c['at']):<9}"
              f" -> {c['to']:<10} {str(c['enter']):<9} facing "
              f"{c['facing']:<5}")
        print(f"             {sum(n for _d, n in legs):>2} steps, "
              f"{total:>4} frames: "
              + ", ".join(f"{d} x{n}" for d, n in legs))
        if c["note"]:
            print(f"             {c['note']}")
        out.append({**c, "start": list(start),
                    "legs": [[d, n] for d, n in legs],
                    "frames": [[d, n] for d, n in frames],
                    "total_frames": total})

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(out, indent=1))
        print(f"\nwritten to {args.json}")
    if args.lua:
        # THE ITINERARY, CHAINED. Each leg is routed from where the PREVIOUS
        # transition actually deposits the player, so the Mesen script can
        # replay the legs in order without routing at run time. Emitting one
        # route per connection with a fixed start is not enough: the script
        # would replay legs from the wrong place, which is exactly the fault
        # that produced six false failures in the Python harness.
        out = chained_itinerary(maps, walkable)
        # A GENERATED LUA TABLE, so the Mesen script carries no hand-written
        # button sequences. Six false failures came from hand-written ones.
        lines = [
            "-- GENERATED FILE -- do not edit.",
            "-- Produced by tools/world_routes.py --lua.",
            "--",
            "-- Shortest walkable routes to every authored transition "
            "trigger, computed",
            "-- by breadth-first search over the same collision "
            "classification the asset",
            "-- compiler validates with. The Mesen transition qualification "
            "replays these",
            "-- rather than carrying button sequences a map edit would "
            "silently invalidate.",
            "WORLD_ROUTES = {",
        ]
        for r in out:
            legs = ", ".join(f'{{"{d}", {n}}}' for d, n in r["legs"])
            lines.append(
                f'  {{ from_map = "{r["from"]}", to_map = "{r["to"]}", '
                f'start = {{{r["start"][0]}, {r["start"][1]}}}, '
                f'trigger = {{{r["at"][0]}, {r["at"][1]}}}, '
                f'enter = {{{r["enter"][0]}, {r["enter"][1]}}}, '
                f'facing = "{r["facing"]}", legs = {{{legs}}} }},')
        lines.append("}")
        pathlib.Path(args.lua).write_text("\n".join(lines) + "\n")
        print(f"written to {args.lua}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# M1-D.3: routing that knows entities exist.
#
# ONE implementation, used by tools/measure_collision.py,
# tools/measure_pace_envelope.py and tests/test_emulated_world.py. Three
# private copies existed for about an hour and two of them were already wrong
# in the same way -- they routed straight through the tile a stationary solid
# NPC stands on, could never complete the step, and reported the goal behind
# it as unreachable. `HostRouteHelperSingleSource` forbids a second copy, for
# the same reason `HostBenchmarkLabels` forbids a second label table.
# ---------------------------------------------------------------------------
def parked_tiles(npcs) -> set:
    """Tiles held for the whole life of a scene by a stationary solid NPC.

    Only `still` and `anim` qualify, because only they hold a tile for the
    whole scene. A pacer is excluded here so that CANDIDATE route planning is
    not refused routes that are usually walkable -- NOT because a pacer is
    harmless. See `route_obstacles` for the four separate claims.
    """
    return {tuple(n["at"]) for n in (npcs or [])
            if "solid" in (n.get("flags") or [])
            and n.get("behaviour") in ("still", "anim")}


def route_obstacles(m, keep=None) -> set:
    """What a route that merely needs to ARRIVE must not step on.

    STATIONARY SOLID NPCs AND TRANSITION TRIGGERS, and the second half is not
    optional. The overworld's trigger back to the village sits at (8,14), ON
    the path row the river crossing uses -- so a route that walked north from
    the arrival tile (8,15) stepped straight onto it and the player was
    returned to the village instead of crossing the river. It cost two test
    failures and it is the same trap CLAUDE.md already records.

    `keep` is the one trigger a crossing is deliberately AIMING at.

    A pacer's segment is NOT here, and that is a CANDIDATE-PLANNING choice
    rather than a claim that a pacer is harmless. **FOUR DIFFERENT CLAIMS GET
    CONFLATED HERE AND THEY MUST NOT BE:**

    1. **Static terrain connectivity** -- `grid_of` and a flood fill, with no
       entity in it. Sound and absolute: terrain does not move.
    2. **Candidate route planning** -- what this function serves. It excludes
       only what is permanently occupied, so the route it enables is one that
       is *usually* walkable. **A step on it may be refused and the route may
       fail.**
    3. **Observed successful traversal** -- a specific run that actually
       arrived, with bounded retries and verified arrival. Evidence about that
       run, not a theorem.
    4. **Conservative essential-route guarantees** -- the asset compiler's
       `_validate_npc_placement`, which uses a pacer's WHOLE terrain segment
       and states that a pacer **CANNOT BE ASSUMED TO VACATE**. That is the
       only guarantee in the system and it must not be weakened.

    **A PACER IS NOT MERELY A DELAY.** M1-D.3 measured the opposite:
    `behaviour` commits the reversed facing *before* `can_step`, so a refusal
    shifts the oscillation window instead of cancelling out -- a pacer's
    excursion grew from 1 to 2 metatiles under sustained blocking -- and a
    pacer can be **PINNED** against a wall with the player on the other side,
    with no legal step in either direction. A pinned pacer holds its tile
    indefinitely, so it **can** deny a route. Earlier wording here said it
    never could, which was wrong.

    Pass nothing at all when the point is to walk INTO an entity.
    """
    out = set(parked_tiles(m.get("npcs")))
    for tr in m.get("transitions") or []:
        t = tuple(tr["at"])
        if keep is None or t != tuple(keep):
            out.add(t)
    return out


def tile_path_legs(m, walkable, start, goal, avoid=()):
    """`tile_path` compressed into [(direction, metatiles)] legs.

    A WRAPPER, NOT A SECOND ROUTER. `HostRouteHelperSingleSource` forbids a
    second search and this adds none: it asks `tile_path` for the tiles and
    only groups consecutive steps that share a direction, which is the form a
    replayed button sequence needs.
    """
    tiles = tile_path(m, walkable, start, goal, avoid)
    if tiles is None:
        return None
    legs, cur = [], tuple(start)
    for nxt in tiles:
        dx, dy = nxt[0] - cur[0], nxt[1] - cur[1]
        name = next(k for k, (ex, ey, _) in DIRS.items()
                    if (ex, ey) == (dx, dy))
        if legs and legs[-1][0] == name:
            legs[-1][1] += 1
        else:
            legs.append([name, 1])
        cur = nxt
    return [[d, n] for d, n in legs]


def tile_path(m, walkable, start, goal, avoid=()):
    """Shortest route from `start` to `goal` as a TILE SEQUENCE.

    Not compressed into legs: a closed-loop walker has to confirm arrival at
    each metatile, because one refused step desynchronises an open-loop walk
    permanently and collision now makes refusals ordinary.

    `avoid` is excluded from the graph -- pass `parked_tiles(...)` to get
    somewhere, and pass nothing when the point is to walk INTO an entity.
    `start` is always admissible even if it is in `avoid`, so a walker that
    has somehow ended up on an excluded tile can still route off it.
    """
    ok = grid_of(m, walkable) - set(avoid)
    ok.add(tuple(start))
    start, goal = tuple(start), tuple(goal)
    if goal not in ok:
        return None
    prev = {start: None}
    q = collections.deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n = (cur[0] + dx, cur[1] + dy)
            if n in ok and n not in prev:
                prev[n] = cur
                q.append(n)
    if goal not in prev:
        return None
    out, cur = [], goal
    while cur is not None:
        out.append(cur)
        cur = prev[cur]
    out.reverse()
    return out[1:]
