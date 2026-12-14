; M2-F.2 FEASIBILITY PROTOTYPE -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; Work package E.1-G: the complete scheduler state machine, driven through
; REAL TRANSITIONS rather than by a host calling component routines. §7's Q1
; requires exactly that distinction.
;
; ---------------------------------------------------------------------------
; THE PHASE ENCODING, as provisionally approved
;
;   cb_turn = (stage << 4) | cursor          cursor 0..8, stage 0..4
;
;     0 ROUND_INIT    a round must be started
;     1 ROUND_ROLL    cursor = the next slot to sample
;     2 ROUND_SORT    construction complete, sort pending
;     3 TURN_SELECT   order ready; consume any finished turn, then select
;     4 ACTIVE        an actor is published; presentation owns the frame
;
; The dispatcher calls bank 5 when `cb_turn < $40`. No `bt_flags` bit is used.
;
; ---------------------------------------------------------------------------
; THE ACTIVE-STAGE HANDOFF -- §2 of the interim disposition
;
; Stage 4 blocks the dispatcher, so something must make work pending again
; after a party playback finishes. §2 permits a PRESENTATION-OWNED COMPLETION
; PUBLICATION provided its ownership, lifetime and consumption are qualified,
; and forbids bank 4 becoming an authority over turn consumption.
;
; So bank 4 PUBLISHES and bank 5 CONSUMES:
;
;   bank 4, when playback ends:  anm_subject = act_actor      (the claim)
;                               cb_turn     = $30 | cursor    (the request)
;   bank 5, at stage 3:         consume IF anm_subject == act_actor
;                               and the ACTED bit is clear, THEN select
;
; **BANK 4 NEVER CONSUMES A TURN.** It cannot set the ACTED bit, cannot
; advance the cursor and cannot choose the next actor. Setting the stage
; nibble to 3 is a request to re-enter the scheduler; bank 5 decides whether
; anything is consumed, and rejects a request whose witness does not match.
;
; An ENEMY placeholder needs no presentation at all: the scheduler publishes
; it, claims it itself, and completes it on the next invocation, staying
; inside stage 3/4 without bank 4's involvement.

        .setcpu "6502"

CB_MAX        = 8
CB_ENEMY_BASE = 4
CB_EMPTY      = $FF
CB_NO_MARK    = $FF
CB_F_LIVE     = $01
CB_F_ENEMY    = $02
CB_F_ALIVE    = $04
CB_F_ACTED    = $10
CB_F_FLED     = $20
CB_F_REVIVED  = $80
PTY_MAX       = 4
PTY_EMPTY     = $FF

ST_INIT   = $00
ST_ROLL   = $10
ST_SORT   = $20
ST_SELECT = $30
ST_ACTIVE = $40

; Overlay and BSS stand-ins. **THESE MUST SIT ABOVE THE LINKED CODE IMAGE.**
; The first version put them at $0600 and the image reaches $0615, so
; `init_one` ran off its own end into `cb_flags` -- which the driver had
; filled with flag bytes -- and the emulator raised on opcode $07 at $0605.
; A prototype linked into RAM has no segment boundary to protect it.
cb_flags  = $0A00
cb_eagi   = $0A10
cb_init   = $0A20
cb_tie    = $0A28
cb_order  = $0A30
cb_round  = $0A41
cb_turn   = $0A42
act_actor = $0A43
anm_subject = $0A44
cb_outcome  = $0A45
pty_id    = $0A50
pty_hp_lo = $0A54
pty_hp_hi = $0A58
; the arithmetic scratch the sort and the mapper borrow, invocation-local
cmb_a     = $0A60
sort_n    = cmb_a + 0
sort_i    = cmb_a + 1
sort_j    = cmb_a + 2
sort_key  = cmb_a + 3
tmp0 = $10
tmp1 = $11
tmp2 = $12
tmp4 = $19               ; outside the generator's tmp0-tmp3
; **THE SLOT INDEX MAY NOT LIVE IN tmp0 ACROSS A GENERATOR CALL.** The
; generator owns tmp0-tmp3 and clobbers all four on its first instruction;
; `roll_one` holds a slot index across exactly such a call. The first version
; of this prototype used tmp0 and would have initialised the wrong slot. This
; byte is invocation-local arithmetic scratch, not a new allocation.
roll_slot = cmb_a + 4
; **AND NEITHER MAY THE PER-INVOCATION BUDGET.** `do_roll`'s first version
; counted down in tmp2 across `roll_one`, so the generator reset it and ONE
; invocation sampled all eight combatants instead of two -- measured, 2,787
; instructions where a two-combatant invocation takes about 700. The bound a
; frame budget depends on was silently absent. Same byte class, same reason.
roll_left = cmb_a + 5

