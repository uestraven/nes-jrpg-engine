; -----------------------------------------------------------------------------
; combat_sched.s -- INITIATIVE AND INDIVIDUAL TURN PROGRESSION, SWITCHABLE
; BANK 5.
;
; Assignment 022-E.2. The production implementation of the M2-F.2 architecture
; accepted as feasible under 022-E.1.
;
; **NO COMBAT MECHANIC EXISTS HERE.** No damage, healing, accuracy, criticals,
; functional Defend, resource consumption, enemy AI, status processing,
; Resonance, victory or defeat. What this module does is decide WHO ACTS and
; WHEN, and hand each turn to the inherited presentation.
;
; Every address it uses already existed as an `=` alias in `ram_world.s` over
; the M2-E scene overlay, so it allocates **no permanent RAM, no zero page, no
; overlay field and no CHR**:
;
;   cb_flags cb_eagi cb_init cb_tie cb_order cb_round cb_turn act_actor
;   anm_subject rng_state cmb_a..cmb_h cmb_prod
;
; **ONE field M2-F.1 declares and never writes carries real meaning here:
; `anm_subject`, the completion WITNESS.** Bank 4 writes the actor it has
; just finished animating; `complete_turn` consumes the claim only when it
; equals `act_actor`, so an unclaimed or stale claim is rejected rather than
; migrated. `anm_stage`, `anm_timer` and `anm_kind` are NOT used -- the
; retired feasibility presentation owned them, and the inherited `bt_timer`
; and `bt_phase` own the animation now.
;
; THE SCRATCH IS `cmb_a`..`cmb_h` PLUS THREE BYTES OF `cmb_prod`, all
; invocation-local. The RNG owns `tmp0`-`tmp3` and clobbers all four, which is
; why no counter lives there -- a feasibility defect found the hard way when
; the roll budget was kept in `tmp2` and one invocation sampled every
; combatant in the table.
; -----------------------------------------------------------------------------
        .include "world.inc"
; CONSTANTS ONLY -- the tables belong to battle.s, which is the note
; `combat.s` and `battle_entry.s` both carry for the same include. M2-F.4
; needs `BT_AI_*`, the authored behaviour identifiers the asset compiler
; emits, because `cb_enemy_turn` is the first reader `cb_ai` has ever had.
        .include "world_battle.inc"

; **EIGHTEEN CONSTANTS WERE DELETED FROM HERE AND THAT IS A RESULT.**
; `CB_ENEMY_BASE`, all six `CB_F_*` bits, the three `BT_PHASE_*` values and
; all eight `PAD_*` masks are ALREADY DEFINED in `world.inc` with the same
; names and the same values -- ca65 reported every one as "already defined" on
; the first integration build. The prototype was written against the accepted
; model rather than alongside it, so the integration inherits one definition
; of each instead of acquiring a second. Only the names below are genuinely
; new, and all of them are bank-5 implementation detail.
; **THE STAGE VALUES ARE `world.inc`'s, NOT A SECOND COPY.** The fixed-bank
; dispatch compares against `CB_STAGE_ACTIVE`, so a local literal here would
; be a second definition of the one value two banks must agree on -- the
; `bench_labels` / `tile_path` / palette-oracle lesson, applied before it
; could happen. These are short local names for readability only.
ST_INIT   = CB_STAGE_INIT
ST_ROLL   = CB_STAGE_ROLL
ST_SORT   = CB_STAGE_SORT
ST_SELECT = CB_STAGE_SELECT
ST_ACTIVE = CB_STAGE_ACTIVE





RNG_RETRY_BUDGET = 4

; ---- invocation-local scratch, inside cmb_a..cmb_h ------------------------
sort_i    = cmb_a + 1
sort_j    = cmb_a + 2
sort_key  = cmb_a + 3
roll_slot = cmb_a + 4
roll_left = cmb_a + 5
sort_n    = cmb_a + 0
rng_n     = cmb_a + 6
rng_thr   = cmb_a + 7
; `cmb_a`..`cmb_h` is eight bytes and the scheduler needs eleven, so the last
; three sit in `cmb_prod` -- the same declared arithmetic-scratch group, four
; bytes at `cbv_base + 212`, written by nothing in M2-F.1. **NO NEW
; ALLOCATION**: both groups are already part of the 235-byte model.
rng_v     = cmb_prod + 0
rng_m     = cmb_prod + 1
rng_nm1   = cmb_prod + 2

; The seed inputs are read directly from `frame_count`, `demo_map`,
; `player_mt_x` and `player_mt_y`; the feasibility aliases are gone because
; the coherent read needs the counter bytes as a PAIR, not as two names.

        .import cb_resolve, cb_invalidate, cb_row_all
        .import reso_expire
