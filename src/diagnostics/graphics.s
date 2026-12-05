; -----------------------------------------------------------------------------
; graphics.s -- PPU graphics diagnostic, six pages selected with LEFT/RIGHT.
;
;   0  BG TILES + PALETTES   pattern tiles 128..255 with all four background
;                            palettes selected through the attribute table
;   1  ATTRIBUTE TABLE       four-colour tiles in a palette checkerboard, which
;                            makes the 2x2-tile attribute granularity visible
;   2  SPRITES: FLIP + PRI   an asymmetric glyph in all four flip combinations,
;                            a multi-tile sprite flipped as a unit, and two
;                            sprites over background, one in front and one behind
;   3  OAM DMA ANIMATION     16 sprites repositioned every frame through the OAM
;                            shadow buffer and uploaded by OAM DMA
;   4  BACKGROUND SCROLL     horizontal and vertical scrolling over a ruler
;                            pattern, with the live scroll registers shown
;   5  SCANLINE LIMIT DEMO   twelve sprites on one scanline. The PPU renders at
;                            most eight sprites per scanline, so four are
;                            dropped; the set that is dropped is rotated every
;                            frame, which produces flicker ON PURPOSE. The page
;                            is labelled accordingly: this is correct hardware
;                            behaviour being demonstrated, not a defect.
;
; Every page change is a safe graphics transition: forced blank, redraw, then
; rendering is re-enabled on a vblank boundary (see ppu_render_off/on).
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

GFX_PAGES = 6
R_LABEL   = ROW_BODY
R_NOTE1   = ROW_BODY + 1
R_NOTE2   = ROW_BODY + 2
R_CANVAS  = 8          ; attribute-aligned: 8 tile rows = 2 attribute rows
PAGE2_SPRITES = 10

; An attribute byte covers a 4x4-tile area as four 2x2-tile quadrants:
;   bits 0-1 top-left, 2-3 top-right, 4-5 bottom-left, 6-7 bottom-right.
; ATTR_UNIFORM gives all four quadrants the same palette; ATTR_ALL_FOUR gives
; each quadrant a different one, which is what makes the granularity visible.
ATTR_ALL_FOUR = $E4

ANIM_SPRITES = 16
LIMIT_SPRITES = 12
LIMIT_Y = 120

.segment "DIAG2"

.proc graphics_enter
        jsr diag_screen_begin
        lda #0
        sta anim_phase

        lda #<str_gfx_sub
        sta ptr
        lda #>str_gfx_sub
        sta ptr+1
        jsr diag_header

        ldx sub_page
        lda page_name_lo, x
        sta ptr
        lda page_name_hi, x
        sta ptr+1
        lda #COL_LEFT
        ldx #R_LABEL
        jsr text_at

        ldx sub_page
        lda note1_lo, x
        sta ptr
        lda note1_hi, x
        sta ptr+1
        lda #COL_LEFT
        ldx #R_NOTE1
        jsr text_at

        ldx sub_page
        lda note2_lo, x
        sta ptr
        lda note2_hi, x
        sta ptr+1
        lda #COL_LEFT
        ldx #R_NOTE2
        jsr text_at

        lda #<str_gfx_help
        sta ptr
        lda #>str_gfx_help
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_FOOTER
        jsr text_at

        ldx sub_page
        lda draw_lo, x
        sta ptr
        lda draw_hi, x
        sta ptr+1
        jsr call_ptr

        jmp diag_screen_end
.endproc

.proc call_ptr
        jmp (ptr)
.endproc

.proc graphics_update
        lda pad1_new
        and #PAD_RIGHT
        beq try_left
        inc sub_page
        lda sub_page
        cmp #GFX_PAGES
        bcc redraw
        lda #0
        sta sub_page
        jmp redraw
try_left:
        lda pad1_new
        and #PAD_LEFT
        beq animate
        dec sub_page
        lda sub_page
        bpl redraw
        lda #(GFX_PAGES - 1)
        sta sub_page
redraw:
        jsr graphics_enter
        rts

animate:
        inc anim_phase
        ldx sub_page
        lda anim_lo, x
        sta ptr
        lda anim_hi, x
        sta ptr+1
        jsr call_ptr
        jmp diag_back_check
.endproc

; =================================================== page 0: tiles + palettes
.proc draw_page0
        ; 8 rows of 16 pattern tiles, indices 128..255
        lda #128
        sta tmp6
        ldy #0
