; -----------------------------------------------------------------------------
; combat_resolve.s -- M2-F.3 CORE ACTION RESOLUTION.
;
; **A PRODUCTION MODULE SINCE 023-D.** It is in `WORLD_OWN` and the ordinary
; `make world` links it; every `.ifdef ::RESOLVER_FEASIBILITY` gate in
; battle_entry.s, combat_sched.s and battle.s is gone, and the resolver is
; available in the default engine configuration rather than only through a
; fixture flag. **The accepted R4 artifact `7294e369...` is therefore NO LONGER
; reproduced by this build, and must not be:** 023-D §8 preserves it as the
; historical reference and the candidate receives its own hash. The one
; remaining conditional is the test-only cost injection in `commit`, under
; `RESOLVER_TEST_HOOKS`.
;
; What the pre-adoption header said, and which no longer applies -- that this
; is not a production module and that `make world` must continue to produce the
; accepted R4 artifact byte for byte -- was the only
; acceptable evidence that the guards hold.
;
; Bank 5, reached through the existing `cb_entry` trampoline: no new far call,
; no nesting, one scene call per logical iteration.
;
; OWNERSHIP. This module writes `cb_hp_*`, `cb_flags` (ALIVE and DEFEND),
; every `act_*` field and `rng_calls`. It NEVER writes `cb_turn`'s cursor,
; `cb_order` or `anm_subject` -- those are the scheduler's and the
; presentation's, and keeping them out is what makes the ownership split
; testable.
;
; SCRATCH. `tmp6` and `tmp7` only. `tmp0`-`tmp3` are destroyed by every
; `xorshift32_c` call, including every REJECTED draw, and `tmp4`/`tmp5` are
; `party_put`'s value pair. Anything that must cross a suspension lives in
; `act_dmg_lo/hi`, which is free until the damage pipeline writes it.
; -----------------------------------------------------------------------------

        .include "world.inc"
; 025-C: the GENERATED ability enumerations -- `AK_*`, `CK_*`, `TM_*` and
; `SS_*` come from the asset compiler's own tuples, so the index it writes
; and the constant compared here cannot drift.
        .include "world_battle.inc"

        .import cb_entry, complete_turn, schedulable, both_sides_live
        .import participates
        .import bt_form_edef, bt_edef_xp, bt_form_noflee
        ;: F7-UI-001 reads the ability's own cost kind as the refusal
        ;: reason. The table is bank 6's, read through window B, which
        ;: is mapped for the whole battle.
        .import bt_abil_ckind
        .import bt_msg_victory, bt_msg_defeat
        .import bt_msg_escaped, bt_msg_no_escape
        .import party_put
; 025-C/D: the ability pipeline, in this same bank.
        .import abil_current, abil_affordable, abil_pay, abil_magnitude
        .import abil_revive, abil_cleanse, status_apply, status_silenced_p
        .import abil_scale
        .import status_blind_penalty, tseq_build
        .import bt_abil_kind, bt_abil_acc
        .import bt_bit, bt_msg_reso
        .import range_reject, xorshift32_c
        .import bt_party_back, bt_edef_hp_lo, bt_edef_hp_hi
        .import wtext_cursor, wtext_write, wtext_clear, wtext_decr
        .import reso_evaluate, reso_mark, reso_ko_clear

        .segment "BANK05"

; ===========================================================================
; cb_resolve -- THE RESOLUTION DISPATCH.
;
; **NAMED LABELS, ONE PER ARM.** CLAUDE.md's engineering convention for
; scheduler and dispatch work, and the reason is not style: an anonymous `:+`
; resolves to the next `:` ANYWHERE LATER IN THE FILE, so a chain with one
; more `bne :+` than `:` labels assembles cleanly and branches into another
; routine. The M2-F.2 prototype lost 40 invocations to exactly that.
; ===========================================================================
        .export cb_resolve
.proc cb_resolve
        lda act_stage
        cmp #ACT_STAGE_REQ
        beq to_validate
        cmp #ACT_STAGE_ENTRY
        beq to_entry
        cmp #ACT_STAGE_ACC
        beq to_acc
        cmp #ACT_STAGE_CRIT
        beq to_crit
        cmp #ACT_STAGE_APPLY
        beq to_apply
        cmp #ACT_STAGE_PLAY
        beq to_retire
        rts                     ; READY: awaiting playback. IDLE: unreachable,
                                ; the dispatcher filters it.
to_validate:
        jmp do_validate
to_entry:
        jmp do_entry
to_acc:
        jmp do_acc
to_crit:
        jmp do_crit
to_apply:
        jmp do_apply
to_retire:
        ; **RETRY A REFUSED OUTCOME BEFORE ATTEMPTING RETIREMENT.** PLAY lasts
        ; the whole animation, so there are tens of frames in which the queue
        ; is no longer contended; one of them publishes the message. Without
        ; this, a single contended frame suppressed the outcome for good.
        ; **EMIT ONLY ONCE THE ANIMATION HAS ENDED, 023-D.1 P01.** Bank 4
        ; leaves BT_PHASE_ANIM at the animation's real boundary and re-arms
        ; `bt_timer` for the reading hold, so "not ANIM" is exactly "the
        ; movement has finished". Emitting while it is still ANIM is what put
        ; the result over a moving figure.
        ;
        ; This arm serves BOTH the deferred first publication and the refusal
        ; retry, because they want the same thing: try again next frame until
        ; it lands. The reading hold gives it tens of frames to do so.
        lda act_flags
        and #AF_MSG_PENDING
        beq second_half
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq no_retry            ; still moving: not yet
        jsr cb_outcome_msg
        jmp no_retry
second_half:
        ; ---- 023-D.1a: `DEFEATED` REPLACES THE FIGURE AT THE MIDPOINT ----
        ; Only when the target is actually dead, and only on the single frame
        ; `bt_timer` equals the midpoint -- it decrements once per frame, so
        ; that is exactly one emission and needs no "already done" flag.
        lda bt_timer
        cmp #(::BT_READ_FRAMES / 2)
        bne no_retry
        ldx act_target
        cpx #CB_MAX
        bcs no_retry
        lda cb_flags, x
        and #CB_F_ALIVE
        bne no_retry            ; survived: the damage stands for the hold
        jsr cb_outcome_msg
no_retry:
        jmp do_retire
.endproc


; ===========================================================================
; do_validate -- ARC-015-R: COMPLETE ELIGIBILITY BEFORE ANY ARRAY ACCESS.
;
; The order is deliberate. The INDEX is bounded first, because every later
; test indexes `cb_flags` and an unbounded index reads whatever follows the
; array -- the adjacent-field hazard M2-C's `pty_resolve` exists for. Then
; ownership, then the inherited `schedulable` contract, then the target.
;
; **`schedulable` IS THE INHERITED PREDICATE AND USING IT IS THE POINT.** It
; covers LIVE, ALIVE, FLED, ACTED and REVIVED (combat_sched.s:446), so the
; resolver and the scheduler cannot come to disagree about who may act. A
; private copy of those five tests is the second-copy defect this project has
; found five times.
; ===========================================================================
.proc do_validate
        ; ---- the actor index, before anything indexes an array ----
        lda act_actor
        cmp #CB_MAX
        ; **THE FIRST BRANCH TO `reject` IS AT THE 6502's LIMIT.** 023-D.1's
        ; deferred-publication arm added bytes between here and the label and
        ; ca65 reported `Range error (130 not in [-128..127])` -- the same
        ; hazard CLAUDE.md records at `init_party`'s closing `bpl`, which sits
        ; at exactly -128. A conditional branch reaches 127 bytes; `jmp` has no
        ; limit, so the test is inverted and the jump taken instead. Only this
        ; branch needed it: the others are closer to the label.
        bcc idx_ok              ; covers CB_EMPTY ($FF) and 8..$FE at once
        jmp reject
        ; **A NEAR TRAMPOLINE, BECAUSE 025-C's ABILITY ARM PUSHED `reject`
        ; OUT OF REACH OF EVERY EARLY BRANCH.** The comment above records the
        ; FIRST time this happened, when one branch needed inverting; the
        ; ability path added enough between here and the label that five of
        ; them went out of range at once. Inverting five tests would have cost
        ; five `jmp`s and made each arm read backwards; one trampoline costs
        ; three bytes and leaves every test reading the way it is meant to.
        ; **It sits AFTER an unconditional `jmp`, so nothing falls into it.**
rej:    jmp reject
idx_ok:
        tax

        ; ---- actual scheduler ownership ----
        lda cb_turn
        and #CB_STAGE_MASK
        cmp #CB_STAGE_ACTIVE
        bne rej

        ; ---- the complete inherited eligibility contract ----
        jsr schedulable         ; X = slot; C set iff eligible
        bcc rej

        ; ---- the action kind decides what happens next ----
        lda act_kind
        cmp #BT_CMD_ATTACK
        beq k_attack
        cmp #BT_CMD_DEFEND
        beq k_defend
        cmp #BT_CMD_FLEE
        beq k_flee              ; 027-B: FLEE resolves now
        cmp #BT_CMD_COUNT
        bcs rej                 ; an UNKNOWN kind is rejected outright
        jmp k_inert             ; MAGIC/SKILL execute; ITEM is inert

        ; ---------------------------------------------------------------
        ; **027-B: FLEE IS A RESOLVED ACTION, AND THAT IS WHAT MAKES A FAILED
        ; ESCAPE COST A TURN.** It was a message and an animation; handling it
        ; in bank 4 would have meant inventing a turn-consumption path beside
        ; the one `commit` and `do_retire` already run. Committing it here
        ; gives the failure case the whole existing lifecycle for free -- the
        ; turn is consumed, the round advances, and the enemies act.
        ;
        ; A SUCCESS writes `cb_outcome` directly rather than going through
        ; `cb_terminal`, because escape is not a liveness condition: both sides
        ; are still standing, which is the entire point of fleeing.
k_flee:
        ; **`commit` RETURNS NO SUCCESS CARRY AND TESTING ONE SENT EVERY
        ; ESCAPE TO `reject`.** It ends on `and #<~AF_PER_ENTRY`, so the carry
        ; it leaves is whatever that AND produced -- meaningless to a caller.
        ; `k_defend` does not test it either, and the first draft of this arm
        ; did: the symptom was `NO TARGET` on the message line with ZERO RNG
        ; draws, which reads as a targeting defect rather than as a carry that
        ; was never defined. Same class as `bt_cmd_block`'s shared exit.
        jsr commit
        jsr cb_escape
        bcc flee_done           ; refused: the turn is spent, combat continues
        lda #CB_OUT_ESCAPE
        jsr cb_conclude
flee_done:
        lda #ACT_STAGE_READY
        sta act_stage
        jsr clear_msg_line
        lda act_flags
        ora #AF_MSG_PENDING     ; the outcome announces itself after playback
        sta act_flags
        rts

        ; ---------------------------------------------------------------
