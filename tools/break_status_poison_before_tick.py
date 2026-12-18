#!/usr/bin/env python3
"""NEGATIVE CONTROL: charge Poison before the durations tick.

025-A D1 fixes the order: durations tick, THEN Poison damages, THEN
initiative. Reversing the first two means a Poison expiring this round also
damages in it -- one extra charge per affliction, invisible except at the
boundary where it expires.

**NOTHING ELSE MOVES.** Every other status behaves identically, Poison's
magnitude is unchanged, and the floor still holds, so only an oracle that
watches the EXPIRING round can see it.

What must FAIL: the expiring-Poison-does-not-damage oracle.
What must still PASS: ordinary Poison damage and every duration tick.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
ANCHOR = '        jsr status_tick\n        jsr status_poison'
REPLACE = '        jsr status_poison           ; CONTROL: charged before the tick\n        jsr status_tick'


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
    print(f"negative control applied to {TARGET}: Poison is charged before the durations tick")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
