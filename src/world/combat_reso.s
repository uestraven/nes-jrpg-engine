; -----------------------------------------------------------------------------
; combat_reso.s -- M2-F.6 Resonance: marks, evaluation, reactions and expiry.
;
; **026-B FEASIBILITY. NOT A PRODUCTION CANDIDATE.** This module is linked only
; by `make resonance-feasibility`; the ordinary `make world` does not see it and
; must continue to produce the accepted M2-F.5 artifact byte for byte. 026-C
; adopts it into `WORLD_OWN` if and only if Headquarters authorizes the measured
; resources, exactly as 025-C adopted `combat_abil.s` after 025-B.
;
; **IN BANK 5, WITH THE REST OF COMBAT EXECUTION.** Reached only through the
; resolver and the scheduler, never from inside the streamer and never from the
; NMI, per invariant 11 and the far-call convention.
;
; -----------------------------------------------------------------------------
; THE STATE, AND WHY IT COSTS NO NEW RAM
;
; `cb_mark` and `cb_mark_meta` were reserved by M2-F.1 and have been write-only
; ever since -- 026-A's census: two writes and zero reads, one write and zero
; reads. This module is the first reader of either, which means their lifecycle
; has never been proven. **A write-only byte's lifecycle is an assumption until
; something reads it** -- `bt_mark`, `bt_ehit`, `BT_F_CURSOR` and `anm_shake`
; all taught that here -- so nothing below trusts the existing initialization;
; every field this module reads is asserted by a test.
;
;   cb_mark[s]      the active mark's TYPE, 1 .. BT_MARK_COUNT, or CB_NO_MARK.
;                   **CB_NO_MARK IS $FF AND NOT ZERO.** Four separate defects
;                   in this project came from a byte that names something being
;                   "cleared" to zero, which names item zero rather than none.
;
;   cb_mark_meta[s] PACKED, and the packing is what makes creator identity
;                   free:
;
;                       bits 0-2   the CREATOR's combatant slot, 0 .. 7
;                       bits 3-4   the round of application, modulo 4
;                       bits 5-6   unused
;                       bit  7     MARK APPLICATION PENDING (see below)
;
;                   R05 and R19 require a creator identity that M2-F.5 stores
;                   nowhere. Eight more overlay bytes would be the obvious
;                   answer, and the overlay's 42 spare bytes are PROTECTED, so
;                   they need the same authorization as any other draw. CB_MAX
;                   is 8, which is three bits; the round needs two; so both fit
;                   in a byte that is already allocated and already cleared per
;                   battle. The cost is the mask-and-shift arithmetic in
;                   `reso_pack` and `reso_creator`, which 026-B measures rather
;                   than estimates.
;
; **WHY THE ROUND IS MODULO 4 AND NOT A PARITY BIT.** `ram_world.s` has said
; "mark expiry reads it modulo 4" since the field was reserved, and two bits are
; strictly safer than one: with one bit the sweep can only ask "is this the
; other parity", which an age of 1 and an age of 3 both satisfy, so a mark that
; somehow outlived its boundary would live for ever. Two bits let the sweep
; compute an AGE and expire anything at least two rounds old, which is
; self-correcting. `cb_round` is one byte and `inc` wraps at 256; the age is a
; MASKED difference, so the wrap is not a special case -- modular subtraction is
; exact in any modulus dividing 256. That is the "round-counter wraparound"
; negative control's subject.
;
; **BIT 7 IS A DELIBERATE OVERLOAD AND THE RESOLUTION ORDER FORCED IT.** 026 §9
; puts the Resonance claim and the reaction BEFORE the primary HP mutation --
; the reaction scales the magnitude, so it has to -- and puts mark application
; AFTER the status rider. So the verdict reached in `reso_evaluate` has to
; survive `apply_hp`, the `bt_ehit` accumulation and `status_apply`, across
; which no register survives and during which `cmb_a` is not the caller's.
; `act_res_done` cannot carry it: that bit is set on ENTRY to the evaluation, so
; by the time `reso_mark` runs it reads "claimed", which is equally true of a
; second entry against the same target. One more overlay byte would carry it;
; bit 7 of a byte that belongs to the same combatant carries it for nothing, and
; it composes correctly with the two things that clear the field --
; `clear_volatile`'s zeroing and R19's KO clear. **A target killed by the very
; entry that claimed the evaluation therefore acquires no mark**, which is what
; R19 wants and which falls out of the overload rather than needing a test of
; its own.
;
; -----------------------------------------------------------------------------
; SCRATCH
;
; `cmb_a + 0 .. cmb_a + 2` and, inside `reso_bonus` only, `cmb_prod + 0 .. + 1`.
; **`range_reject` DESTROYS `cmb_a + 6`, `cmb_a + 7` AND `cmb_prod + 2`** --
; they are `rng_n`, `rng_thr` and `rng_nm1` -- which is how `ai_choose` handed
; every aggressive enemy the passive behaviour list. Nothing here keeps anything
; in those three, and the one value that must cross a draw rides the STACK, as
; `ai_rule_ok` does with its ability id.
;
; `range_reject` does not document register preservation, so X is pushed across
; it rather than assumed. Two bytes, and the stack is 23 of 256.
; -----------------------------------------------------------------------------

        .include "world.inc"

        .import range_reject, abil_current
        .import bt_abil_elem, bt_abil_mbase, bt_abil_react, bt_abil_rbonus
        .import bt_bit, bt_round_bits
