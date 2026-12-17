#!/usr/bin/env python3
"""024-E-R1 CR01/CR02 -- the party HP discrepancy, read off the screen.

    python3 -I tools/measure_hp_display.py [--rom NAME]

**THE QUALIFICATION THAT PASSED READ MEMORY AND NEVER THE DIGITS.** M2-F.4's
evidence showed `cb_hp_*` falling under enemy attack, and it was true: the
resolver does damage the combatant HP. The Executive saw party HP never
decrease. Both observations can hold at once, and this tool is written to
find out whether they do by comparing FOUR things at the same instants:

  1. `cb_hp_*`   -- the authoritative combatant HP the resolver writes
  2. `pty_hp_*`  -- the PERSISTENT party HP, which no battle writes
  3. the status panel's rendered DIGITS, decoded from the nametable
  4. the damage figure in the outcome message

`H.ntChar` cannot read production text -- it decodes the diagnostic
encoding -- so the digits are decoded here against `WTEXT_TILE_BASE` and the
font's ASCII 32-94 repertoire, which is the same mapping `wtext` emits.

Prints a table at every enemy action and a verdict naming which of the four
disagree. Asserts nothing: this is the measurement CR01 asks for.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "tests"))
import support                                                # noqa: E402

CB_EMPTY, CB_ENEMY_BASE, PTY_MAX = 0xFF, 4, 4
AF_MISSED, AF_APPLIED = 0x01, 0x10
#: The production font: tile 128 is ASCII 32, running to ASCII 94.
WTEXT_TILE_BASE, WTEXT_FIRST = 128, 32


def decode(s, col, row, width):
    """The rendered text at (col,row), through the production font."""
    out = []
    for i in range(width):
        t = s.nt_tile(col + i, row)
        if t < WTEXT_TILE_BASE or t > WTEXT_TILE_BASE + (94 - 32):
            out.append("?")
        else:
            out.append(chr(WTEXT_FIRST + t - WTEXT_TILE_BASE))
    return "".join(out)


def panel_hp(s, slot):
    """-> the HP digits the status panel is DISPLAYING for this member."""
    row = support.BT_UI_ROW + 2 + slot
    return decode(s, support.BT_PANEL_HP_COL, row, support.BT_PANEL_DIGITS)


def cb_hp(s, slot):
    return s.u8("cb_hp_lo", slot) | (s.u8("cb_hp_hi", slot) << 8)


def pty_hp(s, slot):
    return s.u8("pty_hp_lo", slot) | (s.u8("pty_hp_hi", slot) << 8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=None)
    ap.add_argument("--actions", type=int, default=6)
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
    print(f"ROM: {a.rom or 'jrpg-engine-demo'}")
    print()
    print("at entry, per party slot:")
    print(f"{'slot':>5} {'cb_hp':>7} {'pty_hp':>7} {'panel digits':>14}")
    for i in range(PTY_MAX):
        print(f"{i:>5} {cb_hp(s, i):>7} {pty_hp(s, i):>7} "
              f"{panel_hp(s, i)!r:>14}")
    print()

    def party_turn():
        for _ in range(8):
            if s.u8("bt_cmd") == 1:          # MAGIC: consumes the turn, no
                break                        # damage dealt, no protection
            s.chord(support.BUTTON_DOWN)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)
        s.chord(support.BUTTON_A)

    seen = 0
    rows = []
    for _ in range(20000):
        actor = s.u8("act_actor")
        if (actor != CB_EMPTY and actor >= CB_ENEMY_BASE
                and s.u8("act_stage")):
            target = s.u8("act_target")
            before_cb = cb_hp(s, target) if target < PTY_MAX else None
            before_panel = (panel_hp(s, target) if target < PTY_MAX
                            else None)
            flags = 0
            msg = ""
            for _ in range(support.BT_ANIM_FRAMES
                           + support.BT_READ_FRAMES + 20):
                s.nes.run_frames(1)
                flags |= s.u8("act_flags")
                if s.u8("bt_phase") == support.BT_PHASE["MENU"] \
                        and s.u8("bt_timer") > 0:
                    line = decode(s, 1, support.BT_MSG_ROW + 1, 15).strip()
                    if line:
                        msg = line
                if s.u8("act_stage") == 0:
                    break
            if target < PTY_MAX:
                rows.append({
                    "actor": actor, "target": target,
                    "missed": bool(flags & AF_MISSED),
                    "applied": bool(flags & AF_APPLIED),
                    "cb_before": before_cb, "cb_after": cb_hp(s, target),
                    "pty": pty_hp(s, target),
                    "panel_before": before_panel,
                    "panel_after": panel_hp(s, target),
                    "msg": msg,
                })
                seen += 1
                if seen >= a.actions:
                    break
            continue
        if (actor != CB_EMPTY and actor < PTY_MAX
                and s.u8("bt_phase") in (support.BT_PHASE["MENU"],
                                         support.BT_PHASE["TARGET"])
                and s.u8("bt_timer") == 0 and s.u8("act_stage") == 0):
            party_turn()
            continue
        s.nes.run_frames(1)

    if not rows:
        print("NO ENEMY ACTION OBSERVED")
        return 1

    print(f"{'tgt':>4} {'result':>8} {'cb before':>10} {'cb after':>9} "
          f"{'pty_hp':>7} {'panel before':>13} {'panel after':>12}  message")
    for r in rows:
        res = "MISS" if r["missed"] else ("applied" if r["applied"] else "-")
        print(f"{r['target']:>4} {res:>8} {r['cb_before']:>10} "
              f"{r['cb_after']:>9} {r['pty']:>7} {r['panel_before']!r:>13} "
              f"{r['panel_after']!r:>12}  {r['msg']}")

    print()
    print("---- what disagrees ----")
    dmg = [r for r in rows if r["applied"] and not r["missed"]]
    cb_moved = [r for r in dmg if r["cb_after"] < r["cb_before"]]
    panel_moved = [r for r in dmg
                   if r["panel_after"] != r["panel_before"]]
    pty_moved = [r for r in dmg if r["pty"] != r["cb_before"]]
    print(f"  damaging actions observed          {len(dmg)}")
    print(f"  ... where cb_hp DECREASED          {len(cb_moved)}")
    print(f"  ... where the PANEL DIGITS changed {len(panel_moved)}")
    print(f"  ... where pty_hp differs from cb   {len(pty_moved)}")
    if dmg and cb_moved and not panel_moved:
        print()
        print("  **THE DISCREPANCY IS CONFIRMED AND IT IS THE DISPLAY.**")
        print("  The resolver damages the authoritative combatant HP and the")
        print("  status panel never shows it. A qualification that read")
        print("  `cb_hp_*` was right about the damage and silent about the")
        print("  screen, which is exactly what the Executive saw.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
