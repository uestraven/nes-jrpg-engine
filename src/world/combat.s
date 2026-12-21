; -----------------------------------------------------------------------------
; combat.s -- combatant initialization, in SWITCHABLE BANK 5.
;
; M2-F.1, assignment 022-C §11 and the 022-C interim implementation review.
; This is the only module in `COMBAT_BANK` and the only thing in it is
; `cb_initialize`: it establishes the 235-byte combatant model that
; `ram_world.s`'s M2-F.1 alias block lays over the M2-E scene overlay.
;
; **NO MECHANIC EXISTS HERE.** No initiative roll, no turn order, no action
; resolution, no damage, no status progression, no AI. M2-F.2 and later are
; not authorised. What this module does is make every one of those 235 bytes
; hold a defined value before anything can read one.
;
; -----------------------------------------------------------------------------
; WHY BANK 5 AND NOT THE FIXED BANKS
;
; The fixed banks are the scarcest resource in the project -- 022-C §5 budgets
; **68 bytes** of new fixed-bank space for the whole of M2-F.1 -- and this
; routine is an order of magnitude larger than that. Bank 5 is empty: 8,192
; bytes that no code could execute from at all before 022-A's far-call
; convention. So the entire initializer lives here and the fixed banks pay
; only for the trampoline that reaches it.
;
; INVARIANT 11 IS RESPECTED. Everything here is linked at `$8000`, window A,
; and is entered only through `far_call` with `far_bank = COMBAT_BANK`.
; Nothing here makes a far call: 022-B §4 forbids nesting and nesting is
; designed safe but NOT QUALIFIED.
;
; -----------------------------------------------------------------------------
; WHAT IT READS, AND THROUGH WHICH WINDOW
;
; | source | where | how |
; |---|---|---|
; | `bt_flags`, `bt_sel`, `pty_*` | internal RAM | direct |
; | `bt_edef_*`, `bt_form_edef` | bank 6, BTRES | **window B** |
; | the model | the overlay, internal RAM | direct |
;
; **WINDOW B MUST ALREADY HOLD `BATTLE_BANK_RES`**, and it does:
; `battle_enter` maps it before `battle_init_state`, which 022-B.2 established
; precisely because initialization is the first thing that reads a relocated
; byte. Window A holds this bank, so the TILESET IS NOT MAPPED while this
; runs -- which is fine, because nothing here reads terrain, and it is why a
; far call is unsafe from inside the streamer and safe here.
;
; -----------------------------------------------------------------------------
; THE THREE LIFECYCLE CASES, AND WHY NOTHING IS COMPARED
;
; The 022-C interim review §1 rejected an earlier design that compared the
; incoming formation's (definition id, slot presence) against the outgoing
; one's and reinitialized only what differed. The defect is that two enemy
; instances may share a definition id AND a slot position and still differ in
; every mutable field -- so the comparison would carry the outgoing
; instance's depleted HP, expired mark and applied statuses forward under the
; incoming one's identity. The player would see a fresh formation of full-
; health creatures that was in fact the wounded previous one.
;
; So there is no comparison anywhere in this file. The case is read from two
; bits of `bt_flags` and each case writes unconditionally:
;
;   REDRAW clear               BATTLE ENTRY -- establish all 235 bytes.
;   REDRAW set, NEWFORM set    FORMATION REPLACEMENT -- re-establish all four
;                              enemy slots, whatever was there; leave the
;                              party slots and the scene scalars alone.
;   REDRAW set, NEWFORM clear  ENVIRONMENT ONLY -- write nothing at all.
;
; **AND IT DOES NOT INSPECT THE OVERLAY AS A FLAG, AN IDENTITY OR A
; PROVENANCE** -- review §2. At battle entry those bytes hold exploration's
; attribute-streaming state: 288 bytes of nametable palette data that is
; perfectly capable of reading as a plausible combatant. `cb_id` could hold
; 2, `cb_flags` could hold `CB_F_LIVE | CB_F_ALIVE`, `cb_hp_lo` could hold
; 90. Nothing here reads a model byte before writing it, so a poisoned
; overlay cannot change the outcome, and `EmulatedCombatPoisonedOverlay`
; proves it by poisoning the overlay deliberately.
;
; THE ENVIRONMENT CASE WRITES NOTHING, AND THAT IS THE STRONGEST FORM OF
; "preserve every combatant gameplay field". A version that rewrote the
; fields it believed unchanged would preserve them only as well as its belief;
; not executing is not a belief.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_battle.inc"     ; CONSTANTS ONLY -- the tables belong to battle.s

