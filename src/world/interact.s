; ===========================================================================
; interact.s -- interaction dispatch. M1-D.4, assignment 012.
;
; The player stands next to an NPC, faces it, presses A, and the NPC's
; AUTHORED interaction reference is published for a future gameplay system to
; read. Nothing interprets the reference: this milestone delivers the
; resolution and the publication, and deliberately not dialogue, scripts,
; shops, quests or any kind of event interpreter.
;
; WHY THIS IS SMALL. Four things it needs already existed:
;
;   * `pad1_new`, computed in the NMI by `input_poll`, already carries
;     edge-triggered presses -- so "one deliberate press, at most one
;     dispatch" needs no debounce state and no repeat timer;
;   * `npc_field` already reads any field of an authored record given its
;     identity, so no per-slot cache is needed and none is added;
;   * `player_dir` is already assigned BEFORE any check in `player_try_step`,
;     so a player who walked into a wall or an NPC is still facing it;
;   * `ppu_mask` is a main-thread-owned shadow the NMI merely publishes, so
;     the demonstration flash needs no interrupt cooperation at all.
;
; WHERE IT RUNS, and the placement does a lot of work. `main_loop` calls this
; AFTER `player_update` and its `trans_pending` early-out, and BEFORE
; `npc_tick`. That single choice gives:
;
;   * a pending transition always wins -- the frame is abandoned before an
;     interaction is considered, so one can never dispatch across a scene
;     change;
;   * the player's logical metatile is already current, because
;     `advance_step` has run and committed it if the step completed;
;   * no step is ever cancelled and no partial step created, because nothing
;     here writes `player_step`, `player_off_*` or any `ent_*` field.
;
; See docs/architecture/INTERACTION.md for the contract and
; docs/milestones/M1D4_INVESTIGATION.md for the approved proposal.
; ===========================================================================

.include "world.inc"

.segment "WORLD2"

; ---------------------------------------------------------------------------
; interact_clear -- forget everything. Called at init, at every scene load,
; and whenever the population is replaced.
;
; THE FLASH IS CANCELLED TOO, and its bit is taken back out of `ppu_mask`
; explicitly rather than left for the countdown to tidy up: a scene load runs
; `ppu_render_on`, which rewrites `ppu_mask` wholesale, so a countdown still
; running across a load would be counting down a bit that is no longer set.
; Clobbers A.
; ---------------------------------------------------------------------------
.proc interact_clear
        lda #ACT_NONE
        sta act_result
        lda #ENT_FREE
        sta act_def
        lda #0
        sta act_id
        sta act_map
        sta act_flash
        sta act_pending             ; no request survives into another scene
        lda ppu_mask
        and #<(~ACT_FLASH_BIT)
        sta ppu_mask
        rts
.endproc


; ---------------------------------------------------------------------------
; flash_tick -- advance the demonstration feedback by one frame.
;
; MAIN THREAD ONLY, and that is the whole race-prevention argument: this is
; the only writer of `act_flash`, and the only writer of `ppu_mask` besides
; `ppu_init` / `ppu_render_off` / `ppu_render_on`. The NMI reads `ppu_mask`
; and publishes it to $2001, which is exactly what it already did -- so
; PPUMASK publication stays under the interrupt's existing ownership and the
; forced-blank rules are untouched.
;
; ONLY ONE BIT IS EVER TOUCHED, so restoration is exact. Background and
; sprite enables, the left-column bits, greyscale and the timing band's own
; red emphasis all pass through untouched.
; ---------------------------------------------------------------------------
.proc flash_tick
        lda act_flash
        beq done                    ; not flashing: nothing to do
        dec act_flash
        bne done                    ; still flashing: leave the bit set
        lda ppu_mask                ; expired: take the bit back out
        and #<(~ACT_FLASH_BIT)
        sta ppu_mask
done:
        rts
.endproc


; ---------------------------------------------------------------------------
; flash_start -- A = duration in rendered frames. Clobbers A.
; ---------------------------------------------------------------------------
.proc flash_start
        sta act_flash
        lda ppu_mask
        ora #ACT_FLASH_BIT
        sta ppu_mask
        rts
