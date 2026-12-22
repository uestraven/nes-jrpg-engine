; -----------------------------------------------------------------------------
; overlay_probe.s -- the QUALIFICATION-ONLY battle-side consumer of the M2-E
; scene overlay.
;
; ASSIGNMENT 021-B §5. ABSENT FROM THE PRODUCTION ROM. This module is linked
; only by `make overlay-fixture`, which also defines OVERLAY_PROBE so that the
; two call sites in `battle_entry.s` exist; every other build assembles those
; to nothing and never links this file. `HostOverlayFixtureIsolation` asserts
; both halves.
;
; -----------------------------------------------------------------------------
; WHAT IT IS FOR
;
; §5 requires the approved aliases be exercised "through executed 6502
; instructions" -- CPU writes to all 288 bytes, CPU reads verifying what was
; written, explicit coverage of `$04A2` and `$05C1`, and nothing immediately
; outside the range disturbed. Injecting memory from the emulator would prove
; the oracle; only a battle-side WRITE proves the ownership transfer, because
; only a write that the 6502 actually performs can collide with an exploration
; consumer that should not be running.
;
; IT IS NOT COMBAT. §3 forbids speculative combat structures and §5 says the
; fixture "demonstrates the memory mechanism, not combat functionality". There
; is no roster here, no enemy record and no turn order: there is a pattern, a
; write pass, a read pass and a result.
;
; -----------------------------------------------------------------------------
; WHY IT NEEDS NO RAM OF ITS OWN, WHICH §5 ALSO FORBIDS
;
; Its bookkeeping lives INSIDE THE OVERLAY, and that is sound for the same
; reason the overlay works at all: within a battle the overlay is
; battle-owned, so it persists from one battle frame to the next. Exploration
; reclaims it only at `load_scene`, by which time this probe has stopped
; running.
;
; The last four bytes carry the result, at `bov_base + OVP_RESULT`:
;
;   +284  $5A magic, so a test can tell "the probe ran" from "the bytes
;         happen to look like this"
;   +285  the pattern index just applied, 0..OVP_PATTERNS-1, or $FF from
;         `ovp_init` meaning none yet
;   +286  mismatches found by the read pass, saturating at 255
;   +287  battle frames the probe has completed, saturating at 255
;
; The write pass covers all 288 bytes INCLUDING those four -- that is what
; "all 288" means -- and the result is written afterwards, so a test reads the
; pattern in bytes 0..283 and the result in 284..287. The index and the frame
; count are therefore read out BEFORE the pass destroys them and written back
; after, which is the only state this module carries.
;
; -----------------------------------------------------------------------------
; FIVE PATTERNS, ONE PER BATTLE FRAME, CYCLING
;
; §6.2 prescribes `$00`, `$FF`, `$AA`, `$55` and an address-dependent pattern.
; A constant pattern cannot distinguish a byte that was written from a byte
; that merely already held that value, which is why `$00` alone would be the
; weakest possible choice and why all five are driven. One per frame rather
; than all five per frame: five passes is about 20,000 cycles and would not
; fit a frame.
;
; THE ADDRESS-DEPENDENT PATTERN IS THE ADDRESS'S OWN LOW BYTE, and the
; arithmetic is the same in both halves of the range by coincidence worth
; stating: `bov_base` is `$04A2`, so offset `y` is at `$04A2 + y` and offset
; `256 + y` is at `$05A2 + y`; both have low byte `($A2 + y) & $FF`. One
; formula, `<bov_base + y`, covers the whole range.
;
; -----------------------------------------------------------------------------
; THE RANGE IS WALKED AS TWO ABSOLUTE,Y CHUNKS
;
; 288 bytes does not fit one 8-bit index, and `sta (ptr), y` would need the
; pointer maintained. `sta abs, y` is legal (opcode $99), so the pass is a
; 256-byte chunk from `bov_base` and a 32-byte chunk from `bov_base + 256`.
; No pointer, no 16-bit counter, and the two chunk bases are both derived
; from the alias rather than written as literals.
; -----------------------------------------------------------------------------

.include "world.inc"

;: Offset of the four result bytes within the overlay.
OVP_RESULT      = 284
OVP_MAGIC       = $5A
OVP_PATTERNS    = 5
;: The index `ovp_init` leaves, meaning "no pass has run yet".
OVP_NO_PASS     = $FF

.export ovp_init, ovp_tick

.segment "WORLDRO2"

;: The four constant patterns. The fifth is computed, so it is not here --
;: and `HostOverlayProbeContract` asserts this table is four entries, so that
;: a fifth constant cannot quietly replace the address-dependent pass.
ovp_pattern:
        .byte $00, $FF, $AA, $55

.segment "WORLD2"

; -----------------------------------------------------------------------------
; ovp_init -- called once per battle, at acquisition.
;
; Marks the overlay as battle-owned and records that no pass has run. Called
; from `battle_enter` AFTER `battle_init_state` and BEFORE `battle_compose`,
; which is the moment §4.4 phase 4 describes: the battle has acquired the
; overlay and may initialise its working memory.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc ovp_init
        lda #OVP_MAGIC
        sta bov_base + OVP_RESULT
        lda #OVP_NO_PASS
        sta bov_base + OVP_RESULT + 1
        lda #0
        sta bov_base + OVP_RESULT + 2   ; mismatches
        sta bov_base + OVP_RESULT + 3   ; frames
        rts
