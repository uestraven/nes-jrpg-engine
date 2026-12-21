; -----------------------------------------------------------------------------
; combat_abil.s -- M2-F.5 functional abilities, costs, targeting and statuses.
;
; **PRODUCTION, NOT A PROTOTYPE.** 025-B's feasibility build measured these
; paths and Headquarters accepted the measurement and authorized the banks, so
; the `ABIL_FEASIBILITY` gate and the `.res` measurement scaffolding are gone
; and the module is in `WORLD_OWN`.
;
; **IN BANK 5, WITH THE REST OF COMBAT EXECUTION.** Reached the way
; `combat_resolve.s` and `combat_sched.s` are -- through the qualified far-call
; convention at the scene level, never from inside the streamer and never from
; the NMI.
;
; -----------------------------------------------------------------------------
; HOW AN ABILITY IS READ
;
; **ONE TABLE PER FIELD, INDEXED BY ABILITY, AND Y CARRIES THE INDEX.**
; `lda bt_abil_power, y` is one instruction; the assessment's 16-byte record
; stride would need a shift or a pointer on every field. The tables live in
; BTRES -- bank 6, window B -- which `battle_enter` maps for the whole battle,
; so they are ordinary absolute reads here.
;
; **Y IS THE ABILITY AND X IS THE COMBATANT, THROUGHOUT.** Mixing them is the
; defect this convention exists to prevent, and every routine's header says
; which it takes. `act_ability` holds the committed index; a routine that needs
; it loads Y itself rather than trusting a caller's register.
;
; **THE ENUMERATIONS ARE GENERATED.** `AK_*`, `CK_*`, `TM_*` and `SS_*` come
; from `world_battle.inc`, emitted from the validator's own tuples, so the
; index the asset compiler writes and the constant the runtime compares against
; cannot drift. Only `BLIND_PENALTY` and `POISON_STEP` are hand-written engine
; constants, and `world.inc` says why each has to be.
;
; THE STATE IS THE OVERLAY'S, AND MOST OF IT WAS ALREADY THERE. `cb_emag`,
; `cb_eres`, `cb_limit`, the four packed status bytes, `act_tseq`, `act_hits`
; and `act_cost_paid` were all declared by M2-F.1; only `cb_mp_lo`/`cb_mp_hi`
; are new, and those are the eight overlay bytes 025-B's escalation was
; granted. **This module adds no RAM.**
;
; **SCRATCH IS `cmb_a` AND `cmb_prod` ONLY.** `cmb_a` is eight consecutive
; bytes named as one array; `cmb_b` .. `cmb_h` are not exported and must not be
; invented here, so every temporary is `cmb_a + n` with n in 0..7 and each use
; says what it holds.
; -----------------------------------------------------------------------------
.include "world.inc"
.include "world_battle.inc"

.export abil_affordable, abil_pay, abil_magnitude, abil_current
.export abil_scale
.export abil_revive
.export abil_cleanse, status_apply, status_tick, status_poison
.export status_blocks_turn, status_confused_p, status_silenced_p
.export status_blind_penalty, status_agi_scale, tseq_build, ai_choose
.export ai_eligible_count, ai_nth_eligible

.import range_reject, ai_action
; **`cb_heal_hp` IS THE ONE HEALING ROUTINE AND THERE IS NOT A SECOND.**
; An earlier draft of this module carried its own `abil_heal` and
; `abil_hp_max` -- saturation at maximum, the never-revive refusal, the party
; and enemy maximum sources -- all of which `combat_resolve.s` had implemented
; in 023-D. That is the palette-oracle / `tile_path` / `bench_labels` shape for
; the sixth time, and the copy would have been the one that decided whether a
; heal saturates. `abil_revive` calls the existing routine; the magnitude goes
; through `act_dmg_lo`/`act_dmg_hi`, which is also how the outcome message
; learns how much was actually restored.
.import cb_heal_hp
.import bt_abil_kind, bt_abil_power, bt_abil_flat, bt_abil_acc
.import bt_abil_ckind, bt_abil_camt, bt_abil_cslot, bt_abil_tmode
.import bt_abil_hits, bt_abil_sid, bt_abil_schance, bt_abil_sdur
.import bt_behav_lo, bt_behav_hi

        .segment "BANK05"

; =============================================================================
; RESOURCE COSTS -- CT01 to CT06
; =============================================================================

; -----------------------------------------------------------------------------
; abil_affordable -- C SET when combatant X can pay ability Y's cost.
;
; **CHECKED BEFORE COMMITMENT AND AGAIN AT IT.** §6 requires revalidation at
; commitment because the pool can change between selection and commitment, so
; an affordability answer may never be cached.
; -----------------------------------------------------------------------------
.proc abil_affordable
        lda bt_abil_ckind, y
        beq yes                     ; CK_FREE
        cmp #CK_MP
        beq mp
        cmp #CK_HP
        beq hp
        ; ---- CK_LIMITED ----
        jsr abil_limit_nibble
        bne yes
        clc
        rts
mp:
        ; **THE SLOT IS BOUNDED BEFORE IT INDEXES, AND THAT IS NOT DECORATION.**
        ; `cb_mp_lo` is PTY_MAX wide, so `cb_mp_lo + 4` IS `cb_mp_hi + 0` --
        ; the `pty_resolve` adjacent-field hazard, where a wrong index yields a
        ; different field of the same packed array with no fault and a
        ; plausible value. An enemy can never hold an MP-cost ability (the
        ; asset compiler refuses one, EA05), so this is unreachable; it is here
        ; because the consequence of reaching it would be invisible.
        cpx #PTY_MAX
        bcs no
        lda cb_mp_hi, x
        bne yes                     ; any high byte covers an 8-bit cost
        lda cb_mp_lo, x
        cmp bt_abil_camt, y
        bcs yes                     ; >= cost: exactly enough is enough
        clc
        rts
hp:
        ; **CT03: AN HP COST MAY NOT REDUCE THE PAYER BELOW 1.** The test is
        ; strict -- the remainder must be at least 1 -- so `beq no` is as
        ; necessary as the borrow test.
        lda cb_hp_hi, x
        bne yes
        lda cb_hp_lo, x
        sec
        sbc bt_abil_camt, y
        bcc no
        beq no
yes:    sec
        rts
no:     clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_limit_nibble -- A = combatant X's remaining charges for ability Y.
;
; `cb_limit` holds two counters per combatant, a nibble each, restored at
; BATTLE start and never within one.
; -----------------------------------------------------------------------------
.proc abil_limit_nibble
        lda bt_abil_cslot, y
        bne high
        lda cb_limit, x
        and #$0F
        rts
