; =============================================================================
; npc.s -- map-authored production NPC management. Assignment 010.
;
; WHAT THIS REPLACES. The benchmark populations in entity.s are synthetic: a
; count chosen by a selector, placed at signed offsets from whatever map's
; spawn the player happens to be on. Production NPCs belong to ONE map at ONE
; place, are authored as resource data, and are compiled into the map by
; tools/gen_world_assets.py. This module is the bridge from those ROM records
; to the entity slots the rest of the engine already understands.
;
; WHAT IT DOES NOT DO. No behaviour, no collision change, no interaction, no
; dialogue, no persistence -- assignment 010 §16 excludes all of them. The
; interaction id is carried in the record and ignored. Movement, animation,
; rendering, clipping and the camera are the existing code, untouched.
;
; TWO TIERS, AND THE CHEAP ONE IS THE COMMON ONE:
;
;   count <= ENT_MAX   instantiate everything at scene load and never
;                      deactivate. NO PER-FRAME ACTIVATION WORK AT ALL.
;                      The village, both interiors and the overworld.
;
;   count >  ENT_MAX   a bounded activation window with hysteresis, scanned
;                      once per frame. Only the expanse needs this.
;
; `npc_tier2` is the flag that selects between them, computed once per scene
; load so the per-frame path is a single branch on a map that does not need it.
; =============================================================================

.include "world.inc"

.segment "WORLD2"

; -----------------------------------------------------------------------------
; npc_read_header -- `ptr` points at a map header; read its NPC list fields.
;
; Called by world_load_map, beside where it reads the transition list, and for
; the same reasons. TWO GUARDS, matching the transition list's:
;
;   * the count is BOUNDED, so a corrupt one cannot run the scan off the end
;     of the bank;
;   * a null pointer with a non-zero count forces the count to zero, so
;     nothing is ever dereferenced through it. A map that behaves as one with
;     no NPCs is a debuggable outcome; reading the bottom of the bank as NPC
;     records is not.
;
; Clobbers A, Y.
; -----------------------------------------------------------------------------
.proc npc_read_header
        ldy #MAP_OFF_NPC_PTR
        lda (ptr), y
        sta map_npc_ptr
        iny
        lda (ptr), y
        sta map_npc_ptr + 1
        ldy #MAP_OFF_NPC_COUNT
        lda (ptr), y
        cmp #(MAX_NPCS_PER_MAP + 1)
        bcc count_ok
        lda #MAX_NPCS_PER_MAP
count_ok:
        sta map_npc_count
        lda map_npc_ptr
        ora map_npc_ptr + 1
        bne done
        lda #0
        sta map_npc_count
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_record_ptr -- point `ptr` at this map's NPC list and return the byte
;                   offset of definition A within it, in A.
;
; THE OFFSET FITS ONE BYTE. MAX_NPCS_PER_MAP is 32 and a record is 7 bytes, so
; the largest offset is 224 and the largest offset-plus-field is 230. No
; 16-bit arithmetic is needed, which is why `lda (ptr), y` can reach every
; field of every record directly.
;
; index * 7 = (index << 3) - index.
;
; Clobbers A, Y, ptr, tmp6.
; -----------------------------------------------------------------------------
.proc npc_record_ptr
        sta tmp6                    ; the definition index
        asl a
        asl a
        asl a                       ; index * 8
        sec
        sbc tmp6                    ; index * 7
        pha
        lda map_npc_ptr
        sta ptr
        lda map_npc_ptr + 1
        sta ptr + 1
        pla
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_field -- A = definition index, X = NPC_OFF_* field. -> A = the byte.
;
; Clobbers A, Y, ptr, tmp6, tmp7.
; -----------------------------------------------------------------------------
.proc npc_field
        stx tmp7                    ; the field offset
        jsr npc_record_ptr          ; A = record base offset
        clc
        adc tmp7
        tay
        lda (ptr), y
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_slot_of -- is definition A already instantiated? -> carry SET and X =
;                the slot if so, carry CLEAR if not.
;
; DUPLICATE PREVENTION, and it is why `ent_def` had to become meaningful.
; Before this milestone `ent_def` was written at spawn and never read; now it
; is the authored identity, so "is this NPC already here" is answerable
; without a second table. §9 requires duplicate active instances be
; prevented, and this is the check that does it.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc npc_slot_of
        sta tmp5                    ; the identity we are looking for
        ldx #0