; The compiled definitions live in BTRES, bank 6, and are read through window
; B. Imported rather than included, because `world_battle_data.inc` emits the
; tables and only `battle.s` may include it -- two includes would emit two
; copies, which is the `world_defs.inc` lesson.
.import bt_edef_hp_lo, bt_edef_hp_hi
.import bt_edef_att, bt_edef_def, bt_edef_agi
.import bt_edef_mag, bt_edef_res, bt_edef_luc, bt_edef_ai
.import bt_form_edef
; F5-UI-001: the limited-use allowance, read from the authored tables rather
; than restated. Same bytes `abil_affordable` and `abil_limit_dec` consult.
.import bt_char_abil, bt_abil_ckind, bt_abil_cslot, bt_abil_camt

.segment "BANK05"

; -----------------------------------------------------------------------------
; cb_initialize -- establish the combatant model for the case bt_flags names.
;
; ENTERED THROUGH `far_call` ONLY. The ABI gives no argument registers: A and
; X are clobbered by `mmc3_set_prg_a` before this runs and Y survives but is
; not used, so every input is read from RAM. That is deliberate -- the mode
; comes from `bt_flags`, which the selector that caused the change has already
; written, so there is no second place for the two to disagree.
;
; Clobbers A, X, Y, `tmp0`, `tmp1`. Returns nothing.
; -----------------------------------------------------------------------------
.proc cb_initialize
        lda bt_flags
        and #BT_F_REDRAW
        beq entry                   ; REDRAW clear -> a new battle

        ; ---- a recomposition: which kind? ----
        lda bt_flags
        and #BT_F_NEWFORM
        beq env_only                ; environment only -> preserve everything

        ; ---- FORMATION REPLACEMENT ----
        ; Consume the signal FIRST, so that an initializer that somehow ran
        ; twice for one press would not depend on being idempotent -- it is
        ; idempotent, because every write is unconditional, but relying on
        ; that would make the flag's lifetime undocumented.
        jsr consume_newform
        jmp init_enemies            ; the party and the scalars are untouched

env_only:
        rts

entry:
        ; A formation signal cannot reach a battle entry -- `bt_next_form`
        ; only runs inside a battle and `battle_init_state` has just zeroed
        ; `bt_flags` -- but clearing it costs three bytes of a bank with
        ; 8,000 free and makes the bit's state at entry a fact rather than an
        ; inference from two other routines.
        jsr consume_newform
        jsr init_scalars
        jsr init_party
        jsr init_party_mp
        jmp init_enemies
.endproc

; -----------------------------------------------------------------------------
; init_party_mp -- battle-local MP, from the PERSISTENT party, at entry ONLY.
;
; **A SEPARATE PROC RATHER THAN FOUR LINES INSIDE `init_party`, AND THE REASON
; IS RECORDED IN CLAUDE.md.** That routine's closing `bpl slot` sits at exactly
; -128, the branch limit, so any insertion makes it unassemblable -- a control
; already hit `Range error (-133 not in [-128..127])` there. Adding a call
; costs three bytes and cannot break it.
;
; **IT RUNS ON THE ENTRY PATH ONLY**, which is what satisfies §3's "preserve
; during environment recomposition and diagnostic formation replacement":
; `cb_initialize`'s other two cases never reach it, so a formation change
; re-establishes the enemy half and leaves battle-local MP exactly as the
; battle has spent it.
;
; **AND IT IS A ONE-WAY COPY.** §3 forbids writing battle-local MP back to
; persistent state, so nothing anywhere writes `pty_mp_*` during a battle; the
; replenishment a diagnostic exit and re-entry produces is the accepted
; temporary limitation.
; -----------------------------------------------------------------------------
.proc init_party_mp
        ldx #PTY_MAX - 1
