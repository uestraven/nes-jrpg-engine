; -----------------------------------------------------------------------------
; entity.s -- the fixed-capacity entity table and its M1-D.0 benchmark.
;
; WHAT THIS IS FOR. Assignment 008 section 6 says that M1-C's average frame
; utilisation is not sufficient to establish safe future workloads, and asks
; that the actual remaining capacity be measured before an entity architecture
; is committed to. This file is the measurement subject: a minimal, honest
; implementation of the table section 7 proposes, so that per-entity cost can
; be measured rather than estimated.
;
; IT IS NOT A PRODUCTION NPC SYSTEM, and three things it lacks are deliberate:
;
;   * Behaviour is synthetic -- stand, animate, pace. Section 8 says simple
;     synthetic behaviour is sufficient and forbids production dialogue, story
;     events, pathfinding and finished artwork.
;   * The NPC definitions are a static table in this bank, NOT a section of the
;     compiled map. Adding an NPC table to the map format is M1-D.1's work and
;     section 15 sets a review gate before it. A benchmark that changed the map
;     format would commit the project to a format before the architecture it
;     serves had been approved.
;   * The benchmark NPCs use the PLAYER's frame table, so they look like the
;     player. Section 8 forbids finished NPC artwork, and for a cost
;     measurement what a sprite depicts is irrelevant -- four OAM entries cost
;     the same whatever is in them.
;
; THE FOUR POPULATIONS, which section 7 insists are not the same number:
;
;   DEFINED   NPCs the definition table lists for the current benchmark state.
;             In ROM. Never counted into RAM.
;   ACTIVE    slots occupied in the entity table: ent_count. These are
;             simulated every frame whether or not they can be seen.
;   VISIBLE   active and inside the viewport plus a 16-pixel margin:
;             ent_visible. Recomputed every frame.
;   RENDERED  visible and granted OAM slots: ent_drawn. Lower than VISIBLE when
;             OAM runs out, and the difference is counted in ent_refused rather
;             than hidden.
;
; WHY ACTIVE IS SIMULATED WHEN INVISIBLE. An NPC that stops moving when it
; cannot be seen arrives in the wrong place when the player turns round, which
; is a visible defect rather than an optimisation. The cost of that choice is
; measured: ent_update_all's cost scales with ACTIVE, and ent_draw_all's with
; VISIBLE.
;
; ORDER IS PRIORITY, and that is the hardware's rule, not a policy invented
; here. OAM slot 0 has the highest priority and is the last sprite the PPU
; drops when more than eight land on a scanline, so the player is composed
; first (demo.s calls player_draw before ent_draw_all) and keeps slots 0-3.
; Entities take what is left in table order. Section 9 asks for a bounded
; deterministic ordering or rotation policy to be evaluated; see
; ent_draw_all's header for what this file does and M1D0_REPORT.md for the
; recommendation.
; -----------------------------------------------------------------------------

.include "world.inc"

; Benchmark layouts. Two arrangements, because section 9 asks about crowded
; scanlines specifically and a population spread over the screen never produces
; one. Both are expressed as metatile offsets from the map's spawn, so they
; work on whatever map the selector is on.
;
; DISTRIBUTED spreads twelve NPCs over the viewport and beyond it: some share
; no scanline with any other, some are off screen entirely, and the pacing ones
; cross the viewport edge as the camera moves. CONCENTRATED puts every NPC on
; the same metatile row, which is the worst case for the eight-sprite limit:
; twelve 16x16 metasprites on one row is 24 sprites on each of 16 scanlines.
ENT_LAYOUT_DISTRIBUTED = 0
ENT_LAYOUT_CONCENTRATED = 1
; SPARSE: three NPCs near the spawn and five far outside the viewport. The
; eight-active/three-rendered configuration Assignment 008-B section 15
; authorises as a RESOURCE MEASUREMENT FIXTURE -- it exists so that workload
; can be measured instead of calculated, and it implements no production
; activation or visibility management. The five distant NPCs are simulated
; every frame exactly like the near three; nothing deactivates them.
ENT_LAYOUT_SPARSE = 2
; SPARSE_MOVE: the same eight-active / three-rendered shape as SPARSE, but with
; entities that actually walk. 008-C.1 exists because nothing in the benchmark
; ever moved, so the stationary fixture is kept for historical comparison and
; this is the representative one.
ENT_LAYOUT_SPARSE_MOVE = 3

.segment "WORLD"

; -----------------------------------------------------------------------------
; ent_init -- empty the table.
;
; Called from load_scene, because an entity's position is a position on THIS
; map and a slot that survived a map change would place an NPC from the village
; in the middle of the overworld.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc ent_init
        ldx #(ENT_MAX - 1)
        lda #ENT_FREE
:       sta ent_def, x
        dex
        bpl :-

        ; A FREE SLOT'S CACHED BEHAVIOUR IS ENT_BEH_STILL, WHICH IS 0.
        ; That is not a convenience: the def_byte_beh this cache replaced
        ; returned ENT_BEH_STILL for a slot whose ent_def was ENT_FREE, so
        ; clearing here is exactly equivalent. ent_update_all never reaches an
        ; inactive slot, so the value is unreachable in practice -- it is
        ; written so that equivalence does not depend on that staying true,
        ; and a test pins ENT_BEH_STILL = 0 so renumbering it cannot quietly
        ; change what a free slot means.
        lda #0
        ldx #(ENT_MAX - 1)
:       sta ent_flags, x
        sta ent_beh, x
        dex
        bpl :-

        sta ent_count
        sta ent_visible
        sta ent_drawn
        rts
