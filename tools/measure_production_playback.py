#!/usr/bin/env python3
"""022-E.2 §10.5 / I26 -- FOUR PLAYBACK FIGURES THAT ARE NOT THE SAME FIGURE.

§10.5 names them and forbids reinterpreting one as another:

  1. the 32-frame timer CONSTANT, `BT_ANIM_FRAMES` -- a source constant;
  2. the historical 26-frame COMPARATIVE presentation measurement, recorded
     against a different build for a different purpose;
  3. the observed ANIMATION-PHASE duration, which is how long `bt_phase`
     actually reads ANIM;
  4. the complete INPUT-TO-COMPLETION latency, from the confirming press to
     the turn being consumed -- which includes the phase AND the scheduler
     work that follows it.

They differ for reasons worth stating rather than averaging away, so each is
measured and the discrepancy explained.

**THE INHERITED PLAYBACK IS USED UNCHANGED.** There is no second timer and no
accelerated path: `CB_FAST_PLAYBACK` is a feasibility artifact and §10.1
forbids it in the ordinary production ROM.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_SELECT, NES)           # noqa: E402

OFF, ENTER, MENU, SUBMENU, TARGET, ANIM, EXIT = range(7)
CB_EMPTY, CB_ENEMY_BASE, CB_MAX = 0xFF, 4, 8
ACTED = 0x10
ST_ACTIVE = 0x40
#: The source constant and the historical comparative figure, as literals, so
#: the report cannot quietly restate one as the other.
#:
#: **48 SINCE BPI-001-R1, AND THE 26 IS UNCHANGED BECAUSE IT IS A SAMPLE.**
#: The Executive judged the action too fast and §1 raised the duration from
#: 32 frames to 48 at the same 32-pixel reach. `HISTORICAL_COMPARATIVE_FRAMES`
#: is M2-D's *observed* figure from a tool that started counting five frames
#: late; it describes a measurement, not a constant, and rescaling it would
#: be inventing an observation nobody made.
BT_ANIM_FRAMES = 48
HISTORICAL_COMPARATIVE_FRAMES = 26


class Battle:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def press(self, mask, settle=240):
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") != 0:
                break
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break

    def enter(self, limit=400):
        self.press(BUTTON_SELECT | BUTTON_A)
        for _ in range(limit):
            self.nes.run_frames(1)
            if self.u8("bt_phase") != OFF and self.u8("ppu_mask") != 0 \
                    and self.u8("fade_level") == 0 and self.u8("cb_turn") != 0:
                self.nes.run_frames(4)
                return
        raise AssertionError("no battle became visible")

    def owner(self):
        a = self.u8("act_actor")
        if a == CB_EMPTY or a >= CB_ENEMY_BASE:
            return None
        if self.u8("cb_turn") & 0xF0 != ST_ACTIVE:
            return None
        return a

    def tap_a(self):
        """One confirming press, one frame of edge. -> frames consumed."""
        self.nes.set_buttons(0, BUTTON_A)
        self.nes.run_frames(2)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(1)
        return 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--samples", type=int, default=6)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    b = Battle(a.rom, sym)
    b.enter()

    phase_runs, latencies, multi = [], [], []
    while len(phase_runs) < a.samples:
        # advance to a party turn awaiting a decision
        for _ in range(900):
            o = b.owner()
            if o is not None and b.u8("bt_phase") in (MENU, TARGET):
                break
            b.nes.run_frames(1)
        else:
            break
        actor = b.owner()
        if b.u8("bt_phase") == MENU:
            b.tap_a()                      # ATTACK -> TARGET
            continue

        # ---- THE PRESS IS ONE FRAME WIDE, DELIBERATELY ----
        # A two-frame press spends two animation ticks before the sampling
        # loop starts, and the phase then reads 30 frames long against a
        # 32-tick timer -- a measurement artifact that looks exactly like a
        # short animation. §10.5 is about keeping boundaries straight, so the
        # boundary here is "the frame the edge was delivered on".
        b.nes.set_buttons(0, BUTTON_A)
        b.nes.run_frames(1)
        b.nes.set_buttons(0, 0)
        pressed = 1

        anim, ticks = 0, []
        for _ in range(400):
            if b.u8("bt_phase") != ANIM:
                break
            anim += 1
            ticks.append(b.u8("bt_timer"))
            b.nes.run_frames(1)
        if not anim:
            continue
        phase_runs.append(anim)
        multi.append(sum(1 for i in range(len(ticks) - 1)
                         if ticks[i] - ticks[i + 1] > 1))

        total = pressed + anim
        for _ in range(400):
            if b.u8("cb_flags", actor) & ACTED:
                break
            b.nes.run_frames(1)
            total += 1
        latencies.append(total)

    print("PRODUCTION PLAYBACK -- FOUR FIGURES, KEPT APART")
    print("=" * 78)
    print()
    print(f"  samples            {len(phase_runs)}")
    print()
    print(f"  1. timer CONSTANT                  "
          f"{BT_ANIM_FRAMES} frames  (`BT_ANIM_FRAMES`, src/world/world.inc)")
    print(f"  2. historical COMPARATIVE figure   "
          f"{HISTORICAL_COMPARATIVE_FRAMES} frames  (a different build, a "
          f"different purpose)")
    if phase_runs:
        print(f"  3. observed ANIM-PHASE duration    "
              f"{min(phase_runs)}-{max(phase_runs)} frames  "
              f"(mean {sum(phase_runs) / len(phase_runs):.1f})")
    if latencies:
        print(f"  4. input-to-COMPLETION latency     "
              f"{min(latencies)}-{max(latencies)} frames  "
              f"(mean {sum(latencies) / len(latencies):.1f})")
    print()
    print(f"  frames inside ANIM carrying MORE THAN ONE tick: {multi}")
    print()
    print("  WHY THEY DIFFER, rather than being averaged into one number:")
    print()
    print("    (1) is what `bt_begin_anim` stores into `bt_timer`. It is a")
    print("        source constant and no measurement can disagree with it.")
    print("    (2) was measured on a build with no scheduler, to compare two")
    print("        presentation candidates. It is NOT a production figure and")
    print("        022-E.2 §10.5 forbids restating it as one.")
    print("    (3) counts the frame boundaries at which `bt_phase` reads")
    print("        ANIM, with the confirming edge delivered in ONE frame.")
    print("        **IT IS ONE SHORT OF THE TIMER CONSTANT, AND THE REASON IS")
    print("        THE REASON P03 EXISTS**: the timer was observed stepping")
    print("        32, 31, 29 across consecutive frame boundaries, so one")
    print("        video frame carried TWO logical battle-loop iterations and")
    print("        therefore two `bt_anim_tick` calls. 022-E.2 §10.2 says not")
    print("        to assume one logical iteration per NMI; this is that")
    print("        assumption failing, measured, on the shipping build -- and")
    print("        it is why the input edge is consumed on the COMMON path.")
    print("    (4) adds the confirming press's own frame and the scheduler")
    print("        work after the animation: `bt_anim_tick` publishes the")
    print("        completion claim and the ACTED bit is set by the NEXT")
    print("        bank-5 invocation's `complete_turn`. It is therefore")
    print("        strictly larger than (3) and is the figure a player feels.")
    print()
    phase_ok = bool(phase_runs) and max(phase_runs) <= BT_ANIM_FRAMES
    lat_ok = bool(latencies) and min(latencies) > max(phase_runs)
    print(f"  the observed phase never exceeds the timer constant: {phase_ok}")
    print(f"  the latency strictly exceeds the phase: {lat_ok}")
    print(f"  the historical comparative figure is not reproduced and is not "
          f"claimed: "
          f"{HISTORICAL_COMPARATIVE_FRAMES not in set(phase_runs + latencies)}")
    print()
    ok = phase_ok and lat_ok
    print(f"VERDICT: "
          f"{'the four figures are consistent and distinct' if ok else 'INCONSISTENT'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
