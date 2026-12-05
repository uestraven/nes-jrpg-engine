; -----------------------------------------------------------------------------
; stress.s -- integrated repeatable workload.
;
; Every frame, in this order:
;   1. advance the iteration counter
;   2. select PRG bank (iteration AND 63) into window A and verify its signature
;      header; a mismatch increments the error counter
;   3. select CHR unit 8 + (iteration AND 127) into the 1 KiB window R2, which is
;      the sprite pattern table, so the sprites visibly change every frame
;   4. reposition 32 sprites in the OAM shadow buffer (uploaded by OAM DMA)
;   5. queue a bounded 32-byte nametable update
;   6. keep a tone playing on pulse 1
;   7. change the horizontal scroll
;   8. refresh the on-screen counters
;
; The workload is driven by a counter, not by randomness, so two runs of the same
; length perform exactly the same work and the error count is comparable.
;
; Battery-backed save memory is never written here: a stress test that rewrote
; NVRAM thousands of times per minute would wear the cells for no diagnostic
; benefit. B exits and restores the default banking configuration.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

C_VAL    = COL_LEFT + 12
R_ITER   = ROW_BODY
R_ERR    = ROW_BODY + 1
R_PRG    = ROW_BODY + 2
R_CHR    = ROW_BODY + 3
R_SPR    = ROW_BODY + 4
R_MISSED = ROW_BODY + 5
R_INFO   = ROW_BODY + 7
R_CANVAS = 21

STRESS_SPRITES = 32
STRESS_VRAM    = 32

.segment "DIAG2"

.proc stress_enter
        jsr diag_screen_begin
        lda #0
        sta iter_count
        sta iter_count+1
        sta err_count
        sta err_count+1
        sta anim_phase
        sta missed_count
        sta missed_count+1
        lda #STRESS_SPRITES
        sta sprite_count

        lda #<str_str_sub
        sta ptr
        lda #>str_str_sub
        sta ptr+1
        jsr diag_header

        ldy #0
labels:
        sty cnt0
        lda lbl_lo, y
        sta ptr
        lda lbl_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #R_ITER
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #6
        bne labels

        ldy #0
info:
        sty cnt0
        lda info_lo, y
        sta ptr
        lda info_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #R_INFO
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #5
        bne info

        jsr diag_footer

        lda #0
        jsr apu_channel_test
        jmp diag_screen_end
.endproc

.proc stress_update
        inc anim_phase
        inc iter_count
        bne :+
        inc iter_count+1
:

        ; ---- PRG bank switch and verification ----
        lda iter_count
        and #$3F
        sta stress_bank
        jsr mmc3_set_prg_a
        lda PRG_WINDOW_A + 0
        cmp #$A5
        bne prg_error
        lda PRG_WINDOW_A + 1
        cmp #$5A
        bne prg_error
        lda PRG_WINDOW_A + 2
        cmp stress_bank
        beq prg_ok
prg_error:
        inc err_count
        bne prg_ok
        inc err_count+1
prg_ok:

        ; ---- CHR bank switch: visible through the sprite pattern table ----
        lda iter_count
        and #$7F
        clc
        adc #8                      ; first signature unit
        sta stress_chr
        ldx #2
        jsr mmc3_set_chr_reg

        ; ---- sprites ----
        jsr animate_sprites

        ; ---- bounded VRAM update ----
        jsr vram_block

        ; ---- audio ----
        lda audio_playing
        bne :+
        lda #0
        jsr apu_channel_test
:

        ; ---- scroll ----
        inc scroll_x

        jmp draw_values
.endproc

.proc animate_sprites
        lda #$FF
        ldx #0
:       sta oam_buffer, x
        inx
        bne :-

        ldy #0
place:
        tya
        asl a
        clc
        adc anim_phase
        and #$1F
        tax
        lda sintab, x
        clc
        adc #104
        sta tmp6

        tya
        asl a
        asl a
        tax
        lda tmp6
        sta oam_buffer, x
        inx
        tya
        and #$03                    ; tiles 0..3 of the selected CHR unit
        sta oam_buffer, x
        inx
        tya
        and #$03
        sta oam_buffer, x
        inx
        tya
        asl a
        asl a
        asl a                       ; 8-pixel spacing
        clc
        adc #8
        sta oam_buffer, x
        iny
        cpy #STRESS_SPRITES
        bne place
        lda #1
        sta oam_dirty
        rts
.endproc

.proc vram_block
        ldx #0
build:
        txa
        clc
        adc anim_phase
        and #$03
        clc
        adc #TILE_BAR_EMPTY
        sta text_buf, x
        inx
        cpx #STRESS_VRAM
        bne build

        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda #STRESS_VRAM
        sta tmp3
        lda #0
        sta tmp2
        lda #>(VRAM_NT0 + R_CANVAS * 32)
        sta tmp0
        lda #<(VRAM_NT0 + R_CANVAS * 32)
        sta tmp1
        jmp queue_write_bytes
.endproc

.proc draw_values
        lda iter_count
        sta tmp4
        lda iter_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_ITER
        jsr text_cursor_set
        jsr text_dec16

        lda err_count
        sta tmp4
        lda err_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_ERR
        jsr text_cursor_set
        jsr text_dec16

        lda #C_VAL
        ldx #R_PRG
        jsr text_cursor_set
        lda stress_bank
        jsr text_dec8

        lda #C_VAL
        ldx #R_CHR
        jsr text_cursor_set
        lda stress_chr
        jsr text_dec8

        lda #C_VAL
        ldx #R_SPR
        jsr text_cursor_set
        lda #STRESS_SPRITES
        jsr text_dec8

        lda missed_count
        sta tmp4
        lda missed_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_MISSED
        jsr text_cursor_set
        jsr text_dec16

        jmp diag_back_check
.endproc

.segment "DIAGRO2"

str_str_sub: .asciiz "STRESS TEST"

lbl_lo: .byte <sl0, <sl1, <sl2, <sl3, <sl4, <sl5
lbl_hi: .byte >sl0, >sl1, >sl2, >sl3, >sl4, >sl5
sl0: .asciiz "ITERATIONS :"
sl1: .asciiz "ERRORS     :"
sl2: .asciiz "PRG BANK   :"
sl3: .asciiz "CHR UNIT   :"
sl4: .asciiz "SPRITES    :"
sl5: .asciiz "MISSED     :"

info_lo: .byte <si0, <si1, <si2, <si3, <si4
info_hi: .byte >si0, >si1, >si2, >si3, >si4
si0: .asciiz "INTEGRATED WORKLOAD:"
si1: .asciiz "BG + SPRITES + OAM DMA + PAD"
si2: .asciiz "+ AUDIO + PRG AND CHR BANKS"
si3: .asciiz "+ SCROLL, EVERY FRAME."
si4: .asciiz "NO SAVE MEMORY WRITES."

sintab:
        .byte 32, 38, 44, 50, 54, 58, 61, 63
        .byte 63, 61, 58, 54, 50, 44, 38, 32
        .byte 26, 20, 14, 10,  6,  3,  1,  0
        .byte  0,  1,  3,  6, 10, 14, 20, 26
