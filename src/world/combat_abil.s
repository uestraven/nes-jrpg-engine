; -----------------------------------------------------------------------------
; combat_abil.s -- M2-F.5 functional abilities: the 025-B FEASIBILITY PROTOTYPE.
;
; **THIS IS A MEASUREMENT, NOT A PRODUCT.** 025-B asks for executable paths and
; measured resource requirements, and the only honest way to budget 6502 is to
; assemble and link it. Every routine here is the real intended implementation
; rather than a stub, so the figure the linker reports is the figure the
; milestone will actually pay.
;
; **IT IS NOT IN `WORLD_OWN`.** `make abil-feasibility` adds it through
; `WORLD_EXTRA` and defines `ABIL_FEASIBILITY`, exactly as 017 §6 and 022-C's
; resolver prototype did. The production ROM does not contain it and its
; identity is unchanged.
;
; WHAT IT IMPLEMENTS, AND WHAT IT DELIBERATELY DOES NOT
;
; Implemented, because each is a distinct cost to measure: the four cost kinds
; with saturation; magical damage; healing with HP-max saturation; revival;
; cleansing; target-sequence construction for every authorized mode; the status
; lifecycle's application, round tick and restriction checks; and the enemy's
; weighted ability selection with 025-A D2's single-sample partition.
;
; Not implemented: presentation, which belongs in bank 4 and has no authorized
; space, and the resource compiler's side, which is Python and costs no ROM.
;
; THE STATE IS ALREADY THERE. `cb_emag`, `cb_eres`, `cb_limit`, the four packed
; status bytes, `act_tseq`, `act_hit_idx`, `act_hits`, `act_cost_paid` and
; `act_ability` are all declared in the 238-byte overlay and most are already
; populated. **This prototype adds no RAM at all** -- 025 §14 forbids it, and
; nothing here needs it.
; -----------------------------------------------------------------------------
.include "world.inc"
.include "world_battle.inc"

.ifdef ::ABIL_FEASIBILITY

; ---- the ability record, 16 bytes, from the assessment §10.2 ----
AB_NAME         = 0
AB_KIND         = 1
AB_POWER        = 2
AB_FLAT         = 3
AB_ACCURACY     = 4
AB_ELEMENT      = 5
AB_COST_KIND    = 6
AB_COST_AMOUNT  = 7
AB_COST_SLOT    = 8
AB_TARGET_MODE  = 9
AB_HITS         = 10
AB_STATUS_ID    = 11
AB_STATUS_CHANCE = 12
AB_STATUS_DUR   = 13
AB_MARK_ID      = 14
AB_MARK_BASE    = 15
AB_SIZE         = 16

;: Ability kinds. `AK_REVIVE` is separate from `AK_HEAL` because §5.3 forbids
;: healing-induced revival: a heal that happens to target a KO'd combatant
;: must be refused, not quietly resurrect it.
AK_PHYSICAL     = 0
AK_MAGICAL      = 1
AK_HEAL         = 2
AK_CLEANSE      = 3
AK_REVIVE       = 4

;: Cost kinds, §6's four categories.
CK_FREE         = 0
CK_MP           = 1
CK_HP           = 2
CK_LIMITED      = 3

;: Target modes, §7's authorized set.
TM_ONE_FOE      = 0
TM_ONE_ALLY     = 1
TM_SELF         = 2
TM_ALL_FOES     = 3
TM_ALL_ALLIES   = 4
TM_RANDOM       = 5
TM_KO_ALLY      = 6     ; revival targeting

;: Status ids, the closed set of eight. The packing is `cb_st_*`'s, which
;: already exists: two exclusive kind/duration bytes and three independent
;: duration nibbles.
SS_NONE         = 0
SS_SLEEP        = 1
SS_PARALYSIS    = 2
SS_CONFUSION    = 3
SS_HASTE        = 4
SS_SLOW         = 5
SS_POISON       = 6
SS_SILENCE      = 7
SS_BLIND        = 8


;: Provisional, and GAME CONTENT rather than engine constants wherever the
;: resource tree can carry them -- 025-A D4. These two must be engine
;: constants because the accuracy and round-boundary paths read them without
;: an ability record in hand, so both appear in the escalation for explicit
;: authorization rather than being adopted here.
BLIND_PENALTY   = 40
POISON_STEP     = 4
;: The behaviour rule list's bound, from the assessment 10.6.
AI_RULES_MAX    = 8

