; -----------------------------------------------------------------------------
; timing.s -- frame timing diagnostic.
;
; Runs a continuously animated workload that touches everything the vertical
; blank budget has to pay for -- OAM DMA, a bounded VRAM update, controller
; polling, concurrent audio and a scroll change -- and reports what is left over.
;
; How the measurement works, and what it does not tell you:
;
;   IDLE COUNT  The main thread spins in wait_frame until the NMI consumes its
;               updates, incrementing a 16-bit counter. The loop body is a fixed
;               number of cycles, so the latched count scales linearly with the
;               CPU time the frame did not need. Multiply by the per-iteration
;               cost recorded in docs/architecture/FRAME_TIMING.md to convert to
;               cycles. A smaller number means less headroom.
;
;   IDLE MIN    The worst (smallest) idle count seen since this screen opened.
;               This is the figure that matters for a timing budget.
;
;   MISSED      Frames where the NMI arrived before the main thread had finished
;               preparing. Any non-zero value means the workload does not fit.
;
;   VBLANK BAND SELECT toggles the red-emphasis instrument. The screen is tinted
;               red for exactly as long as the NMI handler runs. If the handler
;               finishes inside vertical blank nothing is tinted; if it overruns,
;               a red band appears at the top of the picture and its height is
;               the overrun in scanlines. This is the only measurement here that
;               works identically on real hardware and in an emulator, and it is
;               the one to photograph during physical validation.
;
; Instrumentation overhead: the idle counter costs the main thread nothing it
; would otherwise use (it only runs in slack time); the band instrument costs
; 8 CPU cycles per frame inside the NMI when enabled and 5 when disabled. The
; idle count is a relative measure, not an absolute cycle count: it cannot see
; time consumed inside the NMI handler itself, and DMC DMA cycle stealing shows
; up as a reduced idle count rather than as a separate figure.
; -----------------------------------------------------------------------------

.include "diag.inc"
.include "chr_tiles.inc"

C_VAL     = COL_LEFT + 10
R_FRAMES  = ROW_BODY
R_MISSED  = ROW_BODY + 1
R_IDLE    = ROW_BODY + 2
R_IDLEMIN = ROW_BODY + 3
R_VRAM    = ROW_BODY + 4
R_SPR     = ROW_BODY + 5
R_BAND    = ROW_BODY + 6
R_HELP    = ROW_BODY + 8
R_CANVAS  = 20

MAX_SPRITES   = 64
VRAM_STEP     = 16
MAX_VRAM_STEPS = 8

.segment "DIAG2"

.proc timing_enter
        jsr diag_screen_begin
        lda #0
        sta anim_phase
        sta band_on
        lda #1
        sta test_index              ; VRAM load in VRAM_STEP-byte units; the
                                    ; default is chosen to sit comfortably
                                    ; inside the vblank budget (see
                                    ; docs/architecture/FRAME_TIMING.md)
        lda #16
        sta sprite_count
        lda #$FF
        sta idle_min
        sta idle_min+1
        lda #0
        sta missed_count
        sta missed_count+1

        lda #<str_tim_sub
        sta ptr
        lda #>str_tim_sub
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
        adc #R_FRAMES
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #7
        bne labels

        ldy #0
help:
        sty cnt0
        lda help_lo, y
        sta ptr
        lda help_hi, y
        sta ptr+1
        lda cnt0
        clc
        adc #R_HELP
        tax
        lda #COL_LEFT
        jsr text_at
        ldy cnt0
        iny
        cpy #5
        bne help

        ; the row the bounded VRAM update rewrites every frame
        lda #TILE_BAR_EMPTY
        sta tmp2
        lda #>(VRAM_NT0 + R_CANVAS * 32)
        sta tmp0
        lda #<(VRAM_NT0 + R_CANVAS * 32)
        sta tmp1
        lda #128
        sta tmp3
        lda #0
        sta tmp4
        jsr ppu_fill_vram

        lda #0
        jsr apu_channel_test        ; concurrent audio on pulse 1
        jmp diag_screen_end
.endproc

.proc timing_update
        inc anim_phase

        ; ---- operator controls ----
        lda pad1_new
        and #PAD_RIGHT
        beq :+
        lda test_index
        cmp #MAX_VRAM_STEPS
        bcs :+
        inc test_index
:       lda pad1_new
        and #PAD_LEFT
        beq :+
        lda test_index
        beq :+
        dec test_index
:       lda pad1_new
        and #PAD_UP
        beq :+
        lda sprite_count
        cmp #MAX_SPRITES
        bcs :+
        inc sprite_count
        inc sprite_count
:       lda pad1_new
        and #PAD_DOWN
        beq :+
        lda sprite_count
        beq :+
        dec sprite_count
        dec sprite_count
:       lda pad1_new
        and #PAD_SELECT
        beq :+
        lda band_on
        eor #$01
        sta band_on
:       lda pad1_new
        and #PAD_START
        beq :+
        lda #0
        sta missed_count
        sta missed_count+1
        lda #$FF
        sta idle_min
        sta idle_min+1
:

        ; ---- keep the audio running ----
        lda audio_playing
        bne :+
        lda #0
        jsr apu_channel_test
