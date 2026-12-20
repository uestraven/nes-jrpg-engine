#!/usr/bin/env python3
"""025-G item 3: does the menu column refuse anything that shares its frame?

    python3 -I tools/measure_menu_contention.py [--frames N]

**THE COLUMN COSTS EXACTLY THE WHOLE BUDGET**, `6 * (10 + Q_CMD_HEADER) = 84`
of `Q_BUDGET_WORLD`, and `stream_queue_bytes` refuses a command WHOLE rather
than truncating it. So the question this answers is not "does it fit" --
arithmetic settles that -- but whether anything ELSE is in flight on a frame
the column is written, because a second producer there would have its command
refused and its text would simply not appear.

Two things are measured and neither substitutes for the other:

  1. **Refusals.** `wtext_refused` counts queue pressure and `wtext_bad` a
     caller bug. Both must stay at zero across the whole exercise. This is
     the DIRECT observation: the engine counts its own refusals, and that
     counter is the oracle rather than an inference from byte totals.

  2. **The per-frame peak, sampled at NMI ENTRY.** `ppubuf_len` at a frame
     boundary is ALWAYS zero, because the flush has happened -- the trap this
     project has recorded for measurement tools and found twice in the test
     suite. Sampling at the instruction the NMI vector points at is what
     makes the number mean anything. A peak above 84 would be impossible
     (the queue refuses first); a peak of exactly 84 on menu frames and
     strictly less elsewhere is the shape that says one producer owns the
     frame.

The exercise drives the real interface: the command cursor up and down, into
and out of the ability list, through target selection, and across actions that
publish an outcome message and refresh the status panel -- which are the other
queued producers a battle has.

AUTHENTIC for the navigation; the only injection is the formation selector,
which is an ordinary gameplay gesture.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))

import support                                           # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_UP  # noqa: E402

Q_BUDGET_WORLD = 84
BT_PHASE_MENU, BT_PHASE_SUBMENU, BT_PHASE_TARGET = 2, 3, 4


class Peak:
    """Samples `ppubuf_len` at NMI entry, bracketed by the stack pointer.

    The same bracketing `measure_queue_distribution.py` and
    `measure_water_vblank.py` use, so all three agree about what "the
    preceding vertical blank" means.
    """

    def __init__(self, s, nmi_entry):
        self.s, self.nes, self.nmi_entry = s, s.nes, nmi_entry
        self.depth = None
        self.by_phase = {}
        self.frames = 0

    def step(self):
        if self.nes.cpu.pc == self.nmi_entry and self.depth is None:
            self.depth = self.nes.cpu.sp
            asked = self.s.u8("ppubuf_len")
            ph = self.s.u8("bt_phase")
            e = self.by_phase.setdefault(ph, {"n": 0, "peak": 0, "at84": 0})
            e["n"] += 1
            e["peak"] = max(e["peak"], asked)
            if asked == Q_BUDGET_WORLD:
                e["at84"] += 1
            self.frames += 1
        self.nes.step_instruction()
        if self.depth is not None and self.nes.cpu.sp > self.depth:
            self.depth = None

    def run(self, frames):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()

    def press(self, mask, hold=4, gap=4):
        """A tap, sampled -- `Session.press` would run frames past the hook."""
        self.nes.set_buttons(0, mask)
        self.run(hold)
        self.nes.set_buttons(0, 0)
        self.run(gap)


def main(argv):
    ap = argparse.ArgumentParser()
    # **240 FRAMES, NOT 900, AND THE REASON IS THE SAMPLER.** The NMI-entry
    # hook steps one instruction at a time from Python, so a frame costs
    # about 30,000 interpreted steps: 900 frames did not finish in twenty
    # minutes. One pass of the exercise below -- the command cursor both
    # ways, in and out of the ability list, target selection, an action and
    # its outcome message and panel refresh -- reaches every queued producer
    # a battle has, and that is what the item asks about rather than
    # endurance.
    ap.add_argument("--frames", type=int, default=240)
    args = ap.parse_args(argv[1:])

    s = support.BattleSession()
    s.enter_battle()
    s.wait_for_a_turn()

    # **THE VECTOR IS AT THE END OF THE PRG, NOT THE END OF THE FILE.** A
    # `.nes` image carries a 16-byte header and the CHR after the PRG, so
    # reading its last six bytes gives CHR pixels: the hook then matched no
    # instruction and the tool sampled ZERO frames while reporting the
    # refusal counters perfectly -- half a measurement that looks whole.
    # `measure_queue_distribution.py` reads the `.prg`, and so does this.
    img = pathlib.Path(support.BUILD / "jrpg-engine-demo.prg").read_bytes()
    nmi_entry = img[-6] | (img[-5] << 8)

    p = Peak(s, nmi_entry)
    refused0, bad0 = s.u8("wtext_refused"), s.u8("wtext_bad")

    # ---- the exercise -------------------------------------------------
    # **THE TWO MEASUREMENTS HAVE VERY DIFFERENT COSTS, SO THEY ARE SPLIT.**
    # The refusal counters are RAM the engine maintains itself, so they need
    # no instruction stepping at all and the exercise can run long. The
    # per-frame peak needs the NMI-entry hook, which steps one instruction at
    # a time from Python at roughly 30,000 steps a frame -- so it runs over a
    # short window that still contains a full navigation cycle. Neither
    # substitutes for the other: the counters say whether anything WAS
    # refused, and the peak says how close the frame came.
    def exercise(tick, long_wait):
        for _ in range(3):                   # the command cursor, both ways
            tick(BUTTON_DOWN)
        for _ in range(2):
            tick(BUTTON_UP)
        tick(BUTTON_DOWN)                    # MAGIC
        tick(BUTTON_A)                       # into the ability list
        for _ in range(3):                   # the ability cursor
            tick(BUTTON_DOWN)
        tick(BUTTON_B)                       # back out: the column redraws
        tick(BUTTON_A)                       # ATTACK -> target selection
        tick(BUTTON_A)                       # confirm: playback and outcome
        long_wait()                          # the message and the panel

    def fast(mask):
        s.nes.set_buttons(0, mask)
        s.nes.run_frames(4)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(4)

    rounds = 0
    before = s.nes.frame
    while s.nes.frame - before < args.frames * 4:
        exercise(fast, lambda: s.nes.run_frames(120))
        rounds += 1
        if s.u8("bt_phase") == 0:            # the battle ended somehow
            break
    fast_frames = s.nes.frame - before

    # One instrumented cycle, for the peak.
    exercise(p.press, lambda: p.run(120))
    budget = args.frames

    refused = s.u8("wtext_refused") - refused0
    bad = s.u8("wtext_bad") - bad0

    names = {BT_PHASE_MENU: "MENU", BT_PHASE_SUBMENU: "SUBMENU",
             BT_PHASE_TARGET: "TARGET", 5: "ANIM", 6: "EXIT", 1: "ENTER",
             0: "OFF"}
    print()
    print(f"exercise rounds (uninstrumented) {rounds} over "
          f"{fast_frames} frames")
    print(f"frames sampled at NMI entry   {p.frames}")
    print(f"wtext_refused (queue pressure) {refused0} -> "
          f"{s.u8('wtext_refused')}   delta {refused}")
    print(f"wtext_bad (a caller bug)       {bad0} -> "
          f"{s.u8('wtext_bad')}   delta {bad}")
    print()
    print("  phase      frames   peak asked   frames at exactly 84")
    for ph in sorted(p.by_phase):
        e = p.by_phase[ph]
        print(f"  {names.get(ph, ph):9} {e['n']:7d} {e['peak']:12d} "
              f"{e['at84']:22d}")
    print()

    over = [ph for ph, e in p.by_phase.items() if e["peak"] > Q_BUDGET_WORLD]
    ok = (refused == 0 and bad == 0 and not over
          and p.frames >= 60 and rounds >= 1)
    if over:
        print(f"  a frame asked for more than the budget in phase(s) {over}, "
              f"which `stream_queue_bytes` cannot grant")
    if p.frames < 60 or rounds < 1:
        print("  the exercise did not run -- fewer than half the requested "
              "frames were sampled, so this measurement verified NOTHING")
    print(f"VERDICT: {'PASS -- no queued text command was refused while the menu column was written' if ok else 'FAIL -- see above'}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
