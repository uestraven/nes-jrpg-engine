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
; **THE SORT'S OWN STATE, AND IT MUST NOT BE GENERAL SCRATCH.** §6 forbids
; assuming scratch survives a frame or a banked call, and the first sort
; prototype kept its outer cursor in `tmp3` -- which it never initialised and
; which the initiative arithmetic and the generator both clobber. An
; implementation must source these four bytes from `cmb_a..cmb_h`, the
; existing arithmetic scratch §11.1 permits, and must not expect them to
; survive a slice boundary: the sort runs to completion inside one slice.
sort_n    = $0660
sort_i    = $0661
sort_j    = $0662
sort_key  = $0663
anm_subject = $0664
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
; sort_order -- insertion sort of the VALID PREFIX of cb_order, by the total
;               order (cb_init desc, cb_tie desc, slot asc).
;
; THREE CORRECTIONS FROM THE FIRST PROTOTYPE, EACH A DEFECT RATHER THAN A
; REFINEMENT:
;
;   * the outer cursor lived in `tmp3`, which was never initialised and which
;     `init_one` and the generator both clobber. It now has its own byte and
;     is preserved across the inner loop.
;   * it sorted all eight entries including sentinels, which is why the
;     EMPTY order was four times more expensive than a full one. It now
;     counts the valid prefix and sorts only that.
;   * there was no early return. Zero or one entries now return immediately.
;
; At most 28 comparisons for eight entries, as §8.2 states.
; ---------------------------------------------------------------------------
.export sort_order
.proc sort_order
        ; ---- the valid prefix: entries up to the first sentinel ----
        ldx #0
count:  lda cb_order, x
        cmp #CB_EMPTY
        beq counted
        inx
        cpx #CB_MAX
        bcc count
counted:
        stx sort_n
        cpx #2
        bcc done                ; EARLY RETURN: 0 or 1 entries need no sort
        ldy #1
outer:  cpy sort_n
        bcs done
        sty sort_i              ; the outer cursor, in its own byte
        lda cb_order, y
        sta sort_key
        dey
        sty sort_j
inner:  ldy sort_j
        lda cb_order, y
        tay                     ; Y = the element at j
        ldx sort_key            ; X = the element being inserted
        jsr before              ; C set if X must precede Y
        bcc place
        ldy sort_j
        lda cb_order, y
        iny
        sta cb_order, y         ; shift it right
        dec sort_j
        bpl inner
place:  ldy sort_j
        iny
        lda sort_key
        sta cb_order, y
        ldy sort_i
        iny
        jmp outer
done:   rts
.endproc

; ---------------------------------------------------------------------------
; before -- a STRICT TOTAL ORDER on slot indices. C set iff X precedes Y.
;
; **TWO SENTINELS MUST NOT COMPARE AS PRECEDING EACH OTHER**, and the first
; prototype said they did: its very first test was `cpy #CB_EMPTY / beq yes`,
; so `before($FF, $FF)` returned true. That is not a strict order -- it makes
; the relation reflexive on sentinels -- and an insertion sort over such a
; comparator can shift an element past itself.
;
; The tie-break on the slot index was also written incorrectly in the first
; prototype: it loaded and compared registers in an order that produced no
; defined answer. Both are corrected and the relation is now:
;
;   X == Y                 -> false (irreflexive)
;   X sentinel             -> false (a sentinel precedes nothing)
;   Y sentinel, X valid    -> true
;   else higher cb_init    -> true
;   else higher cb_tie     -> true
;   else lower slot index  -> true
; ---------------------------------------------------------------------------
.export before
.proc before
        cpx #CB_EMPTY
        beq no                  ; a sentinel precedes nothing, sentinel or not
        cpy #CB_EMPTY
        beq yes                 ; a valid entry precedes a sentinel
        lda cb_init, x
        cmp cb_init, y
        bcc no                  ; lower initiative: does not precede
        bne yes                 ; higher initiative: precedes
        lda cb_tie, x
        cmp cb_tie, y
        bcc no
        bne yes
        ; equal initiative and equal tie: the lower slot index precedes
        stx tmp2
        tya
        cmp tmp2
        bcc no                  ; Y < X
        bne yes                 ; Y > X
no:     clc                     ; X == Y, so not strictly before
        rts
yes:    sec
        rts
.endproc

        .segment "PLANE"

; ---------------------------------------------------------------------------
; next_actor -- advance to the next SCHEDULABLE entry and publish it.
;
; **THE CURSOR CONTRACT: SELECTION ADVANCES IT, COMPLETION NEVER DOES.** §3
; requires one or the other and not both. `cb_turn` always points at the next
; entry to CONSIDER, so on success it is left one past the published entry
; and `complete_turn` does not touch it. A cancelled command therefore cannot
; disturb the cursor, because cancelling does not re-select.
;
; THE OUT-OF-RANGE READ IS GONE. The first prototype did `iny / sty cb_turn /
; lda cb_order, y` -- reading one entry past the one it had just accepted,
; which at Y = 7 reads cb_order[8], a byte belonging to the next field.
; Nothing used the value.
;
; `anm_subject` is cleared on every publication, which is what stops a stale
; completion event migrating to the newly published actor; see
; `complete_turn`.
; ---------------------------------------------------------------------------
.export next_actor
.proc next_actor
        ldy cb_turn
loop:   cpy #CB_MAX
        bcs exhausted
        lda cb_order, y
        cmp #CB_EMPTY
        beq exhausted
        tax                     ; X = the candidate slot
        sty tmp0
        jsr schedulable         ; preserves X
        ldy tmp0
        bcs found
        iny                     ; skip an unavailable entry
        jmp loop
found:  iny
        sty cb_turn             ; one PAST the published entry
        stx act_actor
        lda #CB_EMPTY
        sta anm_subject         ; no completion is valid until presentation
        sec                     ; claims this actor
        rts
exhausted:
        sty cb_turn
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
        clc
        rts
.endproc

; ---------------------------------------------------------------------------
; complete_turn -- consume the active combatant's turn exactly once.
;
; **A STALE COMPLETION MUST NOT MIGRATE TO A SUBSEQUENTLY PUBLISHED ACTOR**,
; which §3 asks for explicitly and which the ACTED bit alone cannot provide:
; after a completion and a fresh selection, the new actor's ACTED bit is
; clear, so a duplicated event would consume its turn too.
;
; The witness is `anm_subject`, an EXISTING declared presentation field whose
; lifetime permits it -- no new allocation. The protocol is:
;
;   selection      act_actor = slot, anm_subject = $FF
;   presentation   anm_subject = act_actor, when it begins animating
;   completion     valid only while anm_subject == act_actor; clears both
;
; So a completion raised for a finished actor finds `anm_subject` cleared and
; is rejected, and one raised before presentation claimed the actor is
; rejected too.
; ---------------------------------------------------------------------------
.export complete_turn
.proc complete_turn
        lda act_actor
        cmp #CB_EMPTY
        beq none
        cmp anm_subject
        bne none                ; stale or unclaimed: reject, do not migrate
        tax
        lda cb_flags, x
        and #CB_F_ACTED
        bne none                ; already consumed: reject the repeat
        lda cb_flags, x
        ora #CB_F_ACTED
        sta cb_flags, x
        lda #CB_EMPTY
        sta act_actor
        sta anm_subject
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
