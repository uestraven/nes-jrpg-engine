#!/usr/bin/env python3
"""NEGATIVE CONTROL: let the AI target its own side.

024 §10 requires a control that discriminates illegal target selection.
**RETARGETED AT 025-C, BECAUSE `ai_target` IS GONE.** It scanned
`0 .. PTY_MAX-1`, so an enemy could only ever name a party slot, and the
control widened the scan to CB_MAX. Selection now goes through
`ai_eligible_count` and `ai_nth_eligible` in `combat_abil.s`, whose range comes
from `tseq_side_base` -- so the equivalent defect is to give an ENEMY actor the
enemy range, which is one line and reaches both the count and the walk at once
because they read the same two bytes. The defect is identical in kind and the
patch is now smaller than the one it replaces.

**THE RESOLVER WOULD REFUSE IT, AND THAT IS THE POINT.** `k_attack` compares
the actor's `CB_F_ENEMY` bit against the target's and rejects a same-side
pair, so the defect produces a REFUSED action rather than friendly fire -- an
enemy turn that commits nothing, applies nothing and still consumes its
turn, which is the deterministic no-effect turn 024-C1 exists to remove.
A test that only checked "party HP did not rise" would pass on it.

What must FAIL: the assertions that every published enemy target is a party
slot and that an enemy action applies damage.

What must still PASS: the player's own targeting, which uses `bt_target_ok`
and is untouched, and combatant initialization.

RUN IN A THROWAWAY WORKTREE ONLY, through tools/isolated_build.sh.
"""
import pathlib
import sys

TARGET = pathlib.Path("src") / "world" / "combat_abil.s"

#: The ENEMY actor's opposing range, which should be the party. Pointing it
#: at the enemy side makes every enemy select another enemy, and the count and
#: the walk follow together because both read cmb_a+5 / cmb_a+6 -- so there is
#: no way for them to disagree, which was the hazard the two-site version of
#: this control had to manage.
OLD = """enemy_actor:
        lda #0
        sta cmb_a + 5
        lda #PTY_MAX
        sta cmb_a + 6"""
NEW = """enemy_actor:
        lda #CB_ENEMY_BASE      ; CONTROL: the enemy side is eligible too
        sta cmb_a + 5
        lda #CB_MAX
        sta cmb_a + 6"""


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".")
    path = root / TARGET
    text = path.read_text()
    if text.count(OLD) != 1:
        print(f"FATAL: {TARGET} contains {text.count(OLD)} copies of the "
              f"anchor, expected exactly 1; the control is stale",
              file=sys.stderr)
        return 1
    path.write_text(text.replace(OLD, NEW, 1))
    print("negative control applied to src/world/combat_abil.s: the AI may "
          "target its own side")
    return 0


if __name__ == "__main__":
    sys.exit(main())
