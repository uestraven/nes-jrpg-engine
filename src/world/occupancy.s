; ===========================================================================
; occupancy.s -- is a metatile claimed by a solid entity?
;
; M1-D.3, Assignment 011. ONE shared query answers it for the player and for
; every NPC, and it needs no new per-entity state: Assignment 011's approval
; section 1 directs that source occupancy and destination reservations be
; derived from the metatile, movement-direction and step fields that already
; exist.
;
; WHY THAT WORKS, because it is the whole basis of the design. Both the player
; (advance_step, player.s) and every NPC (step_advance, entity.s) commit their
; metatile coordinate AT STEP COMPLETION, not at step start. So for the
; sixteen frames of a step a mover still reads as standing on the tile it left,
; with a pixel offset, and the tile it is heading for is
;
;       destination = metatile + delta(facing)
;
; The facing is stable across a step. ent_dir is written in exactly three
; places -- ent_set_state at spawn, npc_activate at activation, and
; behaviour's set_dir -- and behaviour runs only on ent_update_all's `idle`
; branch, which is reached only when ent_step is zero. anim_advance writes
; ent_pose and nothing else. The player's equivalent is player_move_dir, which
; player_try_step latches once when the step starts; player_dir may change
; under the player's thumb, player_move_dir may not.
;
; TERRAIN IS A SEPARATE QUESTION and stays one (approval section 1). Terrain
; is a property of the map and is answered by player_terrain_at + mt_collision;
; occupancy is a property of the frame and is answered here. They fail for
; different reasons and cost different amounts, and the callers ask them in
; that order so the cheap static test refuses first.
;
; See docs/architecture/ENTITY_COLLISION.md for the contract this implements
; and docs/milestones/M1D3_INVESTIGATION.md for the approved proposal.
; ===========================================================================

.include "world.inc"

; OCC_COUNT -- the saturating 16-bit counter increment -- is defined in
; world.inc, because player.s and entity.s count their own refusals with it
; too and a second copy is how three benchmark label tables came to disagree.

.segment "WORLD2"

; ===========================================================================
; tile_occupied -- does any solid entity claim this metatile?
;
; Entry:  tmp4 = metatile X under test
;         tmp5 = metatile Y under test
;         A    = the asking slot index, or ENT_SELF_PLAYER if the player asks
;
; Exit:   carry SET   -> claimed. The caller must refuse the move
;         carry CLEAR -> free
;
; Clobbers A, X, Y, tmp6, tmp7. PRESERVES tmp0-tmp5, so a caller's own target
; coordinates survive (approval section 1). Main thread only: it touches no
; nmi_tmp* and the NMI never calls it.
;
; THE CALLER IS EXCLUDED, which is what makes one routine serve both askers.
; An NPC must not be blocked by the tile it is standing on itself, and the
; player -- which has no slot -- passes ENT_SELF_PLAYER so the player test is
; skipped instead.
;
; WHAT CLAIMS A TILE:
;   * a solid active entity, or the player, STANDING on it; or
;   * a solid active entity, or the player, with a step in progress whose
;     destination is it -- a RESERVATION, held until the step completes.
;
; WHAT DOES NOT:
;   * an inactive slot. Never, under any condition -- Assignment 011 section 6.
;   * a non-solid entity. Symmetrically: it obstructs nothing and nothing here
;     obstructs it, because a non-solid asker never reaches this routine.
;     Solidity is read from ENT_F_SOLID and from nothing else -- never
;     inferred from appearance, behaviour class, visibility or OAM
;     composition.
;
; Notice what the two tests together give for free. Two entities trying to
; EXCHANGE places are both refused, because each still occupies its source
; until its step completes, so neither destination is free: no pass-through
; and no swap, without a special case. And two entities contending for one
; destination resolve to whoever decided first, because the winner's
; ent_step is set inside its own decision and its reservation is therefore
; already visible to the loser in the same frame.
;
; SCAN ORDER IS DESCENDING AND THAT IS NOT A CONTENTION POLICY. dex/bpl is
; cheaper than an ascending compare, and the result is a pure predicate -- the
; answer does not depend on the order the slots are examined. Contention
; priority lives in the UPDATE order, which is unchanged: player_update, then
; npc_tick, then ent_update_all iterating slots ascending.
; ===========================================================================
.proc tile_occupied
        sta tmp6                    ; who is asking; A is dead from here
        lda #0
        sta tmp7                    ; "a step in progress was examined"

        OCC_COUNT occ_queries

        lda tmp6
        cmp #ENT_SELF_PLAYER
        bne player_test             ; the player asks: skip the player test

        ; TRAMPOLINES, because the entity loop and both exits sit more than
        ; 128 bytes past the player block and a relative branch cannot reach
        ; them. ca65 reported each as a range error rather than silently
        ; assembling something wrong, which is why this is a compile-time
        ; annoyance and not a bug.
        ;
        ; Three extra cycles, and only on the player's own refusal and
        ; fall-through paths -- the eight-slot scan, which is what actually
        ; costs, branches to these labels directly.
to_entities:
        jmp entities
to_refuse_src:
        jmp refuse_src
