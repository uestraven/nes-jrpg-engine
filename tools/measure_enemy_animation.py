#!/usr/bin/env python3
"""024-E-R2 §B and §C2 -- the enemy animation, measured on the screen.

    python3 -I tools/measure_enemy_animation.py [--rom NAME] [--frames N]

**THE ORACLE IS THE NAMETABLE, AND HERE THAT IS THE RIGHT ONE.** The usual
warning in this project is the opposite -- a tile-index oracle cannot see a
compositing defect -- but the subject is the index itself: the animation
replaces one enemy's composited tiles with the battlefield's own and puts them
back. A rendered-pixel check would add nothing a correct index cannot already
prove, because the two candidate tiles for every cell are known at compile
time and the test compares against BOTH.

Per enemy and per frame the tool classifies every one of its composited cells
as COMPOSITED (the scene's own tile), BLANK (the battlefield's tile at that
cell) or UNEXPECTED (neither), and reports:

  * how many times each enemy's artwork changed state during each event,
  * that every NON-acting, NON-struck enemy changed state ZERO times -- §4's
    "other enemies remain visually stable",
  * the two cadences, as the number of absences and the frames per absence,
    so §4's "distinguishable from its attacking animation" is a measurement
    and not a claim,
  * that no cell is ever UNEXPECTED, which is what a partially painted frame
    would look like if a run were torn rather than refused whole,
  * that every enemy is COMPOSITED again once the action is over,
  * `wtext_refused` and `str_overflow`, both of which must stay at zero: the
    paint takes only frames on which nothing else has queued, so a text
    update can never lose a whole-command refusal to it.

It asserts nothing and prints a verdict per claim; the acceptance criteria are
the revalidation's.
"""
import argparse
import collections
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent

CB_ENEMY_BASE, CB_EMPTY, CB_ENEMY_MAX = 4, 0xFF, 4
BT_NO_MARK = 0xFF
BT_CMD_DEFEND = 3