.endproc

; -----------------------------------------------------------------------------
; ent_set_state -- populate the table for benchmark state ent_state.
;
; Reads the definition table in this bank and spawns the first N records of the
; selected layout. The map's spawn metatile is the origin, so a layout offset
; of (+3, -2) means three metatiles east and two north of where the player
; started.
;
; A definition whose position falls outside the map is spawned anyway and
; clamped to the map's edge, exactly as player_init places the player on an
; unenterable metatile rather than searching for a better one: a visible,
; diagnosable outcome beats a silent relocation.
;
; Clobbers A, X, Y, tmp0, tmp1, tmp2, tmp4, tmp5, tmp6, cnt0, ptr.
; -----------------------------------------------------------------------------
.proc ent_set_state
        jsr ent_init

        ; ---- how many, and from which layout ----
        ldx ent_state
        cpx #ENT_BENCH_STATES
        bcc state_ok
        ldx #0
        stx ent_state
state_ok:
        lda ent_bench_counts, x
        ; ---- CAP AT THE PRODUCTION TABLE ----
        ; States 5 and 7 declare twelve, which was the table size before
        ; M1-D.2 reduced it to eight so production NPC state could fit the RAM
        ; reservation. The twelve ROM-resident records are retained -- they
        ; cost no RAM -- and the cap is EXPLICIT here rather than emergent
        ; from a loop bound, because silently spawning a different number than
        ; the table declares is how a benchmark stops measuring what its name
        ; says. Approval §1 approves the cap; the historical twelve-active
        ; figures stand as M1-D.0 evidence and are not re-measured.
        cmp #ENT_MAX
        bcc count_ok
        lda #ENT_MAX
count_ok:
        sta cnt0                    ; NPCs to spawn
        ; RE-TEST THE COUNT EXPLICITLY. `sta` does not touch the flags, so
        ; before the cap above was inserted this `bne` read the Z the
        ; `lda ent_bench_counts, x` had set -- exactly what was wanted. The
        ; inserted `cmp #ENT_MAX` then became the last flag-setting
        ; instruction, so at state 0 the test compared 0 against 8, found
        ; them unequal and SPAWNED THE BENCHMARK POPULATION over the
        ; production NPCs. It cost an afternoon to find and the symptom was
        ; one slot holding a spawn-relative benchmark position.
        lda cnt0
        bne have_count
        jmp done                    ; state 0 is the control: player only
have_count:

        lda ent_bench_layout, x
        ; tmp0/tmp1 = the base address of the layout's definition records
        cmp #ENT_LAYOUT_CONCENTRATED
        beq concentrated
        cmp #ENT_LAYOUT_SPARSE
        beq sparse
        cmp #ENT_LAYOUT_SPARSE_MOVE
        beq sparse_move
        lda #<ent_def_table
        sta tmp0
        lda #>ent_def_table
        sta tmp1
        jmp have_base
sparse_move:
        lda #<ent_def_sparse_move
        sta tmp0
        lda #>ent_def_sparse_move
        sta tmp1
        jmp have_base
concentrated:
        lda #<ent_def_crowd
        sta tmp0
        lda #>ent_def_crowd
        sta tmp1
        jmp have_base
sparse:
        lda #<ent_def_sparse
        sta tmp0
        lda #>ent_def_sparse
        sta tmp1
have_base:

        ldx #0                      ; slot index
spawn_loop:
        ; ---- ptr = base + slot * ENT_DEF_BYTES ----
        ; Six bytes per record, so slot * 6 = slot * 4 + slot * 2, which is
        ; three shifts and an add and no multiply routine.
        txa
        asl a                       ; *2
        sta tmp2
        asl a                       ; *4
        clc
        adc tmp2                    ; *6
        clc
        adc tmp0
        sta ptr
        lda tmp1
        adc #0
        sta ptr + 1

        ; ---- position: the map's spawn plus the record's signed offset ----
        ; The addition is INSIDE clamp_x / clamp_y now, because adding here
        ; and clamping afterwards is what lost the sign: an underflowed byte
        ; is indistinguishable from a large positive one once the carry is
        ; discarded. The offset is handed over in Y.
        ; X is the SLOT INDEX throughout this loop -- not cnt1, which belongs
        ; to ent_update_all and ent_draw_all and is stale here. clamp_x and
        ; clamp_y preserve X, so it needs no reload; a first version reloaded
        ; `ldx cnt1` and wrote every entity's position to one garbage slot,
        ; leaving all eight at (0,0).
        ldy #ENT_DEF_MT_X
        lda (ptr), y
        tay
        jsr clamp_x
        sta ent_mt_x, x

        ldy #ENT_DEF_MT_Y
        lda (ptr), y
        tay
        jsr clamp_y
        sta ent_mt_y, x

        ; ---- the rest of the record ----
        ldy #ENT_DEF_FLAGS
        lda (ptr), y
        ora #ENT_F_ACTIVE
        sta ent_flags, x

        ; ---- the cached behaviour classification ----
        ; THE ONLY PLACE ent_beh IS EVER WRITTEN WITH A REAL VALUE, and the
        ; record is already open through ptr with X already the slot index.
        ; The ROM definition stays authoritative; this is a copy of one field
        ; of it, made once per spawn. 12 cycles per entity: ldy 2, lda (ptr),y
        ; 5, sta abs,x 5 -- a store always pays the indexed penalty.
        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x

        txa                         ; ent_def is the record index, which for
        sta ent_def, x              ; the benchmark is the slot index

        lda #0
        sta ent_off_x, x
        sta ent_off_y, x
        sta ent_step, x
        sta ent_pose, x
        lda #DIR_DOWN
        sta ent_dir, x
        lda #WALK_FRAMES
        sta ent_walk, x
        ; A different timer per entity, so the pacing NPCs do not all turn
        ; round on the same frame. An identical phase would make the worst
        ; frame rarer and the benchmark kinder than reality.
        txa
        asl a
        asl a
        asl a
        clc
        adc #8
        sta ent_timer, x

        inx
        cpx cnt0
        bcc spawn_loop

        stx ent_count
