#!/usr/bin/env python3
"""What interaction dispatch costs. Assignment 012 §8.

    python3 -I tools/measure_interact.py

§8 names four things to measure:

  * ordinary NON-INTERACTION frame overhead -- what every frame pays for the
    routine existing at all;
  * the MAXIMUM dispatch cost, on a frame that actually resolves a target;
  * FEEDBACK PROCESSING IN THE NMI -- which is zero by construction, and this
    measures it rather than asserting it;
  * interaction COINCIDING with movement completion and streaming.

MEASURED BY STACK DEPTH, not by taking the routine's extent from the next
debug symbol -- that was tried during M1-D.1 and found a local label 19 bytes
in, reporting a twentieth of the real cost.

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
FRAME_CYCLES = 29781
FRAME_STEP = 16      # MOVE_STEP_FRAMES

STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}


class Probe:
    def __init__(self):
        self.sym = maplib.symbols(MAPFILE, SYMS)
        for n in ("interact_update", "act_result", "act_flash", "nmi_handler"):
            if n not in self.sym:
                raise SystemExit(f"{n} is not in this build")
        self.nes = NES(str(ROM))
        self.nes.reset()
        self.nes.run_frames(60)
        self.entry = self.sym["interact_update"]
        self.nmi = self.sym["nmi_handler"]

    def u8(self, n, i=0):
        return self.nes.ram[(self.sym[n] & 0x07FF) + i]

    def u16(self, n):
        a = self.sym[n] & 0x07FF
        return self.nes.ram[a] + self.nes.ram[a + 1] * 256

    def at(self):
        return (self.u8("player_mt_x"), self.u8("player_mt_y"))

    def select_map(self, want):
        for _ in range(14):
            if self.u8("demo_map") == want:
                return True
            self.nes.set_buttons(0, maplib.world_map_select_mask())
            self.nes.run_frames(8)
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(70)
        return self.u8("demo_map") == want

    def align(self):
        """Run to the next NMI entry, so a measured frame is a real frame.

        WITHOUT THIS A WINDOW CAN CONTAIN TWO interact_update CALLS. The
        window was FRAME_CYCLES of instructions from wherever the CPU
        happened to be, so a buffered request could be CREATED and CONSUMED
        inside one sample -- and the create/consume classes never appeared at
        all, which is how this was noticed.
        """
        for _ in range(200000):
            if self.nes.cpu.pc == self.nmi:
                return True
            self.nes.step_instruction()
        return False

    def frame(self, buttons):
        """One frame, instruction by instruction.

        -> dict with the dispatch cost, the NMI cost, and a frame class.
        """
        nes = self.nes
        nes.set_buttons(0, buttons)
        self.align()
        b_col, b_row = self.u8("str_col"), self.u8("str_row")
        b_pstep = self.u8("player_step")

        act_depth, act_start, act_cycles = None, 0, 0
        act_result_seen, flashing_seen = 0, False
        pending_before = self.u8("act_pending")
        pending_set, pending_cleared = False, False
        nmi_depth, nmi_start, nmi_cycles = None, 0, 0
        used = 0
        while used < FRAME_CYCLES:
            pc, sp, c0 = nes.cpu.pc, nes.cpu.sp, nes.cpu.cycles
            if pc == self.entry and act_depth is None:
                act_depth, act_start = sp, c0
            if pc == self.nmi and nmi_depth is None:
                nmi_depth, nmi_start = sp, c0
            nes.step_instruction()
            used += nes.cpu.cycles - c0
            if act_depth is not None and nes.cpu.sp > act_depth:
                act_cycles += nes.cpu.cycles - act_start
                act_depth = None
                # READ act_result THE MOMENT THE ROUTINE RETURNS.
                #
                # This window is FRAME_CYCLES of instructions from wherever
                # the CPU happened to be, not an NMI-aligned frame, so it can
                # span a boundary and contain the NEXT interact_update -- and
                # that one clears act_result at its top. Reading at the end
                # of the window reported a 231-cycle dispatch as an ordinary
                # frame with result 0.
                if self.u8("act_result") != 0:
                    act_result_seen = self.u8("act_result")
                if self.u8("act_flash") != 0:
                    flashing_seen = True
                # M1-D.4-A: did this call CREATE a buffered request, or
                # CONSUME one? Read at the moment the routine returns, for
                # the same reason act_result is.
                now = self.u8("act_pending")
                if now and not pending_before:
                    pending_set = True
                if pending_before and not now:
                    pending_cleared = True
            if nmi_depth is not None and nes.cpu.sp > nmi_depth:
                nmi_cycles += nes.cpu.cycles - nmi_start
                nmi_depth = None

        cls = []
        if self.u8("str_col") != b_col:
            cls.append("column-stream")
        if self.u8("str_row") != b_row:
            cls.append("row-stream")
        if b_pstep and self.u8("player_step") == 0:
            cls.append("player-step-complete")
        if pending_set:
            cls.append("REQUEST-created")
        if pending_cleared:
            cls.append("REQUEST-consumed")
        if act_result_seen:
            cls.append("DISPATCH")
        if flashing_seen or self.u8("act_flash") != 0:
            cls.append("flashing")
        return {"act": act_cycles, "nmi": nmi_cycles,
                "cls": tuple(cls) or ("plain",),
                "result": act_result_seen}


def stats(v):
    if not v:
        return "no samples"
    v = sorted(v)
    return f"n={len(v)} min={v[0]} mean={sum(v) / len(v):.1f} max={v[-1]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="village")
    ap.add_argument("--presses", type=int, default=6)
    a = ap.parse_args()

    maps, _ts, walkable = WR.load()
    m = maps[a.map]
    npcs = m.get("npcs") or []
    p = Probe()
    if not p.select_map(m["id"]):
        raise SystemExit(f"could not reach {a.map}")

    print(f"ROM   {ROM.name}")
    print(f"map   {a.map}, {len(npcs)} authored NPCs")
    print()

    by_class = collections.defaultdict(list)
    nmi_flash, nmi_plain = [], []
    dispatches, idle_frames = [], []

    # ---- 1. ORDINARY NON-INTERACTION FRAMES ------------------------------
    # Walking and standing, with no press. This is what every frame pays for
    # the routine existing.
    for btn in (0, BUTTON["down"], BUTTON["right"], BUTTON["up"],
                BUTTON["left"]):
        for _ in range(40):
            r = p.frame(btn)
            by_class[r["cls"]].append(r["act"])
            idle_frames.append(r["act"])
            (nmi_flash if "flashing" in r["cls"] else nmi_plain).append(
                r["nmi"])
    p.nes.set_buttons(0, 0)
    p.nes.run_frames(4)

    print("-- ordinary NON-INTERACTION frames --")
    print(f"   interact_update cost: {stats(idle_frames)}")
    print()

    # ---- 2. ACTUAL DISPATCH FRAMES ---------------------------------------
    # Face an NPC by bumping it: player_try_step assigns player_dir before
    # any check, so a refused step turns the player.
    parked = WR.parked_tiles(npcs)
    target = None
    for i, npc in enumerate(npcs):
        if npc.get("behaviour") not in ("still", "anim"):
            continue
        tx, ty = npc["at"]
        for (dx, dy), d in STEP_DIR.items():
            stand = (tx - dx, ty - dy)
            if WR.tile_path(m, walkable, p.at(), stand, parked) is None:
                continue
            target = (i, npc, stand, d)
            break
        if target:
            break
    if target is None:
        raise SystemExit("no reachable stationary NPC on this map")
    idx, npc, stand, push = target

    # WALK THERE, TAPPING. A held direction starts the next step in the
    # same frame the current one completes, so holding until the target tile
    # appears overshoots by a metatile and desynchronises every later leg --
    # the first version of this tool did that and ended up two tiles away,
    # facing a roof, measuring a dispatch that could not happen.
    def tap(d):
        p.nes.set_buttons(0, BUTTON[d])
        p.nes.run_frames(1)
        p.nes.set_buttons(0, 0)
        for _ in range(FRAME_STEP + 6):
            p.nes.run_frames(1)
            if p.u8("player_step") == 0:
                break

    for _ in range(24):
        if p.at() == stand:
            break
        path = WR.tile_path(m, walkable, p.at(), stand, parked)
        if not path:
            raise SystemExit(f"cannot route to {stand} from {p.at()}")
        for nxt in path:
            cur = p.at()
            tap(STEP_DIR[(nxt[0] - cur[0], nxt[1] - cur[1])])
            if p.at() != nxt:
                break
    if p.at() != stand:
        raise SystemExit(f"could not reach {stand}; stopped at {p.at()}")
    p.nes.set_buttons(0, 0)
    p.nes.run_frames(4)
    print(f"-- dispatch frames: facing {npc.get('name')!r} at {npc['at']} "
          f"from {p.at()} --")

    # face it, then press A repeatedly
    tap(push)                   # refused by the solid NPC; turns us to face
    p.nes.set_buttons(0, 0)
    p.nes.run_frames(4)

    print(f"   player ({p.u8('player_mt_x')},{p.u8('player_mt_y')}) "
          f"dir {p.u8('player_dir')} step {p.u8('player_step')} "
          f"ent_state {p.u8('ent_state')} count {p.u8('map_npc_count')} "
          f"map {p.u8('demo_map')}")
    for i in range(8):
        f = p.u8("ent_flags", i)
        if f & 0x80:
            print(f"      slot {i}: def {p.u8('ent_def', i)} at "
                  f"({p.u8('ent_mt_x', i)},{p.u8('ent_mt_y', i)}) "
                  f"flags ${f:02X}")

    # ---- 2b. BUFFERED: press A mid-step, with the direction held ----
    # M1-D.4-A. The request is created on a frame where player_step is
    # non-zero and consumed at the arrival boundary, so the two costs can be
    # told apart.
    # A WALKABLE AWAY DIRECTION, CHOSEN NOT ASSUMED. Taking the opposite of
    # `push` put the elder's probe at (3,0) stepping UP -- off the top of the
    # map -- so the step was refused, the player never moved, and the
    # "mid-step" press was a stationary one. The create/consume classes never
    # appeared and the cause looked like the classifier. THIRD TIME this
    # project has been bitten by assuming the opposite direction is walkable.
    grid = WR.grid_of(m, walkable)
    npc_tile = tuple(npc["at"])
    away = None
    for (dx, dy), d in STEP_DIR.items():
        cand = (stand[0] + dx, stand[1] + dy)
        if cand in grid and cand != npc_tile:
            away = d
            break
    if away is None:
        raise SystemExit(f"no walkable step away from {stand}")
    print(f"   buffered probe: stepping {away!r} off {stand} and pressing A "
          f"mid-step")
    for _ in range(a.presses):
        p.nes.set_buttons(0, BUTTON[away])
        for _ in range(2):
            r = p.frame(BUTTON[away])
            by_class[r["cls"]].append(r["act"])
        # mid-step press, direction still held
        r = p.frame(BUTTON[away] | BUTTON_A)
        by_class[r["cls"]].append(r["act"])
        if r["result"]:
            dispatches.append(r["act"])
        for _ in range(FRAME_STEP + 4):
            r = p.frame(BUTTON[away])
            by_class[r["cls"]].append(r["act"])
            if r["result"]:
                dispatches.append(r["act"])
        p.nes.set_buttons(0, 0)
        p.nes.run_frames(2)
        # walk back so the next round starts from the same place
        tap(push)
        p.nes.run_frames(2)

    for _ in range(a.presses):
        p.nes.set_buttons(0, BUTTON_A)
        for _ in range(3):
            r = p.frame(BUTTON_A)
            by_class[r["cls"]].append(r["act"])
            if r["result"]:
                dispatches.append(r["act"])
            (nmi_flash if "flashing" in r["cls"] else nmi_plain).append(
                r["nmi"])
        p.nes.set_buttons(0, 0)
        for _ in range(22):
            r = p.frame(0)
            by_class[r["cls"]].append(r["act"])
            (nmi_flash if "flashing" in r["cls"] else nmi_plain).append(
                r["nmi"])

    # ---- 3. INTERACTION COINCIDING WITH MOVEMENT AND STREAMING ----------
    print(f"   dispatch frames measured: {len(dispatches)}")
    print(f"   cost on a DISPATCH frame: {stats(dispatches)}")
    print()

    print("-- by frame class --")
    for key in sorted(by_class, key=lambda k: -max(by_class[k] or [0])):
        v = by_class[key]
        if v:
            print(f"   {'+'.join(key):44s} {stats(v)}")
    print()

    print("-- FEEDBACK PROCESSING IN THE NMI --")
    print(f"   NMI, flash NOT running: {stats(nmi_plain)}")
    print(f"   NMI, flash running:     {stats(nmi_flash)}")
    if nmi_plain and nmi_flash:
        d = (sum(nmi_flash) / len(nmi_flash)
             - sum(nmi_plain) / len(nmi_plain))
        print(f"   mean difference:        {d:+.1f} cycles")
        print("   The flash works through the ppu_mask SHADOW, which the NMI")
        print("   already published, so the expected difference is zero.")
    print()
    print("Headroom is NOT claimed here. tools/frame_budget.py charges every")
    print("cycle including the NMI and is the authority for any margin claim.")


if __name__ == "__main__":
    main()
