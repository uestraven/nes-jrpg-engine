#!/usr/bin/env python3
"""024-C: sustained authentic combat -- weak, KO, rounds and exhaustion.

    python3 -I tools/measure_combat_progression.py [--policy attack|defend]
                                                   [--frames N] [--rom NAME]

**NO MEMORY INJECTION ANYWHERE.** 024-D is explicit that a diagnostic write
establishing a weak or knocked-out character does not establish PC06 or PC07.
Every party action here is a controller press and every enemy action is
whatever the scheduler and the AI produce.

TWO POLICIES, BECAUSE ONE OF THEM CANNOT REACH THE CRITERIA. With the party
attacking, the enemies die before they have landed enough hits to weaken
anyone -- so `--policy defend` is the route that lets the party take sustained
damage: DEFEND is a real implemented action, it consumes the turn legitimately,
and it is exactly what a player does when they want to survive. Both are
ordinary play; neither touches memory.

What it reports: when each member first renders WEAK and KO, whether a
knocked-out member is ever published as an actor again, how many rounds
elapse, how many actions each side commits, and what happens when a side runs
out of eligible combatants.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE, CB_F_ACTED = 0x01, 0x02, 0x04, 0x10
CB_ENEMY_BASE, CB_EMPTY, PTY_MAX, CB_MAX = 4, 0xFF, 4, 8
AF_MISSED, AF_APPLIED = 0x01, 0x10
POSE_HURT, POSE_WEAK, POSE_KO = 6, 7, 8
PHASE = {v: k for k, v in support.BT_PHASE.items()}


def hp(s, slot):
    return s.u8("cb_hp_lo", slot) | (s.u8("cb_hp_hi", slot) << 8)


def alive(s, slot):
    f = s.u8("cb_flags", slot)
    return bool(f & CB_F_LIVE) and bool(f & CB_F_ALIVE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", choices=("attack", "defend", "item", "magic"),
                    default="item")
    ap.add_argument("--frames", type=int, default=40000)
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
    hp0 = [hp(s, i) for i in range(PTY_MAX)]
    ehp0 = [hp(s, CB_ENEMY_BASE + i) for i in range(4)]
    print(f"policy: {a.policy}")
    print(f"party HP at entry:  {hp0}")
    print(f"enemy HP at entry:  {ehp0}")
    print(f"enemy AI classes:   "
          f"{[s.u8('cb_ai', CB_ENEMY_BASE + i) for i in range(4)]}")
    print()

    chosen = {}
    first_weak = {}
    first_ko = {}
    first_hurt = {}
    ko_then_actor = []            # PC08 violations
    rounds = set()
    party_commits = enemy_commits = 0
    prev_actor = CB_EMPTY
    prev_stage = 0
    exhaustion = None
    frames = 0
    presses = 0

    while frames < a.frames:
        actor = s.u8("act_actor")
        stage = s.u8("act_stage")
        phase = s.u8("bt_phase")
        rounds.add(s.u8("cb_round"))

        # ---- PC08: a knocked-out member must never be published as actor ----
        if actor != CB_EMPTY and actor < PTY_MAX and not alive(s, actor):
            ko_then_actor.append((frames, actor))

        # ---- count commitments, by side ----
        if stage and not prev_stage:
            k = s.u8("act_kind")
            side = "enemy" if (actor != CB_EMPTY
                               and actor >= CB_ENEMY_BASE) else "party"
            chosen[(side, k)] = chosen.get((side, k), 0) + 1
            if actor != CB_EMPTY:
                if actor >= CB_ENEMY_BASE:
                    enemy_commits += 1
                else:
                    party_commits += 1

        # ---- record presentation firsts ----
        for i in range(PTY_MAX):
            p = s.u8("bt_pose", i)
            if p == POSE_HURT and i not in first_hurt:
                first_hurt[i] = frames
            if p == POSE_WEAK and i not in first_weak:
                first_weak[i] = (frames, hp(s, i))
            if p == POSE_KO and i not in first_ko:
                first_ko[i] = (frames, hp(s, i))

        # ---- exhaustion: a side with no eligible living combatant ----
        party_live = [i for i in range(PTY_MAX) if alive(s, i)]
        enemy_live = [i for i in range(CB_ENEMY_BASE, CB_MAX) if alive(s, i)]
        if (not party_live or not enemy_live) and exhaustion is None:
            exhaustion = {"frame": frames,
                          "side": "party" if not party_live else "enemies",
                          "party_live": len(party_live),
                          "enemy_live": len(enemy_live)}
            # keep running a while to observe the hold
            a.frames = min(a.frames, frames + 900)

        # ---- drive the PARTY with real presses ----
        if (actor != CB_EMPTY and actor < PTY_MAX
                and phase in (support.BT_PHASE["MENU"],
                              support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and stage == 0):
            if a.policy == "attack":
                s.chord(support.BUTTON_A)      # ATTACK
                s.chord(support.BUTTON_A)      # confirm the target
                presses += 2
                frames += 2
            else:
                # **DRIVE THE CURSOR FROM `bt_cmd`, NOT BY COUNTING PRESSES.**
                # The first version pressed DOWN a fixed number of times and
                # measured "party 0 actions committed" while every enemy died:
                # the taps were lost, the cursor never left ATTACK, and the
                # party was attacking throughout. Reading the cursor makes the
                # policy mean what it says.
                # **MAGIC IS THE TRUE "PASS" AND DEFEND IS NOT.** DEFEND
                # halves incoming damage, which doubles the frames needed to
                # reach WEAK and KO; MAGIC reaches `k_inert`, which commits
                # and completes with no effect and no protection, so the
                # party consumes its turns while taking full damage. ITEM was
                # tried first and does not commit at all -- measured, 39,994
                # presses across 40,000 frames with the round never leaving 1.
                want = {"defend": 3, "item": 4, "magic": 1}[a.policy]
                for _ in range(8):
                    if s.u8("bt_cmd") == want:
                        break
                    s.chord(support.BUTTON_DOWN)
                    presses += 1
                    frames += 1
                if s.u8("bt_cmd") != want:
                    print(f"  cursor stuck at {s.u8('bt_cmd')} at frame "
                          f"{frames}; wanted {want}")
                s.chord(support.BUTTON_A)
                presses += 1
                frames += 1
                if a.policy == "magic":
                    # MAGIC opens the ability list, then targeting: one A for
                    # the ability, one for the target.
                    s.chord(support.BUTTON_A)
                    s.chord(support.BUTTON_A)
                    presses += 2
                    frames += 2
            # **THE CENSUS MUST SEE AN ACTION THAT COMPLETED INSIDE THE
            # BURST.** Setting prev_stage from the post-press value hid every
            # 0 -> REQ transition that happened during the presses: the first
            # run reported "party 0 actions committed" while the party was
            # demonstrably attacking, because the edge fell between samples.
            k = s.u8("act_kind")
            if s.u8("act_stage"):
                chosen[("party", k)] = chosen.get(("party", k), 0) + 1
                party_commits += 1
            prev_actor, prev_stage = actor, s.u8("act_stage")
            continue

        s.nes.run_frames(1)
        frames += 1
        prev_actor, prev_stage = actor, stage

    print(f"ran {frames} frames, {presses} controller presses")
    print(f"rounds reached:      {sorted(rounds)}")
    print(f"actions committed:   party {party_commits}, enemy {enemy_commits}")
    print(f"commands chosen:     {dict(sorted(chosen.items()))}"
          f"   (0 ATTACK 1 MAGIC 2 SKILL 3 DEFEND 4 ITEM 5 FLEE)")
    print(f"party HP at end:     {[hp(s, i) for i in range(PTY_MAX)]}")
    print(f"enemy HP at end:     "
          f"{[hp(s, CB_ENEMY_BASE + i) for i in range(4)]}")
    print(f"party alive at end:  "
          f"{[i for i in range(PTY_MAX) if alive(s, i)]}")
    print()
    print("---- presentation reached through GAMEPLAY ----")
    print(f"  PC04 hurt  : {sorted(first_hurt.items())}")
    print(f"  PC06 weak  : "
          f"{ {k: v for k, v in sorted(first_weak.items())} }")
    print(f"  PC07 KO    : "
          f"{ {k: v for k, v in sorted(first_ko.items())} }")
    print(f"  PC10 independent states at end: "
          f"{[s.u8('bt_pose', i) for i in range(PTY_MAX)]}")
    print()
    print(f"  PC08 a KO'd member published as actor: "
          f"{'NONE' if not ko_then_actor else ko_then_actor[:6]}")
    if exhaustion:
        print(f"  C6 exhaustion: {exhaustion}")
        print(f"     after it -- phase {PHASE.get(s.u8('bt_phase'))}, "
              f"act_stage {s.u8('act_stage')}, "
              f"act_actor {s.u8('act_actor')}, "
              f"cb_turn ${s.u8('cb_turn'):02X}")
    else:
        print("  C6 exhaustion: not reached in this run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
