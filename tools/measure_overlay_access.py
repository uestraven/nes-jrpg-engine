#!/usr/bin/env python3
"""021-A §4, §5, §8, §9: who actually touches the overlay candidate, and when.

    python3 -I tools/measure_overlay_access.py

INVESTIGATIVE INSTRUMENTATION FOR ASSIGNMENT 021-A. It reads the production ROM
and changes nothing -- no production source, no linker configuration, no
artifact -- and it is not part of any gate. §3 requires such experiments be
identified explicitly; this is one.

THREE QUESTIONS, ALL ANSWERED BY MEASUREMENT RATHER THAN BY READING THE CODE.

1. §9 -- while the battle owns the scene, is any candidate byte read or
   written? Every access is attributed to the program counter of the
   instruction that made it, so a shared service reached from the battle
   cannot hide behind the module it lives in.

2. §8 -- after a scene load, is any candidate byte READ BEFORE IT IS WRITTEN?
   Every candidate byte is marked unwritten at each `load_scene`; a read of an
   unwritten byte is recorded with the reading PC. Those are precisely the
   bytes an overlay must initialise, because today they hold whatever the
   previous scene -- or the boot RAM clear -- left.

3. §5 -- which candidate bytes are never touched at all over the workload.
   A byte nothing reaches is overlay-eligible with no reconstruction
   requirement, and possibly reclaimable outright.

METHOD. `cpu_read` and `cpu_write` are wrapped on the emulator instance, so
every access the CPU makes is seen, including indirect and indexed ones that no
grep over the source can find. The access is attributed to the nearest
preceding exported code symbol at or below the program counter at the moment of
the access.

ATTRIBUTION IS TO THE ROUTINE, NOT THE INSTRUCTION. The program counter is read
inside the hook, so it has already advanced past the opcode byte of the
instruction making the access. That is accurate to the enclosing routine, which
is the granularity reported, and it avoids a per-instruction Python callback
that made the same workload tens of minutes slower.

`written_since_load` is reset when `load_scene` stores zero to `demo_redraw`,
which is its own first instruction and the only producer of that value.

THE WORKLOAD IS A SAMPLE, NOT AN EXHAUSTIVE WORST CASE. It boots, walks a
scrolling map until a column crossing has staged palettes, enters a battle,
drives the interface, leaves, and resumes exploration. A byte reported as
untouched is untouched BY THIS WORKLOAD.
"""
import bisect
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

#: The conservative 432-byte candidate of assignment 021-A §5.
CANDIDATE = [
    ("row_buf_top", 32), ("row_buf_bot", 32), ("attr_buf", 64),
    ("scene_tmp", 16), ("attr_shadow", 128), ("attr_mirror", 128),
    ("attr_stage", 16), ("attr_stage_part", 16),
]

#: Read for context, never proposed for the overlay: §5 requires the entity
#: table be assessed separately and not silently folded into the proposal.
SEPARATE = [("ent_def", 8), ("ent_mt_x", 8), ("ent_mt_y", 8),
            ("ent_off_x", 8), ("ent_off_y", 8), ("ent_dir", 8),
            ("ent_step", 8), ("ent_pose", 8), ("ent_walk", 8),
            ("ent_flags", 8), ("ent_timer", 8), ("ent_beh", 8)]


def code_symbols(sym):
    """-> sorted (addr, name) for PRG symbols, for attributing a PC."""
    items = sorted((a, n) for n, a in sym.items() if 0x8000 <= a <= 0xFFFF)
    return [a for a, _ in items], [n for _, n in items]


