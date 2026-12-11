#!/usr/bin/env python3
"""Compare two ROMs' presented world, frame by frame, under identical input.

Assignment 008-A §7 asks for rendering equivalence between the baseline and
optimized builds, and says to compare deterministic streaming traces directly
where practical. It is practical, so this does it.

    python3 -I tools/compare_streams.py --a <baseline.nes> --b <optimized.nes>

WHAT IS COMPARED, per frame, after the NMI has delivered that frame's state:

  * both physical nametables, all 2 KiB -- every tile the PPU will fetch
  * both attribute tables -- every palette selection
  * the whole palette RAM -- the colours those selections resolve to
  * OAM after DMA -- every sprite
  * the committed camera (cam_shown_x, cam_shown_y)
  * the scroll shadows the NMI writes (scroll_x, scroll_y)
  * the streaming cursors (str_col, str_row) and counters (str_cols, str_rows)
  * the refusal counter (str_overflow) and the engine error counter
  * PPUCTRL and PPUMASK shadows -- the mask and the nametable select

WHAT IS NOT COMPARED, deliberately. Timing, the idle counter, scratch memory
and the internal temporaries. §7 says runtime timing and internal scratch may
legitimately differ; the presented world must not. So `str_tmp*`, `tmp*`,
`spare_lo/hi` and `idle_lo/hi` are excluded by construction -- they are not in
the signature.

SYNCHRONISATION. Both machines are stepped to the same point in their frame --
immediately after OAM DMA, inside the NMI -- before anything is read, because
that is the only instant at which RAM and the PPU describe the same frame. The
same rule the Python entity oracles follow, and for the same reason: three
earlier tests of mine compared state the engine was still writing.
"""
import argparse
import hashlib
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_SELECT, BUTTON_UP, NES)

REPO = HERE.parent

# Scalars that describe the presented world or the streaming state machine.
# Anything whose value may legitimately differ between the builds is absent.
SCALARS = [
    ("cam_shown_x", 2), ("cam_shown_y", 2),
    ("scroll_x", 1), ("scroll_y", 1),
    ("ppu_ctrl", 1), ("ppu_mask", 1),
    ("str_col", 2), ("str_row", 2),
    ("str_cols", 2), ("str_rows", 2),
    ("str_overflow", 1), ("demo_errors", 2),
    ("str_qpeak", 1),
    ("player_mt_x", 1), ("player_mt_y", 1),
    ("player_off_x", 1), ("player_off_y", 1),
    ("player_dir", 1), ("player_pose", 1),
    ("cam_tcol", 1), ("cam_trow", 1),
]

# RUNTIME TIMING, reported but NOT part of the equivalence signature.
# §7 says timing may legitimately differ and the presented world may not, and
# missed_count is timing: the whole purpose of the optimization is to miss
# fewer deadlines. At a population that overruns on one build and not the
# other, the two machines diverge in what they present BECAUSE one kept its
# deadline -- which is the optimization working, not a rendering defect.
# Keeping it in the signature made the 12-NPC comparison report NOT
# EQUIVALENT on the strength of A=15 against B=14, which is the wrong verdict
# for the right observation.
TIMING = [("missed_count", 2)]

# The route. Every condition §8 asks to be exercised, in one deterministic
# script so both machines see identical input on identical frames.
ROUTE = [
    (0, 20),                                  # settle
    (BUTTON_DOWN, 140), (BUTTON_UP, 140),     # northward and southward
    (BUTTON_RIGHT, 90), (BUTTON_DOWN, 90),    # horizontal -> vertical
    (BUTTON_LEFT, 90), (BUTTON_UP, 90),       # vertical -> horizontal
    (BUTTON_RIGHT, 20), (BUTTON_LEFT, 20),    # reversals
    (BUTTON_RIGHT, 20), (BUTTON_LEFT, 20),
    (BUTTON_DOWN, 20), (BUTTON_UP, 20),
    (BUTTON_UP, 200),                         # clamp at the northern edge
    (BUTTON_LEFT, 200),                       # clamp at the western edge
    (BUTTON_DOWN, 120), (BUTTON_RIGHT, 120),  # back out across both axes
]


