; -----------------------------------------------------------------------------
; battle_fx.s -- BPI-002 work packages B, C and D: the action presentation
; effect player.
;
; PRODUCTION. Linked by `WORLD_OWN`; `make fx-feasibility` is RETIRED, because
; it would link this module twice.
;
; -----------------------------------------------------------------------------
; WHAT IT ESTABLISHES
;
; §4 asks for a data-driven contract: the engine must select animation
; behaviour from authored presentation metadata rather than growing an
; assembly branch per ability. So the dispatch here is an INDEX, never a chain
; of compares --
;
;   bt_abil_family[ability] -> a family, 0..BT_FX_FAMILIES-1
;   bt_fx_tile[family]      -> the family's SHAPE, as its first frame's tile
;   bt_fx_frames[family]    -> how many frames it has
;   bt_fx_cells[family]     -> how many 8x8 sprites a frame draws
;   bt_fx_layout[family]    -> the cells' offsets from the target
;   bt_fx_elem_pal[element] -> the sprite palette the element is drawn in
;   bt_fx_flip[cell]        -> the OAM flip bits for that cell
;
; -- all of it emitted by the asset compiler from fields the content already
; authors. Adding an ability adds a table row; adding a FAMILY adds a row and
; nothing else. That is the whole point: F6-UI-001 showed what a filtered walk
; costs against an index in a bank at its ceiling, and this is the same lesson
; applied before the branches exist.
;
; -----------------------------------------------------------------------------
; ALL THE CELLS OF A FRAME SHARE ONE TILE, AND THAT IS NOT A SAVING
;
; **IT IS WHAT MAKES AN OUT-OF-RANGE TILE UNREPRESENTABLE.** The feasibility
; prototype gave each cell its own tile, so the stride was `frame * cells` --
; and a family that draws more cells than its shape's artwork provides reads
; straight past the end of that shape into the next one. BT_FX_SKILL draws
; three cells from a two-cell shape and would have done exactly that, silently,
; rendering a perfectly plausible wrong frame.
;
; With the tile shared, the stride is `frame` alone: the only index is bounded
; by `bt_fx_frames`, which is checked. Three shapes of four frames is TWELVE
; tiles of the nineteen the sprite pattern table has spare, and the runtime
; loses a multiply.
;
; What distinguishes the cells instead is the LAYOUT and the FLIP, both table
; data: cell 0 unflipped, 1 horizontal, 2 vertical, 3 both, so four copies of
; one quadrant tile meet at a corner and form a complete radial burst.
;
; -----------------------------------------------------------------------------
; WHY SPRITES, AND WHY THAT COSTS NO CHR WINDOW
;
; Work package A measured it: enemies are BACKGROUND tiles and the party uses
; 24 of the 64 hardware sprites with at most 2 on any scanline, so 40 sprites
; and 6 of the 8 per-scanline slots are free. An effect drawn as sprites
; therefore composes over a creature of ANY size, cannot disturb a neighbour's
; tiles, and needs no room in the 2 KiB background window a scene already
; fills. Architecture C, which the assessment adopts for exactly this.
;
; **AND IT NEEDS NO NEW RAM.** The frame is derived from `bt_timer`, the
; countdown the approved attack animation already runs on, so there is no
; second clock to drift and nothing to allocate: the effect cannot outlive the
; playback it belongs to.
;
; -----------------------------------------------------------------------------
; THE RESONANCE REACTION REPLACES THE ABILITY'S OWN EFFECT
;
; Work package D asks for a reaction effect. It is the SPARK shape -- a chevron
; that CONVERGES on the mark rather than radiating from it -- and it is
; selected in place of the ability's family rather than in addition to it, for
; two reasons: a second simultaneous effect would put eight effect sprites on
; the field where four are budgeted, and a reaction that merely added sparkle
; to the ordinary burst would not read as a different event.
;
; **THE TRIGGER IS `act_react_src`, NOT `AF_REACTION`** -- the same distinction
; 026-F-R1 established for the outcome message. `AF_REACTION` is in
; `AF_PER_ENTRY`, so the top of every entry clears it and a multi-entry action
; whose first entry reacted would show nothing from the second entry onward;
; FLURRY is three hits, which is exactly that case. `act_react_src` is
; action-scoped and is cleared at retirement.
;
; And its COLOUR is the element of the mark it consumed, read from
; `act_mark_roll` -- which `reso_claim` records before clearing the mark, for
; VP14. So a fire reaction is red and an ice reaction is blue, at no new state.
;
; -----------------------------------------------------------------------------
; WHAT IT DELIBERATELY DOES NOT DO
;
; No mechanic is touched: this reads `act_ability`, `act_target`,
; `act_react_src`, `act_mark_roll` and `bt_timer` and writes OAM. Damage, RNG,
; costs, initiative, status probabilities and Resonance are not reachable from
; here, which is §4's separation of resolution from presentation timing stated
; as a property of the module rather than as a promise.
; -----------------------------------------------------------------------------