def main():
    s = support.BattleSession()
    s.nes.run_frames(60)
    sym = s.sym
    addrs, names = code_symbols(sym)

    def who(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        return names[i] if i >= 0 else f"${pc:04X}"

    ranges = []
    for n, ln in CANDIDATE + SEPARATE:
        base = sym[n]
        ranges.append((base, base + ln - 1, n, ln))
    lo = min(r[0] for r in ranges)
    hi = max(r[1] for r in ranges)

    def owner(addr):
        for b, e, n, _ in ranges:
            if b <= addr <= e:
                return n, addr - b
        return None, None

    # ---- state the hooks maintain ----
    phase = ["boot"]
    reads = collections.Counter()      # (phase, symbol, routine) -> count
    writes = collections.Counter()
    touched = set()                    # absolute addresses ever accessed
    written_since_load = set()
    rbw = collections.Counter()        # (symbol, routine) -> count
    rbw_bytes = set()
    nes = s.nes
    redraw = sym["demo_redraw"]
    raw_read, raw_write = nes.cpu_read, nes.cpu_write

    cpu = nes.cpu

    def hooked_read(addr):
        if lo <= addr <= hi:
            n, off = owner(addr)
            if n is not None:
                touched.add(addr)
                rt = who(cpu.pc)
                reads[(phase[0], n, rt)] += 1
                if addr not in written_since_load:
                    rbw[(n, rt)] += 1
                    rbw_bytes.add(addr)
        return raw_read(addr)

    def hooked_write(addr, value):
        if lo <= addr <= hi:
            n, off = owner(addr)
            if n is not None:
                touched.add(addr)
                writes[(phase[0], n, who(cpu.pc))] += 1
                written_since_load.add(addr)
        elif addr == redraw and value == 0:
            # `load_scene`'s own first store, and the only producer of a zero
            # here: every other writer sets it to 1.
            written_since_load.clear()
        return raw_write(addr, value)

    nes.cpu_read = hooked_read
    nes.cpu_write = hooked_write

    def frames(count):
        nes.run_frames(count)

    def tap(button, settle=22):
        nes.set_buttons(0, button)
        frames(2)
        nes.set_buttons(0, 0)
        frames(settle)

    # ---------------------------------------------------------------- walk
    phase[0] = "exploration"
    for _ in range(8):
        if s.u16("cam_max_x") != 0:
            break
        nes.set_buttons(0, s.MAP_SELECT)
        frames(4)
        nes.set_buttons(0, 0)
        frames(40)
    assert s.u16("cam_max_x") != 0, "no scrolling map reached"

    # BOTH AXES, AND THE COUNTERS PROVE IT. A first version walked east only,
    # which never calls `stream_row` -- so `row_buf_bot` read as "never
    # touched" and would have been reported as dead allocation when it is
    # live. `str_cols` and `str_rows` are the ROM's own counters; requiring
    # both non-zero is what makes this workload cover the streamer.
    def walk_until(counter, buttons, taps=12):
        for button in buttons:
            for _ in range(taps):
                if s.u16(counter) != 0:
                    return True
                tap(button)
        return s.u16(counter) != 0

    assert walk_until("str_cols", (support.BUTTON_RIGHT, support.BUTTON_LEFT)), \
        "no column was ever streamed"
    assert walk_until("str_rows", (support.BUTTON_DOWN, support.BUTTON_UP)), \
        "no row was ever streamed"
    assert s.u8("str_staged") != 0, "attr_stage was never filled"
    print(f"exploration: demo_map={s.u8('demo_map')} cam_x={s.u16('cam_x')} "
          f"cam_y={s.u16('cam_y')} cam_max_x={s.u16('cam_max_x')} "
          f"str_cols={s.u16('str_cols')} str_rows={s.u16('str_rows')} "
          f"str_staged={s.u8('str_staged')}")

    # --------------------------------------------------------------- battle
    nes.set_buttons(0, s.BATTLE_ENTER)
    frames(4)
    nes.set_buttons(0, 0)
    # THE PHASE MARKER MUST NOT OPEN EARLY. A first version set it right after
    # the gesture, which swept in the last exploration frame -- and the entity
    # table then showed 23 "battle" accesses that were really `anim_advance`,
    # `ent_update_all`, `behaviour` and `pace_h` running one frame before
    # `battle_enter` took the loop. `bt_phase` leaving OFF is the exact
    # instant the battle owns the scene: `battle_init_state` sets it, and
    # `battle_enter`'s entry `fade_out` has already finished by then with no
    # exploration code running during it.
    for _ in range(200):
        frames(1)
        if s.in_battle():
            break
    assert s.in_battle(), "the battle never started"
    phase[0] = "battle"
    for _ in range(200):
        frames(1)
        if s.u8("ppu_mask") != 0 and s.u8("fade_level") == 0:
            break
    print(f"battle: bt_phase={s.u8('bt_phase')}")

    # Drive the interface so the scene does real work: menu, submenu, target.
    for button in (support.BUTTON_DOWN, support.BUTTON_A, support.BUTTON_DOWN,
                   support.BUTTON_A, support.BUTTON_B, support.BUTTON_A):
        nes.set_buttons(0, button)
        frames(3)
        nes.set_buttons(0, 0)
        frames(12)

    nes.set_buttons(0, s.BATTLE_EXIT)
    frames(4)
    nes.set_buttons(0, 0)
    for _ in range(400):
        frames(1)
        if not s.in_battle():
            break
    assert not s.in_battle(), "the battle never exited"

    # ------------------------------------------------- resumed exploration
    phase[0] = "post-battle"
    frames(120)
    for button in (support.BUTTON_RIGHT, support.BUTTON_DOWN,
                   support.BUTTON_LEFT, support.BUTTON_UP):
        for _ in range(4):
            tap(button)
    print(f"resumed: demo_map={s.u8('demo_map')} cam_x={s.u16('cam_x')} "
          f"cam_y={s.u16('cam_y')} str_cols={s.u16('str_cols')} "
          f"str_rows={s.u16('str_rows')} str_staged={s.u8('str_staged')}")

    nes.cpu_read, nes.cpu_write = raw_read, raw_write

    # ----------------------------------------------------------- reporting
    cand_names = [n for n, _ in CANDIDATE]
    print(f"\n{'=' * 72}")
    print("1. ACCESSES DURING THE BATTLE (§9)")
    print('=' * 72)
    during = [(k, v) for k, v in list(reads.items()) + list(writes.items())
              if k[0] == "battle" and k[1] in cand_names]
    if not during:
        print("  NONE. No instruction executed while the battle owned the")
        print("  scene read or wrote any of the 432 candidate bytes.")
    else:
        for (ph, nm, rt), v in sorted(during):
            print(f"  {nm:16s} via {rt:24s} x{v}")

    ent_names = [n for n, _ in SEPARATE]
    ent_during = sum(v for k, v in list(reads.items()) + list(writes.items())
                     if k[0] == "battle" and k[1] in ent_names)
    print(f"\n  entity table (assessed separately, NOT proposed): "
          f"{ent_during} accesses during battle")
    ent_rows = collections.Counter()
    for k, v in list(reads.items()) + list(writes.items()):
        if k[0] == "battle" and k[1] in ent_names:
            ent_rows[k[2]] += v
    for rt, v in ent_rows.most_common():
        print(f"    via {rt:28s} x{v}")

    print(f"\n{'=' * 72}")
    print("2. READ BEFORE WRITTEN SINCE THE LAST load_scene (§8)")
    print('=' * 72)
    if not rbw:
        print("  NONE. Every candidate byte read after a scene load had been")
        print("  written since that load.")
    else:
        for (nm, rt), v in sorted(rbw.items(), key=lambda kv: -kv[1]):
            if nm in cand_names:
                print(f"  {nm:16s} read by {rt:24s} x{v}")
        bad = sorted(a for a in rbw_bytes
                     if owner(a)[0] in cand_names)
        print(f"\n  distinct candidate bytes involved: {len(bad)}")
        by_sym = collections.Counter(owner(a)[0] for a in bad)
        for nm, c in by_sym.most_common():
            print(f"    {nm:16s} {c} bytes")

    print(f"\n{'=' * 72}")
    print("3. CANDIDATE BYTES NEVER TOUCHED BY THIS WORKLOAD (§5)")
    print('=' * 72)
    for n, ln in CANDIDATE:
        base = sym[n]
        hit = sum(1 for i in range(ln) if base + i in touched)
        flag = "  <-- NEVER TOUCHED" if hit == 0 else ""
        print(f"  ${base:04X} {n:16s} {hit:3d} of {ln:3d} bytes "
              f"touched{flag}")

    print(f"\n{'=' * 72}")
    print("4. EVERY ROUTINE THAT TOUCHED THE CANDIDATE, BY PHASE")
    print('=' * 72)
    agg = collections.defaultdict(lambda: [0, 0])
    for (ph, nm, rt), v in reads.items():
        if nm in cand_names:
            agg[(ph, rt)][0] += v
    for (ph, nm, rt), v in writes.items():
        if nm in cand_names:
            agg[(ph, rt)][1] += v
    for ph in ("boot", "exploration", "battle", "post-battle"):
        rows = sorted(((rt, r, w) for (p, rt), (r, w) in agg.items()
                       if p == ph), key=lambda t: -(t[1] + t[2]))
        print(f"\n  {ph}:")
        if not rows:
            print("    (no candidate access)")
        for rt, r, w in rows:
            print(f"    {rt:28s} reads {r:7d}  writes {w:7d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
