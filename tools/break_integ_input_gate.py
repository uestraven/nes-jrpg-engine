"""Input-ownership control: the gate is bypassed.

Restores the pre-correction arrangement -- `bt_input` reached unconditionally,
whatever the scheduler stage and whoever owns the turn. `cb_sync_actor` still
runs and still syncs `bt_actor`; only the VERDICT is ignored.

With this applied, a confirmation during ROUND_INIT, ROUND_ROLL, ROUND_SORT,
TURN_SELECT or an enemy placeholder reaches the inherited command machine and
can move `bt_cmd`, open a submenu, or reach `bt_command_chosen` and start an
animation with no authorized actor owning the turn.

**A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION.**

Runs with the throwaway worktree as its working directory. **022-E.2 moved
the integration into production source**, so it no longer needs a patch
applied ahead of it -- `src/world/combat_sched.s`, `combat_adapt.s` and
the four production edits are committed.
"""
import pathlib

p = pathlib.Path('src/world/battle.s')
t = p.read_text()
# **THE ANCHOR TRACKS THE GATE, AND IT WENT STALE ONCE ALREADY.** Adding the
# edge-consuming clear to the refusal path changed this text, and the control
# reported "the input gate was not found exactly once (0)" rather than
# silently patching something else -- which is the behaviour the assertion
# exists for. It is anchored on the two lines that define the gate: the
# verdict branch and the authorized call.
a = """        jsr cb_sync_actor
        bcs ordinary_input"""
assert t.count(a) == 1, f"the input gate was not found exactly once ({t.count(a)})"
t = t.replace(a, """        jsr cb_sync_actor
        jmp ordinary_input      ; CONTROL: the ownership verdict is ignored
        nop
ordinary_input_unused:""", 1)
p.write_text(t)
print("negative control applied: ordinary input is reachable in every scheduler stage")
