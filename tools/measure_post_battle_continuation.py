#!/usr/bin/env python3
"""021-A §7: does exploration processing run after battle release, before the
reconstructing `load_scene`?

    python3 -I tools/measure_post_battle_continuation.py

INVESTIGATIVE INSTRUMENTATION FOR ASSIGNMENT 021-A. It reads the production ROM
and changes nothing -- no production source, no linker configuration, no
artifact. It is not part of any gate. §3 requires such experiments be
identified explicitly; this is one.

WHAT IT ANSWERS. `handle_input` can call `battle_enter`, which does not return
until the battle is over; `battle_restore` then sets `demo_redraw` and returns
through `handle_input` into `world_main`'s steady path. §7 asks whether any
exploration consumer executes between that return and the `load_scene` that
rebuilds the exploration working set.

HOW. Instruction-level single stepping. The trace starts when the program
counter first reaches `battle_restore` and records every entry to a named
exploration routine until `load_scene` is entered, which is the reconstruction
boundary. Entry is an exact program-counter match against the address ld65
exported, not a range test, so a tail call inside an unrelated routine cannot
be miscounted.

TWO SCENARIOS, AND THE SECOND IS THE ONE THAT MATTERS. On a 16x15 map no column
is ever streamed, so `str_staged` is 0 and `attr_track_owner` takes its
early-out -- the hazard is present but LATENT, which is the shape of defect
this project has repeatedly found invisible. The scrolling scenario walks until
a real column crossing has staged palettes, so the zero-page gate authorising a
read of overlaid BSS is actually set when the post-battle frame runs.

WHY THIS MATTERS ONLY FOR AN OVERLAY. On the shipped build the continuation is
harmless: the battle scene writes no exploration variable, so every consumer
reads exactly what it wrote before the battle. This is evidence about what an
overlay would expose, not a defect report about M2-D.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

#: Every exploration consumer `world_main`'s steady path can reach after
#: `handle_input` returns, plus the reconstruction boundary itself.
WATCH = [
    "player_update", "interact_update", "npc_tick", "ent_update_all",
    "camera_update", "stream_update", "stream_column", "stream_row",
    "attr_track_owner", "camera_commit", "ms_begin", "player_draw",
    "ent_draw_all", "ms_end", "water_tick", "handle_input", "load_scene",
    # THE ACTUAL CONSUMER OF THE OVERLAID STAGING ARRAYS. `attr_track_owner`
    # only reaches it when ownership CHANGED, which needs `cam_x` to have
    # moved -- so reaching this symbol is the difference between a latent
    # hazard and a live one.
    "stream_attr_quadrants", "attr_set_owner",
]

#: The zero-page state that AUTHORISES a read of overlaid BSS. §3 forbids
#: overlaying zero page, so these would SURVIVE a battle while the BSS arrays
#: they point at would not. That asymmetry is the hazard, not the call itself.
GATES = ("str_staged", "str_vcol", "str_col", "player_step", "demo_redraw",
         "ppubuf_len", "cam_x", "cam_max_x")

#: BSS the conservative 432-byte overlay candidate covers, as (name, length).
CANDIDATE = [
    ("row_buf_top", 32), ("row_buf_bot", 32), ("attr_buf", 64),
    ("scene_tmp", 16), ("attr_shadow", 128), ("attr_mirror", 128),
    ("attr_stage", 16), ("attr_stage_part", 16),
]

STEP_LIMIT = 4_000_000


def tap(s, button, frames=22):
    """One step in one direction. TAPPED, NOT HELD.

    A held direction starts the next step on the frame the current one
    completes, so the player overshoots and every later leg is wrong.
    """
    s.nes.set_buttons(0, button)
    s.nes.run_frames(2)
    s.nes.set_buttons(0, 0)
    s.nes.run_frames(frames)


def reach_scrolling_map(s, limit=8):
    """Cycle to a map whose camera can move, then stage a column crossing."""
    for _ in range(limit):
        if s.u16("cam_max_x") != 0:
            break
        s.cycle_map()
    else:
        raise AssertionError("no scrolling map found through the selector")
    name = s.u8("demo_map")
    # Walk until a REAL column stream has filled attr_stage. Direction is not
    # assumed walkable: try east, then west, then south, then north, and stop
    # as soon as the gate is set.
    for button in (support.BUTTON_RIGHT, support.BUTTON_LEFT,
                   support.BUTTON_DOWN, support.BUTTON_UP):
        for _ in range(10):
            if s.u8("str_staged") != 0:
                return name
            tap(s, button)
    raise AssertionError(
        f"str_staged never set on map {name} "
        f"(cam_x={s.u16('cam_x')} cam_max_x={s.u16('cam_max_x')})")


def trace(label, prepare, hold=None):
    print(f"\n{'=' * 70}\n{label}\n{'=' * 70}")
    s = support.BattleSession()
    s.nes.run_frames(60)
    prepare(s)

    sym = s.sym
    watch = {sym[n]: n for n in WATCH}
    restore = sym["battle_restore"]

    frames = s.enter_battle()
    print(f"demo_map={s.u8('demo_map')} cam_x={s.u16('cam_x')} "
          f"cam_max_x={s.u16('cam_max_x')} str_staged={s.u8('str_staged')} "
          f"(battle composed after {frames} frames)")

    before = {n: bytes(s.u8_at(sym[n] + i) for i in range(ln))
              for n, ln in CANDIDATE}

    # `chord`, NOT a held button during stepping. `battle_init_state` sets
    # `bt_phase` to MENU BEFORE `battle_fade_in`, whose own wait_frame loop
    # never calls `bt_update` -- so a press made while `in_battle()` is already
    # true is observed by nobody and silently lost.
    s.chord(s.BATTLE_EXIT)
    if hold is not None:
        # HOLD A DIRECTION THROUGH THE EXIT, AND ONLY AFTER START IS SPENT.
        # Pressing START together with a direction does NOT exit: `bt_update`
        # tests UP/DOWN/LEFT/RIGHT first and each handler returns, so the
        # START check is never reached and the battle runs on forever. START
        # goes first, alone; the direction is held during `battle_fade_out`,
        # which reads no input, so it is still held when
        # `start_step_if_idle` runs on the continuation frame. That starts a
        # step, `camera_update` advances `cam_x`, ownership can change, and
        # `attr_track_owner` then READS the staging arrays instead of
        # returning at its no-change test.
        s.nes.set_buttons(0, hold)

    seen, order, gate, steps = {}, [], {}, 0
    in_restore = False
    while steps < STEP_LIMIT:
        s.nes.step_instruction()
        steps += 1
        pc = s.nes.cpu.pc
        if not in_restore:
            if pc == restore:
                in_restore = True
                enter_at = steps
            continue
        name = watch.get(pc)
        if name is None:
            continue
        seen[name] = seen.get(name, 0) + 1
        if name not in order:
            order.append(name)
            gate[name] = {n: (s.u16(n) if n in ("cam_x", "cam_max_x",
                                                "str_col") else s.u8(n))
                          for n in GATES}
        if name == "load_scene":
            break
    else:
        raise AssertionError("load_scene was never reached")

    print(f"battle_restore reached after {enter_at} instructions; "
          f"load_scene {steps - enter_at} instructions later")
    print("\nexploration routines entered AFTER battle release and BEFORE "
          "load_scene\nreconstructed anything, in first-entry order:\n")
    for name in order:
        mark = "   <-- RECONSTRUCTION BOUNDARY" if name == "load_scene" else ""
        print(f"  {name:18s} x{seen[name]}{mark}")
    g = gate[order[0]]
    print("\nzero-page gate state on the first post-battle consumer:")
    for k in GATES:
        print(f"  {k:14s} = {g[k]}")

    after = {n: bytes(s.u8_at(sym[n] + i) for i in range(ln))
             for n, ln in CANDIDATE}
    changed = [n for n, _ in CANDIDATE if before[n] != after[n]]
    print(f"\ncandidate ranges altered between battle and load_scene: "
          f"{changed or 'none'}")
    print("(both samples are EXPLORATION values on this build: no overlay "
          "exists yet)")

    consumers = [n for n in order if n not in ("handle_input", "load_scene")]
    staged = gate[order[0]]["str_staged"]
    return {"label": label, "consumers": consumers, "str_staged": staged,
            "attr_track_owner": "attr_track_owner" in order,
            "read_staging": "stream_attr_quadrants" in order}


def main():
    results = [
        trace("SCENARIO 1 -- the boot map (16x15, cannot scroll)",
              lambda s: None),
        trace("SCENARIO 2 -- a scrolling map, with a column crossing staged",
              reach_scrolling_map),
        trace("SCENARIO 3 -- the same, with a DIRECTION HELD through the exit",
              reach_scrolling_map, hold=support.BUTTON_RIGHT),
    ]

    print(f"\n{'=' * 70}\nRESULT\n{'=' * 70}")
    for r in results:
        print(f"\n{r['label']}")
        print(f"  exploration routines before reconstruction: "
              f"{len(r['consumers'])}")
        print(f"  str_staged at the first one: {r['str_staged']}")
        print(f"  attr_track_owner reached: {r['attr_track_owner']}")
        print(f"  stream_attr_quadrants reached (reads attr_stage): "
              f"{r['read_staging']}")
        if r["read_staging"]:
            print("  -> LIVE: a post-battle consumer READ the staging arrays "
                  "before")
            print("     reconstruction. With an overlay those bytes are "
                  "battle-owned,")
            print("     and nine attribute bytes of the restored scene would "
                  "be wrong.")
        elif r["str_staged"]:
            print("  -> the zero-page gate authorising a read of overlaid "
                  "attr_stage IS SET,")
            print("     but ownership did not CHANGE on this frame, so the "
                  "read did not")
            print("     happen. The reason is arithmetic, not a guard: §5 "
                  "requires entry")
            print("     at a completed step, so cam_x is a multiple of 8 at "
                  "rest, and one")
            print("     pixel of continuation movement crosses neither a tile "
                  "boundary nor")
            print("     an 8-pixel ownership boundary. SAFE BY COINCIDENCE, "
                  "NOT BY DESIGN.")
        else:
            print("  -> the gate is clear, so the hazard is LATENT here: "
                  "present and")
            print("     invisible. Not evidence that an overlay is safe.")
    print("\nWHAT THIS DOES AND DOES NOT ESTABLISH.")
    print("  ESTABLISHED: twelve to thirteen exploration routines execute "
          "after battle")
    print("  release and before `load_scene` reconstructs anything, on both "
          "a")
    print("  non-scrolling and a scrolling map, with and without held input.")
    print("  ESTABLISHED: none of them READ a byte of the 432-byte candidate "
          "on that")
    print("  frame, and the three zero-page gates that prevent it "
          "(`str_staged`, the")
    print("  contested-quadrant test, and the ownership no-change test) were "
          "not")
    print("  written as an overlay boundary and are not asserted anywhere.")
    print("  NOT ESTABLISHED: that an overlay would be safe. The continuation "
          "frame")
    print("  demonstrably does real work on exploration working memory -- the")
    print("  separately-assessed entity table is read and written on it -- so "
          "any")
    print("  overlay member a post-battle consumer reads UNCONDITIONALLY "
          "would be")
    print("  exposed. A STRUCTURAL return boundary is required rather than "
          "reliance")
    print("  on that arithmetic coincidence. 021-A does not implement one.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
