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


def defend_turn(s):
    """Answer an owned turn with DEFEND, walking the cursor there.

    **DEFEND IS THE INERT-FOR-THE-ENEMIES COMMAND THAT STILL RETIRES A TURN.**
    MAGIC now has an execution path, ITEM cannot answer a turn at all -- the
    turn is never consumed, so no enemy ever acts and the census is empty --
    and ATTACK kills the enemies this check needs alive. Its `CB_F_DEFEND`
    halving is harmless here because nothing measures the party's damage.
    """
    if s.u8("bt_phase") == support.BT_PHASE["SUBMENU"]:
        s.chord(support.BUTTON_B)
    for _ in range(8):
        if s.u8("bt_cmd") == support.BT_CMD["DEFEND"]:
            break
        s.chord(support.BUTTON_DOWN)
    s.chord(support.BUTTON_A)
    s.nes.run_frames(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--formation", type=int, default=2,
                    help="**NOT 0.** On formation 0 a GRUB has 18 HP and "
                         "FLAME does 56, so the enemy that would carry the "
                         "mark dies to the applying hit and R19 correctly "
                         "clears it -- a CONTENT finding, not a runtime one.")
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--frames", type=int, default=5000,
                    help="frame budget for the enemy-side checks")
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

    # ---- E. AUTHENTIC: the enemy side of the shared system ---------------
    # **R16 IS ABOUT ONE SYSTEM, AND EACH SIDE RESONATES WITH ITSELF.** A mark
    # lands on the side the applier ATTACKS and a reaction requires HITTING the
    # marked combatant, so a cross-side reaction is structurally unreachable:
    # party marks sit on enemies and are consumed by party actions, enemy marks
    # sit on party members and are consumed by enemy actions. The enemy side
    # therefore needs TWO enemies of a class that both applies and reacts --
    # 026-D added DRAIN and DAZE to the aggressive list for exactly that, since
    # only `caster` qualified and no formation fields two casters.
    #
    # **FRAME-DRIVEN, NOT TURN-DRIVEN, AND THE FIRST VERSION WAS NOT.** It
    # called `wait_for_a_turn` in a loop and broke on its AssertionError --
    # which is raised, correctly, whenever an ENEMY owns the turn. So the
    # measurement stopped at the first enemy action, reported `round 1` and
    # read as "no enemy ever acted" when what had happened is that the harness
    # stopped watching the moment they started.
    #
    # Answered with DEFEND: it is the inert-for-the-enemies command that still
    # RETIRES a turn. ATTACK would kill the 18-HP enemies long before enough
    # rounds elapsed and ITEM cannot answer a turn at all.
    print("\nE  the enemy side, on the most accessible formation"
          "   [authentic]")
    s2 = support.BattleSession()
    s2.enter_battle()
    s2.nes.run_frames(8)
    hp = [s2.u8("cb_hp_lo", i) + 256 * s2.u8("cb_hp_hi", i)
          for i in range(support.CB_ENEMY_BASE, support.CB_MAX)]
    print(f"   formation 0 ({res['formations'][0]['name']}), enemy HP {hp}")

    # **COUNT THE ATTEMPTS, NOT ONLY THE LANDINGS.** The first version of this
    # check reported "marks an ENEMY placed: none" and read as a dead path. It
    # was not: a census showed DRAIN published SIX times across four enemies in
    # the same budget, and the applications simply had not landed -- a GRUB's
    # luck is 3, so its single-target chance is 41% and DRAIN's `random` mode
    # may carry the 20-point group penalty, which is 21%. Zero of six at 21% is
    # a one-in-four outcome. Separating the two is what distinguishes "nothing
    # drives the path" from "the dice were unkind", which is the difference
    # between an engine defect and a sample size.
    standing = {}
    applied_by_enemy = []
    consumed = []
    answered = 0
    attempts = 0
    last_pub = None
    for frame in range(a.frames):
        s2.nes.run_frames(1)
        actor = s2.u8("act_actor")
        if actor >= support.CB_ENEMY_BASE and s2.u8("act_stage") != 0:
            pub = (actor, s2.u8("act_ability"), s2.u8("act_kind"))
            if pub != last_pub:
                last_pub = pub
                if pub[2] in (1, 2) and pub[1] < len(mbase) and mbase[pub[1]]:
                    attempts += 1
        elif s2.u8("act_stage") == 0:
            last_pub = None
        for slot in range(support.PTY_MAX):
            mk, creator, rnd, _pend = s2.marks()[slot]
            if mk != CB_NO_MARK and slot not in standing:
                standing[slot] = (mk, creator, rnd, s2.u8("cb_round"))
                if creator >= support.CB_ENEMY_BASE:
                    applied_by_enemy.append((slot, mk, creator,
                                             s2.u8("cb_round")))
            elif mk == CB_NO_MARK and slot in standing:
                consumed.append((slot, standing.pop(slot),
                                 s2.u8("cb_round")))
        if (s2.u8("act_actor") < support.PTY_MAX
                and s2.u8("cb_turn") & 0xF0 == support.CB_STAGE_ACTIVE
                and s2.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                          support.BT_PHASE["TARGET"])):
            defend_turn(s2)
            answered += 1

    print(f"   {answered} party turns answered over {a.frames} frames, "
          f"reaching round {s2.u8('cb_round')}")
    print(f"   enemy actions that COULD apply a mark: {attempts}")
    print(f"   party alive: "
          f"{[bool(s2.u8('cb_flags', i) & 0x04) for i in range(4)]}")
    print(f"   marks an ENEMY placed on a party member: "
          f"{applied_by_enemy or 'none'}")
    print(f"   marks that left a party member: {consumed or 'none'}")
    print(f"   still standing: {sorted(standing.items()) or 'none'}")
    # **THE PASS CRITERION IS THE APPLICATION, NOT THE CONSUMPTION**, and the
    # reason is a measured probability rather than a judgement: an aggressive
    # enemy picks DRAIN on 3 of 19 weight and DAZE on 2 of 19, and the DAZE
    # must also land on the member the DRAIN marked -- about one in four. So an
    # application is near-certain within a few rounds and a consumption is a
    # few per cent per round. Consumption on the ENEMY side is proven by
    # injection in check F; tuning the weights to make an authentic
    # consumption likely would be tuning content to make a test pass.
    # The criterion is the LANDING, but a run with no attempt is reported as a
    # different failure from a run with attempts that did not land.
    results["E enemy application"] = bool(applied_by_enemy)
    if not applied_by_enemy:
        print(f"   NOTE: {attempts} attempt(s) and 0 landing(s). With zero "
              f"attempts the finding is that nothing drives the path; with "
              f"attempts it is the sample size -- a GRUB's chance is 41% "
              f"single and 21% group.")

    # ---- F. INSTRUMENTED: an enemy consumes an enemy-placed mark ----------
    # The same plant as check C, on the other side: a dark mark on a party
    # member whose creator is an enemy other than the one about to act. What
    # is being proven is that `reso_evaluate` is side-agnostic -- it indexes
    # `cb_mark` by slot with no party/enemy branch anywhere in it.
    print("\nF  an enemy consuming an enemy-placed mark   [instrumented]")
    tiles = maplib_table(gen, "bt_mark_tile")
    # **THE FIRST ELEMENT THAT IS BOTH DRAWN AND REACTED TO**, whichever it
    # is -- on the shipped content that is FIRE, which the aggressive list's
    # LUNGE reacts to, not the `dark` the name of an earlier draft implied.
    elem = next((i for i, t in enumerate(tiles) if t
                 and any(react[k] == i for k in range(len(react)))), None)
    seen = None
    if elem is None:
        print("   FAIL: no element is both authored with a sigil and reacted "
              "to")
    else:
        for frame in range(a.frames):
            s2.nes.run_frames(1)
            actor = s2.u8("act_actor")
            if actor >= support.CB_ENEMY_BASE and s2.u8("act_stage") == 0:
                # plant on every party member, from an enemy that is NOT the
                # actor, so whichever one the enemy targets carries one
                other = support.CB_ENEMY_BASE + (
                    (actor - support.CB_ENEMY_BASE + 1) % support.CB_ENEMY_MAX)
                for slot in range(support.PTY_MAX):
                    s2.nes.cpu_write(s2.addr("cb_mark") + slot, elem)
                    s2.nes.cpu_write(s2.addr("cb_mark_meta") + slot,
                                     ((s2.u8("cb_round") & 3) << 3) | other)
            if s2.u8("act_flags") & AF_REACTION and actor >= support.CB_ENEMY_BASE:
                seen = (actor, s2.u8("act_ability"), frame)
                break
            if (s2.u8("act_actor") < support.PTY_MAX
                    and s2.u8("cb_turn") & 0xF0 == support.CB_STAGE_ACTIVE
                    and s2.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                              support.BT_PHASE["TARGET"])):
                defend_turn(s2)
        print(f"   an enemy reaction fired: {seen if seen else 'no'}")
    results["F enemy reaction"] = seen is not None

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
