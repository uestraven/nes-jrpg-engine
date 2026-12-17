#!/usr/bin/env python3
"""024-E-R2 §A2 -- THE ACTOR EDGE IS TESTED BEFORE THE PHASE AGAIN.

The ordering defect R2's own measurement found, restored. With the actor edge
first, a party actor owning the turn during playback writes `bt_actor` and
dirties the names, then falls through to `refuse`, where `clear_highlight`
writes CB_EMPTY and dirties them AGAIN -- so `bt_actor` oscillates on every
frame of every animation.

**MEASURED ON THE UNCORRECTED BUILD: the NMI was asked for 84 bytes on 47
CONSECUTIVE frames, and four of the status panel's eight fields were refused
WHOLE at the outcome publication -- 19 refusals in 900 frames.** The panel
silently keeps stale figures, which is the defect 024-E-R1 corrected arriving
through a different door, and the highlight itself flickers for the whole
playback.

**EVERY OWNERSHIP ORACLE PASSES ON IT.** `bt_actor` is correct on the frames a
highlight is actually drawn, the prompt still follows ownership, and the
scheduler is untouched. The oracle that sees it is `wtext_refused`.

A DELIBERATE DEFECT IN A DISPOSABLE CONTROL BUILD. IT AUTHORIZES NOTHING IN
PRODUCTION. Runs with the throwaway worktree as its working directory.
"""
import pathlib

ANCHOR = """        ldx bt_phase
        cpx #BT_PHASE_MENU
        bcc refuse
        cpx #BT_PHASE_ANIM
        bcs refuse              ; playback, entry, exit or maintenance
        cmp bt_actor
        beq allow               ; unchanged: no redraw needed
        sta bt_actor
        jsr bt_names_dirty      ; the highlight follows the actor"""
BROKEN = """        cmp bt_actor
        beq nc_phase            ; NC: the actor edge before the phase test
        sta bt_actor
        jsr bt_names_dirty      ; the highlight follows the actor"""
TAIL = """        jsr bt_menu_dirty
allow:  sec
        rts"""
TAIL_BROKEN = """        jsr bt_menu_dirty
nc_phase:
        ldx bt_phase
        cpx #BT_PHASE_MENU
        bcc refuse
        cpx #BT_PHASE_ANIM
        bcs refuse
allow:  sec
        rts"""

p = pathlib.Path("src/world/combat_adapt.s")
t = p.read_text()
for a in (ANCHOR, TAIL):
    n = t.count(a)
    assert n == 1, f"a patch target was not found exactly once ({n})"
t = t.replace(ANCHOR, BROKEN, 1).replace(TAIL, TAIL_BROKEN, 1)
p.write_text(t)
print("negative control applied: bt_actor oscillates during playback")