to_refuse_dst:
        jmp refuse_dst

        ; -------------------------------------------------------------------
        ; The player, which is always solid and has no slot.
        ; -------------------------------------------------------------------
player_test:
        lda player_mt_x
        cmp tmp4
        bne player_dest
        lda player_mt_y
        cmp tmp5
        beq to_refuse_src
player_dest:
        lda player_step
        beq to_entities             ; standing still: no reservation
        inc tmp7
        lda player_move_dir         ; LATCHED for the step; player_dir is not
        cmp #DIR_UP
        beq p_up
        cmp #DIR_DOWN
        beq p_down
        cmp #DIR_LEFT
        beq p_left

        ; right
        lda player_mt_x
        clc
        adc #1
        jmp p_col
p_left:
        ; A map is at most 64 metatiles wide, and tmp4 is always inside the
        ; map -- both call sites bounds-check before asking -- so the 0 - 1
        ; underflow to 255 cannot produce a false match. Same for p_up.
        lda player_mt_x
        sec
        sbc #1
p_col:
        cmp tmp4
        bne to_entities
        lda player_mt_y
        cmp tmp5
        beq to_refuse_dst
        jmp entities

p_down:
        lda player_mt_y
        clc
        adc #1
        jmp p_row
p_up:
        lda player_mt_y
        sec
        sbc #1
p_row:
        cmp tmp5
        bne to_entities
        lda player_mt_x
        cmp tmp4
        beq to_refuse_dst

        ; -------------------------------------------------------------------
        ; Every slot in the table. THE WHOLE TABLE, not ent_count: that is a
        ; population count and a prefix bound would skip every occupied slot
        ; above a hole. See ent_update_all's header.
        ; -------------------------------------------------------------------
entities:
        ldx #(ENT_MAX - 1)
slot:
        lda ent_flags, x
        and #(ENT_F_ACTIVE | ENT_F_SOLID)
        cmp #(ENT_F_ACTIVE | ENT_F_SOLID)
        bne next                    ; inactive or non-solid: claims nothing
        cpx tmp6
        beq next                    ; the asker never blocks itself

        lda ent_mt_x, x
        cmp tmp4
        bne ent_dest
        lda ent_mt_y, x
        cmp tmp5
        beq refuse_src
ent_dest:
        lda ent_step, x
        beq next
        inc tmp7
        lda ent_dir, x
        cmp #DIR_UP
        beq e_up
        cmp #DIR_DOWN
        beq e_down
        cmp #DIR_LEFT
        beq e_left

        lda ent_mt_x, x
        clc
        adc #1
        jmp e_col
e_left:
        lda ent_mt_x, x
        sec
        sbc #1
e_col:
        cmp tmp4
        bne next
        lda ent_mt_y, x
        cmp tmp5
        beq refuse_dst
        jmp next

e_down:
        lda ent_mt_y, x
        clc
        adc #1
        jmp e_row
e_up:
        lda ent_mt_y, x
        sec
        sbc #1
e_row:
        cmp tmp5
        bne next
        lda ent_mt_x, x
        cmp tmp4
        beq refuse_dst

next:
        dex
        bpl slot

        ; ---- nothing claims it ----
        lda tmp7
        beq free
        OCC_COUNT occ_mover_seen
free:
        clc
        rts

refuse_src:
        OCC_COUNT occ_src_refuse
        jmp refuse
refuse_dst:
        OCC_COUNT occ_dst_refuse
refuse:
        lda tmp7
        beq blocked
        OCC_COUNT occ_mover_seen
blocked:
        sec
        rts
.endproc


; ===========================================================================
; player_tile_free -- may the PLAYER enter the metatile in tmp0/tmp1?
;
; Entry:  tmp0 = target metatile X, tmp1 = target metatile Y
; Exit:   carry SET -> claimed, refuse the step. CLEAR -> free
;
; Clobbers A, X, Y, tmp4-tmp7. tmp0/tmp1 survive.
;
; Called from player_try_step AFTER the terrain test, so the static map test
; refuses first and the eight-slot scan is paid only for a step that terrain
; would have allowed.
; ===========================================================================
.proc player_tile_free
        lda tmp0
        sta tmp4
        lda tmp1
        sta tmp5
        lda #ENT_SELF_PLAYER
        jmp tile_occupied           ; tail call: its carry and its rts are ours
.endproc


; ===========================================================================
; npc_tile_free -- may the entity in slot cnt1 enter the metatile in
;                  tmp0/tmp1?
;
; Entry:  tmp0 = target metatile X, tmp1 = target metatile Y
;         cnt1 = the asking slot
; Exit:   carry SET -> claimed, refuse the step. CLEAR -> free
;
; Clobbers A, X, Y, tmp4-tmp7. tmp0/tmp1 survive, and cnt1 is untouched --
; can_step's caller reloads X from it after this returns, per entity.s's
; convention that a slot index lives in cnt1 and never in X across a jsr.
; ===========================================================================
.proc npc_tile_free
        lda tmp0
        sta tmp4
        lda tmp1
        sta tmp5
        lda cnt1
        jmp tile_occupied
.endproc
