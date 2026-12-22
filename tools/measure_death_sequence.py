#!/usr/bin/env python3
"""027-R2 §6: the enemy defeat sequence, frame by frame, from the SCREEN.

    python3 -I tools/measure_death_sequence.py [--out DIR] [--rom NAME]

**COMBATANT FLAGS AND INTERNAL TIMERS ALONE ARE INSUFFICIENT**, which the
delegation says and which this project has paid for twice: 027-C's premature
removal was invisible to every state oracle because every flag was correct and
only the TIMING was wrong, and F7-PRES-001 was invisible again because the
reaction and the removal had become one event. So every row here classifies
each enemy from the BATTLEFIELD'S OWN TILES -- composited, blank, or partially
dissolved -- and prints it against the presentation state the engine
publishes.

Four scenarios, which are the four §6 asks for:

    nonlethal   an attack a creature survives
    lethal      an attack that kills one, beside survivors
    group       one group attack with a mixture of outcomes
    victory     the last creature's defeat, and the announcement after it

The drive is AUTHENTIC: every action is a controller press through
`support`'s own helpers and nothing is injected, with one exception stated
where it is used -- the group scenario needs a formation whose content can
produce a mixed outcome and reaches it with the real `B` held + `SELECT`
gesture.

`C` composited, `B` blank, `~` partially dissolved, `?` an unexpected tile.
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
import support                                            # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]


class Run:
    def __init__(self):
        self.s = support.BattleSession()
        self.s.enter_battle()
        self.scene, self.env_tiles, self.ranges = support.battle_scene_tables()
        sel = self.s.u8("bt_sel")
        self.env, self.form = sel & 0x0F, sel >> 4
        self.n = len(self.ranges[self.form])

    def states(self):
        return support.battle_enemy_states(
            self.s, self.scene, self.env_tiles, self.ranges,
            self.env, self.form)

    def alive(self):
        return [bool(self.s.u8("cb_flags", support.CB_ENEMY_BASE + i)
                     & support.CB_F_ALIVE) for i in range(self.n)]

    def attack(self):
        """One authentic party ATTACK, cursor walked home first."""
        for _ in range(8):
            if self.s.u8("bt_cmd") == 0:
                break
            self.s.chord(support.BUTTON_UP)
        self.s.chord(support.BUTTON_A)
        self.s.chord(support.BUTTON_A)

    def record(self, frames):
        rows = []
        for f in range(frames):
            if self.s.u8("bt_phase") == support.BT_PHASE["EXIT"]:
                break
            self.s.nes.run_frames(1)
            rows.append({
                "frame": f + 1,
                "phase": self.s.u8("bt_phase"),
                "anm_kind": self.s.u8("anm_kind"),
                "anm_timer": self.s.u8("anm_timer"),
                "states": "".join(self.states()),
                "line": support.battle_message_line(self.s) or "",
            })
        return rows


def collapse(rows):
    """Only the frames on which something visible or latched changed."""
    out, prev = [], None
    for r in rows:
        key = (r["phase"], r["anm_kind"] != 0, r["states"], r["line"])
        if key != prev:
            out.append(r)
            prev = key
    return out


def scenario_single(want_lethal):
    """-> (rows, note). Drives attacks until one lands with the wanted
    lethality, recording that action's whole window."""
    r = Run()
    for _ in range(12):
        r.s.wait_for_a_turn(limit=400)
        before = r.alive()
        if not any(before):
            return [], "every creature was already defeated"
        r.attack()
        rows = r.record(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                        + support.BT_DEATH_FRAMES + 64)
        killed = [i for i in range(r.n) if before[i] and not r.alive()[i]]
        if bool(killed) == want_lethal:
            which = killed[0] if killed else None
            return rows, (f"victim {which}" if want_lethal
                          else "the creature survived")
    return [], "the wanted outcome was not reached inside the budget"


def scenario_group():
    """One group attack with a MIXTURE of outcomes, on MIXED."""
    r = Run()
    for _ in range(6):
        if r.form == 1:
            break
        r.s.chord(support.BUTTON_B | support.BUTTON_SELECT)
        r.s.nes.run_frames(40)
        sel = r.s.u8("bt_sel")
        r.env, r.form = sel & 0x0F, sel >> 4
        r.n = len(r.ranges[r.form])
    if r.form != 1:
        return [], "the formation gesture never reached MIXED"
    tabs = support.ability_tables()
    for _ in range(10):
        r.s.wait_for_a_turn(limit=400)
        actor = r.s.u8("act_actor")
        if actor == support.CB_EMPTY or actor >= support.PTY_MAX:
            r.s.nes.run_frames(8)
            continue
        char = r.s.u8("pty_id", actor)
        pos = support.submenu_row_matching(
            char, lambda a, tt: tt["tmode"][a] == support.TM_ALL_FOES)
        if pos is None:
            support.battle_move_to_command(r.s, support.BT_CMD["DEFEND"])
            r.s.chord(support.BUTTON_A)
            r.s.nes.run_frames(support.BT_ANIM_FRAMES
                               + support.BT_READ_FRAMES + 8)
            continue
        aid = support.ability_at_menu_position(char, pos)
        if tabs["ckind"][aid] == support.CK_MP:
            have = (r.s.u8("cb_mp_lo", actor)
                    + 256 * r.s.u8("cb_mp_hi", actor))
            if have < tabs["camt"][aid]:
                return [], "the caster can no longer afford the group attack"
        before = r.alive()
        support.battle_cast_row(r.s, pos[1], pos[0])
        rows = r.record(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                        + support.BT_DEATH_FRAMES + 64)
        after = r.alive()
        killed = [i for i in range(r.n) if before[i] and not after[i]]
        lived = [i for i in range(r.n) if before[i] and after[i]]
        if killed and lived:
            return rows, f"casualties {killed}, survivors {lived}"
    return [], "the authored magnitudes produced no mixed outcome"


def scenario_victory():
    """The final creature's defeat, and the announcement after it."""
    r = Run()
    rows = []
    for _ in range(16):
        if not any(r.alive()):
            break
        try:
            r.s.wait_for_a_turn(limit=400)
        except AssertionError:
            break
        r.attack()
        rows = r.record(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES
                        + support.BT_DEATH_FRAMES + 120)
        if any("VICTORY" in x["line"] for x in rows):
            return rows, "the last creature, then the announcement"
    return rows, "VICTORY was not reached inside the budget"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evidence/m2f7r2/death-sequence")
    a = ap.parse_args()
    out = REPO / a.out
    out.mkdir(parents=True, exist_ok=True)

    work = {
        "nonlethal": lambda: scenario_single(False),
        "lethal": lambda: scenario_single(True),
        "group": scenario_group,
        "victory": scenario_victory,
    }
    report, bad = {}, 0
    for name, fn in work.items():
        rows, note = fn()
        report[name] = {"note": note, "frames": len(rows),
                        "changes": collapse(rows)}
        lines = [f"# {name} -- {note}", "",
                 "frame phase kind timer states  message", "-" * 52]
        for r in collapse(rows):
            lines.append(f"{r['frame']:5d} {r['phase']:5d} {r['anm_kind']:4d} "
                         f"{r['anm_timer']:5d} {r['states']:7s} {r['line']}")
        (out / f"{name}.txt").write_text("\n".join(lines) + "\n")
        print(f"{name:<10} {len(rows):4d} frames, "
              f"{len(collapse(rows)):3d} changes -- {note}")
        if not rows:
            bad += 1
    (out / "sequences.json").write_text(json.dumps(report, indent=1) + "\n")
    print(f"written to {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