; ---------------------------------------------------------------------------
; THE PRESENTATION MODEL -- bank 4's side, as EXECUTED CODE
;
; §3 of the 022-E.1 interim disposition requires the publication contract be
; established "through the actual presentation and scheduler transitions". The
; shipped bank-4 scene cannot run in a RAM-linked prototype and 022-E.1 §6
; forbids modifying it, so its publication DUTY is modelled here as a routine
; that executes, rather than as a host writing bytes. The difference matters:
; a host can write `act_actor`, and bank 4 cannot.
;
; These three bytes stand in for animation state bank 4 ALREADY HAS (`anm_*`).
; They are prototype stand-ins and allocate nothing: they sit above `cmb_a`, so
; the state-overlap control moves them with everything else.
pres_state = cmb_a + 6          ; 0 idle, 1 playing
pres_actor = cmb_a + 7          ; whom this playback is for
pres_left  = cmb_a + 8          ; frames remaining
PRES_IDLE    = 0
PRES_PLAYING = 1
PRES_FRAMES  = 3

; `bt_flags` stand-in, and the two accepted M2-F.1 transition signals. The
; VALUES are the accepted ones from `src/world/world.inc`, not invented.
bt_flags     = cmb_a + 14
BT_F_REDRAW  = $08
BT_F_NEWFORM = $80
BT_F_EXIT    = $04              ; the accepted diagnostic-exit bit

; The presentation's own phase, bank 4's state. MENU and TARGET are
; interactive; ANIM is playback and is NOT.
bt_phase       = cmb_a + 15
BT_PHASE_MENU   = 0
BT_PHASE_TARGET = 1
BT_PHASE_ANIM   = 2

; Controller stand-ins. Production has `pad1` and a previous-state byte; the
; edge arithmetic is what is being qualified, not the polling.
pad_cur  = cmb_a + 16
pad_prev = cmb_a + 17
PAD_A      = $80
PAD_B      = $40
PAD_SELECT = $20
PAD_START  = $10
PAD_UP     = $08
PAD_DOWN   = $04
PAD_LEFT   = $02
PAD_RIGHT  = $01

; **PROTOTYPE INSTRUMENTATION ONLY.** Two counters so a host can tell an
; accepted edge from a discarded one. They are not proposed for production and
; allocate nothing there; §11 forbids production allocation and this is the
; isolated feasibility environment.
in_accept  = cmb_a + 18
in_discard = cmb_a + 19
CB_RNG_SEED_LO = $A17B
CB_RNG_SEED_HI = $2C9E

        .import xorshift32_c, range_reject, rng_state

        .segment "SCHED"

; ===========================================================================
; cb_schedule -- ONE INVOCATION. Dispatches on the stage and returns.
;
; Entered through `far_call` with bank 5 in window A. Clobbers A, X, Y and
; tmp0-tmp2. Returns with C set if it did work, clear if it found none.
;
; **THE DISPATCH USES NAMED LABELS AND THAT IS NOT A STYLE CHOICE.** ca65's
; anonymous labels are FILE-scoped, not `.proc`-scoped: the first version
; ended `cmp #ST_SORT / bne :+ / jmp do_sort` with no further `:` in this
; routine, so the stage-3 branch resolved to the next `:` ANYWHERE LATER IN
; THE FILE -- which was inside `do_init`. It assembled without a diagnostic
; and every stage-3 invocation restarted the round: the order was rebuilt
; from sentinels, no actor was ever published, and the machine cycled
; INIT->ROLL->SORT->SELECT->ROLL forever. Measured before the fix: 40
; invocations, 0 reaching ACTIVE.
; ===========================================================================
.export cb_schedule
.proc cb_schedule
        lda cb_turn
        and #$F0
        cmp #ST_ACTIVE
        bcc not_active
        clc                     ; stage 4: presentation owns the frame
        rts