slot:
        lda pty_mp_lo, x
        sta cb_mp_lo, x
        lda pty_mp_hi, x
        sta cb_mp_hi, x
        dex
        bpl slot
        rts
.endproc

; -----------------------------------------------------------------------------
; consume_newform -- clear BT_F_NEWFORM, leaving every other bit alone.
; -----------------------------------------------------------------------------
.proc consume_newform
        lda bt_flags
        and #<~BT_F_NEWFORM
        sta bt_flags
        rts
.endproc

; -----------------------------------------------------------------------------
; init_scalars -- every model byte that is not a per-combatant array.
;
; THE PER-SLOT ARRAYS ARE NOT TOUCHED HERE. `init_party` and `init_enemies`
; between them write all eight slots of all twenty arrays plus `cb_order`,
; `cb_vis_pose` and `act_tseq`, so a slot's fields are established by exactly
; one routine and a reader can name which.
;
; **A 16-BIT FIELD'S TWO HALVES ARE WRITTEN TOGETHER OR NOT AT ALL.** A
; partially written `rng_state` or `cmb_prod` is a value no documented
; initial state describes.
; -----------------------------------------------------------------------------
.proc init_scalars
        ; ---- the eight-entry scene arrays ----
        ldx #CB_MAX - 1
:       txa
        sta cb_order, x             ; the identity order: slot i acts i-th
        lda #BT_POSE_IDLE_A
        sta cb_vis_pose, x          ; every combatant is DISPLAYED idle
        lda #CB_EMPTY
        sta act_tseq, x             ; no action is in flight, so no targets
        dex
        bpl :-

        ; **`cb_order` IS THE IDENTITY AND NOT GARBAGE, AND IT IS NOT A
        ; TURN ORDER EITHER.** M2-F.1 has no initiative, so there is no
        ; ordering to compute; the identity is a defined permutation, which
        ; is what a later `cb_order` consumer needs in order to be testable
        ; before the sort exists. A test asserts it IS the identity, so the
        ; day initiative lands the test fails and says so.

        ; ---- round and turn ----
        lda #0
        sta cb_round                ; round 0; mark expiry reads it modulo 4
        sta cb_turn
        sta cb_outcome              ; "none", and nothing has concluded
        ; ---- 027-D: AND THE PUBLISHED REWARD, WITH THE SCENE SCALARS ----
        ; **A STALE REWARD WOULD BE PUBLISHED BY THE NEXT BATTLE.** The figure
        ; is only written on victory, so a battle that ends any other way would
        ; carry the previous one's total -- and the overlay persists within a
        ; battle, so entering a second one without this reads the first one's
        ; reward as its own. The `bt_ehit` lesson applied before it cost
        ; anything.
        sta cb_reward_lo
        sta cb_reward_hi

        ; ---- the fourteen action singletons ----
        ; Zero for everything that counts or accumulates; CB_EMPTY for the two
        ; that hold a COMBATANT SLOT, because zero is slot 0 and slot 0 is a
        ; real party member. The `bt_mark` / `ent_def` lesson, twice.
        sta act_ability
        sta act_kind
        sta act_stage
        sta act_hit_idx
        sta act_hits
        sta act_dmg_lo
        sta act_dmg_hi
        sta act_flags
        sta act_mark_roll
        sta act_cost_paid
        sta act_committed
        ldx #CB_EMPTY
        stx act_actor               ; no one is acting
        stx act_target
        stx act_react_src

        ; ---- the three execution guards ----
        sta act_entry_done
        sta act_res_done
        sta act_sec_done

        ; ---- the arithmetic scratch ----
        ldx #7
