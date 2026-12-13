; M2-F.2 PLANNING ONLY -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; Candidate 32-bit generators for §6.2, written out so their SIZE can be
; measured by ca65 rather than estimated, and their CYCLE COST counted
; instruction by instruction rather than asserted.
;
; The state is the already-allocated `rng_state`, four bytes. No candidate
; may need more, and none here does.
;
; **THESE ARE NOT IMPLEMENTATIONS.** No production module includes this file
; and no Makefile target builds it; it exists to make the comparison table in
; M2F2_ARCHITECTURE_PROPOSAL.md a measurement.

        .setcpu "6502"

rng_state = $0100               ; a planning stand-in; the real alias is in the overlay
tmp0      = $10                 ; the GENERATOR's scratch: it clobbers all four
tmp1      = $11
tmp2      = $12
tmp3      = $13
; **THE RANGE MAPPER NEEDS SCRATCH THE GENERATOR DOES NOT TOUCH.** The first
; version of this file kept the bound in tmp0 and the threshold in tmp1 --
; which `xorshift32_*` destroys on its very first instruction, so the modulo
; loop compared against rubbish and spun. §6.2 asks for register and scratch
; clobbers to be ESTABLISHED, and this is what establishing them found.
rng_n     = $14
rng_thr   = $15

        .segment "PLAN1"

; ---------------------------------------------------------------------------
; CANDIDATE A -- Marsaglia xorshift32, the canonical (13, 17, 5) triple.
;
;   x ^= x << 13
;   x ^= x >> 17
;   x ^= x << 5
;
; Period 2^32 - 1 over the non-zero states; zero is a FIXED POINT and must be
; excluded at seeding. Published basis: Marsaglia, "Xorshift RNGs", Journal of
; Statistical Software 8(14), 2003.
;
; The 13 and 17 shifts are done as a byte reindex plus a small bit shift,
; which is what makes them affordable at all: << 13 is << 8 then << 5, and
; >> 17 is >> 16 then >> 1.
; ---------------------------------------------------------------------------
.export xorshift32_a
.proc xorshift32_a
        ; ---- t = x << 13, into tmp0..tmp3 ----
        ; x << 8 first: byte k of the result is byte k-1 of x.
        lda rng_state + 2
        sta tmp3
        lda rng_state + 1
        sta tmp2
        lda rng_state + 0
        sta tmp1
        lda #0
        sta tmp0
        ; then << 5
        ldx #5
:       asl tmp0
        rol tmp1
        rol tmp2
        rol tmp3
        dex
        bne :-
        ; x ^= t
        lda rng_state + 0
        eor tmp0
        sta rng_state + 0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3

        ; ---- t = x >> 17 ----
        ; x >> 16 first: byte k of the result is byte k+2 of x.
        lda rng_state + 3
        sta tmp1
        lda rng_state + 2
        sta tmp0
        lsr tmp1
        ror tmp0
        lda rng_state + 0
        eor tmp0
        sta rng_state + 0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1

        ; ---- t = x << 5 ----
        lda rng_state + 3
        sta tmp3
        lda rng_state + 2
        sta tmp2
        lda rng_state + 1
        sta tmp1
        lda rng_state + 0
        sta tmp0
        ldx #5
:       asl tmp0
        rol tmp1
        rol tmp2
        rol tmp3
        dex
        bne :-
        lda rng_state + 0
        eor tmp0
        sta rng_state + 0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3
        lda rng_state + 0
        rts
.endproc

        .segment "PLAN2"

; ---------------------------------------------------------------------------
; CANDIDATE B -- a 32-bit Galois LFSR, one bit per step.
;
;   carry = x & 1;  x >>= 1;  if carry: x ^= $A3000000   (taps 32,30,26,25)
;
; Period 2^32 - 1 with a primitive polynomial; zero is again a fixed point.
; Published basis: the maximal-length polynomial x^32 + x^30 + x^26 + x^25 + 1
; is standard (Xilinx XAPP052 and many LFSR tables).
;
; **ONE BIT PER STEP IS THE PROBLEM.** A whole output byte needs EIGHT steps,
; so this is only cheap per step, not per sample -- which is exactly the trap
; §6.2 warns against when it says not to select an algorithm because it is
; small.
; ---------------------------------------------------------------------------
.proc lfsr32_bit
        lsr rng_state + 3
        ror rng_state + 2
        ror rng_state + 1
        ror rng_state + 0
        bcc :+
        lda rng_state + 3
        eor #$A3
        sta rng_state + 3
