; -----------------------------------------------------------------------------
; mirror.s -- nametable mirroring diagnostic.
;
; MMC3 $A000 bit 0 selects the nametable arrangement:
;   0  vertical mirroring   -- $2000 aliases $2800, $2400 aliases $2C00
;                              (the two pages sit side by side: horizontal scroll)
;   1  horizontal mirroring -- $2000 aliases $2400, $2800 aliases $2C00
;                              (the two pages sit stacked: vertical scroll)
;
; Automated part: four distinct marker bytes are written and then read back
; through the addresses that must alias them. A board or mapper that mirrors the
; wrong way, or that does not respond to $A000 at all, returns the wrong marker.
;
; Visible part: nametable 1 is filled with a dither pattern and labelled, while
; nametable 0 holds this text. Scrolling right by half a screen shows the
; adjacent page -- which in vertical mirroring is the dithered page 1, and in
; horizontal mirroring is page 0 again, i.e. this text repeated.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

MK_V0 = $11
MK_V1 = $22
MK_H0 = $33
MK_H1 = $44

C_VAL   = COL_LEFT + 8
R_MODE  = ROW_BODY
R_HELP  = ROW_BODY + 1
R_CHECK = ROW_BODY + 3
R_SCROLL = ROW_BODY + 9

.segment "DIAG"

.proc mirror_enter
        jsr diag_screen_begin
        jsr run_alias_checks

        lda #0
        sta mirror_sel
        jsr apply_mode
        lda #0
        sta scroll_x

        jsr fill_page_b

        lda #<str_mir_sub
        sta ptr
        lda #>str_mir_sub
        sta ptr+1
        jsr diag_header

        lda #<str_mir_mode
        sta ptr
        lda #>str_mir_mode
        sta ptr+1
        lda #COL_LEFT
        ldx #R_MODE
        jsr text_at

        lda #<str_mir_help
        sta ptr
        lda #>str_mir_help
        sta ptr+1
        lda #COL_LEFT
        ldx #R_HELP
        jsr text_at

        lda #<str_mir_checks
        sta ptr
        lda #>str_mir_checks
        sta ptr+1
        lda #COL_LEFT
        ldx #R_CHECK
        jsr text_at

        ldy #0
checks:
        sty cnt0
        lda chk_lbl_lo, y
        sta ptr
        lda chk_lbl_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #(R_CHECK + 1)
        tax
        lda #(COL_LEFT + 1)
        jsr text_at

        ldy cnt0
        lda mirror_res, y
        sta tmp6
        lda cnt0
        clc
        adc #(R_CHECK + 1)
        tax
        lda #(COL_LEFT + 19)
        jsr text_cursor_set
        lda tmp6
        jsr diag_print_pass_fail

        ldy cnt0
        iny
        cpy #4
        bne checks

        lda #<str_mir_scroll
        sta ptr
        lda #>str_mir_scroll
        sta ptr+1
        lda #COL_LEFT
        ldx #R_SCROLL
        jsr text_at

        jsr diag_footer
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; run_alias_checks -- forced blank only. Results land in mirror_res, 0 = pass.
; -----------------------------------------------------------------------------
.proc run_alias_checks
        lda #0
        sta tmp7                    ; result cursor
        lda #MMC3_MIRROR_VERT
        jsr mmc3_set_mirroring

        lda #$20
        sta tmp0
        lda #$00
        sta tmp1
        lda #MK_V0
        jsr ppu_write_byte
        lda #$24
        sta tmp0
        lda #$00
        sta tmp1
        lda #MK_V1
        jsr ppu_write_byte

        lda #$28
        sta tmp0
        lda #$00
        sta tmp1
        jsr ppu_read_byte
        cmp #MK_V0
        jsr store_result            ; mirror_res[0]
        lda #$2C
        sta tmp0
        lda #$00
        sta tmp1
        jsr ppu_read_byte
        cmp #MK_V1
        jsr store_result            ; mirror_res[1]

        lda #MMC3_MIRROR_HORZ
        jsr mmc3_set_mirroring

        lda #$20
        sta tmp0
        lda #$00
        sta tmp1
        lda #MK_H0
        jsr ppu_write_byte
        lda #$28
        sta tmp0
        lda #$00
        sta tmp1
        lda #MK_H1
        jsr ppu_write_byte

        lda #$24
        sta tmp0
        lda #$00
        sta tmp1
        jsr ppu_read_byte
        cmp #MK_H0
        jsr store_result            ; mirror_res[2]
        lda #$2C
        sta tmp0
        lda #$00
        sta tmp1
        jsr ppu_read_byte
        cmp #MK_H1
        jsr store_result            ; mirror_res[3]
        rts
