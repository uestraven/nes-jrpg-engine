#!/usr/bin/env python3
"""024-B §5.5 -- the enemy-turn feasibility exit condition, measured.

    python3 -I tools/measure_enemy_turn.py [--rom NAME]

Nine steps must be demonstrated on an executable path, not argued:

  1. an enemy legitimately owns its turn
  2. the AI selects an eligible action
  3. a valid party target is selected
  4. the shared resolver accepts the action
  5. the action changes party HP according to the accepted rules
  6. presentation receives the resulting combat event
  7. playback and reading hold complete
  8. the action retires exactly once
  9. the scheduler progresses, or enters the accepted exhaustion hold

**NO MEMORY INJECTION.** The battle is entered with the ordinary gesture and
every party action is a controller press; the enemy turns are whatever the
scheduler's initiative produces. A diagnostic write establishing damage would
demonstrate the renderer, not the lifecycle.

The tool prints a frame table around each enemy turn and a per-step verdict.
It asserts nothing: 024-B is a feasibility measurement and the acceptance
criteria are 024-D's.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

CB_F_LIVE, CB_F_ENEMY, CB_F_ALIVE, CB_F_ACTED = 0x01, 0x02, 0x04, 0x10
CB_ENEMY_BASE, CB_EMPTY, PTY_MAX = 4, 0xFF, 4
AF_MISSED, AF_APPLIED = 0x01, 0x10
PHASE = {v: k for k, v in support.BT_PHASE.items()}
POSE = {0: "idle_a", 1: "idle_b", 2: "walk", 3: "attack", 4: "cast",
        5: "defend", 6: "hurt", 7: "weak", 8: "ko", 9: "victory"}
KIND = {0: "ATTACK", 1: "MAGIC", 2: "SKILL", 3: "DEFEND", 4: "ITEM",
        5: "FLEE"}


def hp(s, slot):
    return s.u8("cb_hp_lo", slot) | (s.u8("cb_hp_hi", slot) << 8)


def party_hp(s):
    return [hp(s, i) for i in range(PTY_MAX)]


def snap(s):
    a = s.u8("act_actor")
    return {
        "actor": a,
        "enemy": a != CB_EMPTY and a >= CB_ENEMY_BASE,
        "stage": s.u8("act_stage"),
        "kind": s.u8("act_kind"),
        "target": s.u8("act_target"),
        "flags": s.u8("act_flags"),
        "committed": s.u8("act_committed"),
        "witness": s.u8("anm_subject"),
        "phase": PHASE.get(s.u8("bt_phase")),
        "timer": s.u8("bt_timer"),
        "turn": s.u8("cb_turn"),
        "round": s.u8("cb_round"),
        "rng": s.u8("rng_calls"),
        "hp": party_hp(s),
        "poses": [s.u8("bt_pose", i) for i in range(PTY_MAX)],
        "acted": [bool(s.u8("cb_flags", i) & CB_F_ACTED) for i in range(8)],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    ap.add_argument("--frames", type=int, default=4000)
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
    print(f"party HP at entry: {party_hp(s)}")
    print(f"enemy AI classes:  "
          f"{[s.u8('cb_ai', CB_ENEMY_BASE + i) for i in range(4)]}"
          f"   (0 passive, 1 aggressive, 2 caster, 3 support)")
    print()

    turns = []          # one record per observed enemy turn
    cur = None
    prev = snap(s)
    retire_counts = {}
    frames = 0

    while frames < a.frames:
        # Drive the PARTY's turns with real presses; never touch memory.
        if (s.u8("act_actor") != CB_EMPTY
                and s.u8("act_actor") < CB_ENEMY_BASE
                and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                         support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and s.u8("act_stage") == 0):
            s.chord(support.BUTTON_A)        # ATTACK
            s.chord(support.BUTTON_A)        # confirm
            frames += 2
            prev = snap(s)
            continue

        s.nes.run_frames(1)
        frames += 1
        now = snap(s)

        if now["enemy"] and cur is None:
            cur = {"actor": now["actor"], "frames": [], "hp_before": now["hp"],
                   "rng_before": now["rng"], "retires": 0,
                   "round": now["round"]}
        if cur is not None:
            cur["frames"].append(now)
            # retirement: the ACTED bit becoming set for this actor
            if (not prev["acted"][cur["actor"]]
                    and now["acted"][cur["actor"]]):
                cur["retires"] += 1
            if not now["enemy"] and prev["enemy"]:
                cur["hp_after"] = now["hp"]
                turns.append(cur)
                cur = None
                if len(turns) >= 3:
                    break
        prev = now

    if not turns:
        print("NO ENEMY TURN OBSERVED in "
              f"{frames} frames -- that is a result about the driving or the "
              "scheduler, not about the AI.")
        return 1

    for n, t in enumerate(turns):
        f = t["frames"]
        print(f"===== enemy turn {n + 1}: slot {t['actor']}, round "
              f"{t['round']}, {len(f)} frames =====")
        print(f"{'stg':>4} {'kind':<7} {'tgt':>4} {'aflg':>5} {'cmt':>4} "
              f"{'wit':>4} {'phase':<7} {'tmr':>4}  party HP        poses")
        shown, last = 0, None
        for e in f:
            key = (e["stage"], e["kind"], e["target"], e["flags"],
                   e["committed"], e["witness"], e["phase"], e["hp"] != last)
            if key == getattr(main, "_k", None) and shown > 8:
                continue
            main._k = key
            last = e["hp"]
            print(f"{e['stage']:>4} {KIND.get(e['kind'], e['kind']):<7} "
                  f"{e['target']:>4} ${e['flags']:02X}  {e['committed']:>4} "
                  f"{e['witness']:>4} {str(e['phase']):<7} {e['timer']:>4}  "
                  f"{str(e['hp']):<16}"
                  f"{' '.join(POSE.get(p, str(p))[:6] for p in e['poses'])}")
            shown += 1
            if shown > 60:
                print("   ... truncated")
                break
        print()

    # ---- the nine steps ----
    t = turns[0]
    f = t["frames"]
    kinds = {e["kind"] for e in f if e["stage"]}
    targets = {e["target"] for e in f if e["stage"]}
    applied = any(e["flags"] & AF_APPLIED for e in f)
    missed = any(e["flags"] & AF_MISSED for e in f)
    hurt_seen = any(6 in e["poses"] for e in f)
    hp_changed = t.get("hp_after") != t["hp_before"]
    played = any(e["phase"] == "ANIM" for e in f)
    held = any(e["phase"] == "MENU" and e["timer"] > 0 for e in f)
    total_retires = sum(x["retires"] for x in turns)

    def say(n, text, ok, detail=""):
        print(f"  {n}. {'PASS' if ok else '-- '}  {text:<52} {detail}")

    print("---- §5.5, the nine steps ----")
    say(1, "an enemy legitimately owns its turn", True,
        f"slot {t['actor']}, {len(turns)} enemy turn(s) observed")
    say(2, "the AI selects an eligible action", bool(kinds),
        f"kinds published: {sorted(KIND.get(k, k) for k in kinds)}")
    say(3, "a valid party target is selected",
        all(x < PTY_MAX for x in targets) if targets else False,
        f"targets: {sorted(targets)} (all < {PTY_MAX})")
    say(4, "the shared resolver accepts the action",
        any(e["committed"] for e in f),
        f"act_committed reached {max(e['committed'] for e in f)}")
    say(5, "the action changes party HP by the accepted rules", hp_changed,
        f"{t['hp_before']} -> {t.get('hp_after')}"
        + ("   (a MISS was resolved, so no change is correct)"
           if missed and not applied else ""))
    say(6, "presentation receives the combat event", hurt_seen or applied,
        f"AF_APPLIED {applied}, hurt pose seen {hurt_seen}")
    say(7, "playback and the reading hold complete", played and held,
        f"ANIM observed {played}, reading hold observed {held}")
    say(8, "the action retires exactly once",
        total_retires == len(turns),
        f"{total_retires} retirement(s) across {len(turns)} enemy turn(s)")
    say(9, "the scheduler progresses or holds safely", len(turns) >= 2,
        f"rounds seen: {sorted({x['round'] for x in turns})}")
    print()
    print(f"  RNG logical samples across turn 1: "
          f"{f[-1]['rng'] - t['rng_before']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
