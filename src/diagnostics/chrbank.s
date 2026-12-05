; -----------------------------------------------------------------------------
; chrbank.s -- CHR ROM banking diagnostic.
;
; Every one of the 256 CHR 1 KiB units carries a unique signature tile in its
; last tile (tile 63, offset $3F0 within the unit; see tools/gen_chr.py). The
; test maps a unit into a banking window, reads that tile back through $2007 and
; compares it against the value it recomputes on the 6502 from the unit number.
; A board that aliases units, or ignores the upper bank bits, returns another
; unit's bytes and fails.
;
; Four phases, so both window sizes and the alignment rules are covered:
;   0  all 256 units through the 1 KiB window R2 (PPU $1000-$13FF)
;   1  all 256 units through the 1 KiB window R5 (PPU $1C00-$1FFF)
;   2  all 128 aligned pairs through the 2 KiB window R0 (PPU $0000-$07FF),
;      checking both halves, and then re-checking the low half with bit 0 of the
;      register value set -- the MMC3 ignores it, so the mapping must not move
;   3  all 128 aligned pairs through the 2 KiB window R1 (PPU $0800-$0FFF)
;
; PPU reads of pattern memory are only valid with rendering disabled, and the
; first read after setting $2006 returns the stale read buffer. The sweep
; therefore runs as one blocking pass inside forced blank -- the screen is dark
; for roughly a tenth of a second -- and ppu_read_vram_tile discards the
; buffered byte. See docs/architecture/BANKING_CONTRACT.md.
;
; The visible demonstration is separate from the automated sweep: each signature
; unit renders its own three decimal digits in its tiles 0..2, and the demo maps
; the selected unit into R2, which is the sprite pattern table, so the digits
; shown on screen are drawn directly out of the selected CHR bank.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

CHR_UNITS = 256

CST_IDLE = 0
CST_RUN  = 1
CST_DONE = 2

C_VAL   = COL_LEFT + 8
R_INFO  = ROW_BODY
R_PHASE = ROW_BODY + 2
R_UNIT  = ROW_BODY + 3
R_PASS  = ROW_BODY + 4
R_FAIL  = ROW_BODY + 5
R_STATE = ROW_BODY + 6
R_LIST  = ROW_BODY + 8
R_DEMO  = ROW_BODY + 11

DEMO_SPR_Y = 180
DEMO_SPR_X = 112
MAX_FAIL_SHOWN = 8

.segment "DIAG"

.proc chrbank_enter
        jsr diag_screen_begin
        lda #CST_IDLE
        sta test_state
        lda #0
        sta test_index
        sta sub_page
        sta chr_fail_count
        sta pass_count
        sta pass_count+1
        sta fail_count
        sta fail_count+1
        lda #8
        sta chr_cursor              ; first signature unit

        lda #<str_chr_sub
        sta ptr
        lda #>str_chr_sub
        sta ptr+1
        jsr diag_header

        lda #<str_chr_info
        sta ptr
        lda #>str_chr_info
        sta ptr+1
        lda #COL_LEFT
        ldx #R_INFO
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

        lda #<str_chr_failing
        sta ptr
        lda #>str_chr_failing
        sta ptr+1
        lda #COL_LEFT
        ldx #R_LIST
        jsr text_at

        lda #<str_chr_demo
        sta ptr
        lda #>str_chr_demo
        sta ptr+1
        lda #COL_LEFT
        ldx #R_DEMO
        jsr text_at
        lda #<str_chr_demo2
        sta ptr
        lda #>str_chr_demo2
        sta ptr+1
        lda #COL_LEFT
        ldx #(R_DEMO + 1)
        jsr text_at

        lda #<str_chr_help
        sta ptr
        lda #>str_chr_help
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_FOOTER
        jsr text_at

        jsr demo_setup
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; demo_setup -- map the selected unit into R2 (the sprite pattern table window)
;               and place three sprites showing that unit's own digit tiles.
; -----------------------------------------------------------------------------
.proc demo_setup
        lda chr_cursor
        ldx #2
        jsr mmc3_set_chr_reg

        ldx #0
        ldy #0
