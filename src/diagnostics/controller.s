; -----------------------------------------------------------------------------
; controller.s -- live controller state for all eight buttons.
;
; Both the held state and the newly-pressed state are shown, so a sticky or
; bouncing button is visible. Nothing here depends on an impossible input
; combination: every one of the eight buttons is independent on a standard
; controller, and simultaneous presses are reported by simply counting the held
; bits.
;
; B is itself under test, so it cannot double as the back button on a tap. The
; screen exits when B is held for one second (60 frames); a tap is reported in
; the B row like any other button.
;
; The two indicator columns are written as single vertical 8-byte runs (two
; queue commands, 24 bytes) rather than sixteen one-tile writes.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

ROW_HEAD = ROW_BODY
ROW_LIST = ROW_BODY + 2
C_NAME   = COL_LEFT + 1
C_HELD   = COL_LEFT + 11
C_NEW    = COL_LEFT + 17
EXIT_HOLD_FRAMES = 60

.segment "DIAG"

.proc controller_enter
        jsr diag_screen_begin
        lda #0
        sta hold_timer

        lda #<str_pad_sub
        sta ptr
        lda #>str_pad_sub
        sta ptr+1
        jsr diag_header

        lda #<str_pad_head
        sta ptr
        lda #>str_pad_head
        sta ptr+1
        lda #C_NAME
        ldx #ROW_HEAD
        jsr text_at

        ldy #0
names:
        sty cnt0
        lda btn_name_lo, y
        sta ptr
        lda btn_name_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #ROW_LIST
        tax
        lda #C_NAME
        jsr text_at
        ldy cnt0
        iny
        cpy #8
        bne names

        lda #<str_pad_hex
        sta ptr
        lda #>str_pad_hex
        sta ptr+1
        lda #C_NAME
        ldx #(ROW_LIST + 9)
        jsr text_at

        lda #<str_pad_count
        sta ptr
        lda #>str_pad_count
        sta ptr+1
        lda #C_NAME
        ldx #(ROW_LIST + 10)
        jsr text_at

        lda #<str_pad_exit
        sta ptr
        lda #>str_pad_exit
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_FOOTER
        jsr text_at

        jmp diag_screen_end
.endproc

.proc controller_update
        ; ---- build the two indicator columns in text_buf ----
        ldx #0
build:
        lda btn_mask, x
        and pad1
        beq held_off
        lda #TILE_SOLID1
        jmp held_store
held_off:
        lda #TILE_FRAME
held_store:
        sta text_buf, x

        lda btn_mask, x
        and pad1_new
        beq new_off
        lda #TILE_MARK_PASS
        jmp new_store
new_off:
        lda #0
new_store:
        sta text_buf + 8, x
        inx
        cpx #8
        bne build

        lda #C_HELD
        ldx #ROW_LIST
        jsr text_cursor_set
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda #8
        sta tmp3
        lda #Q_VERTICAL
        sta tmp2
        jsr queue_write_bytes

        lda #C_NEW
        ldx #ROW_LIST
        jsr text_cursor_set
        lda #<(text_buf + 8)
        sta ptr
        lda #>(text_buf + 8)
        sta ptr+1
        lda #8
        sta tmp3
        lda #Q_VERTICAL
        sta tmp2
        jsr queue_write_bytes

        ; ---- raw port values ----
        lda #(C_NAME + 10)
        ldx #(ROW_LIST + 9)
        jsr text_cursor_set
        lda pad1
        jsr text_hex8
        lda #(C_NAME + 19)
        ldx #(ROW_LIST + 9)
        jsr text_cursor_set
        lda pad2
        jsr text_hex8

        ; ---- number of buttons held simultaneously ----
        lda pad1
        ldx #0
        ldy #8
popcount:
        lsr a
        bcc :+
        inx
:       dey
        bne popcount
        stx tmp6
        lda #(C_NAME + 14)
        ldx #(ROW_LIST + 10)
        jsr text_cursor_set
        lda tmp6
        jsr text_dec8

        ; ---- exit gesture: hold B ----
        lda pad1
        and #PAD_B
        bne holding
        lda #0
        sta hold_timer
        rts
holding:
        inc hold_timer
        lda hold_timer
        cmp #EXIT_HOLD_FRAMES
        bcc done
        jsr apu_silence
        jsr mmc3_default_banks
        lda #ST_MENU
        sta app_state
done:
        rts
.endproc

.segment "DIAGRO"

str_pad_sub:    .asciiz "CONTROLLER TEST"
str_pad_head:   .asciiz "BUTTON     HELD  NEW"
str_pad_hex:    .asciiz "PAD1 HEX:    PAD2:"
str_pad_count:  .asciiz "HELD COUNT:"
str_pad_exit:   .asciiz "HOLD B 1 SEC TO EXIT"

; Bit masks in the order the buttons are listed on screen.
btn_mask:
        .byte PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT
        .byte PAD_A, PAD_B, PAD_SELECT, PAD_START
btn_name_lo:
        .byte <bn0, <bn1, <bn2, <bn3, <bn4, <bn5, <bn6, <bn7
btn_name_hi:
        .byte >bn0, >bn1, >bn2, >bn3, >bn4, >bn5, >bn6, >bn7
bn0:    .asciiz "UP"
bn1:    .asciiz "DOWN"
bn2:    .asciiz "LEFT"
bn3:    .asciiz "RIGHT"
bn4:    .asciiz "A"
bn5:    .asciiz "B"
bn6:    .asciiz "SELECT"
bn7:    .asciiz "START"
