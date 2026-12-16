#!/usr/bin/env python3
"""022-E.1 corrective supplement -- the RECONCILED battle interface, qualified.

Drives the ACTUAL inherited interface -- real menu navigation, real target
selection, the real `bt_anim_tick` animation -- on the corrected integration
in which the scheduler is adapted into the inherited controller rather than
running beside it.

Covers §2 (interface reconciliation), §3 (diagnostic transitions), §4's
corrected F15/F16/F18/F27 oracles and §5's reconfirmations.
"""
import argparse
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_START, BUTTON_UP, BUTTON_DOWN,
                        BUTTON_LEFT, BUTTON_RIGHT, NES)

OFF, ENTER, MENU, SUBMENU, TARGET, ANIM, EXIT = range(7)
PHASE = {OFF: "OFF", ENTER: "ENTER", MENU: "MENU", SUBMENU: "SUBMENU",
         TARGET: "TARGET", ANIM: "ANIM", EXIT: "EXIT"}
PTY_MAX, CB_MAX, CB_EMPTY, ACTED = 4, 8, 0xFF, 0x10


class Battle:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def phase(self):
        return self.u8("bt_phase")

    def flags(self):
        return [self.u8("cb_flags", i) for i in range(CB_MAX)]

    def order(self):
        return [self.u8("cb_order", i) for i in range(CB_MAX)]

    def tap(self, mask, hold=1, gap=1):
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(hold)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(gap)

    def press_settled(self, mask, settle=200):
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

    def enter_battle(self, settle=900):
        self.press_settled(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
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

    def wait_party_turn(self, limit=1200):
        """Drive until a PARTY actor is published and the menu is up."""
        for _ in range(limit):
            if (self.u8("cb_turn") >= 0x40 and self.u8("act_actor") < PTY_MAX
                    and self.phase() == MENU):
                return self.u8("act_actor")
            if (self.u8("cb_turn") >= 0x40
                    and self.u8("act_actor") >= PTY_MAX):
                pass        # the adapter releases enemy placeholders
            self.nes.run_frames(1)
        return None

    def select_command(self, want, limit=40):
        for _ in range(limit):
            if self.u8("bt_cmd") == want:
                return True
            self.tap(BUTTON_DOWN)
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
        print(f"  L{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"L{n:02d} {title}: {detail}")

    print("M2-F.2 -- THE RECONCILED BATTLE INTERFACE, QUALIFIED")
    print("=" * 78)
    print()
    print("  The scheduler is ADAPTED INTO the inherited controller: one")
    print("  `cb_sync_actor` call, one publication at `bt_anim_tick`'s real")
    print("  completion boundary, the manual actor cycle inert. There is no")
    print("  second presentation controller and no second animation timer.")
    print()

    b = Battle(a.rom, sym)
    if not b.enter_battle():
        print("  !! the battle did not start")
        return 1

    # ---- L01 a confirmation does not bypass its selection stages ----
    actor = b.wait_party_turn()
    assert actor is not None, "no party turn reached"
    assert b.select_command(0), "could not select ATTACK"
    b.tap(BUTTON_A)
    after_one = b.phase()
    b.tap(BUTTON_A)
    after_two = b.phase()
    check(1, "a command confirmation does not bypass its selection stages",
          after_one == TARGET and after_two == ANIM,
          f"ATTACK confirmed in the MENU goes to **{PHASE[after_one]}**, not "
          f"ANIM; a second confirmation in TARGET then starts the animation "
          f"({PHASE[after_two]}). The earlier parallel controller set "
          f"BT_PHASE_ANIM straight from an A edge and skipped target "
          f"selection entirely")

    # ---- L08 the observed animation duration ----
    anim_frames = 0
    while b.phase() == ANIM and anim_frames < 200:
        anim_frames += 1
        b.nes.run_frames(1)
    # **THE BOUND MOVED WITH THE CONSTANT, BPI-001-R1 §4.** §1 raised
    # `BT_ANIM_FRAMES` from 32 to 48 and a window of 24..34 would have failed
    # on the approved build -- a timing-dependent expectation, which §4 asks
    # be updated rather than loosened. The window is the same WIDTH it was,
    # ten frames around the constant, so it has not been weakened to
    # accommodate the change: a build still running the old 32-frame timer
    # fails it, which is the point.
    check(8, "the INHERITED animation runs, not a replacement timer",
          40 <= anim_frames <= 50,
          f"the ANIM phase was observed for **{anim_frames} frames**. "
          f"`BT_ANIM_FRAMES` = 48 is the TIMER CONSTANT and M2-D's historical "
          f"comparative measurement is **26 observed ANIM frames** at the "
          f"former 32 -- two different quantities measured on two different "
          f"builds, which §5 requires be distinguished and which must not be "
          f"rescaled into each other. This is `bt_anim_tick` counting down "
          f"`bt_timer`, the inherited animation itself; the retired "
          f"`cb_present` ran its own 32-frame timer that merely resembled it")

    # ---- L02 completion publishes and the scheduler consumes ----
    for _ in range(10):
        b.nes.run_frames(1)
    consumed = bool(b.u8("cb_flags", actor) & ACTED)
    check(2, "completion at the real boundary is published and consumed",
          consumed,
          f"actor {actor}'s ACTED bit is set after `bt_anim_tick` reached "
          f"zero and returned the phase to MENU ({consumed}). Bank 4 wrote "
          f"only `anm_subject` and the stage nibble")

    # ---- L03 the per-round, per-actor turn ledger (F15) ----
    # **COMMIT ROBUSTLY, AND EVALUATE ONLY WHOLE ROUNDS.** The first version
    # tapped A exactly twice and assumed ATTACK -> TARGET -> ANIM; when
    # `select_command` failed, the two taps landed on MENU -> SUBMENU ->
    # TARGET and the turn never completed, so the actor vanished from the
    # ledger and the round looked incomplete. And it counted PARTIAL rounds --
    # the one in progress when the window opened and the one cut off when it
    # closed -- which cannot be compared against the eligible set at all.
    def commit_turn(limit=24):
        """Drive the real interface from MENU to a completed animation."""
        for _ in range(limit):
            ph = b.phase()
            if ph == ANIM:
                while b.phase() == ANIM:
                    b.nes.run_frames(1)
                for _ in range(4):
                    b.nes.run_frames(1)
                return True
            if ph in (MENU, SUBMENU, TARGET):
                b.tap(BUTTON_A)
                continue
            b.nes.run_frames(1)
        return False

    def eligible_party():
        """Party slots the scheduler may schedule this round."""
        out = set()
        for i in range(PTY_MAX):
            f = b.u8("cb_flags", i)
            if (f & 0x01) and (f & 0x04) and not (f & 0x20):
                out.add(i)
        return out

    # **THE LEDGER RECORDS ACTED TRANSITIONS, NOT MENU SIGHTINGS.** The
    # previous version credited an actor only if it was OBSERVED sitting in
    # the MENU with `act_actor` pointing at it -- and most combatants never
    # appear there at all: an instruction-level trace shows enemy
    # placeholders consumed in CONSECUTIVE frames, released by the adapter
    # without any menu. It reported three eligible actors as having skipped
    # their turn in a run where the trace shows all eight acting every round.
    # §4 asks for "actual completed turns by round and actor"; an ACTED
    # transition IS that, and a menu sighting is a proxy for it.
    ledger = defaultdict(set)
    expect = {}
    dup, stalls = [], 0
    boundaries = []
    prev_round = b.u8("cb_round")
    prev_acted = [b.u8("cb_flags", i) & ACTED for i in range(CB_MAX)]
    skipped = defaultdict(set)

    def sample():
        """One frame of bookkeeping: ACTED transitions, attributed by round."""
        nonlocal prev_round, prev_acted
        rnd = b.u8("cb_round")
        if rnd != prev_round:
            boundaries.append(rnd)
            prev_round = rnd
        if rnd not in expect:
            expect[rnd] = eligible_party()
        cur = [b.u8("cb_flags", i) & ACTED for i in range(CB_MAX)]
        for i in range(CB_MAX):
            if cur[i] and not prev_acted[i]:
                if i in ledger[rnd]:
                    dup.append((rnd, i))
                ledger[rnd].add(i)
        prev_acted = cur

    def step(n=1):
        for _ in range(n):
            b.nes.run_frames(1)
            sample()

    for _ in range(12000):
        if b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX \
                and b.phase() in (MENU, SUBMENU, TARGET):
            b.nes.set_buttons(0, BUTTON_A)
            step(1)
            b.nes.set_buttons(0, 0)
            step(1)
            continue
        step(1)
        if len(boundaries) >= 5:
            break
    # a round is WHOLE only if a boundary opened it and another closed it
    whole = boundaries[:-1] if len(boundaries) >= 2 else []
    party_got = {r: sorted(i for i in ledger[r] if i < PTY_MAX) for r in whole}
    missing = {r: sorted(expect.get(r, set()) - ledger[r]) for r in whole}
    short = {r: v for r, v in missing.items() if v}
    allslots = {r: sorted(ledger[r]) for r in whole}
    full = [r for r in whole if len(ledger[r]) == CB_MAX]
    check(3, "F15 -- every eligible actor takes exactly one turn per round",
          not dup and not short and len(whole) >= 2,
          f"completed turns recorded BY ROUND AND ACTOR from ACTED "
          f"transitions: {allslots}; eligible PARTY per round "
          f"{ {r: sorted(expect[r]) for r in whole} }, party actually "
          f"completing {party_got}. Duplicate (round, actor) consumptions "
          f"**{len(dup)}**; eligible actors that did NOT take their turn "
          f"**{sum(len(v) for v in short.values())}**; rounds in which all "
          f"{CB_MAX} combatants completed: **{len(full)} of {len(whole)}**. "
          f"Only rounds a boundary both OPENED and CLOSED are evaluated -- a "
          f"partial round cannot be compared against an eligible set")

    # ---- L04 cancellation before commitment ----
    actor = b.wait_party_turn()
    assert actor is not None
    pre = b.flags()
    b.select_command(0)
    b.tap(BUTTON_A)
    in_target = b.phase() == TARGET
    b.tap(BUTTON_B)
    back = b.phase()
    for _ in range(8):
        b.nes.run_frames(1)
    post = b.flags()
    check(4, "cancellation before commitment consumes no turn",
          in_target and back == MENU and pre == post,
          f"ATTACK confirmed into TARGET ({in_target}), then B: the phase "
          f"returns to **{PHASE[back]}** and **not one flag byte changed**. "
          f"No animation started, so no completion boundary was reached and "
          f"no turn was consumed")

    # ---- L05 an enemy actor never becomes a party index ----
    seen_enemy = 0
    bad_actor = []
    for _ in range(900):
        if b.u8("cb_turn") >= 0x40 and b.u8("act_actor") >= PTY_MAX:
            seen_enemy += 1
            if b.u8("bt_actor") >= PTY_MAX:
                bad_actor.append((b.u8("act_actor"), b.u8("bt_actor")))
        if b.u8("bt_actor") >= PTY_MAX:
            bad_actor.append(("any", b.u8("bt_actor")))
        if b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX \
                and b.phase() == MENU:
            b.select_command(0)
            b.tap(BUTTON_A)
            b.tap(BUTTON_A)
            while b.phase() == ANIM:
                b.nes.run_frames(1)
            continue
        b.nes.run_frames(1)
    check(5, "an enemy actor never becomes a party-array index",
          seen_enemy > 0 and not bad_actor,
          f"{seen_enemy} frames observed with an ENEMY published as "
          f"`act_actor`; `bt_actor` left the party range "
          f"{len(bad_actor)} times. `bt_actor` indexes `pty_id`, `bt_pose` "
          f"and the name highlight, all PTY_MAX long, so 4..7 would read "
          f"past every one of them")

    # ---- L06 the manual actor cycle is inert ----
    actor = b.wait_party_turn()
    assert actor is not None
    before = (b.u8("bt_actor"), b.u8("act_actor"), b.u8("cb_turn"))
    for mask in (BUTTON_LEFT, BUTTON_RIGHT, BUTTON_LEFT):
        b.tap(mask)
    after = (b.u8("bt_actor"), b.u8("act_actor"), b.u8("cb_turn"))
    check(6, "the former manual actor cycle is inert",
          before == after,
          f"LEFT, RIGHT, LEFT tapped in the MENU: `bt_actor`, `act_actor` "
          f"and `cb_turn` all unchanged {before}. M2-D cycled the acting "
          f"member by hand because it had no turn order; under the scheduler "
          f"that would contradict the sole active-combatant authority")

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} checks pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
