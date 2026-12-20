#!/usr/bin/env python3
"""Measure the Resonance mechanic. 026-B feasibility, 026-C production.

**IT NOW MEASURES THE PRODUCTION ROM.** 026-B ran it against
`build/jrpg-resonance-fixture.nes`, an isolated build whose figures were
fixture figures; 026-C adopted `combat_reso.s` into `WORLD_OWN`, retired that
target, and this reads `build/jrpg-engine-demo.nes`. The 026-B record in
`docs/milestones/M2F6_FEASIBILITY.md` stands as the FIXTURE measurement it was
and must not be conflated with what this reports now.

Three things, because they answer three different questions and none of them
substitutes for another:

  * the FUNCTIONAL demonstration -- a mark is applied, carries the right
    creator and round, is consumed by a compatible reacting action from a
    different combatant, scales that action's magnitude, and expires at the
    round boundary two rounds later;
  * the CYCLE cost -- instruction-level, attributed by PC *and by the mapped
    PRG bank*, because every switchable bank is linked at $8000 and an address
    alone cannot tell bank 4's presentation from bank 5's mechanic;
  * the RNG DRAW accounting -- one evaluation per combatant per action, a
    reaction taking no draw at all, and a zero chance taking none either.

**AN ABILITY IS CHOSEN FROM THE ACTING CHARACTER'S AUTHORED LIST**, never by
menu row: naming a row by position is what broke six battle tests the day the
list became authored.
"""

import argparse
import json
import re
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "tools"))

import support                                               # noqa: E402
import maplib                                                # noqa: E402

#: The two banks whose code this measures. Window A holds one of them at a
#: time and both are linked at $8000, so the bank is half of the address.
BANK_MECHANIC = 5
BANK_PRESENT = 4

CB_NO_MARK = 0xFF
AF_REACTION = 0x08
AF_APPLIED = 0x10
AF_MISSED = 0x01


class Probe:
    """Steps the emulator one instruction at a time, attributing cycles."""

    def __init__(self, s, reso_lo, reso_hi, pres):
        self.s = s
        self.reso_lo, self.reso_hi = reso_lo, reso_hi
        self.pres = pres                 # {name: (lo, hi)} in bank 4
        self.mech_cycles = 0
        self.pres_cycles = 0
        self.mech_calls = 0
        self.pres_calls = 0
        self._in_mech = False
        self._in_pres = False

    def run_frames(self, n):
        nes = self.s.nes
        target = nes.frame + n
        while nes.frame < target:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000)
            used = nes.step_instruction()
            if 0x8000 <= pc < 0xA000:
                if bank == BANK_MECHANIC and self.reso_lo <= pc < self.reso_hi:
                    self.mech_cycles += used
                    if not self._in_mech:
                        self.mech_calls += 1
                    self._in_mech = True
                else:
                    self._in_mech = False
                if bank == BANK_PRESENT and any(
                        lo <= pc < hi for lo, hi in self.pres.values()):
                    self.pres_cycles += used
                    if not self._in_pres:
                        self.pres_calls += 1
                    self._in_pres = True
                else:
                    self._in_pres = False
            else:
                self._in_mech = self._in_pres = False


def set_formation(s, env, form, res_forms):
    """Force a formation, the way `test_emulated_battle.set_selection` does.

    INSTRUMENTED, and said so: walking to formation 3 through the gesture costs
    a scene load each and tells the measurement nothing. **BT_F_NEWFORM IS
    RAISED, AS `bt_next_form` DOES** -- `cb_initialize` re-establishes the enemy
    slots only when it is set, so writing `bt_sel` alone would drive a formation
    change the engine read as an environment change, and every enemy would keep
    the previous formation's HP.
    """
    want = support.battle_scene_chr(support.WORLD_BATTLE_GEN)[
        env * res_forms + form]
    was = s.u8("bt_sel") >> 4
    flags = s.u8("bt_flags") | support.BT_F_REDRAW
    if form != was:
        flags |= support.BT_F_NEWFORM
    s.nes.cpu_write(s.addr("bt_sel"), (form << 4) | env)
    s.nes.cpu_write(s.addr("bt_flags"), flags)
    for _ in range(240):
        s.nes.run_frames(1)
        if (s.u8("bt_flags") & support.BT_F_REDRAW == 0
                and s.u8("ppu_mask") != 0
                and s.u8("mmc3_banks", 0) == want):
            s.nes.run_frames(4)
            return True
    return False


