#!/usr/bin/env python3
"""F5-PRES-002: the frame trace the delegation asks for.

    python3 -I tools/trace_group_sequence.py [--rom NAME] [--group|--single]

Drives a real action THROUGH THE MENU -- no injected request -- and logs, per
frame: the phase, the actor's pose, the resolver's stage and flags, the
reaction countdown, the struck set, and what each enemy's composited tiles
actually show. The three events the delegation wants identified are read off
that: attack-animation onset, damage-reaction onset, action completion.

AUTHENTIC apart from pinning the actor's statistics so the action cannot miss
-- a miss produces no reaction at all and would make the trace say nothing
about ordering.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))

import support                                           # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN,           # noqa: E402
                        BUTTON_SELECT)

PHASES = {0: "OFF", 1: "ENTER", 2: "MENU", 3: "SUB", 4: "TARGET",
          5: "ANIM", 6: "EXIT"}
POSES = {0: "idle_a", 1: "idle_b", 2: "WALK", 3: "ATTACK", 4: "CAST",
         5: "defend", 6: "hurt", 7: "weak", 8: "ko", 9: "victory"}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--single", action="store_true")
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--gen", default="generated")
    a = ap.parse_args(argv[1:])

    gen = support.BUILD / a.gen
    s = support.BattleSession()
    s.enter_battle()
    s.wait_for_a_turn()
    scene, env_tiles, ranges = support.battle_scene_tables(gen)
    t = support.ability_tables(gen)

    actor = s.u8("act_actor")
    # Pin accuracy and magnitude: a miss produces no reaction, and this trace
    # is about ORDER rather than about whether a roll landed.
    for n, v in (("cb_eatk", 60), ("cb_emag", 60), ("cb_elck", 0)):
        s.nes.ram[(s.addr(n) + actor) & 0x07FF] = v
    for i in range(4, 8):
        if s.u8("cb_flags", i) & 0x01:
            s.nes.ram[(s.addr("cb_hp_lo") + i) & 0x07FF] = 0xFF
            s.nes.ram[(s.addr("cb_hp_hi") + i) & 0x07FF] = 0x03
            s.nes.ram[(s.addr("cb_edef") + i) & 0x07FF] = 0
            s.nes.ram[(s.addr("cb_eres") + i) & 0x07FF] = 0
            s.nes.ram[(s.addr("cb_eagi") + i) & 0x07FF] = 1

    if a.single:
        s.chord(BUTTON_A)                     # ATTACK -> targeting
        label = "SINGLE-TARGET ATTACK"
    else:
        rows = t["char"][s.u8("pty_id", actor)]
        grp = [i for i, aid in enumerate(rows)
               if aid != support.AB_EMPTY
               and t["tmode"][aid] == support.TM_ALL_FOES]
        if not grp:
            print("the acting character carries no all-foes ability")
            return 1
        s.chord(BUTTON_DOWN)                  # MAGIC
        s.chord(BUTTON_A)                     # the ability list
        for _ in range(grp[0]):
            s.chord(BUTTON_DOWN)
        s.chord(BUTTON_A)                     # choose it -> targeting
        s.chord(BUTTON_SELECT)                # widen to ALL
        label = "GROUP-TARGET ABILITY"

    print(f"==== {label} ====")
    print("the confirmation is the frame marked CONFIRM")
    print()
    print(" f  phase pose    stage flags ehit qwhich kind timer  enemies")

    sel = s.u8("bt_sel")
    env, form = sel & 0x0F, sel >> 4
    events = {}
    s.nes.set_buttons(0, BUTTON_A)            # confirm
    s.nes.run_frames(2)
    s.nes.set_buttons(0, 0)
    for f in range(a.frames):
        st = support.battle_enemy_states(s, scene, env_tiles, ranges,
                                         env, form)
        ph = s.u8("bt_phase")
        pose = s.u8("bt_pose", actor) if actor < 4 else 0
        line = (f"{f:3d}  {PHASES.get(ph, ph):5} {POSES.get(pose, pose):7}"
                f" {s.u8('act_stage'):5} {s.u8('act_flags'):5X}"
                f" {s.u8('bt_ehit'):4X} {s.u8('q_which'):6X}"
                f" {s.u8('anm_kind'):4} {s.u8('anm_timer'):5}"
                f"  {''.join(st)}")
        print(line)
        if ph == 5 and "anim" not in events:
            events["anim"] = f
        if s.u8("anm_kind") == 1 and "react" not in events:
            events["react"] = f
        if "B" in st and "blank" not in events:
            events["blank"] = f
        if events.get("anim") is not None and ph == 2 \
                and s.u8("act_stage") == 0 and "done" not in events:
            events["done"] = f
        s.nes.run_frames(1)

    print()
    print("  attack animation onset (phase ANIM)   frame "
          f"{events.get('anim', 'NEVER')}")
    print("  damage reaction onset  (anm_kind 1)   frame "
          f"{events.get('react', 'NEVER')}")
    print("  first blanked enemy on screen         frame "
          f"{events.get('blank', 'NEVER')}")
    print("  action completion      (stage 0, MENU) frame "
          f"{events.get('done', 'not within the window')}")
    anim, react = events.get("anim"), events.get("react")
    ok = anim is not None and react is not None and anim < react
    print()
    print(f"VERDICT: {'PASS -- the animation precedes the reaction' if ok else 'FAIL -- the reaction does not follow the animation'}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
