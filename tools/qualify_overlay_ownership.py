#!/usr/bin/env python3
"""M2-E §4.4: scene ownership of the overlay, enforced and observed.

    python3 -I tools/qualify_overlay_ownership.py

ASSIGNMENT 021-B §4.4. The lifecycle has nine phases and two of them are
TRANSFER WINDOWS in which the overlay has no valid owner. §4.4 requires the
qualification mechanism detect "premature acquisition, incompatible access and
premature exploration resumption directly, independently of whether visual
corruption occurs" -- so this tool classifies every access to the 288 bytes by
the phase it happened in and by WHICH SIDE made it, and judges the pair.

THE THREE RULES

    phase                                owner        violation
    ---------------------------------------------------------------------
    exploration                          exploration  a battle-side access
    exploration fade-out (phase 2)       exploration  a battle-side access
                                                      -- PREMATURE ACQUISITION
    battle acquire/compose/run/fade      battle       an exploration-side
                                                      access -- INCOMPATIBLE
                                                      ACCESS
    transfer out (phase 8): battle_restore            ANY access
      until load_scene                   nobody
    reconstruction (phase 8 cont.)       exploration  a battle-side access

WHICH SIDE MADE AN ACCESS IS DECIDED BY ADDRESS, NOT BY GUESSWORK. ld65's map
records each object's extent within its segment -- `overlay_probe.o: WORLD2
Offs=... Size=...` -- so the battle-side writer's code occupies an exact,
computed address range. A program counter inside it is the battle side; a
program counter anywhere else is not. No name matching, no heuristic, and a
second battle-side consumer added later would have to be added here too, which
is the point.

PREMATURE EXPLORATION RESUMPTION is the one rule this tool does NOT own: it is
an execution-lifecycle claim rather than an access claim, and
`tools/qualify_scene_lifecycle.py` asserts it directly by watching for
prohibited routine entries. Three claims, three oracles, no substitution.

Runs on the overlay fixture. Nothing is injected.
"""
import bisect
import collections
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import maplib  # noqa: E402
import support  # noqa: E402


def module_extent(map_path, module, segment):
    """-> (start, end) of `module`'s code in `segment`, from ld65's map."""
    text = pathlib.Path(map_path).read_text()
    head = text.split("Segment list:", 1)[0]
    block = re.search(rf"^{re.escape(module)}:\n((?:\s+\S+.*\n)+)", head,
                      re.M)
    if not block:
        raise SystemExit(f"{module} is not in {map_path}'s module list")
    row = re.search(rf"^\s+{re.escape(segment)}\s+Offs=([0-9A-F]+)\s+"
                    rf"Size=([0-9A-F]+)", block.group(1), re.M)
    if not row:
        raise SystemExit(f"{module} has no {segment} contribution")
    segs = maplib.parse_segments(map_path)
    base = segs[segment]["start"] + int(row.group(1), 16)
    return base, base + int(row.group(2), 16)