done:
        rts

; A metatile coordinate must stay inside the map or the terrain lookup would
; read another row's data.
;
; THE CLAMP IS SIGNED, and the previous version was not. A spawn offset that
; placed an entity west or north of the map underflowed to $D8-$FF, compared
; as a large POSITIVE number against the map dimension, and clamped to the
; FAR edge instead of to zero. SEVEN placements across four of the ten
; benchmark populations stood at the eastern map edge instead of west of the
; spawn -- three of them in the eight-active moving layout -- every one at
; map_width - 1, where an eastward step is refused by the bounds test.
; Enumerated by EmulatedSpawnClamp, which also checks all 256 offset bytes
; against an independent oracle.
;
; Entry: Y = the signed offset from the ROM definition.
;        tmp5 = the map's spawn coordinate, tmp6 = the map dimension.
; Exit:  A = a coordinate in 0 .. dimension-1.
;
; SCRATCH: tmp4, tmp5, tmp6 -- NOT tmp0-tmp2. tmp0 and tmp1 hold the layout's
; base address and tmp2 the record-offset working value, and all three are live
; across the whole spawn loop. A first version of this routine used tmp1 and
; tmp2 and corrupted the base address for every slot after the first.
;
; The sum is computed 16-bit with the offset sign-extended, so all four cases
; Assignment 008-C.1 section 3 lists are distinguishable: negative, valid,
; at or beyond the dimension, and past eight bits.
clamp_signed:
        tya                         ; A = the signed offset
        ldy #0
        cmp #$80
        bcc :+
        ldy #$FF                    ; sign-extend a negative offset
:       clc
        adc tmp5                    ; + the map's spawn coordinate
        sta tmp4
        tya
        adc #0                      ; high byte = sign extension + carry
        bmi below                   ; negative result
        bne above                   ; past eight bits
        lda tmp4
        cmp tmp6
        bcs above                   ; at or beyond the dimension
        rts                         ; valid
below:
        lda #0
        rts
above:
        lda tmp6
        sec
        sbc #1
        rts

clamp_x:
        lda map_init_mt_x
        sta tmp5
        lda map_width
        sta tmp6
        jmp clamp_signed
clamp_y:
        lda map_init_mt_y
        sta tmp5
        lda map_height
        sta tmp6
        jmp clamp_signed
.endproc

; -----------------------------------------------------------------------------
; ent_update_all -- one frame of behaviour for every ACTIVE entity.
;
; Cost scales with ent_count and with nothing else: an invisible entity costs
; the same as a visible one, which is the price of the decision recorded in the
; file header. Measured per entity in M1D0_REPORT.md.
;
; Clobbers A, X, Y, tmp0, tmp1, cnt1.
; -----------------------------------------------------------------------------
.proc ent_update_all
        ; ITERATES THE WHOLE TABLE, NOT ent_count.
        ;
        ; This loop used to run while cnt1 < ent_count, which was correct only
        ; because spawning filled slots 0..n-1 contiguously and nothing ever
        ; deactivated -- so ent_count was an occupied-prefix extent that
        ; happened to equal the population. M1-D.2's activation policy frees
        ; slots, so the two meanings diverge: deactivate slot 0 of eight and a
        ; population-count bound would scan 0..6, leaving the NPC in slot 7
        ; never updated and never drawn -- it would freeze, then vanish.
        ;
        ; `ent_count` IS NOW A POPULATION COUNT and nothing iterates on it.
        ; The bound is the table, and unoccupied slots are skipped by the
        ; ENT_F_ACTIVE test this loop already performed: no new branch, no
        ; compaction, no high-water mark. Compaction was rejected because
        ; moving an NPC between slots would change its runtime slot, churn OAM
        ; assignment and complicate every duplicate-instance and stale-sprite
        ; argument, for no benefit at a table of eight.
        lda #0
        sta cnt1                    ; slot index; X is needed for indexing

slot_loop:
        ldx cnt1
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next

        ; ---- advance a step in progress ----
        lda ent_step, x
        beq idle
        jsr step_advance
        jmp animate

idle:
        ; ---- decide whether to start one ----
        jsr behaviour

animate:
        ldx cnt1
        jsr anim_advance

next:
        inc cnt1
        lda cnt1
        cmp #ENT_MAX                ; the table, not the population
        bcc slot_loop
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; step_advance -- move entity X one pixel along its step, and finish it.
;
; The same state machine the player uses, and deliberately so: a second
; movement rule would produce NPCs that slide between metatiles differently
; from the player, and the collision grid assumes everything occupies one
; metatile at a time.
; -----------------------------------------------------------------------------
.proc step_advance
        lda ent_dir, x
        cmp #DIR_UP
        beq up
        cmp #DIR_DOWN
        beq down
        cmp #DIR_LEFT
        beq left

        lda ent_off_x, x
        clc
        adc #MOVE_PX_PER_FRAME
        sta ent_off_x, x
        jmp tick
left:
        lda ent_off_x, x
        sec
        sbc #MOVE_PX_PER_FRAME
        sta ent_off_x, x
        jmp tick
