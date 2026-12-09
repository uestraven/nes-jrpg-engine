#!/usr/bin/env python3
"""Entity collision: what the occupancy query costs and how often it fires.

    python3 -I tools/measure_collision.py

Assignment 011's approval §4 names the measurements, and says plainly that
"the estimated 250-350-cycle query cost is not a measured result". This tool
produces the measured one, on the SHIPPED six-NPC overworld, before any
authored population is changed -- §4 requires that order.

WHAT IS MEASURED, each one of §4's bullets:

  * successful occupancy queries, and refusals split early (an entity STANDS
    on the tile) from late (a mover RESERVED it);
  * queries that evaluated at least one step in progress;
  * SUSTAINED HELD INPUT against a solid NPC -- the case where the player's
    query runs every frame instead of once per sixteen, because
    start_step_if_idle re-enters player_try_step on every idle frame. §3
    requires this to be qualified explicitly;
  * multiple NPC movement decisions, and row/column streaming coincidences,
    recorded as a frame class alongside every cost;
  * step completion and transition detection on the same frame.

NAVIGATION IS CLOSED-LOOP. The first version of this tool held each route leg
for `tiles * 16 + 2` frames and assumed the player arrived; it did not -- a
single refusal desynchronises an open-loop walk for the rest of the run, and
it reported the player eighteen metatiles from where it believed it was. Every
step here is held until the player's own metatile changes, and the route is
recomputed whenever a step does not complete.

PER-CALL COST IS MEASURED BY STACK DEPTH, not by taking the routine's extent
from the next debug symbol -- that was tried during M1-D.1 and found a local
label 19 bytes in, reporting a twentieth of the real cost.

THIS TOOL IS ATTRIBUTION, NOT A HEADROOM CLAIM. CLAUDE.md is explicit that any
capacity or margin figure must come from tools/frame_budget.py, which charges
every cycle including the NMI.

READ-ONLY: buttons are pressed and memory is read. Nothing is written to
emulated memory, no state is injected and no cheat is used.
"""
import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_SELECT, BUTTON_UP, NES)

REPO = HERE.parent
ROM = REPO / "build" / "jrpg-engine-demo.nes"
MAPFILE = REPO / "build" / "jrpg-engine-demo.map"
SYMS = REPO / "build" / "jrpg-engine-demo.dbg"
FRAME_CYCLES = 29781

BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
AWAY = {"up": "down", "down": "up", "left": "right", "right": "left"}

COUNTERS = ("occ_queries", "occ_src_refuse", "occ_dst_refuse",
            "occ_mover_seen", "occ_player_blk", "occ_npc_blk")

# M1-D.4: the interaction dispatch routine, timed the same way.
INTERACT_ENTRY = "interact_update"


class Probe:
    def __init__(self):
        # maplib.symbols is the ONE symbol reader in this repo; a second
        # parser is how three benchmark label tables came to disagree.
        self.sym = maplib.symbols(MAPFILE, SYMS)
        missing = [c for c in COUNTERS if c not in self.sym]
        if missing:
            raise SystemExit(f"counters absent from the build: {missing}")
        if "tile_occupied" not in self.sym:
            raise SystemExit("tile_occupied is not in this build")
        self.nes = NES(str(ROM))
        self.nes.reset()
        self.nes.run_frames(60)
        self.entry = self.sym["tile_occupied"]
        self.calls = []
        self.classes = collections.defaultdict(list)
        self.frames = []

    def u8(self, n, i=0):
        return self.nes.ram[(self.sym[n] & 0x07FF) + i]

    def u16(self, n):
        a = self.sym[n] & 0x07FF
        return self.nes.ram[a] + self.nes.ram[a + 1] * 256

    def counters(self):
        return {c: self.u16(c) for c in COUNTERS}

    def at(self):
        return (self.u8("player_mt_x"), self.u8("player_mt_y"))

    def select_map(self, want):
        for _ in range(12):
            if self.u8("demo_map") == want:
                return True
            self.nes.set_buttons(0, maplib.world_map_select_mask())
            self.nes.run_frames(6)
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(60)
        return self.u8("demo_map") == want

    def moving(self):
        return sum(1 for i in range(8)
                   if (self.u8("ent_flags", i) & 0x80)
                   and self.u8("ent_step", i))

    def frame(self, buttons, record=True):
        """One frame, instruction by instruction, timing every query."""
        nes = self.nes
        nes.set_buttons(0, buttons)
        b_col = self.u8("str_col")
        b_row = self.u8("str_row")
        b_pstep = self.u8("player_step")
        b_moving = self.moving()
        b_trans = self.u8("trans_pending")
        b_q = self.u16("occ_queries")
        b_src = self.u16("occ_src_refuse")
        b_dst = self.u16("occ_dst_refuse")

        depth = None
        start = 0
        used = 0
        here = []
        while used < FRAME_CYCLES:
            pc = nes.cpu.pc
            sp = nes.cpu.sp
            c0 = nes.cpu.cycles
            if pc == self.entry and depth is None:
                depth = sp
                start = c0
            nes.step_instruction()
            used += nes.cpu.cycles - c0
            if depth is not None and nes.cpu.sp > depth:
                here.append(nes.cpu.cycles - start)
                depth = None

        cls = []
        if self.u8("str_col") != b_col:
            cls.append("column-stream")
        if self.u8("str_row") != b_row:
            cls.append("row-stream")
        if b_pstep and self.u8("player_step") == 0:
            cls.append("player-step-complete")
        decided = max(0, self.moving() - b_moving)
        if decided >= 2:
            cls.append("multi-npc-decision")
        elif decided == 1:
            cls.append("npc-decision")
        if self.u8("trans_pending") != b_trans:
            cls.append("transition-detect")
        key = tuple(cls) or ("plain",)

        rec = {"queries": self.u16("occ_queries") - b_q,
               "src": self.u16("occ_src_refuse") - b_src,
               "dst": self.u16("occ_dst_refuse") - b_dst,
               "calls": here, "class": key}
        if record:
            self.calls.extend(here)
            self.classes[key].extend(here)
            self.frames.append(rec)
        return rec

    def idle(self, n):
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(n)

    def press(self, mask, settle=40):
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(6)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(settle)

    def set_state(self, want):
        if "ent_state" not in self.sym:
            return want == 0
        for _ in range(16):
            if self.u8("ent_state") == want:
                return True
            self.press(BUTTON_SELECT)
        return self.u8("ent_state") == want


