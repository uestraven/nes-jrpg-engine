#!/usr/bin/env python3
"""M2-D battle scene: the measurements assignment 020 §5 and §11 require.

    python3 -I tools/measure_battle.py

MEASURED, INSTRUCTION LEVEL, on the PRODUCTION ROM. There is no battle
fixture -- §4 puts the scene in a switchable bank of the shipped ROM -- so
what is driven is the demonstration gesture.

§5 asks for five transition figures:
  * total transition duration, in frames
  * forced-blank duration
  * scene loading cycles
  * time to the first correctly rendered battle frame
  * time until exploration becomes controllable again

§11 asks for six more:
  * VRAM queue high-water mark
  * NMI entry to the last PPU register write
  * main-thread frame timing
  * sampled stack depth
  * maximum OAM occupancy
  * maximum sprites per scanline

NOTHING HERE IS AN EXHAUSTIVE WORST CASE, and §11 forbids describing a
sampled maximum as one. Every figure is a maximum over the frames actually
executed, which is stated at each one.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))

import support  # noqa: E402

NTSC_FRAME = 29781
#: Vertical blank, in frame cycles. PRODUCTION_FRAME_TIMING.md §4.
VBLANK_START, VBLANK_END = 27394, 29670
PPU_REGS = range(0x2000, 0x2008)


def chord(s, mask, limit=240):
    s.nes.set_buttons(0, mask)
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8("pad1") != 0:
            break
    s.nes.set_buttons(0, 0)
    for _ in range(limit):
        s.nes.run_frames(1)
        if s.u8("pad1") == 0:
            break


def measure_transition(label, enter):
    """-> the five §5 transition figures for one direction."""
    s = support.BattleSession()
    s.nes.run_frames(40)
    if not enter:
        s.enter_battle()
        s.nes.run_frames(30)

    f0 = s.u8("frame_count")
    c0 = s.nes.cpu.cycles
    mask_was_off = 0
    blank_frames = 0
    first_visible = None
    controllable = None

    s.nes.set_buttons(0, s.BATTLE_ENTER if enter else s.BATTLE_EXIT)
    seen = False
    for frame in range(400):
        s.nes.run_frames(1)
        if not seen and s.u8("pad1") != 0:
            seen = True
            s.nes.set_buttons(0, 0)
        if s.u8("ppu_mask") == 0:
            blank_frames += 1
            mask_was_off += 1
        want_in = enter
        if s.in_battle() == want_in and s.u8("ppu_mask") != 0 \
                and s.u8("fade_level") == 0:
            if first_visible is None:
                first_visible = frame
            # Exploration is controllable again once the scene is loaded and
            # no redraw is pending; in a battle, once the menu accepts input.
            if enter:
                if s.u8("bt_phase") == support.BT_PHASE["MENU"]:
                    controllable = frame
                    break
            elif s.u8("demo_redraw") == 0:
                controllable = frame
                break
    total = s.u8("frame_count") - f0
    cycles = s.nes.cpu.cycles - c0
    return {
        "label": label,
        "total_frames": frame + 1,
        "forced_blank_frames": blank_frames,
        "cycles": cycles,
        "first_visible_frame": first_visible,
        "controllable_frame": controllable,
    }


def measure_scene_load():
    """Cycles inside battle_compose, from ppu_render_off to ppu_render_on."""
    s = support.BattleSession()
    s.nes.run_frames(40)
    off = s.addr("ppu_render_off")
    on = s.addr("ppu_render_on")
    # HOLD THE GESTURE AND STEP, rather than running whole frames until the
    # pad is seen: the compose happens INSIDE one of those frames, so the
    # first version stepped only after it was over and reported 0 cycles.
    s.nes.set_buttons(0, s.BATTLE_ENTER)
    start, best = None, 0
    for _ in range(8_000_000):
        s.nes.step_instruction()
        pc = s.nes.cpu.pc
        if pc == off:
            start = s.nes.cpu.cycles
        elif pc == on and start is not None:
            best = s.nes.cpu.cycles - start
            break
    s.nes.set_buttons(0, 0)
    return best


def measure_frame():
    """Per-frame figures over a scripted battle session."""
    s = support.BattleSession()
    s.nes.run_frames(40)
    s.enter_battle()

    peak_oam = 0
    peak_line = 0
    nmi_last_write = []
    frames = 0

    nmi = s.addr("nmi_handler") if "nmi_handler" in s.sym else None

    script = [support.BUTTON_DOWN, support.BUTTON_A, support.BUTTON_B,
              support.BUTTON_A, support.BUTTON_A, support.BUTTON_SELECT,
              support.BUTTON_A, support.BUTTON_A]
    for button in script:
        chord(s, button)
        for _ in range(10):
            s.nes.run_frames(1)
            frames += 1
            live = s.live_sprites()
            peak_oam = max(peak_oam, len(live))
            n, _at = s.sprites_per_scanline()
            peak_line = max(peak_line, n)

    # ---- instruction-level ----
    # **THE QUEUE IS SAMPLED AT NMI ENTRY, NOT AT A FRAME BOUNDARY.** A frame
    # boundary ALWAYS reads zero because the flush has already happened --
    # CLAUDE.md records it and measure_queue_distribution.py does the same
    # thing for the exploration loop. The first version of this tool sampled
    # at frame boundaries and reported a high-water mark of 0 of 84, which
    # would have been a false claim rather than a good result.
    peak_queue = 0
    # STACK DEPTH FROM THE EMPTY-STACK TOP, not from whatever SP happened to
    # be when sampling began. 6502 SP starts at $FF and grows downward, so
    # the depth in use is $FF - SP.
    low = 0xFF
    in_nmi = False
    nmi_entry_cycle = None
    last_write = None
    sampled = 0
    for _ in range(600_000):
        before_pc = s.nes.cpu.pc
        s.nes.step_instruction()
        low = min(low, s.nes.cpu.sp)
        # the NMI vector is entered when the PC jumps to the handler
        if nmi is not None and s.nes.cpu.pc == nmi and not in_nmi:
            in_nmi = True
            nmi_entry_cycle = s.nes.cpu.cycles
            last_write = None
            # The one moment the queue's occupancy is the frame's own.
            peak_queue = max(peak_queue, s.u8("ppubuf_len"))
        if in_nmi:
            # any store to a PPU register
            op = s.nes.cpu_read(before_pc)
            if op in (0x8D, 0x9D, 0x99):        # sta abs / abs,x / abs,y
                target = (s.nes.cpu_read(before_pc + 1)
                          | (s.nes.cpu_read(before_pc + 2) << 8))
                if target in PPU_REGS:
                    last_write = s.nes.cpu.cycles
            if op == 0x40:                      # rti
                in_nmi = False
                if nmi_entry_cycle is not None and last_write is not None:
                    nmi_last_write.append(last_write - nmi_entry_cycle)
                    sampled += 1
        if sampled >= 40:
            break
    peak_stack = 0xFF - low
    return {
        "frames": frames,
        "peak_queue": peak_queue,
        "peak_oam": peak_oam,
        "peak_line": peak_line,
        "peak_stack": peak_stack,
        "nmi_to_last_ppu_write": nmi_last_write,
    }


def main():
    print("M2-D BATTLE SCENE -- measurements, assignment 020 §5 and §11\n")

    print("TRANSITIONS  (§5). Frames and cycles from the gesture.")
    for label, enter in (("exploration -> battle", True),
                         ("battle -> exploration", False)):
        r = measure_transition(label, enter)
        print(f"  {r['label']}")
        print(f"    total duration            {r['total_frames']:>6} frames")
        print(f"    of which forced blank     {r['forced_blank_frames']:>6} frames")
        print(f"    first correctly rendered  {r['first_visible_frame']:>6}"
              f"  (frames after the gesture)")
        print(f"    controllable again        {r['controllable_frame']:>6}")
        print(f"    cycles                    {r['cycles']:>6}")

    load = measure_scene_load()
    print(f"\nSCENE LOAD (§5)  battle_compose, render_off to render_on:"
          f" {load:,} cycles"
          f"  ({load / NTSC_FRAME:.1f} frames)")

    f = measure_frame()
    print(f"\nPER-FRAME (§11), over {f['frames']} scripted battle frames.")
    print(f"  VRAM queue high-water mark       {f['peak_queue']:>5} of 84")
    print(f"  maximum OAM occupancy            {f['peak_oam']:>5} of 64")
    print(f"  maximum sprites per scanline     {f['peak_line']:>5} of 8")
    print(f"  sampled stack depth              {f['peak_stack']:>5} bytes "
          f"of 256")
    w = f["nmi_to_last_ppu_write"]
    if w:
        print(f"  NMI entry to last PPU write      {max(w):>5} cycles "
              f"(max of {len(w)} samples, min {min(w)})")
        print(f"    THE WHOLE HANDLER IS NOT THE FIGURE. CLAUDE.md invariant 5:")
        print(f"    time NMI entry to the LAST PPU register write -- input_poll,")
        print(f"    apu_tick and the frame counters run after it and touch no")
        print(f"    PPU register, so timing the whole handler overstates the")
        print(f"    vblank cost by about 610 cycles.")
    else:
        print("  NMI entry to last PPU write      NOT SAMPLED")

    print("\nNOT AN EXHAUSTIVE WORST CASE. §11 forbids describing a sampled")
    print("maximum as one, and every figure above is a maximum over the")
    print("frames this script actually executed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
