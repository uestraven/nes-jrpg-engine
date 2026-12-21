#!/usr/bin/env python3
"""NEGATIVE CONTROL: the filtered row resolves through the WRONG category.

**THIS IS F6-UI-001's DEFECT, REINTRODUCED ONE LEVEL IN.** The shipped defect
was that `bt_sub_ability` ignored `bt_cmd` entirely; this control keeps the
split table and the compaction and drops only the CATEGORY TERM from the
index, so every command resolves through category 0. SKILL then renders the
character's MAGIC list -- the right number of rows, the right costs, the right
cursor, every one of them an ability of the other category.

**NOTHING THAT READS STATE CAN SEE IT.** `bt_sub` is a row number and is
correct throughout; the published ability id is a legal id that the resolver
accepts, pays for and commits, so the action resolves perfectly -- as the
wrong action. Only an oracle that compares the RENDERED rows against the
compiler's authored split discriminates, which is the delegation's UI08 and
why the must-pass half below lists the host tier: the compiler is untouched,
so `HostAbilityCategories` passes completely with this applied.
"""

import pathlib
import sys

DEFAULT = "src/world/battle.s"
ANCHOR = ("        asl a                       ; character * AB_CAT_COUNT\n"
          "        sta tmp3\n"
          "        lda bt_cmd\n"
          "        sec\n"
          "        sbc #BT_CMD_MAGIC           ; + the category\n"
          "        clc\n"
          "        adc tmp3\n"
          "        tay\n")
REPLACE = ("        asl a                       ; DEFECT: the category term\n"
           "        tay                         ; is dropped, so every\n"
           "                                    ; command reads category 0\n")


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
    print(f"negative control applied to {path}: every command's rows resolve "
          f"through category 0, so SKILL commits MAGIC's abilities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
