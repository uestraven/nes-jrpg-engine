; M2-F.2 PLANNING ONLY -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; §8: concrete fixed-bank dispatch alternatives, written out so the byte cost
; of each is MEASURED rather than estimated. Bank 63 world-code occupancy is
; 4,290 of the ratified 4,295 ceiling -- FIVE bytes -- so the difference
; between 8 and 21 bytes decides whether an additional authorization request
; is needed and how large it is.
;
; **ROUTING ORDINARY INITIATIVE PROGRESSION THROUGH `battle_compose` IS
; EXCLUDED**, per §8: that routine runs in forced blank and exists to
; recompose a scene. A scheduler tick on an ordinary interactive frame has no
; business there, and the earlier proposal suggested it only because the call
; site already existed. Withdrawn.

        .setcpu "6502"

COMBAT_BANK = 5
; **ABSOLUTE, NOT ZERO PAGE, AND THE FIRST MEASUREMENT GOT THIS WRONG.**
; `far_bank`, `far_addr` and `bt_flags` all live in BSS at $06xx, so every
; `sta` against them is THREE bytes. Declared in zero page here, the first
; run measured alternative 1 at 13 bytes against the 18 that M2-F.1's
; identical trampoline actually occupies -- a 28% understatement of the very
; figure the fixed-bank decision turns on.
far_bank  = $0620
far_addr  = $0621
bt_flags  = $0623
BT_F_SCHED = $40                ; a spare bt_flags bit, planning value only
cb_initialize = $8000
cb_schedule   = $8100           ; the scheduler entry, also in bank 5

        .segment "DISP1"

; ---------------------------------------------------------------------------
; ALTERNATIVE 1 -- A SECOND TRAMPOLINE.
;
; The literal M2-F.1 shape, duplicated: one more fixed-bank routine whose only
; job is to name a different bank-5 entry point.
; ---------------------------------------------------------------------------
.export d1_schedule
.proc d1_schedule
        lda #COMBAT_BANK
        sta far_bank
        lda #<cb_schedule
        sta far_addr
        lda #>cb_schedule
        sta far_addr + 1
        jmp far_call
.endproc

        .segment "DISP2"

; ---------------------------------------------------------------------------
; ALTERNATIVE 2 -- ONE PARAMETERISED TRAMPOLINE, REPLACING BOTH.
;
; Y selects the bank-5 entry from a two-entry table. `battle_init_combat`
; becomes `ldy #0 / jsr d2_enter` and the scheduler `ldy #1 / jsr d2_enter`,
; so the 18 bytes M2-F.1 already spent are REUSED rather than duplicated and
; the increment is the table plus one call site.
;
; **Y SURVIVES THE FAR CALL** -- the ABI guarantees it -- but Y is consumed
; here before `far_call` runs, so no guarantee is relied on.
; ---------------------------------------------------------------------------
.export d2_enter
.proc d2_enter
        lda #COMBAT_BANK
        sta far_bank
        lda d2_lo, y
        sta far_addr
        lda d2_hi, y
        sta far_addr + 1
        jmp far_call
d2_lo:  .byte <cb_initialize, <cb_schedule
d2_hi:  .byte >cb_initialize, >cb_schedule
.endproc

        .segment "DISP3"

; ---------------------------------------------------------------------------
; ALTERNATIVE 3 -- A CONDITIONAL SECOND CALL IN THE EXISTING FRAME LOOP.
;
; `battle_enter`'s loop already makes one far call per frame to
; `battle_frame`. This adds a second, taken only when the scene has asked for
; scheduler work, so an ordinary interactive frame with nothing to schedule
; pays one flag test.
;
; The flag is a spare `bt_flags` bit set by bank 4 and cleared by bank 5,
; which costs no fixed bank at all -- the same arrangement `BT_F_NEWFORM`
; uses, and for the same reason.
; ---------------------------------------------------------------------------
.export d3_loop_addition
.proc d3_loop_addition
        lda bt_flags
        and #BT_F_SCHED
        beq no_work
        jsr d1_schedule         ; or d2_enter with ldy #1
no_work:
        rts                     ; in situ this falls through to the rest of
                                ; the loop; the `rts` is the harness's
.endproc

        .segment "DISP4"

; ---------------------------------------------------------------------------
; ALTERNATIVE 4 -- NO NEW FIXED-BANK CODE AT ALL.
;
; `battle_frame` already far-calls bank 4 every interactive frame. Let BANK 4
; own the decision: when scheduler work is pending, bank 4 returns a value
; the EXISTING loop already inspects, and the loop's existing
; `BT_F_REDRAW` branch shape is reused for a second condition.
;
; **THE COST IS THE BRANCH, NOT A TRAMPOLINE**: bank 4 cannot call bank 5
; itself -- that would be a nested far call, which §12.4 forbids -- so a
; fixed-bank crossing is unavoidable. What this alternative avoids is a
; SECOND trampoline, by making the existing one parameterised (alternative 2)
; and the call site conditional (alternative 3). It is the combination, not a
; fifth idea, and it is costed as such below.
; ---------------------------------------------------------------------------
.export d4_combined
.proc d4_combined
        lda bt_flags
        and #BT_F_SCHED
        beq skip
        ldy #1
        jsr d2_enter
skip:   rts
.endproc

        .segment "DISPX"
.export far_call
.proc far_call
        rts                     ; a stand-in: the real one is 26 bytes in
                                ; bank 63 and is NOT counted as new cost
.endproc
