; -----------------------------------------------------------------------------
; frame.s -- minimal frame scheduler: NMI handler, frame synchronisation,
;            frame counter, missed-deadline detection and idle measurement.
;
; Thread model (documented in docs/architecture/FRAME_TIMING.md):
;
;   * The main thread never writes a PPU register except while rendering is
;     disabled. All in-frame PPU work is queued into $0300-$03FF and performed
;     by the NMI handler inside vertical blank.
;   * The NMI handler never writes an MMC3 register and never touches the main
;     thread's scratch variables (tmp0-tmp7, ptr). Only mapper-register
;     writes from the main thread exist, so no mapper race is possible.
;   * Hand-off uses nmi_ready (main -> NMI) and nmi_count (NMI -> main). Both are
;     single bytes written by exactly one side, so no critical section is needed.
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "CODE"

; -----------------------------------------------------------------------------
; frame_init -- reset all scheduler state. Called from reset with NMI disabled.
; -----------------------------------------------------------------------------
.proc frame_init
        lda #0
        sta frame_count
        sta frame_count+1
        sta nmi_count
        sta nmi_ready
        sta missed_count
        sta missed_count+1
        sta idle_lo
        sta idle_hi
        sta spare_lo
        sta spare_hi
        sta oam_dirty
        sta band_on
        sta ppubuf_len
        rts
.endproc

; -----------------------------------------------------------------------------
; frame_begin -- safely activate rendering and NMI.
;
; Called once the first screen has been drawn with rendering disabled. Waits for
; the start of a vertical blank so that enabling rendering cannot happen
; mid-frame, then arms NMI.
; -----------------------------------------------------------------------------
.proc frame_begin
        bit PPUSTATUS               ; clear any stale vblank latch
:       bit PPUSTATUS
        bpl :-                      ; wait for vblank to begin
        lda #0
        sta missed_count            ; discard the pre-arming state
        sta missed_count+1
        sta nmi_count
        lda ppu_mask
        sta PPUMASK
        lda ppu_ctrl
        ora #PPUCTRL_NMI
        sta ppu_ctrl
        sta PPUCTRL
        rts
.endproc

; -----------------------------------------------------------------------------
; wait_frame -- publish this frame's updates and block until the NMI consumed
;               them. Spare CPU time is measured by counting loop iterations.
;
; The loop body costs a fixed number of cycles (see FRAME_TIMING.md); the
; latched count in spare_lo/spare_hi therefore scales linearly with the CPU time
; the main thread did not need.
; -----------------------------------------------------------------------------
.proc wait_frame
        lda #1
        sta nmi_ready
        lda nmi_count
loop:
        inc idle_lo
        bne :+
        inc idle_hi
:       cmp nmi_count
        beq loop
        rts
.endproc

; -----------------------------------------------------------------------------
; nmi_handler -- vertical blank service routine.
;
; Fixed order: OAM DMA, queued VRAM writes, PPUCTRL/PPUMASK, scroll restore,
; then counters, controller polling and the audio tick (all of which are
; outside the VRAM-critical window and may legitimately run past vblank).
; -----------------------------------------------------------------------------
.proc nmi_handler
        pha
        txa
        pha
        tya
        pha

        ; ---- optional vblank-overrun instrument (frame timing test) ----
        ; Setting the red emphasis bit tints every pixel rendered while it is
        ; set. If the handler finishes inside vertical blank nothing is tinted;
        ; if it overruns, a red band appears at the top of the screen whose
        ; height is the overrun in scanlines. Cost: 8 CPU cycles per frame when
        ; enabled, 5 when disabled.
        lda band_on
        beq :+
        lda ppu_mask
        ora #PPUMASK_EMPH_R
        sta PPUMASK
:
        lda nmi_ready
        beq no_updates

        lda #0
        sta nmi_ready

        ; ---- OAM DMA: 513 or 514 CPU cycles, must be first ----
        ; The macro expands to exactly the instructions that used to be
        ; written out here, so the vertical-blank cost is unchanged. It is
        ; shared with `ppu_render_on`, which must flush the same shadow while
        ; still in forced blank -- see OAM_DMA_NOW in engine.inc.
        lda oam_dirty
        beq skip_oam
        OAM_DMA_NOW                 ; the main thread re-arms oam_dirty
skip_oam:

        ; ---- queued VRAM writes ----
        jsr queue_flush

        ; ---- rendering configuration and scroll restoration ----
        lda ppu_mask
        sta PPUMASK
        lda ppu_ctrl
        sta PPUCTRL
        bit PPUSTATUS               ; reset the $2005/$2006 write latch
        lda scroll_x
        sta PPUSCROLL
        lda scroll_y
        sta PPUSCROLL
        jmp counters

no_updates:
        ; The main thread did not finish preparing this frame in time. Only the
        ; saturating count is kept: a per-frame flag would need a reader, and
        ; every screen reports the count instead.
        inc missed_count
        bne counters
        inc missed_count+1
        bne counters
        lda #$FF                    ; saturate rather than wrap
        sta missed_count
        sta missed_count+1

counters:
        inc frame_count
        bne :+
        inc frame_count+1
:       inc nmi_count

        ; ---- latch and restart the idle measurement ----
        lda idle_lo
        sta spare_lo
        lda idle_hi
        sta spare_hi
        lda #0
        sta idle_lo
        sta idle_hi

        jsr input_poll
        jsr apu_tick

        lda band_on
        beq :+
        lda ppu_mask
        sta PPUMASK                 ; end of the instrumented interval
:
        pla
        tay
        pla
        tax
        pla
        rti
.endproc

; -----------------------------------------------------------------------------
; irq_handler -- defensive handler only.
;
; MMC3 IRQs, the APU frame IRQ and the DMC IRQ are all disabled for the whole of
; M0, so this should never execute. It acknowledges every documented source and
; returns, so a spurious IRQ (or a stray BRK) cannot wedge the machine.
; -----------------------------------------------------------------------------
.proc irq_handler
        pha
        lda #0
        sta MMC3_IRQ_DISABLE        ; acknowledge + keep MMC3 IRQ disabled
        lda APU_STATUS              ; reading $4015 clears the APU frame IRQ flag
        pla
        rti
.endproc