.include "world.inc"
.include "world_battle.inc"

        ; `bt_fx_tick` is declared `.global` in world.inc, beside
        ; `ms_draw_8x8`, so the one call site needs no import of its own.
        .import bt_mark_pos_any
        .import bt_abil_family, bt_abil_elem
        .import bt_fx_tile, bt_fx_frames, bt_fx_cells, bt_fx_layout
        .import bt_fx_elem_pal, bt_fx_flip, bt_fx_off

        .segment "BANK04"

; ---------------------------------------------------------------------------
; bt_fx_tick -- draw this action's effect for the current playback frame.
;
; Called from `bt_update`'s sprite pass, after the party and before the marks,
; so an effect sits over the creature and under nothing that matters.
;
; **SCRATCH: tmp0-tmp7, cnt0, cnt1, A, X, Y.** The split is forced rather than
; chosen. `bt_mark_pos_any` clobbers tmp0-tmp4 and `ms_draw_8x8` reads
; tmp0-tmp3, so anything that must survive both lives above them:
;
;   cnt0/cnt1 -- the target's anchor, which `bt_mark_pos_any` preserves
;   tmp4      -- where the family's cells start in the packed layout
;   tmp2      -- the frame's tile, shared by every cell
;   tmp5      -- the frame's tile, shared by every cell
;   tmp6      -- the element's palette
;   tmp7      -- the cell count
;
; and Y is the cell index, which `ms_draw_8x8` does not touch. Nothing in the
; battle's sprite pass holds a value in tmp5-tmp7 across this call;
; `bt_draw_marks`, which follows it, establishes cnt0 itself.
; ---------------------------------------------------------------------------
.proc bt_fx_tick
        ; ---- only during playback, and only for a real target ----
        ; **TWO SHARED EXITS, AND THE SPLIT IS THE BRANCH LIMIT.** The two
        ; entry guards and the finished test all return, and a local `rts` at
        ; each is a byte apiece in a bank at its ratified ceiling -- but the
        ; cell loop's `rts` is 136 bytes away and ca65 said so
        ; ("Range error (136 not in [-128..127])"). So the guards share one
        ; `rts` here and the finished test shares the loop's.
        lda bt_phase
        cmp #BT_PHASE_ANIM
        bne near_out
        lda act_target
        cmp #CB_MAX
        bcc playing
near_out:
        rts
