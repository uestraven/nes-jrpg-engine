; -----------------------------------------------------------------------------
; battle_fx.s -- BPI-002 work packages B and C: the action presentation effect
; player.
;
; **FEASIBILITY ONLY. ABSENT FROM THE PRODUCTION ROM.** Linked solely by
; `make fx-feasibility`, which also defines `BPI002_FEASIBILITY` so the one
; call site in `battle.s` exists; every other build assembles that to nothing
; and never links this file. Its purpose is to MEASURE what the presentation
; package costs, because bank 4 has zero authorised bytes left and §8 asks for
; one consolidated measured request rather than an estimate.
;
; -----------------------------------------------------------------------------
; WHAT IT ESTABLISHES
;
; §4 asks for a data-driven contract: the engine must select animation
; behaviour from authored presentation metadata rather than growing an
; assembly branch per ability. So the dispatch here is an INDEX, never a
; chain of compares --
;
;   bt_abil_family[ability] -> a family, 0..BT_FX_FAMILIES-1
;   bt_fx_tile[family]      -> the first effect tile
;   bt_fx_frames[family]    -> how many frames it has
;   bt_fx_cells[family]     -> how many 8x8 sprites a frame draws
;   bt_fx_layout[family]    -> the cells' offsets from the target
;
; -- all of it emitted by the asset compiler from fields the content already
; authors. Adding an ability adds a table row; adding a FAMILY adds a row and
; nothing else. That is the whole point: F6-UI-001 showed what a filtered walk
; costs against an index in a bank at its ceiling, and this is the same
; lesson applied before the branches exist.
;
; -----------------------------------------------------------------------------
; WHY SPRITES, AND WHY THAT COSTS NO CHR WINDOW
;
; Work package A measured it: enemies are BACKGROUND tiles and the party uses
; 24 of the 64 hardware sprites with at most 2 on any scanline, so 40 sprites
; and 6 of the 8 per-scanline slots are free. An effect drawn as sprites
; therefore composes over a creature of ANY size, cannot disturb a
; neighbour's tiles, and needs no room in the 2 KiB background window a scene
; already fills. Architecture C, which the assessment adopts for exactly this.
;
; **AND IT NEEDS NO NEW RAM.** The frame is derived from `bt_timer`, the
; countdown the approved attack animation already runs on, so there is no
; second clock to drift and nothing to allocate: the effect cannot outlive
; the playback it belongs to.
;
; -----------------------------------------------------------------------------
; WHAT IT DELIBERATELY DOES NOT DO
;
; No mechanic is touched: this reads `act_ability`, `act_kind`, `act_target`
; and `bt_timer` and writes OAM. Damage, RNG, costs, initiative, status
; probabilities and Resonance are not reachable from here, which is §4's
; separation of resolution from presentation timing stated as a property of
; the module rather than as a promise.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_battle.inc"

        .export bt_fx_tick
        .import ms_draw_8x8, bt_mark_pos_any
        .import bt_abil_family, bt_fx_tile, bt_fx_frames, bt_fx_cells
        .import bt_fx_layout

        .segment "BANK04"

; ---------------------------------------------------------------------------
; bt_fx_tick -- draw this action's effect for the current playback frame.
;
; Called from `bt_update`'s sprite pass, after the party and before the marks,
; so an effect sits over the creature and under nothing that matters.
;
; Clobbers A, X, Y and tmp0-tmp4.
; ---------------------------------------------------------------------------
.proc bt_fx_tick
        ; ---- only during playback, and only for a real target ----
        lda bt_phase
        cmp #BT_PHASE_ANIM
        beq playing
        rts
playing:
        ldx act_target
        cpx #CB_MAX
        bcc have_target
        rts
have_target:
        ; ---- the family, by index ----
        ldy act_ability
        cpy #BT_ABIL_COUNT
        bcc from_ability
        ; No ability: the basic attack family. ATTACK and DEFEND reach here,
        ; and a family of 0 is what the table's first row describes.
        ldy #0
        beq have_family                 ; always
from_ability:
        lda bt_abil_family, y
        tay
have_family:
        cpy #BT_FX_FAMILIES
        bcc known
        rts                             ; an unauthored family draws nothing
known:
        sty tmp4                        ; the family, across the frame maths

        ; ---- the frame, derived from the playback countdown ----
        ; `bt_timer` falls from BT_ANIM_FRAMES to 0, so the effect's frame is
        ; the elapsed fraction scaled by the family's frame count. The shift
        ; is by three because BT_ANIM_FRAMES is 48 and the longest effect is
        ; six frames: 48 >> 3 is 6, so no multiply and no division.
        lda #BT_ANIM_FRAMES
        sec
        sbc bt_timer
        lsr a
        lsr a
        lsr a
        cmp bt_fx_frames, y
        bcc in_range
        rts                             ; the effect has finished
in_range:
        sta tmp3                        ; the frame index

        ; ---- where the target is ----
        txa
        jsr bt_mark_pos_any             ; -> tmp0/tmp1, the combatant's anchor
        ldy tmp4

        ; ---- the frame's first tile ----
        ; tile = base + frame * cells, so a family's frames are consecutive
        ; runs in the sheet and the compiler packs them that way.
        lda bt_fx_cells, y
        sta tmp2
        lda #0
        ldx tmp3
        beq no_advance
advance:
        clc
        adc tmp2
        dex
        bne advance
no_advance:
        clc
        adc bt_fx_tile, y
        sta tmp2                        ; the frame's first tile

        ; ---- draw its cells ----
        lda bt_fx_cells, y
        sta cnt1
        lda #0
        sta cnt0
cell:
        ; The layout is two bytes a cell, families laid out consecutively, so
        ; the offset is `family * BT_FX_CELLS_MAX * 2 + cell * 2` -- which the
        ; compiler guarantees by emitting fixed-width rows.
        lda tmp4
        asl a
        asl a
        asl a                           ; family * 8, for 4 cells of 2 bytes
        clc
        adc cnt0
        adc cnt0
        tay
        lda tmp0
        clc
        adc bt_fx_layout, y
        pha
        iny
        lda tmp1
        clc
        adc bt_fx_layout, y
        sta tmp1
        pla
        sta tmp0
        lda tmp2
        clc
        adc cnt0
        sta tmp2                        ; this cell's tile
        lda #BT_FX_PALETTE
        sta tmp3
        jsr ms_draw_8x8
        inc cnt0
        lda cnt0
        cmp cnt1
        bne cell
        rts
.endproc