:       sta cmb_a, x
        dex
        bpl :-
        ldx #3
:       sta cmb_prod, x
        dex
        bpl :-

        ; ---- the RNG ----
        ; **A FIXED NON-ZERO SEED, AND BOTH HALVES OF THAT MATTER.**
        ;
        ; NON-ZERO because the state is an LFSR-shaped word: a zero state is
        ; a fixed point, so a draw from it returns zero for ever and every
        ; "random" outcome in the battle would be the same one. A missing
        ; initializer would leave attribute-streaming data here, which is
        ; usually non-zero -- so the defect would hide until the one battle
        ; whose overlay happened to be zero at entry.
        ;
        ; FIXED because M2-F.1 has no entropy source it is entitled to use.
        ; `frame_count` would make a battle's sequence depend on when it
        ; started, which is the obvious choice and is NOT authorised here:
        ; the qualification asserts the model's bytes exactly, and a seed
        ; that varied with arrival time would make that assertion
        ; unwritable. **M2-F.2 must decide the entropy source when the first
        ; mechanic draws**, and this is the one place that decision lands.
        lda #<CB_RNG_SEED_LO16
        sta rng_state + 0
        lda #>CB_RNG_SEED_LO16
        sta rng_state + 1
        lda #<CB_RNG_SEED_HI16
        sta rng_state + 2
        lda #>CB_RNG_SEED_HI16
        sta rng_state + 3
        lda #0
        sta rng_calls

        ; ---- presentation ----
        sta anm_stage
        sta anm_timer
        sta anm_kind
        sta anm_epos + 0
        sta anm_epos + 1
        sta anm_eleft               ; no enemy paint pass is in progress
        sta dmg_show + 0
        sta dmg_show + 1
        sta dmg_show + 2
        sta q_pending
        sta q_which
        sta q_row
        sta q_stage
        sta q_cursor
        ; ---- 026-C: `mark_draw` IS A SET NOW, SO ITS EMPTY VALUE IS ZERO ----
        ; It held `CB_NO_MARK` because it NAMED the one enemy showing a mark,
        ; and zero would have meant enemy 0 -- 020-E.2's defect exactly. R01
        ; gives every combatant its own mark and R16 puts both sides in one
        ; system, so a single name cannot express what is drawn: it is now a
        ; BITMASK, one bit per slot, published by `bt_draw_marks` for a
        ; rendered-frame oracle to cross-check against the sprites.
        ;
        ; **THE SENTINEL RULE IS ABOUT A BYTE THAT NAMES SOMETHING, AND THIS
        ; ONE NO LONGER DOES.** A mask's zero means "none drawn", which is
        ; exactly right; `$FF` would mean all eight. The same distinction
        ; `bt_ehit` carries, and `test_the_presentation_group_starts_cleared`
        ; moved this byte between its two groups for the same reason.
        sta mark_draw
        ; The two that still NAME a combatant, and are therefore not zero.
        lda #CB_EMPTY
        sta anm_subject
        lda #CB_NO_MARK
        ; **AND `anm_shake` IS THE SAME HAZARD AGAIN.** 024-E-R2 §B gave it a
        ; reader: it now names the one enemy whose composited tiles are
        ; currently BLANKED, so zero would mean "enemy 0 is hidden" and the
        ; first frame of a battle would repaint a creature nothing had erased.
        ; It was zeroed with the rest of the group until this revision.
        sta anm_shake               ; still CB_NO_MARK: nothing is hidden
        rts
.endproc

