#!/usr/bin/env python3
"""022-E.2 supplement §2 -- IS `bt_next_actor` ACTUALLY REACHED?

The production control sweep recorded `manual_cycle` as a prevented condition
because `cb_sync_actor` restores `bt_actor` on the next frame. **The review
rejects that classification**: next-update restoration is not prevention of a
TRANSIENT unauthorized actor selection. So this observes, at the instruction
boundary and in both the clean and the control build:

  * every write to `bt_actor`, with the bank and the instruction address;
  * whether `bt_next_actor` is entered at all;
  * whether `bt_actor` ever holds a value the scheduler did not publish, and
    for how many frames;
  * whether any ACTED bit or `cb_turn` moved.

A transient unauthorized value IS an unauthorized presentation actor change,
and this reports it as one.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_LEFT, BUTTON_RIGHT      # noqa: E402
from qualify_diag_authority import D                            # noqa: E402
from qualify_input_ownership import MENU, TARGET, PTY_MAX, CB_EMPTY  # noqa: E402

ACTED = 0x10
CB_MAX = 8


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=120)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)

    b = D(a.rom, sym)
    if not b.enter_battle():
        print("the battle never started")
        return 1
    for _ in range(900):
        if (b.u8("act_actor") < PTY_MAX and b.phase() == MENU
                and (b.u8("cb_turn") & 0xF0) == 0x40):
            break
        if (b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX
                and b.phase() in (MENU, TARGET)):
            b.tap(BUTTON_A)
        b.nes.run_frames(1)

    nes = b.nes
    next_actor = sym.get("bt_next_actor")
    sync = sym["cb_sync_actor"]
    entered = 0
    writes = []
    mismatch_frames = 0
    turn0 = b.u8("cb_turn")
    acted0 = [b.u8("cb_flags", i) & ACTED for i in range(CB_MAX)]
    prev_actor = b.u8("bt_actor")

    print("THE RETIRED MANUAL CYCLE, AT THE INSTRUCTION BOUNDARY")
    print("=" * 78)
    print()
    print(f"  ROM {pathlib.Path(a.rom).name}")
    print(f"  `bt_next_actor` at ${next_actor:04X}" if next_actor else
          "  `bt_next_actor` is not exported")
    print()

    for f in range(a.frames):
        nes.set_buttons(0, (BUTTON_LEFT if f % 4 == 0 else
                            BUTTON_RIGHT if f % 4 == 2 else 0))
        fi = nes.frame
        while nes.frame == fi:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000)
            if next_actor is not None and pc == next_actor and bank == 4:
                entered += 1
            nes.step_instruction()
            now = b.u8("bt_actor")
            if now != prev_actor:
                writes.append((f, prev_actor, now, bank,
                               b.u8("act_actor")))
                prev_actor = now
        # a frame-granular record of disagreement between the published
        # actor and the presentation actor
        act = b.u8("act_actor")
        if act != CB_EMPTY and act < PTY_MAX and b.u8("bt_actor") != act:
            mismatch_frames += 1
    nes.set_buttons(0, 0)

    unauthorized = [w for w in writes if w[2] != w[4]]
    print(f"  `bt_next_actor` ENTERED                      {entered}")
    print(f"  writes to `bt_actor`                         {len(writes)}")
    print(f"  writes to a value the scheduler had NOT")
    print(f"  published at that instant                    "
          f"**{len(unauthorized)}**")
    print(f"  frames where the presentation actor disagreed")
    print(f"  with the published actor                     "
          f"**{mismatch_frames}**")
    print(f"  `cb_turn` moved                              "
          f"{b.u8('cb_turn') != turn0}")
    acted1 = [b.u8("cb_flags", i) & ACTED for i in range(CB_MAX)]
    print(f"  ACTED bits changed                           {acted1 != acted0}")
    print()
    if writes:
        print("  the first few writes (frame, from, to, bank, act_actor):")
        for w in writes[:8]:
            flag = "  <-- UNAUTHORIZED" if w[2] != w[4] else ""
            print(f"    {w}{flag}")
        print()
    ok = entered == 0 and not unauthorized and mismatch_frames == 0
    print(f"VERDICT: {'the retired input reaches nothing and no unauthorized presentation actor exists' if ok else 'AN UNAUTHORIZED ACTOR SELECTION OCCURRED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
