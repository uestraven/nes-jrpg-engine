; -----------------------------------------------------------------------------
; audio.s -- APU channel diagnostic.
;
; Each of the five native channels can be exercised on its own, and a combined
; test drives all five at once. The tones and the DMC sample are original to
; this project (see src/hardware/apu/apu.s).
;
; DMC interaction notes shown on screen, and the reason they matter:
;   * A DMC sample fetch steals a CPU cycle. During a combined test the NMI
;     handler therefore has slightly less vblank time available, which the frame
;     timing test can be used to observe.
;   * A steal that lands on a $4016/$4017 read can corrupt a controller read, so
;     input_poll re-reads until two consecutive reads agree.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

AUDIO_ROW0  = ROW_BODY + 1
AUDIO_ITEMS = 6
C_STATE     = COL_LEFT + 13
ROW_STATE   = AUDIO_ROW0 + AUDIO_ITEMS + 3

.segment "DIAG"

.proc audio_enter
        jsr diag_screen_begin
        lda #0
        sta sub_page

        lda #<str_audio_sub
        sta ptr
        lda #>str_audio_sub
        sta ptr+1
        jsr diag_header

        ldy #0
items:
        sty cnt0
        lda ch_name_lo, y
        sta ptr
        lda ch_name_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #AUDIO_ROW0
        tax
        lda #(COL_LEFT + 2)
        jsr text_at
        ldy cnt0
        iny
        cpy #AUDIO_ITEMS
        bne items

        lda #TILE_CURSOR
        sta tmp4
        jsr draw_cursor

        lda #<str_audio_help
        sta ptr
        lda #>str_audio_help
        sta ptr+1
        lda #COL_LEFT
        ldx #(AUDIO_ROW0 + AUDIO_ITEMS + 1)
        jsr text_at

        lda #<str_audio_playing
        sta ptr
        lda #>str_audio_playing
        sta ptr+1
        lda #COL_LEFT
        ldx #ROW_STATE
        jsr text_at

        lda #<str_audio_note
        sta ptr
        lda #>str_audio_note
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_STATE + 1)
        jsr text_at

        lda #<str_audio_mask
        sta ptr
        lda #>str_audio_mask
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_STATE + 2)
        jsr text_at

        lda #<str_dmc1
        sta ptr
        lda #>str_dmc1
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_STATE + 4)
        jsr text_at
        lda #<str_dmc2
        sta ptr
        lda #>str_dmc2
        sta ptr+1
        lda #COL_LEFT
        ldx #(ROW_STATE + 5)
        jsr text_at

        jsr diag_footer
        jmp diag_screen_end
.endproc

.proc draw_cursor
        lda #1
        sta tmp3
        lda sub_page
        clc
        adc #AUDIO_ROW0
        tax
        lda #COL_LEFT
        jmp text_fill
.endproc

.proc audio_update
        lda pad1_new
        and #(PAD_UP | PAD_DOWN)
        beq check_a

        lda #0
        sta tmp4
        jsr draw_cursor
        lda pad1_new
        and #PAD_UP
        beq down
        dec sub_page
        lda sub_page
        bpl place
        lda #(AUDIO_ITEMS - 1)
        sta sub_page
        jmp place
down:
        inc sub_page
        lda sub_page
        cmp #AUDIO_ITEMS
        bcc place
        lda #0
        sta sub_page
place:
        lda #TILE_CURSOR
        sta tmp4
        jsr draw_cursor

check_a:
        lda pad1_new
        and #PAD_A
        beq check_stop
        lda sub_page
        jsr apu_channel_test

check_stop:
        lda pad1_new
        and #PAD_SELECT
        beq refresh
        jsr apu_silence

refresh:
        ; playing channel name, or "NONE"
        lda audio_playing
        beq show_none
        ldy audio_channel
        lda ch_name_lo, y
        sta ptr
        lda ch_name_hi, y
        sta ptr+1
        jmp show
show_none:
        lda #<str_none
        sta ptr
        lda #>str_none
        sta ptr+1
show:
        lda #C_STATE
        ldx #ROW_STATE
        jsr text_at

        lda #C_STATE
        ldx #(ROW_STATE + 1)
        jsr text_cursor_set
        lda audio_step
        jsr text_dec8

        lda #C_STATE
        ldx #(ROW_STATE + 2)
        jsr text_cursor_set
        lda enabled_mask
        jsr text_hex8

        jmp diag_back_check
.endproc

.segment "DIAGRO"

str_audio_sub:     .asciiz "AUDIO TEST"
str_audio_help:    .asciiz "A: PLAY    SELECT: STOP"
str_audio_playing: .asciiz "PLAYING:"
str_audio_note:    .asciiz "NOTE STEP:"
str_audio_mask:    .asciiz "4015 MASK:"
str_none:          .asciiz "NONE        "
str_dmc1:          .asciiz "DMC DMA STEALS CPU CYCLES."
str_dmc2:          .asciiz "PAD READS RETRY UNTIL STABLE."

ch_name_lo: .byte <an0, <an1, <an2, <an3, <an4, <an5
ch_name_hi: .byte >an0, >an1, >an2, >an3, >an4, >an5
an0: .asciiz "PULSE 1     "
an1: .asciiz "PULSE 2     "
an2: .asciiz "TRIANGLE    "
an3: .asciiz "NOISE       "
an4: .asciiz "DMC         "
an5: .asciiz "ALL CHANNELS"