not_active:
        cmp #ST_INIT
        bne try_roll
        jmp do_init
try_roll:
        cmp #ST_ROLL
        bne try_sort
        jmp do_roll
try_sort:
        cmp #ST_SORT
        bne stage_select
        jmp do_sort
stage_select:
        jmp do_select
.endproc

; ---------------------------------------------------------------------------
; ROUND_INIT -- the round boundary.
;
; §12.1: check BOTH sides have an eligible living participant BEFORE
; generating any initiative, so an empty population never costs a draw.
; ---------------------------------------------------------------------------
.proc do_init
        jsr both_sides_live
        bcs begin
        ; NO_ELIGIBLE_HOLD: stay at stage 0 and consume nothing. The hold is
        ; stable because `both_sides_live` reads flags and draws nothing.
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        clc
        rts
begin:  inc cb_round
        ldx #CB_MAX - 1
:       lda cb_flags, x
        and #<~(CB_F_ACTED | CB_F_REVIVED)
        sta cb_flags, x
        lda #0
        sta cb_init, x
        sta cb_tie, x
        lda #CB_EMPTY
        sta cb_order, x
        dex
        bpl :-
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        lda #ST_ROLL            ; cursor 0
        sta cb_turn
        sec
        rts
.endproc

; ---------------------------------------------------------------------------
; ROUND_ROLL -- at most TWO combatants per invocation (D7).
;
; An exhausted retry budget ENDS THE INVOCATION, not the sample: the cursor
; does not advance, no initiative is computed and no tie is drawn.
; ---------------------------------------------------------------------------
.proc do_roll
        lda #2
        sta roll_left           ; combatants remaining this invocation
next:   lda cb_turn
        and #$0F
        cmp #CB_MAX
        bcc have
        ; every slot visited: construction complete
        lda #ST_SORT
        sta cb_turn
        sec
        rts
have:   tax
        jsr participates
        bcs sample
        ; not a participant: advance and try again, at no RNG cost
        inc cb_turn
        jmp next
sample: jsr roll_one            ; C set on a completed sample
        bcc exhausted
        inc cb_turn
        dec roll_left
        bne next
        sec
        rts
exhausted:
        clc                     ; the cursor is unchanged; resume next time
        rts
.endproc

; ---------------------------------------------------------------------------
; roll_one -- one combatant's initiative and tie. C set when BOTH completed.
; ---------------------------------------------------------------------------
.proc roll_one
        stx roll_slot
        lda cb_eagi, x
        lsr a
        cmp #4
        bcs :+
        lda #4
:       cmp #49
        bcc :+
        lda #48
:       clc
        adc #1                  ; the bound n = spread + 1
        jsr range_reject        ; C set on acceptance, A = roll
        bcc no
        ldx roll_slot
        jsr init_one
        jsr xorshift32_c
        ldx roll_slot
        sta cb_tie, x
        sec
        rts
no:     clc
        rts
.endproc

; ---------------------------------------------------------------------------
; ROUND_SORT -- build the compact order, then sort it, in ONE invocation.
;
; **THE ORDER IS NOT PUBLISHED UNTIL BOTH ARE DONE** (D7): the stage leaves
; 2 only after the sort returns, so no partially constructed order is ever
; visible at stage 3.
; ---------------------------------------------------------------------------
.proc do_sort
        jsr build_order
        jsr sort_order
        lda #ST_SELECT
        sta cb_turn             ; cursor 0
        sec
        rts
.endproc

