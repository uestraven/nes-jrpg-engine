#!/usr/bin/env python3
"""NEGATIVE CONTROL: let one enemy turn publish two requests.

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

TARGET = pathlib.Path("src") / "world" / "combat_sched.s"
# **RETARGETED: THE `act_committed` GUARD IS DEFENCE IN DEPTH AND REMOVING IT
# CHANGES NOTHING.** Measured on the shipped build across 4,000 frames of real
# combat: ZERO frames with an enemy owning an ACTIVE turn, `act_stage` zero and
# `act_committed` set -- the two are never in that combination, because the
# action retires before the stage clears. A control on that guard reported NOT
# DISCRIMINATING and the reason was reachability, not a weak oracle.
#
# The LOAD-BEARING guard is `act_stage`: it is what makes one request per turn
# true. Removing it lets `cb_enemy_turn` publish again on every frame of an
# action already in flight.
ANCHOR = """        lda act_stage
        bne hold
        lda act_committed
        bne hold

        jsr ai_action"""
REPLACEMENT = """        ; CONTROL: the one-request-per-turn guard is gone, so an action
        ; already in flight is republished on every frame.
        lda act_committed
        bne hold

        jsr ai_action"""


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
    print("negative control applied to src/world/combat_sched.s: a turn may "
          "publish two requests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