; -----------------------------------------------------------------------------
; MEASUREMENT SCAFFOLDING, AND IT IS LABELLED AS SUCH.
;
; These are the symbols the milestone still needs and the prototype does not
; create. Declaring them here is what lets the linker report a SIZE; none of it
; is a design decision.
;
; **`cb_mp_lo`/`cb_mp_hi` DO NOT EXIST, AND THAT IS A FINDING, NOT AN
; OVERSIGHT.** The combatant model has no MP at all -- MP lives only in the
; PERSISTENT party state -- so functional MP costs have nowhere battle-local to
; be spent. 025 §14 forbids new permanent RAM and unauthorized overlay fields,
; and §21 excludes persistent MP write-back, so the two obvious answers are
; both closed. The escalation asks for eight of the fifty protected overlay
; bytes; here they are aliased past the model so the code can be measured.
cb_mp_lo        = cbv_base + 239    ; MEASUREMENT ONLY -- see the escalation
cb_mp_hi        = cbv_base + 243    ; party slots only; enemies have no MP

        .import range_reject, ai_action
        .import bt_edef_hp_lo, bt_edef_hp_hi

        .segment "BTRES"
; The data the generator must emit, at the SPECIFIED widths, so bank 6's claim
; is measured rather than estimated. `.res` rather than real content: the
; authored values are game content and 025-B is budgeting space, not writing a
; demonstration spell list.
bt_abil_base:    .res 16 * 12       ; 12 abilities x 16 bytes
bt_behav_base:   .res 6 * 8 * 4     ; 4 behaviours x 8 rules x 6 bytes
bt_edef_behav:   .res 4             ; one behaviour index per definition
bt_edef_simmune: .res 4             ; one status-immunity mask per definition
bt_elem_props:   .res 8 * 3         ; element properties
bt_status_props: .res 8 * 4         ; status properties
bt_char_abil:    .res 8 * 4         ; per-character availability

        .segment "BANK05"

; =============================================================================
; PRIORITY 3 -- RESOURCE COSTS
; =============================================================================

; -----------------------------------------------------------------------------
; abil_affordable -- C SET when the actor can pay this ability's cost.
;
;   X = actor slot, ptr -> the ability record
;
; **CHECKED BEFORE COMMITMENT AND AGAIN AT IT**, which §6 requires: the party's
; MP can change between selection and commitment when a multi-entry action is
; in flight, so an affordability answer may not be cached.
;
; Enemies have no MP at all, so an MP-cost ability reaching an enemy is a BUILD
; ERROR the asset compiler refuses -- §6 and EA05. Nothing here re-checks it,
; because an unrepresentable state needs no runtime guard.
; -----------------------------------------------------------------------------
.proc abil_affordable
        ldy #AB_COST_KIND
        lda (ptr), y
        cmp #CK_MP
        beq mp
        cmp #CK_HP
        beq hp
        cmp #CK_LIMITED
        beq limited
        sec                         ; CK_FREE: always affordable
        rts
mp:
        ldy #AB_COST_AMOUNT
        lda (ptr), y
        cmp cb_mp_lo, x             ; 8-bit MP: the demo range is 1-99
        beq yes                     ; exactly enough is enough
        bcc yes
        clc
        rts
hp:
        ; **HP COST MAY NOT REDUCE THE PAYER BELOW 1**, §6 and CT03, so the
        ; test is strict: cost < current HP, not cost <= it.
        ldy #AB_COST_AMOUNT
        lda cb_hp_lo, x
        sec
        sbc (ptr), y
        bcc no                      ; borrowed: the cost exceeds HP
        beq no                      ; exactly zero left: below 1
        ldy cb_hp_hi, x             ; a high byte makes it affordable outright
        beq yes
yes:    sec
        rts
no:     clc
        rts
limited:
        jsr abil_limit_nibble       ; A = charges remaining
        bne yes
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_limit_nibble -- A = the limited-use charges remaining for this ability.
;
;   X = actor slot, ptr -> the ability record
;
; `cb_limit` holds two counters per combatant, a nibble each, restored at
; BATTLE start and not within a battle.
; -----------------------------------------------------------------------------
.proc abil_limit_nibble
        lda cb_limit, x
        ldy #AB_COST_SLOT
        pha
        lda (ptr), y
        bne high
        pla
        and #$0F
        rts
high:   pla
        lsr a
        lsr a
        lsr a
        lsr a
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_pay -- deduct the committed cost EXACTLY ONCE.
;
;   X = actor slot, ptr -> the ability record
;
; **`act_cost_paid` IS THE LATCH AND IT IS THE WHOLE CONTRACT.** The addendum
; §1.4 makes deduction exactly-once per ACTION, not per entry -- so a
; multi-hit or group action pays once however many combatants it touches,
; which is §6's "group and multi-hit actions do not multiply cost
; unintentionally" and CT02's "deducted exactly once".
;
; Arithmetic SATURATES rather than wrapping, which §6 requires: a cost larger
; than the pool is refused before commitment, and the subtraction here cannot
; be reached with one.
; -----------------------------------------------------------------------------
.proc abil_pay
        lda act_cost_paid
        bne done                    ; already paid for this action
        ldy #AB_COST_KIND
        lda (ptr), y
        cmp #CK_MP
        beq mp
        cmp #CK_HP
        beq hp
        cmp #CK_LIMITED
        beq limited
        bne mark                    ; CK_FREE: nothing to deduct, still latch