down:
        lda ent_off_y, x
        clc
        adc #MOVE_PX_PER_FRAME
        sta ent_off_y, x
        jmp tick
up:
        lda ent_off_y, x
        sec
        sbc #MOVE_PX_PER_FRAME
        sta ent_off_y, x

tick:
        dec ent_step, x
        bne done

        ; The step completed. Offset returns to zero and the metatile
        ; coordinate moves by one, in that order, so the derived screen
        ; position is continuous across the boundary.
        lda #0
        sta ent_off_x, x
        sta ent_off_y, x

        lda ent_dir, x
        cmp #DIR_UP
        beq fin_up
        cmp #DIR_DOWN
        beq fin_down
        cmp #DIR_LEFT
        beq fin_left
        inc ent_mt_x, x
        rts
fin_left:
        dec ent_mt_x, x
        rts
fin_down:
        inc ent_mt_y, x
        rts
fin_up:
        dec ent_mt_y, x
        rts
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; behaviour -- synthetic behaviour for idle entity X.
;
; ENT_BEH_STILL   nothing at all
; ENT_BEH_ANIM    nothing here; anim_advance animates a standing entity
; ENT_BEH_PACE    counts down, then reverses and starts a step
;
; THE TERRAIN IS CHECKED, by the same collision rule the player obeys. An NPC
; that walked into water would be a defect the benchmark would otherwise not
; notice, and the lookup is part of the per-entity cost section 6 asks for.
; -----------------------------------------------------------------------------
.proc behaviour
        ; X IS THE SLOT INDEX ON ENTRY. ent_update_all sets it with ldx cnt1
        ; and nothing between that and the jsr writes X -- the instructions
        ; are lda abs,x, and #, beq, lda abs,x, beq. Documented because this
        ; routine now DEPENDS on it: it used to call def_byte_beh, which
        ; reloaded cnt1 itself.
        lda ent_beh, x              ; was: jsr def_byte_beh, 86 cycles
        cmp #ENT_BEH_PACE
        beq pace_h
        cmp #ENT_BEH_PACE_V
        beq pace_v
        jmp done

pace_v:
        ; No ldx cnt1 here any more: lda/cmp/beq do not write X, so X is
        ; still the slot. The reload existed only because def_byte_beh
        ; destroyed X.
        dec ent_timer, x
        beq :+
        jmp done
        ; Reverse vertically. DOWN is 0 and UP is 1, so flipping bit 0
        ; reverses a vertical facing; anything horizontal starts at UP.
:       lda ent_dir, x
        cmp #DIR_LEFT
        bcs face_up                 ; was horizontal: start vertical
        eor #$01
        jmp set_dir
face_up:
        lda #DIR_UP
        jmp set_dir

pace_h:
        dec ent_timer, x            ; X is still the slot; see pace_v
        beq :+
        jmp done
        ; Reverse horizontally. LEFT is 2 and RIGHT is 3, so flipping bit 0
        ; reverses a horizontal facing.
:       lda ent_dir, x
        cmp #DIR_LEFT
        bcc face_left               ; was facing up or down: start horizontal
        eor #$01
        jmp set_dir
face_left:
        lda #DIR_LEFT
set_dir:
        sta ent_dir, x

        ; How far before turning round again. A short leg, so that an entity
        ; crosses the viewport edge often -- section 8 asks for NPCs entering
        ; and leaving the viewport, and a long leg would make that rare.
        lda #(MOVE_STEP_FRAMES * 4)
        sta ent_timer, x

        jsr can_step
        bcs done                    ; blocked: the timer has been reset, so it
                                    ; will try the other way next time
        ldx cnt1
        lda #MOVE_STEP_FRAMES
        sta ent_step, x
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; can_step -- may entity cnt1 enter the metatile it is facing?
;
; Carry CLEAR: yes. Carry SET: no, or the target is outside the map.
;
; Reuses the player's terrain lookup rather than copying it.
;
; player_terrain_at takes a metatile coordinate in tmp0/tmp1 and returns the
; RAW mt_flags BYTE -- not a decoded collision class. The class is bits 5-6
; and must be extracted with the `mt_collision` macro before it is compared
; against COLL_OPEN or any other class constant.
;
; THIS COMMENT USED TO SAY "returns the collision class", AND THAT SENTENCE IS
; WHY NO NPC EVER MOVED. The code below was written against the comment rather
; than against the routine, compared the whole byte, and refused 83 of the 84
; metatiles in the tileset. The comment was the defect; the instruction was
; only its consequence.
; -----------------------------------------------------------------------------
.proc can_step
        ldx cnt1
        lda ent_mt_x, x
        sta tmp0
        lda ent_mt_y, x
        sta tmp1

        lda ent_dir, x
        cmp #DIR_UP
        beq up
        cmp #DIR_DOWN
        beq down
        cmp #DIR_LEFT
        beq left

        inc tmp0
        lda tmp0
        cmp map_width
        bcs blocked
        jmp test
left:
        lda tmp0
        beq blocked                 ; already at column 0
        dec tmp0
        jmp test
down:
        inc tmp1
        lda tmp1
        cmp map_height
        bcs blocked
        jmp test
up:
        lda tmp1
        beq blocked
        dec tmp1