k_attack:
        ; the target index, bounded before cb_flags is read
        lda act_target
        cmp #CB_MAX
        bcs rej
        tay

        ; opposing sides, and present-and-alive
        lda cb_flags, y
        and #CB_F_LIVE
        beq rej
        lda cb_flags, y
        and #CB_F_ALIVE
        beq rej
        lda cb_flags, y
        and #CB_F_ENEMY
        sta tmp6
        lda cb_flags, x
        and #CB_F_ENEMY
        cmp tmp6
        beq rej                 ; SAME SIDE -- refused

        jsr commit
        ; build the one-entry sequence
        lda act_target
        sta act_tseq
        lda #1
        sta act_hits
        lda #0
        sta act_hit_idx
        lda #ACT_STAGE_ENTRY
        sta act_stage
        rts

        ; ---------------------------------------------------------------
k_defend:
        ; **ACTIVATION IS BANK 5's, EXCLUSIVELY.** The addendum forbids the
        ; presentation writing any cb_* field, so the DEFEND bit is set here
        ; and not in `bt_command_chosen`.
        jsr commit
        lda cb_flags, x
        ora #CB_F_DEFEND
        sta cb_flags, x
        lda #ACT_STAGE_READY
        sta act_stage
        ; ---- 023-D.1 P01a: THE LINE GOES BLANK AT SELECTION ----
        ; The preceding `CHOOSE A TARGET` used to sit there through the whole
        ; animation, which reads as an instruction over a swing. Clearing here
        ; -- at readiness, before the request is handed to the retry arm --
        ; costs three bytes and leaves the line empty until the outcome
        ; replaces it. It is cleared from BANK 5 rather than bank 4 because
        ; `wtext` is in the fixed bank and reachable from either, bank 4 has 43
        ; bytes left and bank 63 is frozen at 83/83.
        jsr clear_msg_line
        ; ---- 023-D.1 P01: REQUEST, DO NOT EMIT ----
        ; The outcome used to be published HERE, at readiness, which is a few
        ; frames into the animation -- so the result appeared over a figure
        ; still moving and the assignment asks for it after the movement ends.
        ; Setting AF_MSG_PENDING hands it to the retry arm, which fires once
        ; the animation has released `bt_phase`. The same bit already existed
        ; for refusal retry, so this costs nothing new: a pending message and
        ; a refused one want exactly the same treatment.
        lda act_flags
        ora #AF_MSG_PENDING
        sta act_flags
        rts

        ; ---------------------------------------------------------------
k_inert:
        ; ---- 025-C: MAGIC AND SKILL EXECUTE NOW; ITEM AND FLEE DO NOT ----
        ; **THE THREE REFUSALS ARE CHECKED BEFORE COMMITMENT AND IN THIS
        ; ORDER.** Silence first, because a silenced caster has not spent
        ; anything and must not; affordability second, re-validated AT
        ; commitment because §6 forbids caching a selection-time answer -- the
        ; pool can change between the two; and a legal target last, because
        ; `tseq_build` is the only thing that can say there is none.
        ;
        ; **A REFUSAL IS PRE-COMMIT AND COSTS NOTHING**: no deduction, no
        ; draw, no turn consumed. An action with no legal target is the one
        ; case that is POST-commit -- the cost is paid and the turn consumed,
        ; which is the ratified no-refund policy, so it goes to READY rather
        ; than to `reject`.
        ;
        ; X is the actor throughout: `do_validate` set it with `tax` and none
        ; of these calls clobbers it. Y is reloaded before `tseq_build`
        ; because `abil_pay` clobbers it.
        jsr abil_current
        bcc inert
        jsr status_silenced_p
        bcs refuse_silent
        jsr abil_affordable
        bcc refuse_cost
        jsr commit
        ldy act_ability
        ldx act_actor
        jsr tseq_build
        bcc ready               ; committed, but nothing legal to aim at
        lda #0
        sta act_hit_idx
        lda #ACT_STAGE_ENTRY
        sta act_stage
        rts
refuse_cost:
        ; **THE ABILITY'S OWN COST KIND IS THE REASON.** `abil_affordable`
        ; branches on this very byte to decide the refusal, so reading it
        ; again here needs no return value, no flag and no new state -- and
        ; it covers MP, HP and limited charges together, which is what stops
        ; this defect being rediscovered separately for each of them.
        ldy act_ability
        lda bt_abil_ckind, y
        jmp reject
refuse_silent:
        lda #CK_FREE            ; index 0: the caster is silenced
        jmp reject
inert:
        ; ITEM and FLEE keep their AUTHORIZED demonstration behaviour: a turn
        ; is consumed and a message is shown, and NO gameplay state and NO
        ; combat RNG are touched. Collapsing them onto the attack path is what
        ; NC-27 breaks.
        jsr commit
ready:
        lda #ACT_STAGE_READY
        sta act_stage
        rts

        ; ---------------------------------------------------------------
reject:
        ; **PRE-COMMIT: NOTHING HAS BEEN WRITTEN.** No cost, no RNG, no
        ; gameplay effect and no turn consumed -- `commit` has not run.
        ; F01: say so on the message line. Without this the inherited
        ; `ATTACK: NO DMG` stayed up and read as a resolved outcome.
        jsr cb_reject_msg
        lda #ACT_STAGE_IDLE
        sta act_stage
        rts
.endproc


; ---------------------------------------------------------------------------
; commit -- the one-way latches and the cost, in ONE code path.
;
; `act_cost_paid` is set in the SAME path as the deduction and is tested
; first, which is the addendum §1.4 contract. Every authorized M2-F.3 action
; is zero-cost, so the deduction is a no-op today; the latch and the
; affordability path exist and are qualified by injection.
;
; X is preserved.
; ---------------------------------------------------------------------------
.proc commit
        lda act_cost_paid
        bne already
        ; ---- 025-C CT02: AN ABILITY PAYS ITS AUTHORED COST, ONCE ----
        ; `abil_pay` sets `act_cost_paid` itself and is a no-op on a second
        ; call, so the latch stays in ONE code path with the deduction -- the
        ; addendum §1.4 contract, unchanged. A multi-hit or group action
        ; therefore pays once however many combatants it reaches. X is the
        ; payer and `abil_pay` preserves it.
        jsr abil_current
        bcc no_ability
        jsr abil_pay
        jmp already
no_ability:
        .ifdef ::RESOLVER_TEST_HOOKS
        ; **A TEST-ONLY COST INJECTION, AND IT IS WHY NC-A12 CAN SAY ANYTHING
        ; AT ALL.** Every authorized action is zero-cost, so a control that
        ; drops the `act_cost_paid` test changes no HP and reports NOT PROVEN
        ; while the latch is in fact load-bearing. The cost is read from
        ; `cmb_prod+3`, which the overlay ledger records as spare, which
        ; nothing in the engine writes, and which `cb_initialize` establishes
        ; at zero with the rest of the 235-byte model -- so a probe can
        ; establish a non-zero cost at ZERO new RAM and with no new symbol.
        ;
        ; **THE FLAG IS NO LONGER `RESOLVER_FEASIBILITY`, BECAUSE THAT NAME
        ; NOW MEANS NOTHING.** 023-D adopted the resolver into the ordinary
        ; build and removed every other gate; this one affordance stays
        ; test-only, so its flag says so. **The production build takes the
        ; `.else` arm and charges zero**, which is the ratified cost of every
        ; authorized action. The `::` qualifier is mandatory: a bare `.ifdef`
        ; inside a `.proc` silently never fires (CLAUDE.md).
        lda cmb_prod+3
        .else
        lda #0
        .endif
        sta tmp7                ; zero for every authorized action
        jsr pay_cost
        lda #1
        sta act_cost_paid
already:
        ; F5-PRES-001: the struck set belongs to ONE action. Cleared here
        ; because `commit` runs once per action and `do_entry` does not.
        ;
        ; **THE HIDDEN SET GOES WITH IT, AND OMITTING THAT WAS A REGRESSION.**
        ; `q_which` records which struck enemies are already blanked. Left
        ; standing from the previous action, a second strike on the same enemy
        ; computed `bt_ehit EOR q_which AND bt_ehit` = 0 -- "every struck
        ; enemy is already hidden" -- so nothing was blanked at all. Measured:
        ; `test_the_struck_enemy_disappears_and_returns` reported states
        ; ['C'], the artwork never leaving the screen, on the SINGLE-target
        ; path that this correction was not supposed to touch.
        lda #0
        sta bt_ehit
        sta q_which
        ; VP14: and the mark this action will consume, if any. Clearing it
        ; HERE is what stops one action inheriting the previous action's
        ; sigil -- the same reason `bt_ehit` is cleared on this line.
        sta act_mark_roll
        lda #1
        sta act_committed
        lda act_flags
        and #<~AF_PER_ENTRY
        sta act_flags
        rts
.endproc


; ---------------------------------------------------------------------------
; pay_cost -- HP floor 1, MP floor 0. X = payer.
;
; Both costs are zero for every authorized action, so this returns having
; written nothing. The STRUCTURE is here because E08 requires the contract to
; exist and be qualified, and because adding it later would mean adding it
; after `act_cost_paid` already guards nothing.
; ---------------------------------------------------------------------------
.proc pay_cost
        lda tmp7                ; the HP cost, passed by the caller
        beq no_hp
        ; HP COST MAY NOT REDUCE THE PAYER BELOW 1 -- affordability was
        ; established before commitment, so this only performs the deduction.
        sta tmp6
        lda cb_hp_lo, x
        sec
        sbc tmp6
        sta cb_hp_lo, x
        bcs no_hp
        dec cb_hp_hi, x
no_hp:
        ; MP is party-only and enemies pay none; no cb_mp field exists and
        ; none may be added. With every authorized cost at zero there is
        ; nothing to deduct, and a non-zero MP cost is an injected fixture.
        rts
.endproc


; ===========================================================================
; do_entry -- open one entry of act_tseq.
;
; The five per-entry `act_flags` bits and both per-entry guards are cleared
; HERE, at the top of each entry, not at the top of the action -- addendum
; §1.3, and bit 3 is the dangerous one: a stale `reaction` bit would scale a
; later entry and re-run its secondary effects.
; ===========================================================================
.proc do_entry
        lda act_flags
        and #<~AF_PER_ENTRY
        sta act_flags
        lda #0
        sta act_entry_done
        sta act_sec_done

        ; POST-COMMIT target re-validation. A target killed by an earlier
        ; entry is FULLY NEGATED: the cost is already paid and the turn is
        ; already consumed, which is the ratified no-refund policy.
        ldx act_hit_idx
        lda act_tseq, x
        cmp #CB_MAX
        bcs negate
        tax
        lda cb_flags, x
        and #CB_F_LIVE
        beq negate              ; an ABSENT slot holds nobody, revival or not
        lda cb_flags, x
        and #CB_F_ALIVE
        bne alive
        ; ---- 025-C FA06: A REVIVAL'S TARGET IS LEGALLY NOT ALIVE ----
        ; **THIS GATE MADE REVIVAL UNREACHABLE AND NOTHING ELSE REVEALED IT.**
        ; The addendum §1.6 names exactly one eligibility exception: a revival
        ; targets a combatant ordinary eligibility refuses. Every other check
        ; in the pipeline already admitted it -- `tseq_build`'s KO_ALLY mode,
        ; `abil_revive`'s own present-and-not-alive test -- and this
        ; POST-COMMIT re-validation negated the entry before `do_apply` could
        ; dispatch, so the cost was paid, the turn consumed and the ally left
        ; dead. Measured: `cb_flags` ALIVE still clear after a WAKEN that
        ; committed and retired.
        ;
        ; It is tested here rather than in `abil_revive` because the NEGATION
        ; is what had to be prevented: `AF_NEGATED` zeroes the magnitude and
        ; `do_apply` returns before any arm runs.
        jsr abil_current
        bcc negate
        lda bt_abil_kind, y
        cmp #AK_REVIVE
        bne negate
