#!/usr/bin/env python3
"""022-E.1 corrective supplement §3, §4 (F18, F27) -- diagnostic transitions,
phase authority and phase-sensitive far-call assertions.

Driven through the ACTUAL inherited selectors: SELECT cycles the environment,
B held + SELECT replaces the formation, START exits. Nothing is injected.
"""
import argparse
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_START, BUTTON_DOWN, NES)

OFF, ENTER, MENU, SUBMENU, TARGET, ANIM, EXIT = range(7)
PHASE = {OFF: "OFF", ENTER: "ENTER", MENU: "MENU", SUBMENU: "SUBMENU",
         TARGET: "TARGET", ANIM: "ANIM", EXIT: "EXIT"}
PTY_MAX, CB_MAX, CB_EMPTY, ACTED = 4, 8, 0xFF, 0x10
BT_F_REDRAW, BT_F_NEWFORM = 0x08, 0x80


class B:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, n, o=0):
        return self.nes.cpu_read(self.sym[n] + o)

    def phase(self):
        return self.u8("bt_phase")

    def snap(self):
        return dict(turn=self.u8("cb_turn"), actor=self.u8("act_actor"),
                    subject=self.u8("anm_subject"),
                    order=[self.u8("cb_order", i) for i in range(CB_MAX)],
                    init=[self.u8("cb_init", i) for i in range(CB_MAX)],
                    tie=[self.u8("cb_tie", i) for i in range(CB_MAX)],
                    acted=[self.u8("cb_flags", i) & ACTED
                           for i in range(CB_MAX)],
                    rnd=self.u8("cb_round"))

    def tap(self, mask, hold=1, gap=1):
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(hold)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(gap)

    def settle_press(self, mask, s=200):
        self.nes.set_buttons(0, mask)
        for _ in range(s):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(s):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def enter_battle(self, s=900):
        self.settle_press(BUTTON_SELECT | BUTTON_A)
        for _ in range(s):
            self.nes.run_frames(1)
            # **`fade_level == 0` IS TRUE DURING `battle_fade_in`, BEFORE THE
            # BATTLE LOOP BEGINS.** A press delivered then is never seen:
            # `bt_input` is not being called yet. Measured -- a START tap at
            # this point does nothing, and the same tap five frames later
            # exits the battle. The readiness signal is that the scheduler
            # has ADVANCED, which only happens from inside the loop's own
            # far call, so it proves the loop is running.
            if (self.u8("fade_level") == 0 and self.phase() != OFF
                    and self.u8("cb_turn") != 0x00):
                return True
        return False

    def to_menu(self, limit=1500):
        for _ in range(limit):
            if self.phase() == MENU:
                return True
            if self.u8("cb_turn") >= 0x40 and self.u8("act_actor") < PTY_MAX \
                    and self.phase() in (SUBMENU, TARGET):
                self.tap(BUTTON_B)
                continue
            self.nes.run_frames(1)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    problems, checks = [], []

    def check(n, title, ok, detail):
        checks.append((n, title, ok))
        print(f"  D{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"D{n:02d} {title}: {detail}")

    print("M2-F.2 §3 / §4 -- DIAGNOSTIC TRANSITIONS AND PHASE AUTHORITY")
    print("=" * 78)
    print()

    # ---- D01 formation replacement invalidates ----
    b = B(a.rom, sym)
    assert b.enter_battle(), "battle did not start"
    assert b.to_menu(), "menu not reached"
    # let a turn or two be consumed so there IS obsolete state
    for _ in range(80):
        if b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX \
                and b.phase() in (MENU, SUBMENU, TARGET):
            b.tap(BUTTON_A)
            continue
        b.nes.run_frames(1)
        if any(b.u8("cb_flags", i) & ACTED for i in range(CB_MAX)):
            break
    before = b.snap()
    had_acted = sum(1 for v in before["acted"] if v)
    assert b.to_menu(), "menu not reached before the replacement"
    b.settle_press(BUTTON_B | BUTTON_SELECT)        # formation replacement
    for _ in range(600):
        b.nes.run_frames(1)
        if b.u8("fade_level") == 0 and b.phase() == MENU:
            break
    after = b.snap()
    fresh = (sum(1 for v in after["acted"] if v) == 0
             or after["rnd"] != before["rnd"])
    check(1, "formation replacement invalidates obsolete state",
          had_acted > 0 and fresh,
          f"before the replacement {had_acted} combatants had ACTED and the "
          f"round was {before['rnd']}; afterwards ACTED count is "
          f"{sum(1 for v in after['acted'] if v)} and the round is "
          f"{after['rnd']}. `cb_recompose` runs AHEAD of `cb_initialize` in "
          f"`cb_entry` because the initializer CONSUMES `BT_F_NEWFORM` -- "
          f"reading it afterwards would see it cleared and treat every "
          f"replacement as an environment change")

    # ---- D02 environment-only preserves scheduling state ----
    b2 = B(a.rom, sym)
    assert b2.enter_battle()
    assert b2.to_menu()
    for _ in range(80):
        if b2.u8("cb_turn") >= 0x40 and b2.u8("act_actor") < PTY_MAX \
                and b2.phase() in (MENU, SUBMENU, TARGET):
            b2.tap(BUTTON_A)
            continue
        b2.nes.run_frames(1)
        if any(b2.u8("cb_flags", i) & ACTED for i in range(CB_MAX)):
            break
    assert b2.to_menu()
    # **BRACKET THE RECOMPOSITION ITSELF.** `settle_press` spends frames
    # waiting for the pad, and the first version snapshotted before that --
    # so anything the scene did in between was attributed to the
    # environment change. The request is observable (`BT_F_REDRAW` set), the
    # reload runs in forced blank, and nothing schedules during it, so the
    # honest bracket is request -> reload complete.
    b2.nes.set_buttons(0, BUTTON_SELECT)
    pre = None
    for _ in range(400):
        b2.nes.run_frames(1)
        if b2.u8("bt_flags") & BT_F_REDRAW:
            pre = b2.snap()
            break
    b2.nes.set_buttons(0, 0)
    assert pre is not None, "the environment change was never requested"
    for _ in range(900):
        b2.nes.run_frames(1)
        if b2.u8("fade_level") == 0 and b2.phase() == MENU \
                and not (b2.u8("bt_flags") & BT_F_REDRAW):
            break
    post = b2.snap()
    moved = [k for k in ("order", "init", "tie", "acted", "rnd", "turn")
             if pre[k] != post[k]]
    check(2, "environment-only recomposition preserves scheduling state",
          not moved,
          f"bracketed from the `BT_F_REDRAW` request to the completed "
          f"reload. Fields that changed: **{moved or 'none'}**. "
          f"pre turn ${pre['turn']:02X} round {pre['rnd']} "
          f"order {pre['order']}; post turn ${post['turn']:02X} round "
          f"{post['rnd']} order {post['order']}. `cb_recompose`'s "
          f"environment arm is an `rts`, and the environment selector "
          f"deliberately does not set `BT_F_NEWFORM`")

    # ---- D03 the diagnostic START exit, through BT_PHASE_EXIT ----
    b3 = B(a.rom, sym)
    map_before = b3.u8("demo_map")
    assert b3.enter_battle()
    assert b3.to_menu()
    in_battle_phase = b3.phase()
    # **SAMPLE EVERY FRAME FROM THE PRESS.** `BT_PHASE_EXIT` is observable
    # for only a handful of frames -- the fade ramp -- before `load_scene`
    # blanks the screen, and the first version polled AFTER a settle routine
    # that had already spent them.
    b3.nes.set_buttons(0, BUTTON_START)
    saw_exit = False
    blanked = False
    restored = False
    frames_blank = 0
    for f in range(1400):
        b3.nes.run_frames(1)
        if f == 4:
            b3.nes.set_buttons(0, 0)
        ph = b3.phase()
        rendering = bool(b3.nes.ppu.mask & 0x18)
        if ph == EXIT:
            saw_exit = True
        if saw_exit and not rendering:
            blanked = True
            frames_blank += 1
        if saw_exit and blanked and ph == OFF and rendering \
                and b3.u8("fade_level") == 0:
            restored = True
            break
    map_after = b3.u8("demo_map")
    check(3, "the diagnostic START exit completes through BT_PHASE_EXIT",
          saw_exit and blanked and restored and map_after == map_before,
          f"START in the MENU set **BT_PHASE_EXIT** ({saw_exit}); the scene "
          f"faded, spent **{frames_blank} frames in forced blank** while "
          f"`load_scene` rebuilt exploration, and returned to "
          f"**BT_PHASE_OFF** with rendering on and map {map_before} -> "
          f"{map_after} ({restored}). **SETTING `BT_F_EXIT` WOULD NOT HAVE "
          f"DONE THIS** -- the inherited fixed-bank loop tests "
          f"`BT_PHASE_EXIT`, and the retired `cb_input` set a flag bit that "
          f"nothing anywhere reads, so the earlier G11 fixture asserted on "
          f"state with no consumer"

)

    # ---- D04 one phase authority ----
    b4 = B(a.rom, sym)
    assert b4.enter_battle()
    bt_phase_addr = sym["bt_phase"]
    writers = Counter()
    nes = b4.nes
    orig = nes.cpu_write

    def traced(addr, val):
        if addr == bt_phase_addr:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000) if 0x8000 <= pc < 0xA000 \
                else ("fixed" if pc >= 0xC000 else "other")
            writers[bank] += 1
        return orig(addr, val)

    nes.cpu_write = traced
    nes.bus = nes            # the CPU writes through this object
    for _ in range(900):
        if b4.u8("cb_turn") >= 0x40 and b4.u8("act_actor") < PTY_MAX \
                and b4.phase() in (MENU, SUBMENU, TARGET):
            b4.tap(BUTTON_A)
            continue
        b4.nes.run_frames(1)
    nes.cpu_write = orig
    from_bank5 = writers.get(5, 0)
    check(4, "`bt_phase` has exactly one authority",
          sum(writers.values()) > 0 and from_bank5 == 0,
          f"writes to `bt_phase` by the bank executing in window A: "
          f"{dict(writers)}. **Writes from bank 5: {from_bank5}.** The "
          f"inherited controller in bank 4 and `battle_init_state` in the "
          f"fixed bank are the only writers; the scheduler reads the phase "
          f"and never writes it. The retired `cb_input` wrote it directly, "
          f"which is what gave it two authorities")

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} checks pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
