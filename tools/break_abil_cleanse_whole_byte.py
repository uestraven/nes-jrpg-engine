#!/usr/bin/env python3
"""NEGATIVE CONTROL: clear the whole shared status byte on a cleanse.

FA07 and §5.4's "without unrelated mutations". Poison and Silence share
`cb_st_pois_sil`, one nibble each, so a cleanse of either must mask. Writing
the byte removes both.

**THE INTENDED STATUS IS STILL REMOVED CORRECTLY**, so an oracle that
cleansed a target carrying only that status would pass completely. The only
workload that can see it is a target carrying BOTH.

What must FAIL: the cleanse-leaves-the-other-status oracle.
What must still PASS: status application and the round tick.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"
ANCHOR = '        lda cb_st_pois_sil, x       ; SS_POISON, the low nibble\n        and #$F0\n        sta cb_st_pois_sil, x\n        rts\nsilence:'
REPLACE = '        lda #0                      ; CONTROL: the whole byte, both nibbles\n        sta cb_st_pois_sil, x\n        rts\nsilence:'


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
    print(f"negative control applied to {TARGET}: a cleanse clears both statuses in the shared byte")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