row:
        sty cnt0
        ldx #0
col:
        lda tmp6
        sta text_buf, x
        inc tmp6
        inx
        cpx #16
        bne col
        lda #16
        sta tmp3
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda cnt0
        clc
        adc #R_CANVAS
        tax
        lda #8
        jsr text_cursor_set
        jsr ppu_write_vram
        ldy cnt0
        iny
        cpy #8
        bne row

        ; Attribute table: the grid occupies tile rows 8..15 and columns 8..23,
        ; which is attribute rows 2..3 and attribute columns 2..5. Each of those
        ; eight attribute bytes is given one uniform palette, so each
        ; four-tile-wide strip of the grid is drawn with a different background
        ; palette and all four background palettes are exercised.
        ldx #0
build_attr:
        lda attr_uniform, x
        sta text_buf, x
        inx
        cpx #4
        bne build_attr
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda #4
        sta tmp3
        lda #>(VRAM_AT0 + 2 * 8 + 2)
        sta tmp0
        lda #<(VRAM_AT0 + 2 * 8 + 2)
        sta tmp1
        jsr ppu_write_vram
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda #4
        sta tmp3
        lda #>(VRAM_AT0 + 3 * 8 + 2)
        sta tmp0
        lda #<(VRAM_AT0 + 3 * 8 + 2)
        sta tmp1
        jmp ppu_write_vram
.endproc

.proc anim_page0
        rts
.endproc

; ================================================== page 1: attribute table
.proc draw_page1
        ; a block of four-colour tiles
        lda #TILE_QUADRANT
        sta tmp2
        lda #>(VRAM_NT0 + R_CANVAS * 32 + 8)
        sta tmp0
        lda #<(VRAM_NT0 + R_CANVAS * 32 + 8)
        sta tmp1
        lda #0
        sta tmp4
        ldy #0
rows:
        sty cnt0
        lda #16
        sta tmp3
        lda #0
        sta tmp4
        jsr ppu_fill_vram
        lda tmp1
        clc
        adc #32
        sta tmp1
        bcc :+
        inc tmp0
:       ldy cnt0
        iny
        cpy #8
        bne rows

        ; Every attribute byte covering the block uses all four palettes, one
        ; per 2x2-tile quadrant, so the 2x2 granularity of the attribute table
        ; is directly visible against the four-colour tiles.
        lda #ATTR_ALL_FOUR
        sta tmp4
        lda #4
        sta tmp3
        ldx #(2 * 8 + 2)
        jsr text_attr_fill
        lda #ATTR_ALL_FOUR
        sta tmp4
        lda #4
        sta tmp3
        ldx #(3 * 8 + 2)
        jmp text_attr_fill
.endproc

.proc anim_page1
        rts
.endproc

; =========================================== page 2: sprite flip and priority
.proc draw_page2
        ; background block the priority sprites overlap
        lda #TILE_SOLID1
        sta tmp2
        lda #>(VRAM_NT0 + 16 * 32 + 10)
        sta tmp0
        lda #<(VRAM_NT0 + 16 * 32 + 10)
        sta tmp1
        lda #12
        sta tmp3
        lda #0
        sta tmp4
        jsr ppu_fill_vram

        lda #<str_flip_row
        sta ptr
        lda #>str_flip_row
        sta ptr+1
        lda #COL_LEFT
        ldx #10
        jsr text_at
        lda #<str_pri_row
        sta ptr
        lda #>str_pri_row
        sta ptr+1
        lda #COL_LEFT
        ldx #15
        jsr text_at

        ; copy the static sprite table into the OAM shadow buffer
        ldx #0
copy:
        lda page2_oam, x
        sta oam_buffer, x
        inx
        cpx #(PAGE2_SPRITES * 4)
        bne copy
        lda #$FF
hide:
        sta oam_buffer, x
        inx
        bne hide
        lda #1
        sta oam_dirty
        rts
.endproc

.proc anim_page2
        lda #1
        sta oam_dirty               ; re-upload unchanged OAM every frame
        rts
.endproc

; ================================================ page 3: OAM DMA animation
.proc draw_page3
        lda #$FF
        ldx #0
:       sta oam_buffer, x
        inx
        bne :-
        rts
.endproc

.proc anim_page3
        ldx #0                      ; OAM byte index
        ldy #0                      ; sprite index
