#!/usr/bin/env python3
"""Where, exactly, a diagnostic scene load becomes visible.

Assignment 013 §2. The question this answers is NOT "is the screen black" --
that was already known -- but *where the black window ends relative to the code
that ends it*, which is the only way to tell an observation defect from a
renderer defect.

THE PRIOR EXPLANATION WAS WRONG AND THIS TOOL IS WHY. `M1D5_DEFERRED_ITEMS.md`
§2 recorded the cause as "`load_scene` writes dark palettes and the real ones
have not been applied yet". Palette RAM says otherwise: it holds the real,
full-brightness values for the whole window. The screen is black because
rendering is OFF -- twenty-seven frames of deliberate forced blank, which is
what filling both physical nametables costs.

AND THE SECOND HYPOTHESIS WAS ALSO WRONG, which is why this tool measures
instruction by instruction rather than frame by frame. `M1D5_INVESTIGATION.md`
§4 reported "one frame where the `ppu_mask` shadow reads $1C while the register
reads $00" and proposed a `wait_frame` to close it. The architect rejected
that: `ppu_render_on` tail-calls `frame_begin`, which waits for vblank, writes
PPUMASK *directly* from the shadow and only then returns. So the discrepancy
cannot outlive `frame_begin` -- and a frame-granular probe cannot see that,
because `run_frames(1)` can return in the middle of the vblank wait. The
window is SUB-FRAME and interior to `load_scene`.

What it measures, in CPU cycles from the start of the load:

  * entry to `load_scene`
  * `ppu_render_off` -- the register actually going to $00
  * entry to `ppu_render_on`, and its `sta ppu_mask` (the shadow)
  * entry to `frame_begin`
  * the PPUMASK register write (publication)
  * `frame_begin` return
  * `load_scene` return
  * the first frame boundary after that, with the register non-zero

plus destination consistency at the moment publication happens: the scroll
shadows against the PPU's own scroll, and OAM slot 0 against the parked value.

This is RUNTIME evidence. It says nothing about what a framebuffer contains;
`qualify_world_visibility.lua` supplies that half under Mesen, and §7 requires
both.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(HERE))

import support  # noqa: E402

PARKED = 0xFF


def measure(verbose: bool = False) -> dict:
    s = support.WorldSession()
    nes, ppu, sym = s.nes, s.nes.ppu, s.sym

    want = ("load_scene", "ppu_render_off", "ppu_render_on", "frame_begin")
    addr = {n: sym[n] for n in want}
    by_addr = {v: k for k, v in addr.items()}
    mask_shadow = sym["ppu_mask"]

    # Ask for the map change and WAIT FOR THE ROM TO OBSERVE IT. `input_poll`
    # runs in the NMI, once per frame, so a press released after a handful of
    # instructions is never seen -- the first version of this tool did exactly
    # that and reported "load_scene did not complete".
    nes.set_buttons(0, support.WorldSession.MAP_SELECT)
    for _ in range(30):
        nes.run_frames(1)
        if s.u8("demo_redraw") != 0:
            break
    else:
        raise RuntimeError("the map selector was never observed")
    nes.set_buttons(0, 0)

    log = []
    start = None
    seen = {}
    reg_off_at = None
    publish_at = None
    consistency = None
    depth_scene = None

    def rel(c):
        return None if start is None else c - start

    for _ in range(12_000_000):
        pc = nes.cpu.pc
        c = nes.cpu.cycles

        if pc == addr["load_scene"] and start is None:
            start = c
            depth_scene = nes.cpu.sp
            log.append(("load_scene entered", 0))

        if start is not None and pc in by_addr and by_addr[pc] != "load_scene":
            name = by_addr[pc]
            if name not in seen:
                seen[name] = rel(c)
                log.append((f"{name} entered", rel(c)))

        before_reg = ppu.mask
        before_shadow = nes.cpu_read(mask_shadow) if start is not None else None
        nes.step_instruction()

        if start is None:
            continue

        after_reg = ppu.mask
        if after_reg != before_reg:
            if after_reg == 0 and reg_off_at is None:
                reg_off_at = rel(nes.cpu.cycles)
                log.append(("PPUMASK register -> $00 (forced blank)", reg_off_at))
            elif after_reg != 0 and publish_at is None:
                publish_at = rel(nes.cpu.cycles)
                log.append((f"PPUMASK register -> ${after_reg:02X} "
                            f"(PUBLICATION)", publish_at))
                consistency = {
                    "scroll_x_shadow": s.u8("scroll_x"),
                    "scroll_y_shadow": s.u8("scroll_y"),
                    "ppu_scroll_x": ppu.scroll_x if hasattr(ppu, "scroll_x") else None,
                    "oam0_y": ppu.oam[0],
                    "oam0_parked": ppu.oam[0] == PARKED,
                    "palette": bytes(ppu.palette[:16]).hex(),
                    "demo_redraw": s.u8("demo_redraw"),
                    "fade_level": s.u8("fade_level"),
                }

        after_shadow = nes.cpu_read(mask_shadow)
        if before_shadow is not None and after_shadow != before_shadow \
                and after_shadow != 0 and "shadow" not in seen:
            seen["shadow"] = rel(nes.cpu.cycles)
            log.append((f"ppu_mask SHADOW -> ${after_shadow:02X}",
                        rel(nes.cpu.cycles)))

        # load_scene has returned once the stack is shallower than it was on
        # entry and we are no longer inside it.
        if publish_at is not None and nes.cpu.sp > depth_scene:
            log.append(("load_scene returned", rel(nes.cpu.cycles)))
            break
    else:
        raise RuntimeError("load_scene did not complete")

    end = nes.cpu.cycles
    frame_before = nes.frame
    nes.run_frames(1)
    first_rendered = {
        "frames_after_return": nes.frame - frame_before,
        "register": ppu.mask,
        "demo_redraw": s.u8("demo_redraw"),
        "oam0_y": ppu.oam[0],
        "nt0_nonzero": sum(1 for b in ppu.vram[0:960] if b),
        "nt1_nonzero": sum(1 for b in ppu.vram[1024:1984] if b),
    }

    # THE SHADOW/REGISTER WINDOW, as a number of cycles rather than frames.
    window = None
    if "shadow" in seen and publish_at is not None:
        window = publish_at - seen["shadow"]

    return {
        "log": log,
        "total_cycles": end - start,
        "publish_at": publish_at,
        "shadow_at": seen.get("shadow"),
        "window_cycles": window,
        "frame_begin_at": seen.get("frame_begin"),
        "render_on_at": seen.get("ppu_render_on"),
        "render_off_at": seen.get("ppu_render_off"),
        "consistency": consistency,
        "first_rendered": first_rendered,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    r = measure(args.verbose)
    print("DIAGNOSTIC SCENE LOAD -- cycles from load_scene entry")
    print("=" * 66)
    for name, at in r["log"]:
        print(f"  {at:9,d}  {name}")
    print("=" * 66)
    print(f"  load_scene total                     {r['total_cycles']:9,d} cycles "
          f"({r['total_cycles']/29781:.1f} frames)")
    print(f"  shadow -> register window            {r['window_cycles']:9,d} cycles")
    print(f"  publication happens INSIDE frame_begin, which is INSIDE")
    print(f"  ppu_render_on, which is INSIDE load_scene:")
    print(f"      ppu_render_on entered at         {r['render_on_at']:9,d}")
    print(f"      frame_begin entered at           {r['frame_begin_at']:9,d}")
    print(f"      PPUMASK published at             {r['publish_at']:9,d}")
    print()
    print("  destination consistency AT PUBLICATION")
    for k, v in r["consistency"].items():
        print(f"      {k:20s} {v}")
    print()
    print("  first frame boundary after load_scene returned")
    for k, v in r["first_rendered"].items():
        print(f"      {k:20s} {v}")

    verdict_ok = (r["publish_at"] is not None
                  and r["frame_begin_at"] is not None
                  and r["publish_at"] > r["frame_begin_at"]
                  and not r["consistency"]["oam0_parked"]
                  and r["first_rendered"]["register"] != 0)
    print()
    print("VERDICT: " + ("publication completes INSIDE load_scene, with the "
                         "destination already composed -- an OBSERVATION defect"
                         if verdict_ok else "*** unexpected ordering ***"))
    return 0 if verdict_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
