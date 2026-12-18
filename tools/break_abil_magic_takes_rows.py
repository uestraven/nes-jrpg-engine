#!/usr/bin/env python3
"""NEGATIVE CONTROL: route magical damage through the melee pipeline.

§5.2: a magical ability must not inherit melee row penalties, and the
guarantee is that the magical path does not CONTAIN the step. This sends
magical damage into the physical arm, so it reads ATK, is mitigated by DEF and
is halved by both row flags.

**EVERY MAGNITUDE IS STILL PLAUSIBLE** -- a positive number, floored, clamped
and minimum-one -- so a smoke test would pass. The oracle that sees it varies
MAG and ATK independently.

What must FAIL: the "magic reads MAG not ATK" and "RES mitigates, DEF does
not" oracles.
What must still PASS: healing, revival, cleansing and the physical skill.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_resolve.s"
ANCHOR = '        jsr abil_current\n        bcc physical\n        lda bt_abil_kind, y     ; Y is the ABILITY, which abil_current returns'
REPLACE = '        jsr abil_current\n        bcc physical\n        jmp physical            ; CONTROL: every ability takes the melee path\n        lda bt_abil_kind, y     ; Y is the ABILITY, which abil_current returns'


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
    print(f"negative control applied to {TARGET}: magical damage takes the melee pipeline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