place:
        tya
        asl a                       ; sprite index * 2 -> table stride
        clc
        adc anim_phase
        and #$1F
        tax
        lda sintab, x
        clc
        adc #96                     ; vertical centre of the canvas
        sta tmp6                    ; Y position

        tya
        asl a
        asl a
        asl a
        asl a                       ; sprite index * 16 -> X spacing
        clc
        adc #8
        sta tmp7                    ; X position

        tya
        asl a
        asl a
        tax                         ; OAM byte index = sprite index * 4
        lda tmp6
        sta oam_buffer, x
        inx
        lda #SPR_PROBE_TL
        sta oam_buffer, x
        inx
        tya
        and #$03                    ; cycle the four sprite palettes
        sta oam_buffer, x
        inx
        lda tmp7
        sta oam_buffer, x

        iny
        cpy #ANIM_SPRITES
        bne place

        lda #1
        sta oam_dirty
        rts
.endproc

; ================================================== page 4: background scroll
.proc draw_page4
        ; ruler band across nametable 0 and nametable 1
        ldy #0
bands:
        sty cnt0
        lda #16
        sta tmp3
        ldx #0
build:
        txa
        and #$07
        clc
        adc #136                    ; scroll-ruler tiles in CHR unit 2
        sta text_buf, x
        inx
        cpx #16
        bne build
        lda #16
        sta tmp3
        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda cnt0
        clc
        adc #R_CANVAS
        tax
        lda #8
        jsr text_cursor_set
        jsr ppu_write_vram
        ldy cnt0
        iny
        cpy #8
        bne bands

        ; label in nametable 1 so scrolling reveals something identifiable
        lda #TILE_DITHER50
        sta tmp2
        lda #>VRAM_NT1
        sta tmp0
        lda #<VRAM_NT1
        sta tmp1
        lda #<960
        sta tmp3
        lda #>960
        sta tmp4
        jsr ppu_fill_vram

        lda #<str_scroll_vals
        sta ptr
        lda #>str_scroll_vals
        sta ptr+1
        lda #COL_LEFT
        ldx #20
        jmp text_at
.endproc

.proc anim_page4
        inc scroll_x                ; continuous horizontal scroll
        lda pad1
        and #PAD_UP
        beq :+
        dec scroll_y
:       lda pad1
        and #PAD_DOWN
        beq :+
        inc scroll_y
:       lda scroll_y                ; scroll_y must stay below 240
        cmp #240
        bcc :+
        lda #0
        sta scroll_y
:
        lda #(COL_LEFT + 10)
        ldx #20
        jsr text_cursor_set
        lda scroll_x
        jsr text_dec8
        lda #(COL_LEFT + 16)
        ldx #20
        jsr text_cursor_set
        lda scroll_y
        jsr text_dec8
        rts
.endproc

; ============================================= page 5: sprite scanline limit
.proc draw_page5
        lda #$FF
        ldx #0
:       sta oam_buffer, x
        inx
        bne :-
        rts
.endproc

.proc anim_page5
        ; Twelve sprites on scanline LIMIT_Y. The OAM order decides which eight
        ; the PPU renders, so rotating the starting index every few frames
        ; rotates which four are dropped -- visible as flicker.
        lda #$FF
        ldx #0
:       sta oam_buffer, x
        inx
        bne :-

        lda anim_phase
        lsr a
        lsr a
        lsr a                       ; slow the rotation down to be watchable
        and #$0F
        sta tmp6                    ; rotation offset

        ldy #0
place:
        tya
        clc
        adc tmp6
        cmp #LIMIT_SPRITES
        bcc :+
        sec
        sbc #LIMIT_SPRITES
:       sta tmp7                    ; which sprite occupies this OAM slot

        tya
        asl a
        asl a
        tax
        lda #LIMIT_Y
        sta oam_buffer, x
        inx
        lda #SPR_DIGIT0
        clc
        adc tmp7
        cmp #(SPR_DIGIT0 + 10)
        bcc :+
        lda #SPR_OUTLINE
:       sta oam_buffer, x
        inx
        lda tmp7
        and #$03
        sta oam_buffer, x
        inx
        lda tmp7
        asl a
        asl a
        asl a
        asl a                       ; 16 pixels apart
        clc
        adc #32
        sta oam_buffer, x
        iny
        cpy #LIMIT_SPRITES
        bne place

        lda #1
        sta oam_dirty
        rts