class Machine:
    def __init__(self, rom, sym, label):
        self.sym = sym
        self.label = label
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)
        self.qflush = sym["queue_flush"]

    def u8(self, name, off=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + off]

    def scalar(self, name, width):
        base = self.sym[name] & 0x07FF
        if width == 1:
            return self.nes.ram[base]
        return self.nes.ram[base] | (self.nes.ram[base + 1] << 8)

    def press(self, mask, settle=90):
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def select_large_map(self):
        for _ in range(4):
            self.press(maplib.world_map_select_mask())   # B held + A
        return self.u8("demo_map") == 4

    def sync_to_dma(self, limit=200000):
        """Step to just after OAM DMA inside the NMI. -> True on success."""
        cpu = self.nes.cpu
        for _ in range(limit):
            self.nes.step_instruction()
            if cpu.pc == self.qflush:
                return True
        return False

    def signature(self):
        """-> (dict of scalars, hash of the presented graphics state)."""
        h = hashlib.sha256()
        # Both physical nametables and both attribute tables: $2000-$27FF.
        for addr in range(0x2000, 0x2800):
            h.update(bytes([self.nes.ppu.vram_read(addr)]))
        # Palette RAM.
        for addr in range(0x3F00, 0x3F20):
            h.update(bytes([self.nes.ppu.vram_read(addr)]))
        # OAM as delivered by the DMA.
        h.update(bytes(self.nes.ppu.oam[:256]))
        scalars = {n: self.scalar(n, w) for n, w in SCALARS}
        timing = {n: self.scalar(n, w) for n, w in TIMING}
        return scalars, h.hexdigest(), timing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="baseline ROM")
    ap.add_argument("--a-map", required=True)
    ap.add_argument("--a-dbg", required=True)
    ap.add_argument("--b", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--b-map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--b-dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--state", type=int, default=0,
                    help="entity population to run under")
    args = ap.parse_args()

    sa = maplib.symbols(pathlib.Path(args.a_map), pathlib.Path(args.a_dbg))
    sb = maplib.symbols(pathlib.Path(args.b_map), pathlib.Path(args.b_dbg))
    A = Machine(pathlib.Path(args.a), sa, "baseline")
    B = Machine(pathlib.Path(args.b), sb, "optimized")

    for m in (A, B):
        if not m.select_large_map():
            print(f"!! {m.label}: could not select the large map",
                  file=sys.stderr)
            return 1
        if args.state:
            # FAIL LOUDLY IF THE STATE IS UNREACHABLE. A population that does
            # not exist on one of the two builds cannot be compared, and
            # silently settling on a different one produces a confident
            # NOT EQUIVALENT that means nothing.
            #
            # That is exactly what happened on the first run of 008-B's
            # state 8: the 008-A baseline has eight populations, so sixteen
            # SELECT presses left it back at state 0 while the candidate sat
            # at state 8, and the tool reported all 1,420 frames differing.
            # The populations differed, not the rendering.
            reached = False
            for _ in range(24):
                if m.u8("ent_state") == args.state:
                    reached = True
                    break
                m.press(BUTTON_SELECT)
            if not reached:
                print(f"!! {m.label}: population state {args.state} is "
                      f"UNREACHABLE on this build (it settled at "
                      f"{m.u8('ent_state')}). Equivalence is not applicable "
                      f"to a population that exists on only one of the two "
                      f"builds -- compare a state both have.",
                      file=sys.stderr)
                return 3

    print(f"comparing presented world, frame by frame")
    print(f"  A = {args.a}")
    print(f"  B = {args.b}")
    print(f"  entity population state {args.state}")
    print(f"  route: {sum(n for _b, n in ROUTE)} frames, "
          f"{len(ROUTE)} input phases")

    frames = 0
    graphics_mismatch = 0
    scalar_mismatch = {}
    first_report = []

    for button, count in ROUTE:
        A.nes.set_buttons(0, button)
        B.nes.set_buttons(0, button)
        for _ in range(count):
            if not (A.sync_to_dma() and B.sync_to_dma()):
                print("!! lost synchronisation", file=sys.stderr)
                return 1
            frames += 1
            ka, ha, ta = A.signature()
            kb, hb, tb = B.signature()
            timing_a, timing_b = ta, tb
            if ha != hb:
                graphics_mismatch += 1
                if len(first_report) < 3:
                    first_report.append(
                        f"frame {frames}: presented graphics differ "
                        f"(A {ha[:16]}, B {hb[:16]})")
            for name, _w in SCALARS:
                if ka[name] != kb[name]:
                    scalar_mismatch[name] = scalar_mismatch.get(name, 0) + 1
                    if len(first_report) < 8:
                        first_report.append(
                            f"frame {frames}: {name} A={ka[name]} "
                            f"B={kb[name]}")
        A.nes.set_buttons(0, 0)
        B.nes.set_buttons(0, 0)

    print()
    print(f"frames compared                  {frames}")
    print(f"missed deadlines (timing, not presentation)"
          f"  A={timing_a['missed_count']}  B={timing_b['missed_count']}")
    print(f"frames with differing graphics    {graphics_mismatch}")
    print(f"scalars that ever differed        "
          f"{len(scalar_mismatch)}"
          + (f"  {scalar_mismatch}" if scalar_mismatch else ""))
    for line in first_report:
        print(f"  {line}")
    ok = graphics_mismatch == 0 and not scalar_mismatch
    print()
    print("RESULT: " + ("EQUIVALENT -- the presented world is identical on "
                        "every frame" if ok else "NOT EQUIVALENT"))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
