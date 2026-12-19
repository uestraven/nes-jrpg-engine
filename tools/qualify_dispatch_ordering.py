#!/usr/bin/env python3
"""Ordering and dual-latency qualification -- 022-B interim direction §1-§3.

THREE THINGS THE FIRST ROUND OF EVIDENCE GOT WRONG OR DID NOT COVER.

§3 -- TWO LATENCIES, AND THE FIRST TOOL MEASURED NEITHER CLEANLY.
`qualify_dispatch_input.py` reported "1-1 frames" for all three builds while
the playtest guide said Candidate A costs an extra frame. Both statements came
from the same tool and they cannot both be right. The cause: that tool checked
the cursor only AFTER advancing a frame, so a response that happened INSIDE
the press frame and one that happened on the next frame both read as 1. This
tool measures:

  internal latency  frames from the press until `bt_cmd` changes, counting a
                    change within the press frame itself as 0
  visible latency   frames from the press until the MENU REGION OF THE
                    NAMETABLE changes -- which is what a player sees, and is
                    necessarily later, because the cursor is a background
                    glyph published through the VRAM queue and drained by the
                    NEXT vertical blank

§2 -- ORDERING, NOT DISPLACEMENT. Candidate A's one-byte latch preserves which
buttons were pressed and NOT the order. `bt_input` tests UP, DOWN, LEFT/RIGHT,
A, SELECT, B, START in that fixed order within one pass, so two edges that
arrive MERGED are processed in `bt_input`'s order rather than the player's. A
cursor-displacement check cannot see that: pressing A then DOWN and DOWN then A
both move the cursor once.

  THE ORACLE IS THE BASELINE. For each ordered sequence this records the full
  resulting interaction state -- (bt_cmd, bt_sub, bt_target, bt_phase,
  bt_flags) -- on the accepted baseline, and requires each candidate to match
  it EXACTLY. That way the correct answer is not something this tool has to
  predict; divergence from the accepted build IS the defect.

  Each sequence is run on Candidate A at BOTH parities, because the latch only
  participates when the first press lands on a compute frame.

§1 -- CANDIDATE B's WINDOW. Measures the playback interval frame by frame and
separates the bank-5 resolution window from the presentation animation.

Production-authentic: unmodified ROMs, input only, no injected state.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib                                                   # noqa: E402
import qualify_dispatch_input as qdi                             # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,  # noqa
                        BUTTON_RIGHT, BUTTON_SELECT, BUTTON_UP)

REPO = HERE.parent

# The command menu, from world.inc: BT_UI_ROW = 22, one row inside the border,
# BT_CMD_COUNT = 6 rows, BT_MENU_COL = 1, BT_MENU_FIELD = 10 since F5-UI-001
# (cursor + six-character label + three-character resource cost).
MENU_ROW0, MENU_ROWS, MENU_COL, MENU_W = 23, 6, 1, 10
PHASE_MENU, PHASE_ANIM = 2, 5


class Probe(qdi.Probe):
    def menu_hash(self):
        """-> the bytes of the whole menu column in nametable 0.

        THE WHOLE COLUMN, not the cursor cell: a stale marker on another row
        is exactly the defect `EmulatedBattleCommandCursor` exists to catch,
        and a single-cell read would miss it.
        """
        out = []
        for r in range(MENU_ROWS):
            base = 0x2000 + (MENU_ROW0 + r) * 32 + MENU_COL
            for c in range(MENU_W):
                out.append(self.nes.ppu.vram_read(base + c))
        return bytes(out)

    def istate(self):
        """The full interaction state a sequence can affect."""
        return (self.u8("bt_cmd"), self.u8("bt_sub"), self.u8("bt_target"),
                self.u8("bt_phase"), self.u8("bt_flags") & 0x7F)

    def align_compute(self, limit=8):
        """Run frames until the NEXT dispatched frame is a COMPUTE frame.

        The dispatcher toggles bt_flags bit 7 at the top of each frame and
        computes when the toggled value is 1 -- so the next frame computes when
        the bit currently reads 0.
        """
        for _ in range(limit):
            if self.dispatch_bit() == 0:
                return True
            self.nes.run_frames(1)
        return self.dispatch_bit() == 0

    def align_present(self, limit=8):
        for _ in range(limit):
            if self.dispatch_bit() == 1:
                return True
            self.nes.run_frames(1)
        return self.dispatch_bit() == 1


def measure_latency(p, mask, bound=10):
    """-> (internal, visible) frames, or None for either if never observed."""
    c0, h0 = p.u8("bt_cmd"), p.menu_hash()
    internal = visible = None
    # the press frame itself is frame 0
    p.nes.set_buttons(0, mask)
    p.nes.run_frames(1)
    p.nes.set_buttons(0, 0)
    if p.u8("bt_cmd") != c0:
        internal = 0
    if p.menu_hash() != h0:
        visible = 0
    for i in range(1, bound + 1):
        p.nes.run_frames(1)
        if internal is None and p.u8("bt_cmd") != c0:
            internal = i
        if visible is None and p.menu_hash() != h0:
            visible = i
        if internal is not None and visible is not None:
            break
    return internal, visible


SEQUENCES = [
    ("direction then confirm", [BUTTON_DOWN, BUTTON_A]),
    ("confirm then cancel", [BUTTON_A, BUTTON_B]),
    ("opposing directions", [BUTTON_LEFT, BUTTON_RIGHT]),
    ("confirm then direction (spans the phase change)", [BUTTON_A, BUTTON_DOWN]),
    ("direction, confirm, direction", [BUTTON_DOWN, BUTTON_A, BUTTON_DOWN]),
]


def run_sequence(p, masks, settle=10):
    """Press each mask on CONSECUTIVE frames, then settle. -> final state."""
    for m in masks:
        p.nes.set_buttons(0, m)
        p.nes.run_frames(1)
        p.nes.set_buttons(0, 0)
    for _ in range(settle):
        p.nes.run_frames(1)
    return p.istate()


def playback_window(p):
    """-> (frames in ANIM, frames of that spent with the scene not presenting)

    The second figure is Candidate B's resolution window: frames inside
    playback on which the far call went to bank 5. It is derived from the
    probe's own frame counter, which only advances on a bank-5 frame.
    """
    # READ THE COUNTER BEFORE ENTERING PLAYBACK. Candidate B arms its
    # resolution window on the EDGE into ANIM and spends it immediately, so a
    # counter sampled after ANIM was DETECTED reads a delta of 0 and the
    # window looks as though it never ran -- measured, and the +4 frames of
    # playback duration were the only evidence it had.
    try:
        f0 = p.u16("cp_frames")
    except KeyError:
        f0 = None
    for _ in range(8):
        if p.phase() == PHASE_ANIM:
            break
        p.tap(BUTTON_A)
        p.nes.run_frames(5)
    if p.phase() != PHASE_ANIM:
        return None, None
    n = 0
    for _ in range(400):
        p.nes.run_frames(1)
        n += 1
        if p.phase() != PHASE_ANIM:
            break
    else:
        return None, None
    if f0 is None:
        return n, None
    return n, p.u16("cp_frames") - f0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roms", nargs="+", default=[
        "build/jrpg-engine-demo.nes",
        "build/jrpg-candidate-a.nes",
        "build/jrpg-candidate-b.nes"])
    a = ap.parse_args()
    sym = maplib.symbols(REPO / "build/jrpg-engine-demo.map",
                         REPO / "build/jrpg-engine-demo.dbg")
    # cp_frames exists only in the candidate builds' own maps; fall back
    # gracefully where the symbol is absent.
    cand_sym = {}
    for name in ("jrpg-candidate-a", "jrpg-candidate-b"):
        m = REPO / f"build/{name}.map"
        d = REPO / f"build/{name}.dbg"
        if m.exists() and d.exists():
            cand_sym[name] = maplib.symbols(m, d)

    print("DISPATCH ORDERING AND DUAL LATENCY -- 022-B interim §1-§3")
    print()

    # ---------------- §3: two latencies ----------------------------------
    print("§3  LATENCY, INTERNAL (bt_cmd) vs VISIBLE (the menu region of the")
    print("    nametable). A single-frame DOWN tap in the MENU phase.")
    print()
    print("  %-24s %-28s %10s %10s" % ("build", "press landed on", "internal", "visible"))
    print("  " + "-" * 76)
    lat = {}
    for rom in a.roms:
        label = pathlib.Path(rom).stem
        s = cand_sym.get(label, sym)
        for align, how in (("compute frame", "compute"), ("presentation frame", "present")):
            p = Probe(REPO / rom, s)
            if not p.reach_battle():
                print("  %-24s FAILED to reach the MENU" % label)
                continue
            ok = p.align_compute() if how == "compute" else p.align_present()
            if label != "jrpg-candidate-a":
                # The non-alternating builds hold bit 7 clear forever, so
                # there is ONE condition, not two: labelling it "compute" or
                # "presentation" would imply a distinction these builds do
                # not have.
                if how == "present":
                    continue
                align = "every frame (no alternation)"
            elif not ok:
                print("  %-24s %-28s %10s %10s"
                      % (label, align + " -- NOT REACHED", "-", "-"))
                continue
            i, v = measure_latency(p, BUTTON_DOWN)
            lat[(label, how)] = (i, v)
            print("  %-24s %-28s %10s %10s"
                  % (label, align,
                     "never" if i is None else i, "never" if v is None else v))
    print()

    # ---------------- §2: ordered interaction semantics ------------------
    print("§2  ORDERED INTERACTION SEMANTICS. Distinct eligible inputs on")
    print("    CONSECUTIVE frames. The oracle is the ACCEPTED BASELINE's")
    print("    resulting (bt_cmd, bt_sub, bt_target, bt_phase, bt_flags).")
    print()
    baseline = {}
    base_rom = a.roms[0]
    for name, masks in SEQUENCES:
        p = Probe(REPO / base_rom, sym)
        if not p.reach_battle():
            continue
        baseline[name] = run_sequence(p, masks)
    print("  baseline final states:")
    for name in baseline:
        print("    %-50s %s" % (name, baseline[name]))
    print()
    print("  %-50s %-14s %-24s %s"
          % ("sequence", "build", "first press on", "matches baseline"))
    print("  " + "-" * 104)
    mismatches = 0
    for name, masks in SEQUENCES:
        if name not in baseline:
            continue
        for rom in a.roms[1:]:
            label = pathlib.Path(rom).stem
            s = cand_sym.get(label, sym)
            aligns = [("compute", "compute frame"), ("present", "presentation frame")] \
                if label == "jrpg-candidate-a" else [(None, "n/a -- no alternation")]
            for how, shown in aligns:
                p = Probe(REPO / rom, s)
                if not p.reach_battle():
                    continue
                if how == "compute":
                    p.align_compute()
                elif how == "present":
                    p.align_present()
                got = run_sequence(p, masks)
                same = (got == baseline[name])
                if not same:
                    mismatches += 1
                print("  %-50s %-14s %-24s %s"
                      % (name[:50], label.replace("jrpg-candidate-", "cand "),
                         shown, "yes" if same
                         else f"NO  got {got} want {baseline[name]}"))
    print()
    print("  ordering mismatches against the baseline: %d" % mismatches)
    print()

    # ---------------- §1: Candidate B's playback window ------------------
    print("§1  PLAYBACK DURATION. Frames spent in the ANIM phase, and how")
    print("    many of them the far call went to bank 5 (the resolution")
    print("    window) rather than to the presentation.")
    print()
    print("  %-24s %12s %18s %22s"
          % ("build", "ANIM frames", "bank-5 frames", "presentation frames"))
    print("  " + "-" * 80)
    rows = {}
    for rom in a.roms:
        label = pathlib.Path(rom).stem
        s = cand_sym.get(label, sym)
        p = Probe(REPO / rom, s)
        if not p.reach_battle():
            continue
        n, b5 = playback_window(p)
        rows[label] = (n, b5)
        print("  %-24s %12s %18s %22s"
              % (label, n if n is not None else "never left",
                 "-" if b5 is None else b5,
                 "-" if (n is None or b5 is None) else n - b5))
    base = rows.get("jrpg-engine-demo", (None, None))[0]
    print()
    if base:
        for label in ("jrpg-candidate-a", "jrpg-candidate-b"):
            n = rows.get(label, (None, None))[0]
            if n is not None:
                print("  %s adds %+d frames of playback against the baseline's %d"
                      % (label, n - base, base))
    print()
    # ---- THE CADENCE ASSERTION, and control 9 is why it exists ----------
    # Without this the playback figures were PRINTED and nothing was
    # asserted, so `break_animation_cadence.py` would have proved nothing:
    # the tool would have reported a changed duration and exited 0.
    #
    # Candidate B must preserve the APPROVED animation duration exactly: its
    # presentation frames must equal the baseline's ANIM frames, with the
    # resolution window accounted for separately. Candidate A's figures are
    # reported and deliberately NOT asserted -- A's doubling is a measured
    # property of the candidate under evaluation, not a regression in a build
    # that is supposed to pass, and conflating the two would make the control
    # fire on an unpatched tree.
    cadence_bad = 0
    bn = rows.get("jrpg-engine-demo", (None, None))[0]
    cb = rows.get("jrpg-candidate-b", (None, None))
    # A PLAYBACK THAT NEVER COMPLETES IS A FAILURE, NOT A PRINTED NOTE. Two
    # negative controls -- dispatch_every_frame and animation_cadence -- made
    # playback hang, this tool printed "never left" and EXITED 0, and both
    # controls were reported NOT PROVEN. The hang was the defect and the
    # oracle was watching it happen.
    for label, (n, _b5) in rows.items():
        if label == "jrpg-engine-demo":
            continue
        if n is None:
            cadence_bad += 1
            print("  CADENCE FAIL: %s never left the playback phase -- the" % label)
            print("    animation does not complete at all.")
    if bn is not None and cb[0] is not None and cb[1] is not None:
        pres = cb[0] - cb[1]
        if pres != bn:
            cadence_bad += 1
            print("  CADENCE FAIL: Candidate B shows %d presentation frames of"
                  % pres)
            print("    playback against the baseline's %d -- the approved" % bn)
            print("    animation duration is not preserved.")
        else:
            print("  CADENCE OK: Candidate B's %d presentation frames equal the"
                  % pres)
            print("    baseline's %d; the %d extra frames are the bounded"
                  % (bn, cb[1]))
            print("    resolution window and nothing else.")
    print()
    print("  RESOLUTION LATENCY and PRESENTATION ANIMATION DURATION ARE")
    print("  DIFFERENT THINGS. The bank-5 column is a QUALIFICATION workload")
    print("  standing in for an action's resolution; the presentation column")
    print("  is the approved animation. Four frames is the probe's window and")
    print("  is NOT a combat execution requirement.")
    return 1 if (mismatches or cadence_bad) else 0


if __name__ == "__main__":
    sys.exit(main())