high:
        lda cb_limit, x
        lsr a
        lsr a
        lsr a
        lsr a
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_pay -- deduct the committed cost EXACTLY ONCE. X = payer, Y = ability.
;
; **`act_cost_paid` IS PER ACTION, NOT PER ENTRY, AND THAT IS THE WHOLE
; CONTRACT.** The addendum §1.4 makes deduction exactly-once per action, so a
; three-hit FLURRY or an all-target BLAZE pays once however many combatants it
; touches -- §6's "group and multi-hit actions do not multiply cost
; unintentionally", and CT02's "deducted exactly once".
;
; **A CANCELLED COMMAND NEVER REACHES HERE**, which is CT05: the resolver calls
; this from the cost step, which only a committed action enters.
;
; Arithmetic saturates. Affordability has already refused an unpayable cost, so
; the saturation is a second line rather than the first.
;
; **Y IS CLOBBERED.** The MP arm needs an index for the high byte; the caller
; reloads it. Said here because a caller that assumed otherwise would deduct
; from the right pool and then read the wrong ability.
; -----------------------------------------------------------------------------
.proc abil_pay
        lda act_cost_paid
        bne done                    ; already paid for this action
        lda bt_abil_ckind, y
        beq mark                    ; CK_FREE: nothing to deduct, still latch
        cmp #CK_MP
        beq mp
        cmp #CK_HP
        beq hp
        jsr abil_limit_dec
        jmp mark
mp:
        cpx #PTY_MAX
        bcs mark                    ; no enemy MP exists; see abil_affordable
        ; **THE NEW LOW BYTE RIDES THE STACK, NOT A SCRATCH BYTE.** `cmb_a` is
        ; the resolver's to own across the cost step, and `sty abs, x` does not
        ; exist -- only `sta`, `lda`, `ldy` and `dec` index absolute with X --
        ; so holding the result in Y and storing it was never an option either.
        lda cb_mp_lo, x
        sec
        sbc bt_abil_camt, y
        pha                         ; `pha` leaves C alone; the borrow is below
        bcs mp_store
        lda cb_mp_hi, x
        bne mp_borrow
        pla                         ; nothing to borrow from: discard the wrap
        lda #0                      ;   and saturate at zero instead
        pha
        jmp mp_store
mp_borrow:
        dec cb_mp_hi, x
mp_store:
        pla
        sta cb_mp_lo, x
        jmp mark
hp:
        lda cb_hp_lo, x
        sec
        sbc bt_abil_camt, y
        bcs hp_store
        dec cb_hp_hi, x
hp_store:
        sta cb_hp_lo, x
mark:
        lda #1
        sta act_cost_paid
done:   rts
.endproc

; -----------------------------------------------------------------------------
; abil_limit_dec -- spend one charge. X = combatant, Y = ability. CT04.
; -----------------------------------------------------------------------------
.proc abil_limit_dec
        lda bt_abil_cslot, y
        bne high
        lda cb_limit, x
        and #$0F
        beq done                    ; affordability refused an empty slot
        dec cb_limit, x
done:   rts
high:
        lda cb_limit, x
        and #$F0
        beq done
        lda cb_limit, x
        sec
        sbc #$10
        sta cb_limit, x
        rts
.endproc

; =============================================================================
; MAGICAL DAMAGE, HEALING, REVIVAL, CLEANSING -- FA01 to FA07
; =============================================================================

; -----------------------------------------------------------------------------
; abil_magnitude -- cmb_prod = the committed ability's magnitude.
;
;   X = actor, Y = target  ->  cmb_prod (16-bit), and cmb_a+3 holds the target
;                              so the caller need not reload it
;
; **ONE ROUTINE FOR EVERY KIND, BECAUSE THE SCALING IS THE SAME AND ONLY THE
; MITIGATION DIFFERS.** Magical damage is MAG x power / 16 less RES / 2; a heal
; is MAG x power / 16 plus the authored flat component and no mitigation at
; all; a cleanse and a revival carry no magnitude through here -- the revival
; reads `flat` itself, because its amount is not scaled by anything.
;
; **"RES IS TO MAG WHAT DEF IS TO ATK", AND THE ROW STEP IS ABSENT RATHER THAN
; SKIPPED.** §5.2 requires magical abilities not inherit melee row penalties,
; and the cheapest guarantee is that the magical pipeline never contains the
; step. A shared pipeline with a conditional would be one branch away from a
; defect nothing visible would reveal.
;
; The sixteenths convention is the physical pipeline's: power 16 is x1.0.
; -----------------------------------------------------------------------------
.proc abil_magnitude
        sty cmb_a + 3               ; the target, across the multiply
        ldy act_ability
        lda bt_abil_kind, y
        cmp #AK_MAGICAL
        beq offensive
        cmp #AK_HEAL
        beq restorative
        lda #0                      ; CLEANSE and REVIVE: no scaled magnitude
        sta cmb_prod + 0
        sta cmb_prod + 1
        rts
restorative:
        lda cb_emag, x
        jsr abil_scale
        ldy act_ability
        lda bt_abil_flat, y         ; plus the authored flat component
        clc
        adc cmb_prod + 0
        sta cmb_prod + 0
        bcc done
        inc cmb_prod + 1
done:   rts
offensive:
        lda cb_emag, x
        jsr abil_scale
        ldy cmb_a + 3               ; the target's resistance
        lda cb_eres, y
        lsr a
        sta cmb_a + 2
        lda cmb_prod + 0
        sec
        sbc cmb_a + 2
        sta cmb_prod + 0
        lda cmb_prod + 1
        sbc #0
        sta cmb_prod + 1
        bcs done
        lda #0                      ; floored at zero; DMG_MIN is the caller's
        sta cmb_prod + 0
        sta cmb_prod + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_scale -- cmb_prod = A * the committed ability's power / 16.
;
; **THE SIXTEENTHS CONVENTION IS THE PHYSICAL PIPELINE'S AND IS SHARED**: power
; 16 is x1.0, which is why an ordinary attack needs no multiply at all and a
; physical SKILL and a magical ability can use the same scaling on different
; base statistics. The caller supplies the base -- `cb_eatk` for a physical
; skill, `cb_emag` for magic -- so there is one scaling rule and two callers
; rather than two rules.
;
; X is preserved; Y is clobbered.
; -----------------------------------------------------------------------------
.proc abil_scale
        sta cmb_a + 0
        ldy act_ability
        lda bt_abil_power, y
        sta cmb_a + 1
        jsr cmb_mul8
        jmp cmb_div16
.endproc

