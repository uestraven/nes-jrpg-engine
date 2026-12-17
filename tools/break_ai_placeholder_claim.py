#!/usr/bin/env python3
"""NEGATIVE CONTROL: restore bank 4's enemy stage release.

024 §10 requires discriminating premature action retirement, and this is the
exact defect 024-C1 removed: `do_select` used to claim `anm_subject` for an
enemy actor, and `complete_turn` requires `act_actor == anm_subject`, so the
turn retired on the very next invocation with no action, no resolution and no
presentation.

**THE RESTORED DEFECT IS SILENT IN EVERY WAY THAT MATTERS TO A COUNTER.** The
scheduler still progresses, rounds still advance, no assertion about ordering
or at-most-once participation fails -- the enemies simply do nothing, which is
precisely the state the milestone was raised to replace and precisely what a
"rounds advanced" test cannot see.

What must FAIL: every authentic enemy-action assertion -- party HP changing,
hurt reaching the screen, an enemy committing an action at all.

What must still PASS: initiative ordering, at-most-once participation, the
player's own actions and the exhaustion hold.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_adapt.s"
# **RETARGETED: THE CLAIM ALONE IS MASKED, AND THE MASK IS MEASURED.**
# Restoring `do_select`'s `anm_subject` claim does not retire an enemy turn
# early any more, because `cb_enemy_turn` publishes a request on the same
# ACTIVE frame and `cb_schedule` then routes to the resolver rather than to
# selection -- so `complete_turn` is not reached until the action finishes,
# whoever claimed the witness. Measured on the shipped build: `anm_subject` is
# $FF through every publication frame and the presentation claims it at
# playback end.
#
# What actually created the one-frame window was BANK 4's stage release:
# `cb_sync_actor` demoted stage ACTIVE back to TURN_SELECT for an enemy actor,
# and bank 4 runs before bank 5. Measured before 024-C1 removed it: five
# enemy-actor frames in 900, each a single frame at stage 4 with `act_stage` 0.
# That is the defect this control now reproduces.
ANCHOR = """enemy:"""
# `ST_SELECT` went with the release in 024-C1, so the control names the SHARED
# constant `CB_STAGE_SELECT` from world.inc rather than reintroducing a local
# literal -- a second definition of a value two banks read is the very shape
# `HostSchedulerDiscipline` exists to prevent, and a control should not create
# one while reproducing a different defect.
REPLACEMENT = """enemy:
        ; CONTROL: bank 4 releases stage ACTIVE again, so the enemy turn is
        ; demoted to TURN_SELECT before bank 5 can act on it.
        lda cb_turn
        and #CB_CURSOR_MASK
        ora #CB_STAGE_SELECT
        sta cb_turn"""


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
    print("negative control applied to src/world/combat_adapt.s: bank 4 "
          "releases the enemy stage again")
    return 0


if __name__ == "__main__":
    sys.exit(main())
