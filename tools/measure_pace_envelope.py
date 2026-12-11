#!/usr/bin/env python3
"""Does a refused step break the pacing displacement bound?

    python3 -I tools/measure_pace_envelope.py

Assignment 011's approval §6: "Verify the movement envelope under blocked
conditions. Direction alternation alone must not be assumed to prove a
permanent displacement bound when steps can be refused."

WHY THAT WARNING IS EXACTLY RIGHT. `behaviour` commits the reversed facing
with `sta ent_dir, x` BEFORE it calls can_step, so the attempted direction
alternates whether or not the step succeeds. Left to itself a pacer therefore
oscillates over a measured two metatiles, which is what
PACE_ENVELOPE_METATILES = 3 is set one above. But if an attempt is REFUSED the
position does not change while the direction still flips, so the pair of
attempts that would have cancelled out instead nets one metatile. A refusal
SHIFTS the oscillation window rather than pausing it.

So the question this tool answers is not "does the pacer move" but "does the
window stop shifting", and it answers it by standing the player in the
pacer's way and leaving it there.

  CONTROL   the same NPC, the same number of frames, player parked far away.
            Establishes the unobstructed excursion for this map and build.
  BLOCKED   the player parked on the pacer's axis, adjacent to it, pressing
            nothing. The pacer's steps toward the player are refused.

Both are reported, because a blocked figure without its control proves
nothing.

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
                        BUTTON_RIGHT, BUTTON_UP, NES)

REPO = HERE.parent
ROM = REPO / "build" / "jrpg-engine-demo.nes"
MAPFILE = REPO / "build" / "jrpg-engine-demo.map"
SYMS = REPO / "build" / "jrpg-engine-demo.dbg"

BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
ENT_MAX = 8
ENT_F_ACTIVE = 0x80
ENT_FREE = 0xFF


class Probe:
    def __init__(self):
        self.sym = maplib.symbols(MAPFILE, SYMS)
        self.nes = NES(str(ROM))
        self.nes.reset()
        self.nes.run_frames(60)
        self.avoid = ()         # tiles a stationary solid NPC holds
        self.sample = None      # set to track a pacer during the approach

    def u8(self, n, i=0):
        return self.nes.ram[(self.sym[n] & 0x07FF) + i]

    def u16(self, n):
        a = self.sym[n] & 0x07FF
        return self.nes.ram[a] + self.nes.ram[a + 1] * 256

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

    def still_tracking(self, slot, idx, map_id):
        """Is `slot` STILL the authored NPC `idx` on the same map?

        THE MEASUREMENT IS WORTHLESS WITHOUT THIS. The first run reported an
        11-metatile excursion from 2 refused steps, which is arithmetically
        impossible -- each refusal nets at most one metatile. The approach
        route ran down column 8 and crossed the village trigger at (8,14),
        so the scene reloaded and slot 1 became the VILLAGE's NPC 1, which
        is authored at x=14. The tool had averaged two different characters
        on two different maps.
        """
        return (self.u8("demo_map") == map_id
                and self.u8("ent_def", slot) == idx
                and (self.u8("ent_flags", slot) & ENT_F_ACTIVE) != 0)

    def slot_of(self, authored_index):
        """The runtime slot holding authored NPC `authored_index`, or None."""
        for i in range(ENT_MAX):
            if (self.u8("ent_flags", i) & ENT_F_ACTIVE
                    and self.u8("ent_def", i) == authored_index):
                return i
        return None

    def ent_mt(self, slot):
        return (self.u8("ent_mt_x", slot), self.u8("ent_mt_y", slot))

    def hold(self, buttons, n):
        self.nes.set_buttons(0, buttons)
        self.nes.run_frames(n)


# One implementation, in world_routes. See HostRouteHelperSingleSource.
tile_path = WR.tile_path


def step_to(p, nxt, cap=40):
    cur = p.at()
    d = STEP_DIR.get((nxt[0] - cur[0], nxt[1] - cur[1]))
    if d is None:
        return False
    for _ in range(cap):
        p.hold(BUTTON[d], 1)
        if getattr(p, "sample", None) is not None:
            p.sample()
        if p.at() == nxt:
            return True
    return False


def walk_to(p, m, walkable, goal, tries=24):
    for _ in range(tries):
        if p.at() == goal:
            return True
        path = tile_path(m, walkable, p.at(), goal, p.avoid)
        if not path:
            return False
        for nxt in path:
            if not step_to(p, nxt):
                break
        else:
            return p.at() == goal
    p.hold(0, 1)
    return p.at() == goal


def track(p, slot, frames, idx, map_id, sample=1):
    """Sample a slot's metatile for `frames` -> (xrange, yrange, frames).

    Stops the moment the slot stops holding the NPC we are measuring. See
    Probe.still_tracking for what that guards against.
    """
    xs, ys = [], []
    p.nes.set_buttons(0, 0)
    for _ in range(frames // sample):
        p.nes.run_frames(sample)
        if not p.still_tracking(slot, idx, map_id):
            break
        x, y = p.ent_mt(slot)
        xs.append(x)
        ys.append(y)
    if not xs:
        return None, None, 0
    return (min(xs), max(xs)), (min(ys), max(ys)), len(xs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="village",
                    help="village by default: its pacer is far from every "
                         "transition trigger, so the approach walk cannot "
                         "cross a connection and reload the scene")
    ap.add_argument("--frames", type=int, default=6000)
    a = ap.parse_args()

    env = WR.engine_const("PACE_ENVELOPE_METATILES",
                          REPO / "tools" / "gen_world_assets.py")
    maps, _ts, walkable = WR.load()
    m = maps[a.map]
    npcs = m.get("npcs") or []

    pacers = [(i, n) for i, n in enumerate(npcs)
              if n.get("behaviour") in ("pace_h", "pace_v")
              and "solid" in (n.get("flags") or [])]
    if not pacers:
        raise SystemExit(f"{a.map} authors no solid pacing NPC")

    print(f"map                      {a.map}")
    print(f"PACE_ENVELOPE_METATILES  {env}  (the compiler's authored radius)")
    print(f"frames per condition     {a.frames}")
    print()

    worst = None
    for idx, npc in pacers:
        axis = 0 if npc["behaviour"] == "pace_h" else 1
        home = tuple(npc["at"])

        # ---- control: player parked far away --------------------------
        p = Probe()
        if not p.select_map(m["id"]):
            raise SystemExit("could not reach the map")
        p.avoid = ()
        slot = p.slot_of(idx)
        if slot is None:
            print(f"npcs[{idx}] at {home}: not instantiated, skipped")
            continue
        p.hold(0, 120)
        cx, cy, cn = track(p, slot, a.frames, idx, m["id"])
        if cx is None or cn < a.frames // 2:
            print(f"npcs[{idx}] at {home}: the control lost the slot after "
                  f"{cn} frames; not measured")
            continue
        ctrl = (cx if axis == 0 else cy)
        ctrl_span = ctrl[1] - ctrl[0]
        ctrl_exc = max(abs(ctrl[0] - home[axis]), abs(ctrl[1] - home[axis]))

        # ---- blocked: the player BODY-BLOCKS it -----------------------
        # NOT parked beside it. A pacer commits its reversed facing before
        # its first step, so an NPC authored at x facing RIGHT oscillates
        # over x-1..x and never attempts x+1 -- parking on x+1 refuses
        # nothing, and the first version of this tool reported exactly that:
        # "NOTHING WAS REFUSED, so this says nothing about blocked
        # behaviour". The control run's observed range is used to find the
        # approach tile, and the player then HOLDS inward: it steps into the
        # range whenever the pacer is at the far end, and the pacer's next
        # step toward it is refused.
        #
        # This is the adversarial case approval section 6 warns about, which
        # is the case worth measuring.
        q = Probe()
        q.select_map(m["id"])
        slot_q = q.slot_of(idx)
        # TRANSITION TRIGGERS ARE AVOIDED. Walking down column 8 from the
        # overworld spawn crosses the village door at (8,14), and the scene
        # reload is what made the first run measure two NPCs as one.
        triggers = {tuple(t["at"]) for t in (m.get("transitions") or [])}
        q.avoid = WR.parked_tiles(npcs) | triggers
        # THE CONDITION STARTS HERE, BEFORE THE APPROACH WALK.
        #
        # The baseline used to be sampled after walk_to, and that was wrong
        # in a way that hid the whole result: the route to the approach tile
        # runs along the pacer's own row, so the player shoved it three
        # metatiles before the counter baseline was read. The displacement
        # was measured correctly and then reported as "NOTHING WAS REFUSED",
        # because every refusal had already happened.
        before_blk = q.u16("occ_npc_blk")
        before_pblk = q.u16("occ_player_blk")

        lo, hi = ctrl
        # EVERY CANDIDATE IS TRIED WITH AN ACTUAL WALK, not committed to on
        # the strength of a terrain route. The village pacer gets PINNED
        # against the map edge at x=0 -- blocked by the edge on one side and
        # by the player on the other -- so the approach tile on that side is
        # permanently occupied and unreachable. The first version found a
        # terrain route to it, committed, failed to walk it and gave up
        # without ever trying the other side.
        approach = None
        attempts = []
        for off, push in ((lo - 1, +1), (hi + 1, -1),
                          (lo - 2, +1), (hi + 2, -1)):
            cand = ((off, home[1]) if axis == 0 else (home[0], off))
            if tile_path(m, walkable, q.at(), cand, q.avoid) is None:
                continue
            inward = ("right" if push > 0 else "left") if axis == 0 \
                else ("down" if push > 0 else "up")
            if walk_to(q, m, walkable, cand):
                approach = (cand, inward)
                break
            attempts.append((cand, q.at()))
        if approach is None or slot_q is None:
            print(f"npcs[{idx}] at {home}: could not reach any approach "
                  f"tile on its axis; attempted {attempts}. Blocked "
                  f"condition NOT measured")
            continue
        stand, inward = approach

        bxs, bys = [], []

        lost = []

        def sample():
            if not q.still_tracking(slot_q, idx, m["id"]):
                lost.append(True)
                return False
            bx, by = q.ent_mt(slot_q)
            bxs.append(bx)
            bys.append(by)
            return True

        q.sample = sample

        # SUSTAINED BODY-BLOCKING, NOT A DRIVE-BY. Holding inward once walks
        # the player through the pacer's range and then away down the row:
        # a handful of refusals, then nothing. Oscillating back and forth
        # across the range keeps the player in contention for the whole
        # measurement, which is the adversarial case §6 names.
        outward = {"right": "left", "left": "right",
                   "down": "up", "up": "down"}[inward]
        half = 48
        done = 0
        while done < a.frames and not lost:
            for d in (inward, outward):
                q.nes.set_buttons(0, BUTTON[d])
                for _ in range(half):
                    q.nes.run_frames(1)
                    if not sample():
                        break
                    done += 1
                    if done >= a.frames:
                        break
                if done >= a.frames or lost:
                    break
        q.nes.set_buttons(0, 0)
        if lost or not bxs:
            print(f"npcs[{idx}] at {home}: THE SLOT STOPPED HOLDING THIS "
                  f"NPC after {done} frames -- DISCARDED rather than "
                  f"averaged across two different characters.")
            print(f"            player at {q.at()} on map "
                  f"{q.u8('demo_map')} (wanted {m['id']}), "
                  f"ent_def[{slot_q}] = {q.u8('ent_def', slot_q)} "
                  f"(wanted {idx})")
            continue
        blocked = ((min(bxs), max(bxs)) if axis == 0
                   else (min(bys), max(bys)))
        blk_span = blocked[1] - blocked[0]
        blk_exc = max(abs(blocked[0] - home[axis]),
                      abs(blocked[1] - home[axis]))
        refusals = q.u16("occ_npc_blk") - before_blk
        p_refusals = q.u16("occ_player_blk") - before_pblk

        print(f"npcs[{idx}] {npc['behaviour']} at {home}, slot {slot}")
        print(f"   CONTROL  player far away at {p.at()}")
        print(f"            axis range {ctrl}, span {ctrl_span}, "
              f"excursion {ctrl_exc}")
        print(f"   BLOCKED  player approached {stand} then oscillated "
              f"{inward!r}/{outward!r} across its range")
        print(f"            axis range {blocked}, span {blk_span}, "
              f"excursion {blk_exc}")
        print(f"            NPC steps refused by occupancy: {refusals}")
        print(f"            player steps refused by occupancy: "
              f"{p_refusals}")
        if refusals == 0:
            print(f"            NOTHING WAS REFUSED, so this says nothing "
                  f"about blocked behaviour")
        print(f"   verdict  excursion {blk_exc} vs envelope {env}: "
              f"{'WITHIN' if blk_exc <= env else 'EXCEEDS'}")
        print()
        if refusals and (worst is None or blk_exc > worst[0]):
            worst = (blk_exc, idx, home, refusals)

    print("-" * 68)
    if worst is None:
        print("NO BLOCKED CONDITION WAS ACTUALLY PRODUCED. The envelope is")
        print("therefore UNVERIFIED under refusal, and no bound may be")
        print("claimed from this run.")
    else:
        exc, idx, home, refusals = worst
        print(f"WORST MEASURED EXCURSION UNDER REFUSAL: {exc} metatiles")
        print(f"  npcs[{idx}] at {home}, {refusals} refused steps")
        print(f"  PACE_ENVELOPE_METATILES = {env}")
        if exc > env:
            print("  THE ENVELOPE DOES NOT BOUND DISPLACEMENT UNDER REFUSAL.")
            print("  A compiler constraint that relies on it is unsound and")
            print("  an authoring restriction is required -- approval §7.")
        else:
            print("  Within the envelope ON THIS SAMPLE. This is a SAMPLED")
            print("  result from one parked player, not a proof: the")
            print("  alternation argument does not bound displacement, so a")
            print("  player who actively chases a pacer is not covered.")


if __name__ == "__main__":
    main()
