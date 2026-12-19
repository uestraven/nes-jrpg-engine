#!/usr/bin/env python3
"""F5-PRES-001: how many enemies a group ability DAMAGES against how many REACT.

    python3 -I tools/measure_group_reactions.py [--rom NAME]

**THE FINDING IS ABOUT PRESENTATION, SO THE TWO COUNTS MUST BE TAKEN
SEPARATELY AND COMPARED.** Damage is `cb_hp_*` falling; a reaction is
`bt_ehit` naming an enemy and its composited tiles leaving the screen. A tool
that counted only one of them could not tell "the ability hit one enemy" from
"the ability hit four and one reacted", and those are completely different
defects.

It also measures the VRAM cost of blanking and repainting every struck enemy
at once, because that is what decides whether the finding's preferred remedy --
simultaneous reactions -- is possible at all. The budget is 84 bytes a frame
and `stream_queue_bytes` refuses a command WHOLE rather than truncating it.

INSTRUMENTED. The ability is published directly rather than chosen through the
menu, because the acting character is whoever initiative granted the turn and
a group ability has to be reached regardless of which list that is. No claim
here describes unmodified gameplay.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))

import support                                           # noqa: E402

CB_ENEMY_BASE, CB_ENEMY_MAX, CB_EMPTY = 4, 4, 0xFF
LIVE, ALIVE = 0x01, 0x04
BT_NO_MARK = 0xFF
BT_CMD_MAGIC, BT_CMD_SKILL = 1, 2
ACT_STAGE_REQ = 1
Q_BUDGET_WORLD = 84


def hp(s, i):
    return s.u8("cb_hp_lo", i) | (s.u8("cb_hp_hi", i) << 8)


def poke(s, name, off, val):
    s.nes.ram[(s.addr(name) + off) & 0x07FF] = val


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--formation", type=int, default=0)
    ap.add_argument("--frames", type=int, default=400)
    args = ap.parse_args(argv[1:])

    tables = support.ability_tables()
    group = [i for i in range(len(tables["kind"]))
             if tables["tmode"][i] == 3]            # TM_ALL_FOES
    if not group:
        print("no authored ability targets all foes")
        return 1
    spell = group[0]

    s = support.BattleSession()
    s.enter_battle()
    s.wait_for_a_turn()

    present = [i for i in range(CB_ENEMY_BASE, CB_ENEMY_BASE + CB_ENEMY_MAX)
               if s.u8("cb_flags", i) & LIVE]
    print(f"formation {args.formation}: {len(present)} enemy slot(s) present "
          f"-- {present}")

    actor = s.u8("act_actor")
    poke(s, "cb_emag", actor, 40)
    poke(s, "cb_eagi", actor, 99)
    for i in present:
        poke(s, "cb_eagi", i, 1)
        poke(s, "cb_hp_lo", i, 0xFF)
        poke(s, "cb_hp_hi", i, 0x03)               # 1023, so none can die
        poke(s, "cb_eres", i, 0)
    poke(s, "cb_mp_lo", actor, 99)
    poke(s, "cb_mp_hi", actor, 0)

    before = {i: hp(s, i) for i in present}
    poke(s, "act_ability", 0, spell)
    poke(s, "act_kind", 0,
         BT_CMD_MAGIC if tables["kind"][spell] == 1 else BT_CMD_SKILL)
    poke(s, "act_target", 0, present[0])
    # **BT_F_ALL IS THE PLAYER'S CHOICE AND `tseq_build` READS IT.** Without
    # it a group-capable ability resolves against one target, which would make
    # this tool measure the single-target case and report the finding as
    # absent.
    poke(s, "bt_flags", 0, s.u8("bt_flags") | 0x02)
    poke(s, "act_stage", 0, ACT_STAGE_REQ)

    # **THE ORACLE IS THE SCREEN, NOT THE STATE BYTE, AND THE FIRST VERSION
    # OF THIS TOOL GOT THAT WRONG TWICE OVER.** It read `bt_ehit` as an INDEX,
    # which it was before F5-PRES-001 and is not now -- a mask of all four
    # reads as 15, which the bound rejected, while a mask of 1 or 2 read as
    # "enemy 1" and "enemy 2". So it reported 3 of 4 reacting on a build where
    # the state was correct. What the Executive sees is whether an enemy's
    # composited tiles LEAVE THE SCREEN, so that is what is counted, from
    # `support.battle_enemy_states` -- the one definition the animation
    # measurement and the engine's own oracle already share.
    scene, env_tiles, ranges = support.battle_scene_tables()
    env = s.u8("bt_sel") & 0x0F
    form = s.u8("bt_sel") >> 4
    blanked, peak, mask_seen = set(), 0, 0
    for _ in range(args.frames):
        s.nes.run_frames(1)
        mask_seen |= s.u8("bt_ehit")
        states = support.battle_enemy_states(s, scene, env_tiles, ranges,
                                             env, form)
        for i, st in enumerate(states):
            if st in ("B", "~"):
                blanked.add(CB_ENEMY_BASE + i)
        peak = max(peak, s.u8("ppubuf_len"))
        if s.u8("act_stage") == 0 and s.u8("act_committed") == 0 \
                and s.u8("anm_kind") == 0:
            break
    reacted = blanked

    damaged = {i for i in present if hp(s, i) < before[i]}
    print()
    print(f"ability            {spell} (all foes)")
    print(f"enemies DAMAGED    {len(damaged)}  {sorted(damaged)}")
    print(f"enemies REACTED    {len(reacted)}  {sorted(reacted)}")
    print(f"damaged, no react  {sorted(damaged - reacted)}")
    print(f"queue peak seen    {peak} of {Q_BUDGET_WORLD}")
    print(f"bt_ehit mask seen  0b{mask_seen:04b}")

    # ---- what a simultaneous reaction would cost -------------------------
    # The painter writes each composited cell of its subject: a blank is one
    # byte per cell plus the 4-byte command header, and a repaint the same.
    # `support.battle_scene_tables` is the ONE definition of which cells
    # belong to which enemy, and the measurement tool and the oracle share it
    # for the reason this project has learned four times.
    cells = ranges.get(form)
    print()
    if cells:
        per = [n for (_off, n) in cells] if isinstance(cells[0], tuple) \
            else list(cells)
        print(f"composited cells per enemy, formation {form}: {per}")
        blank = [n + 4 for n in per]
        print(f"blank cost per enemy (payload + header): {blank}")
        print(f"ALL AT ONCE: {sum(blank)} bytes to blank, "
              f"{sum(blank)} to repaint, against a {Q_BUDGET_WORLD}-byte "
              f"frame budget")
        if sum(blank) > Q_BUDGET_WORLD:
            print(f"  -> SIMULTANEOUS IS IMPOSSIBLE in one frame: "
                  f"{sum(blank)} > {Q_BUDGET_WORLD}, and "
                  f"`stream_queue_bytes` refuses a command WHOLE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