.endproc

; -----------------------------------------------------------------------------
; store_result -- record the Z flag of the preceding compare as the next check
;                 result (0 = pass). tmp7 is the result cursor.
; -----------------------------------------------------------------------------
.proc store_result
        php
        ldx tmp7
        cpx #4
        bcs skip
        plp
        beq ok
        lda #1
        jmp save
ok:     lda #0
save:   sta mirror_res, x
        inc tmp7
        rts
skip:   plp
        rts
.endproc

; -----------------------------------------------------------------------------
; apply_mode -- program the MMC3 with the selected mirroring mode.
; -----------------------------------------------------------------------------
.proc apply_mode
        lda mirror_sel
        beq vert
        lda #MMC3_MIRROR_HORZ
        jmp mmc3_set_mirroring
vert:   lda #MMC3_MIRROR_VERT
        jmp mmc3_set_mirroring
.endproc

; -----------------------------------------------------------------------------
; fill_page_b -- forced blank only: fill nametable 1 with a dither pattern and
;                label it, so the adjacent page is unmistakable on screen.
; -----------------------------------------------------------------------------
.proc fill_page_b
        lda #>VRAM_NT1
        sta tmp0
        lda #<VRAM_NT1
        sta tmp1
        lda #TILE_DITHER50
        sta tmp2
        lda #<960
        sta tmp3
        lda #>960
        sta tmp4
        jsr ppu_fill_vram

        lda #>VRAM_AT1
        sta tmp0
        lda #<VRAM_AT1
        sta tmp1
        lda #0
        sta tmp2
        lda #64
        sta tmp3
        lda #0
        sta tmp4
        jsr ppu_fill_vram

        ; "PAGE 1" label, written straight into nametable 1
        lda #<str_page1
        sta ptr
        lda #>str_page1
        sta ptr+1
        ldy #0
copy:   lda (ptr), y
        beq emit
        sec
        sbc #32
        sta text_buf, y
        iny
        bne copy
emit:   sty tmp3
        lda #>(VRAM_NT1 + 14 * 32 + 12)
        sta tmp0
        lda #<(VRAM_NT1 + 14 * 32 + 12)
        sta tmp1
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        jmp ppu_write_vram
.endproc

.proc mirror_update
        lda pad1_new
        and #PAD_A
        beq check_scroll
        lda mirror_sel
        eor #$01
        sta mirror_sel
        jsr apply_mode

check_scroll:
        lda pad1_new
        and #PAD_RIGHT
        beq check_left
        lda #128
        sta scroll_x
check_left:
        lda pad1_new
        and #PAD_LEFT
        beq refresh
        lda #0
        sta scroll_x

refresh:
        ldx mirror_sel
        lda mode_lo, x
        sta ptr
        lda mode_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_MODE
        jsr text_at

        lda #(COL_LEFT + 10)
        ldx #R_SCROLL
        jsr text_cursor_set
        lda scroll_x
        jsr text_dec8

        jmp diag_back_check
.endproc

.segment "DIAGRO"

str_mir_sub:    .asciiz "MIRRORING TEST"
str_mir_mode:   .asciiz "MODE  :"
str_mir_help:   .asciiz "A: TOGGLE  L/R: SCROLL"
str_mir_checks: .asciiz "ALIAS CHECKS"
str_mir_scroll: .asciiz "SCROLL X:"
str_page1:      .asciiz "PAGE 1"

mode_lo: .byte <md0, <md1
mode_hi: .byte >md0, >md1
md0: .asciiz "VERTICAL  "
md1: .asciiz "HORIZONTAL"

chk_lbl_lo: .byte <ck0, <ck1, <ck2, <ck3
chk_lbl_hi: .byte >ck0, >ck1, >ck2, >ck3
ck0: .asciiz "VERT 2800 = 2000"
ck1: .asciiz "VERT 2C00 = 2400"
ck2: .asciiz "HORZ 2400 = 2000"
ck3: .asciiz "HORZ 2C00 = 2800"
