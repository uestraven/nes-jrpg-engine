#!/usr/bin/env python3
"""NEGATIVE CONTROL: give Celestina the engine fixture's hair colour.

negative control applied to the game resource root: sprite palette entry 1

Changes the approved periwinkle $22 to the temporary fixture's $12 in the
GAME-OWNED sprite set only. No engine source is touched.

What must FAIL: every oracle that claims the approved palette reached the
ROM and the PPU. What must PASS: everything about frames, tiles, geometry
and movement -- a wrong colour is not a wrong frame, and an oracle that
failed on both would not be telling us which went wrong.

    python3 -I break_celestina_palette.py <resource-root>
"""
import json
import pathlib
import sys

APPROVED = "22"
BROKEN = "12"


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = pathlib.Path(sys.argv[1]) / "sprites" / "celestina.json"
    ss = json.loads(path.read_text())
    if ss["palette"][1].upper() != APPROVED:
        print(f"FATAL: palette entry 1 is {ss['palette'][1]!r}, expected "
              f"{APPROVED!r}; the control's anchor is stale", file=sys.stderr)
        return 1
    ss["palette"][1] = BROKEN
    path.write_text(json.dumps(ss, indent=2) + "\n")
    print(f"negative control applied to the game resource root: sprite "
          f"palette entry 1 ${APPROVED} -> ${BROKEN}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
