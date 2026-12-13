; M2-F.2 PLANNING ONLY -- NOT PRODUCTION, NOT LINKED INTO ANY ROM.
;
; The remaining scheduler components, written out so §13.2's itemized PRG
; estimate can be a MEASUREMENT. The earlier assessment's ~900-byte figure
; predates M2-F.1 and §13.2 says it cannot be treated as occupancy.
;
; These are shapes, not implementations: they use the accepted field names and
; the accepted eight-slot model, and they are deliberately written the way the
; real routines would be -- indexed by slot, no copied records, no new state.

        .setcpu "6502"

CB_MAX        = 8
CB_EMPTY      = $FF
CB_F_LIVE     = $01
CB_F_ALIVE    = $04
CB_F_ACTED    = $10
CB_F_FLED     = $20
CB_F_REVIVED  = $80

; **PLANNING STAND-IN ADDRESSES, CLEAR OF THE CODE IMAGE.** The harness links
; these routines into a FLAT memory image at $0200, so a stand-in field
; address inside that range is overwritten by the code and vice versa. The
; first version put cb_flags at $0400, and `round_begin` clearing eight flag
; bytes overwrote `init_one`'s closing `rts` -- after which execution ran into
; the next routine and the verification CPU raised on `$7C`. The real aliases
; are in the overlay at $04A2 and no such collision exists there; this is an
; artifact of the harness and is recorded so the next planning file avoids it.
cb_flags = $0600
cb_eagi  = $0610
cb_init  = $0620
cb_tie   = $0628
cb_order = $0630
cb_turn  = $0640
cb_round = $0641
act_actor = $0642
cmb_a    = $0650
tmp0 = $10
tmp1 = $11
tmp2 = $12
tmp3 = $13

        .segment "PLANA"

; ---------------------------------------------------------------------------
; eligible -- is slot X eligible to PARTICIPATE in a round?
;
; §5.2: present, alive, not fled. **`CB_F_LIVE` IS NEVER READ AS POSITIVE HP**
; -- §5.1 states that explicitly and the two bits are tested separately here.
; Returns C set when eligible.
; ---------------------------------------------------------------------------
.export eligible
.proc eligible
        lda cb_flags, x
        and #CB_F_LIVE
        beq no
        lda cb_flags, x
        and #CB_F_ALIVE
        beq no
        lda cb_flags, x
        and #CB_F_FLED
        bne no
        sec
        rts
no:     clc
        rts
.endproc

; ---------------------------------------------------------------------------
; schedulable -- may slot X be SELECTED as the next actor?
;
; §5.2's revalidation: everything `eligible` checks, plus not already acted
; and not revived this round. Separate from `eligible` because the order is
; built once and revalidated per selection -- §5.3's skip rule.
; ---------------------------------------------------------------------------
.export schedulable
.proc schedulable
        jsr eligible
        bcc no
        lda cb_flags, x
        and #CB_F_ACTED
        bne no
        lda cb_flags, x
        and #CB_F_REVIVED
        bne no
        sec
        rts
no:     clc
        rts
.endproc

        .segment "PLANB"

; ---------------------------------------------------------------------------
; init_one -- the initiative arithmetic for slot X, with a SIGNED intermediate.
;
; §3.2: the intermediate must represent values below zero and above 255 before
; saturation. `agi + roll - floor(spread/2)` with agi <= 255, roll <= 48 and
; the offset <= 24 spans -23 .. 303, so sixteen bits signed is the minimum and
; is what this uses -- cmb_a/cmb_a+1.
;
; On entry A = roll, X = slot. `spread` is recomputed rather than stored,
; because storing it would be a new field and §11.2 forbids one.
; ---------------------------------------------------------------------------
.export init_one
.proc init_one
        sta tmp0                ; roll
        lda cb_eagi, x
        sta tmp1                ; agi
        ; spread = clamp(4, 48, agi >> 1)
        lsr a
        cmp #4
        bcs :+
        lda #4
:       cmp #49
        bcc :+
        lda #48
:       sta tmp2                ; spread
        lsr a                   ; floor(spread / 2)
        sta tmp3
        ; cmb_a = agi + roll  (16-bit, cannot exceed 303)
        lda tmp1
        clc
        adc tmp0
        sta cmb_a
        lda #0
        adc #0
        sta cmb_a + 1
        ; cmb_a -= floor(spread / 2)
        lda cmb_a
        sec
        sbc tmp3
        sta cmb_a
        lda cmb_a + 1
        sbc #0
        sta cmb_a + 1
        ; saturate: negative -> 1, > 255 -> 255, 0 -> 1
        lda cmb_a + 1
        beq low_byte
        bmi under               ; high byte negative: clamp to 1
        lda #255                ; high byte non-zero positive: clamp to 255
        sta cb_init, x
        rts
under:  lda #1
        sta cb_init, x
        rts
low_byte:
        lda cmb_a
        bne store
        lda #1
store:  sta cb_init, x
        rts
.endproc

        .segment "PLANC"