.endproc


; ---------------------------------------------------------------------------
; interact_target -- the one cardinal metatile the player is facing.
;
; -> tmp0 = X, tmp1 = Y, carry CLEAR if inside the map; carry SET if off it.
;
; `player_dir`, NOT `player_move_dir`, and that is the opposite of what the
; collision query reads. Collision needs the direction a step is TRAVELLING,
; latched for its whole duration; interaction needs the direction the player
; is FACING, which is what the player sees and intends. Reading
; `player_move_dir` here would let a player interact with something behind
; them at the end of a step.
;
; EXACTLY ONE METATILE, cardinal only. No diagonals, no same-tile
; interaction, no range, and no pixel-level targeting.
; ---------------------------------------------------------------------------
.proc interact_target
        lda player_mt_x
        sta tmp0
        lda player_mt_y
        sta tmp1

        lda player_dir
        cmp #DIR_UP
        beq t_up
        cmp #DIR_DOWN
        beq t_down
        cmp #DIR_LEFT
        beq t_left

        inc tmp0                    ; right
        jmp bounds
t_left:
        lda tmp0
        beq off_map                 ; column 0; decrementing would wrap to 255
        dec tmp0
        jmp bounds
t_down:
        inc tmp1
        jmp bounds
t_up:
        lda tmp1
        beq off_map
        dec tmp1

bounds:
        lda tmp0
        cmp map_width
        bcs off_map
        lda tmp1
        cmp map_height
        bcs off_map
        clc
        rts
off_map:
        sec
        rts
.endproc