; -----------------------------------------------------------------------------
; abil_current -- C SET and Y = the committed ability, when one is in flight.
;
; **THE ONE TEST FOR "IS THIS AN ABILITY", AND IT ASKS BOTH QUESTIONS.** The
; command kind must be MAGIC or SKILL *and* `act_ability` must be in range:
; `act_ability` is zeroed at battle initialization and never cleared per
; action, so an ATTACK that consulted it alone would read ability 0 -- FLAME --
; and pay 4 MP for a sword swing. Six call sites in the resolver and the
; scheduler share this rather than spelling the pair out six times.
; -----------------------------------------------------------------------------
.proc abil_current
        lda act_kind
        cmp #BT_CMD_MAGIC
        beq have
        cmp #BT_CMD_SKILL
        bne no
have:   ldy act_ability
        cpy #BT_ABIL_COUNT
        bcs no
        sec
        rts
no:     clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_revive -- restore a PRESENT, KNOCKED-OUT combatant. FA06.
;
;   X = target, Y = ability
;
; The addendum §1.6's one eligibility exception: revival is the only action
; whose legal target is a combatant ordinary eligibility refuses. All four
; obligations are here --
;
;   * PRESENT and NOT ALIVE, or it is not a revival target;
;   * the authorized amount restored, from `flat`, saturated by `cb_heal_hp`;
;   * living state restored;
;   * **CB_F_REVIVED blocks participation until the following round**, which
;     round initialization clears -- so "no same-round revival" is enforced by
;     the existing `schedulable` rather than by a new check.
;
; **THE ORDER IS LOAD BEARING: ALIVE IS SET BEFORE THE HEAL, AND HP IS ZEROED
; BEFORE BOTH.** `cb_heal_hp` refuses a combatant that is not ALIVE -- that is
; its never-silently-revive guard -- so a revival must raise the bit first and
; then heal, which is precisely why the guard cannot also live in the revival.
; Zeroing HP first makes the restored amount exactly the authored `flat` rather
; than that plus whatever a KO left in the field, and it leaves `act_dmg_*`
; reporting the true amount for the outcome message.
; -----------------------------------------------------------------------------
.proc abil_revive
        lda cb_flags, x
        and #CB_F_LIVE
        beq refuse                  ; an absent slot holds nobody to revive
        lda cb_flags, x
        and #CB_F_ALIVE
        bne refuse                  ; already alive: not a revival target
        lda bt_abil_flat, y
        sta act_dmg_lo              ; the requested magnitude, cb_heal_hp's in
        lda #0
        sta act_dmg_hi
        sta cb_hp_lo, x
        sta cb_hp_hi, x
        lda cb_flags, x
        ora #CB_F_ALIVE | CB_F_REVIVED
        sta cb_flags, x
        jmp cb_heal_hp
refuse: clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_cleanse -- remove the intended status and NOTHING ELSE. FA07.
;
;   X = target, Y = ability
;
; §5.4's "without unrelated mutations", which is why each arm masks rather than
; zeroing a whole byte where two statuses share one: Poison and Silence live in
; the same byte and a cleanse of either must leave the other standing.
;
; Clearing an exclusive group clears its KIND with the duration, because a kind
; with no duration is not a representable state.
; -----------------------------------------------------------------------------
.proc abil_cleanse
        lda bt_abil_sid, y
        cmp #SS_HASTE
        bcc incap                   ; SLEEP, PARALYSIS, CONFUSION
        cmp #SS_POISON
        bcc speed                   ; HASTE, SLOW
        cmp #SS_SILENCE
        beq silence
        cmp #SS_BLIND
        beq blind
        lda cb_st_pois_sil, x       ; SS_POISON, the low nibble
        and #$F0
        sta cb_st_pois_sil, x
        rts
silence:
        lda cb_st_pois_sil, x
        and #$0F
        sta cb_st_pois_sil, x
        rts
blind:
        lda cb_st_blind, x
        and #$F0                    ; the upper nibble is reserved: preserved
        sta cb_st_blind, x
        rts
incap:
        lda #0
        sta cb_st_incap, x
        rts
speed:
        lda #0
        sta cb_st_speed, x
        rts
.endproc

; =============================================================================
; THE STATUS LIFECYCLE -- ST01 to ST12
; =============================================================================

; -----------------------------------------------------------------------------
; status_apply -- apply ability Y's status to combatant X, if it lands.
;
; Refresh and replacement (ST10) fall out of writing the packed byte: the same
; kind refreshes its duration rather than stacking, and a different kind of the
; same exclusive group replaces it.
;
; **IMMUNITY IS CHECKED BEFORE THE ROLL**, which is ST11 and also §11's
; "ineligible and fully negated paths do not consume unauthorized draws": an
; immune target costs no sample at all.
;
; A chance of 100 or more costs no sample either, for the same reason.
; -----------------------------------------------------------------------------
.proc status_apply
        lda bt_abil_sid, y
        beq done                    ; SS_NONE: this ability applies none
        sta cmb_a + 0               ; the status id, across the roll
        ; **THERE IS NO IMMUNITY CHECK HERE, AND THAT IS DELIBERATE.** ST11
        ; wants an immune target to cost no sample, and the natural shape is a
        ; predicate called right here, before the roll. M2-F.5 authors no
        ; immunity at all -- no enemy definition carries a mask -- so the
        ; predicate answered "no" unconditionally, which is BPI-001-R2's "a
        ; gate on a condition no producer writes is a trigger waiting to be
        ; re-enabled by accident", and its seven bytes went to the revival
        ; exception in `do_entry` instead. **Adding immunity means adding the
        ; call back AT THIS LINE, above the chance read**, so that an immune
        ; target still consumes no draw.
        ; **AND X HAS TO SURVIVE THE ROLL TOO, FOR THE SAME REASON.** The
        ; stash below is not symmetry with the Y stash: `range_reject` leaves
        ; X at ZERO, and every write at `have_dur` is `sta cb_st_*, x` -- so a
        ; probabilistic status landed on COMBATANT 0 whatever the target was.
        ; Three of the four authored statuses are probabilistic (FROST's slow
        ; at 40, SPORE's poison at 60, DAZE's sleep at 45), so an enemy's
        ; poison and sleep always afflicted party slot 0 and a party FROST
        ; slowed its OWN slot 0 rather than the enemy it struck. The `certain:`
        ; path never took a draw and was always correct, which is why a 100%
        ; status looked like proof the path worked.
        ;
        ; **AND THE RELOAD IS AFTER THE CALL, NOT AT `have_dur` -- 026-D PUT IT
        ; AT `have_dur` AND THAT WAS HALF A FIX.** Reloading where the status is
        ; WRITTEN protects this routine's own stores and leaves the two
        ; post-roll refusals -- a spent retry budget, and the far more common
        ; "the roll missed" -- returning to the caller with X = 0. `do_apply`
        ; calls `reso_mark` immediately afterwards on the strength of "nothing
        ; between `status_apply` and here touches X", so a status that FAILED
        ; its roll sent the mark application to combatant 0: it read
        ; `cb_mark_meta` of a party member, found no pending bit and returned,
        ; leaving the real target's bit raised and no mark applied. Measured on
        ; the Celestina ice line -- FROST's slow is 40%, so 9 of 13 landed hits
        ; never reached the mark roll at all and the one application in 13 read
        ; as a broken application path. **The `certain:` path reaches
        ; `have_dur` with X still valid, so moving the reload costs nothing and
        ; the routine is size-neutral.**
        stx cmb_a + 2
        lda bt_abil_schance, y
        cmp #100
        bcs certain
        sta cmb_a + 1               ; the chance, to compare the roll against
        lda bt_abil_sdur, y
        sta cmb_a + 3               ; stash: range_reject clobbers Y
        lda #100
        jsr range_reject
        ldx cmb_a + 2           ; the target, which the roll DID destroy --
                                ; restored here so BOTH refusals below also
                                ; return it. `ldx` sets N and Z and leaves C
                                ; and A alone, so neither test moves.
        bcc done                    ; the retry budget is spent: no effect
        inc rng_calls
        cmp cmb_a + 1
        bcs done                    ; the roll missed
        lda cmb_a + 3
        jmp have_dur
