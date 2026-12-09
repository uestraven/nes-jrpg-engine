; -----------------------------------------------------------------------------
; ppu.s -- PPU initialisation, the vertical-blank update queue, and the
;          rendering-disabled bulk access paths.
;
; Two distinct access paths exist, and mixing them is a defect:
;
;   A. Rendering enabled. The main thread only appends commands to the update
;      queue in $0300-$03FF; queue_flush (called from the NMI) performs them.
;      The queue is bounded, so the vblank cost is bounded -- see
;      docs/architecture/FRAME_TIMING.md.
;
;   B. Rendering disabled (forced blank). ppu_render_off disables NMI *and*
;      rendering, after which the main thread may write VRAM directly with no
;      time limit. No wait_frame call is legal in this state because no NMI will
;      arrive. ppu_render_on restores rendering on a vblank boundary.
;
; Register references: https://www.nesdev.org/wiki/PPU_programmer_reference
; and https://www.nesdev.org/wiki/PPU_registers (verified 2026-12-05).
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "CODE"

; -----------------------------------------------------------------------------
; ppu_init -- establish the shadow rendering configuration. Does not enable
;             rendering; reset.s calls this while the PPU is still blanked.
; -----------------------------------------------------------------------------
.proc ppu_init
        lda #(PPUCTRL_NT_2000 | PPUCTRL_SPRTBL_1000)
        sta ppu_ctrl                ; background pattern table $0000,
                                    ; sprite pattern table $1000, 8x8 sprites,
                                    ; +1 VRAM increment, NMI still off
        lda #0
        sta ppu_mask
        sta PPUMASK
        sta scroll_x
        sta scroll_y
        jsr queue_reset
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_render_off -- enter forced blank: NMI off, then rendering off on a vblank
;                   boundary. Safe to call at any time.
; -----------------------------------------------------------------------------
.proc ppu_render_off
        lda ppu_ctrl
        and #<(~PPUCTRL_NMI)
        sta ppu_ctrl
        sta PPUCTRL
        lda #0
        sta nmi_ready
        bit PPUSTATUS               ; drop any stale latch
:       bit PPUSTATUS
        bpl :-                      ; wait for the next vblank to start
        lda #0
        sta PPUMASK
        sta ppu_mask
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_render_on -- leave forced blank. A = desired PPUMASK value.
; -----------------------------------------------------------------------------
; A forced-blank redraw runs with NMI disabled, so the controller is not sampled
; for the duration. Re-synchronising the edge state here means the first poll
; after the transition cannot report a button that was already held as newly
; pressed, and cannot report a stale release.
.proc ppu_render_on
        sta ppu_mask
        jsr queue_reset
        ; Re-arm the OAM shadow for the NEXT NMI. This does NOT put the
        ; shadow on screen for the first frame after the unblank, and a
        ; comment here used to claim it did: the NMI's DMA is gated on
        ; `nmi_ready` too, `ppu_render_off` zeroed it, and only `wait_frame`
        ; sets it again -- a whole frame after rendering resumes. So the
        ; first visible frame is drawn from whatever the PPU's internal OAM
        ; already held.
        ;
        ; A caller that composes new sprites during forced blank must
        ; therefore flush them ITSELF before calling this. `load_scene` in
        ; src/world/demo.s does, with OAM_DMA_NOW; see the comment there for
        ; the defect that proved it necessary. The fix is deliberately NOT
        ; here: this file is shared with the diagnostic ROM, which is an
        ; accepted release artifact that a production-only defect must not
        ; change.
        lda #1
        sta oam_dirty

        lda pad1
        sta pad1_prev
        lda pad2
        sta pad2_prev
        lda #0
        sta pad1_new
        sta pad2_new
        bit PPUSTATUS
        lda #0
        sta PPUSCROLL               ; latch a known scroll before unblanking
        sta PPUSCROLL
        jmp frame_begin
.endproc

; -----------------------------------------------------------------------------
; ppu_set_addr -- set the VRAM address. A = high byte, X = low byte.
;                 Forced blank only.
; -----------------------------------------------------------------------------
.proc ppu_set_addr
        bit PPUSTATUS               ; reset the write latch
        sta PPUADDR
        stx PPUADDR
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_load_palette -- write the 32-byte default palette. Forced blank only.
; -----------------------------------------------------------------------------
.proc ppu_load_palette
        lda #>VRAM_PALETTE
        ldx #<VRAM_PALETTE
        jsr ppu_set_addr
        ldx #0