;: **A MARK'S TYPE IS THE ABILITY'S AUTHORED ELEMENT, WHICH ALREADY EXISTS.**
;: `bt_abil_elem` has been emitted since 025-C and indexes `battle.json`'s own
;: `elements` list -- none, fire, ice, bolt, wind, earth, light, dark. So the
;: milestone adds THREE tables rather than four: whether an ability applies a
;: mark and at what base (`bt_abil_mbase`, zero meaning none), what element it
;: reacts to (`bt_abil_react`, zero meaning nothing), and the reaction's bonus.
;: R20's "combinations are resource-defined" is satisfied by the pair of
;: authored element names, and the presentation gets a per-type axis for free:
;: one sigil per element rather than one generic mark. Element 0 is `none` and
;: is therefore never a mark type, which is why zero can mean "no mark" in both
;: tables without a second sentinel.

        .segment "BANK05"

; ---- the packing ------------------------------------------------------------
RESO_CREATOR_MASK = $07         ; bits 0-2, CB_MAX = 8 slots
RESO_ROUND_MASK   = $18         ; bits 3-4
RESO_PENDING      = $80         ; bit 7

;: A mark applied in round N lasts through the end of round N + 1 (R02), so the
;: boundary that ENTERS N + 2 removes it. The sweep expires an age of two or
;: more, which is the self-correcting form; an age of three is unreachable and
;: is expired anyway rather than being allowed to persist.
RESO_MAX_AGE      = 2

;: **THE APPROVED PROVISIONAL PROBABILITY, 026 §7.** These are balance
;: parameters, not hardware facts, and final tuning is out of this milestone's
;: scope. They sit beside `ACC_BASE`, `CRIT_CAP` and `DMG_MIN` in spirit; 026-C
;: should move them to `world.inc` so a host test can read them, which is a
;: zero-byte change because constants occupy no space.
RESO_BASE_CAP       = 85
RESO_GROUP_PENALTY  = 20


; =============================================================================
; reso_expire -- THE ROUND BOUNDARY SWEEP. R02.
;
; Called from `do_init` AFTER the per-slot flag clear and BEFORE `status_tick`,
; which is where addendum §3.5 puts it: a mark expiring this round must not
; still be reactable, and the status lifecycle must not run between the two.
;
; Clobbers A, X, Y, cmb_a + 0, cmb_a + 1. Reads `cb_round`, which `do_init` has
; already incremented, so the sweep sees the round it is ENTERING.
; =============================================================================
        .export reso_expire
.proc reso_expire
        ; **THE ROUND IS KEPT WHERE THE PACKING PUTS IT, IN BITS 3-4**, so the
        ; age is computed without unpacking either operand: subtracting two
        ; multiples of eight and masking to those two bits is the identical
        ; modular subtraction, scaled by eight. Three `lsr a` cheaper, and the
        ; three bytes paid for `ai_fallback`'s X reload.
        lda cb_round
        asl a
        asl a
        asl a
        and #RESO_ROUND_MASK
        tay                     ; the round being entered, in bits 3-4.
                                ; **IN Y, NOT IN SCRATCH**: X is the slot and A
                                ; is the working byte, Y is free, and
                                ; `reso_clear_mark` clobbers only A -- four
                                ; bytes, which paid for `act_kind` joining the
                                ; cleared latches in `do_retire`.
        ldx #CB_MAX - 1