place:
        lda #DEMO_SPR_Y
        sta oam_buffer, x
        inx
        tya                         ; tile index 0, 1, 2 within the unit
        sta oam_buffer, x
        inx
        lda #0                      ; sprite palette 0, in front of background
        sta oam_buffer, x
        inx
        tya
        asl a
        asl a
        asl a                       ; 8 pixels apart
        clc
        adc #DEMO_SPR_X
        sta oam_buffer, x
        inx
        iny
        cpy #3
        bne place

        lda #$FF                    ; park the remaining sprites off-screen
hide:
        sta oam_buffer, x
        inx
        bne hide
        lda #1
        sta oam_dirty
        rts
.endproc

.proc chrbank_update
        lda pad1_new
        and #PAD_A
        beq check_left
        jsr run_sweep
        jmp refresh

check_left:
        lda pad1_new
        and #PAD_LEFT
        beq check_right
        dec chr_cursor
        jsr demo_setup
        jmp refresh
check_right:
        lda pad1_new
        and #PAD_RIGHT
        beq refresh
        inc chr_cursor
        jsr demo_setup

refresh:
        jmp draw_state
.endproc

; -----------------------------------------------------------------------------
; run_sweep -- the whole automated sweep, in forced blank.
; -----------------------------------------------------------------------------
.proc run_sweep
        jsr ppu_render_off
        lda #CST_RUN
        sta test_state
        lda #0
        sta chr_fail_count
        sta pass_count
        sta pass_count+1
        sta fail_count
        sta fail_count+1

        ; ---- phase 0: 1 KiB window R2 at PPU $1000 ----
        lda #0
        sta sub_page
        lda #0
        sta cnt0
p0:
        lda cnt0
        ldx #2
        jsr mmc3_set_chr_reg
        lda #$13
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        jsr check_unit
        inc cnt0
        bne p0

        ; ---- phase 1: 1 KiB window R5 at PPU $1C00 ----
        lda #1
        sta sub_page
        lda #0
        sta cnt0
p1:
        lda cnt0
        ldx #5
        jsr mmc3_set_chr_reg
        lda #$1F
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        jsr check_unit
        inc cnt0
        bne p1

        ; ---- phase 2: 2 KiB window R0 at PPU $0000-$07FF ----
        lda #2
        sta sub_page
        lda #0
        sta cnt0
p2:
        lda cnt0                    ; even unit: low half of the pair
        ldx #0
        jsr mmc3_set_chr_reg
        lda #$03
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        jsr check_unit

        lda #$07                    ; high half must be unit + 1
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        clc
        adc #1
        jsr check_unit

        lda cnt0                    ; bit 0 of the register value is ignored,
        ora #$01                    ; so the mapping must not move
        ldx #0
        jsr mmc3_set_chr_reg
        lda #$03
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        jsr check_unit

        lda cnt0
        clc
        adc #2
        sta cnt0
        bne p2

        ; ---- phase 3: 2 KiB window R1 at PPU $0800-$0FFF ----
        lda #3
        sta sub_page
        lda #0
        sta cnt0
p3:
        lda cnt0
        ldx #1
        jsr mmc3_set_chr_reg
        lda #$0B
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        jsr check_unit

        lda #$0F
        sta tmp0
        lda #$F0
        sta tmp1
        lda cnt0
        clc
        adc #1
        jsr check_unit

        lda cnt0
        clc
        adc #2
        sta cnt0
        bne p3

        ; ---- restore graphics and leave forced blank ----
        lda #CST_DONE
        sta test_state
        jsr mmc3_default_banks
        jsr ppu_load_palette
        jsr demo_setup
        jmp diag_screen_end
.endproc

; -----------------------------------------------------------------------------
; check_unit -- A = expected unit number, tmp0/tmp1 = PPU address of the
;               signature tile. Reads, compares and records the result.
; -----------------------------------------------------------------------------
.proc check_unit
        sta tmp7
        sta test_index
        jsr ppu_read_vram_tile
        lda tmp7
        jsr build_expect
        ldx #0