alive:

        lda #ACT_STAGE_ACC
        sta act_stage
        rts
negate:
        lda act_flags
        ora #AF_NEGATED
        sta act_flags
        lda #0
        sta act_dmg_lo
        sta act_dmg_hi
        lda #ACT_STAGE_APPLY
        sta act_stage
        rts
.endproc


; ===========================================================================
; do_acc -- the accuracy sample. ONE bounded sampling operation, then return.
;
; **THE AGGREGATE FOUR-RAW-DRAW LIMIT IS PER INVOCATION**, so this routine
; performs at most one `range_reject` call and then returns whatever the
; outcome: a completed sample advances the stage and lets the NEXT invocation
; carry a fresh budget, and a suspended one leaves the stage alone.
; ===========================================================================
.proc do_acc
        ; **X MUST BE RELOADED. IT DOES NOT SURVIVE BETWEEN INVOCATIONS.**
        ; `do_validate` sets X with `tax` and returns; every later stage runs
        ; in a LATER bank-5 invocation with X holding whatever the dispatcher
        ; and far_call left. The first version relied on it, so `acc_chance`
        ; read cb_eagi[garbage], `crit_chance` read cb_elck[garbage] and
        ; `damage` read cb_eatk[garbage].
        ;
        ; **THE END-TO-END SMOKE TEST COULD NOT SEE THIS.** A garbage ATK
        ; made raw - red negative, the floor took it to 0 and the minimum-
        ; damage rule produced 1 -- a perfectly plausible magnitude against
        ; the demonstration roster's small statistics. Only F05's injected
        ; statistics, compared against an INDEPENDENT reference, exposed it.
        ldx act_actor
        jsr acc_chance          ; -> A, clamped
        sta act_dmg_lo          ; survives a suspension; the pipeline has not
        lda #0                  ; written the magnitude yet
        sta act_dmg_hi

        lda #100
        jsr range_reject
        bcc suspend             ; C clear: budget exhausted, resume later

        ; **ACCOUNTING IS THE CALLER'S.** `range_reject` increments nothing,
        ; so a rejected draw, an exhausted budget and a suspended slice all
        ; count zero. `inc abs` preserves C, which is why it can sit inside
        ; the carry test below.
        inc rng_calls

        cmp act_dmg_lo          ; sample >= chance ?
        bcc landed
        lda act_flags
        ora #AF_MISSED
        sta act_flags
        lda #0
        sta act_dmg_lo          ; A MISS CARRIES NO MAGNITUDE
        sta act_dmg_hi
        lda #ACT_STAGE_APPLY
        sta act_stage
        rts
landed:
        lda #ACT_STAGE_CRIT
        sta act_stage
suspend:
        rts
.endproc


; ===========================================================================
; do_crit -- the critical sample, drawn ONLY because the hit landed.
; ===========================================================================
.proc do_crit
        ldx act_actor
        jsr crit_chance
        sta act_dmg_lo

        lda #100
        jsr range_reject
        bcc suspend
        inc rng_calls

        cmp act_dmg_lo          ; sample < chance ?
        bcs ordinary
        lda act_flags
        ora #AF_CRITICAL
        sta act_flags
ordinary:
        jsr damage              ; -> act_dmg_lo/hi
        lda #ACT_STAGE_APPLY
        sta act_stage
suspend:
        rts
.endproc


; ===========================================================================
; do_apply -- **THE ONE HP-WRITING PATH, AND A MISS CANNOT ENTER IT.**
; ===========================================================================
.proc do_apply
        lda act_flags
        and #AF_MISSED | AF_NEGATED
        bne finish              ; missed or negated: NO HP WRITE AT ALL
        lda act_entry_done
        bne finish              ; already applied: a replayed presentation is
                                ; idempotent for the entry in flight

        ldx act_hit_idx
        lda act_tseq, x
        tax                     ; X = this entry's target, for every arm

        ; ---- 025-C: WHICH EFFECT, FROM THE ABILITY'S KIND ----
        ; **`apply_hp` IS STILL THE ONE DAMAGE PATH.** The three restorative
        ; kinds do not route through it and it does not know about them: a
        ; heal that reached `apply_hp` would subtract, and a cleanse has no
        ; magnitude to subtract at all. Each arm is the routine that owns its
        ; effect, and every one of them is reached only from here.
        jsr abil_current
        bcc hp_path
        lda bt_abil_kind, y
        cmp #AK_HEAL
        beq heal
        cmp #AK_REVIVE
        beq revive
        cmp #AK_CLEANSE
        beq cleanse
hp_path:
        ; ---- 026-B: THE RESONANCE EVALUATION, BEFORE THE HP MUTATION ----
        ; 026 §9's ordering: claim the first qualifying evaluation, qualify and
        ; commit a reaction, apply the reaction magnitude -- and only then the
        ; primary HP mutation. The reaction SCALES `act_dmg_lo/hi`, so it has to
        ; run before `apply_hp` reads it; there is no later point at which a
        ; bonus could still reach the write. X is this entry's target.
        ;
        ; A miss or a full negation cannot reach here at all -- `do_apply`
        ; returned at `finish` -- which is R07 made structural.
        jsr reso_evaluate
        jsr apply_hp
        ; ---- F5-PRES-001, OPTION A: RECORD THE STRUCK ENEMY, PER ENTRY ----
        ; **THE SET HAS TO BE BUILT WHERE THE ENTRY LANDS, AND NOWHERE ELSE
        ; KNOWS.** `bt_hurt_tick` arms the reaction from `bt_anim_tick`'s
        ; non-ANIM arm -- during the reading hold, after every entry has
        ; resolved -- and `AF_PER_ENTRY` is cleared at the top of each entry,
        ; so by then only the LAST entry's missed/negated flags survive.
        ; Presentation can read all of `act_tseq` but cannot tell which of
        ; those entries actually landed, which is exactly what "every enemy
        ; that receives damage" needs. Measured before this: an all-foes
        ; ability damaged 4 enemies and 1 reacted.
        ;
        ; **THIS IS RESOLUTION WRITING A PRESENTATION BYTE, AND IT IS THE
        ; APPROVED EXCEPTION** -- Option A, authorised explicitly. The
        ; addendum §1.9's split otherwise runs the other way; `bt_ehit` is
        ; battle-scene BSS rather than a `cb_*` field, so nothing in the
        ; combat model is written from here.
        ;
        ; It sits on the DAMAGE arm alone. A heal, a revival and a cleanse
        ; must not produce a damage-receiving animation -- §5.3 -- and the
        ; cheapest guarantee is that their arms do not contain this.
        txa
        sec
        sbc #CB_ENEMY_BASE
        bcc secondary               ; a party member: its POSE is the reaction
        cmp #CB_ENEMY_MAX
        bcs secondary               ; not an enemy slot at all
        ; **THE THIRD COPY OF `1 << n` IS GONE TOO** -- see `reso_claim`.
        tay
        lda bt_bit, y
        ora bt_ehit
        sta bt_ehit
        jmp secondary
heal:
        jsr cb_heal_hp          ; saturates at maximum; never revives
        jmp secondary
revive:
        ldy act_ability
        jsr abil_revive
        jmp secondary
cleanse:
        ldy act_ability
        jsr abil_cleanse
secondary:
        ; ---- 025-D: THE STATUS RIDER, ONCE PER ENTRY ----
        ; **IT IS HERE AND NOT EARLIER, SO A MISS CANNOT APPLY A STATUS.**
        ; `do_apply` returns at `finish` for a missed or negated entry before
        ; reaching any of this, which is ST09: an ability's status lands only
        ; where its hit landed. `status_apply` returns immediately for an
        ; ability carrying none, so the call is unconditional.
        jsr abil_current
        bcc applied
        jsr status_apply        ; X = the target, Y = the ability
        ; ---- 026-B: MARK APPLICATION, AFTER THE STATUS RIDER ----
        ; 026 §9 again: "status -> mark application (only if eligible and no
        ; reaction)". `reso_mark` reads its own eligibility out of the pending
        ; bit `reso_evaluate` raised, so the "no reaction" half needs no test
        ; here -- the reaction arm simply does not raise it.
        ;
        ; **X IS THE TARGET, AND THAT IS `status_apply`'s GUARANTEE RATHER
        ; THAN AN OBSERVATION ABOUT THIS LINE.** It held for an ability with no
        ; status and for a CERTAIN one, and was false on the two post-roll
        ; refusal exits -- `range_reject` leaves X at 0 and the reload sat at
        ; `have_dur`, which a refused roll never reaches. So a probabilistic
        ; status that MISSED sent this call to combatant 0, and the real
        ; target's mark was never rolled for. `status_apply` now reloads X
        ; immediately after the draw; `EmulatedRngClobberCorrections` holds it.
        jsr reso_mark
applied:
        lda #1
        sta act_entry_done
        lda act_flags
        ora #AF_APPLIED
        sta act_flags
finish:
        inc act_hit_idx
        lda act_hit_idx
        cmp act_hits
        bcc more
        lda #ACT_STAGE_READY
        sta act_stage
        ; ---- 023-D.1 P01a: THE LINE GOES BLANK AT SELECTION ----
        ; The preceding `CHOOSE A TARGET` used to sit there through the whole
        ; animation, which reads as an instruction over a swing. Clearing here
        ; -- at readiness, before the request is handed to the retry arm --
        ; costs three bytes and leaves the line empty until the outcome
        ; replaces it. It is cleared from BANK 5 rather than bank 4 because
        ; `wtext` is in the fixed bank and reachable from either, bank 4 has 43
        ; bytes left and bank 63 is frozen at 83/83.
        jsr clear_msg_line
        ; ---- 023-D.1 P01: REQUEST, DO NOT EMIT ----
        ; The outcome used to be published HERE, at readiness, which is a few
        ; frames into the animation -- so the result appeared over a figure
        ; still moving and the assignment asks for it after the movement ends.
        ; Setting AF_MSG_PENDING hands it to the retry arm, which fires once
        ; the animation has released `bt_phase`. The same bit already existed
        ; for refusal retry, so this costs nothing new: a pending message and
        ; a refused one want exactly the same treatment.
        lda act_flags
        ora #AF_MSG_PENDING
        sta act_flags
        rts
        ; F01's requirement is unchanged: the outcome is published ONCE, by
        ; the resolver, not in the presentation and not per entry. What moved
        ; is WHEN, not who.
