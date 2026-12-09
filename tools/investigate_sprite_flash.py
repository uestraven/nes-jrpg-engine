#!/usr/bin/env python3
"""What sprites does the PPU actually DISPLAY on each frame of a transition?

    python3 -I tools/investigate_sprite_flash.py
    python3 -I tools/investigate_sprite_flash.py --style 1 --route 2

Assignment 009's owner playtest reported sprite flashes after transitions.
Automated verification had passed, so the first job is to find out why the
checks did not see what the owner saw.

WHY THE EXISTING MESEN CHECK COULD NOT SEE IT. That check read OAM once per
frame through H.oam8, which reads real sprite RAM -- but it read it at the
FRAME BOUNDARY, after that frame's NMI had already run its OAM DMA. The
screen buffer it compared against was the frame just *rendered*, which was
drawn from OAM as it stood BEFORE that DMA. So the check compared a frame of
video with the OAM state of the frame after it, and a single stale frame
falls straight through the gap.

WHAT THIS TOOL SAMPLES INSTEAD. It steps the CPU one instruction at a time
and samples at VBLANK_END -- the moment visible rendering begins -- which is
the OAM content that actually determines the frame the player sees. At that
instant it compares:

    hardware OAM      nes.oam, what the DMA has delivered to the PPU
    engine shadow     oam_buffer in CPU RAM, what the main thread composed

A frame where rendering is enabled and these two disagree is a frame that
displays something the engine did not intend. That is the defect, stated as
a comparison rather than as an eyeball.

READ-ONLY. Buttons are pressed and memory is read; nothing is written to
emulated memory, no state is injected.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_START, BUTTON_UP, NES,
                        VBLANK_END_CYCLE)

REPO = HERE.parent
BTN = {"up": BUTTON_UP, "down": BUTTON_DOWN,
       "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
RENDER_BITS = 0x18
OAM_HIDDEN = 0xEF


def live_slots(buf):
    """Slots whose Y is on screen. OAM Y >= $EF is the project's hide value."""
    return [i for i in range(64) if buf[i * 4] < OAM_HIDDEN]


def describe(buf, slots, limit=3):
    return " ".join(f"s{i}=({buf[i * 4 + 3]},{buf[i * 4]})"
                    for i in slots[:limit])