test:
        ; THE COLLISION CLASS IS BITS 5-6, NOT THE WHOLE BYTE.
        ; player_terrain_at returns the raw mt_flags byte -- its header says
        ; so -- and bits 2-4 are the TERRAIN class, which is non-zero for most
        ; metatiles and which the engine deliberately does not consult for
        ; collision (METATILE_FORMAT.md).
        ;
        ; This compared the whole byte against COLL_OPEN, so ANY metatile with
        ; a terrain class refused entry. The effect was total: no benchmark
        ; entity moved in 900,000 instructions, and all six observed
        ; can_step calls were refused. 008-C's investigation found it.
        ;
        ; THE SAME CONFUSION, THE THIRD TIME IN THIS PROJECT. M1-C's stability
        ; test read bits 2-4 and reported the player as standing in blocking
        ; terrain on all thirty samples. player_can_enter has always masked
        ; correctly; this routine was written from the wrong memory of it.
        jsr player_terrain_at
        mt_collision                ; world.inc -- the shared contract, and
                                    ; the same instruction the player uses
        bne blocked                 ; COLL_OPEN is 0, so this is the fast path

        ; ---- entity occupancy (M1-D.3) ----
        ; AFTER terrain, for the same reason the player asks in that order: a
        ; pacer turning at a wall never pays for the entity scan.
        ;
        ; The existing `blocked` exit is reused unchanged, and that is what
        ; keeps the entity coherent. behaviour has already committed the
        ; reversed facing and reset the timer by the time it calls here, so a
        ; refusal leaves a standing entity that will try the other way at the
        ; next expiry -- exactly what a terrain refusal has always done. No
        ; step is started, no position changes, and no step already in
        ; progress is cancelled: this routine is only ever reached from the
        ; `idle` branch of ent_update_all.
        jsr npc_tile_free           ; tmp0/tmp1 target, cnt1 asker, X clobbered
        bcc open
        OCC_COUNT occ_npc_blk       ; occupancy alone, not terrain: the
                                    ; denominator for the blocked turn rate
        sec
        rts
open:
        clc
        rts
blocked:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; anim_advance -- pick entity X's pose for this frame.
;
; A STILL entity has no animation at all and costs two instructions; an ANIM
; one animates while standing; a walking one animates because it is walking.
; The three are separated because section 6 asks for animation update cost, and
; a figure averaged over entities that do not animate would understate it.
; -----------------------------------------------------------------------------
.proc anim_advance
        ; X IS THE SLOT INDEX ON ENTRY, set by ent_update_all's `animate:`
        ; label on the instruction before the jsr. The reload is kept THERE
        ; rather than removed, because `animate:` is also reached through
        ; step_advance and relying on that routine's internals to preserve X
        ; would make this precondition somebody else's business.
        lda ent_step, x
        bne walking

        lda ent_beh, x              ; was: jsr def_byte_beh, 86 cycles
        cmp #ENT_BEH_ANIM
        beq walking                 ; animates while standing

        ; No ldx cnt1: X was never clobbered. It was, by def_byte_beh.
        lda #POSE_STAND
        sta ent_pose, x
        rts

walking:
        ; Reached from `bne walking` above with X = the caller's slot index,
        ; or from `beq walking` after a load that does not write X. Both
        ; paths carry the slot, so the reload is gone.
        dec ent_walk, x
        bne done
        lda #WALK_FRAMES
        sta ent_walk, x
        lda ent_pose, x
        eor #(POSE_STEP_A ^ POSE_STEP_B)
        ; POSE_STAND IS 0 AND THE EXCLUSIVE-OR LEAVES 3, WHICH IS NOT A POSE.
        ; The player never meets this: advance_animation only toggles while
        ; player_step is non-zero, and a step always begins from a step pose.
        ; An entity does meet it, every time a STILL or ANIM one first
        ; animates, and pose 3 makes the frame index dir * 3 + 3 -- the NEXT
        ; direction's stand frame, or for DIR_RIGHT one byte PAST the end of
        ; a 12-entry frame table.
        ;
        ; An earlier version of this masked with POSE_STEP_A | POSE_STEP_B,
        ; which is 3, so 3 & 3 = 3 and the guard did nothing at all. Compare
        ; against 3 instead.
        cmp #(POSE_STEP_A | POSE_STEP_B)
        bne store
        lda #POSE_STEP_A
store:
        sta ent_pose, x
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; def_byte_beh IS GONE -- Assignment 008-C.2, Lever 4.
;
; It derived the behaviour classification from the ROM definition on every
; use: index * 6, a layout selection, a 16-bit pointer build and an indirect
; read, 86 measured cycles. It was called TWICE per active entity per frame,
; from behaviour and from anim_advance -- 1,378 cycles on the binding frame,
; 55% of the entire entity update path, to re-derive a byte that cannot
; change while the entity exists.
;
; The classification is now copied into ent_beh by ent_set_state while the
; record is already open, and read with `lda ent_beh, x`. One initialization
; point, no invalidation point.
;
; THE OLD HEADER'S ARGUMENT WAS NOT WRONG, IT WAS ANSWERING A DIFFERENT
; QUESTION. It said caching the six-byte record would cost 72 bytes for a
; field read a few times a frame. That is still true and is still refused:
; ENTIRE ROM DEFINITION RECORDS ARE NOT CACHED. One byte of the record is,
; because that byte is on the hot path and the other five are not. The
; estimate of "about 30 cycles" in that header was also low by a factor of
; nearly three -- measured, it was 86.
;
; The ROM definition remains the authoritative source. ent_def is retained:
; it identifies the record, and nothing about this change makes a definition
; index unnecessary.
; -----------------------------------------------------------------------------