; ---------------------------------------------------------------------------
; TURN_SELECT -- consume a finished turn if one is published, then select.
; ---------------------------------------------------------------------------
.proc do_select
        jsr complete_turn       ; validates the witness; may do nothing
        ; now pick the next schedulable entry
        lda cb_turn
        and #$0F
        tay
loop:   cpy #CB_MAX
        bcs round_done
        ; ---- INVALID-INDEX PROTECTION (022-E.1 §4) ----
        ; THREE CASES, ONE COMPARISON. $00-$07 is a combatant index, $FF is
        ; the end-of-order sentinel, and $08-$FE is invalid -- and the last
        ; two are both "not a combatant index", so a single unsigned bound
        ; separates the valid case from both. It therefore replaces the old
        ; `cmp #CB_EMPTY / beq round_done` at **ZERO ADDITIONAL BYTES**: two
        ; bytes of compare and two of branch, either way.
        ;
        ; **BOUNDED HANDLING: AN INVALID ENTRY ENDS THE ORDER.** It is treated
        ; exactly as the sentinel is. `build_order` fills contiguously from
        ; slot 0, so an invalid entry means the structure is already broken,
        ; and continuing past it would consume turns in an order nothing can
        ; account for. Ending the round is bounded, deterministic and
        ; allocates nothing.
        ;
        ; **IT IS DELIBERATELY SILENT**, because counting the event would need
        ; a byte and §11 authorizes no allocation of any kind. The absence of
        ; a diagnostic counter is recorded as a production obligation, not
        ; hidden.
        ;
        ; This is the ONLY site that needs it: it is where an order entry
        ; becomes an index, and it sits before both the `tax` that reaches
        ; `cb_flags, x` and the `stx act_actor` that publishes.
        lda cb_order, y
        cmp #CB_MAX
        bcs round_done
        tax
        sty tmp0
        jsr schedulable
        ldy tmp0
        bcs found
        iny                     ; skip an unavailable entry
        jmp loop
found:  iny
        tya
        ora #ST_SELECT
        sta cb_turn             ; the cursor advances; the stage stays 3
        stx act_actor
        lda #CB_EMPTY
        sta anm_subject
        ; an ENEMY needs no presentation: claim it here and let the next
        ; invocation complete it.
        cpx #CB_ENEMY_BASE
        bcc party
        stx anm_subject         ; the scheduler claims its own placeholder
party:  lda cb_turn
        and #$0F
        ora #ST_ACTIVE
        sta cb_turn
        sec
        rts
round_done:
        lda #ST_INIT
        sta cb_turn
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        sec
        rts
.endproc

; ---------------------------------------------------------------------------
; complete_turn -- consume the published actor's turn exactly once.
; ---------------------------------------------------------------------------
.export complete_turn
.proc complete_turn
        lda act_actor
        cmp #CB_EMPTY
        beq none
        cmp anm_subject
        bne none                ; unclaimed or stale: reject, never migrate
        tax
        lda cb_flags, x
        and #CB_F_ACTED
        bne none                ; already consumed
        lda cb_flags, x
        ora #CB_F_ACTED
        sta cb_flags, x
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        sec
        rts
none:   clc
        rts
.endproc

; ---------------------------------------------------------------------------
; both_sides_live -- C set iff each side has a present, alive, unfled member.
; ---------------------------------------------------------------------------
.proc both_sides_live
        ldx #0
        ldy #0                  ; party count
:       jsr participates
        bcc :+
        iny
:       inx
        cpx #CB_ENEMY_BASE
        bcc :--
        cpy #0
        beq no
        ldy #0
:       jsr participates
        bcc :+
        iny
:       inx
        cpx #CB_MAX
        bcc :--
        cpy #0
        beq no
        sec
        rts
no:     clc
        rts
.endproc

.proc participates
        lda cb_flags, x
        and #CB_F_LIVE
        beq no
        lda cb_flags, x
        and #CB_F_ALIVE
        beq no
        lda cb_flags, x
        and #CB_F_FLED
        bne no
        sec
        rts
no:     clc
        rts
.endproc