more:
        lda #ACT_STAGE_ENTRY
        sta act_stage
        rts
.endproc


; ---------------------------------------------------------------------------
; apply_hp -- saturating 16-bit subtract, then the KO in the SAME path.
;
; X = target slot. The ALIVE bit is cleared in the same code path as the write
; that reached zero, so no second pass can observe HP 0 with ALIVE still set.
; ---------------------------------------------------------------------------
.proc apply_hp
        lda cb_hp_lo, x
        sec
        sbc act_dmg_lo
        sta tmp6
        lda cb_hp_hi, x
        sbc act_dmg_hi
        sta tmp7
        bcs store               ; no borrow out: the result is >= 0
        lda #0                  ; SATURATE AT ZERO, never wrap
        sta tmp6
        sta tmp7
store:
        lda tmp6
        sta cb_hp_lo, x
        lda tmp7
        sta cb_hp_hi, x
        ora cb_hp_lo, x
        bne alive
        lda cb_flags, x
        and #<~CB_F_ALIVE
        sta cb_flags, x
        ; ---- 026-B R19: A KNOCKED-OUT COMBATANT CARRIES NO MARK ----
        ; In the SAME code path as the write that reached zero, which is the
        ; discipline the ALIVE bit above already follows: no second pass can
        ; observe HP 0 with a mark still standing. It also clears the pending
        ; bit, so a target killed by the very entry that claimed the
        ; evaluation acquires no mark -- see `combat_reso.s`'s header.
        jsr reso_ko_clear
alive:
        rts
.endproc


; ===========================================================================
; do_retire -- ARC-016-R: THE COMPLETE ACCEPTANCE PREDICATE.
;
; Eight conditions, every one before any latch is cleared. The two the first
; design lacked are the ANIMATION TIMER and the SELECT RELEASE: a matching
; witness and a non-ANIM phase together are NOT legitimate completion,
; because the SELECT release is what bank 4 publishes when playback actually
; ends. Without it the scheduler never asked for the turn to be consumed.
; ===========================================================================
.proc do_retire
        ; 1. the correct resolved action stage -- the dispatcher guarantees it
        ; 2. authoritative commitment
        lda act_committed
        beq refuse
        ; 3. a valid current actor index
        lda act_actor
        cmp #CB_MAX
        bcs refuse
        tax
        ; 4. action ownership: the witness matches the acting combatant
        cpx anm_subject
        bne refuse
        ; 5. legitimately completed playback -- not still animating
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq refuse
        ; 6. the animation timer has run out
        lda bt_timer
        bne refuse
        ; 7. THE REQUIRED SELECT RELEASE
        lda cb_turn
        and #CB_STAGE_MASK
        cmp #CB_STAGE_SELECT
        bne refuse
        ; 8. the actor's turn is unconsumed
        lda cb_flags, x
        and #CB_F_ACTED
        bne refuse

        ; ---- accepted: consume the turn, THEN retire ----
        jsr complete_turn
        lda #0
        sta act_committed
        sta act_cost_paid
        sta act_entry_done
        sta act_res_done
        sta act_sec_done
        sta act_hit_idx
        sta act_flags
        ; ---- F5-PRES-001: THE STRUCK SET DIES WITH THE ACTION ----
        ; **`commit` AND THE REACTION'S EXPIRY ARE NOT ENOUGH, AND LEAVING IT
        ; AT THAT LET THE SET OUTLIVE ITS ACTION.** The expiry only runs if a
        ; reaction ARMED, and `commit` is the NEXT action -- so an action that
        ; applied damage without arming one left the mask standing for every
        ; frame in between. Measured: `bt_ehit` read 01 for 30 consecutive
        ; frames with `anm_kind` 0 and `anm_timer` 0, and the oracle that
        ; watches for a struck enemy broke on that stale value and then
        ; watched a quiet battle.
        ;
        ; Retirement is the one event that ends every action, armed or not.
        ; It cannot clear the set too early the way the animation completion
        ; did: `bt_hurt_tick` arms during PLAY, which precedes this.
        sta bt_ehit
        ; **`act_ability` IS A PER-ACTION LATCH SINCE 025-C AND MUST CLEAR
        ; WITH THE REST.** `world-combat` requires every per-action latch
        ; clear on a settled scene and read 7 -- the last ability cast,
        ; surviving into a quiescent battle. It is harmless, because
        ; `abil_current` tests the COMMAND KIND first and an ATTACK never
        ; consults the index, but "harmless" is what a stale value always is
        ; until something reads it: `bt_ehit`, `bt_mark` and `anm_shake` each
        ; cost a defect to learn that. One byte, cleared where every other
        ; latch is.
        sta act_ability
        ; **AND `act_kind`, WHICH WAS NEVER CLEARED AND READ ZERO BY LUCK.**
        ; `world-combat` has required every per-action latch clear on a settled
        ; scene since 023-D, and `act_kind` passed because an ATTACK's kind IS
        ; zero -- the only enemy commands were ATTACK and LUNGE. 026-D gave the
        ; aggressive list two MAGIC abilities and the check failed at once,
        ; reading `act_kind` = 1 on two settled scenes. It is not cosmetic:
        ; `abil_current` tests the KIND and the ability index, and
        ; `act_ability` is cleared to ZERO, which is in range -- so a stale
        ; MAGIC reports "ability 0 is in flight" on a scene with no action.
        sta act_kind
        sta act_stage           ; ACT_STAGE_IDLE
        ; **AND THE REACTION SOURCE, TO ITS SENTINEL AND NOT TO ZERO.** Zero
        ; is combatant 0, which is the hazard `bt_mark`, `bt_ehit`,
        ; `mark_draw` and `anm_shake` each cost a defect to learn. Cleared
        ; HERE rather than at commitment because the reading hold publishes
        ; the announcement before retirement, and clearing earlier would
        ; delete the thing being announced.
        lda #CB_EMPTY
        sta act_react_src
        ; ---- 027-B: AND ONLY NOW IS THE BATTLE'S OUTCOME EVALUATED ----
        ; Every latch is clear, `act_sec_done` among them, so the action and
        ; all of its secondary effects are complete. This is the one event
        ; that ends every action, which is what makes the evaluation exactly
        ; once per action rather than once per entry.
        jmp cb_terminal
refuse:
        ; **A REJECTED COMPLETION RETAINS EVERY LATCH** and consumes no turn.
        ; Falling through here writes nothing, which is the whole contract.
        rts
.endproc


; ===========================================================================
; cb_invalidate -- ARC-017-R: gameplay AND presentation, at one boundary.
;
; **CALLED FROM `cb_recompose` AND FROM NOWHERE ELSE.** This header used to say
; "and from the exit path", and there is no such call -- `combat_sched.s:955`
; is the only call site in the source. The claim was not merely stale: LC10's
; scenario is UNREACHABLE, because the battle-exit gesture is swallowed while
; an action is in flight. Measured: pressed at `bt_phase` TARGET with the
; action committed it did nothing for 360 frames, the action completed, and the
; same gesture from MENU exited immediately. So nothing invalidates at an exit
; because nothing needs to, and the next battle's `cb_initialize` re-establishes
; all 235 bytes in any case. A future mechanic that lengthens an action, or an
; exit honoured from more phases, reopens it.
;
; The presentation half is what the first design lacked: it cleared the
; action state and left `bt_phase` ANIM with `bt_timer` running, and 23 ticks
; later the obsolete playback published a completion.
; ===========================================================================
        .export cb_invalidate
.proc cb_invalidate
        lda #0
        sta act_committed
        sta act_cost_paid
        sta act_entry_done
        sta act_res_done
        sta act_sec_done
        sta act_hit_idx
        sta act_flags
        sta act_stage
        sta bt_timer            ; the obsolete timer
        sta bt_adv              ; and the obsolete displacement
        lda #BT_PHASE_MENU      ; the obsolete animation
        sta bt_phase
        rts
.endproc


; ===========================================================================
; THE ARITHMETIC. Every division truncates TOWARD ZERO and the minimum of 1
; is applied exactly once, last -- addendum §2.4 and §2.5, both [BINDING].
; ===========================================================================

; ---------------------------------------------------------------------------
; acc_chance -- 90 + trunc(agi_a - agi_t, 4), clamped to [5, 99] AFTER all
; terms. X = attacker slot.
;
; **TRUNCATION TOWARD ZERO IS NOT AN ARITHMETIC SHIFT.** For a difference of
; -1, -2 or -3 a sign-propagating shift FLOORS to -1 where the contract
; requires 0, and those are the commonest differences in play. So the sign is
; taken first, the MAGNITUDE is shifted, and the sign is reapplied.
; ---------------------------------------------------------------------------
.proc acc_chance
        ; ---- 025-C FA02: THE BASE IS THE ABILITY'S AUTHORED ACCURACY ----
        ; `ACC_BASE` is the ORDINARY ATTACK's base and stays that; an ability
        ; brings its own, so FLURRY's 80 and MEND's 100 are the figures the
        ; agility differential moves around rather than 90 for everything. The
        ; differential, the floor and the ceiling are unchanged -- D1 through
        ; D3 are ratified and this changes only what they start from.
        lda #ACC_BASE
        sta tmp7
        jsr abil_current
        bcc base_set
        lda bt_abil_acc, y
        sta tmp7
base_set:
        lda cb_eagi, x
        sta tmp6
        ldy act_hit_idx
        lda act_tseq, y
        tay
        lda tmp6
        sec
        sbc cb_eagi, y          ; signed difference, -254 .. +254
        bcs positive

        ; negative: negate, shift the magnitude, subtract
        eor #$FF
        clc
        adc #1
        lsr a
        lsr a                   ; magnitude / 4, truncating toward zero
        sta tmp6
        lda tmp7
        sec
        sbc tmp6
        bcs clamp               ; no underflow past zero
        lda #0                  ; a borrow means the result is below zero,
        jmp clamp               ; which the floor will raise to ACC_FLOOR
positive:
        lsr a
        lsr a
        clc
        adc tmp7
        bcc clamp
        lda #255                ; saturate before the ceiling clamp
clamp:
        ; ---- 025-D ST04: BLIND, SUBTRACTED BEFORE THE FLOOR ----
        ; Before, so a blinded combatant still cannot fall below `ACC_FLOOR`:
        ; the penalty reduces the chance, it does not create an impossible
        ; action. X is still the actor -- nothing above it clobbers X -- and
        ; the chance rides the stack across the call.
        pha
        jsr status_blind_penalty
        sta tmp6
        pla
        sec
        sbc tmp6
        bcs not_negative
        lda #0                  ; the floor below raises it to ACC_FLOOR
not_negative:
        cmp #ACC_FLOOR
        bcs not_low
        lda #ACC_FLOOR
not_low:
        cmp #ACC_CEILING + 1
        bcc done
        lda #ACC_CEILING
done:
        rts
.endproc