; -----------------------------------------------------------------------------
; ent_draw_all -- compose every VISIBLE entity's metasprite.
;
; Call AFTER camera_commit and AFTER player_draw: the camera must be published
; before a camera-relative position can be derived from it, and the player must
; have slot 0 before anything else takes one.
;
; THE CHEAP TEST COMES FIRST. Visibility is decided by a 16-bit signed
; subtraction and two range tests. MEASURED against the population series, the
; whole draw pass costs 183 cycles for an entity it rejects and 948 for one it
; places -- so an entity off screen costs about a fifth of a drawn one, which
; is what makes simulating invisible entities affordable. M1D0_REPORT.md
; section 4a derives both figures from the slope rather than by dividing a
; total, which gives a different and wrong answer.
;
; ORDERING POLICY: TABLE ORDER, AND NOTHING ELSE. No rotation, no sorting, no
; flicker. Section 9 asks that bounded deterministic ordering or rotation be
; EVALUATED; this file implements the simplest policy so that the problem can
; be measured, and the measurement is what the recommendation rests on. What
; table order guarantees is that the player is never the sprite dropped, which
; is the one property section 9 asks for by name.
;
; Clobbers A, X, Y, tmp0-tmp6, cnt1, ms_px, ms_py.
; -----------------------------------------------------------------------------
.proc ent_draw_all
        lda #0
        sta ent_visible
        sta ent_drawn
        ; ITERATES THE WHOLE TABLE, NOT ent_count.
        ;
        ; This loop used to run while cnt1 < ent_count, which was correct only
        ; because spawning filled slots 0..n-1 contiguously and nothing ever
        ; deactivated -- so ent_count was an occupied-prefix extent that
        ; happened to equal the population. M1-D.2's activation policy frees
        ; slots, so the two meanings diverge: deactivate slot 0 of eight and a
        ; population-count bound would scan 0..6, leaving the NPC in slot 7
        ; never updated and never drawn -- it would freeze, then vanish.
        ;
        ; `ent_count` IS NOW A POPULATION COUNT and nothing iterates on it.
        ; The bound is the table, and unoccupied slots are skipped by the
        ; ENT_F_ACTIVE test this loop already performed: no new branch, no
        ; compaction, no high-water mark. Compaction was rejected because
        ; moving an NPC between slots would change its runtime slot, churn OAM
        ; assignment and complicate every duplicate-instance and stale-sprite
        ; argument, for no benefit at a table of eight.
        lda #0
        sta cnt1
slot_loop:
        ldx cnt1
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next

        ; Clear last frame's per-frame bits before deciding this frame's.
        lda ent_flags, x
        and #<(~(ENT_F_VISIBLE | ENT_F_DRAWN))
        sta ent_flags, x

        jsr ent_screen_pos
        bcs next                    ; not visible

        ldx cnt1
        lda ent_flags, x
        ora #ENT_F_VISIBLE
        sta ent_flags, x
        inc ent_visible

        ; ---- frame = dir * SPR_POSE_COUNT + pose ----
        lda ent_dir, x
        asl a
        clc
        adc ent_dir, x
        clc
        adc ent_pose, x
        tay
        lda player_frame_tile, y
        sta tmp2
        lda #OAM_ATTR_PAL0
        sta tmp3

        jsr ms_draw_16x16_at
        bcc placed

        ; Refused for want of OAM slots. COUNTED, not hidden: section 9 asks
        ; for visible sprite dropout to be measured, and an entity silently
        ; missing from the screen is exactly what a benchmark must not do.
        inc ent_refused
        bne next
        dec ent_refused             ; saturate at 255
        jmp next

placed:
        ldx cnt1
        lda ent_flags, x
        ora #ENT_F_DRAWN
        sta ent_flags, x
        inc ent_drawn

next:
        inc cnt1
        lda cnt1
        cmp #ENT_MAX                ; the table, not the population
        bcc slot_loop
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; ent_screen_pos -- where entity cnt1 is on screen this frame.
;
; Sets ms_px/ms_px_hi and ms_py/ms_py_hi; carry CLEAR if any part of the
; 16x16 metasprite can be seen, SET if none of it can.
;
; SIXTEEN-BIT SIGNED, for the reason player_screen_pos gives and one more: the
; player is always on screen, so its routine may reject anything outside
; 0..255 and 0..239. An entity may legitimately STRADDLE an edge, so the
; acceptance window is -15..255 in X and -15..239 in Y, and the sign has to
; survive into ms_draw_16x16_at rather than being tested away here.
;
; Clobbers A, X, Y, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc ent_screen_pos
        ldx cnt1

        ; ---- world pixel X = mt_x * 16 + off_x, minus cam_shown_x ----
        lda ent_mt_x, x
        sta tmp0
        lda #0
        sta tmp1
        ldy #4
:       asl tmp0
        rol tmp1
        dey
        bne :-

        lda ent_off_x, x            ; signed
        bpl px_pos
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #$FF                    ; sign extension of a negative offset
        sta tmp1
        jmp px_done
px_pos:
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
px_done:
        lda tmp0
        sec
        sbc cam_shown_x
        sta ms_px
        lda tmp1
        sbc cam_shown_x + 1
        sta ms_px_hi

        ; ---- visible in X? ----
        ; Accept 0..255 (high byte 0) and -15..-1 (high byte $FF with the low
        ; byte at or above 256-ENT_MARGIN+1). Anything else is off screen.
        lda ms_px_hi
        beq px_ok
        cmp #$FF
        bne outside
        lda ms_px
        cmp #(256 - ENT_MARGIN + 1)
        bcc outside
px_ok:

        ; ---- world pixel Y, the same way ----
        ldx cnt1
        lda ent_mt_y, x
        sta tmp0
        lda #0
        sta tmp1
        ldy #4