.proc schedulable
        jsr participates
        bcc no
        lda cb_flags, x
        and #CB_F_ACTED
        bne no
        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
        sec
        rts
no:     clc
        rts
.endproc

.proc build_order
        ldy #0
        ldx #0
scan:   jsr participates
        bcc skip
        txa
        sta cb_order, y
        iny
skip:   inx
        cpx #CB_MAX
        bcc scan
        lda #CB_EMPTY
pad:    cpy #CB_MAX
        bcs done
        sta cb_order, y
        iny
        bne pad
done:   rts
.endproc

.proc sort_order
        ldx #0
count:  lda cb_order, x
        cmp #CB_EMPTY
        beq counted
        inx
        cpx #CB_MAX
        bcc count
counted:
        stx sort_n
        cpx #2
        bcc done
        ldy #1
outer:  cpy sort_n
        bcs done
        sty sort_i
        lda cb_order, y
        sta sort_key
        dey
        sty sort_j
inner:  ldy sort_j
        lda cb_order, y
        tay
        ldx sort_key
        jsr before
        bcc place
        ldy sort_j
        lda cb_order, y
        iny
        sta cb_order, y
        dec sort_j
        bpl inner
place:  ldy sort_j
        iny
        lda sort_key
        sta cb_order, y
        ldy sort_i
        iny
        jmp outer
done:   rts
.endproc

.proc before
        cpx #CB_EMPTY
        beq no
        cpy #CB_EMPTY
        beq yes
        lda cb_init, x
        cmp cb_init, y
        bcc no
        bne yes
        lda cb_tie, x
        cmp cb_tie, y
        bcc no
        bne yes
        stx tmp1
        tya
        cmp tmp1
        bcc no
        bne yes
no:     clc
        rts
yes:    sec
        rts
.endproc

.proc init_one
        sta tmp0                ; roll
        lda cb_eagi, x
        sta tmp1
        lsr a
        cmp #4
        bcs :+
        lda #4
:       cmp #49
        bcc :+
        lda #48
:       lsr a                   ; floor(spread / 2)
        sta tmp2
        lda tmp1
        clc
        adc tmp0
        bcs over                ; > 255 before the subtraction
        sec
        sbc tmp2
        bcc under
        bne store
under:  lda #1
        bne store
over:   lda #255
store:  sta cb_init, x
        rts
.endproc

; ===========================================================================
; cb_present -- ONE FRAME OF THE PRESENTATION, in bank 4's position.
;
; Called every frame BEFORE the scheduler, as the scene is. Its entire
; authority over the turn lifecycle is two writes:
;
;     anm_subject = pres_actor        the claim
;     cb_turn     = $30 | cursor      the request to re-enter the scheduler
;
; **IT NEVER WRITES `act_actor`, NEVER SETS AN ACTED BIT AND NEVER ADVANCES
; THE CURSOR.** `act_actor` is scheduler-owned; `anm_subject` is
; presentation-owned. That split is what makes a forged claim detectable: the
; presentation can only ever assert WHO it finished, never WHO IS CURRENT.
;
; It also cannot publish without a playback to finish -- the publication IS the
; playing -> idle transition of its own state machine, so it happens exactly
; once per episode. There is no second edge to publish on.
; ===========================================================================
        .export cb_present
.proc cb_present
        lda pres_state
        cmp #PRES_PLAYING
        beq playing

        ; idle: start a playback only when the scheduler has published an
        ; actor and is waiting at ACTIVE.
        lda cb_turn
        and #$F0
        cmp #ST_ACTIVE
        bne done
        lda act_actor
        cmp #CB_EMPTY
        beq done                ; ACTIVE with no actor is not ours to fix
        ; A PARTY ACTOR WAITS FOR ITS CONFIRMATION; an enemy placeholder does
        ; not, because nothing is being chosen for it.
        cmp #CB_ENEMY_BASE
        bcs begin
        ldx bt_phase
        cpx #BT_PHASE_ANIM
        bne done                ; still in PARTY_INPUT: no playback yet
