#!/usr/bin/env python3
"""022-E.3 §4 B2 -- NC20's TWO OBLIGATIONS, QUALIFIED SEPARATELY.

§4 B2 forbids using manual actor-cycle retirement as a substitute for either,
so neither check below looks at `bt_next_actor` at all. They are:

  P1  presentation processing cannot CONSUME COMBAT RNG
  P2  presentation processing cannot INDEPENDENTLY ADVANCE THE SCHEDULER

Both are judged by attributing every relevant write and entry to the bank that
made it, at the instruction boundary. "Presentation processing" means bank 4 --
`bt_update` and everything it calls -- and the scheduler is bank 5.

**BANK 4 HAS EXACTLY TWO SANCTIONED SCHEDULER WRITES**, both at the inherited
animation's completion boundary: `anm_subject <- act_actor`, the completion
claim, and `cb_turn`'s stage nibble back to TURN_SELECT, the release. P2
therefore counts writes OUTSIDE those two, rather than forbidding bank-4
writes altogether, which would fail on the approved design.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A                                 # noqa: E402
from qualify_diag_authority import D                            # noqa: E402
from qualify_input_ownership import MENU, TARGET, PTY_MAX       # noqa: E402

ST_ACTIVE = 0x40


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=400)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    b = D(a.rom, sym)
    if not b.enter_battle():
        print("the battle never started")
        return 1

    nes = b.nes
    gen = sym["xorshift32_c"]
    rng_lo = sym["rng_state"]
    turn = sym["cb_turn"]
    actor = sym["act_actor"]
    subject = sym["anm_subject"]
    flags = sym["cb_flags"]

    # **WRITES, NOT VALUE CHANGES.** The first version of P2 compared values
    # before and after each instruction, so a republication of the SAME value
    # was invisible: `break_prod_presentation_advances.py` adds
    # `sta act_actor` right after `sta bt_actor`, writing back the byte it had
    # just read, and the control PASSED the oracle. Re-asserting authority
    # with an identical value is still the presentation advancing the
    # scheduler, so the CPU's write path is hooked instead.
    writes = []
    watched = {actor: "act_actor", turn: "cb_turn", subject: "anm_subject"}
    watched.update({flags + i: f"cb_flags[{i}]" for i in range(8)})
    watched.update({rng_lo + i: f"rng_state[{i}]" for i in range(4)})
    original_write = nes.cpu._write

    def hooked_write(addr, value, _orig=original_write):
        if addr in watched:
            writes.append((nes.mapper.prg_bank_for(0x8000), watched[addr],
                           value))
        return _orig(addr, value)

    nes.cpu._write = hooked_write

    gen_by_bank = {}
    rng_writes_by_bank = {}
    turn_writes = []
    actor_writes_by_bank = {}
    acted_writes_by_bank = {}
    prev = dict(rng=[b.nes.cpu_read(rng_lo + i) for i in range(4)],
                turn=b.u8("cb_turn"), act=b.u8("act_actor"),
                acted=[b.u8("cb_flags", i) for i in range(8)])
    results = []

    def check(n, title, ok, detail):
        results.append(bool(ok))
        print(f"  P{n}. {title}")
        for line in detail:
            print(f"       {line}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()

    phases_seen = set()
    for f in range(a.frames):
        # **THE PRESS MUST ALTERNATE.** A held button produces exactly one
        # edge, so pressing A on every frame left the actor sitting in TARGET
        # for ever: measured, 600 frames with phases {MENU, TARGET} only,
        # ANIM never entered and `anm_subject` never written. Without a
        # completion the P2 check would report "bank 4 wrote nothing" while
        # never exercising the one write bank 4 is ALLOWED to make.
        pressing = (f % 3 == 0
                    and b.u8("cb_turn") >= ST_ACTIVE
                    and b.u8("act_actor") < PTY_MAX
                    and b.phase() in (MENU, TARGET))
        nes.set_buttons(0, BUTTON_A if pressing else 0)
        fi = nes.frame
        while nes.frame == fi:
            pc, bank = nes.cpu.pc, nes.mapper.prg_bank_for(0x8000)
            if pc == gen:
                gen_by_bank[bank] = gen_by_bank.get(bank, 0) + 1
            nes.step_instruction()
            bank_after = nes.mapper.prg_bank_for(0x8000)
            now_rng = [nes.cpu_read(rng_lo + i) for i in range(4)]
            if now_rng != prev["rng"]:
                rng_writes_by_bank[bank] = rng_writes_by_bank.get(bank, 0) + 1
                prev["rng"] = now_rng
            now_turn = b.u8("cb_turn")
            if now_turn != prev["turn"]:
                turn_writes.append((bank, prev["turn"], now_turn))
                prev["turn"] = now_turn
            now_act = b.u8("act_actor")
            if now_act != prev["act"]:
                actor_writes_by_bank[bank] = \
                    actor_writes_by_bank.get(bank, 0) + 1
                prev["act"] = now_act
            now_acted = [b.u8("cb_flags", i) for i in range(8)]
            if now_acted != prev["acted"]:
                acted_writes_by_bank[bank] = \
                    acted_writes_by_bank.get(bank, 0) + 1
                prev["acted"] = now_acted
            phases_seen.add(b.phase())
    nes.set_buttons(0, 0)

    print("NC20 -- PRESENTATION ISOLATION, THE TWO OBLIGATIONS SEPARATELY")
    print("=" * 78)
    print()
    print(f"  ROM {pathlib.Path(a.rom).name}, {a.frames} frames with real "
          f"confirmations")
    print()

    # ---- the write ledger, by bank -----------------------------------------
    by_bank = {}
    for bank, name, value in writes:
        by_bank.setdefault(bank, {}).setdefault(name, 0)
        by_bank[bank][name] += 1
    bank4 = by_bank.get(4, {})
    rng_writes4 = sum(v for k, v in bank4.items() if k.startswith("rng_state"))
    actor_writes4 = bank4.get("act_actor", 0)
    acted_writes4 = sum(v for k, v in bank4.items()
                        if k.startswith("cb_flags"))

    # ---- P1: no RNG consumption by the presentation ----------------------
    gen4 = gen_by_bank.get(4, 0)
    rng4 = rng_writes_by_bank.get(4, 0)
    check(1, "presentation processing consumes no combat RNG",
          gen4 == 0 and rng4 == 0 and rng_writes4 == 0,
          [f"`xorshift32_c` entries by bank: {gen_by_bank or 'none'}",
           f"`rng_state` mutations by bank: {rng_writes_by_bank or 'none'}",
           f"`rng_state` WRITES from bank 4 (hooked, not inferred): "
           f"**{rng_writes4}**",
           f"bank 4 entries **{gen4}**, bank-4 state mutations **{rng4}**",
           "the generator lives in bank 5 and is reachable from bank 4 only "
           "through a far call, which `combat_adapt.s` does not make -- a "
           "host test asserts it names no far-call symbol"])

    # ---- P2: no independent scheduler advancement ------------------------
    # The two sanctioned bank-4 writes: the stage nibble back to TURN_SELECT
    # (a release) and nothing else. A stage change from bank 4 that is NOT
    # ACTIVE -> TURN_SELECT is independent advancement.
    bad_turn = [w for w in turn_writes
                if w[0] == 4 and not ((w[1] & 0xF0) == 0x40
                                      and (w[2] & 0xF0) == 0x30)]
    ok_turn = [w for w in turn_writes if w[0] == 4 and w not in bad_turn]
    act4 = actor_writes_by_bank.get(4, 0)
    acted4 = acted_writes_by_bank.get(4, 0)
    # **A VACUITY GUARD.** If no animation ever completed, bank 4 never ran
    # the path it is allowed to write from, and "bank 4 wrote nothing" would
    # say nothing at all.
    anim_seen = 5 in phases_seen
    check(2, "presentation processing cannot independently advance the "
             "scheduler",
          not bad_turn and actor_writes4 == 0 and acted_writes4 == 0
          and anim_seen and len(ok_turn) > 0,
          [f"`cb_turn` writes by bank: "
           f"{ {w[0] for w in turn_writes} or 'none'}, "
           f"{len(turn_writes)} in total",
           f"bank-4 stage writes that are the SANCTIONED release "
           f"(ACTIVE -> TURN_SELECT): **{len(ok_turn)}**",
           f"bank-4 stage writes that are anything else: **{len(bad_turn)}** "
           f"{bad_turn[:4] if bad_turn else ''}",
           f"`act_actor` WRITES from bank 4 **{actor_writes4}** and "
           f"`cb_flags` writes **{acted_writes4}** -- hooked at the CPU's "
           f"write path, so a republication of the SAME value is counted",
           f"the full bank-4 write ledger: {bank4 or 'none'}",
           f"phases observed {sorted(phases_seen)} -- ANIM reached "
           f"**{anim_seen}**, so the completion boundary bank 4 writes from "
           f"was actually exercised",
           "publication, order consumption, round progression and ACTED are "
           "bank 5's alone; bank 4's entire authority is the completion claim "
           "and the stage release"])

    print("  RESULTS")
    print(f"    {sum(results)} of {len(results)} checks pass")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
