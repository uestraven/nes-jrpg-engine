"""NC13 -- CANCELLATION CONSUMES A TURN.

022-E.3 §4 B1. Cancelling a command or a target must leave the turn intact:
nothing is committed until the inherited animation reaches its completion
boundary. This makes the TARGET arm's B-cancel publish a completion claim and
release the stage, exactly as a genuine completion does -- so backing out of
target selection consumes the turn the player had not yet spent.

The mutation reaches the condition rather than merely touching the routine:
`anm_subject <- act_actor` is the claim `complete_turn` validates, and the
stage release is what lets the next invocation consume it.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.** Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """:       lda pad1_new
        and #PAD_B
        beq t_done"""
BROKEN = """:       lda pad1_new
        and #PAD_B
        beq t_done
        ; NC13: the cancel publishes a completion claim and releases the
        ; stage, so backing out consumes the turn.
        lda act_actor
        sta anm_subject
        lda cb_turn
        and #CB_CURSOR_MASK
        ora #CB_STAGE_SELECT
        sta cb_turn"""

p = pathlib.Path("src/world/battle.s")
t = p.read_text()
n = t.count(ANCHOR)
assert n == 1, f"the target arm's cancel was not found exactly once ({n})"
p.write_text(t.replace(ANCHOR, BROKEN, 1))
print("negative control applied: cancelling target selection publishes a "
      "completion and consumes the turn")