.endproc

.segment "DIAGRO2"

str_gfx_sub:   .asciiz "GRAPHICS TEST"
str_gfx_help:  .asciiz "L/R: PAGE    B: BACK TO MENU"
str_flip_row:  .asciiz "FLIP:  N   H   V   HV"
str_pri_row:   .asciiz "PRIORITY: FRONT / BEHIND"
str_scroll_vals: .asciiz "SCROLL X:     Y:"

page_name_lo: .byte <gp0, <gp1, <gp2, <gp3, <gp4, <gp5
page_name_hi: .byte >gp0, >gp1, >gp2, >gp3, >gp4, >gp5
gp0: .asciiz "1/6 BG TILES + PALETTES"
gp1: .asciiz "2/6 ATTRIBUTE TABLE"
gp2: .asciiz "3/6 SPRITE FLIP + PRIORITY"
gp3: .asciiz "4/6 OAM DMA ANIMATION"
gp4: .asciiz "5/6 BACKGROUND SCROLLING"
gp5: .asciiz "6/6 SCANLINE LIMIT DEMO"

note1_lo: .byte <n10, <n11, <n12, <n13, <n14, <n15
note1_hi: .byte >n10, >n11, >n12, >n13, >n14, >n15
n10: .asciiz "TILES 128-255 FROM CHR 2-3,"
n11: .asciiz "FOUR-COLOUR TILES WITH AN"
n12: .asciiz "ASYMMETRIC GLYPH FLIPPED IN"
n13: .asciiz "16 SPRITES MOVED VIA THE OAM"
n14: .asciiz "RULER BAND SCROLLS; UP/DOWN"
n15: .asciiz "12 SPRITES ON ONE SCANLINE."

note2_lo: .byte <n20, <n21, <n22, <n23, <n24, <n25
note2_hi: .byte >n20, >n21, >n22, >n23, >n24, >n25
n20: .asciiz "ONE PALETTE PER 4-TILE STRIP"
n21: .asciiz "PALETTE CHECKERBOARD, 2X2"
n22: .asciiz "ALL FOUR FLIP COMBINATIONS"
n23: .asciiz "SHADOW BUFFER AND OAM DMA"
n24: .asciiz "SCROLLS VERTICALLY"
n25: .asciiz "FLICKER IS CORRECT HERE"

draw_lo: .byte <draw_page0, <draw_page1, <draw_page2, <draw_page3, <draw_page4, <draw_page5
draw_hi: .byte >draw_page0, >draw_page1, >draw_page2, >draw_page3, >draw_page4, >draw_page5
anim_lo: .byte <anim_page0, <anim_page1, <anim_page2, <anim_page3, <anim_page4, <anim_page5
anim_hi: .byte >anim_page0, >anim_page1, >anim_page2, >anim_page3, >anim_page4, >anim_page5

; Static sprite table for page 2: Y, tile, attribute, X.
; Attribute bits: 0-1 palette, 5 = behind background, 6 = H flip, 7 = V flip.
page2_oam:
        .byte  80, SPR_FLIPMARK, $00,  56   ; N
        .byte  80, SPR_FLIPMARK, $40,  88   ; H flip
        .byte  80, SPR_FLIPMARK, $80, 120   ; V flip
        .byte  80, SPR_FLIPMARK, $C0, 152   ; H+V flip
        .byte 100, SPR_PROBE_TL, $01,  56   ; 2x2 probe, unflipped
        .byte 100, SPR_PROBE_TR, $01,  64
        .byte 108, SPR_PROBE_BL, $01,  56
        .byte 108, SPR_PROBE_BR, $01,  64
        .byte 127, SPR_BLOCK3,   $02,  88   ; in front of the background block
        .byte 127, SPR_BLOCK3,   $22, 120   ; behind the background block

; Uniform attribute bytes: all four quadrants set to palette 0, 1, 2 and 3.
attr_uniform:
        .byte $00, $55, $AA, $FF

; Half-period triangle-ish table used by the OAM animation page.
sintab:
        .byte 32, 38, 44, 50, 54, 58, 61, 63
        .byte 63, 61, 58, 54, 50, 44, 38, 32
        .byte 26, 20, 14, 10,  6,  3,  1,  0
        .byte  0,  1,  3,  6, 10, 14, 20, 26