loop:
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next                    ; an empty slot cannot hold it
        lda ent_def, x
        cmp tmp5
        beq found
next:
        inx
        cpx #ENT_MAX
        bcc loop
        clc
        rts
found:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_free_slot -- find an unoccupied slot. Carry CLEAR and X = the slot, or
;                  carry SET if the table is full.
;
; ASCENDING SLOT ORDER, so allocation is deterministic rather than dependent
; on history. The table may have HOLES: a slot freed by deactivation is
; reused before higher-numbered occupied ones, which is exactly why the update
; and draw loops iterate the whole table instead of a prefix.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc npc_free_slot
        ldx #0
loop:
        lda ent_def, x
        cmp #ENT_FREE
        beq found
        inx
        cpx #ENT_MAX
        bcc loop
        sec
        rts
found:
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_activate -- instantiate definition A into a free slot.
;
; Returns carry CLEAR on success. Carry SET means the table was full: the NPC
; is NOT activated and `npc_refused` is counted. That counter is a diagnostic
; backstop and not an ordinary outcome -- the asset compiler rejects any map
; where the retention window can hold more definitions than there are slots,
; so a non-zero value in authored content is a defect.
;
; EVERY REQUIRED FIELD IS INITIALIZED, which §9 requires and which a reused
; slot makes load-bearing: a slot that kept a previous NPC's pose, walk phase,
; step progress or behaviour timer would animate wrongly or move on a stale
; schedule.
;
; Clobbers A, X, Y, ptr, tmp5-tmp7.
; -----------------------------------------------------------------------------
.proc npc_activate
        sta tmp4                    ; the identity to instantiate

        ; Already here? Then there is nothing to do and nothing to count.
        jsr npc_slot_of
        bcc not_present
        clc                         ; present counts as success
        rts
not_present:
        jsr npc_free_slot
        bcc have_slot
        inc npc_refused
        bne :+
        dec npc_refused             ; saturate rather than wrap
:       sec
        rts