slot:
        lda cb_mark, x
        cmp #CB_NO_MARK
        beq next                ; no mark: nothing to age

        lda cb_mark_meta, x
        and #RESO_ROUND_MASK
        sta cmb_a + 1
        tya
        sec
        sbc cmb_a + 1
        and #RESO_ROUND_MASK    ; the age, scaled by eight
        cmp #RESO_MAX_AGE << 3
        bcc next                ; younger than two rounds: it survives

        ; EXPIRED. The creator metadata goes with the mark, which is R19's
        ; requirement applied to expiry as well as to death: a stale creator
        ; identity is exactly what lets a later reaction qualify against a mark
        ; nobody placed.
        jsr reso_clear_mark
next:
        dex
        bpl slot
        rts
.endproc


; =============================================================================
; reso_evaluate -- CLAIM THE EVALUATION AND QUALIFY A REACTION.
;                  R06, R07, R08, R09, R12, R13, R17.
;
;   X = this entry's target slot. PRESERVED.
;
; Called from `do_apply`'s damage arm, after `damage` has produced
; `act_dmg_lo/hi` and BEFORE `apply_hp` writes it -- the only place a reaction
; can scale the magnitude, and 026 §9's ordering.
;
; **A MISS OR A FULL NEGATION CANNOT REACH THIS**, which is R07 made structural
; rather than checked: `do_apply` returns at `finish` for
; `AF_MISSED | AF_NEGATED` before the damage arm exists at all.
;
; **AN ORDINARY ATTACK CANNOT REACH THE BODY**, which is R17: `abil_current`
; returns C clear for `BT_CMD_ATTACK`, so no mark is read, written or consumed
; and no evaluation is claimed. An ordinary attack is not a qualifying hit.
;
; Clobbers A, Y, cmb_a + 0 .. cmb_a + 2.
; =============================================================================
        .export reso_evaluate
.proc reso_evaluate
        jsr abil_current
        bcc done                ; R17
        lda bt_abil_react, y
        sta cmb_a + 0           ; the mark type this ability reacts TO; 0 = none

        ; ---- R13: ONE EVALUATION PER COMBATANT PER ACTION ----
        ; Tested and set BEFORE anything is qualified, so a multi-hit ability's
        ; second entry against the same target cannot evaluate again whatever
        ; the first entry decided. `act_res_done` is a BITMASK, one bit per
        ; combatant -- addendum §1.5a -- which is what makes the guarantee
        ; structural instead of a comparison.
        jsr reso_claim          ; C SET when an earlier entry already claimed
        bcs done

        lda cmb_a + 0
        beq pending             ; reacts to nothing; a mark may still apply

        ; ---- R06: A COMPATIBLE MARK, PLACED BY SOMEONE ELSE ----
        lda cb_mark, x
        cmp #CB_NO_MARK
        beq pending             ; nothing to react to
        cmp cmb_a + 0
        bne pending             ; incompatible type. R20's combinations are
                                ; resource-defined and this is the whole test
        ; **INLINE, BECAUSE THERE IS EXACTLY ONE READER.** `reso_creator` was a
        ; routine until 026-D needed three bytes for `ai_fallback`'s actor
        ; reload; a `jsr` plus a six-byte proc for one call site is four bytes
        ; more than the two instructions. The packing is documented in the
        ; header and in `support.marks`, so this is not the extraction of a
        ; shared definition -- there is nothing else to share it with.
        lda cb_mark_meta, x
        and #RESO_CREATOR_MASK
        cmp act_actor
        beq pending             ; **A COMBATANT CANNOT REACT TO ITS OWN MARK.**
                                ; R06, and the "self-triggered reactions"
                                ; negative control's subject.

        ; ---- THE REACTION FIRES ----
        ; **`act_react_src` IS WHAT THE ANNOUNCEMENT READS, AND M2-F.1
        ; RESERVED IT FOR EXACTLY THIS** -- "whose mark a reaction consumed",
        ; allocated, written once to its sentinel and read by nothing until
        ; now. A is the creator, which is the field's documented content.
        ;
        ; **IT IS ACTION-SCOPED AND `AF_REACTION` IS NOT, WHICH IS THE WHOLE
        ; REASON IT IS NEEDED.** `AF_REACTION` is in `AF_PER_ENTRY`, so the
        ; top of every entry clears it -- a group action whose FIRST entry
        ; reacted reaches the reading hold with the bit gone, and the
        ; announcement would be missing from exactly the case 026-F-R1 §D.3
        ; asks for. This byte survives to retirement, which is where it is
        ; cleared.
        sta act_react_src
        ; R08: it consumes the mark. R09: and therefore no replacement mark may
        ; be applied to this target by this action, which is exactly why the
        ; pending bit is NOT raised on this path.
        ;
        ; ---- VP14: THE CONSUMED MARK'S ELEMENT IS KEPT FOR THE RENDERER ----
        ; **THE MARK MUST STAY ON SCREEN UNTIL THE CONSUMING ATTACK REACHES
        ; ITS OUTCOME, AND BY THEN `cb_mark` HAS BEEN ZERO FOR FIFTY FRAMES.**
        ; The resolver runs ahead of the presentation, so clearing the mark
        ; here -- which is correct, and must stay here, because R09 depends on
        ; it -- removes the sigil before the animation that consumes it has
        ; even begun. The element is therefore recorded first, and the
        ; renderer draws it for the struck target until the presentation ends.
        ;
        ; **`act_mark_roll` IS THE BYTE, AND IT IS A REUSE RATHER THAN AN
        ; ALLOCATION.** 026-H withdrew it: one writer, zero readers, because
        ; the shipped `reso_mark` consumes its draw immediately -- so it is
        ; already inside the ratified 248 and the 248/40 ledger does not move.
        ; It is action-scoped, which is exactly this record's lifetime, and
        ; `commit` clears it so no action can inherit the previous one's.
        lda cb_mark, x
        sta act_mark_roll
        jsr reso_clear_mark
        lda act_flags
        ora #AF_REACTION
        sta act_flags

        ; R12: no extra accuracy or Resonance roll. The reaction is
        ; deterministic once it qualifies, so `rng_calls` must not move here --
        ; the "incorrect RNG draw accounting" control watches precisely that.
        ; **Y STILL HOLDS THE ABILITY.** `reso_claim` used to clobber it, so
        ; this arm re-fetched with a second `jsr abil_current`; the table read
        ; leaves Y alone and the call is gone.
        lda bt_abil_rbonus, y
        jmp reso_bonus          ; tail call; scales act_dmg_lo/hi