; ---------------------------------------------------------------------------
; interact_pick -- the chosen NPC on the metatile in tmp0/tmp1.
;
; -> A = the authored identity, carry CLEAR; carry SET if no eligible NPC.
; Clobbers A, X, Y, tmp2, tmp3, ptr (through player_terrain_at's contract).
;
; THE WHOLE EIGHT-SLOT TABLE IS SCANNED, never `ent_count`. That is a
; population count; a prefix bound skips every occupied slot above a hole and
; the NPC there would be silently uninteractable.
; `break_npc_prefix_bound` is the standing control for this class of defect.
;
; ELIGIBILITY, and solidity is NOT part of it:
;   * the slot must be ACTIVE -- an inactive slot is never a target;
;   * `ent_def` must be a VALID authored identity, i.e. below the map's
;     authored count. A synthetic benchmark entity stores its SLOT INDEX in
;     `ent_def` (entity.s), which would otherwise resolve as an unrelated
;     map-authored record;
;   * the slot's LOGICAL metatile must equal the target. A mover occupies its
;     source for the whole sixteen frames of its step, so it stays
;     interactable there until the step completes -- and its RESERVED
;     DESTINATION is deliberately not interactable, because nothing is
;     standing there yet;
;   * ENT_F_SOLID is not consulted. A non-solid NPC is interactable; solidity
;     and interactability are independent properties.
;
; TIES BREAK TO THE LOWEST AUTHORED IDENTITY. Two eligible NPCs can share one
; tile, because collision only stops two SOLID entities from doing so -- a
; non-solid NPC may stand on a solid one. Authored identity is stable across
; deactivation and slot reuse, so the same press picks the same NPC on a
; later visit; a lowest-slot rule would not. Sprite composition order is
; never consulted.
; ---------------------------------------------------------------------------
.proc interact_pick
        lda #ENT_FREE
        sta tmp2                    ; best authored identity so far

        ldx #0
slot:
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next

        lda ent_def, x
        cmp #ENT_FREE
        beq next
        cmp map_npc_count
        bcs next                    ; not a valid authored identity

        ; the LOGICAL tile, not the reserved destination
        lda ent_mt_x, x
        cmp tmp0
        bne next
        lda ent_mt_y, x
        cmp tmp1
        bne next

        lda ent_def, x
        cmp tmp2
        bcs next                    ; not lower than the best so far
        sta tmp2
next:
        inx
        cpx #ENT_MAX
        bcc slot

        lda tmp2
        cmp #ENT_FREE
        beq none
        clc                         ; A = the chosen authored identity
        rts
none:
        sec
        rts
.endproc


; ===========================================================================
; interact_update -- resolve and publish one frame's interaction.
;
; Clobbers A, X, Y, tmp0-tmp3, ptr. Main thread only.
; ===========================================================================
.proc interact_update
        ; ---- the feedback countdown, before anything can restart it ----
        jsr flash_tick

        ; ---- THE ONE-FRAME PUBLICATION CONTRACT ----
        ; Everything is cleared here, every frame. So a non-zero act_result
        ; always means "an interaction event happened THIS frame", and there
        ; is no retained request or stale identity for a later frame to
        ; misread. The PENDING flag is deliberately NOT cleared here: it is
        ; the one thing that must survive from a press to its attempt.
        lda #ACT_NONE
        sta act_result
        lda #ENT_FREE
        sta act_def
        lda #0
        sta act_id
        sta act_map

        ; ===================================================================
        ; PART ONE: record a request, if A was newly pressed.
        ; ===================================================================
        lda pad1_new
        and #PAD_A
        beq no_press

        ; ---- NOT the diagnostic map-selector gesture ----
        ; B HELD + A cycles the map. A diagnostic gesture must never create
        ; a buffered request either, so this is checked before the flag is
        ; set rather than at the attempt.
        lda pad1
        and #PAD_B
        bne no_press

        ; ---- the AUTHORED population only ----
        ; A synthetic benchmark population REPLACES the authored one and its
        ; entities store a slot index in ent_def. No request is recorded at
        ; all, so nothing can be waiting when the population changes back.
        lda ent_state
        bne no_press

        ; ONE REQUEST. A flag, not a count, so several presses inside one
        ; step coalesce; and pad1_new is edge-triggered, so holding A cannot
        ; add another.
        lda #1
        sta act_pending
no_press:

        ; ===================================================================
        ; PART TWO: attempt it, if the player is standing.
        ;
        ; THIS ROUTINE RUNS INSIDE player_update, after advance_step and the
        ; trans_pending early-out and BEFORE start_step_if_idle. At that
        ; point `player_step == 0` means EITHER the player is stationary OR
        ; the step completed on this very frame -- which is why one condition
        ; serves both the immediate and the buffered case, and why no arrival
        ; flag is needed.
        ;
        ; A mid-step press therefore waits here, and is attempted on the
        ; completion frame against the metatile `advance_step` has just
        ; committed -- never against the source tile and never against a
        ; speculative destination.
        ; ===================================================================
        lda player_step
        bne done                    ; mid-step: the request waits

        lda act_pending
        beq done                    ; nothing has been asked for

        ; EXPIRES ON THE ATTEMPT, whatever the outcome. Cleared before the
        ; attempt rather than after it, so no failure path can leave it set.
        lda #0
        sta act_pending

        ; ---- the target tile, and the terrain contract ----
        jsr interact_target
        bcs done
        ; A BOUNDS CHECK ALONE WOULD NOT PREVENT INTERACTION THROUGH A WALL,
        ; so the terrain contract is applied explicitly and through the same
        ; routine the player's own movement uses.
        jsr player_can_enter
        bcs done

        ; ---- the target, then its reference. In that order ----
        jsr interact_pick
        bcs done
        sta act_def
        lda demo_map
        sta act_map

        ; ---- resolve from the AUTHORITATIVE authored record ----
        lda act_def
        ldx #NPC_OFF_INTERACT
        jsr npc_field
        sta act_id
        beq no_reference

        lda #ACT_RESOLVED
        sta act_result
        lda #ACT_FLASH_RESOLVED
        jmp flash_start             ; tail call; its rts is ours

no_reference:
        lda #ACT_NO_REF
        sta act_result
        lda #ACT_FLASH_NO_REF
        jmp flash_start
done:
        rts
.endproc