have_slot:
        stx cnt0                    ; the slot, kept across the field reads

        ; ---- position: ABSOLUTE, straight from the record ----
        ; No spawn offset and no clamp. The compiler has already proved the
        ; coordinate is inside the map and on open terrain, which is why
        ; there is nothing to fix up here.
        lda tmp4
        ldx #NPC_OFF_MT_X
        jsr npc_field
        ldx cnt0
        sta ent_mt_x, x
        lda tmp4
        ldx #NPC_OFF_MT_Y
        jsr npc_field
        ldx cnt0
        sta ent_mt_y, x

        ; ---- facing ----
        lda tmp4
        ldx #NPC_OFF_DIR
        jsr npc_field
        ldx cnt0
        sta ent_dir, x

        ; ---- behaviour: THE CACHE'S ONE INITIALIZATION POINT ----
        ; 008-C.2's third acceptance condition: a behaviour classification
        ; must be written explicitly, because the cache has no invalidation
        ; point and no runtime check. This is that write for a production
        ; NPC, and it happens on every activation including slot reuse.
        lda tmp4
        ldx #NPC_OFF_BEH
        jsr npc_field
        ldx cnt0
        sta ent_beh, x

        ; ---- persistent flags, plus ACTIVE ----
        ; The authored byte carries only authorable bits; the compiler
        ; refuses ACTIVE, VISIBLE and DRAWN, which the engine owns per frame.
        lda tmp4
        ldx #NPC_OFF_FLAGS
        jsr npc_field
        ora #ENT_F_ACTIVE
        ldx cnt0
        sta ent_flags, x

        ; ---- the identity, which is what makes the slot traceable ----
        lda tmp4
        sta ent_def, x

        ; ---- everything else to a known state ----
        lda #0
        sta ent_off_x, x
        sta ent_off_y, x
        sta ent_step, x             ; idle, so `behaviour` may start a step
        sta ent_pose, x             ; the standing pose
        lda #WALK_FRAMES
        sta ent_walk, x

        ; ---- PHASED SCHEDULING, PRESERVED ----
        ; M1-D.0's second acceptance condition: eight synchronized movement
        ; decisions during row streaming overrun the frame by 567 cycles, and
        ; the benchmark is only safe because it phases the timers. Phasing by
        ; SLOT INDEX keeps that property for dynamic activation: a batch of
        ; NPCs activating on the same frame as the camera enters a populated
        ; region lands in different slots and so gets phases 8, 16, 24 ...
        ; staggered across 64 frames instead of deciding together.
        txa
        asl a
        asl a
        asl a
        clc
        adc #8
        ldx cnt0
        sta ent_timer, x

        inc ent_count
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_deactivate -- free slot X.
;
; THE SLOT IS LEFT UNAMBIGUOUSLY EMPTY: `ent_def` becomes ENT_FREE, which is
; reserved exclusively for that and is never a valid identity, and ACTIVE is
; cleared so both the update and the draw loop skip it.
;
; NO OAM IS LEFT BEHIND. `ms_end` parks every OAM entry the frame did not
; claim, so a slot that stops being drawn is parked by the existing
; publication handshake rather than by anything here. That is Lever 1's
; invariant and it is why there is no sprite cleanup in this routine.
;
; AN NPC KEEPS NOTHING. Its position, pose, walk phase, step progress and
; behaviour timer are all discarded; returning re-instantiates it from the
; authored definition, so it comes back where the author put it. There is no
; off-screen simulation and this milestone does not imply any.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc npc_deactivate
        lda #ENT_FREE
        sta ent_def, x
        lda #0
        sta ent_flags, x            ; clears ACTIVE, VISIBLE and DRAWN
        sta ent_step, x             ; no step may survive into a reuse
        lda ent_count
        beq :+                      ; never underflow the population
        dec ent_count
:       rts
.endproc

; -----------------------------------------------------------------------------
; npc_eligible -- may definition tmp4 occupy a slot, given the camera?
;
; X selects the margin: NPC_ACTIVATE_MARGIN to decide whether to instantiate,
; NPC_RETAIN_MARGIN to decide whether to keep. Carry CLEAR = eligible.
;
; THE TWO MARGINS DIFFER AND THAT IS THE WHOLE MECHANISM. With one boundary a
; camera resting on it would activate and deactivate the same NPC on
; alternate frames. Two metatiles of hysteresis is 32 pixels, which at one
; pixel per frame is 32 frames of travel.
;
; Compared in METATILES, against the camera's metatile origin. The NPC's own
; movement is covered because the envelope the compiler validates against is
; wider than the margin: a pacer can be at most PACE_ENVELOPE metatiles from
; its authored tile, and the retention margin is wider than that.
;
; Clobbers A, Y, ptr, tmp0-tmp3, tmp5-tmp7.
; -----------------------------------------------------------------------------
.proc npc_eligible
        stx tmp3                    ; the margin

        ; tmp0 = camera metatile X = cam_x / 16
        ; FOUR SHIFTS, NOT FIVE. The loop below shifts the whole 16-bit
        ; value right four times, which IS the divide by 16 -- a metatile is
        ; 16 pixels. An extra `lsr` used to follow it, with a comment
        ; rationalising it; the effect was a camera metatile at HALF its
        ; real value, so both eligibility windows lagged far behind the
        ; camera. Nothing above the player ever left the retention window
        ; and nothing below it activated on time: the population only ever
        ; grew, which is how it was found.
        lda cam_x + 1
        sta tmp1
        lda cam_x
        sta tmp0
        ldy #4