; 025-C/D: the ability and status module, in this same bank. The scheduler
; needs four of its routines -- the round-boundary lifecycle, the effective
; agility, the turn-blocking predicate and the weighted enemy choice -- and
; nothing else in it.
        .import status_tick, status_poison, status_agi_scale
        .import status_blocks_turn, status_confused_p, ai_choose

        .segment "BANK05"

; ===========================================================================
; cb_entry -- THE ONE BANK-5 ENTRY POINT. Y selects the service.
;
; **Y SURVIVES `far_call`** -- `BANKED_EXECUTION.md` §11 -- so parameterising
; the entry costs the FIXED BANK NOTHING. The dispatch lives here, in the
; switchable bank, where a byte is abundant. An equivalent fixed-bank table
; was costed at 24 bytes plus a 4-byte table and is not needed.
; ===========================================================================
        .export cb_entry
.proc cb_entry
        cpy #0
        bne frame
        ; **`cb_recompose` RUNS FIRST, AND THE SIGNAL LIFETIME IS WHY.**
        ; `cb_initialize` CONSUMES `BT_F_NEWFORM` -- that is the accepted
        ; M2-F.1 contract -- so anything that needs to distinguish a formation
        ; replacement from an environment change has to read the bit before
        ; it. Running the invalidation after the initializer would see the bit
        ; already cleared and treat every replacement as an environment
        ; change, leaving the obsolete order in place.
        jsr cb_recompose
        jsr cb_initialize       ; same bank: an ordinary call
        ; ---- D22: the authored row pass, AFTER the initializer returns.
        ; **NOT inside `init_party`**: CLAUDE.md records that its closing
        ; `bpl slot` sits at exactly -128, and a three-byte `jsr` there
        ; produced `Range error (-131 not in [-128..127])` on the first
        ; attempt -- predicted by the project's own record.
        jsr cb_row_all
        ; **SEED ONCE, AT BATTLE ENTRY ONLY.** `cb_initialize` establishes
        ; `rng_state` from M2-F.1's fixed literal; `cb_seed` then mixes the
        ; §7.1 inputs over it. A RECOMPOSITION must not re-seed -- re-seeding
        ; on a formation replacement would restart the stream mid-battle and
        ; make two consecutive formations deal correlated orders -- so the
        ; same `BT_F_REDRAW` bit that distinguishes entry from recomposition
        ; gates it, read in bank 5 at no fixed-bank cost.
        lda bt_flags
        and #BT_F_REDRAW
        bne entry_done          ; set: a recomposition, keep the stream
        jmp cb_seed
entry_done:
        rts
        ; **SERVICE 1 IS THE SCHEDULER ALONE, AND THE FIRST VERSION PUT
        ; THE PRESENTATION HERE TOO.** That was wrong in a way only the
        ; integrated build could show: `battle_frame`'s conditional dispatch
        ; skips bank 5 entirely when `cb_turn >= $40`, which is PRECISELY
        ; when the presentation has work to do -- so the publication could
        ; never happen and the machine stuck at stage $41. Measured: 200
        ; battle frames, `cb_turn` reaching $41 and staying there.
        ;
        ; The presentation is bank 4's, in `combat_pres.s`, called from
        ; `bt_update` every frame. That is also what makes §3's bank-4
        ; ownership requirements testable at all: a presentation living in
        ; bank 5 could be shown to respect the FIELD split but says nothing
        ; about bank 4.
frame:  jmp cb_schedule
.endproc

.export cb_schedule
.proc cb_schedule
        ; ---- 023-C.2 INCREMENT B: RESOLUTION PRECEDES SCHEDULING ----
        ; §16's precedence, delivered by ORDERING rather than by a flag: a
        ; pending action cannot be overtaken by ordinary scheduling because
        ; ordinary scheduling is not reachable while one is pending.
        lda act_stage
        beq sched_only          ; ACT_STAGE_IDLE
        jmp cb_resolve
