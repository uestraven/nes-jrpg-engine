"""NC25 -- BOTH ORDER-INDEX BOUNDS REMOVED.

022-E.3 §4 B1. `do_select` protects the index TWICE: `cpy #CB_MAX / bcs
round_done` bounds the CURSOR and `lda cb_order, y / cmp #CB_MAX / bcs
round_done` bounds the ENTRY VALUE. **Removing either alone cannot reach the
condition** -- measured, S6 saw nothing both times, because the other bound
still ends the round. (That is also why NC29 is recorded as a prevented
condition rather than a discriminating control.)

The objective is that an invalid order index cannot publish an actor or index
the party arrays, so this removes BOTH and the condition becomes reachable.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL. IT AUTHORIZES NOTHING IN
PRODUCTION.** Takes the module path as its argument.
"""
import pathlib
import sys

CURSOR = """loop:   cpy #CB_MAX
        bcs round_done"""
VALUE = """        lda cb_order, y
        cmp #CB_MAX
        bcs round_done"""


#: `run_nc_production.py` names the module explicitly; `isolated_build.sh`
#: runs a patch with NO arguments from the worktree root, so the production
#: module is the default. Both callers reach the same source.
DEFAULT = "src/world/combat_sched.s"


def main():
    if len(sys.argv) > 2:
        raise SystemExit(__doc__)
    p = pathlib.Path(sys.argv[1] if len(sys.argv) == 2 else DEFAULT)
    t = p.read_text()
    for name, anchor, repl in (
            ("the cursor bound", CURSOR,
             "loop:   cpy #CB_MAX\n        nop\n        nop"),
            ("the entry-value bound", VALUE,
             "        lda cb_order, y\n        cmp #CB_MAX\n"
             "        nop\n        nop")):
        n = t.count(anchor)
        assert n == 1, f"{name}: matched {n} times, expected 1"
        t = t.replace(anchor, repl, 1)
    p.write_text(t)
    print("negative control applied: both order-index bounds removed, so an "
          "invalid entry can publish an actor")


if __name__ == "__main__":
    main()