# --------------------------------------------------------------------------
def reachable(m, walkable, start):
    """Tiles actually reachable on foot from `start`.

    NOT the walkable set. The overworld has 681 walkable metatiles of which
    only 338 are reachable from the spawn; the rest are across terrain the
    player cannot cross. Routing to an unreachable goal aborted the first
    version of this tool, and an NPC in an unreachable region would have
    measured nothing at all.
    """
    ok = WR.grid_of(m, walkable)
    seen = {start}
    q = collections.deque([start])
    while q:
        c = q.popleft()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n = (c[0] + dx, c[1] + dy)
            if n in ok and n not in seen:
                seen.add(n)
                q.append(n)
    return seen


# tile_path and parked_tiles live in world_routes, which is the ONE
# implementation -- three private copies existed briefly and two were already
# wrong in the same way. HostRouteHelperSingleSource forbids a second.
tile_path = WR.tile_path


def step_to(p, nxt, cap=40):
    """Hold the direction toward adjacent `nxt` until the player arrives."""
    cur = p.at()
    d = STEP_DIR.get((nxt[0] - cur[0], nxt[1] - cur[1]))
    if d is None:
        return False
    for _ in range(cap):
        p.frame(BUTTON[d])
        if p.at() == nxt:
            return True
    return False


def walk_to(p, m, walkable, goal, tries=24, avoid=()):
    """Closed-loop navigation; recomputes the route whenever a step fails."""
    for _ in range(tries):
        if p.at() == goal:
            return True
        path = tile_path(m, walkable, p.at(), goal, avoid)
        if not path:
            return False
        for nxt in path:
            if not step_to(p, nxt):
                break
        else:
            return p.at() == goal
    return p.at() == goal


def _live(p):
    """Every active solid slot -> its metatile."""
    out = {}
    for i in range(8):
        f = p.u8("ent_flags", i)
        if (f & 0x80) and (f & 0x40):
            out[i] = (p.u8("ent_mt_x", i), p.u8("ent_mt_y", i))
    return out


def stats(v):
    if not v:
        return "no samples"
    v = sorted(v)
    return f"n={len(v)} min={v[0]} mean={sum(v) / len(v):.1f} max={v[-1]}"


