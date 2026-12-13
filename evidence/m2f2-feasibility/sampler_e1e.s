; M2-F.2 FEASIBILITY PROTOTYPE -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; Work package E.1-E (§10): the range sampler split so that EVERY raw byte can
; be driven through the actual assembly acceptance and reduction paths.
;
; **THE PLANNING HARNESS COULD NOT DO THIS.** It let the generator supply the
; raw byte, so it observed whatever bytes the sequence happened to produce --
; which established output coverage and aggregate rejection frequency and
; NOT exhaustive raw-byte mapping correctness, exactly as §10 says. Taking
; the byte in A makes all 256 reachable for every bound.

        .setcpu "6502"

rng_n   = $14
rng_thr = $15
rng_v   = $16
rng_m   = $17
rng_nm1 = $18

        .segment "SAMP1"

; ---------------------------------------------------------------------------
; range_decide -- A = raw byte, X = bound n. C set on acceptance, A = reduced.
;
; The same acceptance and reduction logic the scheduler would use, with the
; generator call removed so the input is controlled.
; ---------------------------------------------------------------------------
.export range_decide
.proc range_decide
        sta rng_v               ; the raw byte under test
        stx rng_n
        txa
        sec
        sbc #1
        sta rng_nm1
        and rng_n
        bne has_rem             ; n & (n-1) != 0 -> not a power of two

        ; ---- n divides 256: ACCEPT UNCONDITIONALLY, reduce by masking ----
        lda rng_v
        and rng_nm1
        sec
        rts

has_rem:
        ; threshold = 256 - (256 mod n), computed in eight bits throughout:
        ; (256 - n) mod n == 256 mod n, and 256 - n always fits.
        lda #0
        sec
        sbc rng_n
        jsr reduce_a
        sta rng_thr
        lda #0
        sec
        sbc rng_thr
        sta rng_thr             ; = 256 - (256 mod n)
        lda rng_v
        cmp rng_thr
        bcs reject
        jsr reduce_a            ; A still holds the raw byte
        sec
        rts
reject: clc
        rts
.endproc

; ---------------------------------------------------------------------------
; reduce_a -- A = A mod rng_n, bounded subtract-shift ladder.
; ---------------------------------------------------------------------------
.export reduce_a
.proc reduce_a
        sta rng_m + 1           ; borrow a byte above rng_m for the value
        lda rng_n
        sta rng_m
        ldx #0
up:     lda rng_m
        cmp #$80
        bcs down
        asl a
        cmp rng_m + 1
        beq take
        bcs down
take:   sta rng_m
        inx
        cpx #8
        bcc up
down:   lda rng_m + 1
loop:   cmp rng_m
        bcc skip
        sec
        sbc rng_m
skip:   lsr rng_m
        dex
        bpl loop
        rts
.endproc
