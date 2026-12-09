#!/usr/bin/env python3
"""Exclusive cycle cost of every routine in the entity update and draw paths.

    python3 -I tools/profile_entity_update.py --state 9

WHY THIS EXISTS. `measure_entities.py` reports whole-routine worsts, which is
the right figure for a resource table and the wrong one for finding where the
time inside `ent_update_all` actually goes. Assignment 008-C.1's
reprioritization response §5 asks specifically why the moving subset of a
population is cheaper than the worst frame, and that question can only be
answered by a per-routine EXCLUSIVE decomposition: cycles charged to the
innermost named routine, so a caller is not credited with its callee's work.

It is this decomposition that found Lever 4. `def_byte_beh` did not stand out
in any whole-routine figure -- it is a leaf, called twice per entity per frame,
and its cost hides inside `ent_update_all`'s total.

ATTRIBUTION, AND WHY THE NMI IS IN THE WATCH LIST. The interrupt fires inside
the entity paths constantly. If the handler were not watched, its cycles would
be charged to whichever entity routine happened to be innermost and every
figure here would be inflated by an amount that depends on timing. It is
watched, so its cycles go to it.

THIS IS ATTRIBUTION, NOT A BUDGET. Use `frame_budget.py` for any capacity or
headroom claim; its buckets sum to a measured frame and this tool's do not
(it runs across frames and discards nothing, but it also makes no claim about
a frame's total).
"""
import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import frame_budget as FB  # noqa: E402
from nesemu.nes import (BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa: E402
                        BUTTON_START, BUTTON_UP)

REPO = HERE.parent

# The entity paths, innermost-first in spirit: every routine that can hold the
# program counter inside an entity update or draw.
ENTITY = ["ent_update_all", "behaviour", "step_advance", "anim_advance",
          "def_byte_beh", "can_step", "player_terrain_at",
          "ent_draw_all", "ent_screen_pos", "ms_draw_16x16_at",
          "ent_set_state", "ent_init"]
# Watched so their cycles are not misattributed to an entity routine.
ELSEWHERE = ["nmi_handler", "queue_flush", "input_poll", "apu_tick",
             "wait_frame", "handle_input", "player_update", "camera_update",
             "stream_update", "camera_commit", "player_draw",
             "ms_begin", "ms_end", "load_scene"]

ROUTE = [(BUTTON_DOWN, 70), (BUTTON_UP, 70), (BUTTON_RIGHT, 70),
         (BUTTON_LEFT, 70)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--state", type=int, default=9)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    watch = [n for n in ENTITY + ELSEWHERE if n in sym]
    missing = [n for n in ENTITY if n not in sym]
    if missing:
        print(f"note: not in this ROM's symbol table: {', '.join(missing)}")

    b = FB.FrameBudget(pathlib.Path(args.rom), sym)
    if not b.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1
    if not b.set_state(args.state):
        print(f"!! could not reach state {args.state}", file=sys.stderr)
        return 1
    b.press(BUTTON_START)

    entries = {sym[n]: n for n in watch}
    cpu = b.nes.cpu
    excl = collections.Counter()
    calls = collections.Counter()
    frames = 0
    nmi = sym["nmi_handler"]

    print(f"state {args.state}: active {b.u8('ent_count')}, "
          f"visible {b.u8('ent_visible')}, rendered {b.u8('ent_drawn')}")

    stack = [("<elsewhere>", 0xFF)]
    for button, count in ROUTE:
        b.nes.set_buttons(0, button)
        # Frames are counted by NMI entry; the route length is in frames, so
        # the instruction loop runs until that many have been seen.
        seen = 0
        while seen < count:
            pc = cpu.pc
            if pc == nmi:
                seen += 1
                frames += 1
            if pc in entries:
                name = entries[pc]
                if name != stack[-1][0]:
                    stack.append((name, cpu.sp))
                    calls[name] += 1
            before = cpu.cycles
            b.nes.step_instruction()
            excl[stack[-1][0]] += cpu.cycles - before
            while len(stack) > 1 and cpu.sp >= stack[-1][1] + 2:
                stack.pop()
        b.nes.set_buttons(0, 0)
        b.nes.run_frames(2)
        stack = [("<elsewhere>", 0xFF)]

    print(f"{frames} frames, every instruction attributed\n")
    print(f"  {'routine':<22}{'calls':>8}{'exclusive':>12}"
          f"{'per call':>10}{'per frame':>11}")
    rows = {}
    for name in ENTITY:
        if name not in excl and name not in calls:
            continue
        c, cy = calls[name], excl[name]
        rows[name] = {"calls": c, "exclusive": cy,
                      "per_call": cy / c if c else 0,
                      "per_frame": cy / frames if frames else 0}
        print(f"  {name:<22}{c:>8}{cy:>12,}"
              f"{(cy / c if c else 0):>10.0f}"
              f"{(cy / frames if frames else 0):>11.1f}")

    update = excl["ent_update_all"] + sum(
        excl[n] for n in ("behaviour", "step_advance", "anim_advance",
                          "def_byte_beh", "can_step", "player_terrain_at"))
    lookup = excl["def_byte_beh"]
    print(f"\n  the whole update path, exclusive sum   {update:>12,}"
          f"   ({update / frames:.0f} per frame)")
    print(f"  of which def_byte_beh                  {lookup:>12,}"
          f"   ({lookup / frames:.0f} per frame)")
    if update:
        print(f"  share of the update path spent re-deriving an immutable "
              f"ROM byte: {100.0 * lookup / update:.0f}%")

    print(f"\n  MOVING versus DECIDING NOT TO MOVE")
    adv = rows.get("step_advance", {}).get("per_call", 0)
    dec = sum(rows.get(n, {}).get("per_call", 0)
              for n in ("behaviour", "def_byte_beh", "can_step",
                        "player_terrain_at"))
    print(f"    advancing a step in progress, per call   {adv:>7.0f}")
    print(f"    deciding whether to start one, per call  {dec:>7.0f}")
    print(f"  A mid-step entity also SKIPS anim_advance's behaviour lookup, "
          f"so the\n  binding frame is the one where entities are idle and "
          f"evaluating -- not\n  the one where the most are moving.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"frames": frames, "routines": rows}, indent=1))
        print(f"\nper-routine records written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