mp:
        ldy #AB_COST_AMOUNT
        lda cb_mp_lo, x
        sec
        sbc (ptr), y
        bcs mp_store
        lda #0                      ; saturate; affordability already refused
mp_store:
        sta cb_mp_lo, x
        jmp mark
hp:
        ldy #AB_COST_AMOUNT
        lda cb_hp_lo, x
        sec
        sbc (ptr), y
        bcs hp_store
        dec cb_hp_hi, x             ; borrow from the high byte
hp_store:
        sta cb_hp_lo, x
        jmp mark
limited:
        jsr abil_limit_dec
mark:
        lda #1
        sta act_cost_paid
done:   rts
.endproc

; -----------------------------------------------------------------------------
; abil_limit_dec -- spend one limited-use charge. X = actor, ptr -> ability.
; -----------------------------------------------------------------------------
.proc abil_limit_dec
        ldy #AB_COST_SLOT
        lda (ptr), y
        bne high
        lda cb_limit, x
        and #$0F
        beq done                    ; no charge; affordability refused this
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
; PRIORITY 2 -- MAGICAL DAMAGE, HEALING, REVIVAL, CLEANSING
; =============================================================================

; -----------------------------------------------------------------------------
; abil_magic_raw -- cmb_a = cb_emag[actor] * power / 16, then - cb_eres[t] / 2.
;
; **"RES IS TO MAG WHAT DEF IS TO ATK"**, §7.5, and the row step is ABSENT
; rather than skipped: §5.2 requires magical abilities not inherit melee row
; penalties, and the cheapest way to guarantee that is for the magical
; pipeline never to contain the step. A shared pipeline with a conditional
; would be one branch away from a defect nothing visible would reveal.
;
; The multiply and the saturation are the resolver's existing `cmb_*` scratch
; and its 16-bit helpers; only the two INPUTS differ from the physical path.
; -----------------------------------------------------------------------------
.proc abil_magic_raw
        lda cb_emag, x
        sta cmb_a
        ldy #AB_POWER
        lda (ptr), y
        sta cmb_a + 1
        jsr cmb_mul8               ; cmb_prod = cmb_a * cmb_a+1
        jsr cmb_div16              ; / 16, the sixteenths convention
        ldy act_target
        lda cb_eres, y
        lsr a                       ; RES / 2
        sta cmb_a + 2
        lda cmb_prod
        sec
        sbc cmb_a + 2
        bcs ok
        lda #0                      ; the DMG_MIN clamp is the caller's
ok:     sta cmb_prod
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_heal -- restore HP, SATURATING AT MAXIMUM, never reviving.
;
;   X = target slot, cmb_prod = magnitude
;
; §5.3's five requirements in one routine: correct magnitude, saturation at
; max HP, valid eligibility, no critical (the caller never samples one for a
; heal), and **no healing-induced revival** -- an ability must be classified
; AK_REVIVE to restore living state, so a heal on a KO'd combatant is refused
; here rather than silently resurrecting.
;
; It also must not produce a damage reaction: this routine does not touch
; `bt_ehit` or `anm_*`, which is what keeps §5.3's last line true.
; -----------------------------------------------------------------------------
.proc abil_heal
        lda cb_flags, x
        and #CB_F_ALIVE
        beq refuse                  ; KO'd: only AK_REVIVE may touch this one
        lda cb_hp_lo, x
        clc
        adc cmb_prod
        sta cmb_a
        lda cb_hp_hi, x
        adc #0
        sta cmb_a + 1
        ; ---- saturate at the maximum, which is the PERSISTENT party value --
        jsr abil_hp_max             ; cmb_a+2 / cmb_a+3 = maximum
        lda cmb_a + 1
        cmp cmb_a + 3
        bcc store
        bne clamp
        lda cmb_a
        cmp cmb_a + 2
        bcc store
clamp:
        lda cmb_a + 2
        sta cmb_a
        lda cmb_a + 3
        sta cmb_a + 1
store:
        lda cmb_a
        sta cb_hp_lo, x
        lda cmb_a + 1
        sta cb_hp_hi, x
        sec
        rts
refuse: clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_hp_max -- cmb_a+2/+3 = slot X's maximum HP.
;
; A party member's maximum is PERSISTENT (`pty_hpmax_*`); an enemy's comes
; from its ROM definition. Neither is stored per combatant, which is
; `PARTY_STATE.md`'s "nothing derived is stored" applied to the model.
; -----------------------------------------------------------------------------
.proc abil_hp_max
        cpx #PTY_MAX
        bcs enemy
        lda pty_hpmax_lo, x
        sta cmb_a + 2
        lda pty_hpmax_hi, x
        sta cmb_a + 3
        rts