class Probe:
    def __init__(self, rom, sym, step_frames):
        self.sym = sym
        self.step_frames = step_frames
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.oam_base = sym["oam_buffer"] & 0x07FF

    def u8(self, n):
        return self.nes.ram[self.sym[n] & 0x07FF]

    def shadow(self):
        b = self.oam_base
        return bytes(self.nes.ram[b:b + 256])

    def rendering(self):
        return bool(self.nes.ppu.mask & RENDER_BITS)

    def select_style(self, want):
        for _ in range(6):
            if self.u8("trans_style") == want:
                return True
            for btn, n in ((BUTTON_START, 5), (BUTTON_START | BUTTON_B, 5),
                           (BUTTON_START, 5), (0, 5)):
                self.nes.set_buttons(0, btn)
                self.nes.run_frames(n)
        return self.u8("trans_style") == want

    def step(self, direction):
        m = self.u8("demo_map")
        self.nes.set_buttons(0, BTN[direction])
        for _ in range(max(1, self.step_frames - 4)):
            self.nes.run_frames(1)
            if self.u8("demo_map") != m:
                return True
        self.nes.set_buttons(0, 0)
        for _ in range(self.step_frames + 8):
            self.nes.run_frames(1)
            if self.u8("demo_map") != m:
                return True
            if self.u8("player_step") == 0:
                break
        self.nes.run_frames(3)
        return False

    def run_to_visible_start(self):
        """Step instructions until visible rendering begins. -> True if ok.

        VBLANK_END_CYCLE is scanline 261 dot 1, the last moment before the
        PPU starts fetching for the visible frame. Sampling here is sampling
        what the frame will be drawn from.
        """
        start = self.nes.frame_cycle
        if start >= VBLANK_END_CYCLE:          # already past it; finish frame
            while self.nes.frame_cycle >= start:
                self.nes.step_instruction()
                start = -1 if self.nes.frame_cycle < start else start
                if start == -1:
                    break
        for _ in range(200000):
            if self.nes.frame_cycle >= VBLANK_END_CYCLE:
                return True
            self.nes.step_instruction()
        return False

    def watch(self, direction, frames, hold):
        """Cross the trigger, sampling every frame at visible-render start."""
        m0 = self.u8("demo_map")
        rows = []
        crossed_at = None
        first_visible = None
        saw_blank = False
        self.nes.set_buttons(0, BTN[direction])
        for f in range(1, frames + 1):
            if not self.run_to_visible_start():
                break
            rendering = self.rendering()
            hw, sh = bytes(self.nes.ppu.oam), self.shadow()
            lh, ls = live_slots(hw), live_slots(sh)
            if crossed_at is None and self.u8("demo_map") != m0:
                crossed_at = f
                if not hold:
                    self.nes.set_buttons(0, 0)
            if not rendering:
                saw_blank = True
            # FIRST VISIBLE means the first rendering frame AFTER the blank.
            # Requiring saw_blank matters: the frame on which `trans_check`
            # sets the destination map id is still showing the SOURCE map,
            # and treating that as "first visible" stops the trace before
            # the unblank -- which is exactly where the defect would be.
            if (rendering and saw_blank and crossed_at is not None
                    and first_visible is None):
                first_visible = f
            rows.append({
                "f": f, "rendering": rendering,
                "map": self.u8("demo_map"),
                "hw_live": len(lh), "sh_live": len(ls),
                "agree": hw[:256] == sh[:256],
                "oam_agree_live": lh == ls,
                "hw": describe(hw, lh), "sh": describe(sh, ls),
                "drawn": self.u8("ent_drawn"),
                "crossed": crossed_at is not None,
                "stale": rendering and saw_blank and hw[:256] != sh[:256],
            })
            self.nes.run_frames(1)
            if first_visible is not None and f >= first_visible + 11:
                break
        self.nes.set_buttons(0, 0)
        return rows, crossed_at, first_visible


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--style", type=int, default=None)
    ap.add_argument("--hold", action="store_true",
                    help="keep the direction held across the crossing")
    ap.add_argument("--population", type=int, default=1,
                    help="ent_state to select (1 = two NPCs)")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    maps, ts, walkable = WR.load()
    step_frames = WR.engine_const("MOVE_STEP_FRAMES")
    styles = [args.style] if args.style is not None else [0, 1]
    # DERIVED FROM THE AUTHORED MAPS, not a hand-copied table:
    # each map JSON carries its own id, so a new map or a
    # renumbering cannot leave this tool reporting the wrong
    # place. The Mesen harness still keeps its own literal
    # copy -- that is the same duplication class and worth
    # removing, but it is verified working and out of scope.
    id_to_name = {m['id']: n for n, m in maps.items()}

    print("WHAT THE PPU DISPLAYS, SAMPLED AT VISIBLE-RENDER START")
    print("hardware OAM (what the DMA delivered) vs the engine's shadow "
          "(what it composed).")
    print("A rendering frame where they disagree is a frame showing sprites "
          "the engine did not intend.\n")

    bad = 0
    for style in styles:
        for hold in ((False, True) if args.hold is None else (args.hold,)):
            p = Probe(pathlib.Path(args.rom), sym, step_frames)
            if not p.select_style(style):
                print(f"!! could not select style {style}", file=sys.stderr)
                return 1
            # BOUNDED BY MORE THAN THE NUMBER OF POPULATIONS. This loop
            # used to stop after five presses while the ROM has ten states,
            # so asking for state 8 or 9 silently ran state 5 -- and the
            # sweep reported "clean" for two populations it never selected.
            # Reaching state 9 from 0 needs nine presses.
            reached = False
            for _ in range(2 * maplib.bench_state_count() + 2):
                if p.u8("ent_state") == args.population:
                    reached = True
                    break
                p.nes.set_buttons(0, 0x20)      # SELECT
                p.nes.run_frames(6)
                p.nes.set_buttons(0, 0)
                p.nes.run_frames(6)
            if not reached:
                print(f"!! could not select ent_state {args.population} "
                      f"(stuck at {p.u8('ent_state')})", file=sys.stderr)
                return 1
            label = (f"style {style} ({'fade' if style else 'abrupt'}), "
                     f"{'held' if hold else 'released'} input, "
                     f"ent_state {p.u8('ent_state')}")
            print(f"  ---- {label} ----")
            # EVERY CONNECTION, BOTH DIRECTIONS, TWICE. §2 asks for the
            # overworld and village connections, both interiors, and repeated
            # reciprocal transitions.
            #
            # ROUTED FROM THE PLAYER'S LIVE POSITION, NOT FROM A PRECOMPUTED
            # CHAIN. The chained itinerary starts at the village spawn, so it
            # is correct for one lap and wrong for a second: after lap 1 the
            # player stands on the village ARRIVAL tile, the precomputed legs
            # walk into fences, no transition fires, and every leg of lap 2
            # reports "clean" because nothing happened. A second lap that
            # cannot fail is worse than no second lap, so each leg is routed
            # from wherever the player actually is when it begins.
            for lap in (1, 2):
                for src, dst in WR.ITINERARY:
                    here = p.u8("demo_map")
                    here_name = id_to_name.get(here)
                    conn = next((c for c in WR.connections(maps)
                                 if c["from"] == src and c["to"] == dst), None)
                    if conn is None:
                        print(f"    lap {lap} no connection {src} -> {dst}")
                        bad += 1
                        continue
                    if here_name != src:
                        print(f"    lap {lap} {src:>10} -> {dst:<10} "
                              f"NOT THERE: standing in {here_name}")
                        bad += 1
                        continue
                    legs = WR.route(maps[src], walkable,
                                    (p.u8("player_mt_x"), p.u8("player_mt_y")),
                                    conn["at"])
                    if not legs:
                        print(f"    lap {lap} {src:>10} -> {dst:<10} "
                              f"UNROUTABLE from "
                              f"({p.u8('player_mt_x')},"
                              f"{p.u8('player_mt_y')})")
                        bad += 1
                        continue
                    leg = {"from": src, "to": dst, "legs": legs}
                    ok = True
                    for i, (direction, n) in enumerate(legs):
                        last = i == len(legs) - 1
                        for s in range(n):
                            if last and s == n - 1:
                                break
                            if p.step(direction):
                                ok = False
                                break
                        if not ok:
                            break
                    if not ok:
                        print(f"    lap {lap} {src:>10} -> {dst:<10} "
                              f"ROUTE STALE, fired early")
                        bad += 1
                        continue
                    rows, crossed, first = p.watch(legs[-1][0], 90, hold)
                    staleframes = [r for r in rows if r["stale"]]
                    bad += len(staleframes)
                    mark = ("STALE x%d" % len(staleframes)) if staleframes \
                        else "clean"
                    print(f"    lap {lap} {src:>10} -> "
                          f"{dst:<10} map {here}->{p.u8('demo_map'):<2} "
                          f"first visible +{(first or 0) - (crossed or 0):>2} "
                          f"frames   {mark}")
                    for r in staleframes:
                        print(f"           frame {r['f']}: PPU shows "
                              f"{r['hw_live']} live {r['hw']}")
                        print(f"           frame {r['f']}: composed  "
                              f"{r['sh_live']} live {r['sh']}")
            print()

    print(f"TOTAL FRAMES DISPLAYING SPRITES THE ENGINE DID NOT COMPOSE: {bad}")
    return 0 if bad == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
