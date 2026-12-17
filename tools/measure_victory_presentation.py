#!/usr/bin/env python3
"""Measure WHEN the victory pose appears, relative to the killing blow.

    python3 -I tools/measure_victory_presentation.py [--rom NAME]

**THE QUESTION IS TIMING, NOT EXISTENCE.** BPI-001-B established that victory
is reachable and correct: twelve authentic turns defeated all four enemies and
all four members held pose 9. What it did not measure is the moment of
transition, and that is where a presentation discrepancy would live.

The structural prediction this tool exists to confirm or refute:
`bt_anim_tick`'s rest evaluation re-derives the pose of every slot AT REST
every frame, and the three non-acting members are at rest throughout the
acting member's animation. `bt_pose_rest` returns VICTORY as soon as no enemy
is LIVE+ALIVE. So on the frame the last enemy's ALIVE bit clears -- which is
when the resolution APPLIES, part-way through the killing blow's playback and
before the outcome message is published -- the three bystanders should salute,
while the actor is still mid-swing. The actor would join only when its
animation ends.

If that is what happens, the party celebrates before the blow lands and before
the defeat is announced, which is the same class of complaint as the one
023-D.1 corrected when the Executive asked that the damage figure be shown
before the word DEFEATED.

NOTHING IS ASSERTED HERE. This is a measurement tool: it prints a frame table
and a verdict line describing what it saw, so that a corrective assignment can
be written against evidence rather than against my reading of the code.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

POSE = {0: "idle_a", 1: "idle_b", 2: "walk", 3: "attack", 4: "cast",
        5: "defend", 6: "hurt", 7: "weak", 8: "ko", 9: "victory"}
PHASE = {v: k for k, v in support.BT_PHASE.items()}
CB_F_LIVE, CB_F_ALIVE = 0x01, 0x04
CB_ENEMY_BASE = 4


def enemies_alive(s):
    n = 0
    for i in range(4):
        f = s.u8("cb_flags", CB_ENEMY_BASE + i)
        if f & CB_F_LIVE and f & CB_F_ALIVE:
            n += 1
    return n


def snapshot(s, frame):
    return {
        "frame": frame,
        "phase": PHASE.get(s.u8("bt_phase"), s.u8("bt_phase")),
        "timer": s.u8("bt_timer"),
        "poses": [s.u8("bt_pose", i) for i in range(4)],
        "alive": enemies_alive(s),
        "adv": s.u8("bt_adv"),
        "msg": s.u8("bt_msg") if "bt_msg" in s.sym else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None,
                    help="a demonstration ROM name in build/")
    ap.add_argument("--turns", type=int, default=40)
    a = ap.parse_args()

    # **`BattleSession`, NOT `WorldSession`** -- `enter_battle`,
    # `wait_for_a_turn` and `chord`'s battle gesture live there, and the
    # artifact set is overridden through ARTIFACTS rather than the
    # constructor, which is the one boot sequence 015-A §2 established.
    cls = support.BattleSession
    if a.rom:
        build = pathlib.Path(__file__).resolve().parent.parent / "build"
        roms = (build / f"{a.rom}.nes", build / f"{a.rom}.map",
                build / f"{a.rom}.dbg")
        missing = [str(p) for p in roms if not p.exists()]
        if missing:
            print("missing: " + ", ".join(missing))
            return 1

        class _Named(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: roms)
            REQUIRE = staticmethod(lambda: None)
        cls = _Named
    s = cls()
    s.enter_battle()

    print("driving real turns until no enemy is LIVE+ALIVE")
    print(f"enemies alive at entry: {enemies_alive(s)}")

    log = []
    frame = 0
    transition = None
    before = enemies_alive(s)

    for turn in range(a.turns):
        # **`wait_for_a_turn` RAISES ON FAILURE AND RETURNS THE FRAMES
        # WAITED**, so a turn already owned returns 0 -- and testing it for
        # truth reports the best case as the worst. The first draft did
        # exactly that and stopped at turn 1 claiming no turn was owned.
        try:
            s.wait_for_a_turn(limit=600)
        except AssertionError as exc:
            print(f"  no owned party turn at turn {turn}: {exc}")
            break
        s.chord(support.BUTTON_A)            # ATTACK
        s.chord(support.BUTTON_A)            # confirm the target
        # Sample every frame across the whole playback and the reading hold.
        for _ in range(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 8):
            s.nes.run_frames(1)
            frame += 1
            snap = snapshot(s, frame)
            log.append(snap)
            if transition is None and before > 0 and snap["alive"] == 0:
                transition = len(log) - 1
            before = snap["alive"]
            if transition is not None and len(log) - transition > 90:
                break
        if transition is not None and len(log) - transition > 90:
            break
        if enemies_alive(s) == 0:
            break
        # **WAIT OUT 023-D.1's READING HOLD.** The command column is withheld
        # for BT_READ_FRAMES after an outcome, so a press made during it is
        # lost and the next turn never becomes owned -- which reads as the
        # round having stalled. `bt_timer` carries the hold on the same byte
        # the animation used.
        for _ in range(support.BT_READ_FRAMES + 30):
            if s.u8("bt_timer") == 0:
                break
            s.nes.run_frames(1)
            frame += 1

    if transition is None:
        print("\nNO TRANSITION OBSERVED -- the last enemy never died inside "
              f"{a.turns} turns. That is a result about this tool's driving, "
              "not about the presentation.")
        return 1

    lo = max(0, transition - 6)
    hi = min(len(log), transition + 70)
    print(f"\nthe frame the last enemy stopped being LIVE+ALIVE is marked >>\n")
    print(f"{'frame':>6} {'phase':<8} {'tmr':>4} {'adv':>4} {'alive':>5}  "
          f"poses")
    shown_victory = None
    all_victory = None
    for i in range(lo, hi):
        e = log[i]
        mark = ">>" if i == transition else "  "
        names = " ".join(f"{POSE.get(p, p):<7}" for p in e["poses"])
        print(f"{mark}{e['frame']:>4} {e['phase']:<8} {e['timer']:>4} "
              f"{e['adv']:>4} {e['alive']:>5}  {names}")
        if shown_victory is None and 9 in e["poses"]:
            shown_victory = i
        if all_victory is None and all(p == 9 for p in e["poses"]):
            all_victory = i

    print("\n---- what was measured ----")
    t = log[transition]
    print(f"  at the transition: phase {t['phase']}, bt_timer {t['timer']}, "
          f"displacement {t['adv']} px")
    if shown_victory is not None:
        d = log[shown_victory]["frame"] - t["frame"]
        n = sum(1 for p in log[shown_victory]["poses"] if p == 9)
        print(f"  FIRST victory pose: frame {log[shown_victory]['frame']}, "
              f"{d:+d} frames from the transition, {n} of 4 members, "
              f"phase {log[shown_victory]['phase']}, "
              f"bt_timer {log[shown_victory]['timer']}, "
              f"displacement {log[shown_victory]['adv']} px")
    else:
        print("  NO victory pose observed in the window")
    if all_victory is not None:
        d = log[all_victory]["frame"] - t["frame"]
        print(f"  ALL FOUR saluting: frame {log[all_victory]['frame']}, "
              f"{d:+d} frames from the transition, "
              f"phase {log[all_victory]['phase']}")
    else:
        print("  the four never saluted together in the window")

    # The two questions a corrective assignment needs answered.
    if shown_victory is not None:
        e = log[shown_victory]
        mid = e["phase"] == "ANIM"
        print(f"\n  does the salute begin DURING the killing blow's "
              f"animation? {'YES' if mid else 'no'}")
        if mid:
            print(f"     -- phase is ANIM with bt_timer {e['timer']} of "
                  f"{support.BT_ANIM_FRAMES} and the actor "
                  f"{e['adv']} px forward, so the bystanders celebrate while "
                  f"the blow is still being played back")
        partial = sum(1 for p in e["poses"] if p == 9)
        if partial < 4:
            idle = [POSE.get(p, p) for p in e["poses"] if p != 9]
            print(f"  do the members salute TOGETHER? no -- {partial} of 4 "
                  f"first, the others still {idle}")
    print("\n  and the battle itself: phase after the window is "
          f"{log[-1]['phase']}, enemies alive {log[-1]['alive']}")

    # ---- WHAT HAPPENS AFTER THE SALUTE ----
    # The prediction this tool was written to test was WRONG: the bystanders
    # do not celebrate early. So the question becomes what the salute leads
    # to, which is the part a presentation discrepancy would actually be
    # about.
    print("\n---- after the salute ----")
    for _ in range(support.BT_READ_FRAMES + 40):
        if s.u8("bt_timer") == 0:
            break
        s.nes.run_frames(1)
    print(f"  the reading hold expired: phase {PHASE.get(s.u8('bt_phase'))}, "
          f"poses {[POSE.get(s.u8('bt_pose', i)) for i in range(4)]}, "
          f"enemies alive {enemies_alive(s)}")
    msg = s.u8("bt_msg") if "bt_msg" in s.sym else None
    print(f"  bt_msg = {msg}  (the published message index, if any)")

    # Can the player still act against an empty formation?
    try:
        s.wait_for_a_turn(limit=240)
        owned = True
    except AssertionError:
        owned = False
    print(f"  a party turn is owned again: {'YES' if owned else 'no'}")
    if owned:
        before = s.u8("bt_phase")
        s.chord(support.BUTTON_A)              # ATTACK
        after = s.u8("bt_phase")
        print(f"  pressing A on ATTACK moved phase "
              f"{PHASE.get(before)} -> {PHASE.get(after)}"
              f"{'  (targeting an empty formation)' if PHASE.get(after) == 'TARGET' else ''}")
        tgt = s.u8("bt_target")
        f = s.u8("cb_flags", CB_ENEMY_BASE + tgt) if tgt < 4 else None
        print(f"  the pointer rests on enemy slot {tgt}, cb_flags ${f:02X}"
              f"  (LIVE={bool(f & CB_F_LIVE)} ALIVE={bool(f & CB_F_ALIVE)})"
              if f is not None else f"  bt_target = {tgt}")
        s.chord(support.BUTTON_A)              # confirm
        s.nes.run_frames(4)
        print(f"  confirming against it: phase "
              f"{PHASE.get(s.u8('bt_phase'))}, act_stage "
              f"${s.u8('act_stage'):02X}")
    print("\n  NOTE: no battle-end mechanic is authorised -- §4 forbids "
          "fabricating\n  a combat outcome -- so this is a description of "
          "the shipped state, not\n  a defect report against a requirement "
          "that exists.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
