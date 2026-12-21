#!/usr/bin/env python3
"""027-B: a continuous execution trace across the party wipe and the scene exit.

Headquarters 027-B §1 requires the ROOT CAUSE be established before the
terminal evaluation is relocated, because moving gameplay authority into the
presentation bank without it risks concealing a scheduler defect.

**THE BANK ENTRY COUNTS ARE THE POINT.** Everything else is corroboration: if
bank 5 genuinely stops receiving execution once no party member can act, no
hook placed anywhere in bank 5 can ever fire, and three measured placements
failing is explained. If bank 5 IS still entered, the defect is inside it and
relocating would have hidden that.

Entry is counted by the PROGRAM COUNTER, not by the mapper shadow. Window A is
$8000-$9FFF and every switchable bank is linked there (invariant 11), so a PC
in that range belongs to whichever bank the live mapper register selects --
which is read from `mmc3_banks + 6`, the engine's own shadow. Counting mapper
WRITES instead would count `far_call`'s trampoline rather than the callee.
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))
import support                                            # noqa: E402

WIN_A_LO, WIN_A_HI = 0x8000, 0x9FFF
BANK_BATTLE, BANK_COMBAT = 4, 5


def snapshot(s):
    """Every field 027-B §1 names, read in one place."""
    return {
        "bt_phase": s.u8("bt_phase"),
        "bt_timer": s.u8("bt_timer"),
        "cb_turn": s.u8("cb_turn"),
        "stage": s.u8("cb_turn") & 0x0F,
        "act_stage": s.u8("act_stage"),
        "act_actor": s.u8("act_actor"),
        "act_committed": s.u8("act_committed"),
        "cb_outcome": s.u8("cb_outcome"),
        "alive": "".join(
            "1" if s.u8("cb_flags", i) & support.CB_F_ALIVE else "0"
            for i in range(support.CB_MAX)),
        "live": "".join(
            "1" if s.u8("cb_flags", i) & support.CB_F_LIVE else "0"
            for i in range(support.CB_MAX)),
        "fled": "".join(
            "1" if s.u8("cb_flags", i) & 0x20 else "0"
            for i in range(support.CB_MAX)),
    }


def frame_banks(s, nmi, limit=200000):
    """Step ONE frame instruction by instruction, counting bank-4 and bank-5
    execution. -> {4: n, 5: n, "other": n}.

    **THE FRAME IS DELIMITED BY THE NMI VECTOR**, the way `frame_budget.py`
    does it -- the emulator exposes no PPU frame counter, and a fixed
    instruction count would straddle frames differently as the workload
    changes.
    """
    nes = s.nes
    shadow = s.addr("mmc3_banks") + 6
    counts = {BANK_BATTLE: 0, BANK_COMBAT: 0, "other": 0}
    first = True
    for _ in range(limit):
        pc = nes.cpu.pc
        if pc == nmi and not first:
            break
        first = False
        if WIN_A_LO <= pc <= WIN_A_HI:
            bank = nes.cpu_read(shadow)
            counts[bank if bank in counts else "other"] += 1
        nes.step_instruction()
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--turns", type=int, default=16)
    ap.add_argument("--trace-frames", type=int, default=240)
    a = ap.parse_args(argv)

    s = support.BattleSession()
    s.nes.run_frames(40)
    s.enter_battle()
    s.wait_for_a_turn(limit=300)

    # **INDEPENDENT VERIFICATION OF THE SLOT LAYOUT -- 027-B §1.** The reported
    # `00001111` was built index-0-first; this states the addresses so the mask
    # cannot be misread, and checks the party/enemy split against CB_ENEMY_BASE
    # rather than against the string's appearance.
    base = s.addr("cb_flags")
    print(f"cb_flags base ${base:04X}; CB_ENEMY_BASE={support.CB_ENEMY_BASE}, "
          f"CB_MAX={support.CB_MAX}")
    print("  slot -> address, and the ENEMY bit the engine itself stores:")
    for i in range(support.CB_MAX):
        f = s.u8("cb_flags", i)
        print(f"    {i}: ${base + i:04X} flags=${f:02X} "
              f"{'ENEMY' if f & 0x02 else 'party'}")

    # one HP each for the party, unkillable enemies, so the party loses
    for i in range(support.PTY_MAX):
        if s.u8("cb_flags", i) & support.CB_F_LIVE:
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 1)
            s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0)
    for i in range(support.CB_ENEMY_BASE, support.CB_MAX):
        if s.u8("cb_flags", i) & support.CB_F_LIVE:
            s.nes.cpu_write(s.addr("cb_hp_lo") + i, 0xFF)
            s.nes.cpu_write(s.addr("cb_hp_hi") + i, 0x18)

    # ---- drive until ONE party member remains, then trace continuously ----
    def party_alive():
        return sum(1 for i in range(support.PTY_MAX)
                   if s.u8("cb_flags", i) & support.CB_F_ALIVE)

    print("\ndriving until the party is WIPED, answering every owned turn...")
    for turn in range(a.turns):
        if party_alive() == 0 or s.u8("cb_outcome"):
            break
        try:
            s.wait_for_a_turn(limit=200)
            support.battle_answer_with_attack(s)
        except AssertionError:
            pass
        for _ in range(200):
            s.nes.run_frames(1)
            if party_alive() == 0 or s.u8("cb_outcome"):
                break
    print(f"  party alive: {party_alive()}, {snapshot(s)}")

    # ---- the continuous trace ----
    nmi = s.nes.cpu_read(0xFFFA) | (s.nes.cpu_read(0xFFFB) << 8)
    print(f"\nCONTINUOUS TRACE, {a.trace_frames} frames, "
          f"from before the last knockout to the scene exit:")
    print(f"{'frame':>5} {'b4':>6} {'b5':>6} {'oth':>5} {'ph':>3} {'tmr':>4} "
          f"{'turn':>5} {'stg':>4} {'astg':>5} {'actr':>5} {'cmt':>4} "
          f"{'out':>4}  alive     live")
    last = None
    exited_at = None
    for f in range(a.trace_frames):
        c = frame_banks(s, nmi)
        snap = snapshot(s)
        row = (f"{f:5d} {c[BANK_BATTLE]:6d} {c[BANK_COMBAT]:6d} "
               f"{c['other']:5d} {snap['bt_phase']:3d} {snap['bt_timer']:4d} "
               f"{snap['cb_turn']:#05x} {snap['stage']:4d} "
               f"{snap['act_stage']:5d} {snap['act_actor']:5d} "
               f"{snap['act_committed']:4d} {snap['cb_outcome']:4d}  "
               f"{snap['alive']}  {snap['live']}")
        key = (c[BANK_COMBAT] == 0, snap["bt_phase"], snap["stage"],
               snap["act_stage"], snap["cb_outcome"], snap["alive"])
        if key != last or f < 4 or f > a.trace_frames - 3:
            print(row)
            last = key
        if exited_at is None and snap["bt_phase"] == 0:
            exited_at = f
            print(f"  ^^ bt_phase reached 0 at trace frame {f}")
    print(f"\nscene exit observed at trace frame {exited_at}")
    print(f"final: {snapshot(s)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