:

        ; ---- scroll change every frame ----
        inc scroll_x

        ; ---- sprite animation through the OAM shadow buffer ----
        jsr animate_sprites

        ; ---- bounded VRAM update: test_index * VRAM_STEP bytes ----
        jsr vram_load

        ; ---- worst-case idle tracking ----
        lda spare_hi
        cmp idle_min+1
        bcc new_min
        bne show
        lda spare_lo
        cmp idle_min
        bcs show
new_min:
        lda spare_lo
        sta idle_min
        lda spare_hi
        sta idle_min+1

show:
        jmp draw_values
.endproc

.proc animate_sprites
        lda #$FF
        ldx #0
:       sta oam_buffer, x
        inx
        bne :-

        lda sprite_count
        beq done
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
        adc #112
        sta tmp6                    ; Y

        tya
        asl a
        asl a
        tax                         ; OAM byte index
        lda tmp6
        sta oam_buffer, x
        inx
        lda #SPR_PROBE_TL
        sta oam_buffer, x
        inx
        tya
        and #$03
        sta oam_buffer, x
        inx
        tya
        asl a
        asl a                       ; 4-pixel spacing packs them densely
        clc
        adc #16
        sta oam_buffer, x

        iny
        cpy sprite_count
        bne place
done:
        lda #1
        sta oam_dirty
        rts
.endproc

; -----------------------------------------------------------------------------
; vram_load -- queue test_index * VRAM_STEP bytes of nametable update.
; -----------------------------------------------------------------------------
.proc vram_load
        lda test_index
        beq done
        sta cnt1                    ; remaining blocks
        lda #0
        sta cnt0                    ; block index
block:
        ldx #0
build:
        txa
        clc
        adc anim_phase
        and #$01
        beq empty
        lda #TILE_BAR_FULL
        jmp store
empty:
        lda #TILE_BAR_EMPTY
store:
        sta text_buf, x
        inx
        cpx #VRAM_STEP
        bne build

        lda #<text_buf
        sta ptr
        lda #>text_buf
        sta ptr+1
        lda #VRAM_STEP
        sta tmp3
        lda #0
        sta tmp2
        lda cnt0
        asl a
        asl a
        asl a
        asl a                       ; block index * 16 columns
        sta tmp6
        lda #>(VRAM_NT0 + R_CANVAS * 32)
        sta tmp0
        lda #<(VRAM_NT0 + R_CANVAS * 32)
        clc
        adc tmp6
        sta tmp1
        bcc :+
        inc tmp0
:       jsr queue_write_bytes

        inc cnt0
        dec cnt1
        bne block
done:
        rts
.endproc

.proc draw_values
        lda frame_count
        sta tmp4
        lda frame_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_FRAMES
        jsr text_cursor_set
        jsr text_dec16

        lda missed_count
        sta tmp4
        lda missed_count+1
        sta tmp5
        lda #C_VAL
        ldx #R_MISSED
        jsr text_cursor_set
        jsr text_dec16

        lda spare_lo
        sta tmp4
        lda spare_hi
        sta tmp5
        lda #C_VAL
        ldx #R_IDLE
        jsr text_cursor_set
        jsr text_dec16

        lda idle_min
        sta tmp4
        lda idle_min+1
        sta tmp5
        lda #C_VAL
        ldx #R_IDLEMIN
        jsr text_cursor_set
        jsr text_dec16

        lda test_index
        asl a
        asl a
        asl a
        asl a                       ; * VRAM_STEP
        sta tmp6
        lda #C_VAL
        ldx #R_VRAM
        jsr text_cursor_set
        lda tmp6
        jsr text_dec8

        lda #C_VAL
        ldx #R_SPR
        jsr text_cursor_set
        lda sprite_count
        jsr text_dec8

        ldx band_on
        lda onoff_lo, x
        sta ptr
        lda onoff_hi, x
        sta ptr+1
        lda #C_VAL
        ldx #R_BAND
        jsr text_at

        jmp diag_back_check
.endproc

.segment "DIAGRO2"

str_tim_sub: .asciiz "FRAME TIMING TEST"

lbl_lo: .byte <tl0, <tl1, <tl2, <tl3, <tl4, <tl5, <tl6
lbl_hi: .byte >tl0, >tl1, >tl2, >tl3, >tl4, >tl5, >tl6
tl0: .asciiz "FRAMES  :"
tl1: .asciiz "MISSED  :"
tl2: .asciiz "IDLE    :"
tl3: .asciiz "IDLE MIN:"
tl4: .asciiz "VRAM/FR :"
tl5: .asciiz "SPRITES :"
tl6: .asciiz "VB BAND :"

help_lo: .byte <th0, <th1, <th2, <th3, <th4
help_hi: .byte >th0, >th1, >th2, >th3, >th4
th0: .asciiz "L/R: VRAM LOAD"
th1: .asciiz "U/D: SPRITE COUNT"
th2: .asciiz "SELECT: VBLANK BAND"
th3: .asciiz "START: RESET COUNTERS"
th4: .asciiz "B: BACK TO MENU"

onoff_lo: .byte <oo0, <oo1
onoff_hi: .byte >oo0, >oo1
oo0: .asciiz "OFF"
oo1: .asciiz "ON "

sintab:
        .byte 32, 38, 44, 50, 54, 58, 61, 63
        .byte 63, 61, 58, 54, 50, 44, 38, 32
        .byte 26, 20, 14, 10,  6,  3,  1,  0
        .byte  0,  1,  3,  6, 10, 14, 20, 26
