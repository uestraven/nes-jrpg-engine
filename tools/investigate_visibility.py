#!/usr/bin/env python3
"""021-C.1: the `world-visibility` exception, at cycle resolution.

    python3 -I tools/investigate_visibility.py

ASSIGNMENT 021-C.1 §3. The inherited `world-visibility` Mesen item fails on the
M2-E candidate and passes on the accepted baseline. Its failing check counts
sampled frames on which the `ppu_mask` SHADOW read "rendering on" while the
video frame was flat, and bounds that at one -- on the stated reasoning that
"more than one would mean the register really lagged a whole frame".

THIS TOOL MEASURES WHAT THAT REASONING ASSUMES. For each diagnostic selector
pass it records, at CPU-cycle resolution:

  * every write to the `ppu_mask` SHADOW byte in RAM
  * every write to the PPUMASK REGISTER at $2001
  * the frame index and the cycle within the frame of each
  * whether each landed inside vertical blank
  * the SHADOW-TO-REGISTER DELAY, in CPU cycles
  * `load_scene` entry and return
  * the first frame on which the register has rendering enabled for the whole
    frame -- the first frame that could render the destination

It is an OBSERVATION tool: it writes no emulated memory, injects no state and
loads no save state. The selector gesture is driven through the controller.

WHAT IT CANNOT DO, STATED PLAINLY. The verification emulator models PPU memory
and timing, NOT video. It cannot say whether a frame "looked flat"; that is
Mesen's business and `qualify_world_visibility.lua` is where it is observed.
What this tool settles is the CPU-side chronology the oracle's reasoning rests
on -- and in particular whether the shadow-to-register window is sub-frame, as
the oracle's own header asserts, or spans a frame boundary, as its failing
check infers.

Run with `--rom/--map/--dbg` to point at another build; the comparison in
021-C.1 §2 is this candidate against `fad70a8`.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402
from nesemu.nes import VBLANK_START_CYCLE, VBLANK_END_CYCLE  # noqa: E402

PASSES = 3
#: PPUMASK background + sprite enables, the bits the oracle tests.
RENDER_BITS = 0x18


def in_vblank(fc):
    return VBLANK_START_CYCLE <= fc < VBLANK_END_CYCLE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom")
    ap.add_argument("--map")
    ap.add_argument("--dbg")
    ap.add_argument("--label", default="candidate")
    a = ap.parse_args()

    if a.rom:
        class S(support.WorldSession):
            ARTIFACTS = staticmethod(lambda: (a.rom, a.map, a.dbg))
            REQUIRE = staticmethod(lambda: None)
        cls = S
    else:
        cls = support.WorldSession

    s = cls()
    nes, cpu, sym = s.nes, s.nes.cpu, s.sym
    shadow_addr = sym["ppu_mask"]
    load_scene = sym["load_scene"]

    events = []
    raw_w = nes.cpu_write

    def hooked(addr, value):
        if addr == shadow_addr:
            events.append(("shadow", value, nes.frame, nes.frame_cycle,
                           cpu.pc))
        elif addr == 0x2001:
            events.append(("register", value, nes.frame, nes.frame_cycle,
                           cpu.pc))
        return raw_w(addr, value)

    nes.cpu_write = hooked

    import bisect
    items = sorted((v, k) for k, v in sym.items() if 0x8000 <= v <= 0xFFFF)
    addrs = [x for x, _ in items]
    names = [n for _, n in items]

    def who(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        return names[i] if i >= 0 else f"${pc:04X}"

    print(f"=== {a.label}")
    print(f"ppu_mask shadow at ${shadow_addr:04X}; PPUMASK register $2001")
    print(f"vblank is frame cycles {VBLANK_START_CYCLE}-{VBLANK_END_CYCLE - 1} "
          f"of ~29781\n")

    try:
        nes.run_frames(80)                     # the boot scene settles
        for p in range(1, PASSES + 1):
            events.clear()
            start_frame = nes.frame
            # THE GESTURE ONLY, like `H.selectMapPress`. The helper that waits
            # for readiness would consume most of the blank interval.
            nes.set_buttons(0, s.MAP_SELECT)
            for _ in range(60):
                nes.run_frames(1)
                if s.u8("pad1") != 0:
                    break
            gesture_frame = nes.frame
            nes.set_buttons(0, 0)

            # Step until load_scene has entered AND returned, then a little
            # further so the first rendered frames are covered.
            entered = returned = None
            depth_sp = None
            for _ in range(3_000_000):
                if cpu.pc == load_scene and entered is None:
                    entered = (nes.frame, nes.frame_cycle)
                    depth_sp = cpu.sp
                elif (entered is not None and returned is None
                      and depth_sp is not None and cpu.sp > depth_sp):
                    returned = (nes.frame, nes.frame_cycle)
                nes.step_instruction()
                if returned is not None and nes.frame > returned[0] + 3:
                    break

            print(f"--- pass {p}")
            print(f"  gesture observed on frame {gesture_frame} "
                  f"(sampling began frame {start_frame})")
            if entered:
                print(f"  load_scene ENTERED  frame {entered[0]} cycle "
                      f"{entered[1]:5d}  vblank={in_vblank(entered[1])}")
            if returned:
                print(f"  load_scene RETURNED frame {returned[0]} cycle "
                      f"{returned[1]:5d}  vblank={in_vblank(returned[1])}")
                if entered:
                    print(f"  load_scene spanned {returned[0] - entered[0]} "
                          f"frame boundaries")

            print(f"  {len(events)} PPUMASK-related writes:")
            for kind, value, fr, fc, pc in events:
                print(f"    {kind:8s} ${value:02X} frame {fr} cycle {fc:5d} "
                      f"vblank={str(in_vblank(fc)):5s} by {who(pc)}")

            # THE DELAY THE ORACLE'S REASONING TURNS ON: from the shadow write
            # that first enables rendering to the register write that does.
            # THE REGISTER WRITE MUST BE THE ONE AFTER THE SHADOW, and the
            # first version took the first in the list -- which is the
            # exploration frame's own `skip_oam` publication from BEFORE the
            # load, giving a nonsensical negative delay of -25 frames.
            sh = None
            sh_i = None
            for i, (kind, v, fr, fc, _) in enumerate(events):
                if kind == "shadow" and (v & RENDER_BITS) == RENDER_BITS:
                    sh, sh_i = (fr, fc), i
                    break
            rg = None
            if sh_i is not None:
                for kind, v, fr, fc, _ in events[sh_i + 1:]:
                    if kind == "register" and (v & RENDER_BITS) == RENDER_BITS:
                        rg = (fr, fc)
                        break
            if sh and rg:
                flen = 29781
                delay = (rg[0] - sh[0]) * flen + (rg[1] - sh[1])
                print(f"  SHADOW enables rendering: frame {sh[0]} cycle "
                      f"{sh[1]}")
                print(f"  REGISTER enables rendering: frame {rg[0]} cycle "
                      f"{rg[1]}")
                print(f"  **SHADOW-TO-REGISTER DELAY = {delay} CPU cycles"
                      f"**  ({delay / flen:.4f} frames)")
                print(f"  crosses a frame boundary: {rg[0] != sh[0]}")
                print(f"  first frame the register could render whole: "
                      f"{rg[0] + 1}")
                # WHERE IN THE FRAME THE REGISTER WRITE LANDS IS THE WHOLE
                # QUESTION. A write inside vblank leaves that frame's visible
                # region entirely unrendered, so the frame is blank and the
                # NEXT one is the first that can show the destination.
                off = rg[1] - VBLANK_START_CYCLE
                print(f"  register write is {off:+d} cycles relative to "
                      f"vblank start ({VBLANK_START_CYCLE}); "
                      f"{'INSIDE vblank -> that frame renders blank'
                         if off >= 0 else
                         'in the VISIBLE region -> that frame renders partly'}")
            else:
                print("  no rendering-enable pair observed in this pass")
            print()
    finally:
        nes.cpu_write = raw_w
    return 0


if __name__ == "__main__":
    sys.exit(main())
