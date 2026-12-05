#!/usr/bin/env python3
"""Write a Lua prelude defining RAM symbol addresses for the Mesen script.

The verification script hard-codes no addresses. This prelude is concatenated in
front of it by tools/container/mesen.sh, so the addresses always come from the
build's own map and debug files and cannot drift from the ROM.

A prelude rather than a separate file because Mesen 2 sandboxes Lua: there is no
`io` library and `dofile` cannot read from disk.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import maplib  # noqa: E402

NEEDED = (
    # frame scheduler and PPU shadows
    "frame_count", "nmi_count", "nmi_ready", "missed_count",
    "idle_lo", "idle_hi", "spare_lo", "idle_min", "band_on",
    "ppu_ctrl", "ppu_mask", "scroll_x", "scroll_y", "ppubuf_len", "ppu_queue",
    # mapper shadows
    "mmc3_select", "mmc3_mirror", "mmc3_ram_prot", "mmc3_banks",
    # input
    "pad1", "pad1_new", "pad2", "hold_timer",
    # application state
    "app_state", "menu_index", "sub_page",
    # shared diagnostic results
    "test_state", "test_index",
    "pass_count", "fail_count", "err_count", "iter_count",
    "prg_fail_count", "prg_fail_list", "prg_obs",
    "chr_fail_count", "chr_fail_list", "chr_cursor",
    "mirror_res", "mirror_sel",
    # save diagnostic
    "sm_a_class", "sm_b_class", "sm_wp", "sm_scan", "sm_action",
    "sm_seq_a", "sm_seq_b", "sm_fail_lo", "sm_fail_hi",
    "save_seq", "save_work", "save_slot_a", "save_slot_b", "save_scratch",
    # audio diagnostic
    "audio_channel", "audio_playing", "audio_step", "enabled_mask",
    # graphics and stress
    "sprite_count", "anim_phase", "stress_bank", "stress_chr", "oam_buffer",
    # code addresses used for execution breakpoints
    "nmi_handler", "reset_handler", "irq_handler", "queue_flush",
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    table = maplib.symbols(a.map, a.dbg)
    missing = [n for n in NEEDED if n not in table]
    if missing:
        print(f"error: symbols not found in the build: {', '.join(missing)}",
              file=sys.stderr)
        return 1

    lines = [
        "-- GENERATED PRELUDE -- do not edit.",
        "-- Produced by tools/container/gen_lua_symbols.py from the build's",
        "-- linker map and debug files, and prepended to mesen_verify.lua.",
        "SYM = {",
    ]
    for name in NEEDED:
        lines.append(f"  {name} = 0x{table[name]:04X},")
    lines.append("}")
    pathlib.Path(a.out).write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
