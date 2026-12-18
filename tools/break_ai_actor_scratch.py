#!/usr/bin/env python3
"""NEGATIVE CONTROL: cache the enemy actor in a byte `range_reject` destroys.

**THE OTHER DEFECT THAT WAS REAL.** `ai_choose` kept the actor slot in
`cmb_prod + 2`, which `combat_sched.s` ALIASES as `rng_nm1` -- so the one draw
the routine cannot avoid overwrote it with `n - 1`. `ai_rules_ptr` then read
`cb_ai + 55` as a behaviour class and handed back whatever list that landed on.

**THE PUBLISHED ABILITY IS ONE NO BEHAVIOUR LIST NAMES**, and on this content
it is an MP-cost heal, which an enemy can never afford -- so the resolver
refuses it pre-commit, `cb_enemy_turn` publishes again the next frame, and the
round LIVELOCKS. It presents as "the round counter never advanced", which is
why the oracle that names it is the executable-action one rather than a
counter.

What must FAIL: the enemy-behaviour-always-executable oracle and the
round-advance oracle.
What must still PASS: combatant initialization and scene composition, which do
not depend on turn selection.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"
#: Both sites, because the store and the three loads must agree -- a patch
#: that cached the actor and then read `act_actor` anyway would change nothing.
ANCHOR = """        jsr ai_weigh                ; -> cmb_prod+0 = total eligible weight
        lda cmb_prod + 0
        beq fallback
        ldx act_actor"""
REPLACE = """        stx cmb_prod + 2            ; CONTROL: cached where rng_nm1 lives
        jsr ai_weigh                ; -> cmb_prod+0 = total eligible weight
        lda cmb_prod + 0
        beq fallback
        ldx cmb_prod + 2"""
ANCHOR2 = """.proc ai_rules_ptr
        ldx act_actor"""
REPLACE2 = """.proc ai_rules_ptr
        ldx cmb_prod + 2            ; CONTROL: the clobbered cache"""


def main(argv):
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    src = path.read_text()
    for label, anchor in (("the cache", ANCHOR), ("the reader", ANCHOR2)):
        if src.count(anchor) != 1:
            print(f"FATAL: {src.count(anchor)} match(es) for {label}'s anchor "
                  f"in {TARGET}, expected exactly one; the control is STALE",
                  file=sys.stderr)
            return 1
    src = src.replace(ANCHOR, REPLACE, 1).replace(ANCHOR2, REPLACE2, 1)
    path.write_text(src)
    print(f"negative control applied to {TARGET}: the enemy actor is cached "
          f"in a byte range_reject destroys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