:       asl tmp0
        rol tmp1
        dey
        bne :-

        lda ent_off_y, x
        bpl py_pos
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #$FF
        sta tmp1
        jmp py_done
py_pos:
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
py_done:
        lda tmp0
        sec
        sbc cam_shown_y
        sta ms_py
        lda tmp1
        sbc cam_shown_y + 1
        sta ms_py_hi

        lda ms_py_hi
        beq py_ok
        cmp #$FF
        bne outside
        lda ms_py
        cmp #(256 - ENT_MARGIN + 1)
        bcc outside
        clc
        rts
py_ok:
        ; On screen in Y means above scanline 240. A metasprite whose top edge
        ; is at 239 still shows one row, so the first fully invisible top edge
        ; is 240 and the test is against SCREEN_PIXELS_Y.
        lda ms_py
        cmp #SCREEN_PIXELS_Y
        bcs outside
        clc
        rts
outside:
        sec
        rts
.endproc

.segment "WORLDRO"

; -----------------------------------------------------------------------------
; The benchmark population cycle. SELECT steps through these in order.
;
; State 5 is twelve distributed; states 6 and 7 are the crowded-scanline
; arrangements section 9 asks for. The control (state 0) is player only, so
; that every other state's cost can be reported as a difference against a
; frame with no entity work in it at all.
; -----------------------------------------------------------------------------
ent_bench_counts:
        .byte 0, 2, 4, 6, 8, 12, 8, 12, 8, 8
ent_bench_layout:
        .byte ENT_LAYOUT_DISTRIBUTED, ENT_LAYOUT_DISTRIBUTED
        .byte ENT_LAYOUT_DISTRIBUTED, ENT_LAYOUT_DISTRIBUTED
        .byte ENT_LAYOUT_DISTRIBUTED, ENT_LAYOUT_DISTRIBUTED
        .byte ENT_LAYOUT_CONCENTRATED, ENT_LAYOUT_CONCENTRATED
        .byte ENT_LAYOUT_SPARSE, ENT_LAYOUT_SPARSE_MOVE
.assert * - ent_bench_layout = ENT_BENCH_STATES, error, "benchmark layout table does not match ENT_BENCH_STATES"

; -----------------------------------------------------------------------------
; ent_def_table -- the DISTRIBUTED layout, twelve records of ENT_DEF_BYTES.
;
; Offsets are from the map's spawn metatile, so they follow the selector onto
; whatever map it is on. The viewport is 16x15 metatiles and the player starts
; near its centre, so an offset beyond about +8 or -8 in X is off screen at
; spawn, which is how the off-screen population of section 8 is produced.
;
; The mix is deliberate and section 8 asks for each part of it:
;   slots 0-1   stationary, close, on different rows
;   slots 2-3   animated while standing
;   slots 4-6   pacing, so they enter and leave the viewport
;   slots 7-8   near the screen boundary at spawn, to exercise clipping
;   slots 9-11  far off screen: ACTIVE but never VISIBLE
;
;        X    Y   behaviour       frames flags            interaction
; -----------------------------------------------------------------------------
ent_def_table:
        .byte  <(-3),  <(-2), ENT_BEH_STILL, 0, ENT_F_SOLID, 0
        .byte   4,   3, ENT_BEH_STILL, 0, ENT_F_SOLID, 1
        .byte  <(-5),   2, ENT_BEH_ANIM,  0, ENT_F_SOLID, 2
        .byte   2,  <(-4), ENT_BEH_ANIM,  0, ENT_F_SOLID, 3
        .byte   6,   0, ENT_BEH_PACE,  0, ENT_F_SOLID, 4
        .byte  <(-6),   4, ENT_BEH_PACE,  0, ENT_F_SOLID, 5
        .byte   1,   5, ENT_BEH_PACE,  0, ENT_F_SOLID, 6
        .byte   7,  <(-6), ENT_BEH_STILL, 0, ENT_F_SOLID, 7
        .byte  <(-7),  <(-6), ENT_BEH_ANIM,  0, ENT_F_SOLID, 8
        .byte  12,   9, ENT_BEH_STILL, 0, ENT_F_SOLID, 9
        .byte <(-12),  <(-9), ENT_BEH_PACE,  0, ENT_F_SOLID, 10
        .byte  14,  <(-9), ENT_BEH_ANIM,  0, ENT_F_SOLID, 11
.assert * - ent_def_table = ENT_BENCH_RECORDS * ENT_DEF_BYTES, error, "the distributed layout does not hold ENT_BENCH_RECORDS records"

; -----------------------------------------------------------------------------
; ent_def_crowd -- the CONCENTRATED layout. Every record on ONE metatile row.
;
; A 16x16 metasprite occupies two sprites on each of the sixteen scanlines it
; covers, so twelve of them on one row put 24 sprites on each of those
; scanlines against a hardware limit of eight. That is the condition section 9
; asks to be measured, and the dropout it causes is correct hardware behaviour
; rather than a defect -- see M1D0_REPORT.md.
;
; Adjacent in X by two metatiles so they do not overlap, and spread across more
; than a screen width so that the number actually on screen changes as the
; camera moves.
; -----------------------------------------------------------------------------
ent_def_crowd:
        .byte  <(-8),   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 0
        .byte  <(-6),   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 1
        .byte  <(-4),   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 2
        .byte  <(-2),   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 3
        .byte   2,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 4
        .byte   4,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 5
        .byte   6,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 6
        .byte   8,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 7
        .byte  10,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 8
        .byte  12,   0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 9
        .byte  <(-10),  0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 10
        .byte  <(-12),  0, ENT_BEH_ANIM,  0, ENT_F_SOLID, 11