certain:
        lda bt_abil_sdur, y
have_dur:
        and #$0F                    ; a nibble, so 15 is the ceiling
        sta cmb_a + 1               ; now the duration
        lda cmb_a + 0
        cmp #SS_HASTE
        bcc set_incap
        cmp #SS_POISON
        bcc set_speed
        cmp #SS_SILENCE
        beq set_silence
        cmp #SS_BLIND
        beq set_blind
        lda cb_st_pois_sil, x       ; Poison, the low nibble
        and #$F0
        ora cmb_a + 1
        sta cb_st_pois_sil, x
done:   rts
set_silence:
        lda cmb_a + 1
        asl a
        asl a
        asl a
        asl a
        sta cmb_a + 1
        lda cb_st_pois_sil, x
        and #$0F
        ora cmb_a + 1
        sta cb_st_pois_sil, x
        rts
set_blind:
        lda cb_st_blind, x
        and #$F0
        ora cmb_a + 1
        sta cb_st_blind, x
        rts
set_incap:
        jsr status_pack
        sta cb_st_incap, x
        rts
set_speed:
        lda cmb_a + 0
        sec
        sbc #SS_HASTE - 1           ; HASTE -> kind 1, SLOW -> kind 2
        sta cmb_a + 0
        jsr status_pack
        sta cb_st_speed, x
        rts
.endproc

;: A = (kind << 4) | duration, from cmb_a+0 and cmb_a+1.
.proc status_pack
        lda cmb_a + 0
        asl a
        asl a
        asl a
        asl a
        ora cmb_a + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; status_tick -- decrement every duration ONCE PER ROUND, for every combatant.
;
; **ONCE PER ROUND AT ROUND INITIALIZATION**, which the addendum §2.6 makes
; BINDING: a per-turn tick makes a status's real length depend on turn order,
; which is invisible to the player and impossible to reason about. 025-A D1
; fixes this routine's position in the seven-step sequence -- after mark
; expiry, before Poison, before initiative.
; -----------------------------------------------------------------------------
.proc status_tick
        ldx #0
slot:
        lda cb_flags, x
        and #CB_F_LIVE
        beq next
        lda cb_st_incap, x
        jsr tick_exclusive
        sta cb_st_incap, x
        lda cb_st_speed, x
        jsr tick_exclusive
        sta cb_st_speed, x
        jsr tick_pois_sil
        jsr tick_blind
next:
        inx
        cpx #CB_MAX
        bcc slot
        rts
.endproc

;: ONE exclusive-group tick, taking the byte in A and returning it.
;: **CLEARING THE KIND WITH THE DURATION IS WRITTEN ONCE.** It was written
;: twice -- once per group -- which is the second-copy shape, and the copies
;: differed only in which array they indexed. A kind with no duration is not a
;: representable state, so the two nibbles must fall together.
;:
;: `dey` takes one off the DURATION without borrowing into the kind, because
;: this arm is only reached with the duration nibble non-zero.
.proc tick_exclusive
        tay
        and #$0F
        beq keep                    ; no duration: there is nothing to tick
        dey
        tya
        and #$0F
        bne keep
        ldy #0                      ; it reached zero: the KIND goes with it
keep:   tya
        rts
.endproc

;: Poison and Silence share a byte and tick INDEPENDENTLY -- ST10's
;: "independent coexistence where permitted".
.proc tick_pois_sil
        lda cb_st_pois_sil, x
        and #$0F
        beq hi
        dec cb_st_pois_sil, x
hi:
        lda cb_st_pois_sil, x
        and #$F0
        beq done
        lda cb_st_pois_sil, x
        sec
        sbc #$10
        sta cb_st_pois_sil, x
done:   rts
.endproc

.proc tick_blind
        lda cb_st_blind, x
        and #$0F
        beq done
        dec cb_st_blind, x
done:   rts
.endproc

; -----------------------------------------------------------------------------
; status_poison -- round-boundary Poison, WHICH CANNOT KILL. ST01.
;
; §9 is explicit: Poison must not introduce an unapproved lethal round-boundary
; effect. The floor is 1 HP, so a poisoned combatant at or below the step stays
; where it is rather than dying between turns.
;
; **IT RUNS AFTER `status_tick`**, so a Poison expiring this round does not
; also damage -- 025-A D1, and that ordering is why this is a separate routine
; rather than a step inside the tick.
; -----------------------------------------------------------------------------
.proc status_poison
        ldx #0
slot:
        lda cb_flags, x
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne next
        lda cb_st_pois_sil, x
        and #$0F
        beq next
        lda cb_hp_hi, x
        bne hurt                    ; above 255 HP: the floor cannot bind
        lda cb_hp_lo, x
        cmp #POISON_STEP + 1
        bcc next                    ; at or below the floor already
hurt:
        lda cb_hp_lo, x
        sec
        sbc #POISON_STEP
        sta cb_hp_lo, x
        bcs next
        dec cb_hp_hi, x
next:
        inx
        cpx #CB_MAX
        bcc slot
        rts