playing:
        ; ---- WHERE THE TARGET IS, FIRST ----
        ; **THE ANCHOR IS TAKEN BEFORE ANYTHING ELSE SO THE TILE CAN LIVE IN
        ; `tmp2` DIRECTLY.** `bt_mark_pos_any` clobbers tmp0-tmp4, so a tile
        ; computed before it has to be parked above tmp4 and copied into tmp2
        ; for `ms_draw_8x8` -- four bytes of a bank at its ceiling, for
        ; nothing. Reordering costs a wasted position call on the frames after
        ; a short effect has finished, which is cycles rather than bytes.
        jsr bt_mark_pos_any             ; A is already act_target
        lda tmp0
        sta cnt0
        lda tmp1
        sta cnt1

        ; ---- the family, and the element it is drawn in ----
        ; NAMED labels, one per arm: an anonymous `:+` is file-scoped, and a
        ; dispatch with one more forward branch than labels assembles cleanly
        ; and jumps into the next proc. The scheduler prototype paid for that.
        ;
        ; **THERE IS NO RANGE GUARD ON THE FAMILY AND THAT IS DELIBERATE.**
        ; All three sources are bounded at their own source: `BT_FX_REACTION`
        ; and 0 are assembly-time constants, and `bt_abil_family` is a
        ; compiler-emitted table whose every entry comes from `BT_FX_TABLE`,
        ; behind the `act_ability` bound below. A fourth guard over generated
        ; data would be six bytes of bank 4 to re-check the asset compiler;
        ; `HostBattleEffects` asserts the table's range instead, where it can
        ; fail at build time rather than draw nothing at run time.
        ;
        ; **"IS THIS AN ABILITY" ASKS TWO QUESTIONS AND I FIRST ASKED ONE.**
        ; `act_ability` is zeroed at battle initialization and cleared to ZERO
        ; at retirement -- a value that is IN RANGE -- so an ATTACK that
        ; consults the index alone reads ability 0. `abil_current`'s own header
        ; says this in as many words ("would read ability 0 -- FLAME -- and pay
        ; 4 MP for a sword swing") and I reproduced it anyway: measured, every
        ; ordinary ATTACK drew FLAME's bloom in fire red, 47 frames of it, on
        ; a build where every table was correct.
        ;
        ; `abil_current` is in bank 5 and invariant 11 forbids the call, so the
        ; pair is read again here -- the `status_confused_p` / `cb_sync_actor`
        ; case, and both sites compare the SAME generated constants.
        ldy #0                          ; the basic attack family
        ldx #0                          ; and no element
        lda act_react_src
        ; `bpl` rather than `cmp #CB_MAX`: the byte is a combatant slot 0-7 or
        ; `CB_EMPTY`, which is $FF, so the sign bit IS the sentinel. Two bytes.
        bpl reaction
        lda act_kind
        cmp #BT_CMD_MAGIC
        beq by_index
        cmp #BT_CMD_SKILL
        bne have_family                 ; neither: X and Y are already 0
by_index:
        lda act_ability
        cmp #BT_ABIL_COUNT
        bcs have_family                 ; out of range: likewise
        tax
        ldy bt_abil_family, x
        lda bt_abil_elem, x
        tax
        jmp have_family
reaction:
        ldy #BT_FX_REACTION
        ldx act_mark_roll               ; the consumed mark's own element
have_family:
        ; X = the element, Y = the family.
        lda bt_fx_elem_pal, x
        sta tmp6                        ; BPI05: the element IS the colour

        ; ---- the frame, derived from the playback countdown ----
        ; `bt_timer` falls from BT_ANIM_FRAMES to 0, so the effect's frame is
        ; the elapsed count scaled down. The shift is by FOUR because
        ; BT_ANIM_FRAMES is 48 and a shape has three frames: 47 >> 4 is 2, so
        ; the three steps are sixteen frames each and the effect spans the
        ; whole action. No multiply and no division.
        lda #BT_ANIM_FRAMES
        sec
        sbc bt_timer
        lsr a
        lsr a
        lsr a
        lsr a
        cmp bt_fx_frames, y
        bcs out                         ; the effect has finished
        clc
        adc bt_fx_tile, y
        sta tmp2                        ; THE frame's tile, shared by the cells
        lda bt_fx_cells, y
        sta tmp7
        lda bt_fx_off, y                ; where this family's cells start
        sta tmp4

        ; ---- draw its cells ----
        ; **THE ANCHOR IS RE-READ EVERY CELL.** The feasibility prototype added
        ; each cell's offset to tmp0/tmp1 and stored the result back, so the
        ; second cell was placed relative to the first and the effect walked
        ; off the creature. cnt0/cnt1 are the anchor and are never written in
        ; the loop.
        ;
        ; `tmp2` is NOT rewritten either: `ms_draw_8x8` reads tmp0-tmp3 and
        ; writes only the OAM buffer, so the tile is set once.
        ldy #0
cell:
        tya
        asl a
        clc
        adc tmp4
        tax                             ; this cell's (dx, dy) pair
        lda cnt0
        clc
        adc bt_fx_layout, x
        sta tmp0
        lda cnt1
        clc
        adc bt_fx_layout + 1, x
        sta tmp1
        lda bt_fx_flip, y               ; cell 0 none, 1 H, 2 V, 3 both
        ora tmp6
        sta tmp3
        jsr ms_draw_8x8
        iny
        cpy tmp7
        bne cell
out:
        rts
.endproc
