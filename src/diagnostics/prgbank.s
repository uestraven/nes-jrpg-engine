; -----------------------------------------------------------------------------
; prgbank.s -- PRG ROM banking diagnostic.
;
; What this test actually proves, and why it is built this way:
;
;   * Every one of the 64 8 KiB banks carries a per-bank-unique signature block
;     (4-byte header + 32-byte table, see src/hardware/mapper/bank_sig.inc). The
;     test recomputes the expected bytes on the 6502 from the bank number. A
;     board that aliases two banks, or that ignores the upper bank-select bits,
;     therefore fails: the data it returns belongs to a different bank. Merely
;     accepting a write to $8000/$8001 is not enough to pass.
;
;   * Both switchable windows are swept. While window A is being swept, window B
;     is parked on a reference bank and re-checked after every step, and vice
;     versa, which catches a board that lets one bank register disturb the other.
;
;   * Execution from a switchable bank is exercised too: each bank's identity
;     routine at bank offset $40 is called through window A and must report its
;     own bank number. That proves the bank is not just readable but executable.
;
;   * The fixed banks 62 and 63 are included in the sweep: the MMC3 can select
;     them through R6/R7 like any other bank, and the diagnostic code itself
;     continues to run from the hardwired $C000-$FFFF windows throughout.
;
; The work is spread over frames (BANKS_PER_STEP per frame) so the frame
; scheduler keeps running and the screen stays responsive.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "bank_sig.inc"

BANKS_PER_STEP = 4
PRG_BANKS      = 64
REF_BANK_A     = 0              ; window A parking bank during the phase B sweep
REF_BANK_B     = 1              ; window B parking bank during the phase A sweep
MAX_FAIL_SHOWN = 8

PHASE_A = 0
PHASE_B = 1

ST_IDLE = 0
ST_RUN  = 1
ST_DONE = 2

C_VAL  = COL_LEFT + 8
R_INFO = ROW_BODY
R_PHASE = ROW_BODY + 3
R_BANK  = ROW_BODY + 4
R_PASS  = ROW_BODY + 5
R_FAIL  = ROW_BODY + 6
R_STATE = ROW_BODY + 7
R_LIST  = ROW_BODY + 9
R_OBS   = ROW_BODY + 11

.segment "DIAG"

.proc prgbank_enter
        jsr diag_screen_begin
        jsr reset_results

        lda #<str_prg_sub
        sta ptr
        lda #>str_prg_sub
        sta ptr+1
        jsr diag_header

        lda #<str_prg_info1
        sta ptr
        lda #>str_prg_info1
        sta ptr+1
        lda #COL_LEFT
        ldx #R_INFO
        jsr text_at
        lda #<str_prg_info2
        sta ptr
        lda #>str_prg_info2
        sta ptr+1
        lda #COL_LEFT
        ldx #(R_INFO + 1)
        jsr text_at

        ldy #0
labels:
        sty cnt0
        lda lbl_lo, y
        sta ptr
        lda lbl_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #R_PHASE
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #5
        bne labels

        lda #<str_prg_failed
        sta ptr
        lda #>str_prg_failed
        sta ptr+1
        lda #COL_LEFT
        ldx #R_LIST
        jsr text_at

        lda #<str_prg_obs
        sta ptr
        lda #>str_prg_obs
        sta ptr+1
        lda #COL_LEFT
        ldx #R_OBS
        jsr text_at

        lda #<str_prg_help
        sta ptr
        lda #>str_prg_help
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_FOOTER
        jsr text_at

        jmp diag_screen_end
.endproc

.proc reset_results
        lda #ST_IDLE
        sta test_state
        lda #0
        sta test_index
        sta sub_page
        sta prg_fail_count
        sta pass_count
        sta pass_count+1
        sta fail_count
        sta fail_count+1
        sta prg_obs
        sta prg_obs+1
        sta prg_obs+2
        sta prg_obs+3
        rts
.endproc