; ---------------------------------------------------------------------------
; crit_chance -- 2 + lck/4, clamped to [0, 25]. X = attacker slot.
; ---------------------------------------------------------------------------
.proc crit_chance
        lda cb_elck, x
        lsr a
        lsr a
        clc
        adc #CRIT_BASE
        bcc no_sat
        lda #255
no_sat:
        cmp #CRIT_CAP + 1
        bcc done
        lda #CRIT_CAP
done:
        rts
.endproc

; ---------------------------------------------------------------------------
; damage -- the authoritative pipeline. X = attacker, act_tseq[idx] = target.
;
; **STEP 1 IS THE IDENTITY AND THAT IS WHY THERE IS NO MULTIPLY HERE.** The
; ratified ordinary attack power is 16/16, and
;
;       (ATK * 16) >> 4  ==  ATK      for every ATK in 0..255
;
; so `raw = cb_eatk[a]` exactly. A generalized 8x8->16 multiply is needed only
; by an ability whose power is not 16, and D10 authorizes no ability records,
; so no such ability exists in the authorized scope. 023-A.2 called the
; multiply unavoidable; that is true in general and false for the only power
; that is ratified.
;
; The consequence for width: raw <= 255 and red <= 127, so the subtraction is
; 8-bit. Only the critical multiplier can exceed a byte -- 255 * 3 / 2 = 382 --
; so the pipeline is 8-bit until step 11 and 16-bit after it.
; ---------------------------------------------------------------------------
.proc damage
        ldx act_actor           ; X does not survive between invocations
        ; ---- 025-C: AN ABILITY'S MAGNITUDE IS NOT THE MELEE PIPELINE'S ----
        ; **MAGICAL DAMAGE REJOINS AT STEP 11 AND RESTORATIVE MAGNITUDE DOES
        ; NOT REJOIN AT ALL.** Steps 7 and 8 are the ROW penalties, which §5.2
        ; forbids a magical ability inheriting, so the magical path does not
        ; contain them -- it is not a conditional around them. Steps 11 to 15
        ; -- the critical multiplier, the DEFEND halving and the minimum of
        ; one -- DO apply to magical damage, because those are properties of
        ; being damaged rather than of being struck with a weapon.
        ;
        ; A HEAL, A CLEANSE AND A REVIVAL TAKE NONE OF IT. A critical heal is
        ; not an authorized mechanic, DEFEND halving a heal would be absurd,
        ; and a minimum of one would turn a zero-magnitude cleanse into a
        ; one-point effect.
        ;
        ; A PHYSICAL skill -- LUNGE, FLURRY -- takes the melee pipeline
        ; whole, including the row penalties, because it IS a weapon attack.
        jsr abil_current
        bcc physical
        lda bt_abil_kind, y     ; Y is the ABILITY, which abil_current returns
        ; **A PHYSICAL SKILL IS A WEAPON ATTACK AND MUST TAKE THE MELEE PATH.**
        ; The first version branched only on AK_MAGICAL and treated everything
        ; else as restorative -- so LUNGE and FLURRY stored
        ; `abil_magnitude`'s result, which for a kind that is neither magical
        ; nor a heal is ZERO. Measured: `act_flags` reached AF_APPLIED with
        ; `act_dmg` 0 and the target's HP unmoved, while the 5-point HP cost
        ; WAS deducted -- an action that paid, committed, animated, reported
        ; and struck nothing.
        ;
        ; **AND THE TEST THAT WAS MEANT TO CATCH IT PASSED**: it asserted only
        ; that the skill's magnitude DIFFERED from an ordinary attack's, and
        ; zero differs from everything. It asserts the magnitude is non-zero
        ; now.
        cmp #AK_PHYSICAL
        beq physical
        pha                     ; the kind, across the magnitude computation
        ldy act_hit_idx
        lda act_tseq, y
        tay                     ; Y is THIS ENTRY's target, not act_target --
                                ; a group or multi-hit action walks a sequence
        jsr abil_magnitude      ; -> cmb_prod; cmb_a+3 keeps the target
        pla
        cmp #AK_MAGICAL
        beq magical
        ; A heal, a cleanse and a revival: the magnitude IS the result, with
        ; none of steps 11 to 15 applied. `cb_heal_hp` and `abil_revive` read
        ; it out of act_dmg_* and report back through the same pair, which is
        ; also how the outcome message learns the figure to print.
        lda cmb_prod + 0
        sta act_dmg_lo
        lda cmb_prod + 1
        sta act_dmg_hi
        rts
magical:
        lda cmb_prod + 0
        sta tmp6
        ldy cmb_a + 3           ; the target again, for steps 13 and 14
        jmp step11
physical:
        ; ---- 1, 2: raw = eatk, already <= 255 so the 9999 clamp cannot bind
        ; **A PHYSICAL SKILL SCALES THE SAME ATK BY ITS AUTHORED POWER** --
        ; FA03. An ordinary attack is power 16, which is x1.0 and needs no
        ; multiply at all, so this is the one place the two differ: LUNGE's 26
        ; is x1.625 and FLURRY's 9 is x0.5625 per hit, of three.
        lda cb_eatk, x
        sta tmp6
        jsr abil_current
        bcc raw_set
        lda cb_eatk, x
        jsr abil_scale
        lda cmb_prod + 0
        sta tmp6
raw_set:
        ; ---- 3: red = edef >> 1, truncating
        ldy act_hit_idx
        lda act_tseq, y
        tay
        lda cb_edef, y
        lsr a
        sta tmp7
        ; ---- 4, 5: signed subtract, then FLOOR AT ZERO -- not at one
        lda tmp6
        sec
        sbc tmp7
        bcs no_floor
        lda #0
no_floor:
        sta tmp6
        ; ---- 6: the group halving would go here; absent in M2-F.3
        ; ---- 7: the ATTACKER's back row halves outgoing melee
        lda cb_flags, x
        and #CB_F_ROW_BACK
        beq not_back_a
        lsr tmp6
not_back_a:
        ; ---- 8: the DEFENDER's back row halves incoming melee
        lda cb_flags, y
        and #CB_F_ROW_BACK
        beq not_back_t
        lsr tmp6
not_back_t:
        ; ---- 9: the element multiplier would go here; absent in M2-F.3
        ; ---- 10: the upper clamp; tmp6 <= 255 so it cannot bind
        ; ---- 11: the critical multiplier, x3/2, truncating. 16-BIT FROM HERE
step11:
        lda tmp6
        sta act_dmg_lo
        lda #0
        sta act_dmg_hi
        lda act_flags
        and #AF_CRITICAL
        beq no_crit
        lda act_dmg_lo          ; x2
        asl a
        sta tmp7
        lda #0
        rol a
        sta act_dmg_hi
        lda tmp7                ; + x1 == x3
        clc
        adc act_dmg_lo
        sta act_dmg_lo
        lda act_dmg_hi
        adc #0
        sta act_dmg_hi
        lsr act_dmg_hi          ; / 2, truncating
        ror act_dmg_lo
no_crit:
        ; ---- 12: the upper clamp; 382 max, so it cannot bind either
        ; ---- 13: DEFENDING halves all incoming damage
        lda cb_flags, y
        and #CB_F_DEFEND
        beq no_defend
        lsr act_dmg_hi
        ror act_dmg_lo
no_defend:
        ; ---- 14, 15: negation is the ONLY route to zero; otherwise the
        ; ---- minimum of 1, applied exactly ONCE and LAST
        lda act_flags
        and #AF_NEGATED
        bne zero
        lda act_dmg_lo
        ora act_dmg_hi
        bne done
        lda #DMG_MIN
        sta act_dmg_lo
        rts
zero:
        lda #0
        sta act_dmg_lo
        sta act_dmg_hi
done:
        rts
.endproc


; ===========================================================================
; cb_heal_hp -- the approved magnitude-driven restoration primitive.
;
; X = recipient slot, act_dmg_lo/hi = the requested magnitude.
; Returns C SET when HP changed, C CLEAR when it did not.
;
; **THE DEFICIT-FIRST CONTRACT**, which is what makes the addition
; overflow-proof: `restored = min(requested, maximum - current)` can never
; carry out of 16 bits, because the result is bounded by the maximum itself.
; Computing `current + requested` first and comparing afterwards would wrap at
; 65,535 and REDUCE HP on a large heal.
;
; IT NEVER REVIVES. The ALIVE bit is tested before anything is written, and a
; knocked-out recipient returns C clear having changed nothing.
; ===========================================================================
        .export cb_heal_hp
.proc cb_heal_hp
        lda cb_flags, x
        and #CB_F_LIVE
        beq none
        lda cb_flags, x
        and #CB_F_ALIVE
        beq none                ; **NEVER SILENTLY REVIVES**

        jsr max_hp              ; -> tmp6 (lo), tmp7 (hi)

        ; deficit = maximum - current. A malformed state where current
        ; EXCEEDS maximum would borrow, so it is detected and treated as zero
        ; deficit rather than wrapping into a huge one.
        lda tmp6
        sec
        sbc cb_hp_lo, x
        sta tmp6
        lda tmp7
        sbc cb_hp_hi, x
        sta tmp7
        bcc none                ; current > maximum: malformed, no effect

        lda tmp6
        ora tmp7
        beq none                ; already at maximum: zero effect

        ; restored = min(requested, deficit)
        lda act_dmg_hi
        cmp tmp7
        bcc use_req
        bne use_def
        lda act_dmg_lo
        cmp tmp6
        bcc use_req
use_def:
        lda tmp6                ; the deficit is smaller: saturate at maximum
        sta act_dmg_lo
        lda tmp7
        sta act_dmg_hi
use_req:
        ; new = current + restored. Bounded by the maximum, so no overflow.
        lda cb_hp_lo, x
        clc
        adc act_dmg_lo
        sta cb_hp_lo, x
        lda cb_hp_hi, x
        adc act_dmg_hi
        sta cb_hp_hi, x
        sec                     ; HP CHANGED
        rts
none:
        clc                     ; no effect
        rts
.endproc

; ---------------------------------------------------------------------------
; max_hp -- the recipient's maximum, from the ONE source each side has.
; X = slot. Returns lo in tmp6, hi in tmp7. Y is clobbered.
;
; Party slots read `pty_hpmax_*`, which is permanent BSS and readable
; throughout a battle. Enemy slots read the AUTHORED definition
; `bt_edef_hp_*` through WINDOW B, which holds bank 6 for the whole battle --
; the same window `init_enemies` already reads nine symbols through.
; ---------------------------------------------------------------------------
.proc max_hp
        cpx #CB_ENEMY_BASE
        bcs enemy
        lda pty_hpmax_lo, x
        sta tmp6
        lda pty_hpmax_hi, x
        sta tmp7
        rts
enemy:
        ldy cb_id, x            ; the definition id
        lda bt_edef_hp_lo, y
        sta tmp6
        lda bt_edef_hp_hi, y
        sta tmp7
        rts
.endproc