; -----------------------------------------------------------------------------
; init_party -- slots 0..PTY_MAX-1 from the PERSISTENT party state.
;
; **THE PARTY'S BATTLE-LOCAL STATE IS DERIVED, NEVER COPIED BACK.** `pty_*`
; is the source of truth and this routine only reads it; `PARTY_STATE.md`'s
; rule that nothing derived is stored applies to PERSISTENT storage, and the
; six `cb_e*` statistics are a battle-local snapshot that dies with the
; scene. Today the snapshot equals the base value, because §4 forbids
; finalizing equipment effects so there is no formula to apply. **When one
; exists, this is the one place it goes** -- and the fact that the snapshot
; currently equals the base is asserted by a test, so the day the formula
; lands the test fails rather than the equipment silently doing nothing.
;
; AN UNOCCUPIED PARTY SLOT IS AN EMPTY COMBATANT, not a skipped one. The
; slot's twenty fields are written either way, so no slot can carry
; exploration's attribute data into a battle. `party_count` is deliberately
; not consulted: a party of two may occupy slots 0 and 3.
; -----------------------------------------------------------------------------
.proc init_party
        ldx #PTY_MAX - 1
slot:
        stx tmp0
        lda pty_id, x
        cmp #PTY_EMPTY
        beq empty

        ; ---- a live member ----
        sta cb_id, x                ; X < PTY_MAX <= CB_MAX, so this is slot X
        lda pty_hp_lo, x
        sta cb_hp_lo, x
        lda pty_hp_hi, x
        sta cb_hp_hi, x
        lda pty_atk, x
        sta cb_eatk, x
        lda pty_def, x
        sta cb_edef, x
        lda pty_agi, x
        sta cb_eagi, x
        lda pty_mag, x
        sta cb_emag, x
        lda pty_res, x
        sta cb_eres, x
        lda pty_lck, x
        sta cb_elck, x

        ; ---- liveness ----
        ; **A MEMBER AT ZERO HP ENTERS THE BATTLE INCAPACITATED**, which is
        ; the only answer that does not invent a healing rule: exploration
        ; can reduce a member to zero and `party_put` accepts it, so a
        ; battle must be able to represent it. CB_F_LIVE says the slot holds
        ; someone; CB_F_ALIVE says they can act.
        lda pty_hp_lo, x
        ora pty_hp_hi, x
        beq down
        lda #CB_F_LIVE | CB_F_ALIVE
        jmp store_flags
down:
        lda #CB_F_LIVE
store_flags:
        sta cb_flags, x
        jmp party_tail

empty:
        lda #CB_EMPTY
        sta cb_id, x
        lda #0
        sta cb_flags, x             ; not even CB_F_LIVE
        sta cb_hp_lo, x
        sta cb_hp_hi, x
        sta cb_eatk, x
        sta cb_edef, x
        sta cb_eagi, x
        sta cb_emag, x
        sta cb_eres, x
        sta cb_elck, x
        ; fall through

party_tail:
        ; A PARTY MEMBER HAS NO AI CLASS, and zero is `BT_AI_PASSIVE` rather
        ; than "none" -- so it is written explicitly here rather than left to
        ; `clear_volatile`, which `init_enemies` calls AFTER loading the
        ; authored class and must not overwrite it.
        lda #0
        sta cb_ai, x
        jsr clear_volatile          ; statuses, mark, initiative, limit
        ; ---- F5-UI-001 FOUND THIS: SEED THE LIMITED-USE CHARGES ----
        ; **`clear_volatile` ZEROES `cb_limit` AND NOTHING EVER SEEDED IT, SO
        ; EVERY LIMITED-USE ABILITY WAS PERMANENTLY UNUSABLE.**
        ; `abil_affordable`'s CK_LIMITED arm refuses an empty nibble, and the
        ; nibble was empty for the whole battle -- so WAKEN could never be
        ; cast, in any formation, by any character. Nothing failed: the
        ; refusal is pre-commit and consumes no turn, so the menu simply did
        ; not respond and no oracle read a charge count. It became visible
        ; the moment the row showed `X0`, which is the tenth defect in this
        ; milestone that measurement found and reading did not.
        jsr init_limits