sched_only:
        ; ---- 027-B: THE TERMINAL EVALUATION LIVES HERE, AND IT HAS TO ----
        ; **NEITHER ROUND-BOUNDARY HOOK IS REACHABLE WHEN THE PARTY IS WIPED.**
        ; At ST_ACTIVE with no action pending the dispatch below routes to
        ; `cb_enemy_turn`, which returns at once for a party actor -- so the
        ; machine sits at ACTIVE for ever and `do_init` and `do_select` are
        ; never called again. Measured: the party fully dead at iteration 11
        ; with `bt_phase` MENU and `cb_outcome` still 0 on every one of 2,400
        ; sampled frames, the scene leaving without ever publishing a defeat.
        ;
        ; This is the ONE point that runs every frame, and it is guarded by
        ; `act_stage == 0` above -- so no action is in flight and no entry is
        ; mid-resolution, which is what "after the complete committed action"
        ; requires. It is IDEMPOTENT: `cb_outcome` is never revised, so the
        ; first non-zero value stands however many frames reach this.
        ; ---- F7-PRES-002 / DE09: PRESENTATION FINISHES FIRST ----
        ; **VICTORY MAY NOT INTERRUPT A PENDING DAMAGE OR DEATH ANIMATION,
        ; AND NEITHER MAY THE NEXT COMBATANT.** `act_stage == 0` above says
        ; no ACTION is in flight; it says nothing about the presentation the
        ; last action left running, and the terminal evaluation below would
        ; otherwise announce a victory over a creature still dissolving.
        ; `anm_kind` is the one latch that covers both: 1 is a damage
        ; reaction, 2 is a death dissolve, and both clear themselves on a
        ; bounded countdown -- so this holds for at most 20 or 32 frames and
        ; cannot deadlock.
        ;
        ; It gates the ENEMY turn as well as the terminal evaluation,
        ; because §2 forbids a subsequent action interrupting an unfinished
        ; death presentation.
        jsr cb_terminal
        ; ---- BPI-002 work package E: A CONCLUDED BATTLE SCHEDULES NOTHING
        ; **THE SCENE IS OPEN FOR AS LONG AS THE PLAYER LEAVES IT OPEN NOW,
        ; AND THE SCHEDULER WENT ON TURNING ROUNDS THROUGHOUT.** Measured at
        ; M2-F.7 closure and carried forward: 238 RNG draws across 240 held
        ; frames with nothing acting, because `do_roll` draws initiative at
        ; every round boundary and the round boundary kept arriving. Harmless
        ; in itself -- no combatant can act, the outcome is never revised and
        ; the reward is published once -- but it is motion with no purpose
        ; and it burns the RNG cursor a future save format may want to carry.
        ;
        ; The test is AFTER `cb_terminal`, which is what keeps the evaluation
        ; reachable: the publication is the thing that makes this true, so
        ; gating it on itself would stop the battle ever concluding. Below the
        ; test nothing runs -- no stage dispatch, so no `do_init`, `do_roll`,
        ; `do_sort`, `do_select` and no `cb_enemy_turn`.
        ;
        ; Presentation and input are untouched: both are bank 4's, reached
        ; through `battle_frame` on the same tick, so the results stay drawn
        ; and `cb_diag_request` still sees the A edge that releases the scene.
        lda cb_outcome
        bne presenting
        lda cb_turn
        and #CB_STAGE_MASK
        cmp #ST_ACTIVE
        bcc not_active
        ; **THE HOLD IS ON THE ENEMY TURN ALONE, NOT ON THE DISPATCH.**
        ; §2 forbids a subsequent action interrupting an unfinished death
        ; presentation, and this is the one place a new action is published.
        ; A draft put the test ABOVE the stage dispatch, which also blocked
        ; `do_init` and `do_select` -- and the round then never started at
        ; all: measured, `cb_turn` 0x00 with no actor after 240 frames,
        ; because a latch the scheduler cannot advance was holding the
        ; scheduler that advances it. Victory is held by `cb_terminal`'s own
        ; gate instead, which is where both of its callers meet.
        lda anm_kind
        bne presenting          ; a reaction or a dissolve owns these frames
        jmp cb_enemy_turn       ; stage 4: a PARTY actor means presentation
                                ; owns the frame and this returns at once; an
                                ; ENEMY actor acts here, M2-F.4 024-C1