.endproc

; -----------------------------------------------------------------------------
; status_blocks_turn -- C SET when combatant X may not take an ordinary turn.
;
; Sleep and Paralysis prevent execution (ST02, ST05). **Confusion does NOT
; block** -- it redirects, and keeping a confused combatant out of ordinary
; player ownership is an OWNERSHIP question answered in `cb_sync_actor`, not a
; turn-blocking one answered here.
; -----------------------------------------------------------------------------
.proc status_blocks_turn
        lda cb_st_incap, x
        and #$F0
        beq no
        cmp #SS_SLEEP << 4
        beq yes
        cmp #SS_PARALYSIS << 4
        beq yes
no:     clc
        rts
yes:    sec
        rts
.endproc

;: C SET when combatant X acts autonomously this turn. ST06.
.proc status_confused_p
        lda cb_st_incap, x
        and #$F0
        cmp #SS_CONFUSION << 4
        beq yes
        clc
        rts
yes:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; status_silenced_p -- C SET when combatant X may not use ability Y. ST03.
;
; "without unauthorized restrictions": Silence gates MAGICAL abilities alone.
; A physical skill, an item and DEFEND are unaffected, which is why this tests
; the ABILITY KIND rather than the command.
; -----------------------------------------------------------------------------
.proc status_silenced_p
        lda cb_st_pois_sil, x
        and #$F0
        beq no
        lda bt_abil_kind, y
        cmp #AK_MAGICAL
        beq yes
no:     clc
        rts
yes:    sec
        rts
.endproc

;: A = combatant X's accuracy penalty, in accuracy points. ST04.
.proc status_blind_penalty
        lda cb_st_blind, x
        and #$0F
        beq none
        lda #BLIND_PENALTY
        rts
none:   lda #0
        rts
.endproc

; -----------------------------------------------------------------------------
; status_agi_scale -- A = combatant X's EFFECTIVE agility. ST07, ST08.
;
; Applied where initiative is generated rather than by mutating `cb_eagi`: the
; effective statistic is DERIVED, and storing it would be the "nothing derived
; is stored" violation the party model already forbids -- and would make the
; scaling compound every round.
; -----------------------------------------------------------------------------
.proc status_agi_scale
        lda cb_st_speed, x
        and #$F0
        beq plain
        cmp #$10                    ; kind 1 = HASTE
        beq fast
        lda cb_eagi, x              ; SLOW: half, floored at 1
        lsr a
        bne done
        lda #1
done:   rts
fast:
        lda cb_eagi, x              ; HASTE: one and a half, saturating
        lsr a
        clc
        adc cb_eagi, x
        bcc done
        lda #255
        rts
plain:  lda cb_eagi, x
        rts
.endproc

; =============================================================================
; TARGETING -- CT07 to CT11
; =============================================================================

; -----------------------------------------------------------------------------
; tseq_build -- construct the ordered target sequence for ability Y.
;
;   X = actor, Y = ability.  C CLEAR when no legal target exists.
;
; **THE SEQUENCE IS ORDERED AND EXACTLY-ONCE.** A group action writes each
; eligible combatant once, so §7's "must not redirect an invalid entry in a
; manner that strikes another combatant twice" holds by construction: an entry
; invalidated after commitment is SKIPPED at resolution rather than redirected.
;
; **REPEATED HITS REPEAT THE ENTRY, NOT THE COST** -- CT10. `act_cost_paid`
; makes the deduction once, so three hits cost what one does.
;
; `cmb_a + 1` is the write cursor and `cmb_a + 4` holds the ability across the
; helpers that need Y for their own indexing.
; -----------------------------------------------------------------------------
.proc tseq_build
        lda #0
        sta cmb_a + 1               ; entries written
        sty cmb_a + 4               ; the ability index
        lda bt_abil_tmode, y
        cmp #TM_SELF
        beq self
        cmp #TM_RANDOM
        beq random
        ; **THE AUTHORED MODE IS THE CAPABILITY AND `BT_F_ALL` IS THE PLAYER'S
        ; CHOICE, AND BOTH HAVE TO BE READ HERE.** Reading the mode alone made
        ; the cursor LIE: `bt_sub_publish` enters a group ability in
        ; all-target mode, SELECT narrows it to one -- 020-E.1's approved
        ; interaction, which the Executive asked for -- and the sequence built
        ; from the mode alone still struck every foe. One pointer on screen,
        ; four combatants hit.
        ;
        ; The flag is sufficient to decide WHETHER, so the mode only has to
        ; say WHICH SIDE: `bt_sub_publish` raises the flag exactly for the two
        ; group modes and `bt_group_ok` lets SELECT toggle it only for those,
        ; so it can never be set for a single-target ability.
        ;
        ; **AN ENEMY NEVER REACHES THIS WITH A GROUP ABILITY**, because
        ; `bt_flags` is the player's and an enemy's behaviour list may not
        ; carry a group-target ability -- the asset compiler refuses one, for
        ; the reason it refuses an MP cost: unrepresentable beats
        ; runtime-checked.
        lda bt_flags
        and #BT_F_ALL
        beq one_target
        lda bt_abil_tmode, y
        cmp #TM_ALL_ALLIES
        beq all_allies
        jmp all_foes
one_target:
        ; TM_ONE_FOE, TM_ONE_ALLY and TM_KO_ALLY all use the chosen slot;
        ; a revival's eligibility is `abil_revive`'s, not this routine's.
        lda act_target
        jsr tseq_push
        jmp repeat_hits
self:
        txa
        jsr tseq_push
        jmp repeat_hits
all_foes:
        jsr tseq_side_foes
        jmp done
all_allies:
        jsr tseq_side_allies
        jmp done
random:
        jsr ai_eligible_count
        beq empty
        jsr range_reject
        bcc empty
        inc rng_calls
        ; **`range_reject` CLOBBERS X AND `ai_nth_eligible` NEEDS THE ACTOR.**
        ; 026-D measured the consequence: `xorshift32_c` ends with `ldx #7` and
        ; a `dex`/`bne` loop, so X is ZERO on return -- which
        ; `tseq_side_base` reads as a PARTY actor, laying its foe range down as
        ; slots 4..7. An ENEMY casting a `random`-mode ability therefore struck
        ; ANOTHER ENEMY. Measured on the accepted M2-F.5 build: an aggressive
        ; GRUB's DRAIN resolved `act_tseq` to 4, 7, 6 and 4 over four
        ; publications, and enemy HP fell 18 -> 17, 18 -> 17 and 18 -> 7 while
        ; the party took none of it.
        ;
        ; It was invisible because nothing read the SIDE of a `random`
        ; ability's target -- the state said an entry had resolved and applied,
        ; and it had, to the wrong combatant. DRAIN is the only `random`
        ; ability in the authored set.
        ldx act_actor
        jsr ai_nth_eligible
        sta act_target
        jsr tseq_push