:       lda palette_default, x
        sta PPUDATA
        inx
        cpx #32
        bne :-
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_clear_nametables -- fill PPU $2000-$2FFF with tile 0 and attribute 0.
;                         Covers both physical nametables under either
;                         mirroring mode. Forced blank only.
; -----------------------------------------------------------------------------
.proc ppu_clear_nametables
        lda #>VRAM_NT0
        ldx #<VRAM_NT0
        jsr ppu_set_addr
        lda #0
        ldx #0                      ; 16 x 256 = 4096 bytes
        ldy #16
outer:
inner:  sta PPUDATA
        inx
        bne inner
        dey
        bne outer
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_clear_oam -- park every sprite off-screen in the shadow buffer and mark
;                  OAM for upload.
; -----------------------------------------------------------------------------
.proc ppu_clear_oam
        ldx #0
        lda #$FF
:       sta oam_buffer, x
        inx
        bne :-
        lda #1
        sta oam_dirty
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_write_vram -- forced-blank bulk write.
;   tmp0 = VRAM address high, tmp1 = low, tmp3 = byte count (1..255),
;   ptr   = source address.
; -----------------------------------------------------------------------------
.proc ppu_write_vram
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        ldy #0
:       lda (ptr), y
        sta PPUDATA
        iny
        cpy tmp3
        bne :-
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_fill_vram -- forced-blank bulk fill.
;   tmp0 = VRAM address high, tmp1 = low, tmp2 = value,
;   tmp3 = count low, tmp4 = count high.
; -----------------------------------------------------------------------------
.proc ppu_fill_vram
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda tmp2
        ldx tmp3                    ; count low byte
        ldy tmp4                    ; count high byte
        cpx #0
        beq whole_pages
partial:
        sta PPUDATA                 ; tmp3 bytes, leaving X = 0
        dex
        bne partial
whole_pages:
        cpy #0
        beq done
pages:
        sta PPUDATA                 ; 256 bytes per remaining high count
        dex
        bne pages
        dey
        bne pages
done:   rts
.endproc

; -----------------------------------------------------------------------------
; ppu_read_vram_tile -- read 16 bytes of pattern memory into chr_readback.
;   tmp0 = PPU address high, tmp1 = low.
;
; PPUDATA reads from $0000-$3EFF are delayed by one access through the PPU read
; buffer, so the first read is discarded. Forced blank only: reading pattern
; memory while rendering is active returns indeterminate data.
; -----------------------------------------------------------------------------
.proc ppu_read_vram_tile
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda PPUDATA                 ; discard the buffered byte
        ldx #0
:       lda PPUDATA
        sta chr_readback, x
        inx
        cpx #16
        bne :-
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_write_byte -- forced-blank single-byte VRAM write.
;   tmp0 = address high, tmp1 = low, A = value.
; -----------------------------------------------------------------------------
.proc ppu_write_byte
        pha
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        pla
        sta PPUDATA
        rts
.endproc

; -----------------------------------------------------------------------------
; ppu_read_byte -- forced-blank single-byte VRAM read. tmp0/tmp1 = address,
;                  result in A. The first $2007 read returns the stale read
;                  buffer and is discarded.
; -----------------------------------------------------------------------------
.proc ppu_read_byte
        lda tmp0
        ldx tmp1
        jsr ppu_set_addr
        lda PPUDATA                 ; discard the buffered byte
        lda PPUDATA
        rts
.endproc

; =========================================================== update queue ===
;
; Command layout, repeated until a zero length byte:
;   +0  length  (1..255; 0 terminates)
;   +1  flags   (Q_VERTICAL = +32 address increment, Q_FILL = repeat one byte)
;   +2  VRAM address high
;   +3  VRAM address low
;   +4  `length` data bytes, or exactly one byte when Q_FILL is set
; -----------------------------------------------------------------------------

; -----------------------------------------------------------------------------
; queue_reset -- empty the queue.
; -----------------------------------------------------------------------------
.proc queue_reset
        lda #0
        sta ppubuf_len
        sta ppu_queue
        rts
.endproc

