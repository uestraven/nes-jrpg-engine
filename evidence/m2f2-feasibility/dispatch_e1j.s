; M2-F.2 FEASIBILITY PROTOTYPE -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; Work packages E.1-C (§8) and E.1-J (§15). The §8 contradiction resolved and
; the resulting dispatch sequence measured with ACTUAL addressing modes.
;
; -----------------------------------------------------------------------
; THE §8 CONTRADICTION, CONFIRMED
;
; Both of the architecture proposal's storage assumptions were wrong:
;
;   * it claimed three spare `bt_flags` bits. ALL EIGHT ARE ASSIGNED --
;     TSIDE, ALL, EXIT, REDRAW, CURSOR, MSG, NAMES, NEWFORM -- so the
;     prototype's `BT_F_SCHED = $40` is `BT_F_NAMES`, the party-name redraw
;     request. A scheduler dispatch keyed on it would fire whenever the
;     names needed rewriting and would be suppressed by consuming them.
;   * it assigned ten conceptual phases to two bits.
;
; -----------------------------------------------------------------------
; THE RESOLUTION: SIX PHASES ARE DERIVED AND FOUR ARE A STAGE IN `cb_turn`
;
; `cb_turn` holds a cursor whose range is 0..8 -- four bits of a byte. The
; high nibble is unused by that range and is NOT a new byte: §5 forbids a new
; scheduler, mode, RNG or population byte, and this allocates none.
;
;   cb_turn = (stage << 4) | cursor
;
;   stage 0  ROUND_INIT    a round must be started
;   stage 1  ROUND_ROLL    cursor = the next slot to sample
;   stage 2  ROUND_SORT    construction complete, sort pending
;   stage 3  TURN_SELECT   order ready, no actor published
;   stage 4  ACTIVE        an actor is published; presentation owns the frame
;
; The other five conceptual phases are DERIVED and need no storage at all:
;
;   PARTY_INPUT         stage 4, act_actor < CB_ENEMY_BASE, bt_phase in
;                       {MENU, SUBMENU, TARGET}
;   PLAYBACK            bt_phase == BT_PHASE_ANIM
;   ENEMY_PLACEHOLDER   stage 4, act_actor >= CB_ENEMY_BASE
;   ROUND_COMPLETE      stage 3 and cb_order[cursor] == $FF
;   NO_ELIGIBLE_HOLD    no eligible participant on a side, by scanning
;                       cb_flags
;   TURN_COMPLETE       transient inside one invocation; never observable
;                       between invocations
;
; **THE DISPATCH REQUEST IS THEREFORE ONE COMPARISON AND USES NO `bt_flags`
; BIT AT ALL** -- which is what proves, by construction rather than by
; argument, that an ordinary presentation redraw request cannot trigger
; scheduler execution and that scheduler execution cannot suppress a redraw.
; The two live in different bytes and neither is read by the other's owner.

        .setcpu "6502"

; Addressing modes matter: these are all BSS or overlay residents, so every
; `sta`/`lda` against them is THREE bytes. A planning file declared them in
; zero page and understated the deciding figure by 28%.
far_bank   = $0620
far_addr   = $0621
bt_flags   = $0623
bt_phase   = $0624
cb_turn    = $0685
act_actor  = $0686
COMBAT_BANK = 5
CB_ENEMY_BASE = 4
CB_EMPTY = $FF
STAGE_ACTIVE_HI = $40           ; stage 4 in the high nibble
cb_initialize = $8000
cb_schedule   = $8100

        .segment "FEAS1"

; ---------------------------------------------------------------------------
; bt_far5 -- the PARAMETERISED bank-5 entry, replacing M2-F.1's
;            `battle_init_combat`.
;
; Y selects the target from a two-entry table, so a third bank-5 entry later
; costs two table bytes rather than another 18-byte trampoline.
; ---------------------------------------------------------------------------
.export bt_far5
.proc bt_far5
        lda #COMBAT_BANK
        sta far_bank
        lda t_lo, y
        sta far_addr
        lda t_hi, y
        sta far_addr + 1
        jmp far_call
t_lo:   .byte <cb_initialize, <cb_schedule
t_hi:   .byte >cb_initialize, >cb_schedule
.endproc

        .segment "FEAS2"

; ---------------------------------------------------------------------------
; The replacement call site for the EXISTING initializer, inside
; `battle_compose`: `jsr battle_init_combat` becomes two instructions.
; ---------------------------------------------------------------------------
.export init_site
.proc init_site
        ldy #0
        jsr bt_far5
.endproc

        .segment "FEAS3"

; ---------------------------------------------------------------------------
; The CONDITIONAL SCHEDULER DISPATCH, in `battle_enter`'s frame loop.
;
; ONE COMPARISON. Stage 0-3 means scheduler work is pending; stage 4 means an
; actor is published and the presentation owns the frame, so the ordinary
; single scene-level far call to `battle_frame` is the only one made -- which
; is what keeps D7's one-call-per-interactive-frame rule intact.
; ---------------------------------------------------------------------------
.export sched_site
.proc sched_site
        lda cb_turn
        cmp #STAGE_ACTIVE_HI
        bcs no_work
        ldy #1
        jsr bt_far5
no_work:
.endproc

        .segment "FEASX"
.export far_call
.proc far_call
        rts
.endproc