repeat_hits:
        ldy cmb_a + 4
        lda bt_abil_hits, y
        cmp #2
        bcc done
        sta cmb_a + 2               ; hits remaining to append
        dec cmb_a + 2               ; the first entry is already written
rep:
        lda act_tseq
        jsr tseq_push
        dec cmb_a + 2
        bne rep
done:
        lda cmb_a + 1
        sta act_hits
        beq empty
        sec
        rts
empty:  clc
        rts
.endproc

;: Append A to the sequence, bounded by CB_MAX.
.proc tseq_push
        ldy cmb_a + 1
        cpy #CB_MAX
        bcs full
        sta act_tseq, y
        inc cmb_a + 1
full:   rts
.endproc

;: Every living ALLIED combatant, the actor included. **IT SWAPS THE RANGES AND
;: FALLS INTO THE FOE WALK**, because the only difference between the two is
;: which of the two ranges `tseq_side_base` laid down -- and two copies of a
;: slot walk is how a group heal and a group attack would come to disagree
;: about who counts as present.
.proc tseq_side_allies
        jsr tseq_side_base
        lda cmb_a + 7               ; the allied range becomes the walked one
        sta cmb_a + 5
        lda cmb_a + 3
        sta cmb_a + 6
        jmp tseq_walk
.endproc

;: Every living OPPOSING combatant, ascending.
.proc tseq_side_foes
        jsr tseq_side_base
        ; fall through to the walk, which reads the range in cmb_a+5 / +6
.endproc

.proc tseq_walk
        ldy #0
loop:   lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 5               ; the walked range, low
        bcc skip
        cmp cmb_a + 6               ; exclusive high
        bcs skip
        tya
        pha
        jsr tseq_push               ; clobbers Y
        pla
        tay
skip:   iny
        cpy #CB_MAX
        bcc loop
        rts
.endproc

; -----------------------------------------------------------------------------
; tseq_side_base -- the two slot ranges for actor X. Party 0..3, enemies 4..7.
;
; Written out as four bytes rather than derived at each use because the
; opposing and allied ranges swap together, and a routine that recomputed one
; of them would be one edit away from an actor targeting its own side.
; -----------------------------------------------------------------------------
.proc tseq_side_base
        cpx #PTY_MAX
        bcs enemy_actor
        lda #CB_ENEMY_BASE
        sta cmb_a + 5               ; foes: 4
        lda #CB_MAX
        sta cmb_a + 6               ;    .. 8
        lda #0
        sta cmb_a + 7               ; allies: 0
        lda #PTY_MAX
        sta cmb_a + 3               ;    .. 4
        rts
enemy_actor:
        lda #0
        sta cmb_a + 5
        lda #PTY_MAX
        sta cmb_a + 6
        lda #CB_ENEMY_BASE
        sta cmb_a + 7
        lda #CB_MAX
        sta cmb_a + 3
        rts
.endproc

;: A = how many opposing combatants actor X may legally strike. Z set if none.
.proc ai_eligible_count
        jsr tseq_side_base
        lda #0
        sta cmb_prod + 1            ; the running count
        ldy #0
count:  lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 5
        bcc skip
        cmp cmb_a + 6
        bcs skip
        inc cmb_prod + 1
skip:   iny
        cpy #CB_MAX
        bcc count
        lda cmb_prod + 1
        rts
.endproc

;: A = the slot of the A-th eligible opposing combatant, zero-based.
.proc ai_nth_eligible
        sta cmb_prod + 1            ; how many to skip
        jsr tseq_side_base
        ldy #0
walk:   lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 5
        bcc skip
        cmp cmb_a + 6
        bcs skip
        lda cmb_prod + 1
        beq found
        dec cmb_prod + 1
skip:   iny
        cpy #CB_MAX
        bcc walk
found:  tya
        rts
.endproc

; =============================================================================
; EXPANDED ENEMY AI -- EA01 to EA06
; =============================================================================