; -----------------------------------------------------------------------------
; queue_write_bytes -- append a byte-run command.
;   tmp0 = VRAM address high, tmp1 = low, tmp2 = extra flags,
;   tmp3 = length (1..250), ptr = source address.
; Returns carry set if the queue is full (command not appended).
; -----------------------------------------------------------------------------
.proc queue_write_bytes
        lda ppubuf_len
        clc
        adc tmp3
        bcs full
        adc #5                      ; 4 header bytes + terminator
        bcs full
        ldx ppubuf_len
        lda tmp3
        sta ppu_queue, x
        inx
        lda tmp2
        and #<(~Q_FILL)
        sta ppu_queue, x
        inx
        lda tmp0
        sta ppu_queue, x
        inx
        lda tmp1
        sta ppu_queue, x
        inx
        ldy #0
copy:   lda (ptr), y
        sta ppu_queue, x
        inx
        iny
        cpy tmp3
        bne copy
        stx ppubuf_len
        lda #0
        sta ppu_queue, x            ; keep the queue terminated
        clc
        rts
full:   sec
        rts
.endproc

; -----------------------------------------------------------------------------
; queue_write_fill -- append a repeat-one-byte command.
;   tmp0 = VRAM address high, tmp1 = low, tmp2 = extra flags,
;   tmp3 = repeat count (1..255), tmp4 = value.
; Returns carry set if the queue is full.
; -----------------------------------------------------------------------------
.proc queue_write_fill
        lda ppubuf_len
        clc
        adc #6
        bcs full
        ldx ppubuf_len
        lda tmp3
        sta ppu_queue, x
        inx
        lda tmp2
        ora #Q_FILL
        sta ppu_queue, x
        inx
        lda tmp0
        sta ppu_queue, x
        inx
        lda tmp1
        sta ppu_queue, x
        inx
        lda tmp4
        sta ppu_queue, x
        inx
        stx ppubuf_len
        lda #0
        sta ppu_queue, x
        clc
        rts
full:   sec
        rts
.endproc

; -----------------------------------------------------------------------------
; queue_flush -- execute every queued command. NMI context only.
;
; The byte counter lives in Y and the command flags in nmi_tmp1, so nothing the
; main thread owns is disturbed. Cost: 15 cycles per transferred byte plus about
; 40 cycles per command header -- see docs/architecture/FRAME_TIMING.md for the
; resulting per-frame byte budget.
; -----------------------------------------------------------------------------
.proc queue_flush
        lda ppubuf_len
        beq done
        bit PPUSTATUS               ; reset the $2006 write latch
        ldx #0
next:
        lda ppu_queue, x
        beq done
        tay                         ; Y = remaining byte count
        inx
        lda ppu_queue, x
        sta nmi_tmp1                ; flags
        inx
        and #Q_VERTICAL
        beq horizontal
        lda ppu_ctrl
        ora #PPUCTRL_INC32
        jmp set_ctrl
horizontal:
        lda ppu_ctrl
        and #<(~PPUCTRL_INC32)
set_ctrl:
        sta PPUCTRL
        lda ppu_queue, x
        sta PPUADDR
        inx
        lda ppu_queue, x
        sta PPUADDR
        inx
        lda nmi_tmp1
        and #Q_FILL
        bne do_fill
copy:   lda ppu_queue, x
        sta PPUDATA
        inx
        dey
        bne copy
        jmp next
do_fill:
        lda ppu_queue, x
        inx
fill:   sta PPUDATA
        dey
        bne fill
        jmp next
done:
        lda #0
        sta ppubuf_len
        sta ppu_queue
        rts
.endproc

; =============================================================== palette ===
.segment "RODATA"

; Default diagnostic palette. Every entry is a documented NES colour index in
; $00-$3F; $0D ("blacker than black", unsafe on some displays and capture
; hardware) is deliberately avoided. tests/test_assets.py enforces both rules.
palette_default:
        ; background palettes
        .byte $0F, $30, $10, $12    ; 0: black / white / grey / blue   (UI text)
        .byte $0F, $27, $17, $07    ; 1: black / amber / brown / dark brown
        .byte $0F, $2A, $1A, $0A    ; 2: black / green / mid green / dark green
        .byte $0F, $25, $15, $05    ; 3: black / pink / red / maroon
        ; sprite palettes
        .byte $0F, $30, $21, $11    ; 0: white / light blue / blue
        .byte $0F, $27, $16, $06    ; 1: amber / red / dark red
        .byte $0F, $2C, $1C, $0C    ; 2: cyan / teal / dark teal
        .byte $0F, $30, $10, $00    ; 3: greyscale ramp