; ===========================================================================
; cb_form_index -- 027-B. -> A = the selected formation index, Y = the same.
;
; **THE THIRD COPY OF THIS SHIFT CHAIN IS WHY IT EXISTS.** `init_enemies` had
; it, `cb_reward` wrote it again and `cb_escape` was about to make three -- the
; shape that cost this project the palette oracle, `tile_path`, `bench_labels`
; and the exhaustive sampler. `bt_sel`'s high nibble is the formation and its
; low nibble the environment; nothing else may decode it.
; ===========================================================================
        .export cb_form_index
.proc cb_form_index
        lda bt_sel
        lsr a
        lsr a
        lsr a
        lsr a
        tay
        rts
.endproc

; ===========================================================================
; cb_conclude -- 027-B/027-D. A = the terminal outcome. Writes `cb_outcome`,
;                exports the persistent party state and, on victory, publishes
;                the reward.
;
; **THE ONE PLACE A BATTLE ENDS, WHICH IS WHAT MAKES "EXACTLY ONCE" FREE.**
; Every caller reaches it with a non-zero outcome and `cb_outcome` is never
; revised once written, so the write-back and the reward need no latch of their
; own -- and a latch is exactly where a second fact could disagree with the
; first. `cb_limit` and `bt_ehit` both cost a defect to learn that a byte whose
; lifecycle duplicates another's goes stale.
;
; **DEFEAT WRITES NOTHING BACK, AND THAT IS DELIBERATE.** 027-D requires the
; defeated-party outcome and the final combat state be RETAINED for the future
; defeat handler rather than reconciled by a policy this milestone would have
; to invent. Writing a wiped party's zero HP into `pty_hp` would be exactly
; such a policy -- and an unrecoverable one, because nothing heals.
; ===========================================================================
        .export cb_conclude
.proc cb_conclude
        sta cb_outcome
        cmp #CB_OUT_DEFEAT
        ; **PAST THE WRITE-BACK, NOT PAST THE ANNOUNCEMENT.** This was
        ; `beq done`, which skipped `cb_export_party` -- correct, 027-D
        ; retains the final state rather than writing a wiped party back --
        ; and also skipped `clear_msg_line`, `put_label` and the reading
        ; hold. So **a defeat was never announced at all**, the `a_defeat`
        ; arm below was dead code, and the scene left without a line. The
        ; oracle could not see it because it asserted `DEFEATED` appeared,
        ; and 023-D.1a puts that word on this very row whenever a struck
        ; target dies -- which every attack that wipes a member does. The
        ; authored line is `PARTY DOWN`, emitted here and nowhere else, and
        ; it is what made the defect visible. Zero bytes: one branch target.
        beq announce                ; the final state is retained, not written
        jsr cb_export_party
        lda cb_outcome
        cmp #CB_OUT_VICTORY
        bne announce                ; an escape earns nothing -- 027-B
        jsr cb_reward
announce:
        ; ---- 027-E: THE OUTCOME ANNOUNCES ITSELF, AND RE-ARMS THE HOLD ----
        ; **IT CANNOT BE PUBLISHED FROM `cb_outcome_msg`.** That runs when
        ; playback releases and again at the hold's midpoint; `cb_outcome` is
        ; written HERE, in `do_retire`, which condition 6 gates on `bt_timer`
        ; reaching zero -- so every frame the message pass can see still reads
        ; zero. The first draft put an arm there and the line came out EMPTY
        ; with the outcome and the reward both perfectly correct.
        ;
        ; Re-arming `bt_timer` gives the player a full reading hold for the
        ; final line, and it is also what holds the scene open: the exit in
        ; `cb_diag_request` waits for the hold to expire.
        ;
        ; Bank 5 writing `bt_timer` extends the approved G1-G5 deviation that
        ; already gives it the outcome message line. It is the same byte the
        ; line's own lifetime is measured in.
        jsr clear_msg_line
        lda cb_outcome
        cmp #CB_OUT_VICTORY
        beq a_victory
        cmp #CB_OUT_DEFEAT
        beq a_defeat
        lda #<bt_msg_escaped
        ldx #>bt_msg_escaped
        bne a_put               ; always: a bank-6 pointer's high byte is >= $A0
a_defeat:
        lda #<bt_msg_defeat
        ldx #>bt_msg_defeat
a_put:  jsr put_label
        jmp held
a_victory:
        lda #<bt_msg_victory
        ldx #>bt_msg_victory
        jsr put_label
        lda cb_reward_lo            ; the experience follows the label
        sta act_dmg_lo
        lda cb_reward_hi
        sta act_dmg_hi
        jsr put_number
held:   lda #BT_READ_FRAMES
        sta bt_timer
done:   rts
.endproc

; ===========================================================================
; cb_status_export -- 027-D. X = party slot -> A = the PERSISTENT status bits.
;
; **ONLY POISON AND BLIND CROSS THE BOUNDARY**, which is what 027-D authorises.
; Slow, silence, sleep and confusion are battle-local by design: a status whose
; whole meaning is "this combatant's turn behaves differently" has nothing to
; mean in exploration, and exporting one would make the next battle inherit a
; condition the player cannot see or clear.
;
; The two are stored as DURATIONS in nibbles -- poison in the low nibble of
; `cb_st_pois_sil`, blind in the low nibble of `cb_st_blind` -- and what is
; exported is the PRESENCE, not the count. A remaining duration is a property
; of the battle that produced it; carrying it would need a per-field decrement
; in exploration that no system owns.
; ===========================================================================
        .export cb_status_export
.proc cb_status_export
        ; The accumulator is Y rather than a scratch byte: nothing here calls
        ; anything, so Y is free, and it saves twelve bytes of a bank with
        ; none -- which is the whole reason to notice.
        ldy #0
        lda cb_st_pois_sil, x
        and #$0F
        beq no_poison
        ldy #PTY_ST_POISON
no_poison:
        lda cb_st_blind, x
        and #$0F
        beq done
        tya
        ora #PTY_ST_BLIND
        tay
done:   tya
        rts
.endproc

; ===========================================================================
; cb_export_party -- 027-D. Write the surviving party's HP, MP and persistent
;                    status back through `party_put`.
;
; **THIS IS THE ONLY PLACE COMBAT WRITES PERSISTENT PARTY STATE**, and it is
; reached from `cb_conclude` alone -- so "exactly once per battle" is a
; property of `cb_outcome` never being revised rather than of a latch that
; could disagree with it.
;
; `party_put` is in the FIXED bank, so this is an ordinary `jsr` and not a far
; call. It clobbers A, X, Y and `ptr`, and takes its value in `tmp4`/`tmp5` --
; which is why the slot is parked in `cmb_a + 2` across every call rather than
; kept in X.
;
; **A REFUSAL IS COUNTED, NOT IGNORED, AND IT CANNOT HAPPEN HERE**: the two
; 16-bit fields take any byte pair and the status field takes one byte, so the
; carry is not tested. If a future field is added that can refuse, this must
; test it -- `wtext`'s refusal counter is the precedent for why.
; ===========================================================================
        .export cb_export_party
.proc cb_export_party
        ldx #0
slot:   stx cmb_a + 2
        lda cb_flags, x
        and #CB_F_LIVE
        beq next                    ; an empty slot has nothing to write back

        lda cb_hp_lo, x
        sta tmp4
        lda cb_hp_hi, x
        sta tmp5                    ; X is still the slot: no reload needed
        lda #PF_HP
        jsr party_put

        ldx cmb_a + 2
        lda cb_mp_lo, x
        sta tmp4
        lda cb_mp_hi, x
        sta tmp5
        ldx cmb_a + 2
        lda #PF_MP
        jsr party_put

        ldx cmb_a + 2
        jsr cb_status_export
        sta tmp4
        lda #0
        sta tmp5
        ldx cmb_a + 2
        lda #PF_STATUS
        jsr party_put

next:   ldx cmb_a + 2
        inx
        cpx #PTY_MAX
        bne slot
        rts
.endproc

; ===========================================================================
; cb_reward -- 027-D. Sum the authored experience of every DEFEATED enemy into
;              `cb_reward_lo`/`cb_reward_hi`.
;
; **IT COUNTS THE DEFEATED, NOT THE PRESENT.** A formation whose enemies were
; escaped from yields nothing, which is why this is reached only from the
; victory arm -- and a slot that was never occupied is skipped, so a
; single-enemy formation does not pay for three absences.
;
; The total is 16-bit because four COLOSSUS-class rewards exceed a byte; the
; figure is PUBLISHED for the progression system M3 owns and nothing here
; accumulates it into a character.
; ===========================================================================
        .export cb_reward
.proc cb_reward
        lda #0
        sta cb_reward_lo
        sta cb_reward_hi
        ldx #0
slot:   stx cmb_a + 2
        lda cb_flags + CB_ENEMY_BASE, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #CB_F_LIVE              ; present and defeated
        bne next
        ; the definition this slot was built from: the formation's block,
        ; stride BT_FORM_EDEF_STRIDE, plus the enemy ordinal -- the same
        ; arithmetic `init_enemies` uses and for the same reason.
        jsr cb_form_index
        asl a
        asl a                       ; * BT_FORM_EDEF_STRIDE
        clc
        adc cmb_a + 2               ; + the enemy ordinal
        tay
        lda bt_form_edef, y         ; `ldy abs, y` does not exist
        tay
        lda bt_edef_xp, y
        clc
        adc cb_reward_lo
        sta cb_reward_lo
        bcc next
        inc cb_reward_hi
next:   ldx cmb_a + 2
        inx
        cpx #CB_ENEMY_MAX
        bne slot
        rts
.endproc

; ===========================================================================
; cb_escape -- 027-B. Roll the acting combatant's escape chance.
;
; -> C SET when the escape succeeds. Clobbers A, X, Y, `cmb_a + 0` and
;    `cmb_a + 1`; `range_reject` additionally destroys `cmb_a + 6`,
;    `cmb_a + 7`, `cmb_prod + 2` AND BOTH INDEX REGISTERS -- 026-D's lesson,
;    which is why `act_actor` is re-read after the draw rather than kept in X.
;
; The provisionally approved formula:
;
;   P = clamp(5, 90, 50 + floor((AGI_a - AGI_e) / 2) + floor(LCK_a / 8))
;
; where AGI_e is the FASTEST LIVING enemy's effective agility -- a scan, not
; a stored maximum, for the reason `cb_side_alive` counts rather than caches.
;
; **THE MIDDLE TERM IS SIGNED AND THE SHIFT MUST BE ARITHMETIC.** A slower
; actor gives a negative difference, and `lsr` would shift a zero into bit 7 --
; turning -4 into +126 and handing a cornered character a near-certain escape.
; `cmp #$80 / ror a` copies the sign into the carry first, which floors toward
; negative infinity and so agrees with the `floor` convention every other
; authored figure uses.
;
; The sum is kept in range by construction rather than by a guard: the middle
; term is at most +127 and the luck term at most +31, so 50 + both is at most
; 208 and cannot carry out of eight bits. The NEGATIVE side is handled by
; subtracting the magnitude, because `50 + (-60)` as an unsigned byte is 246
; and only the carry distinguishes it from the true -10.
; ===========================================================================
        .export cb_escape