cmp_loop:
        lda chr_readback, x
        cmp chr_expect, x
        bne mismatch
        inx
        cpx #16
        bne cmp_loop
        inc pass_count
        bne :+
        inc pass_count+1
:       rts

mismatch:
        inc fail_count
        bne :+
        inc fail_count+1
:       inc err_count
        bne :+
        inc err_count+1
:       ldx chr_fail_count
        cpx #16
        bcs done
        lda tmp7
        sta chr_fail_list, x
        inc chr_fail_count
done:   rts
.endproc

; -----------------------------------------------------------------------------
; build_expect -- A = unit number; fills chr_expect with the 16 bytes that unit's
;                 signature tile must contain.
;
;   plane 0, row r = ((unit * 37 + r * 11) & $FF) EOR $5A
;   plane 1, row r = (unit EOR (r * 29)) & $FF
; -----------------------------------------------------------------------------
.proc build_expect
        tax
        stx tmp6                    ; unit
        lda unit37_table, x
        sta tmp5                    ; unit * 37 modulo 256
        ldy #0
plane0:
        lda tmp5
        clc
        adc row11_table, y
        eor #$5A
        sta chr_expect, y
        iny
        cpy #8
        bne plane0
        ldy #0
plane1:
        lda tmp6
        eor row29_table, y
        sta chr_expect + 8, y
        iny
        cpy #8
        bne plane1
        rts
.endproc

.proc draw_state
        ldx sub_page
        lda phase_lo, x
        sta ptr
        lda phase_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_PHASE
        jsr text_at

        lda #C_VAL
        ldx #R_UNIT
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

        ldx #0
list:
        cpx chr_fail_count
        bcs list_done
        cpx #MAX_FAIL_SHOWN
        bcs list_done
        stx cnt0
        txa
        asl a
        asl a
        clc
        adc #COL_LEFT
        ldx #(R_LIST + 1)
        jsr text_cursor_set
        ldx cnt0
        lda chr_fail_list, x
        jsr text_dec8
        ldx cnt0
        inx
        cpx #MAX_FAIL_SHOWN
        bne list
list_done:

        lda #(COL_LEFT + 11)
        ldx #R_DEMO
        jsr text_cursor_set
        lda chr_cursor
        jsr text_dec8

        jmp diag_back_check
.endproc

.segment "DIAGRO"

str_chr_sub:      .asciiz "CHR BANK TEST"
str_chr_info:     .asciiz "256 X 1KB = 256KB"
str_chr_failing:  .asciiz "FAILING UNITS:"
str_chr_demo:     .asciiz "DEMO UNIT:"
str_chr_demo2:    .asciiz "SPRITES SHOW THE UNIT NUMBER"
str_chr_help:     .asciiz "A: SWEEP  L/R: UNIT  B: BACK"

lbl_lo: .byte <cl0, <cl1, <cl2, <cl3, <cl4
lbl_hi: .byte >cl0, >cl1, >cl2, >cl3, >cl4
cl0: .asciiz "PHASE :"
cl1: .asciiz "UNIT  :"
cl2: .asciiz "PASS  :"
cl3: .asciiz "FAIL  :"
cl4: .asciiz "STATE :"

phase_lo: .byte <ph0, <ph1, <ph2, <ph3
phase_hi: .byte >ph0, >ph1, >ph2, >ph3
ph0: .asciiz "1KB R2 1000 "
ph1: .asciiz "1KB R5 1C00 "
ph2: .asciiz "2KB R0 0000 "
ph3: .asciiz "2KB R1 0800 "

state_lo: .byte <cs0, <cs1, <cs2
state_hi: .byte >cs0, >cs1, >cs2
cs0: .asciiz "IDLE      "
cs1: .asciiz "RUNNING   "
cs2: .asciiz "FINISHED  "

; unit * 37 modulo 256, for all 256 CHR units.
unit37_table:
        .repeat 256, i
                .byte (i * 37) & $FF
        .endrepeat
row11_table:
        .repeat 8, r
                .byte (r * 11) & $FF
        .endrepeat
row29_table:
        .repeat 8, r
                .byte (r * 29) & $FF
        .endrepeat
