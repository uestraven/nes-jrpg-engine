#!/usr/bin/env python3
"""NEGATIVE CONTROL: mark the cursor on row `bt_cmd` instead of on the row
whose COMMAND is selected.

**THIS IS THE ONE DEFECT A COMPACTED MENU MAKES INVISIBLE TO STATE.** 026-G-R1
keeps `bt_cmd` as the command IDENTITY and derives the row from it; this
control restores the pre-026-G comparison, which was correct only while row and
command were the same number.

Everything a test can read stays perfect. `bt_cmd` holds the right command, the
cursor arms still skip omitted commands, the clamp still works, the labels are
still the right labels in the right rows, and pressing A still executes exactly
the command `bt_cmd` names. What moves is the CURSOR GLYPH: for a character
missing a category, every command below the omission is marked one row too far
down -- so the player is told they are on DEFEND while the engine is on ITEM.

That is the `BT_F_CURSOR` shape, where the menu navigated correctly and drew no
cursor at all, and the Executive found it in thirty seconds of play. The
must-fail key therefore names the oracle that compares the MARKED ROW against
the row the command occupies, and everything else is in the must-pass half --
including `HostCommandVisibility`, because the compiler is untouched.
"""

import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = ("        lda tmp7\n"
          "        jsr bt_row_cmd\n"
          "        cmp bt_cmd\n"
          "        beq yes\n"
          "        clc\n"
          "        rts\n"
          "on_sub:\n")
REPLACE = ("        lda bt_cmd              ; DEFECT: the row IS the command\n"
           "        jmp compare\n"
           "on_sub:\n")


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {path}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE))
    print(f"negative control applied to {path}: the cursor glyph marks row "
          f"`bt_cmd` rather than the row that command occupies")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