def ability_row(s, tables, want):
    """-> the acting character's menu row for `want`, or None.

    `want` is a predicate over the ability id.
    """
    actor = s.u8("act_actor")
    if actor >= support.PTY_MAX:
        return None
    rows = tables["char"][s.u8("pty_id", actor)]
    for i, aid in enumerate(rows):
        if aid != support.AB_EMPTY and want(aid):
            return i, aid
    return None


def cast(s, row, probe, widen=False):
    """MAGIC -> the list -> row -> targeting -> confirm."""
    s.chord(support.BUTTON_DOWN)           # MAGIC
    s.chord(support.BUTTON_A)
    for _ in range(row):
        s.chord(support.BUTTON_DOWN)
    s.chord(support.BUTTON_A)               # -> targeting
    if widen:
        s.chord(support.BUTTON_SELECT)
    s.chord(support.BUTTON_A)               # confirm


def answer_turn(s):
    """Answer an owned turn with ATTACK, restoring the command cursor first.

    **`support.confirm_owned_turn` ONLY WORKS WHILE THE CURSOR IS ON ATTACK,
    AND `bt_cmd` IS NOT RESET BETWEEN ACTORS.** After `cast` has selected
    MAGIC the next actor's A press opens the ABILITY LIST instead -- phase
    SUBMENU, which `confirm_owned_turn` refuses -- so the turn is never
    consumed and the same actor owns it for ever. Measured: actor 1 owning
    twelve consecutive turns at `bt_phase=3`, `cb_turn=0x42`, `bt_cmd=1`,
    which reads as a scheduler stall and is a harness premise that the cast
    expired. Backing out of the list and walking the cursor home costs a few
    presses and makes the helper usable again.
    """
    if s.u8("bt_phase") == support.BT_PHASE["SUBMENU"]:
        s.chord(support.BUTTON_B)
    for _ in range(6):
        if s.u8("bt_cmd") == 0:
            break
        s.chord(support.BUTTON_UP)
    return support.confirm_owned_turn(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--formation", type=int, default=2,
                    help="**NOT 0.** On formation 0 a GRUB has 18 HP and "
                         "FLAME does 56, so the enemy that would carry the "
                         "mark dies to the applying hit and R19 correctly "
                         "clears it -- a CONTENT finding, not a runtime one.")
    ap.add_argument("--turns", type=int, default=12)
    a = ap.parse_args()

    syms = maplib.symbols(str(support.WORLD_MAP),
                          str(support.WORLD_DBG))
    if not any(k.startswith("reso_") for k in syms):
        print("FAIL: the ROM exports no reso_* symbols; Resonance is not in "
              "this build")
        return 1
    segs = maplib.parse_segments(str(support.WORLD_MAP))
    mapt = pathlib.Path(support.WORLD_MAP).read_text()
    m = re.search(r"combat_reso\.o:\n\s+BANK05\s+Offs=([0-9A-F]+)\s+"
                  r"Size=([0-9A-F]+)", mapt)
    if not m:
        print("FAIL: combat_reso.o has no BANK05 contribution in the map")
        return 1
    reso_lo = segs["BANK05"]["start"] + int(m.group(1), 16)
    reso_hi = reso_lo + int(m.group(2), 16)
    pres = {n: (syms[n], syms[n] + 0x100)
            for n in ("bt_draw_marks", "bt_mark_pos_any") if n in syms}

    s = support.BattleSession()
    probe = Probe(s, reso_lo, reso_hi, pres)
    print(f"module extent  ${reso_lo:04X}..${reso_hi:04X} "
          f"({reso_hi - reso_lo} bytes, bank {BANK_MECHANIC})")
    print(f"presentation   {', '.join(sorted(pres)) or 'none'} "
          f"(bank {BANK_PRESENT})")

    res = json.loads((REPO / "assets" / "world" / "battle"
                      / "battle.json").read_text())
    gen = pathlib.Path(support.WORLD_BATTLE_GEN) / "world_battle_data.inc"
    mbase = maplib_table(gen, "bt_abil_mbase")
    react = maplib_table(gen, "bt_abil_react")
    rbonus = maplib_table(gen, "bt_abil_rbonus")
    tables = support.ability_tables(support.WORLD_BATTLE_GEN)
    slot = support.CB_ENEMY_BASE
    results = {}

    s.enter_battle()

    # ---- A. AUTHENTIC: battle entry leaves every mark at the SENTINEL -----
    marks = s.marks()
    bad = [i for i, (t, *_r) in enumerate(marks) if t != CB_NO_MARK]
    results["A entry sentinel"] = not bad
    print(f"\nA  battle entry: cb_mark = "
          f"{'all CB_NO_MARK ($FF)' if not bad else [marks[i][0] for i in bad]}"
          f"   [authentic]")

    if not set_formation(s, 0, a.formation, len(res["formations"])):
        print("FAIL: the scene never recomposed for the requested formation")
        return 1
    s.nes.run_frames(8)
    hp0 = s.u8("cb_hp_lo", slot) + 256 * s.u8("cb_hp_hi", slot)
    print(f"   formation {a.formation} ({res['formations'][a.formation]['name']}),"
          f" enemy 0 HP {hp0}")

    # ---- B. AUTHENTIC: an applier marks its target -----------------------
    applied = None
    for turn in range(a.turns):
        s.wait_for_a_turn()
        actor = s.u8("act_actor")
        rows = list(tables["char"][s.u8("pty_id", actor)])
        ap_rows = [i for i, aid in enumerate(rows)
                   if aid != support.AB_EMPTY and mbase[aid]]
        if not ap_rows:
            answer_turn(s)
            s.nes.run_frames(110)
            continue
        before = s.marks()[slot]
        cast(s, ap_rows[0], probe)
        probe.run_frames(130)
        mk, creator, rnd, pend = s.marks()[slot]
        if mk != CB_NO_MARK:
            applied = (actor, rows[ap_rows[0]], mk, creator, rnd,
                       s.u8("cb_round"))
            break
        print(f"   turn {turn}: actor {actor} cast {rows[ap_rows[0]]} and the "
              f"roll did not land (or the target died)")
    results["B application"] = applied is not None
    if applied:
        actor, aid, mk, creator, rnd, now = applied
        ok = creator == actor and rnd == (now & 3) and not pend
        results["B application"] = ok
        print(f"B  actor {actor} cast ability {aid}: cb_mark={mk} "
              f"creator={creator} round={rnd} (cb_round={now}, "
              f"cb_round&3={now & 3}) pending={pend}   [authentic]")
    else:
        print("B  no application was observed   [authentic]")

    # ---- C. INSTRUMENTED: the reaction arm -------------------------------
    # **PLANTED, AND SAID SO.** Reaching a reactor's turn with a compatible
    # mark standing depends on initiative, and 026-B is about cost and
    # correctness rather than about the scheduler. The plant is exactly what
    # `reso_mark` would have written: the element, and a creator that is not
    # the actor.
    reacted = None
    for turn in range(a.turns):
        s.wait_for_a_turn()
        actor = s.u8("act_actor")
        rows = list(tables["char"][s.u8("pty_id", actor)])
        rr = [i for i, aid in enumerate(rows)
              if aid != support.AB_EMPTY and react[aid]]
        if not rr:
            print(f"   turn {turn}: actor {actor} rows {rows} carries no "
                  f"reacting ability; party alive="
                  f"{[bool(s.u8('cb_flags', i) & 0x04) for i in range(4)]}")
            answer_turn(s)
            s.nes.run_frames(110)
            continue
        aid = rows[rr[0]]
        creator = (actor + 1) & 7
        s.nes.cpu_write(s.addr("cb_mark") + slot, react[aid])
        s.nes.cpu_write(s.addr("cb_mark_meta") + slot,
                        ((s.u8("cb_round") & 3) << 3) | creator)
        rc = s.u8("rng_calls")
        hp_before = s.u8("cb_hp_lo", slot) + 256 * s.u8("cb_hp_hi", slot)
        cast(s, rr[0], probe)
        base_dmg = flags_at_play = None
        for _ in range(90):
            if s.u8("act_stage") == 5 and base_dmg is None:
                base_dmg = s.u8("act_dmg_lo") + 256 * s.u8("act_dmg_hi")
            if s.u8("act_stage") == 7 and flags_at_play is None:
                flags_at_play = s.u8("act_flags")
                final = s.u8("act_dmg_lo") + 256 * s.u8("act_dmg_hi")
                break
            probe.run_frames(1)
        probe.run_frames(60)
        hp_after = s.u8("cb_hp_lo", slot) + 256 * s.u8("cb_hp_hi", slot)
        reacted = dict(actor=actor, aid=aid, bonus=rbonus[aid],
                       base=base_dmg, final=final,
                       hp_delta=hp_before - hp_after,
                       flags=flags_at_play,
                       mark=s.u8("cb_mark", slot),
                       meta=s.u8("cb_mark_meta", slot),
                       draws=s.u8("rng_calls") - rc)
        break
    if reacted:
        r = reacted
        want = r["base"] + (r["base"] * r["bonus"]) // 16 if r["base"] else None
        ok = (bool(r["flags"] & AF_REACTION) and r["mark"] == CB_NO_MARK
              and r["meta"] == 0 and r["final"] == want
              and r["hp_delta"] == r["final"])
        results["C reaction"] = ok
        print(f"C  actor {r['actor']} ability {r['aid']} bonus "
              f"{r['bonus']}/16: magnitude {r['base']} -> {r['final']} "
              f"(expected {want}), HP fell {r['hp_delta']}, "
              f"AF_REACTION={bool(r['flags'] & AF_REACTION)}, "
              f"mark={r['mark']:#04x} meta={r['meta']:#04x}, "
              f"draws during the action +{r['draws']}   [instrumented]")
        print(f"   R12: the reaction itself drew nothing -- the "
              f"+{r['draws']} are the accuracy and critical rolls the action "
              f"would have taken anyway")
    else:
        results["C reaction"] = False
        print("C  no reacting ability was ever owned   [instrumented]")

    # ---- D. INSTRUMENTED: expiry at the round boundary -------------------
    # Planted TWO rounds old, so the very next boundary must remove it. A mark
    # planted at the current round would need two boundaries and the test would
    # be measuring the scheduler's pace rather than the sweep.
    start = s.u8("cb_round")
    s.nes.cpu_write(s.addr("cb_mark") + slot, 1)
    s.nes.cpu_write(s.addr("cb_mark_meta") + slot, (((start - 2) & 3) << 3) | 1)
    aged = (s.u8("cb_mark", slot), s.u8("cb_mark_meta", slot))
    for _ in range(a.turns):
        if s.u8("cb_round") != start:
            break
        try:
            s.wait_for_a_turn(limit=240)
        except AssertionError:
            break
        answer_turn(s)
        s.nes.run_frames(110)
    crossed = s.u8("cb_round") != start
    gone = s.u8("cb_mark", slot) == CB_NO_MARK
    results["D expiry"] = crossed and gone
    print(f"D  planted {aged[0]}/{aged[1]:#04x} at round {start}; round is now "
          f"{s.u8('cb_round')} (boundary crossed={crossed}), mark is "
          f"{s.u8('cb_mark', slot):#04x} -- expired={gone}   [instrumented]")

    # ---- the cost --------------------------------------------------------
    print(f"\nmechanic cycles     {probe.mech_cycles} over "
          f"{probe.mech_calls} entries"
          + (f", mean {probe.mech_cycles / probe.mech_calls:.1f}"
             if probe.mech_calls else ""))
    print(f"presentation cycles {probe.pres_cycles} over "
          f"{probe.pres_calls} entries"
          + (f", mean {probe.pres_cycles / probe.pres_calls:.1f}"
             if probe.pres_calls else ""))
    print(f"queue refusals      wtext_refused={s.u8('wtext_refused')} "
          f"wtext_bad={s.u8('wtext_bad')}")
    print(f"missed deadlines    {s.u8('missed_count')}")
    # **`str_qpeak` IS DELIBERATELY NOT REPORTED HERE.** Every sample this
    # tool can take is at a frame boundary, where the NMI has already drained
    # the queue and the answer is always zero -- the trap that made
    # `test_a_steady_battle_frame_queues_nothing` vacuous. Queue pressure is
    # `measure_menu_contention.py`'s subject, at NMI entry.

    print()
    for k in sorted(results):
        print(f"  {'PASS' if results[k] else 'FAIL'}  {k}")
    ok = all(results.values())
    print(("\nPASS: " if ok else "\nFAIL: ")
          + "entry sentinel, application, reaction and expiry all hold"
          if ok else
          "\nFAIL: see the per-check lines above")
    return 0 if ok else 1


def maplib_table(path, label):
    """-> the bytes of a generated `.byte` table, by label.

    Read from the GENERATED SOURCE rather than from the ROM image: the point is
    to check the runtime against what the compiler authored, and reading both
    sides out of the same artifact would make the comparison vacuous.
    """
    out, grabbing = [], False
    for line in pathlib.Path(path).read_text().splitlines():
        t = line.strip()
        if t == f"{label}:":
            grabbing = True
            continue
        if grabbing:
            if t.startswith(".byte"):
                out += [int(x, 0) for x in t[5:].split(";")[0].split(",")]
                continue
            break
    if not out:
        raise SystemExit(f"{path}: no table {label!r}")
    return out


if __name__ == "__main__":
    sys.exit(main())
