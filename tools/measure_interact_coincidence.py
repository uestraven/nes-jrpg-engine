#!/usr/bin/env python3
"""Can an interaction dispatch share a frame with camera streaming?

    python3 -I tools/measure_interact_coincidence.py

M1-D.4's report claimed it could not: dispatch requires a standing player, a
standing player means no scrolling, no scrolling means no streaming.

**THE ARCHITECT REJECTED THAT, AND WAS RIGHT.** Assignment 012's final review
§1: "A movement step may complete during player_update, leaving player_step
equal to zero and allowing interaction dispatch before camera_update and
stream_update execute."

The ordering makes it reachable:

    player_update
      advance_step        -> the step COMPLETES: player_step = 0, metatile
                             committed
      start_step_if_idle  -> NO direction held, so no new step starts and
                             player_step STAYS zero
    interact_update       -> player_step == 0, so A dispatches
    camera_update         -> follows the player's NEW metatile: the camera
                             MOVES
    stream_update         -> may cross a row or column boundary: it STREAMS

So the condition is not merely reachable, it is reachable by releasing the
d-pad on the frame a step completes and pressing A -- something a player can
do by accident. **Standing-player eligibility proves nothing about scrolling
on a movement-completion frame.**

WHAT THIS MEASURES, with COMPLETE-FRAME accounting borrowed from
tools/frame_budget.py -- every cycle charged, NMI included, which is the only
authority for a headroom claim:

  * dispatch on a movement-completion frame;
  * dispatch coinciding with camera movement;
  * dispatch coinciding with ROW and COLUMN streaming;
  * dispatch coinciding with NPC movement decisions.

CONTROLLER-DRIVEN SINCE M1-D.4-A. Buffered interaction turned this from a
constructed coincidence into ordinary play: the tool holds a direction,
presses A part-way through a step, and keeps the direction held. The request
resolves at the arrival boundary while the camera is moving and the terrain is
streaming -- which is what a player does walking up to someone and pressing A
a little early. The only instrumented part is the CHOICE of which frame to
press on, read from `player_step`; nothing is written to emulated memory and
no state is injected.
"""
import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import frame_budget as FB  # noqa: E402
import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_UP)