:       lsr tmp1
        ror tmp0
        dey
        bne :-

        ; tmp1 = camera metatile Y = cam_y / 16
        lda cam_y + 1
        sta tmp2
        lda cam_y
        sta tmp1
        ldy #4
:       lsr tmp2
        ror tmp1
        dey
        bne :-

        ; ---- X: is npc_x within [cam_mt_x - m, cam_mt_x + VIEW_MT_W-1 + m]?
        lda tmp4
        ldx #NPC_OFF_MT_X
        jsr npc_field
        sta tmp5                    ; the NPC's authored X
        ; low edge, floored at zero so an unsigned compare is valid
        lda tmp0
        sec
        sbc tmp3
        bcs :+
        lda #0
:       cmp tmp5
        beq x_lo_ok
        bcs refuse                  ; low edge > npc_x
x_lo_ok:
        lda tmp0
        clc
        adc #(VIEW_MT_W - 1)
        adc tmp3
        bcs x_hi_ok                 ; the high edge saturated: everything fits
        cmp tmp5
        bcc refuse                  ; high edge < npc_x
x_hi_ok:

        ; ---- Y: the same, against VIEW_MT_H ----
        lda tmp4
        ldx #NPC_OFF_MT_Y
        jsr npc_field
        sta tmp5
        lda tmp1
        sec
        sbc tmp3
        bcs :+
        lda #0
:       cmp tmp5
        beq y_lo_ok
        bcs refuse
y_lo_ok:
        lda tmp1
        clc
        adc #(VIEW_MT_H - 1)
        adc tmp3
        bcs y_hi_ok
        cmp tmp5
        bcc refuse
y_hi_ok:
        clc
        rts
refuse:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_load -- read this map's NPC list out of the header and populate.
;
; Called from `load_scene` in forced blank, AFTER world_load_map has validated
; the map and BEFORE the scene is composed, so the first visible destination
; frame already carries the destination's NPCs. §10 requires exactly that.
;
; Clobbers A, X, Y, ptr, tmp0-tmp7, cnt0.
; -----------------------------------------------------------------------------
.proc npc_load
        ; `map_npc_ptr` and `map_npc_count` are already set: world_load_map
        ; reads them out of the header beside the transition list, with the
        ; same bounded-count and null-pointer guards. Reading the header a
        ; second time here would be a second place that knows the layout.

        ; ---- THE BENCHMARK AND THE AUTHORED POPULATION ARE EXCLUSIVE ----
        ; §2 says the production population REPLACES the synthetic benchmark
        ; ones, and this is where that word is enforced. Loading authored
        ; NPCs *in addition* was tried first and was wrong in a way worth
        ; recording: the "two-NPC" stability run became two benchmark NPCs
        ; plus the village's four authored ones, roughly tripling the entity
        ; cost and violating the 4,500-cycle reservation on 44 frames. Every
        ; benchmark figure the project has published would have described a
        ; population its own name denied. Sixteen tests failed and they were
        ; right to.
        ;
        ; So: benchmark state 0 is PRODUCTION -- the authored NPCs get the
        ; whole table -- and any other state is a qualification fixture whose
        ; population must be exactly what it declares, with no authored NPCs
        ; in it at all.
        ; THE NPC RUNTIME STATE IS CLEARED FIRST, BEFORE THE GATE, and the
        ; order is the whole point. Gating before clearing left `npc_tier2`
        ; holding whatever the previous PRODUCTION load had set -- 1 on the
        ; expanse -- so on a benchmark state `npc_tick` still ran. It then
        ; read each benchmark entity's `ent_def`, which is its slot index,
        ; AS AN AUTHORED NPC IDENTITY, tested it against the authored
        ; records and deactivated the ones it judged out of range. The
        ; eight-active fixture ran with three. Zeroing the count as well as
        ; the tier makes `npc_tick` inert rather than merely unscheduled.
        lda #0
        sta npc_tier2
        ; `map_npc_count` IS LEFT ALONE. Zeroing it here was tried and broke
        ; restoration: the count is set by world_load_map at SCENE load, so
        ; clearing it on a benchmark state meant wrapping the selector back
        ; to state 0 found no authored NPCs and left the map empty until the
        ; next map change. Clearing `npc_tier2` is enough to make npc_tick
        ; unscheduled, and npc_tick tests `ent_state` itself as well.
        lda ent_state
        beq production
        rts