presenting:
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

        ; ---- 025-D D1: THE STATUS LIFECYCLE, ONCE PER ROUND, IN ORDER ----
        ; **DURATIONS TICK BEFORE POISON DAMAGES, AND BOTH BEFORE
        ; INITIATIVE.** The addendum §2.6 makes once-per-round BINDING: a
        ; per-turn tick makes a status's real length depend on turn order,
        ; which the player cannot see. And the ORDER within the round matters
        ; twice over -- a Poison expiring this round must not also damage, and
        ; a Haste or Slow expiring this round must not scale the initiative
        ; that is rolled immediately below.
        ;
        ; Poison cannot kill (`POISON_STEP` floors at 1 HP), so neither call
        ; can change liveness and the `both_sides_live` verdict taken above
        ; still holds when they return.
        ; ---- 026-B R02: MARK EXPIRY, BEFORE THE STATUS LIFECYCLE ----
        ; Addendum §3.5 puts it here and the order matters for the same reason
        ; the two status calls are ordered: a mark expiring at this boundary
        ; must not still be reactable during the round that follows, and
        ; nothing in the status lifecycle may run between the expiry and the
        ; initiative that is rolled below. The sweep reads `cb_round`, which
        ; the `inc` above has already advanced, so it sees the round it is
        ; ENTERING -- which is what makes the age arithmetic correct.
        ;
        ; It cannot change liveness, so the `both_sides_live` verdict taken
        ; above still holds when it returns, exactly as the two status calls
        ; are documented to.
        jsr reso_expire
        jsr status_tick
        jsr status_poison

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
        and #CB_CURSOR_MASK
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
        ; **COMPLETED LOGICAL SAMPLE 1 OF 2: the initiative range sample.**
        ; 022-E.3-R2 §4 and the consumption contract in
        ; `M2F2_ARCHITECTURE_PROPOSAL.md` §4.4: `rng_calls` counts COMPLETED
        ; LOGICAL SAMPLES, modulo 256 -- one range sample and one full-byte
        ; tie sample per combatant eligible at round initialization, so a
        ; full eight-combatant round advances it by exactly 16 and it wraps
        ; every sixteen rounds.
        ;
        ; **IT IS COUNTED HERE AND NOT INSIDE `range_reject`, AND THAT IS
        ; WHAT MAKES A REJECTION FREE.** `range_reject` advances the raw
        ; generator once per retry and can return with C clear after four of
        ; them; this instruction is past `bcc no`, so a rejected draw, an
        ; exhausted budget and a suspended slice increment nothing. A
        ; resumption therefore increments exactly once, when the sample
        ; finally completes, which is the contract's "retry and resumption"
        ; clause.
        ;
        ; `inc abs` touches N and Z and leaves A, X, Y and **C** alone -- and
        ; C is the acceptance flag this routine is in the middle of acting
        ; on. The `ldx` that follows sets N and Z itself, so nothing reads a
        ; flag this clobbers.
        inc rng_calls
        ldx roll_slot
        jsr init_one
        jsr xorshift32_c
        ldx roll_slot
        sta cb_tie, x
        ; **COMPLETED LOGICAL SAMPLE 2 OF 2: the full-byte tie sample.** It
        ; is unrestricted -- every byte is acceptable, so it cannot reject
        ; and cannot be suspended. Counted after the byte is stored, so the
        ; counter never leads the state it describes. The `sec` below sets
        ; the return flag explicitly, so this `inc`'s N and Z are dead.
        inc rng_calls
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
        ; ---- D21: OPPOSING-SIDE VIABILITY BEFORE ANOTHER ACTOR IS PUBLISHED
        ; It is placed here, after retirement and before publication, so it
        ; cannot interrupt the original committed action -- by the time it
        ; runs the action has been applied, played back, accepted and retired.
        ; It routes into the INHERITED NO_ELIGIBLE_HOLD at stage 0 rather than
        ; inventing a second hold: `do_init` already refuses to initialise a
        ; round while a side is exhausted, and consumes nothing while it
        ; refuses. With both sides living this costs one call and changes
        ; nothing, which is what keeps the amendment bounded.
        jsr both_sides_live
        bcs viable
        lda #ST_INIT
        sta cb_turn
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        rts
viable:
        ; now pick the next schedulable entry
        lda cb_turn
        and #CB_CURSOR_MASK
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
        ; ---- D16: DEFEND EXPIRES WHEN THE TURN IS **REACHED**, ACTED ON OR
        ; ---- NOT -- so it is cleared on the VISIT, before the schedulability
        ; filter. Clearing it inside `found:` would miss exactly the case the
        ; ratified wording exists for: a skipped turn. `schedulable` reads
        ; LIVE, ALIVE, FLED, ACTED and REVIVED and never reads DEFEND, so
        ; clearing it first cannot change the scheduling decision.
        lda cb_flags, x
        and #<~CB_F_DEFEND
        sta cb_flags, x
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
        ; ---- M2-F.4 024-C1: THE ENEMY PLACEHOLDER CLAIM IS GONE ----
        ; This used to read "an ENEMY needs no presentation: claim it here and
        ; let the next invocation complete it", and `stx anm_subject` was that
        ; claim -- `complete_turn` requires `act_actor == anm_subject`, so
        ; claiming the witness at publication retired the turn on the very next
        ; invocation with no action, no resolution and no presentation. That
        ; deterministic no-effect turn is exactly what 024 §6 C1 replaces.
        ;
        ; **THE WITNESS IS NOW EARNED THE SAME WAY A PARTY MEMBER'S IS.** An
        ; enemy turn publishes a request through `cb_enemy_turn`, the shared
        ; resolver resolves it, the presentation plays it back and claims
        ; `anm_subject` when the playback and the reading hold finish, and
        ; `complete_turn` retires it exactly once. Removing the claim is what
        ; makes an enemy turn a turn rather than a formality, and it is a
        ; DELETION: no new state, no parallel lifecycle.
        lda cb_turn
        and #CB_CURSOR_MASK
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
.import cb_terminal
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
;
; **`participates` IS THE ONE DEFINITION OF "COUNTS AS STILL IN THE BATTLE"**,
; and 027-B exports it rather than copying it. A first draft of `cb_terminal`
; re-derived the LIVE-and-ALIVE test for itself and was a second copy within
; minutes of being written -- and it had already lost the `CB_F_FLED` arm,
; so an escaped combatant would have counted toward its own side's survival.
; ---------------------------------------------------------------------------
        .export participates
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