.endproc

; -----------------------------------------------------------------------------
; ovp_tick -- one write pass and one read pass over all 288 bytes.
;
; Called once per battle frame from `battle_enter`'s loop, after
; `battle_frame`. Clobbers A, X, Y, tmp0, tmp1, tmp2, tmp3 -- all of which
; `battle_frame`'s far call has already clobbered, so no caller owns them
; across this point.
; -----------------------------------------------------------------------------
.proc ovp_tick
        ; ---- carry the index and the frame count out of harm's way ----
        ; The write pass is about to overwrite the result bytes along with
        ; everything else, because "all 288" includes them.
        lda bov_base + OVP_RESULT + 1
        cmp #OVP_NO_PASS
        beq first
        clc
        adc #1
        cmp #OVP_PATTERNS
        bcc have_index
first:  lda #0
have_index:
        sta tmp0                        ; the pattern index for this frame
        lda bov_base + OVP_RESULT + 3
        sta tmp1                        ; frames completed so far

        ; ---- the write pass ----
        lda tmp0
        cmp #OVP_PATTERNS - 1
        beq write_addr                  ; the last index is the computed one
        tax
        lda ovp_pattern, x
        sta tmp2                        ; the constant for this pass

        ldy #0
:       lda tmp2
        sta bov_base, y
        iny
        bne :-
        ldy #0
:       lda tmp2
        sta bov_base + 256, y
        iny
        cpy #(::BOV_SIZE - 256)
        bne :-
        jmp verify

write_addr:
        ; THE ADDRESS'S OWN LOW BYTE. `<bov_base + y` is correct for both
        ; chunks; see the header.
        ldy #0
:       tya
        clc
        adc #<bov_base
        sta bov_base, y
        iny
        bne :-
        ldy #0
:       tya
        clc
        adc #<bov_base
        sta bov_base + 256, y
        iny
        cpy #(::BOV_SIZE - 256)
        bne :-

verify:
        ; ---- the read pass ----
        ; Every byte read back and compared against what the pattern says it
        ; should be. `tmp3` accumulates mismatches, saturating: a count that
        ; wrapped to zero would read as "no failures", which is the rule every
        ; other counter in this engine follows.
        lda #0
        sta tmp3

        lda tmp0
        cmp #OVP_PATTERNS - 1
        beq read_addr

        ldy #0
:       lda bov_base, y
        cmp tmp2
        beq :+
        jsr ovp_count
:       iny
        bne :--
        ldy #0
:       lda bov_base + 256, y
        cmp tmp2
        beq :+
        jsr ovp_count
:       iny
        cpy #(::BOV_SIZE - 256)
        bne :--
        jmp done

read_addr:
        ldy #0
:       tya
        clc
        adc #<bov_base
        cmp bov_base, y
        beq :+
        jsr ovp_count
:       iny
        bne :--
        ldy #0
:       tya
        clc
        adc #<bov_base
        cmp bov_base + 256, y
        beq :+
        jsr ovp_count
:       iny
        cpy #(::BOV_SIZE - 256)
        bne :--

done:
        ; ---- 027-B: RELEASE THE ONE BYTE THE SCENE LIFECYCLE READS ----
        ; **THE PROBE WRITES ARBITRARY BYTES OVER THE COMBAT MODEL, AND SINCE
        ; 027-B ONE OF THEM ENDS THE BATTLE.** `cb_diag_request` leaves the
        ; scene when `cb_outcome` is non-zero, which is correct for a real
        ; battle and is reached here because the pattern writes `$AA` into
        ; that alias -- measured on the first run after 027-B: `bt_phase` 6
        ; after three probe frames, 126 of 284 bytes holding reclaimed
        ; EXPLORATION state rather than the pattern, and the fixture reporting
        ; the overlay as unwritten when what had actually happened was that
        ; the battle was over.
        ;
        ; The release goes AFTER the read pass, so "all 288 bytes written and
        ; read back" -- 021-B §5's requirement -- is still literally true of
        ; the byte; what is given up is only its persistence into the NEXT
        ; frame, which no part of §5 asks for. The alternative was a
        ; fixture-only guard on the production exit, and a conditional in the
        ; scene lifecycle is a worse thing to own than one store in a module
        ; the production ROM does not link.
        lda #CB_OUT_NONE
        sta cb_outcome

        ; ---- publish ----
        lda #OVP_MAGIC
        sta bov_base + OVP_RESULT
        lda tmp0
        sta bov_base + OVP_RESULT + 1
        lda tmp3
        sta bov_base + OVP_RESULT + 2
        lda tmp1
        cmp #255
        beq frames_full
        clc
        adc #1
frames_full:
        sta bov_base + OVP_RESULT + 3
        rts
.endproc

; -----------------------------------------------------------------------------
; ovp_count -- one saturating mismatch. Preserves A and Y, which the compare
; loops are both using.
; -----------------------------------------------------------------------------
.proc ovp_count
        pha
        lda tmp3
        cmp #255
        beq :+
        clc
        adc #1
        sta tmp3
:       pla
        rts
.endproc
