; -----------------------------------------------------------------------------
; combat_adapt.s -- THE SCHEDULER ADAPTED INTO THE INHERITED BATTLE INTERFACE,
; SWITCHABLE BANK 4.
;
; Assignment 022-E.2. 022-E.1 §5 rejects a parallel presentation controller:
; the inherited `bt_input` and `bt_anim_tick` keep every responsibility they
; have -- the command menu, the ability submenus, target selection,
; cancellation, START's exit, the approved animation and, because `bt_input`
; returns immediately for ENTER, ANIM and EXIT, input isolation during
; playback.
;
; This module adds exactly two things to that controller:
;
;   1. `cb_sync_actor` -- the scheduled actor drives the visible highlight and
;      ready displacement, and returns the INPUT-OWNERSHIP VERDICT.
;   2. nothing else. The completion publication and the input gate live at
;      their call sites in `battle.s`, where the inherited boundaries are.
;
; It allocates nothing: `act_actor`, `anm_subject`, `cb_turn`, `bt_actor` and
; `bt_phase` all already exist.
; -----------------------------------------------------------------------------
        .include "world.inc"

; **`ST_SELECT` IS GONE WITH ITS ONLY USE.** 024-C1 removed the stage
; release from the enemy arm, so this file no longer names TURN_SELECT
; at all -- and a dead literal redefinition of a value two banks read is
; precisely the second-copy shape `HostSchedulerDiscipline` exists to
; prevent. `ST_ACTIVE` remains because `cb_sync_actor` still compares
; against it; it is inherited and out of this milestone's scope.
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
        and #CB_STAGE_MASK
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
        ; ---- 024-E-R2 §3 A1: AND SO DOES THE PROMPT ----
        ; This is the one edge at which a PARTY actor newly owns a turn, so it
        ; is where `CHOOSE A COMMAND` belongs. Publishing it here rather than
        ; at the reading hold's expiry is what makes the prompt a statement
        ; about ownership instead of about elapsed time.
        lda #BT_MSG_CHOOSE
        jsr bt_message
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
refuse: jsr clear_highlight      ; initiative, selection, or no actor
        clc
        rts
allow:  sec
        rts
        ; ---- 024-E-R2 §3 A2: AND THE HIGHLIGHT IS CLEARED WHEN LOST ----
        ; **`bt_highlight_on` DECIDES WHAT IS DRAWN, NOT WHAT IS ON SCREEN.**
        ; The names are BACKGROUND TILES, so a name highlighted during a
        ; party member's turn stays highlighted until something redraws them
        ; -- measured after the predicate was corrected: 317 frames still
        ; showing a highlight while an enemy or nobody owned the turn.
        ;
        ; `CB_EMPTY` is the ESTABLISHED "nobody is acting" value for
        ; `bt_actor`: `bt_load` writes it at battle entry for exactly this
        ; reason, so that no name is highlighted in the first visible frames.
        ; Writing it here is that convention, not a repurposing, and
        ; `bt_name_emit` compares a slot against it so nothing matches.
        ;
        ; The test on `bt_actor` makes this ONE redraw per loss of ownership
        ; rather than one per frame -- which would cost 39 queue bytes every
        ; frame of every enemy turn.
clear_highlight:
        lda bt_actor
        cmp #CB_EMPTY
        beq no_highlight
        lda #CB_EMPTY
        sta bt_actor
        jsr bt_names_dirty
no_highlight:
        rts

enemy:
        jsr clear_highlight
        ; ---- M2-F.4 024-C1: THE STAGE RELEASE IS GONE ----
        ; This used to demote stage 4 to TURN_SELECT "so the scheduler can
        ; consume the placeholder", and **that is what made an enemy turn
        ; last exactly one frame.** Bank 4 runs before bank 5 in
        ; `battle_frame`, so the demotion landed between `do_select`
        ; publishing ACTIVE late in one frame and `cb_schedule` reading it
        ; early in the next -- measured, five enemy-actor frames across 900,
        ; every one of them a single frame at stage 4 with `act_stage` 0,
        ; `anm_subject` $FF and flags $07. The state `cb_enemy_turn` needs was
        ; correct and never survived long enough to be acted on.
        ;
        ; **THERE IS NO PLACEHOLDER TO CONSUME ANY MORE.** An enemy turn now
        ; publishes a request, resolves through the shared resolver, plays
        ; back and retires through `complete_turn` exactly as a party turn
        ; does, so the stage must STAY ACTIVE for the whole of it. Releasing
        ; it would return the actor to selection mid-action.
        ;
        ; What this arm must still do is unchanged and is why it still exists:
        ; leave `bt_actor` untouched, because an enemy index would read past
        ; `pty_id`, `bt_pose` and the highlight, all PTY_MAX long; and return
        ; C CLEAR, because no ordinary command, submenu or targeting input may
        ; act while an enemy owns the turn.
        clc
        rts