.export schedulable
.proc schedulable
        jsr participates
        bcc no
        lda cb_flags, x
        and #CB_F_ACTED
        bne no
        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
        ; **SLEEP AND PARALYSIS PREVENT A TURN** -- 025-D ST02 and ST05. It
        ; belongs in the ONE eligibility predicate rather than at each caller:
        ; `do_select`, `cb_enemy_turn` and `do_validate` all consult this, and
        ; a blocked combatant must be skipped by every one of them.
        ;
        ; **CONFUSION DELIBERATELY DOES NOT BLOCK.** It REDIRECTS, and keeping
        ; a confused member out of the player's hands is an OWNERSHIP question
        ; `cb_sync_actor` answers -- blocking the turn here would make a
        ; confused combatant do nothing at all, which is not what ST06 says.
        jsr status_blocks_turn
        bcs no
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
        ; **THE EFFECTIVE AGILITY, NOT THE BASE ONE** -- 025-D ST07/ST08.
        ; `status_agi_scale` applies Haste and Slow and returns the figure;
        ; `cb_eagi` is NOT mutated, because the effective statistic is DERIVED
        ; and storing it would compound the scaling every round. Costs the same
        ; three bytes the `lda cb_eagi, x` it replaces did.
        jsr status_agi_scale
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

; ---- the generator and the range mapper, from the planning source ----
; **THE PLANNING SOURCE PUTS THESE IN ITS OWN `PLAN*` SEGMENTS**, which this
; ROM's linker configuration has no memory area for -- `ld65: Error: Missing
; memory area assignment for segment 'PLAN4'`. They are re-homed in BANK05
; explicitly rather than by inheriting whatever segment happened to be open.
        .segment "BANK05"
        .export xorshift32_c, range_reject
;: **CLOBBERS X.** The `<< 23` term shifts with `ldx #7` / `dex` / `bne`, so
;: it returns X = 0. Nothing in the generator needs X, but two callers of
;: `range_reject` did -- see that routine's header for what it cost.
.proc xorshift32_c
        ; t = x << 8  -- a pure reindex, no bit shifts at all
        lda rng_state + 2
        sta tmp3
        lda rng_state + 1
        sta tmp2
        lda rng_state + 0
        sta tmp1
        lda #0
        sta tmp0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3

        ; t = x >> 9  ->  >> 8 then >> 1
        lda rng_state + 3
        sta tmp2
        lda rng_state + 2
        sta tmp1
        lda rng_state + 1
        sta tmp0
        lsr tmp2
        ror tmp1
        ror tmp0
        lda rng_state + 0
        eor tmp0
        sta rng_state + 0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2

        ; t = x << 23  ->  << 16 then << 7
        lda rng_state + 1
        sta tmp3
        lda rng_state + 0
        sta tmp2
        lda #0
        sta tmp1
        sta tmp0
        ldx #7
:       asl tmp2
        rol tmp3
        dex
        bne :-
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3
        lda rng_state + 0
        rts
.endproc
; ---------------------------------------------------------------------------
; THE RANGE MAPPER -- unbiased rejection, bounded retries, resumable.
;
; A = the exclusive bound n (spread + 1), 2 <= n <= 128. Returns C SET on
; acceptance with the value in A; C CLEAR when the slice's retry budget was
; exhausted, which the caller RESUMES later and which is unbiased because the
; generator state has simply advanced and nothing was discarded.
;
; **IT CLOBBERS X AND Y AS WELL AS `cmb_a + 6`, `cmb_a + 7` AND
; `cmb_prod + 2`.** Y is the retry budget here; X belongs to `xorshift32_c`,
; which ends with `ldx #7` and a `dex`/`bne` loop and therefore returns X = 0,
; and to `reduce`, which uses it as a shift counter and leaves it at $FF. The
; scratch bytes have been documented since the `ai_choose` defect; **the
; REGISTER clobber was not, and 026-D measured two production defects that
; depended on X surviving**:
;
;   * `tseq_build`'s `random` arm called `ai_nth_eligible` with X = 0, so
;     `tseq_side_base` read a PARTY actor and an ENEMY's `random` ability
;     struck another enemy;
;   * `status_apply` wrote `cb_st_*, x` after the roll, so every PROBABILISTIC
;     status landed on combatant 0 rather than on the target.
;
; Both are corrected at their call sites and both are held by a negative
; control. **A caller that needs X must reload or stash it.** `ai_choose`
; already did; `do_crit` is safe because `damage` reloads X itself.
;
; **THRESHOLD 256 IS NOT REPRESENTABLE IN A BYTE, AND THE FIRST VERSION OF
; THIS ROUTINE REJECTED EVERY DRAW FOR THE THREE BOUNDS THAT NEED NO
; REJECTION AT ALL.** For n dividing 256 -- n = 8, 16, 32, 64, 128 -- the
; acceptance threshold floor(256/n)*n is exactly 256, which stored in eight
; bits is 0, so `cmp thr / bcc accept` could never accept and the budget
; exhausted every single time. The planning table meanwhile reported
; P(accept) = 1.00000 for those bounds, because it was computed in Python
; from the mathematical model while the assembly did the opposite. Nothing
; compared the two. The fix is a separate unconditional-acceptance path, and
; the lesson is that a model and an implementation agree only when something
; checks.
;
; The reduction is a BOUNDED SUBTRACT-SHIFT, not repeated subtraction:
; repeated subtraction costs O(256/n) and is therefore WORST at the smallest
; bound, which is the lowest agility -- measured at 12,555 cycles for a
; round at agility 1 against 6,958 at agility 100. The ladder below is at
; most eight iterations whatever n is.
; ---------------------------------------------------------------------------
.export range_reject
.proc range_reject
        sta rng_n
        sec
        sbc #1
        sta rng_nm1             ; n - 1, for the power-of-two mask
        and rng_n
        bne has_rem             ; n & (n-1) != 0  ->  not a power of two

        ; ---- n DIVIDES 256: every byte is acceptable ----
        ; The reduction is a mask, the acceptance is unconditional, and no
        ; retry can occur. This is the path the first version could never
        ; reach because its threshold was 256 stored as 0.
        jsr xorshift32_c
        and rng_nm1
        sec
        rts

