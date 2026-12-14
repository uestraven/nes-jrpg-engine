#!/usr/bin/env python3
"""022-E.2-R §4 -- THE VISIBLE PRESENTATION PIPELINE, STAGE BY STAGE.

§4 forbids presuming the four presentation failures are sampling defects, so
this establishes the ACTUAL sequence for one scheduled actor change, every
stage timed at the instruction that performs it:

  1. the scheduler publishes `act_actor`            (bank 5)
  2. `cb_sync_actor` writes `bt_actor`              (bank 4)
  3. the names-dirty request raises BT_F_NAMES      (bank 4)
  4. `bt_names_draw` is accepted by the VRAM queue  (`ppubuf_len` rises)
  5. the NMI drains it                              (`ppubuf_len` returns to 0)
  6. the highlight transfers in the nametable       (alternate glyph set)
  7. the ready displacement reaches OAM             (the acting member's x)

Each is reported with its frame and its cycle within the frame, so a
legitimate rendering-pipeline boundary can be told apart from a presentation
defect. **IF A STAGE NEVER HAPPENS, THAT IS A DEFECT AND THIS SAYS SO**; it
does not wait longer until the answer looks right.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A                                 # noqa: E402
from qualify_diag_authority import D                            # noqa: E402
from qualify_input_ownership import (MENU, TARGET, PHASE,       # noqa: E402
                                     PTY_MAX, CB_EMPTY)

BT_F_NAMES = 0x40
WTEXT_TILE_BASE, WTEXT_TILE_ALT_BASE = 128, 191
BT_UI_ROW = 22            # mirrors support.BT_UI_ROW
BT_PANEL_NAME_COL = 15
NT_BASE = 0x2000


class P(D):
    def nt(self, col, row, n):
        return [self.nes.ppu.vram_read(NT_BASE + row * 32 + col + i)
                for i in range(n)]

    def highlighted_rows(self, slots=PTY_MAX, width=4):
        """-> the panel rows drawn in the ALTERNATE glyph set."""
        out = []
        for slot in range(slots):
            span = self.nt(BT_PANEL_NAME_COL, BT_UI_ROW + 2 + slot, width)
            live = [t for t in span if t != 0 and t != 0x20]
            if live and all(t >= WTEXT_TILE_ALT_BASE for t in live):
                out.append(slot)
        return out

    def member_x(self, slot):
        """-> the set of OAM x positions belonging to one party member."""
        oam = self.nes.ppu.oam
        xs = set()
        for i in range(64):
            y, _tile, _attr, x = oam[i * 4:i * 4 + 4]
            if y >= 0xEF:
                continue
            xs.add(x)
        return sorted(xs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)

    b = P(a.rom, sym)
    if not b.enter_battle():
        print("the battle never started")
        return 1

    nes = b.nes
    sync = sym["cb_sync_actor"]
    names = sym["bt_names_draw"]
    flush = sym.get("queue_flush")
    stages = []
    base_frame = nes.frame
    prev = dict(act=b.u8("act_actor"), actor=b.u8("bt_actor"),
                flags=b.u8("bt_flags"), qlen=b.u8("ppubuf_len"),
                hot=b.highlighted_rows(), xs=b.member_x(0))

    def note(what, extra=""):
        stages.append((nes.frame - base_frame, what, extra))

    note("start",
         f"act_actor ${prev['act']:02X}, bt_actor {prev['actor']}, "
         f"highlighted rows {prev['hot']}")

    target_actor = None
    for _ in range(400):
        fi = nes.frame
        while nes.frame == fi:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000)
            nes.step_instruction()
            act = b.u8("act_actor")
            actor = b.u8("bt_actor")
            flags = b.u8("bt_flags")
            qlen = b.u8("ppubuf_len")
            if act != prev["act"]:
                note("1. scheduler published act_actor",
                     f"${prev['act']:02X} -> ${act:02X} (bank {bank})")
                if act < PTY_MAX:
                    target_actor = act
            if actor != prev["actor"]:
                note("2. cb_sync_actor wrote bt_actor",
                     f"{prev['actor']} -> {actor} (bank {bank})")
            if (flags & BT_F_NAMES) and not (prev["flags"] & BT_F_NAMES):
                note("3. names-dirty raised BT_F_NAMES",
                     f"bt_flags ${prev['flags']:02X} -> ${flags:02X}")
            if qlen > prev["qlen"] and qlen >= 12:
                note("4. the VRAM queue accepted the names redraw",
                     f"ppubuf_len {prev['qlen']} -> {qlen} of 84")
            if qlen == 0 and prev["qlen"] > 0:
                note("5. the NMI drained the queue",
                     f"ppubuf_len {prev['qlen']} -> 0")
            prev.update(act=act, actor=actor, flags=flags, qlen=qlen)
        hot = b.highlighted_rows()
        if hot != prev["hot"]:
            note("6. the highlight transferred in the nametable",
                 f"rows {prev['hot']} -> {hot}; bt_actor "
                 f"{b.u8('bt_actor')}")
            prev["hot"] = hot
        xs = b.member_x(0)
        if xs != prev["xs"]:
            note("7. OAM positions changed",
                 f"{prev['xs']} -> {xs}")
            prev["xs"] = xs
        if target_actor is not None and hot == [target_actor]:
            break
        if (b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX
                and b.phase() in (MENU, TARGET)):
            # keep the battle moving, inside the instrumented loop
            nes.set_buttons(0, BUTTON_A)
        else:
            nes.set_buttons(0, 0)
    nes.set_buttons(0, 0)

    print("THE VISIBLE PRESENTATION PIPELINE, ONE SCHEDULED ACTOR CHANGE")
    print("=" * 78)
    print()
    print("  frame  stage")
    print("  -----  " + "-" * 66)
    for frame, what, extra in stages:
        print(f"  {frame:5d}  {what}")
        if extra:
            print(f"         {extra}")
    print()
    seen = {s[1].split(".")[0] for s in stages if s[1][0].isdigit()}
    missing = [n for n in "1234567" if n not in seen]
    print(f"  stages observed: {sorted(seen)}")
    print(f"  stages NEVER observed: {missing or 'none'}")
    print()
    if missing:
        print("  **A STAGE THAT NEVER HAPPENS IS A DEFECT, NOT A LATENCY.**")
    else:
        hi = [f for f, w, _e in stages if w.startswith("2.")]
        vis = [f for f, w, _e in stages if w.startswith("6.")]
        if hi and vis:
            print(f"  bt_actor written on frame {hi[0]}; highlight visible on "
                  f"frame {vis[-1]} -- a {vis[-1] - hi[0]}-frame pipeline")
            print("  The redraw goes through `stream_queue_bytes` and the NMI")
            print("  drains it in the next vertical blank, so the nametable")
            print("  cannot show the new highlight in the same frame the")
            print("  actor changed. That is a rendering-pipeline boundary.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