begin:  sta pres_actor
        lda #PRES_FRAMES
        sta pres_left
        lda #PRES_PLAYING
        sta pres_state
        lda #BT_PHASE_ANIM
        sta bt_phase
done:   rts

playing:
        dec pres_left
        bne done                ; still animating
        ; ---- the single publication point ----
        lda pres_actor
        sta anm_subject
        lda cb_turn
        and #$0F
        ora #ST_SELECT
        sta cb_turn
        lda #PRES_IDLE
        sta pres_state
        lda #BT_PHASE_MENU
        sta bt_phase            ; the next actor starts in its menu
        rts
.endproc

; ===========================================================================
; cb_seed -- THE SEED PROCEDURE, with the deterministic non-zero fallback.
;
; §7.1's revised inputs: `frame_count` (both bytes), `demo_map`,
; `player_mt_x`, `player_mt_y`. Those are production symbols this prototype
; cannot link against, so they are read from stand-ins here -- what is being
; qualified is the MIXING and the FALLBACK, not the availability of the
; inputs, which §7.1 already records as a later production-source question.
;
; **THE FALLBACK IS THE WHOLE POINT.** A zero state is a fixed point of
; xorshift32: every shift and every xor of zero is zero, so a battle seeded
; with all four inputs zero would produce the same "random" order forever and
; nothing downstream could tell. E.1-D confirmed the stuck state directly.
; The fallback must therefore be unconditional on the RESULT, not on the
; inputs -- checking "are the inputs zero" misses every combination that
; cancels to zero through the xors.
; ===========================================================================
seed_fc_lo = cmb_a + 9
seed_fc_hi = cmb_a + 10
seed_map   = cmb_a + 11
seed_px    = cmb_a + 12
seed_py    = cmb_a + 13

        .export cb_seed
.proc cb_seed
        lda seed_fc_lo
        eor seed_px
        sta rng_state + 0
        lda seed_fc_hi
        eor seed_py
        sta rng_state + 1
        lda seed_map
        eor seed_fc_lo
        sta rng_state + 2
        lda seed_fc_hi
        eor seed_map
        eor seed_px
        sta rng_state + 3

        ; ---- the deterministic non-zero fallback ----
        ; Tested on the ASSEMBLED STATE, not on the inputs.
        lda rng_state + 0
        ora rng_state + 1
        ora rng_state + 2
        ora rng_state + 3
        bne ok
        lda #<::CB_RNG_SEED_LO
        sta rng_state + 0
        lda #>::CB_RNG_SEED_LO
        sta rng_state + 1
        lda #<::CB_RNG_SEED_HI
        sta rng_state + 2
        lda #>::CB_RNG_SEED_HI
        sta rng_state + 3
ok:     rts
.endproc

; ===========================================================================
; cb_recompose -- THE DIAGNOSTIC LIFECYCLE BOUNDARY (022-E.1 §6).
;
; Called from the same place `cb_initialize` is: inside `battle_compose`,
; after `ppu_render_off`, in the forced-blank maintenance frame. It reads the
; SAME TWO BITS under the SAME accepted M2-F.1 contract and adds no signal:
;
;   BT_F_REDRAW clear            battle ENTRY
;   set, with BT_F_NEWFORM       FORMATION REPLACEMENT
;   set, without BT_F_NEWFORM    ENVIRONMENT ONLY
;
; **IT COMPARES NOTHING.** 022-C's interim review rejected comparing the
; incoming formation against the outgoing one, because two instances may share
; a definition id and slot presence and differ in every mutable field. The
; same reasoning applies to scheduling state: an order built for the previous
; formation names slots whose occupants have been replaced, so it must be
; discarded unconditionally rather than checked for staleness.
; ===========================================================================
        .export cb_recompose
.proc cb_recompose
        lda bt_flags
        and #BT_F_REDRAW
        beq fresh_round         ; clear: battle entry
        lda bt_flags
        and #BT_F_NEWFORM
        beq env_only            ; set without NEWFORM: environment only
        ; ---- FORMATION REPLACEMENT ----
        ; fall through: the obsolete order and completion state go, and a
        ; fresh scheduling round is established.