has_rem:
        ; threshold = 256 - (256 mod n), computed entirely in eight bits:
        ; (256 - n) mod n == 256 mod n, and 256 - n always fits.
        lda #0
        sec
        sbc rng_n
        jsr reduce
        sta rng_thr
        lda #0
        sec
        sbc rng_thr
        sta rng_thr
        ldy #RNG_RETRY_BUDGET
retry:  jsr xorshift32_c
        cmp rng_thr
        bcc accept
        dey
        bne retry
        ; ---- BUDGET EXHAUSTED ----
        ; C clear, and the caller must treat this as "no sample yet": no
        ; initiative is computed, the roll cursor does not advance and the
        ; tie byte is not drawn. Resuming later is unbiased because the
        ; generator state advanced and nothing was discarded.
        clc
        rts
accept: jsr reduce
        sec
        rts
.endproc

.proc reduce
        sta rng_v
        lda rng_n
        sta rng_m
        ldx #0
        ; Shift n left while doubling it would still not exceed the value.
up:     lda rng_m
        cmp #$80
        bcs down                ; one more shift would leave eight bits
        asl a
        cmp rng_v
        beq take
        bcs down                ; m*2 > v: stop
take:   sta rng_m
        inx
        cpx #8
        bcc up
down:   lda rng_v
loop:   cmp rng_m
        bcc skip
        sec
        sbc rng_m
skip:   lsr rng_m
        dex
        bpl loop
        rts
.endproc

; ---------------------------------------------------------------------------
; `cb_seed` AND `cb_recompose` LIVE HERE AND NOT IN THE PRESENTATION'S BANK.
; Both write scheduler-owned state -- `cb_recompose` clears `cb_order`,
; `cb_turn` and every ACTED bit, and `cb_seed` writes `rng_state` -- so
; placing them in bank 4 would contradict the ownership split this build
; exists to establish. The first split moved them by POSITION in the file
; rather than by what they write, and ca65 caught it only because they
; referenced a constant bank 4 did not define.
; ---------------------------------------------------------------------------

        .export cb_seed
.proc cb_seed
        ; ---- P05: A BOUNDED COHERENT READ OF THE 16-BIT FRAME COUNTER ----
        ;
        ; **THE FEASIBILITY PROCEDURE IS NOT ACCEPTABLE AND 022-E.2 §7.2 SAYS
        ; SO.** It read `frame_count` and `frame_count + 1` as two independent
        ; instructions and rested on three arguments Headquarters rejected by
        ; name: forced blank alone, a sampled absence of NMI execution, and
        ; the weaker claim that an incoherent seed is merely non-zero.
        ;
        ; The hazard is real. `src/runtime/frame.s` increments LOW BYTE FIRST:
        ;
        ;       inc frame_count
        ;       bne :+
        ;       inc frame_count+1
        ;
        ; so reading `lo` as $FF and then `hi` after an intervening NMI has
        ; wrapped it yields a pair 256 TOO HIGH.
        ;
        ; This reads `hi`, then `lo`, then `hi` again. If `hi` moved, the pair
        ; is discarded and re-read once -- after a wrap the new `lo` is small
        ; and the new `hi` is final, so ONE re-read suffices and there is no
        ; retry loop to bound. `hi` changes at most once per 256 NMIs and two
        ; NMIs cannot fall inside the ten cycles this spans.
        ;
        ; **It costs no storage**: the pair lives in A and X and goes straight
        ; into `rng_state`, which is the destination. And it is correct whether
        ; or not NMI is enabled, so it does not depend on being called from
        ; forced blank.
        ldx frame_count + 1     ; hi
        lda frame_count         ; lo
        cpx frame_count + 1     ; did hi move under us?
        beq coherent
        ldx frame_count + 1     ; it did -- take the NEW hi
        lda frame_count         ; and the post-wrap lo
