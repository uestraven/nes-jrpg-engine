#!/usr/bin/env python3
"""NEGATIVE CONTROL: tick status durations more than once per round.

The addendum §2.6 makes once-per-round BINDING: a per-turn tick makes a
status's real length depend on turn order, which the player cannot see. This
adds a second tick inside the same round initialization, which halves every
duration -- the same observable class as ticking per turn, reached without
restructuring the round machine.

**EVERY STATUS STILL EXPIRES AND STILL CLEARS ITS KIND**, so an oracle that
only checked "the status eventually goes away" would pass. The oracle that
sees it counts the decrement across ONE round boundary.

What must FAIL: the once-per-round oracle.
What must still PASS: Poison, the expiry ordering and the exclusive-group
clear.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
ANCHOR = '        jsr status_tick\n        jsr status_poison'
REPLACE = '        jsr status_tick\n        jsr status_tick             ; CONTROL: twice per round\n        jsr status_poison'


def main(argv):
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    src = path.read_text()
    n = src.count(ANCHOR)
    if n != 1:
        print(f"FATAL: {n} match(es) for the anchor in {TARGET}; expected "
              f"exactly one. The control is STALE and must be repointed "
              f"before it can prove anything.", file=sys.stderr)
        return 1
    path.write_text(src.replace(ANCHOR, REPLACE, 1))
    print(f"negative control applied to {TARGET}: status durations tick twice per round")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