REPO = HERE.parent
RESERVATION = 4500
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--on-map", type=int, default=1,
                    help="1 is the overworld: the production map that "
                         "actually scrolls and streams")
    ap.add_argument("--attempts", type=int, default=40)
    ap.add_argument("--phase-offset", type=int, default=0,
                    help="idle frames inserted before the route begins.")
    ap.add_argument("--phase-pause", type=int, default=0,
                    help="idle frames inserted MID-ROUTE, immediately before "
                         "each measured approach, with the camera STOPPED. A "
                         "second, more direct lever on the animation phase: "
                         "frame_count advances while the streamer does not, "
                         "so it decouples the two periods. --phase-offset "
                         "also shifts the phase -- offsets 0 and 1 happened "
                         "to coincide on the same worst frame and offset 2 "
                         "did not -- so both are useful and neither is "
                         "guaranteed to reach every alignment on its own. "
                         "Assignment 014-B §3. AUTHENTIC: idle frames only.")
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    for n in ("interact_update", "act_result", "player_step"):
        if n not in sym:
            raise SystemExit(f"{n} is not in this build")

    fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb.select_large_map(a.on_map):
        raise SystemExit(f"could not select map {a.on_map}")
    if not fb.set_state(0):
        raise SystemExit("could not reach the production population")

    if a.phase_offset:
        fb.nes.run_frames(a.phase_offset)

    maps, _ts, walkable = WR.load()
    here = next(m for m in maps.values() if m["id"] == a.on_map)
    npcs = here.get("npcs") or []

    print("INTERACTION / STREAMING COINCIDENCE, complete-frame accounting")
    print(f"  map {a.on_map}, {len(npcs)} authored NPCs, "
          f"{fb.u8('ent_count')} active")
    print("  every cycle charged including the NMI; idle is the wait_frame")
    print("  bucket. The A press is mid-step with the direction STILL HELD,")
    print("  which is ordinary play now that interaction is buffered.")
    print()

    by_class = collections.defaultdict(list)
    overruns = 0
    dispatches = 0

    # THE TARGET MUST BE AHEAD WHEN THE STEP COMPLETES, which the first
    # version of this tool missed: it walked a loop and pressed A on every
    # completion frame, producing ten ROW-streaming completion frames and
    # ZERO dispatches, because after walking the player faces the tile it is
    # about to enter -- and that tile is empty by definition.
    #
    # So the approach is a STRAIGHT LINE toward an authored NPC. The last
    # step lands the player on the tile beside it, facing it, and that
    # completion frame is the one that can dispatch.
    parked = WR.parked_tiles(npcs)
    grid = WR.grid_of(here, walkable)

    def straight_runs(npc):
        """EVERY straight walkable approach, not just the longest.

        Picking only the longest run is why `dispatch + camera movement` came
        back NOT REACHED in an earlier run: for the two reachable stationary
        NPCs the longest approach is VERTICAL, and both sit on row 2 where
        the camera is clamped at the top of the map, so the camera cannot
        move on the frame the step completes. A horizontal approach to the
        same NPC is shorter but puts the camera in its scroll zone.
        """
        tx, ty = npc["at"]
        out = []
        for (dx, dy), d in STEP_DIR.items():
            stand = (tx - dx, ty - dy)
            if stand not in grid or stand in parked:
                continue
            run = [stand]
            for k in range(2, 9):
                t = (tx - dx * k, ty - dy * k)
                if t not in grid or t in parked:
                    break
                run.append(t)
            if len(run) >= 3:
                out.append((d, run))
        return out

    targets = []
    for i, npc in enumerate(npcs):
        for d, run in straight_runs(npc):
            if WR.tile_path(here, walkable, (fb.u8("player_mt_x"),
                                            fb.u8("player_mt_y")),
                            run[-1], parked) is None:
                continue
            targets.append((i, npc, d, run))
    if not targets:
        raise SystemExit("no authored NPC has a straight walkable approach")

    print(f"-- approaching {len(targets)} NPC(s) in a straight line, "
          f"pressing A on every step-completion frame --")

    def goto(tile):
        for _ in range(30):
            cur = (fb.u8("player_mt_x"), fb.u8("player_mt_y"))
            if cur == tile:
                return True
            path = WR.tile_path(here, walkable, cur, tile, parked)
            if not path:
                return False
            for nxt in path:
                c = (fb.u8("player_mt_x"), fb.u8("player_mt_y"))
                d = STEP_DIR.get((nxt[0] - c[0], nxt[1] - c[1]))
                if d is None:
                    break
                fb.nes.set_buttons(0, BUTTON[d])
                fb.nes.run_frames(1)
                fb.nes.set_buttons(0, 0)
                for _ in range(22):
                    fb.nes.run_frames(1)
                    if fb.u8("player_step") == 0:
                        break
                if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) != nxt:
                    break
        return (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == tile

    def coincidence_frame(d):
        """Press A mid-step with `d` STILL HELD, and measure the arrival.

        BUFFERED INTERACTION MAKES THIS ORDINARY PLAY. Before M1-D.4-A a
        mid-step press was discarded, so reaching a dispatch on a
        movement-completion frame meant releasing the d-pad on exactly the
        right frame -- which no human can do, and which this tool had to
        label instrumented. Now the press is buffered and resolves at the
        arrival boundary WITH THE DIRECTION STILL HELD, so the camera moves
        and the terrain streams on the same frame. That is what a player
        does when they walk up to someone and press A a little early.
        """
        # THE PHASE PAUSE: frame_count advances, the camera does not.
        if a.phase_pause:
            fb.nes.set_buttons(0, 0)
            fb.nes.run_frames(a.phase_pause)
        for _ in range(40):
            fb.nes.set_buttons(0, BUTTON[d])
            fb.nes.run_frames(1)
            if fb.u8("player_step") != 0:
                break
        else:
            return None
        # A for one frame, mid-step, direction still held.
        fb.nes.set_buttons(0, BUTTON[d] | BUTTON_A)
        fb.nes.run_frames(1)
        fb.nes.set_buttons(0, BUTTON[d])
        # Advance to one frame before arrival, then measure the arrival.
        for _ in range(40):
            if fb.u8("player_step") == 1:
                break
            fb.nes.run_frames(1)
        else:
            return None
        before = {
            "col": fb.u8("str_col"), "row": fb.u8("str_row"),
            "cx": fb.u16("cam_x"), "cy": fb.u16("cam_y"),
            "moving": sum(1 for i in range(8)
                          if (fb.u8("ent_flags", i) & 0x80)
                          and fb.u8("ent_step", i)),
        }
        fb.nes.set_buttons(0, BUTTON[d])
        f = fb.measure_frame()
        fb.nes.set_buttons(0, 0)
        if f is None:
            return "overrun"
        cls = []
        if fb.u8("player_step") == 0:
            cls.append("step-complete")
        if fb.u8("act_result") != 0:
            cls.append("DISPATCH")
        if (fb.u16("cam_x"), fb.u16("cam_y")) != (before["cx"], before["cy"]):
            cls.append("camera-moved")
        if fb.u8("str_row") != before["row"]:
            cls.append("ROW-stream")
        if fb.u8("str_col") != before["col"]:
            cls.append("COLUMN-stream")
        after = sum(1 for i in range(8)
                    if (fb.u8("ent_flags", i) & 0x80) and fb.u8("ent_step", i))
        if after > before["moving"]:
            cls.append("npc-decision")
        return (tuple(cls) or ("plain",), idle_of(f))

    per_npc = collections.defaultdict(list)
    per_app = collections.defaultdict(list)
    for rounds in range(max(1, a.attempts // 8)):
        for idx, npc, d, run in targets:
            if not goto(run[-1]):
                per_npc[idx].append("could-not-reach-start")
                continue
            # Walk the straight line inward, pressing A on each completion.
            for _ in range(len(run) - 1):
                r = coincidence_frame(d)
                if r == "overrun":
                    overruns += 1
                    continue
                if r is None:
                    break
                key, idle = r
                by_class[key].append(idle)
                per_npc[idx].append("+".join(key))
                per_app[(idx, d)].append("+".join(key))
                if "DISPATCH" in key:
                    dispatches += 1
            fb.nes.run_frames(4)
        _ = rounds

    print(f"-- {a.attempts} constructed attempts, {dispatches} dispatched, "
          f"{overruns} frames could not be measured --")
    print()
    print("-- per authored NPC, so an unreached condition can be told from "
          "an unreachable one --")
    for idx, npc, d, run in targets:
        obs = per_app.get((idx, d)) or []
        disp = sum(1 for o in obs if "DISPATCH" in o)
        camd = sum(1 for o in obs if "DISPATCH" in o and "camera-moved" in o)
        strm = sum(1 for o in obs if "DISPATCH" in o
                   and ("ROW-stream" in o or "COLUMN-stream" in o))
        print(f"   npcs[{idx}] {npc['at']} ({npc.get('behaviour')}) "
              f"approached {d!r} over {len(run)} tiles: {len(obs)} frames, "
              f"{disp} dispatched, {camd} with the camera moving, "
              f"{strm} while streaming")
    print()
    print(f"  {'class':<54}{'n':>4}{'WORST idle':>12}{'margin':>9}")
    rows = sorted(by_class.items(), key=lambda kv: min(kv[1]))
    for key, idles in rows:
        worst = min(idles)
        print(f"  {'+'.join(key):<54}{len(idles):>4}{worst:>12,}"
              f"{worst - RESERVATION:>+9}")
    print()

    everything = [v for vs in by_class.values() for v in vs]
    dispatch_frames = [v for k, vs in by_class.items() if "DISPATCH" in k
                       for v in vs]
    streaming = [v for k, vs in by_class.items()
                 if "DISPATCH" in k
                 and ("ROW-stream" in k or "COLUMN-stream" in k)
                 for v in vs]
    cam = [v for k, vs in by_class.items()
           if "DISPATCH" in k and "camera-moved" in k for v in vs]

    def line(label, vs):
        if not vs:
            print(f"  {label:<54}{'NOT REACHED':>21}")
            return
        print(f"  {label:<54}{min(vs):>12,}{min(vs) - RESERVATION:>+9}")

    print("-- the four conditions the review asks for --")
    line("dispatch on a movement-completion frame", dispatch_frames)
    line("dispatch + camera movement", cam)
    line("dispatch + ROW or COLUMN streaming", streaming)
    line("any measured frame here", everything)
    print()
    if everything:
        print(f"WORST COMPLETE-FRAME IDLE: {min(everything):,} cycles, "
              f"margin {min(everything) - RESERVATION:+} against the "
              f"{RESERVATION}-cycle production reservation")
    print(f"frames that overran or could not be measured: {overruns}")
    print(f"missed deadlines reported by the ROM: {fb.u16('missed_count')}")


if __name__ == "__main__":
    main()
