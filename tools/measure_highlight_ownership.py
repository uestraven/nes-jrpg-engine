#!/usr/bin/env python3
"""022-E.9 §3/§7 -- frame-by-frame highlight ownership from battle entry.

    python3 -I tools/measure_highlight_ownership.py [--rom build/...nes]

**THE DEFECT IS TRANSIENT, SO A SETTLED SCREENSHOT CANNOT SEE IT.** §7 is
explicit: the evidence has to be consecutive VISIBLE frames across the initial
composition, the fade-in, initiative construction, the first actor publication,
the name redraw and the first settled turn. This records, per frame:

  * the scheduler stage and cursor from `cb_turn`
  * `act_actor`, the scheduler's publication -- the ONLY valid ownership
  * `bt_actor`, the presentation's displayed actor
  * `bt_phase`, `ppu_mask` and `fade_level`, so "visible" is a measurement
    rather than an assumption
  * **which status rows are actually rendered in the HIGHLIGHT glyph set**,
    read from the nametable rather than inferred from a variable

A frame is a VIOLATION when a name is highlighted while no party actor owns
the turn -- `act_actor` is `$FF` or names an enemy. That is the Executive's
requirement stated as a predicate over observable state.

Authentic: the battle is entered through the controller and nothing is
injected. The three controlled scenarios §7 asks for are reached by entering
repeatedly and reporting which first actor each entry produced; the seed is
mixed from the frame counter, so the first actor varies between entries and
cannot be chosen without instrumentation.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tests"))
import support                                                   # noqa: E402

PTY_MAX, CB_EMPTY, ENEMY_BASE = 4, 0xFF, 4
STAGE = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
         0x30: "TURN_SELECT", 0x40: "ACTIVE"}


def rows(s):
    """[(highlighted?, first tile)] for the four status rows, from the NT."""
    out = []
    for slot in range(PTY_MAX):
        row = support.BT_UI_ROW + 2 + slot
        span = s.nt_span(support.BT_PANEL_NAME_COL, row,
                         support.BT_PANEL_NAME_MAX)
        out.append((any(t >= support.WTEXT_TILE_ALT_BASE for t in span),
                    span[0] if span else None))
    return out


def owned(s):
    """The party slot that legitimately owns the turn, or None."""
    if (s.u8("cb_turn") & 0xF0) != 0x40:
        return None
    a = s.u8("act_actor")
    if a == CB_EMPTY or a >= ENEMY_BASE:
        return None
    return a


def trace(s, frames):
    out = []
    for n in range(frames):
        hl = [i for i, (hi, _t) in enumerate(rows(s)) if hi]
        out.append({
            "frame": n,
            "stage": STAGE.get(s.u8("cb_turn") & 0xF0, "?"),
            "cursor": s.u8("cb_turn") & 0x0F,
            "act_actor": s.u8("act_actor"),
            "bt_actor": s.u8("bt_actor"),
            "phase": s.u8("bt_phase"),
            "mask": s.u8("ppu_mask"),
            "fade": s.u8("fade_level"),
            "highlighted": hl,
            "owner": owned(s),
        })
        s.nes.run_frames(1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom")
    ap.add_argument("--map")
    ap.add_argument("--dbg")
    ap.add_argument("--entries", type=int, default=6)
    ap.add_argument("--frames", type=int, default=40)
    a = ap.parse_args()

    print("M2F2-PRES-001 -- HIGHLIGHT OWNERSHIP, FRAME BY FRAME")
    print("=" * 78)
    print()
    print("  A frame VIOLATES the requirement when a status row is rendered in")
    print("  the highlight glyph set while no party actor owns the turn.")
    print()

    scenarios, violations_total, visible_violations = {}, 0, 0
    for entry in range(a.entries):
        s = support.BattleSession()
        s.nes.run_frames(40)
        s.enter_battle()
        tr = trace(s, a.frames)
        first = next((r["owner"] for r in tr if r["owner"] is not None), None)
        kind = ("party slot 0 first" if first == 0 else
                f"party slot {first} first" if first is not None else
                "no party actor within the window")
        # an enemy-first entry is one where the stage reached ACTIVE with an
        # enemy published before any party actor
        for r in tr:
            if (r["stage"] == "ACTIVE" and r["act_actor"] != CB_EMPTY
                    and r["act_actor"] >= ENEMY_BASE):
                kind = "enemy first"
                break
        bad = [r for r in tr if r["highlighted"] and r["owner"] is None]
        vis = [r for r in bad if r["mask"] != 0 and r["fade"] == 0]
        violations_total += len(bad)
        visible_violations += len(vis)
        scenarios.setdefault(kind, []).append(entry)

        print(f"  --- entry {entry}: {kind}")
        print(f"      frame  stage        cur act bt ph mask fade  "
              f"highlighted  owner")
        for r in tr[:14]:
            print(f"      {r['frame']:>5}  {r['stage']:<12} "
                  f"{r['cursor']:>3} {r['act_actor']:>3} {r['bt_actor']:>2} "
                  f"{r['phase']:>2} {r['mask']:>4} {r['fade']:>4}  "
                  f"{str(r['highlighted']):<12} {r['owner']}")
        if len(tr) > 14:
            print(f"      ... {len(tr) - 14} further frames recorded")
        print(f"      frames with a highlight and NO owner: {len(bad)}"
              f"   of which VISIBLE (mask on, fade 0): {len(vis)}")
        print()

    print("  SCENARIO COVERAGE")
    for kind, which in sorted(scenarios.items()):
        print(f"    {kind:<34} entries {which}")
    print()
    print(f"  TOTAL frames with a highlight and no valid owner  "
          f"{violations_total}")
    print(f"  of which VISIBLE                                  "
          f"{visible_violations}")
    print()
    print(f"  VERDICT: {'NO premature highlight observed' if visible_violations == 0 else 'PREMATURE HIGHLIGHT REPRODUCED'}")
    return 0 if visible_violations == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
