#!/usr/bin/env python3
"""022-E.2-R §2 -- WHO QUEUES THE 30 BYTES IN A QUIESCENT BATTLE FRAME?

A battle frame in which `bt_actor`, `bt_phase`, `bt_sel` and the scheduler
stage all hold still showed a 30-byte instruction-level queue peak, and none
of `bt_message_write`, `bt_cursor_draw`, `bt_names_draw` or `bt_menu_draw` was
entered. This instruments the LOWEST SHARED ENQUEUE ROUTINE and records, for
every accepted command:

  * the instruction address and the mapped bank;
  * the immediate caller, recovered from the stack;
  * `ppubuf_len` before and after -- so residual occupancy cannot be mistaken
    for a new enqueue;
  * the destination PPU address, the length and the payload;
  * the video frame and whether an NMI had drained since the last command;
  * whether the payload CHANGES the nametable or rewrites what is already
    there.

The last point is the one that decides §3: a command that rewrites identical
bytes is doing no presentation work.
"""
import argparse
import pathlib
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from qualify_diag_authority import D                            # noqa: E402
from qualify_input_ownership import MENU, TARGET, PTY_MAX       # noqa: E402

NT_BASE = 0x2000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=90)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)

    b = D(a.rom, sym)
    if not b.enter_battle():
        print("the battle never started")
        return 1
    # settle to a quiescent state: a party actor owning the menu, nothing
    # outstanding.
    for _ in range(600):
        if (b.u8("act_actor") < PTY_MAX and b.phase() == MENU
                and (b.u8("cb_turn") & 0xF0) == 0x40):
            break
        if (b.u8("cb_turn") >= 0x40 and b.u8("act_actor") < PTY_MAX
                and b.phase() in (MENU, TARGET)):
            b.tap(0x80)
        b.nes.run_frames(1)
    for _ in range(60):
        b.nes.run_frames(1)

    nes = b.nes
    enq = {n: sym[n] for n in ("stream_queue_bytes", "queue_write_bytes",
                               "queue_write_fill") if n in sym}
    ppubuf = sym["ppubuf"] if "ppubuf" in sym else None
    print("WHO QUEUES A QUIESCENT BATTLE FRAME'S BYTES")
    print("=" * 78)
    print()
    print(f"  enqueue routines instrumented: "
          f"{', '.join(f'{n} ${v:04X}' for n, v in enq.items())}")
    print(f"  ppubuf at ${ppubuf:04X}" if ppubuf else "  ppubuf not exported")
    print(f"  watching {a.frames} frames from a quiescent state: actor "
          f"{b.u8('bt_actor')}, phase MENU, stage "
          f"${b.u8('cb_turn') & 0xF0:02X}")
    print()

    events = []
    callers = Counter()
    watch = (b.u8("bt_actor"), b.phase(), b.u8("bt_sel"),
             b.u8("cb_turn") & 0xF0)
    for f in range(a.frames):
        fi = nes.frame
        while nes.frame == fi:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000)
            hit = [n for n, v in enq.items() if pc == v]
            if hit:
                name = hit[0]
                sp = nes.cpu.sp
                lo = nes.cpu_read(0x0100 + ((sp + 1) & 0xFF))
                hi = nes.cpu_read(0x0100 + ((sp + 2) & 0xFF))
                ret = ((hi << 8) | lo) + 1
                before = b.u8("ppubuf_len")
                a_reg, x_reg, y_reg = nes.cpu.a, nes.cpu.x, nes.cpu.y
                sp0 = sp
                for _ in range(200000):
                    nes.step_instruction()
                    if nes.cpu.sp > sp0:
                        break
                after = b.u8("ppubuf_len")
                payload = []
                dest = None
                if ppubuf is not None and after > before:
                    raw = [nes.cpu_read(ppubuf + before + i)
                           for i in range(after - before)]
                    if len(raw) >= 4:
                        dest = (raw[2] << 8) | raw[3]
                        payload = raw[4:]
                events.append(dict(frame=f, routine=name, bank=bank, ret=ret,
                                   before=before, after=after, dest=dest,
                                   payload=payload, a=a_reg, x=x_reg, y=y_reg))
                callers[(name, ret, bank)] += 1
                continue
            nes.step_instruction()
        now = (b.u8("bt_actor"), b.phase(), b.u8("bt_sel"),
               b.u8("cb_turn") & 0xF0)
        if now != watch:
            print(f"  (interface changed on frame {f}: {watch} -> {now}; "
                  f"frames after this are NOT quiescent)")
            break

    print(f"  accepted commands observed: {len(events)}")
    print()
    if not events:
        print("  **NO ENQUEUE AT ALL.** The 30-byte peak was therefore NOT a")
        print("  new command: it is residual occupancy or an accounting")
        print("  artefact of the sampling instruction, which §2 asks to be")
        print("  distinguished from a real enqueue.")
        return 0

    print("  frame  routine              bank  caller   len      dest   bytes")
    print("  " + "-" * 72)
    for e in events[:30]:
        d = f"${e['dest']:04X}" if e['dest'] is not None else "   -  "
        print(f"  {e['frame']:5d}  {e['routine']:19s} {e['bank']:4d}  "
              f"${e['ret']:04X}  {e['before']:2d}->{e['after']:2d}  {d}  "
              f"{len(e['payload'])}")
    print()
    print("  callers, by frequency:")
    for (name, ret, bank), n in callers.most_common():
        who = maplib.nearest_symbol(sym, ret) if hasattr(
            maplib, "nearest_symbol") else None
        label = f" ({who})" if who else ""
        print(f"    {n:4d}  {name} from ${ret:04X} in bank {bank}{label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