.endproc


; ===========================================================================
; cb_diag_request -- THE DIAGNOSTIC TRANSITION AUTHORITY (022-E.2-R §4).
;
; **DIAGNOSTIC AUTHORITY IS NOT GAMEPLAY AUTHORITY.** This grants no command
; selection, opens no submenu, moves no cursor and publishes no combatant. It
; requests one of exactly three transitions that already existed and were
; already approved:
;
;   START         the diagnostic exit          -> BT_PHASE_EXIT
;   SELECT        environment recomposition    -> BT_F_REDRAW
;   B + SELECT    formation replacement        -> BT_F_NEWFORM | BT_F_REDRAW
;
; **IT IS THE ONE DEFINITION OF ALL THREE.** `bt_input`'s menu arm handled
; them inline until 022-E.2-R authorised them in the scheduler's own phases
; too; both callers now jump here rather than carrying a second copy of the
; formation signal and the exit. That matters for the same reason the palette
; oracle and `tile_path` matter: the formation signal decides whether every
; enemy instance is re-established, and two copies could disagree.
;
; ---------------------------------------------------------------------------
; THE ACTIVATION MATRIX, ENFORCED BY ONE COMPARISON
;
; `bt_phase == BT_PHASE_MENU` is the whole gate, and it is not a shortcut:
;
;   * every scheduler stage runs with the phase at MENU -- `battle_init_state`
;     sets MENU and `do_select` never writes `bt_phase` -- so ROUND_INIT,
;     ROUND_ROLL, ROUND_SORT, TURN_SELECT, the enemy placeholder and the
;     empty-population hold are all PERMITTED, which is what §4.2 requires;
;   * SUBMENU and TARGET keep their INHERITED behaviour untouched, which is
;     what §4.3 means by not globally intercepting SELECT: during legitimate
;     target selection SELECT is the group-targeting toggle and this routine
;     never sees it;
;   * ANIM, ENTER and EXIT get NO NEW ACTIVATION. **The first version of the
;     gate honoured START in every unowned phase, including unfinished
;     playback -- which extends START into a phase M2-D did not authorise it
;     in**, because `bt_input` returns immediately for ANIM. §4.2 forbids
;     that extension by name and this comparison is what prevents it.
;
; ---------------------------------------------------------------------------
; PRECEDENCE, AND ONE DELIBERATE CHANGE FROM THE INHERITED ORDER
;
; §4.3 requires an accepted START exit to take precedence over the other
; diagnostic requests. **THE INHERITED ORDER WAS THE OPPOSITE**: `bt_input`
; tested SELECT first and returned from the recomposition arm, so a
; simultaneous SELECT + START edge recomposed and never reached START. START
; is tested first here, and that is an authorised change rather than an
; oversight.
;
; B is read from `pad1`, the HELD state, while SELECT is read from `pad1_new`,
; the EDGE -- the inherited interpretation, unchanged. So B + SELECT resolves
; to formation replacement and cannot also be read as environment selection,
; and a B that is merely held cancels nothing because cancellation is the B
; EDGE in the submenu and target arms, which this routine does not reach.
;
; Returns C SET when a request was accepted, clear otherwise. Clobbers A.
; ===========================================================================
        .export cb_diag_request
.proc cb_diag_request
        lda bt_phase
        cmp #BT_PHASE_MENU
        bne none                ; submenu/target inherited; anim/enter/exit none

        ; ---- START, first, because exit outranks maintenance ----
        lda pad1_new
        and #PAD_START
        beq try_select
        lda #BT_PHASE_EXIT
        sta bt_phase
        sec
        rts

try_select:
        lda pad1_new
        and #PAD_SELECT
        beq none
        lda pad1                ; the HELD state, not the edge
        and #PAD_B
        bne formation
        jsr bt_next_env
        jmp ask_reload

formation:
        jsr bt_next_form
        ; **THE FORMATION SIGNAL, 022-C INTERIM REVIEW §1.** `BT_F_REDRAW`
        ; below says "recompose"; this says "and the COMBATANTS changed". The
        ; environment path deliberately does not set it, because an
        ; environment change must preserve every combatant gameplay field
        ; while a formation change must re-establish every enemy instance --
        ; including one whose definition id and slot position are identical to
        ; the outgoing formation's, which is why `cb_initialize` compares
        ; nothing and rewrites all four slots.
        ;
        ; SET HERE, IN BANK 4, AND CONSUMED IN BANK 5. Both are switchable
        ; banks with thousands of free bytes, so distinguishing the two cases
        ; still costs ZERO fixed-bank bytes.
        lda bt_flags
        ora #BT_F_NEWFORM
        sta bt_flags

ask_reload:
        lda bt_flags
        ora #BT_F_REDRAW
        sta bt_flags
        sec
        rts

none:   clc
        rts
.endproc
