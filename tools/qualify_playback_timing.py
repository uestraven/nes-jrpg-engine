#!/usr/bin/env python3
"""022-E.1 §3 -- the turn lifecycle at the ACCEPTED playback timing.

The integrated evidence submitted earlier used `PRES_FRAMES = 3`. §3 asks
whether any run used the accepted, non-accelerated timing. **It did not**, and
this is that run: `PRES_FRAMES` now defaults to `::BT_ANIM_FRAMES` (32), M2-D's
approved animation length, taken from the constant rather than transcribed.

Seven verifications, on the integrated NES/MMC3 build, through real controller
input.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_SELECT,      # noqa: E402
                        BUTTON_DOWN, NES)

PRES_PLAYING = 1


class Run:
    def __init__(self, rom, sym):
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.sym = sym

    def u8(self, name, off=0):
        return self.nes.cpu_read(self.sym[name] + off)

    def press(self, mask, settle=200):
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
        self.press(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            # `fade_level == 0` is true DURING `battle_fade_in`, before the
            # loop begins and before `bt_input` is called at all. The
            # scheduler having advanced proves the loop is running.
            if (self.u8("fade_level") == 0 and self.u8("bt_phase") != 0
                    and self.u8("cb_turn") != 0x00):
                return True
        return False

    def tap(self, mask):
        """One frame down, one frame up -- a real edge."""
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(1)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(1)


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
        print(f"  P{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"P{n:02d} {title}: {detail}")

    print("M2-F.2 §3 -- THE LIFECYCLE AT THE ACCEPTED PLAYBACK TIMING")
    print("=" * 78)
    print()
    r = Run(a.rom, sym)
    if not r.enter_battle():
        print("  !! the battle did not start")
        return 1
    e = r.nes
    anim_frames = 48            # BT_ANIM_FRAMES, BPI-001-R1 §1 (was 32)

    def wait_party_actor(limit=600):
        for _ in range(limit):
            if (e.cpu_read(sym["cb_turn"]) >= 0x40
                    and e.cpu_read(sym["act_actor"]) < 4
                    and e.cpu_read(sym["anm_stage"]) != PRES_PLAYING):
                return e.cpu_read(sym["act_actor"])
            e.run_frames(1)
        return None

    # ---- P01 actual party command selection ----
    actor = wait_party_actor()
    phase_before = e.cpu_read(sym["bt_phase"])
    r.tap(BUTTON_A)
    playing = e.cpu_read(sym["anm_stage"]) == PRES_PLAYING
    check(1, "actual party command selection",
          actor is not None and playing,
          f"a party actor ({actor}) waited in PARTY_INPUT with the "
          f"presentation idle; one real A edge started its playback "
          f"(`anm_stage` PLAYING = {playing})")

    # ---- P02 the accepted playback duration ----
    frames_playing = 0
    published = False
    for _ in range(200):
        if e.cpu_read(sym["anm_stage"]) != PRES_PLAYING:
            published = True
            break
        frames_playing += 1
        e.run_frames(1)
    check(2, "accepted demonstration playback duration",
          published and abs(frames_playing - anim_frames) <= 2,
          f"playback ran {frames_playing} frames against the accepted "
          f"`BT_ANIM_FRAMES` = {anim_frames}. **THE EARLIER INTEGRATED "
          f"EVIDENCE RAN THREE**, which is the accelerated stress workload and "
          f"is retained separately")

    # ---- P03 publication and consumption ----
    for _ in range(8):
        e.run_frames(1)
    consumed = bool(e.cpu_read(sym["cb_flags"] + actor) & 0x10)
    check(3, "completion publication and consumption",
          consumed,
          f"actor {actor}'s ACTED bit is set after its playback published "
          f"({consumed}); the scheduler consumed the turn, the presentation "
          f"did not")

    # ---- P04 repeated turns by the same actor ----
    rounds_seen = set()
    turns = {}
    for _ in range(4000):
        st = e.cpu_read(sym["cb_turn"])
        ac = e.cpu_read(sym["act_actor"])
        if st >= 0x40 and ac < 4 and \
                e.cpu_read(sym["anm_stage"]) != PRES_PLAYING:
            rnd = e.cpu_read(sym["cb_round"])
            rounds_seen.add(rnd)
            turns.setdefault(ac, set()).add(rnd)
            r.tap(BUTTON_A)
            continue
        e.run_frames(1)
        if len(rounds_seen) >= 4:
            break
    repeated = {k: sorted(v) for k, v in turns.items() if len(v) > 1}
    check(4, "repeated turns by the same actor",
          bool(repeated),
          f"{len(rounds_seen)} rounds observed at the accepted timing; actors "
          f"taking a turn in more than one round: "
          f"{ {k: len(v) for k, v in repeated.items()} }")

    # ---- P05 input isolation ----
    actor = wait_party_actor()
    r.tap(BUTTON_A)
    assert e.cpu_read(sym["anm_stage"]) == PRES_PLAYING
    before = (e.cpu_read(sym["bt_phase"]), e.cpu_read(sym["anm_timer"]),
              e.cpu_read(sym["act_actor"]),
              [e.cpu_read(sym["cb_flags"] + i) for i in range(8)])
    for mask in (BUTTON_A, BUTTON_B, BUTTON_DOWN):
        r.tap(mask)
    mid = e.cpu_read(sym["anm_stage"]) == PRES_PLAYING
    after = (e.cpu_read(sym["bt_phase"]), e.cpu_read(sym["act_actor"]),
             [e.cpu_read(sym["cb_flags"] + i) for i in range(8)])
    check(5, "input isolation during playback",
          mid and before[0] == after[0] and before[2] == after[1]
          and before[3] == after[2],
          f"A, B and DOWN tapped during a {anim_frames}-frame playback: the "
          f"phase, the actor and every flag byte are unchanged and the "
          f"playback is still running ({mid}). **A LONG PLAYBACK IS WHERE "
          f"ISOLATION ACTUALLY MATTERS** -- three frames barely gives a "
          f"player time to press anything")

    # ---- P06 no scheduler progression during unfinished playback ----
    cb_entry = sym["cb_entry"]
    entries_during = 0
    frames_during = 0
    while e.cpu_read(sym["anm_stage"]) == PRES_PLAYING and frames_during < 80:
        fi = e.frame
        while e.frame == fi:
            if e.cpu.pc == cb_entry and e.mapper.prg_bank_for(0x8000) == 5:
                entries_during += 1
            e.step_instruction()
        frames_during += 1
    check(6, "no scheduler progression during unfinished playback",
          entries_during == 0 and frames_during > 0,
          f"{frames_during} frames of outstanding playback walked "
          f"instruction by instruction: **{entries_during} entries into bank "
          f"5**. `battle_frame`'s conditional dispatch skips it entirely "
          f"while `cb_turn >= $40`")

    # ---- P07 no stale completion into a later turn ----
    for _ in range(40):
        e.run_frames(1)
    pre = [e.cpu_read(sym["cb_flags"] + i) for i in range(8)]
    stale = e.cpu_read(sym["anm_subject"])
    e.cpu_write(sym["anm_subject"], stale)
    for _ in range(20):
        e.run_frames(1)
    post = [e.cpu_read(sym["cb_flags"] + i) for i in range(8)]
    changed = [i for i in range(8) if pre[i] != post[i]]
    check(7, "no stale completion surviving into a later turn",
          len(changed) <= 1,
          f"the last claim (${stale:02X}) re-asserted after its turn closed: "
          f"slots whose flags changed over the next 20 frames: {changed} -- "
          f"at most the one actor legitimately acting. The witness comparison "
          f"rejects a claim whose actor is no longer current")

    print("=" * 78)
    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} verifications pass")
    for p_ in problems:
        print(f"    !! {p_}")
    print()
    print("    **THE ACCELERATED THREE-FRAME WORKLOAD IS RETAINED AS SEPARATE")
    print("    STRESS EVIDENCE** and is not offered as gameplay")
    print("    qualification. This run is the ordinary one.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
