; -----------------------------------------------------------------------------
; combat_adapt.s -- THE SCHEDULER ADAPTED INTO THE INHERITED BATTLE INTERFACE.
;
; **ISOLATED FEASIBILITY BUILD ONLY** -- 022-E.1 §7. Never committed to a
; production source path.
;
; THIS FILE REPLACES `combat_pres.s`, AND THE REPLACEMENT IS THE CORRECTION.
; The earlier integration added `cb_input` and `cb_present` -- a SECOND
; presentation controller running beside the inherited one. The independent
; review's first finding. What it cost:
;
;   * `cb_input` read `pad1_new` and set `bt_phase` directly, so an A press in
;     the MENU jumped straight to ANIM and **bypassed the ability submenu and
;     target selection entirely**;
;   * `cb_present` ran its own 32-frame timer, a REPLACEMENT for the inherited
;     `bt_anim_tick` rather than a use of it -- and §5 is explicit that a
;     replacement timer is not preservation of the inherited visible
;     animation;
;   * `bt_phase` had two writers.
;
; The inherited controller already does all of it, and better: `bt_input`
; drives MENU / SUBMENU / TARGET, returns immediately for ENTER, ANIM and EXIT
; (so **input isolation during playback is inherited, not added**), sets
; `BT_PHASE_EXIT` on START, and `bt_anim_tick` runs the approved animation.
;
; So the scheduler is ADAPTED IN at two points and nothing else:
;
;   1. `cb_sync_actor`, at the top of `bt_update` -- the scheduler's actor
;      drives the inherited highlight and ready displacement.
;   2. a publication at `bt_anim_tick`'s completion boundary -- the ACTUAL
;      presentation completion, not a parallel timer's.
;
; It allocates nothing: `act_actor`, `anm_subject`, `cb_turn` and `bt_actor`
; all already exist.
; -----------------------------------------------------------------------------
        .include "world.inc"

ST_SELECT = $30
ST_ACTIVE = $40

        .segment "BANK04"

; ===========================================================================
; cb_sync_actor -- the scheduled actor drives the inherited interface, AND
; decides whether ordinary input is authorized this iteration.
;
; Called at the top of `bt_update`, every iteration. Returns **C SET when an
; eligible scheduled party actor owns the interactive presentation phase**,
; which is the only condition under which ordinary command, submenu and
; targeting input may act.
;
; **WHY A VERDICT AND NOT JUST A SYNC.** The first version returned normally in
; every non-active stage, so `bt_input` stayed reachable during ROUND_INIT,
; ROUND_ROLL, ROUND_SORT, TURN_SELECT, an enemy placeholder, the
; no-eligible hold and any entry/exit/maintenance transition. A confirmation
; delivered in any of those could move `bt_cmd`, open a submenu, or reach
; `bt_command_chosen` and START AN ANIMATION with no authorized actor owning
; the turn.
;
; It writes `bt_actor` ONLY, and only from `act_actor`.
;
; **AN ENEMY ACTOR MUST NEVER BECOME A PARTY-ARRAY INDEX.** `bt_actor` indexes
; `pty_id`, `bt_pose` and the name highlight, all `PTY_MAX` long, so 4..7
; would read past every one of them. An enemy placeholder therefore leaves
; `bt_actor` untouched, releases the stage, and returns C CLEAR -- it has no
; party highlight, no menu and no animation.
;
; **AND A CHANGED ACTOR REQUESTS THE NAMES REDRAW.** The highlight is drawn
; from `bt_actor`, so writing it without asking for a redraw leaves the
; previous member highlighted until something else happens to dirty the
; names. `bt_names_dirty` is the inherited mechanism and costs 48 of the
; 84-byte queue budget -- the menu column is not requested, because its
; content does not depend on the actor (020-E §2).
; ===========================================================================
        .export cb_sync_actor
.proc cb_sync_actor
        lda cb_turn
        and #$F0
        cmp #ST_ACTIVE
        bne refuse              ; nothing published: construction or selection
        lda act_actor
        cmp #CB_EMPTY
        beq refuse
        cmp #CB_ENEMY_BASE
        bcs enemy
        ; ---- a PARTY actor owns the turn ----
        cmp bt_actor
        beq phase_check         ; unchanged: no redraw needed
        sta bt_actor
        jsr bt_names_dirty      ; the highlight follows the actor
phase_check:
        ; Ordinary input is authorized only in the interactive phases. ANIM is
        ; playback -- the inherited `bt_input` already returns immediately for
        ; it, and this keeps the adapter's verdict consistent with that rather
        ; than relying on it.
        lda bt_phase
        cmp #BT_PHASE_MENU
        beq allow
        cmp #BT_PHASE_SUBMENU
        beq allow
        cmp #BT_PHASE_TARGET
        beq allow
refuse: clc
        rts
allow:  sec
        rts
enemy:
        ; Release stage 4 so the scheduler can consume the placeholder. Bank 4
        ; writes the stage nibble and nothing else -- no ACTED bit, no cursor
        ; move, no choice of actor.
        lda cb_turn
        and #$0F
        ora #ST_SELECT
        sta cb_turn
        clc                     ; and no ordinary input during a placeholder
        rts
.endproc