enemy:
        txa
        sec
        sbc #CB_ENEMY_BASE
        tay
        lda cb_id, x
        tay
        lda bt_edef_hp_lo, y
        sta cmb_a + 2
        lda bt_edef_hp_hi, y
        sta cmb_a + 3
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_revive -- restore a PRESENT, KNOCKED-OUT combatant.
;
; §5.4 and the addendum §1.6's one eligibility exception: revival is the only
; action whose legal target is a combatant the ordinary eligibility test
; refuses. All four of its obligations are here --
;
;   * the target must be PRESENT and NOT ALIVE;
;   * the authorized HP amount is restored (`flat`, saturated);
;   * living state is restored;
;   * **bit 7 blocks participation until the following round**, which round
;     initialization clears -- so the "same-round revival" defect class is
;     prevented by the existing scheduler rather than by a new check.
; -----------------------------------------------------------------------------
.proc abil_revive
        lda cb_flags, x
        and #CB_F_LIVE
        beq refuse                  ; absent slot: nothing to revive
        lda cb_flags, x
        and #CB_F_ALIVE
        bne refuse                  ; already alive: not a revival target
        ldy #AB_FLAT
        lda (ptr), y
        sta cmb_prod
        lda #0
        sta cmb_prod + 1
        lda cb_flags, x
        ora #CB_F_ALIVE | CB_F_REVIVED
        sta cb_flags, x
        lda #0                      ; from zero, so the heal's saturation is
        sta cb_hp_lo, x             ; the authorized amount exactly
        sta cb_hp_hi, x
        jmp abil_heal
refuse: clc
        rts
.endproc

; -----------------------------------------------------------------------------
; abil_cleanse -- remove the intended status, and NOTHING ELSE.
;
;   X = target slot, ptr -> the ability record
;
; §5.4: "without unrelated mutations". The status id selects which byte and
; which nibble; a cleanse of an exclusive group clears the kind nibble with
; the duration, because a kind with no duration is not a representable state.
; -----------------------------------------------------------------------------
.proc abil_cleanse
        ldy #AB_STATUS_ID
        lda (ptr), y
        cmp #SS_HASTE
        bcc incap                   ; SLEEP/PARALYSIS/CONFUSION
        cmp #SS_POISON
        bcc speed                   ; HASTE/SLOW
        cmp #SS_SILENCE
        beq silence
        cmp #SS_BLIND
        beq blind
        ; SS_POISON
        lda cb_st_pois_sil, x
        and #$F0                    ; keep Silence, clear Poison
        sta cb_st_pois_sil, x
        rts
silence:
        lda cb_st_pois_sil, x
        and #$0F                    ; keep Poison, clear Silence
        sta cb_st_pois_sil, x
        rts
blind:
        lda cb_st_blind, x
        and #$F0                    ; the upper nibble is reserved; preserve it
        sta cb_st_blind, x
        rts
incap:
        lda #0
        sta cb_st_incap, x          ; kind and duration together
        rts
speed:
        lda #0
        sta cb_st_speed, x
        rts
.endproc

; =============================================================================
; PRIORITY 4 -- THE STATUS LIFECYCLE
; =============================================================================

; -----------------------------------------------------------------------------
; status_apply -- apply this ability's status to slot X, if it lands.
;
; Refresh and replacement, §9: applying a status of the same kind REFRESHES
; its duration rather than stacking, and applying a different kind of the same
; exclusive group REPLACES it. Both fall out of writing the packed byte.
;
; Immunity is the enemy definition's `status_immune` bit mask (§10.1), checked
; before the roll so an immune target consumes no sample -- §11's "ineligible
; and fully negated paths do not consume unauthorized draws".
; -----------------------------------------------------------------------------
.proc status_apply
        ldy #AB_STATUS_ID
        lda (ptr), y
        beq done                    ; SS_NONE: this ability applies no status
        sta cmb_a
        jsr status_immune_p
        bcs done                    ; immune: no roll, no draw
        ldy #AB_STATUS_CHANCE
        lda (ptr), y
        cmp #100
        bcs certain                 ; 100+: no sample needed either
        sta cmb_a + 1
        lda #100
        jsr range_reject
        bcc done                    ; the retry budget is spent; no effect
        inc rng_calls
        cmp cmb_a + 1
        bcs done                    ; the roll missed
certain:
        ldy #AB_STATUS_DUR
        lda (ptr), y
        and #$0F                    ; a nibble, so 15 is the ceiling
        sta cmb_a + 1
        lda cmb_a
        cmp #SS_HASTE
        bcc set_incap
        cmp #SS_POISON
        bcc set_speed
        cmp #SS_SILENCE
        beq set_silence
        cmp #SS_BLIND
        beq set_blind
        lda cb_st_pois_sil, x       ; Poison, low nibble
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
        jsr status_pack             ; kind in bits 4-7, duration in 0-3
        sta cb_st_incap, x
        rts