:       rts
.endproc

.export lfsr32_byte
.proc lfsr32_byte
        ldx #8
:       jsr lfsr32_bit
        dex
        bne :-
        lda rng_state + 0
        rts
.endproc

        .segment "PLAN3"

; ---------------------------------------------------------------------------
; CANDIDATE C -- xorshift32 with the (8, 9, 23) triple.
;
; Marsaglia's paper lists this among the 81 triples with full period, and its
; FIRST AND THIRD SHIFTS ARE BYTE-ALIGNED-ADJACENT: << 8 is a pure byte
; reindex, >> 9 is >> 8 then >> 1, and << 23 is << 16 then << 7 -- but << 7 is
; still seven bit shifts, so the saving is smaller than it looks. Counted
; rather than assumed.
; ---------------------------------------------------------------------------
.export xorshift32_c
.proc xorshift32_c
        ; t = x << 8  -- a pure reindex, no bit shifts at all
        lda rng_state + 2
        sta tmp3
        lda rng_state + 1
        sta tmp2
        lda rng_state + 0
        sta tmp1
        lda #0
        sta tmp0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3

        ; t = x >> 9  ->  >> 8 then >> 1
        lda rng_state + 3
        sta tmp2
        lda rng_state + 2
        sta tmp1
        lda rng_state + 1
        sta tmp0
        lsr tmp2
        ror tmp1
        ror tmp0
        lda rng_state + 0
        eor tmp0
        sta rng_state + 0
        lda rng_state + 1
        eor tmp1
        sta rng_state + 1
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2

        ; t = x << 23  ->  << 16 then << 7
        lda rng_state + 1
        sta tmp3
        lda rng_state + 0
        sta tmp2
        lda #0
        sta tmp1
        sta tmp0
        ldx #7
:       asl tmp2
        rol tmp3
        dex
        bne :-
        lda rng_state + 2
        eor tmp2
        sta rng_state + 2
        lda rng_state + 3
        eor tmp3
        sta rng_state + 3
        lda rng_state + 0
        rts
.endproc

        .segment "PLAN4"

; ---------------------------------------------------------------------------
; THE RANGE MAPPER -- unbiased rejection, bounded retries, resumable.
;
; A = the exclusive bound n (spread + 1). Returns C set on acceptance with the
; value in A, C clear when the retry budget for this slice was exhausted --
; which the CALLER resumes later, and which is unbiased because the state has
; simply advanced.
;
; THE THRESHOLD IS floor(256 / n) * n, computed by repeated subtraction
; because the 6502 has no divide. n <= 49, so the loop runs at most 5 times
; for the smallest n -- bounded and small.
; ---------------------------------------------------------------------------
.export range_reject
.proc range_reject
        sta rng_n               ; n
        ; threshold = 256 - (256 mod n) == (-n mod n) computed as below
        lda #0
        sec
        sbc rng_n                ; A = 256 - n
:       sec
        sbc rng_n
        bcs :-
        adc rng_n                ; A = 256 mod n  (back up one)
        sta rng_thr
        lda #0
        sec
        sbc rng_thr
        sta rng_thr                ; tmp1 = 256 - (256 mod n) = threshold
        ldy #4                  ; retry budget for this slice
retry:  jsr xorshift32_c
        cmp rng_thr
        bcc accept
        dey
        bne retry
        clc                     ; budget exhausted: the caller resumes
        rts
accept: ; A < threshold: reduce modulo n by repeated subtraction
:       cmp rng_n
        bcc done
        sec
        sbc rng_n
        jmp :-
done:   sec
        rts
.endproc
