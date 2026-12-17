#!/usr/bin/env python3
"""NEGATIVE CONTROL: let one enemy turn be consumed twice.

024 §10 requires discriminating duplicate enemy turns. `cb_enemy_turn` refuses
to publish while `act_stage` is non-zero or `act_committed` is set -- either
means an action is already in flight for this turn. This removes the
`act_committed` guard, so a turn whose action has committed but whose stage
has returned to IDLE can publish a second request.

What must FAIL: at-most-once participation per round, and the retirement count
-- a second request for one turn either applies damage twice or retires twice.

What must still PASS: the first action of every turn, the player's actions and
initiative ordering.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

# **RETARGETED TWICE, AND BOTH EARLIER TARGETS WERE UNREACHABLE BY
# CONSTRUCTION.** `cb_enemy_turn` guards publication with `act_committed`
# and with `act_stage`, and NEITHER can fire:
#
#   act_committed  measured on the shipped build across 4,000 frames of real
#                  combat -- ZERO frames with an enemy owning an ACTIVE turn,
#                  `act_stage` zero and `act_committed` set.
#   act_stage      `cb_schedule` routes to the RESOLVER whenever `act_stage`
#                  is non-zero, which is 023-C.2 increment B's "resolution
#                  precedes scheduling, delivered by ORDERING rather than by
#                  a flag". So the ACTIVE arm -- and therefore
#                  `cb_enemy_turn` -- is only ever reached with `act_stage`
#                  already zero. Removing the guard changes nothing.
#
# Both are defence in depth against a reordering that does not exist, and a
# control on either reports NOT DISCRIMINATING for a reason about
# reachability rather than about the oracle.
#
# **THE REAL PROTECTION AGAINST A DUPLICATE TURN IS `complete_turn`'s ACTED
# TEST**, which refuses to consume a turn twice, so that is what this breaks.
# §10 requires discriminating duplicate enemy turns and this is the guard
# that makes one impossible.
TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
ANCHOR = """        tax
        lda cb_flags, x
        and #CB_F_ACTED
        bne none                ; already consumed"""
REPLACEMENT = """        tax
        ; CONTROL: the already-acted test is gone, so one turn can be
        ; consumed more than once.
        lda cb_flags, x"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(ANCHOR) != 1:
        print(f"FATAL: {TARGET} contains {text.count(ANCHOR)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(ANCHOR, REPLACEMENT, 1))
    print("negative control applied to src/world/combat_sched.s: a turn "
          "may be consumed more than once")
    return 0


if __name__ == "__main__":
    sys.exit(main())
