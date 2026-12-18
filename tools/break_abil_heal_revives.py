#!/usr/bin/env python3
"""NEGATIVE CONTROL: let a heal restore a knocked-out ally.

FA04 and §5.3: healing must not revive. The guard is `cb_heal_hp`'s ALIVE
test, which is also what forces `abil_revive` to raise the bit BEFORE healing.
Removing it makes a heal resurrect.

**THE ASSET COMPILER MAKES IT UNREPRESENTABLE TOO** -- only a revival may
target `ko_ally` -- so this is the second of two defences and the oracle has
to reach it by injection. A test driven only through the menu could not see
the patch at all.

What must FAIL: the heal-refuses-a-KO oracle.
What must still PASS: the revival itself, which needs the heal to work.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
ANCHOR = '        lda cb_flags, x\n        and #CB_F_ALIVE\n        beq none                ; **NEVER SILENTLY REVIVES**'
REPLACE = '        lda cb_flags, x\n        ; CONTROL: the never-silently-revive guard is gone.'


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
    print(f"negative control applied to {TARGET}: a heal restores a knocked-out ally")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