.proc cb_escape
        ; ---- 027-B: A DESIGNATED ENCOUNTER REFUSES OUTRIGHT ----
        ; Tested BEFORE the scan and before the draw, so a forbidden escape
        ; consumes no RNG call and the accounting stays exact -- the same
        ; discipline `reso_mark`'s zero-chance arm follows.
        jsr cb_form_index
        lda bt_form_noflee, y
        bne refuse

        ; ---- AGI_e: the fastest LIVING enemy ----
        lda #0
        sta cmb_a + 0
        ldx #CB_ENEMY_BASE + CB_ENEMY_MAX - 1
fastest:
        lda cb_flags, x
        and #(CB_F_LIVE | CB_F_ALIVE)
        cmp #(CB_F_LIVE | CB_F_ALIVE)
        bne f_next
        lda cb_eagi, x
        cmp cmb_a + 0
        bcc f_next
        sta cmb_a + 0
f_next: dex
        cpx #CB_ENEMY_BASE - 1
        bne fastest

        ; ---- floor((AGI_a - AGI_e) / 2), signed ----
        ldx act_actor
        lda cb_eagi, x
        sec
        sbc cmb_a + 0
        cmp #$80                ; the sign into the carry
        ror a                   ; an ARITHMETIC shift: floors downward
        bmi slower

        clc                     ; the actor is at least as fast
        adc #50
        jmp luck
slower:
        ; **ADDING THE NEGATIVE DIRECTLY, AND THE CARRY IS THE TEST.** Two's
        ; complement makes `A + 50` the right answer whenever it does not go
        ; below zero, and for a NEGATIVE addend the carry is set in exactly
        ; that case -- so no magnitude, no negate and no scratch byte. It
        ; needs the sign test above to stay: a POSITIVE addend also leaves the
        ; carry clear, and reading that as an underflow would floor a fast
        ; character's chance instead of raising it.
        clc
        adc #50
        bcs luck                ; the sum stayed at or above zero
        lda #0                  ; below it: the clamp lifts this to the floor
luck:
        sta cmb_a + 1
        ldx act_actor           ; re-read: the scan above left X elsewhere
        lda cb_elck, x
        lsr a
        lsr a
        lsr a                   ; floor(LCK / 8)
        clc
        adc cmb_a + 1

        ; ---- clamp(5, 90) ----
        cmp #91
        bcc not_high
        lda #90
not_high:
        cmp #5
        bcs have
        lda #5
have:   sta cmb_a + 1

        ; ---- the draw, counted like every other ----
        lda #100
        jsr range_reject
        bcc refuse              ; the retry budget is spent: no escape
        inc rng_calls
        cmp cmb_a + 1
        bcs refuse              ; the sample met or exceeded the chance
        sec
        rts
refuse: clc
        rts
.endproc

; ===========================================================================
; cb_side_alive -- 027-B. X = the side's base slot (0 or CB_ENEMY_BASE)
;                  -> Z SET when none of its four combatants is still in the
;                  battle. Clobbers A, X and Y.
;
; **THE PREDICATE IS `participates`, NOT A SECOND COPY OF IT.** It is the one
; definition of "present, alive and unfled", and the first draft of this
; routine re-derived the LIVE-and-ALIVE test inline -- a second copy within
; minutes of being written, and one that had already lost the FLED arm, so an
; escaped combatant would have counted toward its own side's survival. Eighth
; instance of that shape in this project; the first seven each cost a defect.
; ===========================================================================
        .assert (CB_ENEMY_MAX & (CB_ENEMY_MAX - 1)) = 0, error, "cb_side_alive walks a side by its 4-alignment, which needs CB_ENEMY_MAX to be a power of two"
        .assert (CB_ENEMY_BASE .mod CB_ENEMY_MAX) = 0, error, "cb_side_alive needs each side's base to be a multiple of CB_ENEMY_MAX"
        .export cb_side_alive
.proc cb_side_alive
        ; **THE SIDE'S END IS ITS 4-ALIGNMENT, NOT A STORED LIMIT.** Both
        ; bases are multiples of CB_ENEMY_MAX, so X leaves the side exactly
        ; when its low two bits wrap to zero -- five bytes cheaper than
        ; computing and parking `base + 4`, and it needs no scratch byte at
        ; all. `.assert` below pins the power-of-two that makes it true.
        ldy #0                      ; the count
count:  jsr participates
        bcc next
        iny
next:   inx
        txa
        and #CB_ENEMY_MAX - 1
        bne count
        tya                         ; sets Z, and returns the count
        rts
.endproc

; ===========================================================================
; cb_terminal -- 027-B. Evaluate the battle's terminal outcome, ONCE, after a
;                complete committed action including every secondary effect.
;
; Writes `cb_outcome` when the battle has ended. **A IS NOT MEANINGFUL ON
; RETURN** -- it carries the outcome only on the path that wrote one, and a
; surviving-count on the path that did not. No caller reads it; promising a
; value nothing consumes cost three bytes of a bank with none.
; Clobbers A, X and Y.
;
; **IT IS CALLED FROM `do_retire` AND NOWHERE ELSE, AND THAT IS THE "ONCE".**
; Retirement is the single event that ends every action, armed or not -- the
; same property F5-PRES-001 relied on to release `bt_ehit` there -- and it runs
; AFTER `act_sec_done` is cleared, so every secondary effect has resolved. An
; evaluation inside `do_apply` would fire per ENTRY: a group attack that
; defeats the last two enemies would conclude the battle twice, and the first
; conclusion would land before the second enemy had taken its damage.
;
; **AN OUTCOME ALREADY WRITTEN IS NEVER REVISED.** The first non-zero value
; stands, which is what makes "exactly once" a property of this routine rather
; than of its callers -- and it is why the reward calculation and the
; persistent write-back can hang off the transition without latches of their
; own.
;
; **DEFEAT IS TESTED FIRST BECAUSE IT OUTRANKS VICTORY.** Where both sides are
; exhausted the binding specification gives defeat precedence; the ORDER of
; these two tests IS that precedence, and ranking the constants numerically
; would put the same fact in two places.
; ===========================================================================
        .export cb_terminal
.proc cb_terminal
        ; ---- F7-PRES-002 / DE09: PRESENTATION FINISHES FIRST ----
        ; **THE GATE BELONGS HERE BECAUSE THERE ARE TWO CALLERS.** 027-B put
        ; the per-frame evaluation in the scheduler's idle arm and `do_retire`
        ; tail-calls this routine as well, so a gate in the scheduler alone
        ; left the retirement path open -- measured, VICTORY announced with
        ; the last creature still reading `~` on the battlefield and
        ; `anm_kind` 2, which is precisely what §2 forbids. One test, at the
        ; single point both paths reach.
        ;
        ; Nothing is lost by deferring: the scheduler's call is idempotent
        ; and runs every frame, so the outcome is published on the first
        ; frame after the presentation ends. Both latches clear on bounded
        ; countdowns, so this cannot hold for ever.
        ; **THE GUARD RETURNS THROUGH `done`, NOT THROUGH A LABEL OF ITS
        ; OWN.** A draft put `waiting: rts` just before `store:` -- and
        ; `lda #CB_OUT_VICTORY` FELL THROUGH into `store`, so the inserted
        ; label swallowed every victory: measured, all four enemies blank,
        ; `anm_kind` 0 and `cb_outcome` still 0 three hundred frames later.
        ; The `bt_hp_emit` hazard exactly -- a fall-through is a dependency
        ; on textual adjacency and nothing enforces it.
        lda anm_kind
        bne done                ; 1 a damage reaction, 2 a death dissolve
        lda cb_outcome
        bne done                    ; already concluded: never revised
        ldx #0
        jsr cb_side_alive
        bne enemies                 ; the party still stands
        lda #CB_OUT_DEFEAT
        bne store                   ; always: the constant is non-zero
enemies:
        ldx #CB_ENEMY_BASE
        jsr cb_side_alive
        bne done                    ; both sides still stand: continue
        lda #CB_OUT_VICTORY
store:  jmp cb_conclude
done:   rts
.endproc

; ===========================================================================
; cb_row_init -- D22: the authored slot-based row, into the reassigned bit.
;
; Called from `init_party` per slot. The authored source is
; `party_back_row = [1, 3]` in battle.json, already compiled to
; `bt_party_back: .byte 0,1,0,1` in bank 6 -- so this reads authored data and
; invents nothing. NO REDUNDANT TABLE and zero additional bank-6 bytes.
;
; X = party slot. A and Y are clobbered.
; ===========================================================================
        .export cb_row_all
.proc cb_row_all
        ldx #PTY_MAX - 1
loop:   jsr cb_row_init
        dex
        bpl loop
        rts
.endproc

; **AN UNOCCUPIED SLOT MUST STAY ALL-ZERO, AND THIS SET A BIT ON IT.** The
; empty-combatant contract is `cb_id` = CB_EMPTY with `cb_flags` = 0 and every
; statistic zero; `cb_row_all` walked all four party slots and this routine
; OR'd in the row bit from the authored back-row table regardless of whether
; anyone was there. A vacated party therefore came out of `cb_entry` with
; `cb_flags` = $40 on the back-row slots instead of 0 -- measured, and caught
; by `EmulatedClosureEmptyParty` and `EmulatedClosureKoParty` in 023-D's first
; adoption gate run. Harmless to play and still wrong: the row bit describes
; where a combatant stands, and there is no combatant.
;
; The LIVE bit is the occupancy test the rest of the module uses, so it is the
; one used here.
.proc cb_row_init
        lda cb_flags, x
        and #CB_F_LIVE
        beq front               ; nobody in this slot: leave it all-zero
        lda bt_party_back, x    ; <- window B, bank 6
        beq front
        lda cb_flags, x
        ora #CB_F_ROW_BACK
        sta cb_flags, x
front:
        rts                     ; front row is the default: cb_flags is
                                ; written wholesale with the bit clear, so
                                ; enemies need no code at all
.endproc


; ===========================================================================
; cb_outcome_msg -- F01: THE OUTCOME ON THE EXISTING MESSAGE LINE.
;
; **IT EMITS FROM BANK 5, AND THE REASON IS THE RESOURCE ENVELOPE.** At the
; 023-C.2 checkpoint bank 4 had 77 bytes left and bank 63 had ZERO; the
; inherited message strings live in BTRES (bank 6) and bank 6 growth is not
; authorized. Bank 5 had 829 bytes spare, and `wtext_*` is in the FIXED bank,
; so bank 5 reaches it with an ordinary `jsr` -- no far call, no nesting, no
; bank change. Strings declared in BANK05 land in bank 5.
;
; RESULT: zero bank-4, zero bank-6 and zero bank-63 growth.
;
; **THIS IS AN OWNERSHIP DEVIATION AND IT IS FLAGGED, NOT HIDDEN.** 023-C §17
; gives bank 4 selection, target selection, request publication, playback and
; completion publication -- all of which it keeps. The message line is not in
; that list, and reporting a calculation is closer to the calculation than to
; playback. Submitted for disposition.
;
; **THE PRESENTATION RECALCULATES NOTHING.** Every value here is read from
; `act_flags` and `act_dmg_lo/hi`, which the pipeline already wrote.
;
; CALCULATED DAMAGE, NOT HP LOST. `act_dmg_lo/hi` is the authoritative
; calculated magnitude; the actual reduction is min(calculated, previous HP)
; and differs on an overkill. The Milestone Manager directed the calculated
; value, and the distinction is recorded in the qualification evidence.
; ===========================================================================
        .export cb_outcome_msg