.assert * - ent_def_crowd = ENT_BENCH_RECORDS * ENT_DEF_BYTES, error, "the concentrated layout does not hold ENT_BENCH_RECORDS records"
; -----------------------------------------------------------------------------
; ent_def_sparse -- the EIGHT-ACTIVE / THREE-RENDERED resource fixture.
;
; Assignment 008-B section 15 authorises this for resource measurement only.
; It is NOT production activation or visibility management: all eight NPCs are
; active and simulated every frame, and nothing deactivates the distant ones.
; The only thing the layout does is place five of them far enough outside the
; viewport that the ordinary visibility test excludes them from rendering.
;
; Three near the spawn, on three different metatile rows so they share no
; scanline band with each other or the player -- four metasprites total, which
; is exactly the native scanline limit and not over it.
;
; Five at a radius of 13-15 metatiles, which is beyond the 16x15-metatile
; viewport from any position the route reaches, so they stay ACTIVE and never
; VISIBLE. They pace, so their cost includes the behaviour and terrain work a
; real offscreen NPC would do.
;
; Records 8-11 are padding: ENT_MAX is 12 and the assert below checks the
; table is complete, but ent_bench_counts stops this state at eight.
; -----------------------------------------------------------------------------
ent_def_sparse:
        .byte   <(-3),   <(-2), ENT_BEH_ANIM , 0, ENT_F_SOLID, 0
        .byte       3,       2, ENT_BEH_ANIM , 0, ENT_F_SOLID, 1
        .byte   <(-4),       4, ENT_BEH_ANIM , 0, ENT_F_SOLID, 2
        .byte      14,      10, ENT_BEH_STILL, 0, ENT_F_SOLID, 3
        .byte  <(-14),  <(-10), ENT_BEH_STILL, 0, ENT_F_SOLID, 4
        .byte      15,  <(-11), ENT_BEH_STILL, 0, ENT_F_SOLID, 5
        .byte  <(-15),      11, ENT_BEH_STILL, 0, ENT_F_SOLID, 6
        .byte      13,      12, ENT_BEH_STILL, 0, ENT_F_SOLID, 7
        .byte      30,      30, ENT_BEH_STILL, 0, ENT_F_SOLID, 8
        .byte      30,      30, ENT_BEH_STILL, 0, ENT_F_SOLID, 9
        .byte      30,      30, ENT_BEH_STILL, 0, ENT_F_SOLID, 10
        .byte      30,      30, ENT_BEH_STILL, 0, ENT_F_SOLID, 11
.assert * - ent_def_sparse = ENT_BENCH_RECORDS * ENT_DEF_BYTES, error, "the sparse layout does not hold ENT_BENCH_RECORDS records"

; -----------------------------------------------------------------------------
; ent_def_sparse_move -- the MOVING eight-active / three-rendered fixture.
;
; 008-C.1 section 7. The same population shape as ent_def_sparse above, but
; with entities that actually walk -- which nothing in the benchmark did until
; the collision-mask defect was fixed. ent_def_sparse is retained unchanged in
; SHAPE and made entirely stationary, so it remains the historical comparison
; for every measurement taken before movement worked.
;
; Composition, stated explicitly as section 7 requires:
;
;   VISIBLE (3)   slot 0  paces HORIZONTALLY
;                 slot 1  paces VERTICALLY
;                 slot 2  animates, stationary
;   OFFSCREEN (5) slots 3, 4  pace horizontally
;                 slots 5, 6  pace vertically
;                 slot 7      DELIBERATELY BLOCKED -- its offset clamps it to
;                             column 0, so its westward step is refused by the
;                             bounds test on every attempt, and its eastward
;                             step is accepted. One entity that exercises the
;                             refusal path on purpose.
;
; All eight are active and updated every frame. Nothing deactivates the
; distant ones; the ordinary visibility test excludes them from rendering.
; Terrain collision rules are untouched -- the moving slots are placed on
; terrain the existing rules already allow, which is what section 5 requires.
;
; Records 8-11 are padding to ENT_MAX; ent_bench_counts stops this state at 8.
; -----------------------------------------------------------------------------
ent_def_sparse_move:
        .byte   <(-3),   <(-2), ENT_BEH_PACE  , 0, ENT_F_SOLID, 0
        .byte       3,       2, ENT_BEH_PACE_V, 0, ENT_F_SOLID, 1
        .byte   <(-4),       4, ENT_BEH_ANIM  , 0, ENT_F_SOLID, 2
        .byte      14,      10, ENT_BEH_PACE  , 0, ENT_F_SOLID, 3
        .byte  <(-14),  <(-10), ENT_BEH_PACE  , 0, ENT_F_SOLID, 4
        .byte      15,  <(-11), ENT_BEH_PACE_V, 0, ENT_F_SOLID, 5
        .byte  <(-15),      11, ENT_BEH_PACE_V, 0, ENT_F_SOLID, 6
        .byte  <(-40),       6, ENT_BEH_PACE  , 0, ENT_F_SOLID, 7
        .byte      30,      30, ENT_BEH_STILL , 0, ENT_F_SOLID, 8
        .byte      30,      30, ENT_BEH_STILL , 0, ENT_F_SOLID, 9
        .byte      30,      30, ENT_BEH_STILL , 0, ENT_F_SOLID, 10
        .byte      30,      30, ENT_BEH_STILL , 0, ENT_F_SOLID, 11
.assert * - ent_def_sparse_move = ENT_BENCH_RECORDS * ENT_DEF_BYTES, error, "the moving sparse layout does not hold ENT_BENCH_RECORDS records"


