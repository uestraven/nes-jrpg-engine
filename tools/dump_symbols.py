#!/usr/bin/env python3
"""Print `name=HEXADDRESS` pairs for the named linker symbols.

Used to hand RAM addresses to tools that are not written in Python (the
independent emulator cross-check), so that nothing outside the build hard-codes
an address.
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import maplib  # noqa: E402

DEFAULT = ("pad1", "menu_index", "app_state", "pass_count", "fail_count",
           "test_state",
           # The save screen's verdicts, for the secondary emulator's bounded
           # battery-RAM check. A name absent from this list resolves to
           # `undefined` in the JavaScript cross-check, and `undefined & 0x7ff`
           # is 0, so the reader silently returns whatever is at $0000 instead
           # of failing. That cost a round of confusing results; keep every
           # symbol a consumer reads in here.
           "sm_a_class", "sm_b_class", "sm_action")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("names", nargs="*", default=[])
    a = ap.parse_args()
    table = maplib.symbols(a.map, a.dbg)
    names = a.names or list(DEFAULT)
    missing = [n for n in names if n not in table]
    if missing:
        print(f"error: symbols not found: {', '.join(missing)}", file=sys.stderr)
        return 1
    print(" ".join(f"{n}={table[n]:X}" for n in names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