; ---------------------------------------------------------------------------
; build_order -- the eligible slots, ascending, then $FF sentinels.
;
; §8.1: slot INDICES, not copied records, and no stored population count --
; the sentinel is what ends the sequence, so nothing can take a prefix bound
; on a count the way `ent_count` and `party_count` warn about.
; ---------------------------------------------------------------------------
.export build_order
.proc build_order
        ldy #0
        ldx #0
scan:   jsr eligible
        bcc skip
        txa
        sta cb_order, y
        iny
skip:   inx
        cpx #CB_MAX
        bcc scan
        ; pad with sentinels
        lda #CB_EMPTY
pad:    cpy #CB_MAX
        bcs done
        sta cb_order, y
        iny
        bne pad
done:   rts
.endproc

        .segment "PLAND"

; ---------------------------------------------------------------------------
; sort_order -- insertion sort of the order sequence by the total order
;               (cb_init desc, cb_tie desc, slot asc).
;
; §8.2 recommends insertion sort over at most eight indices; at most 28
; pairwise comparisons. The sentinels sort to the end because `before` treats
; an invalid slot as lowest.
; ---------------------------------------------------------------------------
.export sort_order
.proc sort_order
        ldy #1
outer:  cpy #CB_MAX
        bcs done
        lda cb_order, y
        sta tmp0                ; the element being inserted
        sty tmp1                ; its position
inner:  ldy tmp1
        beq place
        dey
        lda cb_order, y
        sta tmp2                ; the element to its left
        ldx tmp0
        ldy tmp2
        jsr before              ; C set if tmp0 must precede tmp2
        bcc place
        ; shift tmp2 right one
        ldy tmp1
        lda tmp2
        sta cb_order, y
        dec tmp1
        jmp inner
place:  ldy tmp1
        lda tmp0
        sta cb_order, y
        ldy tmp1
        iny
        ; advance the outer cursor: it was saved before the shifts
        lda tmp3
        clc
        adc #1
        sta tmp3
        tay
        jmp outer
done:   rts
.endproc

; ---------------------------------------------------------------------------
; before -- does slot X precede slot Y in the total order? C set if so.
;
; An invalid slot ($FF) is lowest, so sentinels fall to the end without a
; special case in the sort.
; ---------------------------------------------------------------------------
.export before
.proc before
        cpy #CB_EMPTY
        beq yes                 ; anything precedes a sentinel
        cpx #CB_EMPTY
        beq no                  ; a sentinel precedes nothing
        lda cb_init, x
        cmp cb_init, y
        beq tie
        bcs yes                 ; higher initiative first
        bcc no
tie:    lda cb_tie, x
        cmp cb_tie, y
        beq slot
        bcs yes                 ; higher tie byte first
        bcc no
slot:   cpx #0                  ; lower slot index first
        txa
        cmp #0
        tya
        sta tmp2
        txa
        cmp tmp2
        bcc yes
no:     clc
        rts
yes:    sec
        rts
.endproc

        .segment "PLANE"

; ---------------------------------------------------------------------------
; next_actor -- advance cb_turn to the next SCHEDULABLE entry and publish it.
;
; §5.3 and §9.4: an unavailable entry is skipped without a duplicate turn, an
; invalid actor publication or a failure to advance. `act_actor` is set to
; CB_EMPTY when the round is exhausted, never to a stale index.
; ---------------------------------------------------------------------------
.export next_actor
.proc next_actor
        ldy cb_turn
loop:   cpy #CB_MAX
        bcs exhausted
        lda cb_order, y
        cmp #CB_EMPTY
        beq exhausted
        tax
        sty tmp0
        jsr schedulable
        ldy tmp0
        bcs found
        iny
        jmp loop
found:  iny
        sty cb_turn
        lda cb_order, y
        ; (the caller publishes; X already holds the slot)
        txa
        sta act_actor
        sec
        rts
exhausted:
        sty cb_turn
        lda #CB_EMPTY
        sta act_actor
        clc
        rts
.endproc

; ---------------------------------------------------------------------------
; complete_turn -- consume the active combatant's turn exactly once.
;
; §9.4: the same completion event must not be accepted repeatedly, which is
; why the guard is the ACTED bit on the actor itself rather than a separate
; latch -- a second completion finds the bit already set and does nothing.
; ---------------------------------------------------------------------------
.export complete_turn
.proc complete_turn
        lda act_actor
        cmp #CB_EMPTY
        beq none
        tax
        lda cb_flags, x
        and #CB_F_ACTED
        bne none                ; already consumed: reject the repeat
        lda cb_flags, x
        ora #CB_F_ACTED
        sta cb_flags, x
        lda #CB_EMPTY
        sta act_actor
        sec
        rts
none:   clc
        rts
.endproc

; ---------------------------------------------------------------------------
; round_begin -- the round-boundary flag maintenance of §7.1 steps 2-4.
; ---------------------------------------------------------------------------
.export round_begin
.proc round_begin
        inc cb_round
        ldx #CB_MAX - 1
:       lda cb_flags, x
        and #<~(CB_F_ACTED | CB_F_REVIVED)
        sta cb_flags, x
        lda #0
        sta cb_init, x
        sta cb_tie, x
        dex
        bpl :-
        lda #0
        sta cb_turn
        rts
.endproc
