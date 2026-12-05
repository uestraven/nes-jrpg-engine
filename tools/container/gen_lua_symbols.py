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

NEEDED = ("pad1", "menu_index", "app_state", "ppu_ctrl", "ppu_mask",
          "pass_count", "fail_count", "test_state", "mirror_res",
          "prg_fail_count", "chr_fail_count", "frame_count", "missed_count",
          "iter_count", "err_count", "nmi_handler")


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