production:

        ; ---- which tier? ----
        ; A population that fits the table is instantiated whole and never
        ; deactivated, so `npc_tick` does nothing on it at all.
        lda map_npc_count
        beq done                    ; no NPCs on this map
        cmp #(ENT_MAX + 1)
        bcc populate_all
        lda #1
        sta npc_tier2

        ; ---- tier 2: only what the ACTIVATION window admits ----
        lda #0
        sta cnt1
win_loop:
        lda cnt1
        sta tmp4
        ldx #NPC_ACTIVATE_MARGIN
        jsr npc_eligible
        bcs win_next
        lda cnt1
        jsr npc_activate
win_next:
        inc cnt1
        lda cnt1
        cmp map_npc_count
        bcc win_loop
        rts

populate_all:
        ; ---- tier 1: every authored NPC, in authored order ----
        lda #0
        sta cnt1
all_loop:
        lda cnt1
        jsr npc_activate
        inc cnt1
        lda cnt1
        cmp map_npc_count
        bcc all_loop
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; npc_tick -- one frame of activation maintenance, for a tier-2 map only.
;
; ORDER MATTERS: RELEASE BEFORE ACQUIRE. Deactivating first frees the slots
; that newly eligible NPCs then take, so a camera moving steadily across a
; populated map does not refuse an NPC merely because the one it replaced had
; not been released yet.
;
; RETAINED NPCs ARE NEVER EVICTED. Activation only ever takes a FREE slot, so
; an NPC already in the table keeps it -- in particular a visible one. §4
; forbids evicting a visible entity to prioritise a lower authored index, and
; this routine cannot do so because it has no eviction path at all.
;
; Clobbers A, X, Y, ptr, tmp0-tmp7, cnt0, cnt1.
; -----------------------------------------------------------------------------
.proc npc_tick
        ; A BENCHMARK POPULATION IS NEVER TOUCHED. `npc_tier2` is already
        ; cleared for a benchmark state, so this second test is redundant --
        ; and it is here deliberately, because the first version relied
        ; solely on that flag and a stale value let this routine dismantle
        ; the eight-active fixture one entity at a time. The two conditions
        ; fail independently.
        lda ent_state
        bne done
        lda npc_tier2
        beq done                    ; tier 1: nothing to maintain, ever

        ; ---- 1. release what has left the RETENTION window ----
        lda #0
        sta cnt1
rel_loop:
        ldx cnt1
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq rel_next
        lda ent_def, x
        sta tmp4
        ldx #NPC_RETAIN_MARGIN
        jsr npc_eligible
        bcc rel_next                ; still within retention: keep it
        ldx cnt1
        jsr npc_deactivate
rel_next:
        inc cnt1
        lda cnt1
        cmp #ENT_MAX
        bcc rel_loop

        ; ---- 2. acquire what has entered the ACTIVATION window ----
        ; Ascending authored identity, so which NPCs win a contested frame is
        ; deterministic and not a function of slot history.
        lda #0
        sta cnt1
acq_loop:
        lda cnt1
        sta tmp4
        ldx #NPC_ACTIVATE_MARGIN
        jsr npc_eligible
        bcs acq_next
        lda cnt1
        jsr npc_activate            ; a no-op if it is already present
acq_next:
        inc cnt1
        lda cnt1
        cmp map_npc_count
        bcc acq_loop
done:
        rts
.endproc