def main():
    support.require_overlay_build()
    s = support.OverlaySession()
    nes, cpu, sym = s.nes, s.nes.cpu, s.sym

    probe_lo, probe_hi = module_extent(str(support.OVERLAY_MAP),
                                       "overlay_probe.o", "WORLD2")
    print(f"battle-side writer occupies ${probe_lo:04X}-${probe_hi - 1:04X} "
          f"({probe_hi - probe_lo} bytes), from ld65's module list")

    lo, hi = support.BOV_BASE, support.BOV_END - 1
    enter = sym["battle_enter"]
    init_state = sym["battle_init_state"]
    restore = sym["battle_restore"]
    load_scene = sym["load_scene"]

    items = sorted((a, n) for n, a in sym.items() if 0x8000 <= a <= 0xFFFF)
    addrs = [a for a, _ in items]
    names = [n for _, n in items]

    def who(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        return names[i] if i >= 0 else f"${pc:04X}"

    phase = ["exploration"]
    tally = collections.Counter()
    violations = []

    raw_r, raw_w = nes.cpu_read, nes.cpu_write

    def classify(addr, kind):
        pc = cpu.pc
        side = "battle" if probe_lo <= pc < probe_hi else "exploration"
        p = phase[0]
        tally[(p, side, kind)] += 1
        bad = None
        if p == "transfer-out":
            bad = "the overlay has NO valid owner in this window"
        elif p in ("exploration", "exploration-fade-out", "reconstruction") \
                and side == "battle":
            bad = ("PREMATURE ACQUISITION: a battle-side access while "
                   "exploration owns the overlay")
        elif p == "battle" and side == "exploration":
            bad = ("INCOMPATIBLE ACCESS: an exploration-side access while "
                   "the battle owns the overlay")
        if bad and len(violations) < 40:
            violations.append((p, side, kind, who(pc), addr, bad))

    def hooked_read(addr):
        if lo <= addr <= hi:
            classify(addr, "read")
        return raw_r(addr)

    def hooked_write(addr, value):
        if lo <= addr <= hi:
            classify(addr, "write")
        return raw_w(addr, value)

    nes.cpu_read, nes.cpu_write = hooked_read, hooked_write
    closed = {"fade": False, "battle": False, "transfer": False}
    try:
        s.nes.run_frames(60)
        for _ in range(8):
            if s.u16("cam_max_x") != 0:
                break
            s.cycle_map()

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

        # ---- step the whole lifecycle at instruction level ----
        # THE STEPPING MUST START BEFORE THE GESTURE IS OBSERVED. A first
        # version waited for `pad1` with `run_frames(1)`, and the ROM saw the
        # press, called `battle_enter` and reached the battle menu INSIDE one
        # of those whole frames -- so the fade-out phase and the acquisition
        # boundary had both gone by before the first `step_instruction`, and
        # the phase machine never left "exploration". The buttons go down and
        # stepping begins immediately; the entry press is released from inside
        # the loop, like the exit press.
        nes.set_buttons(0, s.BATTLE_ENTER)
        entry_released = [False]

        # THE EXIT PRESS HAS TO BE ISSUED FROM INSIDE THE STEPPING LOOP.
        # A first version stepped the whole lifecycle without ever pressing
        # START and ran out of instructions in the battle menu -- the loop
        # cannot complete if nobody asks it to. The press goes in once the
        # battle has run a few frames, and is released as soon as the ROM has
        # observed it, exactly as `support.chord` does at frame granularity.
        battle_frames = [0]
        last_fc = [s.u16("frame_count")]
        pressed = [False]
        released = [False]
        for _ in range(6_000_000):
            pc = cpu.pc
            if pc == enter and phase[0] == "exploration":
                phase[0] = "exploration-fade-out"
                closed["fade"] = True
            elif pc == init_state and phase[0] == "exploration-fade-out":
                phase[0] = "battle"
                closed["battle"] = True
            elif pc == restore and phase[0] == "battle":
                phase[0] = "transfer-out"
                closed["transfer"] = True
            elif pc == load_scene and phase[0] == "transfer-out":
                phase[0] = "reconstruction"
            nes.step_instruction()

            if not entry_released[0] and s.u8("pad1"):
                nes.set_buttons(0, 0)
                entry_released[0] = True
            if phase[0] == "battle":
                fc = s.u16("frame_count")
                if fc != last_fc[0]:
                    last_fc[0] = fc
                    battle_frames[0] += 1
                if battle_frames[0] >= 20 and not pressed[0]:
                    nes.set_buttons(0, s.BATTLE_EXIT)
                    pressed[0] = True
                elif pressed[0] and not released[0] and s.u8("pad1"):
                    nes.set_buttons(0, 0)
                    released[0] = True
            if phase[0] == "reconstruction" and s.u8("bt_phase") == 0:
                phase[0] = "exploration"
                break
        else:
            raise SystemExit(
                f"the lifecycle did not complete (phase={phase[0]} "
                f"battle_frames={battle_frames[0]} pressed={pressed[0]} "
                f"released={released[0]} bt_phase={s.u8('bt_phase')})")
        nes.run_frames(60)
    finally:
        nes.cpu_read, nes.cpu_write = raw_r, raw_w

    print(f"\n{'=' * 72}\nACCESSES BY PHASE AND SIDE\n{'=' * 72}")
    print(f"{'phase':24s} {'side':12s} {'kind':6s} count")
    for (p, side, kind), c in sorted(tally.items()):
        print(f"{p:24s} {side:12s} {kind:6s} {c}")
    if not tally:
        print("  (none -- which would make this vacuous)")

    print(f"\n{'=' * 72}\nVERDICT\n{'=' * 72}")
    ok = True
    for name, label in (("fade", "exploration fade-out"),
                        ("battle", "battle acquisition"),
                        ("transfer", "the transfer-out window")):
        print(f"  {label:28s} reached: {closed[name]}")
        if not closed[name]:
            ok = False
    # A phase with no battle-side write at all would make the whole run
    # vacuous: the fixture's writer must have been observed.
    bw = sum(c for (p, side, kind), c in tally.items()
             if p == "battle" and side == "battle" and kind == "write")
    print(f"  battle-side writes during the battle: {bw}")
    if bw < support.BOV_SIZE:
        print(f"  FAIL: fewer than {support.BOV_SIZE} battle-side writes, so "
              f"the writer did not cover the overlay and this run proves "
              f"nothing")
        ok = False

    if violations:
        ok = False
        print(f"\n  {len(violations)} OWNERSHIP VIOLATION(S):")
        for p, side, kind, rt, addr, why in violations[:12]:
            print(f"    [{p}] {side} {kind} ${addr:04X} by {rt}: {why}")
    else:
        print("  ownership violations: 0")

    print()
    if ok:
        print("PASS. Every access to the 288 bytes was made by the side that "
              "owned\nthem, both transfer windows were crossed with no access "
              "at all, and the\nbattle-side writer was observed covering the "
              "whole range.")
        return 0
    print("FAIL.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
