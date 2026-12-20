#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore the `random`-mode target-side defect.

`range_reject` clobbers X -- `xorshift32_c` ends with `ldx #7` and a
`dex`/`bne` loop, so it returns X = 0 -- and `tseq_build`'s `random` arm needs
the ACTOR in X for `ai_nth_eligible`'s `tseq_side_base`. Without the reload,
X = 0 reads as a PARTY actor and the foe range becomes slots 4..7, so an ENEMY
casting a `random` ability strikes ANOTHER ENEMY.

**IT WAS INVISIBLE TO EVERY STATE ORACLE AND THAT IS THE POINT.** The entry
resolved, applied and retired exactly as it should have; what was wrong was
WHO it resolved against. Measured on the accepted M2-F.5 build: an aggressive
GRUB's DRAIN resolved `act_tseq` to 4, 7, 6 and 4, with enemy HP falling
18 -> 17, 18 -> 17 and 18 -> 7 and the party untouched.
"""

import pathlib
import sys

DEFAULT = "src/world/combat_abil.s"
ANCHOR = ("        ; ability in the authored set.\n"
          "        ldx act_actor\n        jsr ai_nth_eligible")
REPLACE = ("        ; ability in the authored set.\n"
           "        jsr ai_nth_eligible")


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
    print(f"negative control applied to {path}: a `random` ability resolves "
          f"against the actor's own side")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