set_speed:
        sec
        sbc #SS_HASTE - 1           ; HASTE -> 1, SLOW -> 2
        sta cmb_a
        jsr status_pack
        sta cb_st_speed, x
        rts
.endproc

;: A = (kind << 4) | duration, from cmb_a and cmb_a+1.
.proc status_pack
        lda cmb_a
        asl a
        asl a
        asl a
        asl a
        ora cmb_a + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; status_immune_p -- C SET when slot X is immune to status cmb_a.
;
; Party members have no immunity table in M2-F.5; an enemy's comes from its
; definition. Resistance -- a reduced chance rather than a refusal -- is a
; BALANCE parameter and is deliberately not implemented here (025-A D4).
; -----------------------------------------------------------------------------
.proc status_immune_p
        cpx #PTY_MAX
        bcc no
        lda cb_id, x
        tay
        lda bt_edef_simmune, y
        ldy cmb_a
        dey                         ; SS_SLEEP is bit 0
mask:   lsr a
        dey
        bpl mask
        bcs yes
no:     clc
        rts
yes:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; status_tick -- decrement every duration ONCE PER ROUND, then apply Poison.
;
; **ONCE PER ROUND AT ROUND INITIALIZATION, FOR EVERY COMBATANT**, which the
; addendum §2.6 makes BINDING: a per-turn tick makes a status's real length
; depend on turn order, which is invisible to the player. 025-A D1 fixes this
; routine's position in the seven-step sequence -- after mark expiry, before
; Poison, before initiative.
; -----------------------------------------------------------------------------
.proc status_tick
        ldx #0
slot:
        lda cb_flags, x
        and #CB_F_LIVE
        beq next
        jsr tick_incap
        jsr tick_speed
        jsr tick_pois_sil
        jsr tick_blind
next:
        inx
        cpx #CB_MAX
        bcc slot
        rts

tick_incap:
        lda cb_st_incap, x
        and #$0F
        beq skip
        dec cb_st_incap, x
        lda cb_st_incap, x
        and #$0F
        bne skip
        lda #0                      ; reaching zero clears the KIND too, so a
        sta cb_st_incap, x          ; kind with no duration is unrepresentable
skip:   rts

tick_speed:
        lda cb_st_speed, x
        and #$0F
        beq s_skip
        dec cb_st_speed, x
        lda cb_st_speed, x
        and #$0F
        bne s_skip
        lda #0
        sta cb_st_speed, x
s_skip: rts

tick_pois_sil:
        lda cb_st_pois_sil, x
        and #$0F
        beq p_hi
        dec cb_st_pois_sil, x
p_hi:
        lda cb_st_pois_sil, x
        and #$F0
        beq p_done
        lda cb_st_pois_sil, x
        sec
        sbc #$10
        sta cb_st_pois_sil, x
p_done: rts

tick_blind:
        lda cb_st_blind, x
        and #$0F
        beq b_skip
        dec cb_st_blind, x
b_skip: rts
.endproc

; -----------------------------------------------------------------------------
; status_poison -- round-boundary Poison, WHICH CANNOT KILL.
;
; §9 is explicit: "Poison must not introduce an unapproved lethal
; round-boundary effect." The floor is 1 HP, so a poisoned combatant at 1 HP
; stays at 1. It runs AFTER `status_tick`, so a Poison expiring this round
; does not also damage -- 025-A D1.
; -----------------------------------------------------------------------------
.proc status_poison
        ldx #0
slot:
        lda cb_flags, x
        and #CB_F_LIVE
        beq next
        lda cb_flags, x
        and #CB_F_ALIVE
        beq next
        lda cb_st_pois_sil, x
        and #$0F
        beq next
        ; magnitude is authored per status; the demo's is a fixed small value
        ; and it is GAME CONTENT rather than an engine constant (025-A D4).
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
; status_blocks_turn -- C SET when slot X may not take an ordinary turn.
;
; Sleep and Paralysis prevent execution (§8, ST02, ST05). **Confusion does
; NOT block** -- it redirects, and §9 requires a confused combatant not expose
; ordinary player command ownership while its autonomous action is pending,
; which is an OWNERSHIP question answered in `cb_sync_actor` rather than a
; turn-blocking one answered here.
; -----------------------------------------------------------------------------
.proc status_blocks_turn
        lda cb_st_incap, x
        and #$F0
        beq no
        cmp #SS_PARALYSIS << 4
        beq yes
        cmp #SS_SLEEP << 4
        beq yes
no:     clc
        rts
yes:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; status_confused_p -- C SET when slot X acts autonomously this turn.
; -----------------------------------------------------------------------------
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
; status_silenced_p -- C SET when slot X may not use magic. ST03.
;
; "without unauthorized restrictions": Silence gates AK_MAGICAL alone. A
; physical skill, a heal classified physical, an item and DEFEND are all
; unaffected, which is why this tests the ABILITY KIND and not the command.
; -----------------------------------------------------------------------------
.proc status_silenced_p
        lda cb_st_pois_sil, x
        and #$F0
        beq no
        ldy #AB_KIND
        lda (ptr), y
        cmp #AK_MAGICAL
        beq yes