next:
        ldx tmp0
        dex
        ; **`bpl slot` SAT AT EXACTLY -128 AND THE NEXT CHANGE HIT IT**, as
        ; CLAUDE.md predicted it would. Two more bytes buy the room: the
        ; branch now skips a `jmp`, so nothing inside `init_party` is
        ; constrained by the backward branch limit again.
        bmi exit
        jmp slot
exit:   rts
.endproc

; -----------------------------------------------------------------------------
; init_limits -- party slot X's limited-use charge nibbles. X is preserved.
;
; `cb_limit` holds two counters, a nibble each, selected by an ability's
; authored `slot`. An ability's authored AMOUNT is its ALLOWANCE for the
; battle -- `abil_limit_dec` spends one charge per use regardless of it --
; so the allowance is what is loaded here, once, at battle initialization.
;
; **RESOLVED THROUGH `pty_id`, NOT THE SLOT**, for the reason
; `bt_sub_ability` and `bt_member_name` already are: a party of two may
; occupy slots 0 and 3, and indexing the roster by slot would give a member
; someone else's charges. The character id is BOUNDED before it indexes --
; the `ent_def` hazard.
;
; Two abilities sharing a slot would OR their allowances together, which is
; why the asset compiler refuses that; this routine does not re-check it.
;
; Clobbers A, Y, `tmp1`, `tmp2` and `tmp3`.
; -----------------------------------------------------------------------------
.proc init_limits
        lda pty_id, x
        cmp #BT_CHAR_COUNT
        bcs done                    ; PTY_EMPTY included: no list, no charges
        asl a                       ; x AB_PER_CHARACTER, which is 4
        asl a
        sta tmp1                    ; the member's base index
        lda #0
        sta tmp2                    ; the accumulated nibble pair
        sta tmp3                    ; the position in the member's list
abil:
        lda tmp1
        clc
        adc tmp3
        tay
        lda bt_char_abil, y
        cmp #AB_EMPTY
        beq step
        tay                         ; Y = the ability id
        lda bt_abil_ckind, y
        cmp #CK_LIMITED
        bne step
        lda bt_abil_camt, y
        and #$0F                    ; a nibble; the compiler refuses over 9
        ; **THE SLOT DECIDES WHICH HALF, AND THE ALLOWANCE IS ON THE STACK
        ; ACROSS THE TEST** -- `lda bt_abil_cslot, y` needs A, and `sty` has
        ; no absolute-X form to park it in, which is the `abil_pay` note
        ; again.
        pha
        lda bt_abil_cslot, y
        beq low
        pla
        asl a
        asl a
        asl a
        asl a
        jmp merge
low:    pla
merge:
        ora tmp2
        sta tmp2
step:
        inc tmp3
        lda tmp3
        cmp #AB_PER_CHARACTER
        bne abil
        lda tmp2
        sta cb_limit, x
done:   rts
.endproc

; -----------------------------------------------------------------------------
; init_enemies -- slots CB_ENEMY_BASE..CB_MAX-1 from the SELECTED FORMATION.
;
; **EVERY ENEMY SLOT IS RE-ESTABLISHED, UNCONDITIONALLY, EVERY TIME THIS
; RUNS** -- 022-C interim review §1. There is no comparison against what the
; slot held, so a formation whose definition ids and slot positions are
; identical to the outgoing one still produces four brand-new instances at
; full HP with no mark and no status. A formation that repeats a definition
; in two slots produces two independent instances, because the slot index and
; not the definition decides where each field is written.
;
; THE ROSTER IS READ THROUGH WINDOW B. `bt_form_edef` is in bank 6 and the
; index is `form * BT_FORM_EDEF_STRIDE + i`, computed with shifts because
; the stride is four. The formation index is `bt_sel >> 4`, which is
; `bt_form_index`'s arithmetic -- repeated here rather than called, because
; `bt_form_index` is in bank 4 and bank 4 is not mapped.
; -----------------------------------------------------------------------------
.proc init_enemies
        ; tmp1 = the formation's base index into bt_form_edef.
        lda bt_sel
        lsr a
        lsr a
        lsr a
        lsr a                       ; the formation index
        asl a
        asl a                       ; * BT_FORM_EDEF_STRIDE, which is 4
        sta tmp1

        ldx #0                      ; X = the enemy ORDINAL, 0..CB_ENEMY_MAX-1