# **THE TABLES AND THE PER-ENEMY CLASSIFIER ARE `support`'s, NOT A SECOND
# COPY.** `support.battle_scene_tables` and `support.battle_enemy_states` are
# the one definition the emulated tests use too; the range arithmetic is the
# piece a wrong answer would make invisible, because a wrong first cell still
# classifies every tile it looks at as plausible.
tables = support.battle_scene_tables
enemy_states = support.battle_enemy_states


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    ap.add_argument("--frames", type=int, default=6000)
    ap.add_argument("--events", type=int, default=6)
    ap.add_argument("--formation", type=int, default=None,
                    help="cycle to this formation with the SELECT gesture "
                         "before measuring; the WARDEN (2) and the COLOSSUS "
                         "(3) are the two that cannot paint in one frame")
    a = ap.parse_args()

    cls = support.BattleSession
    if a.rom:
        b = REPO / "build"
        roms = (b / f"{a.rom}.nes", b / f"{a.rom}.map", b / f"{a.rom}.dbg")
        if any(not p.exists() for p in roms):
            print("missing:", [str(p) for p in roms if not p.exists()])
            return 1

        class _Named(support.BattleSession):
            ARTIFACTS = staticmethod(lambda: roms)
            REQUIRE = staticmethod(lambda: None)
        cls = _Named

    scene, env_tiles, ranges = tables()
    s = cls()
    s.enter_battle()
    if a.formation is not None:
        for _ in range(8):
            if (s.u8("bt_sel") >> 4) == a.formation:
                break
            # B HELD + SELECT cycles the FORMATION; SELECT alone cycles the
            # environment. `cb_diag_request` reads the held B, not an edge.
            s.chord(support.BUTTON_B | support.BUTTON_SELECT)
            s.nes.run_frames(40)
        else:
            print(f"never reached formation {a.formation}")
            return 1
    sel = s.u8("bt_sel")
    env, form = sel & 0x0F, sel >> 4
    enemies = len(ranges[form])
    print(f"environment {env}, formation {form}, {enemies} enemies")
    print(f"composited cells per enemy: {[n for _f, n in ranges[form]]}")
    print()

    events = []         # one per attack or reaction
    cur = None
    prev_states = enemy_states(s, scene, env_tiles, ranges, env, form)
    prev_actor, prev_ehit = s.u8("act_actor"), s.u8("bt_ehit")
    unexpected = 0
    mixed_frames = 0
    frames = 0

    while frames < a.frames and len(events) < a.events:
        # Drive the PARTY's turns with real presses; never touch memory.
        if (s.u8("act_actor") != CB_EMPTY
                and s.u8("act_actor") < CB_ENEMY_BASE
                and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                         support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and s.u8("act_stage") == 0):
            s.chord(support.BUTTON_A)        # ATTACK
            s.chord(support.BUTTON_A)        # confirm
            frames += 2
            prev_states = enemy_states(s, scene, env_tiles, ranges, env, form)
            continue

        s.nes.run_frames(1)
        frames += 1
        st = enemy_states(s, scene, env_tiles, ranges, env, form)
        actor, ehit = s.u8("act_actor"), s.u8("bt_ehit")
        unexpected += st.count("?")
        mixed_frames += 1 if "~" in st else 0

        # What the presentation should be animating, derived the way the ROM
        # derives it -- so a disagreement is a finding and not a guess.
        subject = None
        kind = None
        if ehit != BT_NO_MARK:
            subject, kind = ehit, "reaction"
        elif (actor != CB_EMPTY
                and CB_ENEMY_BASE <= actor < CB_ENEMY_BASE + CB_ENEMY_MAX
                and s.u8("bt_phase") == support.BT_PHASE["ANIM"]):
            # **ONLY THE PLAYBACK PHASE, because that is where the cadence is
            # defined.** An enemy still owns `act_actor` through the reading
            # hold, and counting those 48 frames as part of the attack
            # recorded a second event with no absences in it at all.
            subject = actor - CB_ENEMY_BASE
            kind = ("defend" if s.u8("act_kind") == BT_CMD_DEFEND
                    else "attack")

        # **AN EVENT ENDS WHEN THE SUBJECT OR THE KIND CHANGES.** The first
        # version closed it only when the subject went away, so a damage
        # reaction followed immediately by an enemy's own turn was recorded as
        # ONE 147-frame reaction -- and a DEFEND inside it was invisible.
        if cur is not None and (subject != cur["subject"]
                                or kind != cur["kind"]):
            cur["end_states"] = list(st)
            events.append(cur)
            cur = None
        if subject is not None and cur is None:
            cur = {"subject": subject, "kind": kind, "frames": 0,
                   "absences": 0, "absent_frames": 0, "changes": 0,
                   "other_changes": 0, "mixed": 0}
        if cur is not None:
            cur["frames"] += 1
            cur["mixed"] += 1 if "~" in st else 0
            for i in range(enemies):
                if st[i] == prev_states[i]:
                    continue
                if i == cur["subject"]:
                    cur["changes"] += 1
                    if st[i] == "B":
                        cur["absences"] += 1
                else:
                    cur["other_changes"] += 1
                    print(f"  frame {frames}: enemy {i} changed "
                          f"{prev_states[i]} -> {st[i]} while enemy "
                          f"{cur['subject']} was the subject")
            if st[cur["subject"]] == "B":
                cur["absent_frames"] += 1

        prev_states, prev_actor, prev_ehit = st, actor, ehit

    print()
    print(f"frames run: {frames}, events observed: {len(events)}")
    print()
    print(f"{'kind':10s} {'enemy':5s} {'frames':6s} {'absences':8s} "
          f"{'absent':6s} {'changes':7s} {'others':6s} {'mid-paint':9s} end")
    per_kind = collections.defaultdict(list)
    for e in events:
        print(f"{e['kind']:10s} {e['subject']:<5d} {e['frames']:<6d} "
              f"{e['absences']:<8d} {e['absent_frames']:<6d} "
              f"{e['changes']:<7d} {e['other_changes']:<6d} "
              f"{e['mixed']:<9d} {''.join(e.get('end_states', []))}")
        per_kind[e["kind"]].append(e)

    print()
    for kind, got in sorted(per_kind.items()):
        ab = [e["absences"] for e in got]
        fr = [e["absent_frames"] for e in got]
        print(f"{kind}: {len(got)} observed, absences {ab}, "
              f"absent frames {fr}")
    if len(per_kind) == 2:
        atk = per_kind["attack"]
        rea = per_kind["reaction"]
        print(f"CADENCE: an attack shows "
              f"{sorted({e['absences'] for e in atk})} absences and a "
              f"reaction {sorted({e['absences'] for e in rea})}; "
              f"absent frames per event "
              f"{sorted({e['absent_frames'] for e in atk})} against "
              f"{sorted({e['absent_frames'] for e in rea})}")

    others = sum(e["other_changes"] for e in events)
    print()
    print(f"OTHER ENEMIES CHANGED: {others}   (§4 requires 0)")
    print(f"UNEXPECTED CELLS:      {unexpected}   (a torn run; requires 0)")
    print(f"MID-PAINT FRAMES:      {mixed_frames}   (expected for the "
          f"WARDEN and the COLOSSUS, which exceed the 84-byte budget)")
    residue = [e for e in events
               if set(e.get("end_states", ["C"])) - {"C"}]
    print(f"RESIDUE AFTER AN EVENT: {len(residue)} of {len(events)} events "
          f"ended with an enemy not fully composited   (requires 0)")
    print(f"wtext_refused: {s.u8('wtext_refused')}   "
          f"str_overflow: {s.u8('str_overflow')}   (both require 0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