fresh_round:
        ldx #CB_MAX - 1
clear:  lda #CB_EMPTY
        sta cb_order, x
        lda cb_flags, x
        and #<~CB_F_ACTED       ; completion state is obsolete too
        sta cb_flags, x
        dex
        bpl clear
        lda #ST_INIT
        sta cb_turn             ; stage 0, cursor 0 -- a fresh round
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject         ; no claim can survive the boundary
        rts
env_only:
        ; **WRITE NOTHING.** The current combatant and scheduling state are
        ; preserved whole: the order, the cursor, the stage, the published
        ; actor and any outstanding claim all stand. An environment change
        ; repaints; it does not restart the battle.
        rts
.endproc

; ---------------------------------------------------------------------------
; cb_present_reset -- the PRESENTATION's half of the same boundary.
;
; §3 requires bank 4 invalidate completion ownership at the required lifecycle
; boundaries. Bank 5 cannot do it for them: `pres_state` is bank 4's own
; animation state and bank 5 has no business writing it. So the presentation
; drops any playback in progress at a formation replacement, which is what
; stops a publication for a combatant that no longer exists.
; ---------------------------------------------------------------------------
        .export cb_present_reset
.proc cb_present_reset
        lda #PRES_IDLE
        sta pres_state
        lda #CB_EMPTY
        sta pres_actor
        rts
.endproc

; ===========================================================================
; cb_input -- THE INPUT POLICY (022-E.1 §5).
;
; Called once per frame, before the presentation. Edge-detects against the
; previous pad and decides by PHASE, not by flag.
;
; **THE DISCARD CONSUMES THE EDGE, AND THAT IS THE WHOLE MECHANISM.** A
; noninteractive frame still writes `pad_prev = pad_cur`, so a button held
; across a phase boundary has already had its edge consumed by the time the
; interactive phase arrives and produces NOTHING. Discarding by simply
; returning early would leave the edge intact and replay it on the first
; interactive frame -- a stale confirmation, which is the failure §5 names.
;
; START is handled FIRST and unconditionally: the diagnostic exit must work
; from any phase, including mid-playback, or a prototype that wedges cannot be
; left.
; ===========================================================================
        .export cb_input
.proc cb_input
        lda pad_cur
        eor pad_prev
        and pad_cur             ; A = edges pressed this frame
        sta tmp4

        ; ---- diagnostic exit, from any phase ----
        and #PAD_START
        beq no_start
        lda bt_flags
        ora #BT_F_EXIT
        sta bt_flags
no_start:
        ; ---- is this an interactive phase? ----
        ; PARTY_INPUT = stage 4, act_actor < 4, phase not ANIM. Anything else
        ; is noninteractive: construction, selection, an enemy placeholder, or
        ; playback.
        lda cb_turn
        and #$F0
        cmp #ST_ACTIVE
        bne discard
        lda act_actor
        cmp #CB_ENEMY_BASE
        bcs discard             ; an enemy placeholder takes no input
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq discard             ; playback input isolation

        ; ---- interactive ----
        lda tmp4
        and #(PAD_A | PAD_B | PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)
        beq done                ; SELECT alone is inert, see below
        inc in_accept
        lda tmp4
        and #PAD_A
        beq not_a
        lda #BT_PHASE_ANIM
        sta bt_phase            ; confirm: playback may begin
        jmp done
not_a:  lda tmp4
        and #PAD_B
        beq done
        lda #BT_PHASE_MENU
        sta bt_phase            ; cancel: back to the menu
        jmp done

discard:
        ; **SELECT IS INERT EVERYWHERE.** M2-D used it to cycle the acting
        ; member; under a scheduler the actor is chosen by initiative, so the
        ; former actor-selection input must do nothing at all rather than
        ; something harmless-looking.
        lda tmp4
        and #(PAD_A | PAD_B | PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)
        beq done
        inc in_discard

done:   lda pad_cur
        sta pad_prev            ; the edge is consumed either way
        rts
.endproc
