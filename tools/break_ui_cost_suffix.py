#!/usr/bin/env python3
"""NEGATIVE CONTROL (025-F) -- the ability rows show no resource cost.

    python3 -I tools/break_ui_cost_suffix.py [module]

INTENDED INVARIANT: every ability row shows its authored resource cost.

`bt_menu_cost` writes three blanks and then returns, so the suffix columns
stay empty for every row. This is the state F5-UI-001 corrected: LUNGE spent
5 HP and nothing on screen said so.

**THE STATE IS UNTOUCHED AND SO IS EVERY VARIABLE-READING TEST.**
`bt_abil_ckind` and `bt_abil_camt` are still perfectly correct, the menu
still navigates, the right ability is still published and the cost is still
deducted -- which is the `BT_F_CURSOR` shape, where a flag was set on every
cursor move and consumed by nothing while three tests passed. Only an oracle
that reads the NAMETABLE sees this.

A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

DEFAULT = 'src/world/battle.s'
ANCHOR = """        lda bt_phase
        cmp #BT_PHASE_SUBMENU
        bne done                    ; a command row has no resource cost"""
BROKEN = """        lda bt_phase
        cmp #BT_PHASE_SUBMENU
        bne done                    ; a command row has no resource cost
        jmp done                    ; NC: no row ever shows a cost"""


def main(argv):
    path = pathlib.Path(argv[1] if len(argv) > 1 else DEFAULT)
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {path}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, BROKEN))
    print(f"negative control applied to {path}: the ability rows show no "
          f"resource cost")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