coherent:
        ; A = frame_count low, X = frame_count high, coherent as a pair.
        ;
        ; The mix is §7.2's approved input set: both counter bytes, the map and
        ; both player metatile coordinates. `rng_state + 2` and `+ 3` hold the
        ; raw pair until the last two words are computed, so no scratch byte is
        ; borrowed for it.
        sta rng_state + 2       ; raw lo
        stx rng_state + 3       ; raw hi
        eor player_mt_x
        sta rng_state + 0       ; lo ^ px
        txa
        eor player_mt_y
        sta rng_state + 1       ; hi ^ py
        lda rng_state + 3       ; hi
        eor demo_map
        eor player_mt_x
        tax                     ; X = hi ^ map ^ px
        lda demo_map
        eor rng_state + 2       ; map ^ lo
        sta rng_state + 2
        stx rng_state + 3

        ; ---- THE BUILD-TIME QUALIFICATION OVERRIDE (§7.3) ----
        ; **A BUILD-TIME `.ifdef`, NOT A RUNTIME FLAG.** No byte anywhere
        ; selects between the two paths, so there is nothing a running game
        ; could set. The ordinary production ROM excludes these instructions
        ; entirely; they are not merely unreachable in it.
        ;
        ; Placed BEFORE the fallback test deliberately: the designated seed is
        ; non-zero, so the fallback is a no-op after it and the two paths
        ; cannot interact.
.ifdef CB_QUALIFY_SEED
        lda #<::CB_RNG_SEED_LO16
        sta rng_state + 0
        lda #>::CB_RNG_SEED_LO16
        sta rng_state + 1
        lda #<::CB_RNG_SEED_HI16
        sta rng_state + 2
        lda #>::CB_RNG_SEED_HI16
        sta rng_state + 3
.endif

        ; ---- the deterministic non-zero fallback ----
        ; **TESTED ON THE ASSEMBLED STATE, NOT ON THE INPUTS.** Solving the mix
        ; shows 256 input combinations produce a zero state and 255 of them
        ; have non-zero inputs, so an input-conditioned test would pass 255 of
        ; 256 straight through to a generator fixed point.
        lda rng_state + 0
        ora rng_state + 1
        ora rng_state + 2
        ora rng_state + 3
        bne ok
        lda #<::CB_RNG_SEED_LO16
        sta rng_state + 0
        lda #>::CB_RNG_SEED_LO16
        sta rng_state + 1
        lda #<::CB_RNG_SEED_HI16
        sta rng_state + 2
        lda #>::CB_RNG_SEED_HI16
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
        ; ---- ARC-017-R: AND NEITHER MAY THE PRESENTATION ----
        jsr cb_invalidate
        rts
env_only:
        ; **WRITE NOTHING.** The current combatant and scheduling state are
        ; preserved whole: the order, the cursor, the stage, the published
        ; actor and any outstanding claim all stand. An environment change
        ; repaints; it does not restart the battle.
        rts
.endproc


