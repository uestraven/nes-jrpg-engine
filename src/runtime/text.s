; -----------------------------------------------------------------------------
; text.s -- nametable text and fill helpers for the diagnostic interface.
;
; Character encoding: the CHR font occupies background tiles 0..62 for ASCII
; 32..94, so the tile index of a character is simply (ascii - 32). ASCII 95
; ('_') has no glyph -- tile 63 is the CHR unit 0 signature -- so diagnostic
; strings must not use it. tests/test_assets.py enforces that.
;
; Every routine here writes to nametable 0 ($2000). When rendering is enabled
; the write is appended to the vertical-blank update queue; when rendering is
; disabled (ppu_mask == 0) it is performed immediately. Callers therefore do not
; need to know which state the PPU is in.
;
; Scratch usage: tmp0/tmp1 (VRAM address), tmp2 (queue flags), tmp3 (length),
; tmp4/tmp5 (numeric value), cnt0/cnt1, ptr. Main thread only.
; -----------------------------------------------------------------------------

.include "engine.inc"

TILE_DIGIT0 = '0' - 32          ; 16
TILE_LETTERA = 'A' - 32         ; 33

.segment "CODE"

; -----------------------------------------------------------------------------
; text_cursor_set -- A = column (0..31), X = row (0..29).
; Computes the nametable 0 address into tmp0/tmp1.
; -----------------------------------------------------------------------------
.proc text_cursor_set
        sta tmp1                    ; column
        txa
        lsr a                       ; row / 8 -> high bits of row*32
        lsr a
        lsr a
        clc
        adc #>VRAM_NT0
        sta tmp0
        txa
        asl a                       ; (row * 32) low byte
        asl a
        asl a
        asl a
        asl a
        clc
        adc tmp1
        sta tmp1
        bcc :+
        inc tmp0
:       rts
.endproc

; -----------------------------------------------------------------------------
; text_emit -- common tail: write tmp3 bytes from ptr to VRAM at tmp0/tmp1.
; -----------------------------------------------------------------------------
.proc text_emit
        lda tmp3
        beq done
        lda #0
        sta tmp2
        lda ppu_mask
        beq direct
        jmp queue_write_bytes
direct:
        jmp ppu_write_vram
done:   rts
.endproc

; -----------------------------------------------------------------------------
; text_write -- draw the NUL-terminated ASCII string at ptr, at the cursor.
;               Clobbers ptr.
; -----------------------------------------------------------------------------
.proc text_write
        ldy #0
copy:
        lda (ptr), y
        beq done
        sec
        sbc #32                     ; ASCII -> tile index
        sta text_buf, y
        iny
        cpy #32
        bne copy
done:
        sty tmp3
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        jmp text_emit
.endproc

; -----------------------------------------------------------------------------
; text_at -- A = column, X = row, ptr = string. Positions then draws.
; -----------------------------------------------------------------------------
.proc text_at
        jsr text_cursor_set
        jmp text_write
.endproc

; -----------------------------------------------------------------------------
; text_hex8 -- A = byte, drawn as two uppercase hex digits at the cursor.
; -----------------------------------------------------------------------------
.proc text_hex8
        pha
        lsr a
        lsr a
        lsr a
        lsr a
        jsr nibble
        sta text_buf
        pla
        and #$0F
        jsr nibble
        sta text_buf+1
        lda #2
        sta tmp3
        jmp set_ptr

nibble:
        cmp #10
        bcc digit
        clc
        adc #(TILE_LETTERA - 10)
        rts
digit:
        clc
        adc #TILE_DIGIT0
        rts

set_ptr:
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        jmp text_emit
.endproc

; -----------------------------------------------------------------------------
; text_dec -- shared decimal conversion. tmp4/tmp5 = value, cnt0 = digit count
;             (3 or 5). Digits are written into text_buf with leading zeros.
; -----------------------------------------------------------------------------
.proc text_dec
        lda #5
        sec
        sbc cnt0
        tay                         ; Y = starting power-of-ten index
        ldx #0                      ; X = digit position in text_buf
digit_loop:
        lda #TILE_DIGIT0
        sta text_buf, x
sub_loop:
        lda tmp4
        sec
        sbc pow10_lo, y
        sta cnt1
        lda tmp5
        sbc pow10_hi, y
        bcc next_digit
        sta tmp5
        lda cnt1
        sta tmp4
        inc text_buf, x
        jmp sub_loop
next_digit:
        inx
        iny
        cpy #5
        bne digit_loop
        stx tmp3
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        jmp text_emit
.endproc

; -----------------------------------------------------------------------------
; text_dec8 -- A = value, drawn as three decimal digits at the cursor.
; -----------------------------------------------------------------------------
.proc text_dec8
        sta tmp4
        lda #0
        sta tmp5
        lda #3
        sta cnt0
        jmp text_dec
.endproc

; -----------------------------------------------------------------------------
; text_dec16 -- tmp4/tmp5 = value, drawn as five decimal digits at the cursor.
; -----------------------------------------------------------------------------
.proc text_dec16
        lda #5
        sta cnt0
        jmp text_dec
.endproc

; -----------------------------------------------------------------------------
; text_fill -- A = column, X = row, tmp3 = count, tmp4 = tile index.
; -----------------------------------------------------------------------------
.proc text_fill
        jsr text_cursor_set
        lda #0
        sta tmp2
        lda ppu_mask
        beq direct
        jmp queue_write_fill
direct:
        lda tmp4
        sta tmp2
        lda #0
        sta tmp4                    ; count high byte
        jmp ppu_fill_vram
.endproc

; -----------------------------------------------------------------------------
; text_attr_fill -- X = attribute-table index (0..63), tmp3 = count,
;                   tmp4 = attribute byte.
; -----------------------------------------------------------------------------
.proc text_attr_fill
        txa
        clc
        adc #<VRAM_AT0
        sta tmp1
        lda #>VRAM_AT0
        adc #0
        sta tmp0
        lda #0
        sta tmp2
        lda ppu_mask
        beq direct
        jmp queue_write_fill
direct:
        lda tmp4
        sta tmp2
        lda #0
        sta tmp4
        jmp ppu_fill_vram
.endproc

; -----------------------------------------------------------------------------
; text_clear -- clear nametable 0 (tiles and attributes). Forced blank only.
; -----------------------------------------------------------------------------
.proc text_clear
        lda #>VRAM_NT0
        sta tmp0
        lda #<VRAM_NT0
        sta tmp1
        lda #0
        sta tmp2                    ; tile 0 (blank)
        lda #<960
        sta tmp3
        lda #>960
        sta tmp4
        jsr ppu_fill_vram
        lda #>VRAM_AT0
        sta tmp0
        lda #<VRAM_AT0
        sta tmp1
        lda #0
        sta tmp2                    ; attribute 0: palette 0 everywhere
        lda #64
        sta tmp3
        lda #0
        sta tmp4
        jmp ppu_fill_vram
.endproc

.segment "RODATA"
pow10_lo:
        .byte <10000, <1000, <100, <10, <1
pow10_hi:
        .byte >10000, >1000, >100, >10, >1
