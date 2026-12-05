; -----------------------------------------------------------------------------
; input.s -- standard NES controller polling.
;
; Reference: https://www.nesdev.org/wiki/Standard_controller and
;            https://www.nesdev.org/wiki/Controller_reading (verified 2026-12-05).
;
; DMC interaction: the DMC sample fetch steals a CPU cycle, and on the real 2A03
; a steal landing on a $4016/$4017 read can duplicate or drop a bit of the
; controller shift register. The documented software mitigation is to re-read
; until two consecutive reads agree, which is what input_poll does (bounded to
; four attempts so that a controller being physically moved cannot stall the
; frame). docs/architecture/FRAME_TIMING.md records the resulting worst case.
;
; input_poll runs in NMI context and therefore uses nmi_tmp0..nmi_tmp3 only.
; -----------------------------------------------------------------------------

.include "engine.inc"

.segment "CODE"

.proc input_init
        lda #0
        sta pad1
        sta pad1_prev
        sta pad1_new
        sta pad2
        sta pad2_prev
        sta pad2_new
        rts
.endproc

; -----------------------------------------------------------------------------
; read_raw -- one strobe-and-shift pass. Result: nmi_tmp0 = port 1,
;             nmi_tmp1 = port 2, bit 7 = A ... bit 0 = Right.
;
; Only bit 0 of each read is used, so expansion-port and open-bus bits in
; bits 1-4 are ignored.
; -----------------------------------------------------------------------------
.proc read_raw
        lda #1
        sta JOY1                    ; strobe high: latch button state
        lda #0
        sta JOY1                    ; strobe low: begin serial shift
        ldx #8
loop:
        lda JOY1
        lsr a                       ; bit 0 -> carry
        rol nmi_tmp0
        lda JOY2
        lsr a
        rol nmi_tmp1
        dex
        bne loop
        rts
.endproc

; -----------------------------------------------------------------------------
; input_poll -- update pad1/pad2 (held), pad1_new/pad2_new (newly pressed).
; -----------------------------------------------------------------------------
.proc input_poll
        lda pad1
        sta pad1_prev
        lda pad2
        sta pad2_prev

        ldy #4                      ; bounded re-read attempts
        jsr read_raw
        lda nmi_tmp0
        sta nmi_tmp2
        lda nmi_tmp1
        sta nmi_tmp3
again:
        jsr read_raw
        lda nmi_tmp0
        cmp nmi_tmp2
        bne differ
        lda nmi_tmp1
        cmp nmi_tmp3
        beq stable
differ:
        lda nmi_tmp0
        sta nmi_tmp2
        lda nmi_tmp1
        sta nmi_tmp3
        dey
        bne again                   ; after four attempts, accept the last read
stable:
        lda nmi_tmp0
        sta pad1
        eor pad1_prev
        and pad1
        sta pad1_new

        lda nmi_tmp1
        sta pad2
        eor pad2_prev
        and pad2
        sta pad2_new
        rts
.endproc
