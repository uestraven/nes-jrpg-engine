; -----------------------------------------------------------------------------
; menu.s -- the diagnostic main menu.
;
; Layout is kept inside a conservative CRT-safe area (columns 2..29,
; rows 2..27), so every line remains readable on a consumer CRT that overscans.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

MENU_ROW0  = 8
MENU_COUNT = 10

.segment "DIAG"

.proc menu_enter
        jsr diag_screen_begin

        lda #<str_menu_sub
        sta ptr
        lda #>str_menu_sub
        sta ptr+1
        jsr diag_header

        lda #<str_build
        sta ptr
        lda #>str_build
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_BODY
        jsr text_at
        lda #<str_build_id
        sta ptr
        lda #>str_build_id
        sta ptr+1
        lda #(COL_LEFT + 7)
        ldx #ROW_BODY
        jsr text_at

        ldx #0
items:
        stx cnt0
        lda menu_items_lo, x
        sta ptr
        lda menu_items_hi, x
        sta ptr+1
        lda cnt0
        clc
        adc #MENU_ROW0
        tax
        lda #(COL_LEFT + 2)
        jsr text_at
        ldx cnt0
        inx
        cpx #MENU_COUNT
        bne items

        lda #TILE_CURSOR
        sta tmp4
        jsr draw_cursor

        lda #<str_menu_help
        sta ptr
        lda #>str_menu_help
        sta ptr+1
        lda #COL_LEFT
        ldx #(MENU_ROW0 + MENU_COUNT + 2)
        jsr text_at

        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; draw_cursor -- tmp4 = tile index, drawn in the cursor column of the selected
;                row. One-tile writes, so they always fit the update queue.
; -----------------------------------------------------------------------------
.proc draw_cursor
        lda #1
        sta tmp3
        lda menu_index
        clc
        adc #MENU_ROW0
        tax
        lda #COL_LEFT
        jmp text_fill
.endproc

.proc menu_update
        lda pad1_new
        and #(PAD_UP | PAD_DOWN)
        beq check_select

        lda #0                      ; erase the cursor at the old position
        sta tmp4
        jsr draw_cursor

        lda pad1_new
        and #PAD_UP
        beq move_down
        dec menu_index
        lda menu_index
        bpl place
        lda #(MENU_COUNT - 1)
        sta menu_index
        jmp place
move_down:
        inc menu_index
        lda menu_index
        cmp #MENU_COUNT
        bcc place
        lda #0
        sta menu_index
place:
        lda #TILE_CURSOR
        sta tmp4
        jsr draw_cursor

check_select:
        lda pad1_new
        and #PAD_A
        beq done
        lda menu_index
        clc
        adc #1                      ; menu entry 0 is state ST_STATUS (= 1)
        sta app_state
done:
        rts
.endproc

.segment "DIAGRO"

str_menu_sub:   .asciiz "HARDWARE DIAGNOSTICS"
str_build:      .asciiz "BUILD:"
str_menu_help:  .asciiz "D-PAD: MOVE   A: SELECT"

menu_items_lo:
        .byte <mi0, <mi1, <mi2, <mi3, <mi4, <mi5, <mi6, <mi7, <mi8, <mi9
menu_items_hi:
        .byte >mi0, >mi1, >mi2, >mi3, >mi4, >mi5, >mi6, >mi7, >mi8, >mi9

mi0:    .asciiz "SYSTEM STATUS"
mi1:    .asciiz "GRAPHICS TEST"
mi2:    .asciiz "CONTROLLER TEST"
mi3:    .asciiz "AUDIO TEST"
mi4:    .asciiz "PRG BANK TEST"
mi5:    .asciiz "CHR BANK TEST"
mi6:    .asciiz "MIRRORING TEST"
mi7:    .asciiz "SAVE MEMORY TEST"
mi8:    .asciiz "FRAME TIMING TEST"
mi9:    .asciiz "STRESS TEST"
