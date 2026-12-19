#!/usr/bin/env python3
"""NEGATIVE CONTROL (025-F) -- the struck set names ONE enemy again.

    python3 -I tools/break_pres_single_victim.py [module]

INTENDED INVARIANT: every enemy a group ability damages also reacts.

This reintroduces F5-PRES-001 exactly: `do_apply` OVERWRITES `bt_ehit`
instead of accumulating into it, so a four-entry action records only the
LAST entry that landed and one creature of four animates. That was the
Executive's finding, measured at four damaged and one reacting.

**EVERY DAMAGE ORACLE STILL PASSES WITH THIS APPLIED**, which is the point:
the defect is entirely in which VICTIMS the presentation can name, and the
magnitudes, the costs, the turn accounting and the outcome message are all
untouched. Only an oracle that watches more than one creature's artwork can
see it.

A DELIBERATE DEFECT IN A DISPOSABLE BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib
import sys

DEFAULT = 'src/world/combat_resolve.s'
ANCHOR = """ebit_done:
        ora bt_ehit
        sta bt_ehit"""
BROKEN = """ebit_done:
        sta bt_ehit             ; NC: the LAST entry wins; the set is lost"""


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
    print(f"negative control applied to {path}: the struck set names ONE "
          f"enemy again")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