.proc prgbank_update
        lda pad1_new
        and #PAD_A
        beq running
        jsr reset_results
        lda #32                     ; clear the stale failing-bank row
        sta tmp3
        lda #0
        sta tmp4
        lda #COL_LEFT
        ldx #(R_LIST + 1)
        jsr text_fill
        lda #ST_RUN
        sta test_state
        lda #REF_BANK_B             ; park window B for the phase A sweep
        jsr mmc3_set_prg_b

running:
        lda test_state
        cmp #ST_RUN
        bne refresh

        ; The per-frame counter must live in memory: verify_sig uses X.
        lda #BANKS_PER_STEP
        sta cnt1
step:
        jsr verify_one
        lda test_state
        cmp #ST_RUN
        bne refresh
        dec cnt1
        bne step

refresh:
        jmp draw_state
.endproc

; -----------------------------------------------------------------------------
; verify_one -- verify the bank at test_index for the current phase, then
;               advance. Switches phase, and finally finishes, as the sweep
;               runs off the end.
; -----------------------------------------------------------------------------
.proc verify_one
        lda sub_page
        bne phase_b

        ; ---- phase A: sweep window A, window B parked on REF_BANK_B ----
        lda test_index
        sta tmp6
        jsr mmc3_set_prg_a
        lda #<PRG_WINDOW_A
        sta ptr
        lda #>PRG_WINDOW_A
        sta ptr+1
        jsr verify_sig
        bcs failed

        lda test_index              ; executable from window A?
        sta tmp6
        jsr PRG_WINDOW_A + BANK_SIG_IDENT_OFF
        cmp tmp6
        bne failed

        lda #REF_BANK_B             ; window B must be undisturbed
        sta tmp6
        lda #<PRG_WINDOW_B
        sta ptr
        lda #>PRG_WINDOW_B
        sta ptr+1
        jsr verify_sig
        bcs failed
        jmp passed

        ; ---- phase B: sweep window B, window A parked on REF_BANK_A ----
phase_b:
        lda test_index
        sta tmp6
        jsr mmc3_set_prg_b
        lda #<PRG_WINDOW_B
        sta ptr
        lda #>PRG_WINDOW_B
        sta ptr+1
        jsr verify_sig
        bcs failed

        lda #REF_BANK_A
        sta tmp6
        lda #<PRG_WINDOW_A
        sta ptr
        lda #>PRG_WINDOW_A
        sta ptr+1
        jsr verify_sig
        bcs failed
        jmp passed

passed:
        inc pass_count
        bne advance
        inc pass_count+1
        jmp advance

failed:
        inc fail_count
        bne :+
        inc fail_count+1
:       inc err_count
        bne :+
        inc err_count+1
:       ldx prg_fail_count
        cpx #16
        bcs advance
        lda test_index
        sta prg_fail_list, x
        inc prg_fail_count

advance:
        inc test_index
        lda test_index
        cmp #PRG_BANKS
        bcc done
        lda #0
        sta test_index
        lda sub_page
        bne finish
        lda #PHASE_B                ; start the window B sweep
        sta sub_page
        lda #REF_BANK_A
        jsr mmc3_set_prg_a
        rts
finish:
        lda #ST_DONE
        sta test_state
        jsr mmc3_default_banks
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; verify_sig -- tmp6 = expected bank number, ptr = window base address.
;               Returns carry clear on match, carry set on mismatch (and stores
;               the four observed header bytes in prg_obs for reporting).
;
; Expected table byte i = ((bank * 29 + i * 7) & $FF) EOR ((i * 2) & $FF); the
; bank * 29 term comes from bank29_table, and the i * 7 and i * 2 terms are
; accumulated as the loop walks the table.
; -----------------------------------------------------------------------------
.proc verify_sig
        ldy #0
        lda (ptr), y
        cmp #BANK_SIG_MAGIC0
        bne fail
        iny
        lda (ptr), y
        cmp #BANK_SIG_MAGIC1
        bne fail
        iny
        lda (ptr), y
        cmp tmp6
        bne fail
        iny
        lda (ptr), y
        eor #$FF
        cmp tmp6
        bne fail

        ldx tmp6
        lda bank29_table, x
        sta tmp5                    ; bank * 29
        lda #0
        sta tmp4                    ; i * 7
        sta tmp3                    ; i * 2
        ldy #BANK_SIG_TABLE_OFF