.proc cb_outcome_msg
        ; Clear the pending bit before attempting: the emitters below set it
        ; again if any of them is refused, so the bit means "this attempt did
        ; not fully land" rather than "an attempt is owed".
        lda act_flags
        and #<~AF_MSG_PENDING
        sta act_flags
        jsr clear_msg_line
        ; ---- choose the label from state the pipeline already wrote ----
        ; ---- 027-E: A FAILED ESCAPE SAYS SO ----
        ; A FLEE that published no outcome is a failed escape. The SUCCESSFUL
        ; one is announced by `cb_conclude` instead, and the reason is the
        ; ordering: `cb_outcome` is written in `do_retire`, which runs at the
        ; END of the reading hold -- after this routine has already published.
        ; An arm here would test a byte that is still zero on every frame it
        ; can see, which is exactly what the first draft did: VICTORY never
        ; appeared and the line read empty.
        lda act_kind
        cmp #BT_CMD_FLEE
        bne not_flee
        lda #<bt_msg_no_escape
        ldx #>bt_msg_no_escape
        jmp put_label
not_flee:
        lda act_kind
        cmp #BT_CMD_DEFEND
        beq m_defend
        lda act_flags
        and #AF_MISSED
        bne m_miss
        lda act_flags
        and #AF_NEGATED
        bne m_miss              ; a negated entry reads as no effect
        ; a landed hit: was the target knocked out?
        ldx act_target
        cpx #CB_MAX
        bcs m_hit
        lda cb_flags, x
        and #CB_F_ALIVE
        bne alive               ; target survived: the ordinary hit labels
        ; ---- 023-D.1a: THE DAMAGE IS SHOWN BEFORE `DEFEATED` ----
        ; A killing blow used to jump straight to `DEFEATED` with NO FIGURE AT
        ; ALL, so the one hit whose number matters most was the one that never
        ; showed it. The reading hold carries both halves: the first emission
        ; reports the damage exactly as a non-lethal hit does, and the second,
        ; at the hold's midpoint, says `DEFEATED`.
        ;
        ; The two are told apart by `bt_timer` with NO NEW STATE -- bank 4 arms
        ; it at BT_READ_FRAMES when the animation ends and decrements it once
        ; per frame, so it passes each value exactly once and "still in the
        ; first half" is simply a comparison.
        lda bt_timer
        cmp #(::BT_READ_FRAMES / 2) + 1
        bcs alive               ; first half: label the damage, not the death
        jmp m_ko
alive:
        ; ---- 026-F-R1 WORK PACKAGE A: THE REACTION ANNOUNCEMENT ----
        ; **IT IS TESTED BEFORE CRITICALITY BECAUSE IT IS THE RARER AND MORE
        ; INFORMATIVE EVENT.** A critical hit is an amplification the player
        ; already understands; a Resonance reaction is the thing the whole
        ; mechanic exists for, and the Executive playtest found its previous
        ; feedback -- a sigil vanishing plus a larger number -- too quiet to
        ; read.
        ;
        ; **`act_react_src` AND NOT `AF_REACTION`.** The flag is in
        ; `AF_PER_ENTRY`, so the top of every entry clears it: a group action
        ; whose first entry reacted arrives here with the bit gone, and the
        ; announcement would be absent from exactly the case §D.3 requires.
        ; `act_react_src` is written by the reaction arm, survives every later
        ; entry and is cleared at RETIREMENT -- after the reading hold has
        ; published, and before the next action can read it. That is what
        ; stops a stale announcement, which §A also requires.
        ;
        ; The figure still follows the label, exactly as `HIT` and `CRITICAL`
        ; do, so damage feedback is preserved rather than replaced.
        lda act_react_src
        cmp #CB_EMPTY
        bne m_reso
        lda act_flags
        and #AF_CRITICAL
        bne m_crit
m_hit:
        lda #<s_hit
        ldx #>s_hit
        jsr put_label
        jmp put_number
m_reso:
        ; The text is `bt_msg_reso` in BANK 6, not a local `.byte`: bank 5 is
        ; at its ratified ceiling and `put_label` reads through `ptr`, which
        ; reaches window B as readily as window A.
        lda #<bt_msg_reso
        ldx #>bt_msg_reso
        jsr put_label
        jmp put_number
m_crit:
        lda #<s_crit
        ldx #>s_crit
        jsr put_label
        jmp put_number
m_ko:
        lda #<s_ko
        ldx #>s_ko
        jmp put_label
m_miss:
        lda #<s_miss
        ldx #>s_miss
        jmp put_label
m_defend:
        lda #<s_defend
        ldx #>s_defend
        jmp put_label
.endproc

; ---------------------------------------------------------------------------
; clear_msg_line -- TWO spans, because `WTEXT_MAX` = 16 bounds a FILL too and a
; 30-tile clear is refused whole (CLAUDE.md). A fill costs 5 queue bytes
; whatever the count, so the pair costs 10 of the 84-byte budget.
; ---------------------------------------------------------------------------
.proc clear_msg_line
        lda #BT_MSG_ROW + 1
        tax
        lda #1
        jsr wtext_cursor
        ldy #15
        jsr wtext_clear
        lda #BT_MSG_ROW + 1
        tax
        lda #16
        jsr wtext_cursor
        ldy #15
        jsr wtext_clear
        bcc ok
        lda act_flags
        ora #AF_MSG_PENDING
        sta act_flags
ok:     rts
.endproc

; ---------------------------------------------------------------------------
; cb_reject_msg -- F01 defect: A PRE-COMMIT REJECTION LEFT THE INHERITED LINE
; STANDING, SO THE SCREEN READ `ATTACK: NO DMG` -- stale AND false.
;
; Reproduced in the visual evidence: turn 1 defeated the only live enemy and
; read `DEFEATED 19`; turns 2 and 3 targeted the same, now-dead, slot, the
; predicate refused them pre-commit, and bank 4's inherited message was the
; last thing written to the line. Nothing in the resolution pipeline had run,
; so nothing overwrote it.
;
; **THE LABEL IS A SIMPLIFICATION AND IT IS RECORDED AS ONE.** `reject` is one
; shared label covering index bounds, ownership, side agreement, eligibility
; and target viability. The only rejection a player can reach in this fixture
; is an absent or defeated target -- the others need injected state -- so the
; line says so; splitting the label per reason would cost bank-5 bytes to
; describe states no player can produce.
;
; The turn is NOT consumed: `commit` has not run, `act_committed` stays zero
; and the command may be chosen again.
; ---------------------------------------------------------------------------
.proc cb_reject_msg
        ; ---- F7-UI-001: THE ONE STRING SAID "NO TARGET" FOR EVERY REASON
        ; **AND IT WAS SHOWN FOR EVERY REASON EXCEPT THAT ONE.** This producer
        ; has exactly one caller -- the pre-commit `reject` -- and that label
        ; is reached only by a SILENCED caster and by an UNAFFORDABLE cost.
        ; The genuine no-legal-target case is POST-commit and goes to READY by
        ; the ratified no-refund policy, so it never arrives here at all. A
        ; player out of MP was therefore told the opposite of the truth, and
        ; the three cost categories were indistinguishable from each other.
        ;
        ; The reason arrives in A and is the ability's own `CK_*` cost kind,
        ; which the caller already has -- so no new state carries it and the
        ; three categories cannot be rediscovered one at a time. `CK_FREE` is
        ; impossible as a COST refusal, so index 0 carries SILENCED.
        sta cmb_a               ; survives `clear_msg_line`'s wtext scratch
        jsr clear_msg_line
        ldy cmb_a
        lda rj_lo, y
        ldx rj_hi, y
        jmp put_label
.endproc

; ---------------------------------------------------------------------------
; put_label -- A/X = string pointer. Writes it at the message column.
; ---------------------------------------------------------------------------
; **THE EMITTERS RECORD A REFUSAL INSTEAD OF DISCARDING IT.** `wtext_write`
; returns carry set when `stream_queue_bytes` refused the command whole, and
; this routine used to tail-call it -- so the carry went nowhere and a message
; lost to queue contention was lost for good.
.proc put_label
        sta ptr
        stx ptr + 1
        lda #BT_MSG_ROW + 1
        tax
        lda #1
        jsr wtext_cursor
        jsr wtext_write
        bcc ok
        lda act_flags
        ora #AF_MSG_PENDING
        sta act_flags
ok:     rts
.endproc

; ---------------------------------------------------------------------------
; put_number -- the calculated magnitude, right-aligned in four digits, after
; the label. `wtext_dec` blanks leading zeros and stops one short of the units
; place, so a magnitude of 0 still shows a single `0`.
; ---------------------------------------------------------------------------
.proc put_number
        lda #BT_MSG_ROW + 1
        tax
        lda #11
        jsr wtext_cursor
        ; **THE VALUE GOES IN tmp4/tmp5, NOT IN A/X.** The first version
        ; passed `lda act_dmg_lo / ldx act_dmg_hi` and the line read
        ; "HIT 0128" for a magnitude of 1 -- it printed whatever tmp4/tmp5
        ; happened to hold. The ABI is in wtext.s's header; I guessed it
        ; instead of reading it, and the NAMETABLE oracle is what caught it.
        ; `wtext_decr` blanks leading zeros and stops one short of the units
        ; place, so a magnitude of 0 still shows a single `0`.
        lda #BT_PANEL_DIGITS
        sta cnt1
        lda act_dmg_lo
        sta tmp4
        lda act_dmg_hi
        sta tmp5
        jsr wtext_decr
        bcc ok
        lda act_flags
        ora #AF_MSG_PENDING
        sta act_flags
ok:     rts
.endproc

        ; ---- the labels. BANK05, so they cost bank 6 and bank 4 nothing.
s_hit:      .byte "HIT", 0
s_crit:     .byte "CRITICAL", 0
s_miss:     .byte "MISS", 0
s_ko:       .byte "DEFEATED", 0
s_defend:   .byte "DEFENDING", 0
s_notgt:    .byte "NO TARGET", 0
;: F7-UI-001. Indexed by the refused `CK_*`, with 0 carrying SILENCED because
;: CK_FREE can never be the reason a cost was refused. Sixteen characters is
;: `WTEXT_MAX`, and the longest of these is thirteen.
s_silent:   .byte "SILENCED", 0
s_nomp:     .byte "NOT ENOUGH MP", 0
s_nohp:     .byte "NOT ENOUGH HP", 0
s_nouses:   .byte "NO USES LEFT", 0
rj_lo:      .byte <s_silent, <s_nomp, <s_nohp, <s_nouses
rj_hi:      .byte >s_silent, >s_nomp, >s_nohp, >s_nouses
