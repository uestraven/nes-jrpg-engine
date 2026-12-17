#!/usr/bin/env python3
"""024-C6: the PARTY-side final exhaustion. **INSTRUMENTED EVIDENCE.**

    python3 -I tools/measure_party_exhaustion.py [--rom NAME]

**THIS TOOL INJECTS STATE AND ITS RESULTS MAY NOT BE CITED FOR PC06 OR PC07.**
024-D is explicit that a diagnostic write establishing a weak or knocked-out
character does not establish those criteria, and it does not need to here:
weak and KO are demonstrated authentically in
`evidence/m2f4-combat/progression_magic.txt`, where three of four members were
worn down to HP 0 by enemy action alone across 51 rounds and 274 controller
presses.

What this measures is the one state authentic play cannot reach in practical
emulation time. The demonstration roster's fourth member has **999 HP**, and
200 authentic enemy attacks removed 130 of them -- a full party wipe
extrapolates to roughly 200,000 frames, and the enemy-side exhaustion that
C6 also names IS authentic (`progression_defend.txt`, frame 5374).

So the question put here is narrow and structural: **with every party member
incapacitated, what does an enemy turn do?** `ai_target` finds no eligible
target and returns carry clear, which HOLDS the turn -- and a hold at stage
ACTIVE is not obviously the same thing as the accepted stage-0 hold
`do_init` enters. Whether those differ matters, because C6 requires entering
"the accepted safe hold" rather than merely stopping.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

CB_F_LIVE, CB_F_ALIVE = 0x01, 0x04
CB_ENEMY_BASE, CB_EMPTY, PTY_MAX, CB_MAX = 4, 0xFF, 4, 8
PHASE = {v: k for k, v in support.BT_PHASE.items()}


def alive(s, slot):
    f = s.u8("cb_flags", slot)
    return bool(f & CB_F_LIVE) and bool(f & CB_F_ALIVE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    a = ap.parse_args()

    cls = support.BattleSession
    if a.rom:
        b = pathlib.Path(__file__).resolve().parent.parent / "build"
        roms = (b / f"{a.rom}.nes", b / f"{a.rom}.map", b / f"{a.rom}.dbg")
        if any(not p.exists() for p in roms):
            print("missing:", [str(p) for p in roms if not p.exists()])
            return 1

        class _Named(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: roms)
            REQUIRE = staticmethod(lambda: None)
        cls = _Named

    s = cls()
    s.enter_battle()
    print("*** INSTRUMENTED: state is injected below. NOT gameplay "
          "evidence. ***")
    print(f"party alive at entry: "
          f"{[i for i in range(PTY_MAX) if alive(s, i)]}")

    # Wait for a clean boundary: no action in flight, so the injection cannot
    # land in the middle of a resolution the resolver is part-way through.
    for _ in range(600):
        if s.u8("act_stage") == 0 and s.u8("bt_timer") == 0:
            break
        s.nes.run_frames(1)

    # INJECT: incapacitate every party member. HP to zero as well, so the
    # state is self-consistent -- a member with ALIVE clear and HP above zero
    # is a state no resolution produces.
    for i in range(PTY_MAX):
        f = s.u8("cb_flags", i)
        s.nes.cpu_write(s.addr("cb_flags") + i, f & ~CB_F_ALIVE)
        s.nes.cpu_write(s.addr("cb_hp_lo") + i, 0)
        s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0)
    print(f"party alive after injection: "
          f"{[i for i in range(PTY_MAX) if alive(s, i)]}")
    print(f"enemies alive: "
          f"{[i for i in range(CB_ENEMY_BASE, CB_MAX) if alive(s, i)]}")
    print()

    # Run on and watch what the scheduler and the AI do with no legal target.
    seen = []
    for f in range(1200):
        s.nes.run_frames(1)
        row = (s.u8("cb_turn"), s.u8("act_actor"), s.u8("act_stage"),
               s.u8("anm_subject"), s.u8("bt_phase"), s.u8("cb_round"))
        if not seen or row != seen[-1][1:]:
            seen.append((f,) + row)

    print(f"{'frame':>6} {'cb_turn':>8} {'actor':>6} {'astg':>5} {'wit':>4} "
          f"{'phase':<7} {'round':>5}")
    for r in seen[:28]:
        print(f"{r[0]:>6}     ${r[1]:02X} {r[2]:>6} {r[3]:>5} {r[4]:>4} "
              f"{str(PHASE.get(r[5])):<7} {r[6]:>5}")
    if len(seen) > 28:
        print(f"   ... {len(seen) - 28} further transitions")

    last = seen[-1]
    stage = last[1] & 0xF0
    print()
    print("---- the state it settled in ----")
    print(f"  cb_turn ${last[1]:02X}  -> stage {stage >> 4}, cursor "
          f"{last[1] & 0x0F}")
    print(f"  act_actor {last[2]}  (CB_EMPTY is {CB_EMPTY})")
    print(f"  act_stage {last[3]}, anm_subject {last[4]}")
    print(f"  rounds advanced to {last[6]}")
    print()
    accepted = (stage == 0x00 and last[2] == CB_EMPTY and last[3] == 0)
    print(f"  IS THIS `do_init`'s ACCEPTED NO_ELIGIBLE_HOLD? "
          f"{'YES' if accepted else 'NO'}")
    if not accepted:
        print("     -- the turn is held somewhere else. C6 requires the "
              "accepted safe hold,\n        so this is a finding, not a pass.")
    print(f"  transitions in the last 600 frames: "
          f"{len([r for r in seen if r[0] > 600])}  (0 means it is stable)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
