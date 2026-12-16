#!/usr/bin/env python3
"""NEGATIVE CONTROL: alter one pixel of the approved idle_a master.

negative control applied to the game resource root: one pixel of idle_a altered

CH002-C section 5 requires idle_a stay pixel-for-pixel and CHR-byte-for-byte
identical to the approved CH002-A Revision 2 master, and section 10 asks for
a control establishing that ALTERED ARTWORK would be detected. ONE pixel is
deliberate: a control that repainted the pose would be caught by anything,
and the question is whether the thinnest possible change is caught. It is not
visible at native size and no structural property changes at all.

    python3 -I break_battle_artwork.py <resource-root>
"""
import pathlib
import sys

TARGET = "idle_a"


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = pathlib.Path(sys.argv[1]) / "battle" / "celestina.battlesprites"
    lines = path.read_text().splitlines()
    start = next((i for i, ln in enumerate(lines)
                  if ln.strip() == f"frame {TARGET}"), None)
    if start is None:
        print(f"FATAL: no `frame {TARGET}` line; the anchor is stale",
              file=sys.stderr)
        return 1
    # The first pixel row that has an opaque pixel to move.
    for i in range(start + 1, start + 26):
        row = lines[i].strip()
        if len(row) == 16 and any(c != "0" for c in row):
            at = next(j for j, c in enumerate(row) if c != "0")
            lines[i] = row[:at] + "0" + row[at + 1:]
            path.write_text("\n".join(lines) + "\n")
            print(f"negative control applied to the game resource root: one "
                  f"pixel of {TARGET} altered, row {i - start - 1} column "
                  f"{at} set to transparent")
            return 0
    print("FATAL: no opaque pixel found to alter", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