no:     clc
        rts
yes:    sec
        rts
.endproc

; -----------------------------------------------------------------------------
; status_blind_penalty -- A = the accuracy penalty for slot X. ST04.
; -----------------------------------------------------------------------------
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
; status_agi_scale -- Haste and Slow, applied where initiative is generated.
;
; ST07 and ST08. The addendum §3.5 puts this beside the initiative roll rather
; than mutating `cb_eagi`, because the effective statistic is DERIVED and
; storing it would be the "nothing derived is stored" violation the party
; model already forbids.
; -----------------------------------------------------------------------------
.proc status_agi_scale
        lda cb_st_speed, x
        and #$F0
        beq none
        cmp #SS_HASTE - SS_HASTE + 1 << 4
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
none:   lda cb_eagi, x
        rts
.endproc

; =============================================================================
; PRIORITY 5 -- TARGETING AND ENEMY ABILITY SELECTION
; =============================================================================

; -----------------------------------------------------------------------------
; tseq_build -- construct the ordered target sequence for this ability.
;
;   X = actor slot, ptr -> ability record
;   -> act_tseq filled, act_hits set, C clear if no legal target exists
;
; §7's authorized modes, all of them. The sequence is ORDERED and
; exactly-once: a group action writes each eligible combatant once, so §7's
; "must not redirect an invalid entry in a manner that strikes another
; combatant twice" is satisfied by construction -- an invalidated entry
; becomes `$FF` and is SKIPPED at resolution rather than redirected.
; -----------------------------------------------------------------------------
.proc tseq_build
        lda #0
        sta cmb_a + 1               ; entries written
        ldy #AB_TARGET_MODE
        lda (ptr), y
        cmp #TM_SELF
        beq self
        cmp #TM_ALL_FOES
        beq all_foes
        cmp #TM_ALL_ALLIES
        beq all_allies
        cmp #TM_RANDOM
        beq random
        cmp #TM_KO_ALLY
        beq ko_ally
        ; ---- single target: the chosen slot, repeated for a multi-hit ----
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
ko_ally:
        lda act_target              ; eligibility is abil_revive's, not here
        jsr tseq_push
        jmp done
random:
        jsr ai_eligible_count       ; A = eligible opposing combatants
        beq empty
        jsr range_reject
        bcc empty
        inc rng_calls
        jsr ai_nth_eligible
        jsr tseq_push
        jmp repeat_hits

        ; **REPEATED HITS REPEAT THE ENTRY, NOT THE COST.** CT10: the
        ; sequence carries one entry per hit and `act_cost_paid` makes the
        ; deduction once, so eight hits cost what one does.
repeat_hits:
        ldy #AB_HITS
        lda (ptr), y
        cmp #2
        bcc done
        sta cmb_a + 2
        lda act_tseq
rep:    jsr tseq_push
        dec cmb_a + 2
        lda cmb_a + 2
        cmp #1
        bne rep_next
        beq done
rep_next:
        lda act_tseq
        jmp rep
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

;: Every living opposing combatant, in ascending slot order.
.proc tseq_side_foes
        jsr tseq_side_base
        ldy #0
loop:   lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 3
        bcc skip                    ; wrong side
        cmp cmb_a + 4
        bcs skip
        tya
        jsr tseq_push
skip:   iny
        cpy #CB_MAX
        bcc loop
        rts
.endproc

;: Every living allied combatant, including the actor.
.proc tseq_side_allies
        jsr tseq_side_base
        ldy #0
loop:   lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 5
        bcc skip
        cmp cmb_a + 6
        bcs skip
        tya
        jsr tseq_push
skip:   iny
        cpy #CB_MAX
        bcc loop
        rts
.endproc

;: The two slot ranges, from the actor's side. Party 0..3, enemies 4..7.
.proc tseq_side_base
        cpx #PTY_MAX
        bcs enemy_actor
        lda #CB_ENEMY_BASE          ; foes are the enemies
        sta cmb_a + 3
        lda #CB_MAX
        sta cmb_a + 4
        lda #0                      ; allies are the party
        sta cmb_a + 5
        lda #PTY_MAX
        sta cmb_a + 6
        rts
enemy_actor:
        lda #0
        sta cmb_a + 3
        lda #PTY_MAX
        sta cmb_a + 4
        lda #CB_ENEMY_BASE
        sta cmb_a + 5
        lda #CB_MAX
        sta cmb_a + 6
        rts
.endproc