table:
        lda tmp5
        clc
        adc tmp4
        eor tmp3
        sta tmp2
        lda (ptr), y
        cmp tmp2
        bne fail
        lda tmp4
        clc
        adc #7
        sta tmp4
        lda tmp3
        clc
        adc #2
        sta tmp3
        iny
        cpy #(BANK_SIG_TABLE_OFF + BANK_SIG_TABLE_LEN)
        bne table
        clc
        rts

fail:
        ldy #0
        lda (ptr), y
        sta prg_obs
        iny
        lda (ptr), y
        sta prg_obs+1
        iny
        lda (ptr), y
        sta prg_obs+2
        iny
        lda (ptr), y
        sta prg_obs+3
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; draw_state -- refresh the progress block, then handle the back button.
; -----------------------------------------------------------------------------
.proc draw_state
        lda sub_page
        bne show_b
        lda #<str_win_a
        sta ptr
        lda #>str_win_a
        sta ptr+1
        jmp show_phase
show_b:
        lda #<str_win_b
        sta ptr
        lda #>str_win_b
        sta ptr+1
show_phase:
        lda #C_VAL
        ldx #R_PHASE
        jsr text_at

        lda #C_VAL
        ldx #R_BANK
        jsr text_cursor_set
        lda test_index
        jsr text_dec8

        lda pass_count
        sta tmp4
        lda pass_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_PASS
        jsr text_cursor_set
        jsr text_dec16

        lda fail_count
        sta tmp4
        lda fail_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_FAIL
        jsr text_cursor_set
        jsr text_dec16

        ldx test_state
        lda state_lo, x
        sta ptr
        lda state_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_STATE
        jsr text_at

        ; failing bank numbers, three digits each
        ldx #0
list:
        cpx prg_fail_count
        bcs list_done
        cpx #MAX_FAIL_SHOWN
        bcs list_done
        stx cnt0
        txa
        asl a
        asl a                       ; four columns per entry
        clc
        adc #COL_LEFT
        ldx #(R_LIST + 1)
        jsr text_cursor_set
        ldx cnt0
        lda prg_fail_list, x
        jsr text_dec8
        ldx cnt0
        inx
        cpx #MAX_FAIL_SHOWN
        bne list
list_done:

        ; observed header bytes of the most recent failure
        ldx #0
obs:
        stx cnt0
        lda obs_col, x
        ldx #(R_OBS + 1)
        jsr text_cursor_set
        ldx cnt0
        lda prg_obs, x
        jsr text_hex8
        ldx cnt0
        inx
        cpx #4
        bne obs

        jmp diag_back_check
.endproc

.segment "DIAGRO"

str_prg_sub:    .asciiz "PRG BANK TEST"
str_prg_info1:  .asciiz "64 X 8KB = 512KB, BOTH"
str_prg_info2:  .asciiz "SWITCHABLE WINDOWS, EXEC."
str_prg_failed: .asciiz "FAILING BANKS:"
str_prg_obs:    .asciiz "OBSERVED HEADER:"
str_prg_help:   .asciiz "A: RUN    B: BACK TO MENU"
str_win_a:      .asciiz "WINDOW A 8000"
str_win_b:      .asciiz "WINDOW B A000"

lbl_lo: .byte <pl0, <pl1, <pl2, <pl3, <pl4
lbl_hi: .byte >pl0, >pl1, >pl2, >pl3, >pl4
pl0: .asciiz "PHASE :"
pl1: .asciiz "BANK  :"
pl2: .asciiz "PASS  :"
pl3: .asciiz "FAIL  :"
pl4: .asciiz "STATE :"

state_lo: .byte <st0, <st1, <st2
state_hi: .byte >st0, >st1, >st2
st0: .asciiz "IDLE      "
st1: .asciiz "RUNNING   "
st2: .asciiz "FINISHED  "

obs_col: .byte COL_LEFT, COL_LEFT + 3, COL_LEFT + 6, COL_LEFT + 9

; bank * 29 modulo 256, for all 64 PRG banks.
bank29_table:
        .repeat 64, i
                .byte (i * 29) & $FF
        .endrepeat
