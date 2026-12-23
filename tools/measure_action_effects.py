#!/usr/bin/env python3
"""BPI-002: the action presentation effects, frame by frame, from OAM.

    python3 -I tools/measure_action_effects.py [--out DIR]

**A FAMILY TABLE THAT ASSEMBLES IS NOT AN EFFECT THAT DRAWS.** Every table
here is compiler-emitted and every index is bounded, so the whole package can
be perfectly correct as data and draw nothing at all -- which is precisely the
shape of `BT_F_CURSOR`, the flag that was set on every cursor move and
consumed by nothing while `bt_cmd` stayed right and two Mesen checks passed.
So this reads the PPU's own OAM and reports, per frame:

    * how many effect sprites are live, and which tile each holds;
    * the frame index the sheet is showing, derived from the tile;
    * the sprite palette, which is BPI05's elemental distinction;
    * the flip bits, which are what make one quadrant tile a radial burst;
    * the worst per-scanline sprite count while the effect is up.

The drive is AUTHENTIC: every action is a controller press through `support`'s
own helpers and nothing is injected. Reaching a family needs an actor that can
afford an ability of that family, so a family the shipped party cannot reach
is reported as UNREACHED with the reason rather than silently skipped -- the
difference between a result about the engine and a result about the content.
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
import support                                            # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import gen_world_assets as gw                             # noqa: E402


def tile_frame(tiles, tile):
    """-> (shape, frame) for an effect tile, so the report names the artwork
    rather than a number."""
    for shape, frames in tiles.items():
        if tile in frames:
            return shape, frames.index(tile)
    return None, None


class Run:
    def __init__(self):
        self.s = support.BattleSession()
        self.s.enter_battle()
        self.tiles = support.battle_effect_tiles()

    def sample(self):
        # ONE OAM read per frame. `Session.sprites_per_scanline` rebuilds the
        # live list for each of 240 scanlines, which is 15,360 reads a frame
        # and makes a 500-frame run unusable; the peak is computed here from
        # the single list instead.
        every = self.s.live_sprites()
        want = {t for f in self.tiles.values() for t in f}
        live = [x for x in every if x["tile"] in want]
        rows = [0] * 248
        for x in every:
            for line in range(x["y"], x["y"] + 8):
                if line < 248:
                    rows[line] += 1
        peak = max(rows)
        at = rows.index(peak)
        return {
            "phase": self.s.u8("bt_phase"),
            "timer": self.s.u8("bt_timer"),
            "stage": self.s.u8("act_stage"),
            "react": self.s.u8("act_react_src"),
            "cells": len(live),
            "shapes": sorted({tile_frame(self.tiles, s["tile"])[0]
                              for s in live}),
            "frames": sorted({tile_frame(self.tiles, s["tile"])[1]
                              for s in live}),
            "palettes": sorted({s["attr"] & 3 for s in live}),
            "flips": sorted({s["attr"] & 0xC0 for s in live}),
            "at": sorted((s["x"], s["y"]) for s in live),
            "spr_peak": peak,
            "spr_at": at,
        }

    def record(self, frames):
        rows = []
        for f in range(frames):
            if self.s.u8("bt_phase") == support.BT_PHASE["EXIT"]:
                break
            self.s.nes.run_frames(1)
            r = self.sample()
            r["frame"] = f + 1
            rows.append(r)
        return rows

    def attack(self):
        """One authentic party ATTACK, cursor walked home first."""
        support.battle_move_to_command(self.s, support.BT_CMD["ATTACK"])
        self.s.chord(support.BUTTON_A)
        self.s.chord(support.BUTTON_A)


def summarise(rows):
    """What the run established, as claims rather than as a frame dump."""
    up = [r for r in rows if r["cells"]]
    return {
        "frames": len(rows),
        "frames_with_an_effect": len(up),
        "max_cells": max((r["cells"] for r in rows), default=0),
        "shapes": sorted({s for r in up for s in r["shapes"]}),
        "frames_shown": sorted({f for r in up for f in r["frames"]}),
        "palettes": sorted({p for r in up for p in r["palettes"]}),
        "flips": sorted({f for r in up for f in r["flips"]}),
        "spr_peak_while_up": max((r["spr_peak"] for r in up), default=0),
        # **OAM HOLDS THE PREVIOUS FRAME'S COMPOSITION**, so the frame on
        # which playback ends still shows the effect the sprite pass built
        # while the phase was ANIM. One trailing frame is the known sampling
        # lag -- the same trap as `ppubuf_len` at a frame boundary -- and more
        # than one would be an effect outliving its action.
        "frames_after_playback": sum(
            1 for r in up if r["phase"] != support.BT_PHASE["ANIM"]),
    }


def collapse(rows):
    out, prev = [], None
    for r in rows:
        key = (r["phase"], r["cells"], tuple(r["shapes"]), tuple(r["frames"]),
               tuple(r["palettes"]), tuple(r["flips"]))
        if key != prev:
            out.append(r)
            prev = key
    return out


def scenario_attack():
    """BT_FX_PHYSICAL: the basic attack, which needs no ability at all."""
    r = Run()
    r.s.wait_for_a_turn(limit=400)
    r.attack()
    return r.record(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 16), \
        "an ordinary ATTACK, no ability"


def scenario_family(wanted, note):
    """Drive the first affordable ability whose family is `wanted`.

    **AN UNAFFORDABLE ROW CONSUMES NO TURN**, which 026-G-R1 paid for: the
    refusal is pre-commit, so a harness that casts a row it cannot pay for
    holds the same actor for ever and reports a scheduler stall. So the cost
    is checked before the press and the reason is reported.
    """
    r = Run()
    tabs = support.ability_tables()
    fam = family_of_every_ability()
    for _ in range(14):
        try:
            r.s.wait_for_a_turn(limit=400)
        except AssertionError:
            return [], "no party turn was offered inside the budget"
        actor = r.s.u8("act_actor")
        if actor == support.CB_EMPTY or actor >= support.PTY_MAX:
            r.s.nes.run_frames(8)
            continue
        char = r.s.u8("pty_id", actor)
        pos = support.submenu_row_matching(
            char, lambda a, tt, w=wanted: fam[a] == w and affordable(
                r.s, actor, a, tt))
        if pos is None:
            support.battle_move_to_command(r.s, support.BT_CMD["DEFEND"])
            r.s.chord(support.BUTTON_A)
            r.s.nes.run_frames(support.BT_ANIM_FRAMES
                               + support.BT_READ_FRAMES + 8)
            continue
        support.battle_cast_row(r.s, pos[1], pos[0])
        rows = r.record(support.BT_ANIM_FRAMES + support.BT_READ_FRAMES + 16)
        aid = support.ability_at_menu_position(char, pos)
        return rows, (f"{note} via ability {aid}, element "
                      f"{tabs['elem'][aid]}, by character {char}")
    return [], (f"no party member reached an affordable {note} ability "
                f"inside the budget -- a content reach, not an engine result")


def affordable(session, actor, aid, tabs):
    if tabs["ckind"][aid] == support.CK_MP:
        have = (session.u8("cb_mp_lo", actor)
                + 256 * session.u8("cb_mp_hi", actor))
        return have >= tabs["camt"][aid]
    return True


def family_of_every_ability():
    inc = (REPO / "build" / "generated" / "world_battle_data.inc").read_text()
    row = inc.split("bt_abil_family:")[1].split("\n")[1]
    return [int(v) for v in row.split(".byte")[1].split(",")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="evidence/bpi002/effects")
    a = ap.parse_args()
    out = REPO / a.out
    out.mkdir(parents=True, exist_ok=True)

    work = {
        "physical": scenario_attack,
        "magic": lambda: scenario_family(gw.BT_FX_MAGIC, "a single-target magic"),
        "magic_group": lambda: scenario_family(gw.BT_FX_MAGIC_GROUP,
                                               "a group magic"),
        "heal": lambda: scenario_family(gw.BT_FX_HEAL, "a heal"),
        "skill": lambda: scenario_family(gw.BT_FX_SKILL, "a multi-hit skill"),
    }
    report, bad = {}, 0
    for name, fn in work.items():
        rows, note = fn()
        s = summarise(rows) if rows else {}
        report[name] = {"note": note, "summary": s, "changes": collapse(rows)}
        lines = [f"# {name} -- {note}", ""]
        if not rows:
            lines.append("UNREACHED")
            bad += 1
        else:
            lines.append(json.dumps(s, indent=2))
            lines.append("")
            lines.append("frame phase timer cells shape frames pal flip peak")
            for r in collapse(rows):
                lines.append(
                    f"{r['frame']:5d} {r['phase']:5d} {r['timer']:5d} "
                    f"{r['cells']:5d} {','.join(x or '-' for x in r['shapes']) or '-':>6} "
                    f"{','.join(str(x) for x in r['frames']) or '-':>6} "
                    f"{','.join(str(x) for x in r['palettes']) or '-':>3} "
                    f"{','.join(hex(x) for x in r['flips']) or '-':>12} "
                    f"{r['spr_peak']:4d}@{r['spr_at']}")
            if s["max_cells"] == 0:
                print(f"FAIL: {name} drew no effect sprite at all")
                bad += 1
            if s["frames_after_playback"] > 1:
                print(f"FAIL: {name} drew an effect on "
                      f"{s['frames_after_playback']} frames after playback "
                      f"ended; one is OAM's own lag")
                bad += 1
            if s["spr_peak_while_up"] > 8:
                print(f"FAIL: {name} put {s['spr_peak_while_up']} sprites on "
                      f"one scanline")
                bad += 1
        (out / f"{name}.txt").write_text("\n".join(lines) + "\n")
        print(f"{name:12} {note}")
        if s:
            print(f"             cells<={s['max_cells']} "
                  f"shapes={s['shapes']} frames={s['frames_shown']} "
                  f"palettes={s['palettes']} flips={[hex(f) for f in s['flips']]} "
                  f"peak={s['spr_peak_while_up']}")
    (out / "effects.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nwrote {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