slot:
        stx tmp0
        txa
        clc
        adc tmp1
        tay                         ; Y = the roster offset
        lda bt_form_edef, y         ; <- window B
        tay                         ; Y = the DEFINITION id, or $FF
        ldx tmp0
        inx
        inx
        inx
        inx                         ; X = CB_ENEMY_BASE + ordinal
        .assert ::CB_ENEMY_BASE = 4, error, "init_enemies walks the ordinal to the slot with four INX: CB_ENEMY_BASE changed"
        cpy #CB_EMPTY
        beq empty

        ; ---- a live instance ----
        tya
        sta cb_id, x                ; the DEFINITION id, which is what an
                                    ; enemy's identity is: there is no
                                    ; per-instance authored record
        lda bt_edef_hp_lo, y
        sta cb_hp_lo, x
        lda bt_edef_hp_hi, y
        sta cb_hp_hi, x
        lda bt_edef_att, y
        sta cb_eatk, x
        lda bt_edef_def, y
        sta cb_edef, x
        lda bt_edef_agi, y
        sta cb_eagi, x
        lda bt_edef_mag, y
        sta cb_emag, x
        lda bt_edef_res, y
        sta cb_eres, x
        lda bt_edef_luc, y
        sta cb_elck, x
        lda bt_edef_ai, y
        sta cb_ai, x
        ; **AN AUTHORED HP OF ZERO IS UNREPRESENTABLE**: the asset compiler
        ; refuses `hp` below 1, so an enemy instance is always alive at
        ; initialization and there is no incapacitated-on-arrival case to
        ; branch for. That is a COMPILE-TIME guarantee, which is why there
        ; is no run-time check here; `HostBattleEnemyCombatStats` asserts the
        ; compiler still refuses zero.
        lda #CB_F_LIVE | CB_F_ENEMY | CB_F_ALIVE
        sta cb_flags, x
        jsr clear_volatile
        jmp next

empty:
        lda #CB_EMPTY
        sta cb_id, x
        lda #0
        sta cb_flags, x
        sta cb_hp_lo, x
        sta cb_hp_hi, x
        sta cb_eatk, x
        sta cb_edef, x
        sta cb_eagi, x
        sta cb_emag, x
        sta cb_eres, x
        sta cb_elck, x
        sta cb_ai, x
        jsr clear_volatile

next:
        ldx tmp0
        inx
        cpx #CB_ENEMY_MAX
        bcs :+
        jmp slot                    ; `bcc slot` is 137 bytes out of range
:       rts
.endproc

; -----------------------------------------------------------------------------
; clear_volatile -- slot X's per-round fields, to their documented initial
;                   representation.
;
; Factored because the live and empty paths of both initializers need exactly
; the same eight writes, and a second copy is how two of them would come to
; disagree. **`cb_mark` IS CB_NO_MARK AND NOT ZERO** -- 020-E.2's Resonance
; defect was precisely a mark byte "cleared" to 0, which names enemy 0.
;
; X is preserved. A and the flags are not.
; -----------------------------------------------------------------------------
.proc clear_volatile
        lda #0
        sta cb_init, x
        sta cb_tie, x
        sta cb_st_incap, x
        sta cb_st_speed, x
        sta cb_st_pois_sil, x
        sta cb_st_blind, x
        sta cb_mark_meta, x
        sta cb_limit, x
        lda #CB_NO_MARK
        sta cb_mark, x
        rts
.endproc
