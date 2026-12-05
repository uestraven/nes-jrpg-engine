; -----------------------------------------------------------------------------
; status.s -- system status screen.
;
; The screen is split into two clearly separated blocks:
;
;   CONFIGURED -- values this ROM declares in its own NES 2.0 header and linker
;                 configuration. They are NOT probed from the cartridge or the
;                 console. A 512 KiB MMC3 board that is physically wired for
;                 less capacity would still show these numbers; only the PRG and
;                 CHR bank tests can tell you what the hardware really provides.
;
;   MEASURED   -- values observed by this running program.
; -----------------------------------------------------------------------------

.include "diag.inc"

C_LBL = COL_LEFT + 1
C_VAL = COL_LEFT + 13

CFG_LINES  = 6
MEAS_LINES = 5
ROW_MEAS   = ROW_BODY + 2 + CFG_LINES + 1

.segment "DIAG"

.proc status_enter
        jsr diag_screen_begin

        lda #<str_status_sub
        sta ptr
        lda #>str_status_sub
        sta ptr+1
        jsr diag_header

        lda #<str_cfg_head
        sta ptr
        lda #>str_cfg_head
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_BODY
        jsr text_at

        ldy #0
cfg_loop:
        sty cnt0
        lda cfg_lbl_lo, y
        sta ptr
        lda cfg_lbl_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #(ROW_BODY + 1)
        tax
        lda #C_LBL
        jsr text_at
        ldy cnt0
        lda cfg_val_lo, y
        sta ptr
        lda cfg_val_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #(ROW_BODY + 1)
        tax
        lda #C_VAL
        jsr text_at
        ldy cnt0
        iny
        cpy #CFG_LINES
        bne cfg_loop

        ; build identifier is a generated string, so it is drawn separately
        lda #<str_build_id
        sta ptr
        lda #>str_build_id
        sta ptr+1
        lda #C_VAL
        ldx #(ROW_BODY + 1 + CFG_LINES)
        jsr text_at
        lda #<str_lbl_build
        sta ptr
        lda #>str_lbl_build
        sta ptr+1
        lda #C_LBL
        ldx #(ROW_BODY + 1 + CFG_LINES)
        jsr text_at

        lda #<str_meas_head
        sta ptr
        lda #>str_meas_head
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_MEAS
        jsr text_at

        ldy #0
meas_loop:
        sty cnt0
        lda meas_lbl_lo, y
        sta ptr
        lda meas_lbl_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #(ROW_MEAS + 1)
        tax
        lda #C_LBL
        jsr text_at
        ldy cnt0
        iny
        cpy #MEAS_LINES
        bne meas_loop

        lda #<str_note1
        sta ptr
        lda #>str_note1
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_MEAS + MEAS_LINES + 2)
        jsr text_at
        lda #<str_note2
        sta ptr
        lda #>str_note2
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_MEAS + MEAS_LINES + 3)
        jsr text_at

        jsr diag_footer
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; status_update -- refresh the measured block. Four five-digit numbers and one
;                  hex byte: 4 * 9 + 6 = 42 queue bytes, well inside the
;                  256-byte queue and the vblank budget.
; -----------------------------------------------------------------------------
.proc status_update
        lda frame_count
        sta tmp4
        lda frame_count+1
        sta tmp5
        lda #C_VAL
        ldx #(ROW_MEAS + 1)
        jsr text_cursor_set
        jsr text_dec16

        lda missed_count
        sta tmp4
        lda missed_count+1
        sta tmp5
        lda #C_VAL
        ldx #(ROW_MEAS + 2)
        jsr text_cursor_set
        jsr text_dec16

        lda spare_lo
        sta tmp4
        lda spare_hi
        sta tmp5
        lda #C_VAL
        ldx #(ROW_MEAS + 3)
        jsr text_cursor_set
        jsr text_dec16

        lda #C_VAL
        ldx #(ROW_MEAS + 4)
        jsr text_cursor_set
        lda pad1
        jsr text_hex8

        lda #C_VAL
        ldx #(ROW_MEAS + 5)
        jsr text_cursor_set
        lda mmc3_banks + 6
        jsr text_dec8

        jmp diag_back_check
.endproc

.segment "DIAGRO"

str_status_sub: .asciiz "SYSTEM STATUS"
str_cfg_head:   .asciiz "CONFIGURED BY THIS ROM"
str_meas_head:  .asciiz "MEASURED THIS SESSION"
str_note1:      .asciiz "CONFIGURED VALUES ARE DECLARED,"
str_note2:      .asciiz "NOT DETECTED. SEE BANK TESTS."
str_lbl_build:  .asciiz "BUILD"

cfg_lbl_lo: .byte <cl0, <cl1, <cl2, <cl3, <cl4, <cl5
cfg_lbl_hi: .byte >cl0, >cl1, >cl2, >cl3, >cl4, >cl5
cfg_val_lo: .byte <cv0, <cv1, <cv2, <cv3, <cv4, <cv5
cfg_val_hi: .byte >cv0, >cv1, >cv2, >cv3, >cv4, >cv5

cl0: .asciiz "CONSOLE"
cv0: .asciiz "NTSC NES"
cl1: .asciiz "MAPPER"
cv1: .asciiz "4 MMC3"
cl2: .asciiz "PRG ROM"
cv2: .asciiz "512KB 64 BANKS"
cl3: .asciiz "CHR ROM"
cv3: .asciiz "256KB 256 UNITS"
cl4: .asciiz "PRG NVRAM"
cv4: .asciiz "8KB BATTERY"
cl5: .asciiz "MIRRORING"
cv5: .asciiz "MAPPER CTRL"

meas_lbl_lo: .byte <ml0, <ml1, <ml2, <ml3, <ml4
meas_lbl_hi: .byte >ml0, >ml1, >ml2, >ml3, >ml4
ml0: .asciiz "FRAMES"
ml1: .asciiz "MISSED"
ml2: .asciiz "IDLE COUNT"
ml3: .asciiz "PAD1 HEX"
ml4: .asciiz "PRG WIN A"