; -----------------------------------------------------------------------------
; ai_choose -- weighted ability AND target selection in ONE logical sample.
;
;   X = enemy slot  ->  ptr = the chosen ability, act_target = its target
;
; **025-A D2, AND THIS IS THE ROUTINE §11 FLAGGED.** The ratified contract is
; one logical sample per enemy turn; weighted ability selection plus target
; selection naively needs two. Instead one value is drawn over the PRODUCT and
; partitioned:
;
;     n       = total_weight * eligible_targets
;     sample  = range_reject(n)            ; ONE logical sample
;     ability = weight_bucket(sample / eligible_targets)
;     target  = nth_eligible(sample % eligible_targets)
;
; Unbiased because a uniform value over W x T partitions into independent
; uniforms over W and T; one `inc rng_calls`; and the raw rejection draws stay
; separately observable because the partition happens after acceptance and
; touches no counter.
;
; **THE BOUND IS THE ASSET COMPILER'S.** `range_reject` takes an 8-bit
; modulus, so a behaviour whose `sum(weights) * CB_ENEMY_MAX` exceeds 255 is
; refused at build time, naming the behaviour and the sum -- unrepresentable
; rather than runtime-checked, the pattern §6's MP rejection already uses.
;
; Eligibility is checked BEFORE a rule contributes weight, which is §10's "an
; enemy must never select an action merely because its definition exists".
; -----------------------------------------------------------------------------
.proc ai_choose
        jsr ai_weigh                ; cmb_a = total weight of ELIGIBLE rules
        lda cmb_a
        beq fallback                ; nothing executable: bounded fallback
        jsr ai_eligible_count
        sta cmb_a + 1
        beq fallback                ; no legal target at all
        lda cmb_a
        jsr cmb_mul8_by             ; A = total_weight * targets, 8-bit
        bcs fallback                ; the product overflowed: compiler's bound
        jsr range_reject
        bcc fallback                ; retry budget spent
        inc rng_calls               ; ONE logical sample, both decisions
        ; ---- partition ----
        ldy cmb_a + 1
        jsr cmb_divmod              ; cmb_prod = A / Y, A = A mod Y
        pha
        lda cmb_prod
        jsr ai_rule_for_weight      ; ptr -> the chosen ability
        pla
        jsr ai_nth_eligible
        sta act_target
        sec
        rts
fallback:
        jmp ai_fallback             ; the existing bounded ATTACK/DEFEND path
.endproc


; =============================================================================
; ARITHMETIC AND AI HELPERS THE ABOVE NEEDS
;
; **COUNTED IN THE BUDGET, BECAUSE THE MILESTONE PAYS FOR THEM.** The resolver
; has no general multiply or divide -- its physical pipeline uses fixed shifts
; -- so magical power, the status roll and D2's partition each need one. They
; are small, they are shared by every path above, and leaving them out of the
; measurement would understate the milestone by the amount it actually costs.
; =============================================================================

;: cmb_prod/+1 = cmb_a * cmb_a+1, eight by eight into sixteen.
.proc cmb_mul8
        lda #0
        sta cmb_prod
        sta cmb_prod + 1
        ldx #8
loop:   lsr cmb_a + 1
        bcc skip
        lda cmb_prod + 1
        clc
        adc cmb_a
        sta cmb_prod + 1
skip:   ror cmb_prod + 1
        ror cmb_prod
        dex
        bne loop
        rts
.endproc

;: cmb_prod /= 16. The sixteenths convention: power 16 is x1.0.
.proc cmb_div16
        ldx #4
loop:   lsr cmb_prod + 1
        ror cmb_prod
        dex
        bne loop
        rts
.endproc

;: A = A * cmb_a+1, C SET on overflow past 255 -- the compiler's bound makes
;: that unreachable, and the carry is checked anyway because an unreachable
;: state that silently wraps is how a biased modulus would get in.
.proc cmb_mul8_by
        sta cmb_a + 7
        lda #0
        ldx #8
loop:   lsr cmb_a + 1
        bcc skip
        clc
        adc cmb_a + 7
        bcs over
skip:   asl cmb_a + 7
        dex
        bne loop
        clc
        rts
over:   sec
        rts
.endproc

;: cmb_prod = A / Y, A = A mod Y. Restoring division, eight bits.
.proc cmb_divmod
        sty cmb_a + 7
        ldx #0
loop:   cmp cmb_a + 7
        bcc done
        sbc cmb_a + 7
        inx
        bne loop
done:   stx cmb_prod
        rts
.endproc

;: A = how many opposing combatants slot X may legally strike.
.proc ai_eligible_count
        jsr tseq_side_base
        ldy #0
        lda #0
        sta cmb_a + 7
count:  lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 3
        bcc skip
        cmp cmb_a + 4
        bcs skip
        inc cmb_a + 7
skip:   iny
        cpy #CB_MAX
        bcc count
        lda cmb_a + 7
        rts
.endproc

;: A = the slot of the A-th eligible opposing combatant, zero-based.
.proc ai_nth_eligible
        sta cmb_a + 7
        jsr tseq_side_base
        ldy #0