pending:
        ; **NO REACTION, SO A MARK APPLICATION IS PENDING FOR THIS ENTRY.**
        ; `reso_mark` consumes the bit after the status rider.
        lda cb_mark_meta, x
        ora #RESO_PENDING
        sta cb_mark_meta, x
done:
        rts
.endproc


; =============================================================================
; reso_mark -- APPLY A MARK. R01, R03, R04, R05, R10, R14, R20.
;
;   X = this entry's target slot. PRESERVED.
;
; Called from `do_apply` after `status_apply`: 026 §9's "status -> mark
; application (only if eligible and no reaction)".
;
; The eligibility test is the pending bit, and the three things that clear it
; are exactly the three things that make a target ineligible -- no claim
; (`reso_evaluate` never raised it), a reaction (R09, the reaction arm does not
; raise it), and death (R19's KO clear zeroes the whole field).
;
; **R01 IS STRUCTURAL: ONE BYTE PER COMBATANT HOLDS ONE TYPE.** A refresh (R03,
; the same type) and a replacement (R04, a different type) are the same store,
; which is why neither needs a comparison; R05's reassignment of the creator is
; the second store, unconditional for the same reason.
;
; Clobbers A, Y, cmb_a + 0 .. cmb_a + 2.
; =============================================================================
        .export reso_mark
.proc reso_mark
        lda cb_mark_meta, x
        bpl done                ; nothing pending
        and #<~RESO_PENDING
        sta cb_mark_meta, x     ; consume it, leaving the EXISTING mark's
                                ; creator and round intact -- R10 needs the
                                ; field untouched when the roll fails

        jsr abil_current
        bcc done
        lda bt_abil_mbase, y
        beq done                ; this ability applies no mark
        sta cmb_a + 1           ; the authored base probability B
        lda bt_abil_elem, y
        sta cmb_a + 0           ; the mark TYPE: the ability's own element

        ; ---- THE APPROVED PROBABILITY, AND THE ORDER IS BINDING ----
        ;   single = clamp(0, 85, B + floor(LCK / 2))
        ;   group  = max(0, single - 20)
        ; **THE CAP IS APPLIED FIRST AND THE GROUP PENALTY SECOND.** The other
        ; order gives 85 for a group at LCK 99 where 026 §7 requires 65, and the
        ; delegation states the sequence explicitly. Base 50 at LCK 99 is 85
        ; single / 65 group, which is the worked figure it carries.
        ldy act_actor
        lda cb_elck, y
        lsr a                   ; floor(LCK / 2)
        clc
        adc cmb_a + 1
        ; **NO SATURATION GUARD, BECAUSE THE CARRY IS UNREACHABLE.** The asset
        ; compiler bounds an authored base at `RESO_BASE_CAP` = 85 and
        ; `cb_elck` is one byte, so `floor(LCK / 2)` is at most 127 and the sum
        ; is at most 212. `crit_chance` keeps its guard because its base is an
        ; engine constant rather than a compiler-bounded one.
        ; `HostResonanceAuthoring` pins the 85 that makes this true.
        cmp #RESO_BASE_CAP + 1
        bcc capped
        lda #RESO_BASE_CAP      ; **NO GUARANTEED APPLICATION THROUGH LUCK.**
                                ; The cap is 85, so an ordinary mark
                                ; application can never be certain. 026 §7.
capped:
        ; ---- R14: EVALUATED INDEPENDENTLY PER GROUP TARGET ----
        ; Each target of a group action reaches this with its own claim and
        ; takes its own draw; what the flag changes is the CHANCE, not the
        ; number of evaluations.
        pha
        lda act_flags
        and #AF_ALL_TARGET
        beq single
        pla
        sec
        sbc #RESO_GROUP_PENALTY
        bcs have_chance
        lda #0                  ; max(0, single - 20); `lda #0` sets Z, so the
        beq have_chance         ; branch below is unconditional
single:
        pla
have_chance:
        beq done                ; 0% cannot apply, and TAKES NO DRAW -- the
                                ; RNG accounting control reads the call count
        sta cmb_a + 1           ; the chance, across the draw

        txa
        pha                     ; X across `range_reject`, which does not
                                ; document preservation
        lda #100
        jsr range_reject        ; C = accepted, A = sample in [0, 100)
        tay
        pla
        tax                     ; neither transfer nor pull touches C
        bcc done                ; the slice's retry budget was exhausted: no
                                ; mark this entry, and nothing was consumed
        inc rng_calls
        tya
        cmp cmb_a + 1
        bcs done                ; sample >= chance: FAILED. **R10: THE EXISTING
                                ; MARK IS PRESERVED** -- nothing above this
                                ; point wrote `cb_mark`.

        ; ---- SUCCESS. R03 refresh, R04 replace, R05 reassign: one store each
        lda cmb_a + 0
        sta cb_mark, x
        jsr reso_pack
        sta cb_mark_meta, x
done:
        rts
.endproc


; =============================================================================
; reso_clear_mark -- X = slot. Clears the mark AND its creator metadata.
;                    PRESERVES X. Clobbers A.
;
; One definition, three callers: expiry, reaction consumption and the KO. A
; second copy would be the one that forgot the metadata, and a stale creator is
; what lets a reaction qualify against a mark nobody placed.
;
; `reso_ko_clear` is R19's name for it, exported so `apply_hp`'s KO arm reads as
; what it is. The alias follows the definition because ca65 resolves an `=` to a
; label immediately and cannot take a forward reference there, unlike an
; instruction operand.
; =============================================================================
.proc reso_clear_mark
        lda #CB_NO_MARK
        sta cb_mark, x
        lda #0
        sta cb_mark_meta, x
        rts
.endproc

;: R19. X = the slot that just died. Called from `apply_hp`'s KO arm, in the
;: same code path as the write that reached zero -- the discipline the ALIVE bit
;: already follows, so no second pass can observe HP 0 with a mark standing.
        .export reso_ko_clear
reso_ko_clear = reso_clear_mark


; =============================================================================
; reso_pack -- compose `cb_mark_meta`: (round mod 4) << 3 | creator, from
;              `cb_round` and `act_actor`. Bit 7 clear, which is what makes a
;              successful application also clear the pending flag.
;
; The DECOMPOSITION is inline in `reso_evaluate`, which is its only reader.
;
; **`act_actor` IS MASKED RATHER THAN TRUSTED.** It is a real slot inside
; `do_apply`, but `CB_EMPTY` is $FF and an unmasked `ora` would set the round
; bits and the pending bit at once -- a mark that is simultaneously fresh,
; ancient and pending. Two bytes buys the guarantee.
; =============================================================================
.proc reso_pack
        ; The round's two bits come pre-shifted out of `bt_round_bits`, which
        ; removes the three `asl` and the scratch byte the old order needed to
        ; hold the masked actor across them. Four bytes of bank 6.
        lda cb_round
        and #$03
        tay
        lda act_actor
        and #RESO_CREATOR_MASK
        ora bt_round_bits, y
        rts
.endproc

; =============================================================================
; reso_bit / reso_claimed / reso_claim -- `act_res_done` as a BITMASK.
;
;   reso_bit      -> A = 1 << X. X preserved, Y clobbered.
;   reso_claim    -> TEST AND SET. C SET when an earlier entry had already
;                    claimed X's evaluation, C CLEAR when this one just did.
;
; **ONE ROUTINE, NOT TWO, AND THE MERGE PAID FOR A DEFECT FIX.** It was
; `reso_claimed` plus `reso_claim`, which meant two `jsr`s and two walks of the
; same bit at the one call site. Collapsing them recovered the bytes 026-D's
; `range_reject` X-clobber corrections needed, which is the order 024-E-R1 §6
; established: recover first, escalate only for what is left.
;
; One bit per combatant in one byte, which CB_MAX = 8 makes exact. The field was
; reserved as a per-entry guard -- `ram_world.s` still says "this entry claimed
; the evaluation" -- and addendum §1.5a makes it per combatant, action-wide.
; 026-A records the stale comment; 026-C corrects it.
; =============================================================================
.proc reso_claim
        ; **THE BIT COMES FROM A TABLE AND THE SLOT INDEXES IT DIRECTLY.**
        ; `reso_bit` walked `1 << X` with a `dey`/`asl`/`bne` loop, which is
        ; the same loop `hp_path` and `bt_enemy_bit` each carried -- three
        ; correct copies of one trivial function across two banks with no
        ; spare bytes. `bt_bit` is eight bytes of bank 6.
        ;
        ; **AND IT IS READ TWICE RATHER THAN HELD IN Y**, which costs one byte
        ; and saves three: `reso_evaluate` needed a second `jsr abil_current`
        ; purely to recover Y after this routine clobbered it.
        lda bt_bit, x
        and act_res_done
        bne taken
        lda bt_bit, x
        ora act_res_done
        sta act_res_done
        clc                     ; this entry claimed it
        rts
taken:  sec                     ; an earlier entry already had
        rts
.endproc


; =============================================================================
; reso_bonus -- A = the reaction bonus in SIXTEENTHS. Scales act_dmg_lo/hi by
;               (16 + n) / 16, truncating.
;
; **SIXTEENTHS, NOT PERCENT, AND FOR THE REASON `bt_abil_power` IS.** 026 §9's
; provisional offensive reaction bonus is 25 to 50 per cent; 4/16 and 8/16 are
; exactly those two, and a sixteenth-denominated bonus needs a four-bit
; shift-add rather than a multiply by 25..50 and a divide by 100. The asset
; compiler refuses anything outside 1..15.
;
; The accumulator is exact in sixteen bits: `act_dmg` is at most 382 before the
; DEFEND halving, and 382 * 15 = 5,730.
;
; Clobbers A, Y, cmb_a + 0 .. cmb_a + 2, cmb_prod + 0, cmb_prod + 1. X is
; untouched. `cmb_prod` is dead here -- `damage` has already copied anything it
; produced into `act_dmg_*` -- and `apply_hp` runs after this returns.
; =============================================================================
.proc reso_bonus
        and #$0F
        beq done                ; no bonus authored: the magnitude is unchanged
        sta cmb_a + 0           ; n, 1 .. 15
        lda #0
        sta cmb_a + 1           ; accumulator low
        sta cmb_a + 2           ; accumulator high
        lda act_dmg_lo
        sta cmb_prod + 0        ; the running addend, doubling each bit
        lda act_dmg_hi
        sta cmb_prod + 1
        ldy #4
mul:
        lsr cmb_a + 0
        bcc no_add
        lda cmb_a + 1
        clc
        adc cmb_prod + 0
        sta cmb_a + 1
        lda cmb_a + 2
        adc cmb_prod + 1
        sta cmb_a + 2
no_add:
        asl cmb_prod + 0
        rol cmb_prod + 1
        dey
        bne mul

        ldy #4                  ; >> 4, truncating
shr:    lsr cmb_a + 2
        ror cmb_a + 1
        dey
        bne shr

        lda act_dmg_lo
        clc
        adc cmb_a + 1
        sta act_dmg_lo
        lda act_dmg_hi
        adc cmb_a + 2
        sta act_dmg_hi
done:
        rts
.endproc