; ===========================================================================
; cb_enemy_turn -- the ACTIVE arm: an enemy acts, a party member waits.
;
; **M2-F.4 024-C1.** `cb_schedule` used to answer stage ACTIVE with `clc/rts`
; -- "presentation owns the frame" -- which is right for a party member and
; was the reason an enemy turn could never do anything. A party actor still
; takes exactly that path, in the same number of cycles plus the dispatch.
;
; THE ARCHITECTURAL DIFFERENCE IS SELECTION AND NOTHING ELSE, which is what
; 024 §5.1 requires. This writes `act_kind`, `act_target` and `act_stage` --
; the SAME three fields `bt_demo_dispatch` writes for a player command, in the
; same order, to the same values' meanings. It does not write `act_actor`
; (the scheduler's), does not touch `cb_hp_*` (the resolver's), does not write
; `anm_subject` (the presentation's), implements no damage formula, fabricates
; no outcome and retires nothing.
;
; BOUNDED AND RESUMABLE, §5.4. At most one target draw per turn, through the
; existing `range_reject`; a budget exhaustion returns C clear and the turn is
; simply re-attempted on a later frame, which is the accepted suspension
; contract and not a retry loop. Presentation never reaches this path, so it
; cannot advance gameplay RNG.
; ===========================================================================
.export cb_enemy_turn
.proc cb_enemy_turn
        lda act_actor
        cmp #CB_EMPTY
        beq hold
        cmp #CB_ENEMY_BASE
        bcs enemy
        ; **A CONFUSED PARTY MEMBER IS DRIVEN FROM HERE** -- 025-D ST06. The
        ; presentation owns a party actor, except where Confusion has taken it
        ; away: `cb_sync_actor` refuses ownership of a confused member, so
        ; nothing would otherwise publish an action for it and the round would
        ; hang on a turn nobody could take. The autonomous path is the SAME one
        ; an enemy takes -- one routine, so a confused member cannot act by a
        ; rule no enemy follows.
        tax
        jsr status_confused_p
        bcc hold                ; not confused: the presentation owns it
        jmp actionable
enemy:
        tax
actionable:
        ; **STILL ACTIONABLE?** An enemy can be killed between publication and
        ; its own turn -- the party acts in between -- and a dead actor must
        ; not act. It is NOT retired here: `complete_turn` owns retirement and
        ; the exhaustion hold owns the dead end, which is 024 §6 C6.
        lda cb_flags, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #(CB_F_LIVE | CB_F_ALIVE)
        bne hold
        ; One request per turn. `act_stage` is non-zero from publication until
        ; the action retires, and `cb_schedule` routes to the resolver while it
        ; is -- so reaching here with either set would be a second publication.
        lda act_stage
        bne hold
        lda act_committed
        bne hold

        ; **ONE CALL, AND ONE LOGICAL SAMPLE, FOR BOTH DECISIONS** -- 025-A
        ; D2. `ai_choose` publishes `act_kind`, `act_target` and, for a real
        ; ability, `act_ability`; it falls back to `ai_action`'s bounded
        ; ATTACK-or-DEFEND when no behaviour rule is executable, so EA04's
        ; "always resolves to an executable action" holds without a second
        ; policy. C clear means no legal target or an exhausted draw budget,
        ; both of which are holds rather than failures.
        jsr ai_choose
        bcc hold
        lda #ACT_STAGE_REQ
        sta act_stage
hold:
        clc                     ; the scheduler consumed no stage transition
        rts
.endproc

; ===========================================================================
; ai_action -- X = the acting enemy's slot. -> act_kind. Preserves X.
;
; **RESOURCE-DEFINED, NOT A PARALLEL AI STATE STRUCTURE.** §5.2 asks that
; existing behaviour identifiers be preferred, and `cb_ai` already holds one
; per combatant: the asset compiler validates the authored `ai` key against
; `BT_ENEMY_AI` and `init_enemies` copies it from `bt_edef_ai` at
; initialization. It has been WRITTEN THREE TIMES AND READ NEVER since
; M2-F.1; this is its first reader, so enemy variety costs ZERO new RAM.
;
; **ONLY IMPLEMENTED RESOLUTIONS ARE SELECTED, WHICH IS WHY THE MAP IS SMALL.**
; §5.2 forbids introducing an ability mechanic to demonstrate variety. Of the
; six commands the resolver dispatches, exactly two have functional
; resolution: ATTACK, which runs the accuracy, critical and damage pipeline,
; and DEFEND, which sets the protection flag bank 5 owns. MAGIC, SKILL, ITEM
; and FLEE reach `k_other`, which commits and completes without effect -- so
; selecting one would be a no-effect turn by another name, the very thing C1
; replaces.
;
;   PASSIVE     -> DEFEND, which is a real implemented action and makes a
;                  passive enemy observably different without a new mechanic
;   AGGRESSIVE  -> ATTACK
;   CASTER      -> ATTACK, the BOUNDED FALLBACK §5.2 asks for: no offensive
;   SUPPORT        ability resolution and no heal resolution exist, so a
;                  class whose preferred action has none falls back to the
;                  basic physical attack rather than to a no-effect command
; ===========================================================================
; **EXPORTED FOR 025-B's FEASIBILITY PROTOTYPE ONLY.** `combat_abil.s`'s
; bounded fallback reuses the existing class-to-command mapping rather than
; duplicating it; the export costs no bytes and `make world` links no caller.
.export ai_action
.proc ai_action
        lda cb_ai, x
        cmp #BT_AI_PASSIVE
        beq guard
        lda #BT_CMD_ATTACK
        sta act_kind
        rts
guard:
        lda #BT_CMD_DEFEND
        sta act_kind
        rts
.endproc

; ===========================================================================
; **`ai_target` IS GONE, AND THAT IS A SECOND COPY REMOVED RATHER THAN A
; CAPABILITY LOST.** It counted the living party, drew over the count and
; walked to the ordinal -- which is exactly what `ai_eligible_count` and
; `ai_nth_eligible` do in `combat_abil.s`, except that those take their range
; from the ACTOR's side and so serve a confused party member as well as an
; enemy. Keeping both would have been the fifth same-shape defect in this
; project, and the copy deciding an enemy's target would have been the one
; nothing compared against the other. `ai_choose` publishes the target now;
; the bounded ATTACK-or-DEFEND fallback is still `ai_action`, unchanged, which
; `ai_fallback` calls when no behaviour rule is executable.
; ===========================================================================