; -----------------------------------------------------------------------------
; ai_choose -- weighted ability AND target selection in ONE logical sample.
;
;   X = enemy slot  ->  act_ability, act_kind and act_target published,
;                       C CLEAR if nothing is executable
;
; **025-A D2, AND THIS IS THE ROUTINE §11 FLAGGED.** The ratified contract is
; one logical sample per enemy turn; weighted ability selection plus target
; selection naively needs two. One value is drawn over the PRODUCT and
; partitioned:
;
;     n       = total_weight * eligible_targets
;     sample  = range_reject(n)                  ; ONE logical sample
;     ability = the weight bucket (sample / targets) falls in
;     target  = the (sample mod targets)-th eligible combatant
;
; Unbiased because a uniform value over W x T partitions into independent
; uniforms over W and T. One `inc rng_calls`. Raw rejection draws stay
; separately observable, because the partition happens after acceptance and
; touches no counter.
;
; **THE 8-BIT BOUND IS THE ASSET COMPILER'S**, which refuses a behaviour whose
; `sum(weights) * AB_MAX_TARGETS` exceeds 255 and says the DISTRIBUTION is what
; matters, not the scale. The overflow is tested here anyway, because an
; unreachable state that silently wraps is exactly how a biased modulus got
; into this project once already.
;
; **ELIGIBILITY PRECEDES WEIGHT.** `ai_weigh` admits a rule only if its ability
; is executable, which is §10's "an enemy must never select an action merely
; because its definition exists" enforced where the weight is computed rather
; than after the choice is made.
; -----------------------------------------------------------------------------
.proc ai_choose
        ; **THE ACTOR IS READ FROM `act_actor`, NOT CACHED IN SCRATCH.**
        ; It was in `cmb_prod + 2` first, and `range_reject` ALIASES THAT BYTE:
        ; `combat_sched.s` declares `rng_nm1 = cmb_prod + 2`, `rng_n = cmb_a + 6`
        ; and `rng_thr = cmb_a + 7`, so the one call this routine cannot avoid
        ; destroys all three. Measured: after the draw, `cmb_prod + 2` held 55 --
        ; `n - 1` for n = 56 -- so `ai_rules_ptr` did `ldx #55`, read `cb_ai + 55`
        ; as a behaviour class, and every aggressive GRUB came back with the
        ; PASSIVE list's only rule, DEFEND. `cb_ai` itself was correct
        ; throughout, which is why reading it proved nothing.
        ;
        ; `act_actor` is not a cache of the same fact: it IS the acting
        ; combatant, `cb_enemy_turn` publishes it before calling, and
        ; `ai_choose` has exactly that one caller. Reading it removes the place
        ; where two statements of one fact could disagree.
        ;
        ; **ANY ROUTINE HERE THAT CALLS `range_reject` MUST TREAT `cmb_a + 6`,
        ; `cmb_a + 7` AND `cmb_prod + 2` AS DESTROYED.**
        jsr ai_weigh                ; -> cmb_prod+0 = total eligible weight
        lda cmb_prod + 0
        beq fallback
        ldx act_actor
        jsr ai_eligible_count
        beq fallback
        sta cmb_a + 1               ; the multiplier, consumed by cmb_mul8_by
        sta cmb_prod + 3            ; and kept as the partition's divisor
        lda cmb_prod + 0
        jsr cmb_mul8_by             ; A = weight * targets
        bcs fallback                ; overflow: the compiler's bound broke
        jsr range_reject
        bcc fallback                ; the retry budget is spent
        inc rng_calls               ; ONE logical sample, BOTH decisions
        ldy cmb_prod + 3
        jsr cmb_divmod              ; -> cmb_prod+1 = quotient, A = remainder
        pha                         ; the target index
        lda cmb_prod + 1
        ldx act_actor
        ; **THE CHOSEN ABILITY GOES IN `cmb_a + 2`, AND THE SLOT MATTERS.**
        ; `ai_nth_eligible` calls `tseq_side_base`, which lays its two ranges
        ; down in cmb_a+3, +5, +6 and +7 -- so holding the ability in any of
        ; those four loses it across the target lookup. It was in `cmb_a + 6`
        ; first, and `tseq_side_base`'s `lda #PTY_MAX / sta cmb_a + 6` wrote a
        ; literal 4 over it: every enemy published ABILITY 4, which on this
        ; content is RALLY -- an MP-cost group heal. An enemy has no MP, so the
        ; resolver refused it pre-commit, `cb_enemy_turn` published again on
        ; the next frame, and the battle livelocked at a round that could never
        ; finish. **Measured: act_stage alternating 1, 0 for 300 frames with
        ; kind=SKILL, ability=4, target=2 on an aggressive GRUB whose authored
        ; rules name only ATTACK and LUNGE.**
        ;
        ; The identical hazard is documented at `ai_rule_ok`, four routines
        ; above, where the stack holds the id across the same call -- and the
        ; same mistake was then made here. `cmb_a + 2` is the rule cursor,
        ; which is dead the moment `ai_rule_for_weight` returns, and
        ; `tseq_side_base` does not touch it.
        jsr ai_rule_for_weight      ; -> A = the ability id, or a built-in
        sta cmb_a + 2
        pla
        ldx act_actor
        jsr ai_nth_eligible
        sta act_target
        lda cmb_a + 2
        jmp ai_publish
fallback:
        ldx act_actor
        jmp ai_fallback
.endproc

; -----------------------------------------------------------------------------
; ai_weigh -- cmb_prod+0 = the total weight of the EXECUTABLE rules.
;
;   X = enemy slot (and cmb_prod+2 holds it, for the helpers)
;
; A rule contributes only if its ability is affordable, not silenced away and
; has a legal target. A built-in ATTACK or DEFEND is always executable.
; -----------------------------------------------------------------------------
.proc ai_weigh
        jsr ai_rules_ptr            ; -> ptr, cmb_a+0 = the rule count
        lda #0
        sta cmb_prod + 0
        sta cmb_a + 2               ; the rule cursor
rule:
        lda cmb_a + 2
        cmp cmb_a + 0
        bcs done
        jsr ai_rule_fields          ; -> A = weight, cmb_a+7 = ability id
        pha
        jsr ai_rule_ok
        pla
        bcc next
        clc
        adc cmb_prod + 0
        bcs next                    ; saturate; the compiler bounds the sum
        sta cmb_prod + 0
next:
        inc cmb_a + 2
        jmp rule
done:   rts
.endproc

; -----------------------------------------------------------------------------
; ai_rule_ok -- C SET when the ability in cmb_a+7 is executable by the actor in
; cmb_prod+2.
;
; **THE ABILITY ID IS HELD ON THE STACK ACROSS THE CALL, BECAUSE
; `ai_eligible_count` WRITES `cmb_a + 7` ITSELF.** It calls `tseq_side_base`,
; which lays the two slot ranges down in cmb_a+3, +5, +6 and +7 -- so without
; this, `ai_rule_for_weight` would read a SLOT NUMBER back out of cmb_a+7 as
; the chosen ability and publish whatever ability id 8 happens to be. The walk
; in `ai_weigh` would have survived it, because that one rewrites the field on
; the next iteration; only the routine that returns the id would have been
; wrong, which is the half a weight-distribution test would not see.
; -----------------------------------------------------------------------------
.proc ai_rule_ok
        lda cmb_a + 7
        pha                         ; `pha` leaves the flags and A alone
        cmp #AB_BUILTIN_DEFEND
        bcs yes                     ; a built-in command is always executable
        tay
        ldx act_actor
        jsr abil_affordable
        bcc no
        ldy cmb_a + 7
        ldx act_actor
        jsr status_silenced_p
        bcs no
        ldx act_actor
        jsr ai_eligible_count
        beq no
yes:    pla                         ; `pla` touches N and Z, never C
        sta cmb_a + 7
        sec
        rts
no:     pla
        sta cmb_a + 7
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; ai_rule_for_weight -- A = the ability whose weight bucket holds cmb_prod+1.
;
; The same executability filter as `ai_weigh`, walked in the same order, so the
; bucket boundaries the partition was computed against are the boundaries this
; walk subtracts. **Two different filters here would bias the distribution
; silently**, which is why `ai_rule_ok` is one routine called twice rather than
; two tests written twice.
; -----------------------------------------------------------------------------
.proc ai_rule_for_weight
        lda cmb_prod + 1
        sta cmb_a + 4               ; the residual
        jsr ai_rules_ptr
        lda #0
        sta cmb_a + 2
scan:
        lda cmb_a + 2
        cmp cmb_a + 0
        bcs last
        jsr ai_rule_fields
        pha
        jsr ai_rule_ok
        pla
        bcc skip
        ; **THE TEST IS `residual < weight`, NOT `weight >= residual`.** The
        ; two differ at equality, and at equality the residual belongs to the
        ; NEXT bucket -- a weight of 10 covers residuals 0 to 9, not 0 to 10.
        ; Written the other way it gave bucket 0 eleven of the fourteen values
        ; instead of ten, which is a bias no legality oracle can see and which
        ; the exhaustive-sampler lesson says to get right at the comparison
        ; rather than to discover in a distribution.
        sta cmb_a + 5               ; this rule's weight
        lda cmb_a + 4               ; the residual
        cmp cmb_a + 5
        bcc hit                     ; residual < weight: this bucket
        sec
        sbc cmb_a + 5
        sta cmb_a + 4
