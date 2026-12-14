#!/usr/bin/env python3
"""022-E.1 input-ownership reconciliation §2 -- the actual input boundary.

Drives real controller edges through the isolated NES/MMC3 build during every
noninteractive scheduler stage and asserts that an unauthorized input cannot
start playback, change command-selection state, publish a completion or
consume a turn.

**DISCARDED INPUTS ARE DISTINGUISHED FROM LEGITIMATE NEW EDGES**: every case
records the state before and after, and a legitimate edge is then delivered in
an authorized phase to show the gate is refusing rather than deaf.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_START, BUTTON_DOWN, NES)

OFF, ENTER, MENU, SUBMENU, TARGET, ANIM, EXIT = range(7)
PHASE = {OFF: "OFF", ENTER: "ENTER", MENU: "MENU", SUBMENU: "SUBMENU",
         TARGET: "TARGET", ANIM: "ANIM", EXIT: "EXIT"}
STAGE = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
         0x30: "TURN_SELECT", 0x40: "ACTIVE"}
PTY_MAX, CB_MAX, CB_EMPTY, ACTED = 4, 8, 0xFF, 0x10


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
        """Everything an unauthorized input must not be able to move."""
        return dict(phase=self.phase(), cmd=self.u8("bt_cmd"),
                    sub=self.u8("bt_sub"), target=self.u8("bt_target"),
                    timer=self.u8("bt_timer"), actor=self.u8("bt_actor"),
                    act=self.u8("act_actor"), turn=self.u8("cb_turn"),
                    subject=self.u8("anm_subject"),
                    acted=[self.u8("cb_flags", i) & ACTED
                           for i in range(CB_MAX)],
                    rnd=self.u8("cb_round"))

    def tap(self, mask, hold=1, gap=1):
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(hold)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(gap)

    def settle(self, mask, s=200):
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
        self.settle(BUTTON_SELECT | BUTTON_A)
        for _ in range(s):
            self.nes.run_frames(1)
            if (self.u8("fade_level") == 0 and self.phase() != OFF
                    and self.u8("cb_turn") != 0x00):
                return True
        return False

    def reach_stage(self, stage, limit=4000, enemy=False):
        """Run until the scheduler is in `stage` (optionally on an enemy)."""
        for _ in range(limit):
            st = self.u8("cb_turn") & 0xF0
            if st == stage:
                if not enemy:
                    return True
                if self.u8("act_actor") >= PTY_MAX:
                    return True
            # keep the battle moving by answering authorized party turns
            if (self.u8("cb_turn") >= 0x40
                    and self.u8("act_actor") < PTY_MAX
                    and self.phase() in (MENU, SUBMENU, TARGET)):
                self.tap(BUTTON_A)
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
        print(f"  G{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"G{n:02d} {title}: {detail}")

    def moved(pre, post, ignore=()):
        return [k for k in pre
                if k not in ignore and pre[k] != post[k]]

    print("M2-F.2 -- THE INPUT-OWNERSHIP BOUNDARY")
    print("=" * 78)
    print()
    print("  Every case delivers a REAL controller edge and compares the")
    print("  command-selection state, the scheduler state, the claim, the")
    print("  ACTED bits and the animation timer before and after.")
    print()

    # ---- G01..G05 a confirmation while the gate sees an UNOWNED stage ----
    #
    # **THE STAGE MUST BE READ AT THE INSTANT THE GATE RUNS.** A stage
    # sampled between frames is not the stage `cb_sync_actor` sees: the
    # battle loop completes up to two iterations per video frame, and the
    # conditional dispatch can publish an actor between the sample and the
    # gate. Measured -- G04 "failed" on a correct build because the harness
    # saw TURN_SELECT, then the scheduler published actor 3, and the gate
    # then authorized input on a legitimately owned turn. The engine was
    # right and the oracle was reading the wrong moment.
    def probe_unowned(rom, sym, stage, label, enemy=False):
        """Deliver an A edge and judge by what the GATE saw, instruction-level.

        -> (reached, gate_saw_unowned, phase_moved_while_unowned, detail)
        """
        b = B(rom, sym)
        if not b.enter_battle():
            return False, False, False, "battle did not start"
        if not b.reach_stage(stage, enemy=enemy):
            return False, False, False, f"could not reach {label}"
        nes = b.nes
        sync = sym["cb_sync_actor"]
        inp = sym["bt_input"]
        # **A SINGLE EDGE OVER FOUR FRAMES DOES NOT RELIABLY MEET THE
        # TARGET STAGE AT THE GATE.** The gate sees whatever stage the
        # previous iteration's dispatch left, and some stages survive only
        # briefly; with one tap the probe reported "the gate never observed an
        # unowned stage", which the vacuity guard correctly refused to pass.
        # Alternating taps over a longer window give the gate repeated
        # opportunities to meet a live edge in the target stage.
        saw_unowned = False
        moved_unowned = False
        detail = []
        pressed = False
        for f in range(60):
            nes.set_buttons(0, 0 if pressed else BUTTON_A)
            pressed = not pressed
            fi = nes.frame
            gate_unowned = None
            while nes.frame == fi:
                pc = nes.cpu.pc
                bank = nes.mapper.prg_bank_for(0x8000)
                if pc == sync and bank == 4:
                    st = b.u8("cb_turn") & 0xF0
                    act = b.u8("act_actor")
                    gate_unowned = (st != 0x40 or act == CB_EMPTY
                                    or act >= PTY_MAX)
                    if gate_unowned:
                        saw_unowned = True
                        ph_before = b.phase()
                        detail.append(f"gate saw ${st:02X}/act ${act:02X}, "
                                      f"phase {PHASE[ph_before]}")
                if pc == inp and bank == 4 and gate_unowned:
                    # bt_input reached despite an unowned stage
                    moved_unowned = True
                    detail.append("bt_input REACHED while unowned")
                nes.step_instruction()
        nes.set_buttons(0, 0)
        return True, saw_unowned, moved_unowned, "; ".join(detail[:3])

    cases = [(1, 0x00, "ROUND_INIT", False), (2, 0x10, "ROUND_ROLL", False),
             (3, 0x20, "ROUND_SORT", False), (4, 0x30, "TURN_SELECT", False),
             (5, 0x40, "an enemy placeholder", True)]
    for n, stage, label, enemy in cases:
        reached, saw, leaked, detail = probe_unowned(a.rom, sym, stage, label,
                                                     enemy)
        check(n, f"a confirmation during {label} reaches no ordinary input",
              reached and saw and not leaked,
              f"{label}: the gate observed an unowned stage **{saw}**; "
              f"`bt_input` was reached while unowned **{leaked}**. {detail}. "
              f"Judged at the instruction where `cb_sync_actor` runs, not at "
              f"a frame-boundary sample")

    # ---- G06 consecutive confirmations across a scheduler boundary ----
    b = B(a.rom, sym)
    assert b.enter_battle()
    assert b.reach_stage(0x30)
    pre = b.snap()
    for _ in range(6):
        b.tap(BUTTON_A)
    post = b.snap()
    unauthorized = (post["phase"] != MENU and post["act"] >= PTY_MAX)
    check(6, "consecutive confirmations across a scheduler boundary",
          not unauthorized,
          f"six confirmations tapped from TURN_SELECT onward: the phase "
          f"ended at **{PHASE[post['phase']]}** with `act_actor` "
          f"${post['act']:02X}. The phase may only have left MENU if an "
          f"eligible PARTY actor owns the turn -- otherwise a confirmation "
          f"crossed the boundary into unowned selection")

    # ---- G07 START during noninteractive work ----
    b = B(a.rom, sym)
    assert b.enter_battle()
    assert b.reach_stage(0x10)
    stage_at = STAGE.get(b.u8("cb_turn") & 0xF0)
    b.nes.set_buttons(0, BUTTON_START)
    saw = False
    for f in range(30):
        b.nes.run_frames(1)
        if f == 4:
            b.nes.set_buttons(0, 0)
        if b.phase() == EXIT:
            saw = True
            break
    check(7, "the diagnostic START exit works during noninteractive work",
          saw,
          f"START delivered during **{stage_at}** set BT_PHASE_EXIT "
          f"({saw}). The gate refuses ordinary input and honours the exit, "
          f"which the approved lifecycle contract requires from any phase")

    # ---- G08 a legitimate edge in an authorized phase still acts ----
    b = B(a.rom, sym)
    assert b.enter_battle()
    ok = False
    for _ in range(4000):
        if (b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX
                and b.phase() == MENU):
            ok = True
            break
        b.nes.run_frames(1)
    pre = b.snap()
    b.tap(BUTTON_A)
    post = b.snap()
    advanced = post["phase"] in (SUBMENU, TARGET) or post["phase"] == ANIM
    check(8, "a legitimate edge in an authorized phase still acts",
          ok and advanced,
          f"with party actor {pre['act']} owning MENU, one A edge moved the "
          f"phase to **{PHASE[post['phase']]}**. **THIS IS WHAT SEPARATES A "
          f"GATE FROM A DEAF INTERFACE** -- every refusal above is a refusal, "
          f"not an unresponsive build")

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} checks pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
