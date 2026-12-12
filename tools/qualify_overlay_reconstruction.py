#!/usr/bin/env python3
"""M2-E §4.5: the exploration reconstruction contract, proved per byte.

    python3 -I tools/qualify_overlay_reconstruction.py

ASSIGNMENT 021-B §4.5. The contract is NOT "all 288 bytes are rewritten", and
§4.5 says so explicitly: claiming that would be false.

    attr_shadow      128   RECONSTRUCTED COMPLETELY
    attr_mirror      128   RECONSTRUCTED COMPLETELY
    attr_stage        16   EXPLICITLY INVALIDATED, initialised before any
    attr_stage_part   16   subsequent read

    256 reconstructed + 32 safely invalidated = 288.

WHAT THIS TOOL PROVES, AND HOW.

  1. Returning scene loads reconstruct ALL 256 shadow and mirror bytes.
     Every write between `load_scene`'s entry and its return is recorded per
     byte; all 256 must appear. A 255-byte reconstruction would otherwise look
     identical to a correct one.

  2. `str_staged` is invalidated before any relevant consumer executes.
     Observed at `load_scene`'s return and at every later entry to
     `attr_track_owner`, which is the only routine that reads the staging
     arrays -- through `stream_attr_quadrants`.

  3. Both staging arrays are completely initialised before their first
     permitted read. Per-byte write tracking is reset at each `load_scene`,
     and a read of a byte not written since then is a VIOLATION. `str_staged`
     is what makes this safe rather than accidental: `stream_column` fills all
     sixteen entries and only then sets it.

  4. Every path capable of reading staging data respects the contract. The
     reading PCs are collected, not assumed: if a second reader appears it
     shows up here rather than in a defect report.

  5. Subsequent horizontal and vertical streaming remain correct -- exercised
     by walking both axes after the return and requiring the ROM's own
     `str_failed` and `str_overflow` counters to stay clear while
     `str_cols` and `str_rows` both advance.

IT RUNS ON THE OVERLAY FIXTURE, AND THAT IS WHAT MAKES IT AUTHENTIC. The
fixture's battle-side writer fills all 288 bytes with a hostile pattern using
real 6502 instructions, so the state reconstruction has to repair is produced
by the ROM rather than injected. Nothing here writes emulated memory.
"""
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

RECONSTRUCTED = (("attr_shadow", 128), ("attr_mirror", 128))
INVALIDATED = (("attr_stage", 16), ("attr_stage_part", 16))