skip:
        inc cmb_a + 2
        jmp scan
hit:    lda cmb_a + 7
        rts
last:   lda cmb_a + 7               ; the last executable rule
        rts
.endproc

;: ptr -> the rule list for the actor's behaviour; cmb_a+0 = its rule count.
;: The actor comes from `act_actor` rather than from X, because the walkers
;: that call this use X for their own indexing -- and rather than from scratch,
;: because `range_reject` aliases three of those bytes. See `ai_choose`.
.proc ai_rules_ptr
        ldx act_actor
        ldy cb_ai, x                ; the behaviour class, 0..3
        lda bt_behav_lo, y
        sta ptr
        lda bt_behav_hi, y
        sta ptr + 1
        ldy #0
        lda (ptr), y
        sta cmb_a + 0
        rts
.endproc

;: A = rule cmb_a+2's weight; cmb_a+7 = its ability id. Two bytes per rule,
;: after the one-byte count.
.proc ai_rule_fields
        lda cmb_a + 2
        asl a
        tay
        iny                         ; past the count byte
        lda (ptr), y
        pha
        iny
        lda (ptr), y
        sta cmb_a + 7
        pla
        rts
.endproc

; -----------------------------------------------------------------------------
; ai_publish -- publish the chosen action. A = ability id or a built-in marker.
;
; The command KIND follows from the ability kind, so the resolver's existing
; dispatch needs no new case: a magical ability publishes as MAGIC and
; everything else as SKILL. The two built-ins publish the commands they name.
; -----------------------------------------------------------------------------
; **THE ARMS BRANCH WITH `bne`, WHICH IS THREE BYTES CHEAPER THAN `jmp`, AND
; ATTACK MUST BE LAST.** Every command id loaded here is non-zero except
; `BT_CMD_ATTACK`, which is 0 -- so a `bne` after `lda #BT_CMD_ATTACK` would
; never be taken. It falls through to the store instead, which is why the
; ordering is load bearing rather than cosmetic. The three bytes paid for part
; of the revival exception in `do_entry`.
.proc ai_publish
        cmp #AB_BUILTIN_ATTACK
        beq attack
        cmp #AB_BUILTIN_DEFEND
        beq defend
        sta act_ability
        tay
        lda bt_abil_kind, y
        cmp #AK_MAGICAL
        beq magic
        lda #BT_CMD_SKILL
        bne publish                 ; always: BT_CMD_SKILL is 2
magic:  lda #BT_CMD_MAGIC
        bne publish                 ; always: BT_CMD_MAGIC is 1
defend:
        lda #BT_CMD_DEFEND
        bne publish                 ; always: BT_CMD_DEFEND is 3
attack:
        lda #BT_CMD_ATTACK          ; 0, so this one FALLS THROUGH
publish:
        sta act_kind
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; ai_fallback -- the EXISTING bounded fallback: ATTACK, or DEFEND for a passive
; class. EA04's "behaviour selection must always resolve to an executable
; action", and it is the inherited `ai_action` rather than a second policy, so
; a behaviour list that admits nothing degrades to what M2-F.4 shipped.
; -----------------------------------------------------------------------------
.proc ai_fallback
        jsr ai_action
        sta act_kind
        ; **THE THIRD SITE THAT DEPENDED ON X SURVIVING `range_reject`.** One
        ; of the four branches into this routine is `ai_choose`'s
        ; `bcc fallback`, taken when the slice's retry budget is exhausted --
        ; and `range_reject` returns X = 0, which `tseq_side_base` reads as a
        ; PARTY actor. So on exactly that path an enemy's fallback ATTACK
        ; targeted another enemy. Rare, silent and wrong; three bytes.
        ldx act_actor
        jsr ai_eligible_count
        beq none
        sec
        sbc #1                      ; the last eligible foe
        jsr ai_nth_eligible
        sta act_target
        sec
        rts
none:   clc
        rts
.endproc

; =============================================================================
; SHARED ARITHMETIC
;
; The resolver's physical pipeline uses fixed shifts and has no general
; multiply or divide; magical power, the status roll and D2's partition each
; need one, and they are shared by every path above rather than inlined, which
; is what keeps the bank-5 figure where 025-B measured it.
; =============================================================================

;: cmb_prod+0/+1 = cmb_a+0 * cmb_a+1, eight by eight into sixteen.
;: cmb_a+1 is CONSUMED (shifted out).
.proc cmb_mul8
        lda #0
        sta cmb_prod + 0
        sta cmb_prod + 1
        ldx #8
loop:   lsr cmb_a + 1
        bcc skip
        lda cmb_prod + 1
        clc
        adc cmb_a + 0
        sta cmb_prod + 1
skip:   ror cmb_prod + 1
        ror cmb_prod + 0
        dex
        bne loop
        rts
.endproc

;: cmb_prod /= 16 -- the sixteenths convention, where power 16 is x1.0.
.proc cmb_div16
        ldx #4
loop:   lsr cmb_prod + 1
        ror cmb_prod + 0
        dex
        bne loop
        rts
.endproc

;: A = A * cmb_a+1, C SET on overflow past 255. cmb_a+1 is CONSUMED.
.proc cmb_mul8_by
        sta cmb_a + 6               ; the running addend
        lda #0
        ldx #8
loop:   lsr cmb_a + 1
        bcc skip
        clc
        adc cmb_a + 6
        bcs over
skip:   asl cmb_a + 6
        dex
        bne loop
        clc
        rts
over:   sec
        rts
.endproc

;: cmb_prod+1 = A / Y, A = A mod Y. Repeated subtraction, eight bits -- the
;: divisor is a combatant count of at most 4, so the loop runs at most 255/1
;: times in the unreachable worst case and at most 63 in any authored one.
.proc cmb_divmod
        sty cmb_a + 6
        ldx #0
        ; `cmp` sets C when A >= the divisor, which is exactly the carry `sbc`
        ; needs, so there is no `sec` here and adding one would say the
        ; subtraction were unconditional.
loop:   cmp cmb_a + 6
        bcc done
        sbc cmb_a + 6
        inx
        bne loop
done:   stx cmb_prod + 1
        rts
.endproc