def delta(a, b):
    return {k: b[k] - a[k] for k in a}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="overworld")
    ap.add_argument("--hold", type=int, default=180)
    ap.add_argument("--hunt", type=int, default=220,
                    help="frames per leg when hunting multiple decisions")
    a = ap.parse_args()

    maps, _ts, walkable = WR.load()
    m = maps[a.map]
    npcs = m.get("npcs") or []
    if not npcs:
        raise SystemExit(f"{a.map} authors no NPCs")

    p = Probe()
    if not p.select_map(m["id"]):
        raise SystemExit(f"could not reach map {a.map}")

    start = tuple(m["spawn"])
    seen = reachable(m, walkable, start)
    solid = sum(1 for n in npcs if "solid" in (n.get("flags") or []))

    print(f"ROM        {ROM.name}")
    print(f"map        {a.map} ({m['width']}x{m['height']}), "
          f"{len(npcs)} authored NPCs, {solid} solid")
    print(f"spawn      {start}, reachable region {len(seen)} metatiles")
    print()

    # ---- phase 1: a walked perimeter route ------------------------------
    # A ROUTE CORNER MUST NOT BE A TILE AN NPC IS STANDING ON. The first run
    # of this tool picked the reachable extremes from terrain alone, and two
    # of the four were the authored tiles of solid stationary NPCs -- so the
    # walk spent 24 route retries x 40 frames shoving into an NPC and
    # reported a 92% refusal rate that described the tool, not the engine.
    parked = WR.parked_tiles(npcs)
    free = seen - parked
    keys = (lambda q: q[0] + q[1], lambda q: -(q[0] + q[1]),
            lambda q: q[0] - q[1], lambda q: q[1] - q[0])
    goals = []
    for k in keys:
        g = max(free, key=k)
        if g not in goals:
            goals.append(g)
    if parked:
        print(f"   {len(parked)} tile(s) held by stationary solid NPCs are "
              f"excluded as route corners: {sorted(parked)}")

    print("-- phase 1: walked perimeter route, every frame instrumented --")
    c0 = p.counters()
    f0 = len(p.frames)
    for g in goals:
        ok = walk_to(p, m, walkable, g, avoid=parked)
        print(f"   {'reached' if ok else 'DID NOT REACH'} {g} "
              f"(player at {p.at()})")
        if not ok:
            # WHY it failed is the interesting part, and inferring it from a
            # refusal count is guesswork. A pacer displaced from its authored
            # envelope and pinned against the map edge by the pushing player
            # will be sitting on the goal, which is a real finding about
            # displacement rather than a tool defect -- so say so here.
            print(f"      live solid entities: "
                  f"{sorted(_live(p).items())}")
            print(f"      authored tiles:      "
                  f"{sorted(tuple(n['at']) for n in npcs)}")
            on_goal = [s for s, q in _live(p).items() if q == g]
            if on_goal:
                print(f"      *** slot(s) {on_goal} are standing ON the "
                      f"goal {g}, displaced from their authored tile")
    d1 = delta(c0, p.counters())
    n1 = len(p.frames) - f0
    print(f"   {n1} frames, {d1['occ_queries']} queries "
          f"({d1['occ_queries'] / max(1, n1):.3f} per frame)")
    print(f"   refusals: {d1['occ_src_refuse']} source, "
          f"{d1['occ_dst_refuse']} reservation "
          f"(player {d1['occ_player_blk']}, NPC {d1['occ_npc_blk']})")
    print(f"   queries that examined a mover: {d1['occ_mover_seen']}")
    print()

    # ---- phase 2: sustained held input into a solid NPC ------------------
    print("-- phase 2: sustained held input against a solid NPC --")
    print("   While blocked, player_step stays 0 and start_step_if_idle")
    print("   re-queries EVERY frame, not every sixteenth. §3 asks for this")
    print("   to be qualified explicitly rather than assumed rare.")
    target = None
    for npc in npcs:
        if "solid" not in (npc.get("flags") or []):
            continue
        if npc.get("behaviour") not in ("still", "anim"):
            continue                    # a mover would wander off the tile
        tx, ty = npc["at"]
        for (dx, dy), d in STEP_DIR.items():
            stand = (tx - dx, ty - dy)
            if stand in seen and tile_path(m, walkable, p.at(), stand,
                                           parked - {stand}):
                target = (npc, stand, d)
                break
        if target:
            break

    if target is None:
        print("   NO REACHABLE TILE adjacent to a stationary solid NPC on "
              "this map; phase 2 not measured")
    elif not walk_to(p, m, walkable, target[1],
                     avoid=parked - {target[1]}):
        print(f"   COULD NOT REACH {target[1]} (player at {p.at()}); "
              f"phase 2 not measured")
    else:
        npc, stand, d = target
        print(f"   NPC {npc['at']} ({npc['behaviour']}, solid); player at "
              f"{stand} holding {d!r}")
        c2 = p.counters()
        held = [p.frame(BUTTON[d]) for _ in range(a.hold)]
        d2 = delta(c2, p.counters())
        after = p.at()
        hc = [c for h in held for c in h["calls"]]
        verdict = ("BLOCKED, correct" if after == stand
                   else "MOVED -- the NPC did not obstruct")
        print(f"   player stayed at {after}: {verdict}")
        print(f"   {a.hold} frames held: {d2['occ_queries']} queries "
              f"({d2['occ_queries'] / a.hold:.2f} per frame)")
        print(f"   occ_player_blk +{d2['occ_player_blk']}, "
              f"source refusals +{d2['occ_src_refuse']}")
        print(f"   query cost while held: {stats(hc)}")
        print(f"   worst frame query total while held: "
              f"{max((sum(h['calls']) for h in held), default=0)}")
        # Release, then walk away. §3 requires movement to resume
        # automatically when occupancy permits, with no re-press.
        p.idle(4)
        for _ in range(40):
            p.frame(BUTTON[AWAY[d]])
        print(f"   after releasing and walking {AWAY[d]!r}: player at "
              f"{p.at()} ({'moved' if p.at() != after else 'STUCK'})")
    print()

    # ---- phase 3: MULTIPLE MOVEMENT DECISIONS IN ONE FRAME --------------
    #
    # The final review's §3 asks for this explicitly, and the first run of
    # this tool did NOT produce it: `ent_timer = slot * 8 + 8` phases the
    # decisions and the period is MOVE_STEP_FRAMES * 4 = 64, so eight slots
    # phased eight apart decide one at a time, by construction.
    #
    # WHAT CAN RE-PHASE THEM IS COLLISION ITSELF. A refused step resets the
    # timer at the moment of refusal, so two NPCs refused on the same frame
    # become synchronised from then on. That is the condition worth hunting,
    # because M1-D.0's second acceptance condition is that eight synchronised
    # decisions during row streaming overran the frame by 567 cycles.
    #
    # Hunted on benchmark state 9 -- eight active, three rendered, moving --
    # which is the only population large enough for the effect.
    print("-- phase 3: multiple movement decisions in one frame --")
    if not p.set_state(9):
        print("   benchmark state 9 is not reachable in this ROM; "
              "not measured")
    else:
        print(f"   benchmark state {p.u8('ent_state')}, "
              f"{p.u8('ent_count')} active")
        c3 = p.counters()
        f3 = len(p.frames)
        seq = [BUTTON_RIGHT, BUTTON_DOWN, BUTTON_LEFT, BUTTON_UP]
        for lap in range(8):
            btn = seq[lap % 4]
            for _ in range(a.hunt):
                p.frame(btn)
        d3 = delta(c3, p.counters())
        hunted = p.frames[f3:]
        multi = [f for f in hunted if f["queries"] >= 2]
        worst = max((sum(f["calls"]) for f in hunted), default=0)
        peak = max((f["queries"] for f in hunted), default=0)
        print(f"   {len(hunted)} frames, {d3['occ_queries']} queries, "
              f"{d3['occ_npc_blk']} NPC refusals")
        print(f"   frames issuing 2+ queries: {len(multi)}; "
              f"peak queries in one frame: {peak}")
        print(f"   worst frame query total:   {worst} cycles")
        classes = collections.Counter(
            "+".join(f["class"]) for f in hunted if f["queries"])
        for k, n in classes.most_common(8):
            print(f"      {k:46s} {n} frames")
        if peak < 2:
            print("   NO FRAME ISSUED TWO QUERIES on this hunt, so the "
                  "multiple-decision case remains UNOBSERVED rather than "
                  "bounded.")
    print()

    # ---- report ---------------------------------------------------------
    c = p.counters()
    print("-- counters, cumulative over the whole run --")
    for k in COUNTERS:
        print(f"   {k:16s} {c[k]}")
    refused = c["occ_src_refuse"] + c["occ_dst_refuse"]
    if c["occ_queries"]:
        print(f"   refusal rate      {refused}/{c['occ_queries']} = "
              f"{100 * refused / c['occ_queries']:.2f}%")
    print()

    print("-- tile_occupied cost, by stack depth --")
    print(f"   every call: {stats(p.calls)}")
    print()
    print("-- by frame class --")
    for key in sorted(p.classes, key=lambda k: -max(p.classes[k] or [0])):
        v = p.classes[key]
        if v:
            print(f"   {'+'.join(key):42s} {stats(v)}")
    print()
    print(f"WORST SINGLE QUERY      {max(p.calls) if p.calls else 0} cycles")
    print(f"WORST FRAME TOTAL       "
          f"{max((sum(f['calls']) for f in p.frames), default=0)} cycles")
    print(f"MOST QUERIES IN A FRAME "
          f"{max((f['queries'] for f in p.frames), default=0)}")
    print()
    print("Headroom is NOT claimed here. tools/frame_budget.py charges every")
    print("cycle including the NMI and is the authority for any margin claim.")


if __name__ == "__main__":
    main()