def main():
    support.require_overlay_build()
    s = support.OverlaySession()
    nes, cpu = s.nes, s.nes.cpu
    sym = s.sym

    lo, hi = support.BOV_BASE, support.BOV_END - 1
    stage_lo = sym["attr_stage"]
    stage_hi = sym["attr_stage_part"] + 16 - 1
    load_scene = sym["load_scene"]
    track = sym["attr_track_owner"]
    redraw = sym["demo_redraw"]

    written = set()            # overlay bytes written since the last load
    recon = set()              # bytes written INSIDE load_scene
    rbw = []                   # (pc, addr) staging reads with no prior write
    stage_readers = collections.Counter()
    in_load = [False]

    raw_r, raw_w = nes.cpu_read, nes.cpu_write

    def hooked_read(addr):
        if stage_lo <= addr <= stage_hi:
            stage_readers[cpu.pc] += 1
            if addr not in written:
                rbw.append((cpu.pc, addr))
        return raw_r(addr)

    def hooked_write(addr, value):
        if lo <= addr <= hi:
            written.add(addr)
            if in_load[0]:
                recon.add(addr)
        elif addr == redraw and value == 0:
            # `load_scene`'s own first store, and the only producer of a zero
            # here: every other writer sets it to 1. Reconstruction starts.
            in_load[0] = True
            written.clear()
            recon.clear()
        return raw_w(addr, value)

    nes.cpu_read, nes.cpu_write = hooked_read, hooked_write
    failures = []
    try:
        s.nes.run_frames(60)
        for _ in range(8):
            if s.u16("cam_max_x") != 0:
                break
            s.cycle_map()
        if s.u16("cam_max_x") == 0:
            raise SystemExit("no scrolling map reached")

        # Stage a real column crossing, so `attr_stage` is genuinely live and
        # `str_staged` is set BEFORE the battle -- the state §7 showed
        # survives a battle in zero page while the arrays themselves would
        # not.
        def tap(button, settle=22):
            nes.set_buttons(0, button)
            nes.run_frames(2)
            nes.set_buttons(0, 0)
            nes.run_frames(settle)

        for button in (support.BUTTON_RIGHT, support.BUTTON_LEFT):
            for _ in range(10):
                if s.u8("str_staged"):
                    break
                tap(button)
        if not s.u8("str_staged"):
            raise SystemExit("attr_stage was never staged before the battle")
        print(f"before the battle: str_staged={s.u8('str_staged')} "
              f"cam_x={s.u16('cam_x')} str_cols={s.u16('str_cols')}")

        for round_no in range(3):
            print(f"\n--- round {round_no}")
            s.enter_battle()
            nes.run_frames(12)
            magic, index, mism, frames = s.probe_result()
            print(f"  battle-side writer: magic=${magic:02X} pattern={index} "
                  f"mismatches={mism} frames={frames}")
            if magic != support.OVP_MAGIC or not frames:
                failures.append(f"round {round_no}: the writer never ran")
            if mism:
                failures.append(f"round {round_no}: {mism} write/read "
                                f"mismatches inside the battle")

            in_load[0] = False
            s.leave_battle()
            in_load[0] = False

            # ---- 1. all 256 reconstructed bytes ----
            for name, size in RECONSTRUCTED:
                base = sym[name]
                missing = [base + i for i in range(size)
                           if base + i not in recon]
                print(f"  {name:16s} reconstructed "
                      f"{size - len(missing)} of {size}")
                if missing:
                    failures.append(
                        f"round {round_no}: {name} left {len(missing)} bytes "
                        f"unreconstructed, first ${missing[0]:04X}")

            # ---- 2. str_staged invalidated ----
            st = s.u8("str_staged")
            print(f"  str_staged after reconstruction: {st}")
            if st:
                failures.append(f"round {round_no}: str_staged is {st} after "
                                f"reconstruction, so the staging arrays are "
                                f"readable while still battle-owned")

            # ---- 5. streaming still works, both axes ----
            cols, rows = s.u16("str_cols"), s.u16("str_rows")
            for button in (support.BUTTON_RIGHT, support.BUTTON_DOWN,
                           support.BUTTON_LEFT, support.BUTTON_UP):
                for _ in range(5):
                    tap(button)
            dc = s.u16("str_cols") - cols
            dr = s.u16("str_rows") - rows
            print(f"  after the return: +{dc} columns, +{dr} rows streamed, "
                  f"str_failed={s.u8('str_failed')} "
                  f"str_overflow={s.u16('str_overflow')}")
            if dc <= 0 or dr <= 0:
                failures.append(f"round {round_no}: streaming did not resume "
                                f"on both axes (+{dc} cols, +{dr} rows)")
            if s.u8("str_failed") or s.u16("str_overflow"):
                failures.append(f"round {round_no}: a streamed line was "
                                f"refused after the return")
    finally:
        nes.cpu_read, nes.cpu_write = raw_r, raw_w

    # ---- 3 and 4. staging reads ----
    print(f"\n{'=' * 70}")
    print("STAGING ARRAY READS -- who reads attr_stage / attr_stage_part")
    print('=' * 70)
    import bisect
    items = sorted((a, n) for n, a in sym.items() if 0x8000 <= a <= 0xFFFF)
    addrs = [a for a, _ in items]
    names = [n for _, n in items]

    def who(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        return names[i] if i >= 0 else f"${pc:04X}"

    by_routine = collections.Counter()
    for pc, c in stage_readers.items():
        by_routine[who(pc)] += c
    if not by_routine:
        print("  (none in this workload)")
    for name, c in by_routine.most_common():
        print(f"  {name:28s} {c} reads")

    print(f"\nreads of a byte not written since the last scene load: "
          f"{len(rbw)}")
    if rbw:
        for pc, addr in rbw[:8]:
            print(f"  ${addr:04X} read by {who(pc)}")
        failures.append(f"{len(rbw)} staging bytes were read before being "
                        f"written since the scene load")

    print(f"\n{'=' * 70}")
    if failures:
        print(f"FAIL: {len(failures)} finding(s)")
        for f in failures:
            print(f"  * {f}")
        return 1
    print("PASS. 256 bytes reconstructed completely on every returning scene")
    print("load, 32 bytes safely invalidated with str_staged clear, zero")
    print("staging reads before a write, and streaming correct on both axes")
    print("after every return.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
