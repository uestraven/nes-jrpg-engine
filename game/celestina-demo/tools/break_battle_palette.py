#!/usr/bin/env python3
"""NEGATIVE CONTROL: give slot 0 the engine fixture's battle palette back.

negative control applied to the game resource root: slot 0 battle palette reverted

CH002-C section 10 asks for a control establishing that an INCORRECT PALETTE
ASSIGNMENT would be detected. Celestina's approved palette is
$0F $22 $0C $37; this restores the provisional ROWAN palette
$0F $11 $27 $0F, which is a legal palette the compiler accepts without
complaint. The artwork is untouched, so every CHR and pose-order check
passes and she simply renders in the wrong colours.

    python3 -I break_battle_palette.py <resource-root>
"""
import json
import pathlib
import sys

APPROVED = ["0F", "22", "0C", "37"]
REVERTED = ["0F", "11", "27", "0F"]


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = pathlib.Path(sys.argv[1]) / "battle" / "battle.json"
    b = json.loads(path.read_text())
    got = [c.upper() for c in b["sprite_palettes"][0]]
    if got != APPROVED:
        print(f"FATAL: slot 0's palette is {got}, expected {APPROVED}; the "
              f"control's anchor is stale", file=sys.stderr)
        return 1
    b["sprite_palettes"][0] = REVERTED
    path.write_text(json.dumps(b, indent=2) + "\n")
    print("negative control applied to the game resource root: slot 0 battle "
          "palette reverted to the provisional fixture's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