walk:   lda cb_flags, y
        and #CB_F_LIVE | CB_F_ALIVE
        cmp #CB_F_LIVE | CB_F_ALIVE
        bne skip
        tya
        cmp cmb_a + 3
        bcc skip
        cmp cmb_a + 4
        bcs skip
        lda cmb_a + 7
        beq found
        dec cmb_a + 7
skip:   iny
        cpy #CB_MAX
        bcc walk
found:  tya
        rts
.endproc

;: cmb_a = the total weight of the ELIGIBLE rules in slot X's behaviour.
;:
;: A rule contributes weight only if its ability is executable: affordable,
;: not silenced away, and with a legal target. That is 10's "an enemy must
;: never select an action merely because its definition exists" enforced where
;: the weight is computed rather than after the choice is made.
.proc ai_weigh
        lda #0
        sta cmb_a
        sta cmb_a + 2               ; rule index
rule:   jsr ai_rule_ptr             ; ptr -> rule, C clear past the last
        bcc done
        jsr ai_rule_ability         ; ptr -> the rule's ability record
        jsr abil_affordable
        bcc next
        jsr status_silenced_p
        bcs next
        jsr ai_eligible_count
        beq next
        jsr ai_rule_weight          ; A = this rule's authored weight
        clc
        adc cmb_a
        bcs next                    ; saturate; the compiler bounds the sum
        sta cmb_a
next:   inc cmb_a + 2
        lda cmb_a + 2
        cmp #AI_RULES_MAX
        bcc rule
done:   rts
.endproc

;: ptr -> the ability record the chosen weight bucket names.
.proc ai_rule_for_weight
        sta cmb_a + 7
        lda #0
        sta cmb_a + 2
scan:   jsr ai_rule_ptr
        bcc out
        jsr ai_rule_weight
        cmp cmb_a + 7
        bcs hit
        sec
        sbc #0
        sta cmb_a + 6
        lda cmb_a + 7
        sec
        sbc cmb_a + 6
        sta cmb_a + 7
        inc cmb_a + 2
        lda cmb_a + 2
        cmp #AI_RULES_MAX
        bcc scan
out:    rts
hit:    jmp ai_rule_ability
.endproc


; -----------------------------------------------------------------------------
; THE THREE RESOURCE READERS THE GENERATOR MUST STILL EMIT TABLES FOR.
;
; Each is a pointer computation over a table that does not exist yet:
; `bt_abil_*` (the ability records), `bt_behav_*` (the rule lists) and
; `bt_edef_simmune`. They are written here so the CODE cost is measured; the
; DATA cost is 025-B's bank 6 budget and is measured separately.
; -----------------------------------------------------------------------------

;: ptr -> ability record `A`. 16 bytes each, so the index shifts four times.
.proc abil_ptr
        sta cmb_a + 6
        lda #0
        sta cmb_a + 7
        ldx #4
shift:  asl cmb_a + 6
        rol cmb_a + 7
        dex
        bne shift
        lda cmb_a + 6
        clc
        adc #<bt_abil_base
        sta ptr
        lda cmb_a + 7
        adc #>bt_abil_base
        sta ptr + 1
        rts
.endproc

;: ptr -> rule `cmb_a+2` of slot X's behaviour; C clear past the last rule.
.proc ai_rule_ptr
        lda cb_id, x
        tay
        lda bt_edef_behav, y        ; the behaviour index for this definition
        sta cmb_a + 6
        lda #0
        sta cmb_a + 7
        ldx #3                      ; 8 rules x 6 bytes = 48, so x48
        ldy #0
mul:    asl cmb_a + 6
        rol cmb_a + 7
        dex
        bne mul
        lda cmb_a + 2
        cmp #AI_RULES_MAX
        bcs past
        asl a                       ; rule index x 6
        sta cmb_a + 5
        asl a
        clc
        adc cmb_a + 5
        clc
        adc cmb_a + 6
        sta ptr
        lda cmb_a + 7
        adc #0
        clc
        adc #<bt_behav_base
        sta ptr
        lda cmb_a + 7
        adc #>bt_behav_base
        sta ptr + 1
        sec
        rts
past:   clc
        rts
.endproc

;: A = the authored weight of the rule `ptr` points at.
.proc ai_rule_weight
        ldy #0
        lda (ptr), y
        rts
.endproc

;: ptr -> the ability the rule names.
.proc ai_rule_ability
        ldy #1
        lda (ptr), y
        jmp abil_ptr
.endproc

;: The existing bounded fallback: ATTACK, or DEFEND for a passive class.
.proc ai_fallback
        jsr ai_action
        sta act_kind
        jsr ai_eligible_count
        beq none
        sec
        sbc #1
        jsr ai_nth_eligible
        sta act_target
        sec
        rts
none:   clc
        rts
.endproc

.endif
