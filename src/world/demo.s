; -----------------------------------------------------------------------------
; demo.s -- the M1-B engineering demonstration application.
;
; An explorable demonstration: the player walks the compiled maps with
; collision, animation and a fixed camera, and a reviewer can change map and
; viewport region to see each environment. Assignment 006 section 11 specifies
; fixed-camera exploration; there is no scrolling, no NPC and no combat, and
; later milestones own all three.
;
; THE CONTROLS CHANGED FROM M1-A, because the D-pad now belongs to the player.
; M1-A used LEFT/RIGHT for the map and UP/DOWN for the region; Assignment 006
; section 11 asks for the selector to be reassigned rather than removed, so the
; reviewer can still reach every environment:
;
;   D-PAD          walk the player: four directions, no diagonals
;   A              next map        (wraps)
;   B              next viewport region of the current map (wraps)
;   SELECT         toggle the vertical-blank timing band
;   START          reset the frame, error and blocked-move counters
;
; A and B advance only; M1-A's separate previous/next pair cost two buttons for
; a wrap-around list of four. Holding a direction walks continuously, so the
; D-pad cannot also step a selector.
;
; Engine-owned mechanism, game-owned content: this file names no map. It walks
; whatever resource set the asset pipeline compiled, using the generated count
; in world_defs.inc, so a different resource set needs no change here.
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; world_main -- the production entry point. Never returns.
;
; reset.s has already brought the hardware up: MMC3 programmed, APU silenced,
; controllers initialised, frame scheduler armed, PPU shadows set, nametables
; and OAM cleared. What remains is engine-specific.
; -----------------------------------------------------------------------------
.proc world_main
        jsr world_configure_banks

        ; Establish the selective-parking invariant explicitly: every entry
        ; parked, previous occupancy zero. 008-B section 7 -- it would hold
        ; anyway from reset_handler's $FF fill, but not for a reason that
        ; survives someone reordering the boot path.
        jsr ms_init

        lda #0
        sta demo_map
        sta demo_region
        sta demo_errors
        sta demo_errors + 1
        sta player_blocked
        sta player_blocked + 1

        ; ---- THE TRANSITION AND FADE STATE MUST BE INITIALIZED HERE ----
        ; Not initializing it HUNG THE ROM AT BOOT, and the mechanism is
        ; worth writing down because it is now the ONLY thing standing between
        ; a power-on and that hang. Internal RAM holds arbitrary values at
        ; power-on, so `trans_was_walk` could be non-zero on the very first
        ; pass through main_loop -- which calls `fade_out` BEFORE the first
        ; `load_scene`, so before rendering has ever been enabled. `fade_out`
        ; waits for a frame, the NMI is still off, and nothing ever releases
        ; the wait: invariant 6, reached through a new code path rather than
        ; by writing `wait_frame` between render_off and render_on. The
        ; symptom was a frozen pad1 and no input polling at all, which looks
        ; nothing like a missing initializer.
        ;
        ; The hazard got NARROWER when Candidate B2 was locked in, not wider:
        ; `trans_style` used to be a second way to reach it and is gone. But
        ; `trans_was_walk` alone is still sufficient, so this store stays.
        sta trans_was_walk
        sta trans_pending
        sta fade_level              ; full brightness
        sta fade_refused
        sta trans_sup_valid
        sta entry_valid

        ; ---- M2-C: NEW-SESSION PARTY INITIALIZATION, EXACTLY HERE ----
        ; ONCE, at boot, before the first load_scene -- and deliberately NOT
        ; in load_scene, which runs on every scene change and every map
        ; transition. Assignment 019 §5: "Scene initialization must not reset
        ; persistent party state." A host test asserts load_scene names no
        ; party routine, because this is precisely the initializer a future
        ; author would be tempted to move there.
        ;
        ; THIS IS NOT A LOAD. There is no save system and §5 forbids one; a
        ; new session always begins from the authored roster, which is what a
        ; save would later replace.
        jsr party_init

        ; ---- M2-C PARTY QUALIFICATION SETUP. ABSENT FROM PRODUCTION ----
        ; Immediately after party_init and before the first scene load, so
        ; the probe observes party_init's own result before anything else can
        ; have touched it.
        .ifdef ::PARTY_PROBE
        .import ptp_init
        jsr ptp_init
        .endif

        lda #1
        sta demo_redraw

main_loop:
        lda demo_redraw
        beq steady
        lda #0
        sta trans_pending           ; the request is about to be served

        ; ---- THE APPROVED FADE: out before the load ----
        ; ONLY FOR A WALKED TRANSITION. A diagnostic map change through the A
        ; button, the first scene at boot, and a region change all load
        ; directly with no fade -- §3 retains direct scene loading for
        ; initialization, diagnostics and internal engine operations, and
        ; `trans_was_walk` is the one flag that distinguishes them. Fading the
        ; debug selector would also mean the first boot scene faded in from a
        ; black screen the player never saw go dark.
        ; ---- FULL BRIGHTNESS BEFORE A DIRECT LOAD, NOT AFTER IT ----
        ; **THIS ORDERING WAS THE M2-D BLACK-RETURN DEFECT.** `fade_level` was
        ; cleared AFTER `load_scene`, and `load_scene` installs the
        ; destination's palettes through `world_load_palettes` and
        ; `ms_load_sprite_palette`, both of which apply `fade_colour`. So a
        ; direct load that followed a `fade_out` installed every palette
        ; BLACK, and clearing the variable afterwards changed the variable
        ; without rewriting the PPU -- rendering on, nametable correct,
        ; sprites composed, screen black.
        ;
        ; Measured on `8f781b9`: `load_scene` entered at fade_level 4, both
        ; palette loaders ran at 4, and the returned background palette was
        ; all $0F with ppu_mask = 28 and 24 live sprites. Every logical
        ; return assertion passed.
        ;
        ; Only the battle exit reaches it today -- it is the one producer of
        ; "fade_out, then a direct load" -- but the flaw is in this path, so
        ; this is where it is fixed. A walked transition is UNCHANGED: it
        ; fades out, loads dark deliberately, and fades in.
        lda trans_was_walk
        bne walked_out
        lda #0
        sta fade_level              ; before load_scene, not after
        jmp no_fade_out
walked_out:
        jsr fade_out                ; leaves fade_level at its darkest, so
                                    ; load_scene writes dark palettes.
                                    ; ONLY ON THIS BRANCH. A diagnostic
                                    ; selection takes the other one with
                                    ; fade_level still 0, where fade_colour
                                    ; is the identity and the palettes are
                                    ; written at full brightness -- three
                                    ; documents said otherwise until
                                    ; assignment 013 measured it.
no_fade_out:

        jsr load_scene

        ; ---- THE APPROVED FADE: in after it ----
        lda trans_was_walk
        beq faded                   ; a direct load is ALREADY at full
                                    ; brightness -- set above, before the
                                    ; palettes were installed
        jsr fade_in
faded:
        lda #0
        sta trans_was_walk

        ; ---- M2-E: EXPLORATION TAKES THE OVERLAY BACK HERE (021-B §4.4) ----
        ; The 8 -> 9 ownership boundary: reconstruction is COMPLETE. The scene
        ; is drawn, `stream_init` and `stream_prepare_scene` have rebuilt every
        ; overlaid field, the palettes are installed, OAM is flushed and the
        ; fade has finished. Only now may steady-state exploration run, and
        ; only now does the guard below `handle_input` stop firing.
        ;
        ; **CLEARED AT THE END OF RECONSTRUCTION, NOT AT THE START, AND THE
        ; FIRST ATTEMPT GOT THAT WRONG.** Clearing it above -- before
        ; `load_scene` -- made `bt_phase` read OFF while the scene was still
        ; in forced blank for 27 frames, and `support.leave_battle` polls
        ; exactly that byte to decide a battle is over. It then sampled
        ; `ppu_mask` and the CHR bank mid-load and three M2-D tests failed on
        ; a correct boundary: `ppu_mask` 0, `chr_r0` 8 against 10. That is the
        ; "`demo_redraw` indicates a REQUESTED redraw, not a completed scene"
        ; trap, reached from the other side -- `load_scene` clears
        ; `demo_redraw` at its own top, so by then it is no readiness signal
        ; either.
        ;
        ; TERMINATION, because this guard branches backwards. The guard fires
        ; only while `bt_phase` is non-zero outside a battle, and the only
        ; producer of that state is `battle_restore`, which sets `demo_redraw`
        ; in the same routine -- so the redraw branch above always runs and
        ; always reaches this line. `HostSceneReturnBoundary` asserts that
        ; coupling, so it cannot be broken silently into a spin.
        lda #BT_PHASE_OFF
        sta bt_phase

steady:
        ; ORDERING MATTERS, and Assignment 007 sections 8 and 12 are explicit
        ; about why. wait_frame comes first, so everything below runs with a
        ; whole frame of main-thread time ahead of it and the NMI consumes the
        ; result at the NEXT vertical blank.
        ;
        ; Then, in this order:
        ;   input           -> the player's intent for this frame
        ;   player_update   -> advances the step; does NOT draw
        ;   ent_update_all  -> one frame of behaviour for every ACTIVE entity
        ;   camera_update   -> follows the player's new position, clamps
        ;   stream_update   -> queues the terrain the new camera needs
        ;   camera_commit   -> publishes the camera and the scroll shadows
        ;   player_draw     -> composes OAM from the COMMITTED camera, FIRST,
        ;                      so the player holds slots 0-3 and is the last
        ;                      sprite the hardware drops on a crowded line
        ;   ent_draw_all    -> composes the entities into what is left
        ;
        ; ENTITIES UPDATE BEFORE THE CAMERA AND DRAW AFTER IT, for the same
        ; reason the player does: behaviour decides where a thing IS, and only
        ; the committed camera can say where that appears.
        ;
        ; The camera is committed BEFORE the sprite is composed, so the scroll
        ; registers the NMI writes and the OAM it uploads describe the same
        ; frame. Composing first and committing after would show the player one
        ; pixel out of place whenever the camera moved, which reads as jitter.
        jsr wait_frame

        ; ---- M1-E ANIMATED WATER: IMMEDIATELY AFTER wait_frame, AND THE
        ; ---- PLACEMENT IS THE WHOLE SAFETY ARGUMENT ----
        ; `water_tick` writes MMC3 R0, which changes the background pattern
        ; table for every subsequent PPU fetch. It must land in VERTICAL
        ; BLANK or the screen tears mid-frame.
        ;
        ; `wait_frame` returns INSIDE vblank -- measured, 104 of 104 samples,
        ; with 337 to 984 cycles remaining against the 20 cycles this call
        ; costs on an ordinary frame and 98 on an animation frame. So this is
        ; the one point in the loop where a pattern-table change is safe, and
        ; nothing is allowed between the two calls.
        ;
        ; A FIRST ATTEMPT PUT IT ABOVE `wait_frame` -- one line earlier in the
        ; source and a whole frame earlier in time, because that position is
        ; the END of the previous iteration's work. The bank-data write landed
        ; at frame cycle 3,700 to 19,200, squarely in the visible region.
        ; Measurement caught it; reading the code did not.
        ;
        ; INVARIANT 3 IS UNTOUCHED: this is the MAIN thread, the NMI still
        ; writes no MMC3 register, and the $8000/$8001 pair needs no masking
        ; because the only other writer -- `world_configure_banks` -- runs in
        ; forced blank with the NMI disabled.
        jsr water_tick

        ; ---- M2-A QUALIFICATION HOOK. ABSENT FROM THE PRODUCTION ROM ----
        ; `make probe-fixture` defines FARCALL_PROBE and links
        ; src/world/bank_probe.s; every other build assembles this to nothing
        ; and PRG bank 2 stays $FF filler. Assignment 017 section 6 asks for
        ; qualification content to be kept out of the production ROM where
        ; practical, and one conditional line in the replaceable layer is the
        ; smallest call site a banked subsystem can have.
        ;
        ; `::` ON THE SYMBOL. ca65 resolves a bare name in a directive against
        ; the CURRENT scope, and this is inside `.proc main`; a bare
        ; `.ifdef FARCALL_PROBE` would silently never fire. The same trap bit
        ; water.s and renderer.s, where it reported "Constant expression
        ; expected" instead.
        .ifdef ::FARCALL_PROBE
        ; IMPORTED HERE, NOT DECLARED IN world.inc. The shared include is
        ; production source and must not name test-only symbols; an `.import`
        ; inside the conditional keeps the reference where the conditional is.
        .import probe_tick
        jsr probe_tick
        .endif

        jsr handle_input

        ; ---- M2-E: THE STRUCTURAL SCENE-RETURN BOUNDARY (021-B §4.1, D2) ----
        ; `handle_input` can call `battle_enter`, which does not return until
        ; the battle is over. On that frame the exploration working set is
        ; STALE -- the battle owned the overlay -- and `demo_redraw` is
        ; already set, so `main_loop` is about to reconstruct everything.
        ; Simulating a frame first is work for a scene that no longer exists,
        ; and with the overlay in place it would read battle-owned bytes.
        ;
        ; `bt_phase` is non-zero only here. During a battle this loop is not
        ; running at all -- `battle_enter` owns the main thread -- and at boot
        ; the RAM clear leaves BT_PHASE_OFF. So this branch is taken on
        ; exactly one frame per battle and never otherwise, which is why the
        ; map and region selectors are UNAFFECTED: they set `demo_redraw` and
        ; leave `bt_phase` alone, and their frame runs out as it always has.
        ;
        ; PLACED AFTER `water_tick`, NOT BEFORE IT. §4.1 forbids adding work
        ; ahead of the timing-critical MMC3 R0 write, and nothing may come
        ; between `wait_frame` and `water_tick`.
        ;
        ; FOUR CYCLES AND A BRANCH, no new RAM, and `trans_pending` is
        ; untouched -- it means "a map trigger fired" and overloading it would
        ; also have left `player_update` and `interact_update` running,
        ; because its own early-out is below them.
        lda bt_phase
        bne main_loop

        jsr player_update

        ; A TRANSITION ABANDONS THE REST OF THE FRAME. player_update sets
        ; trans_pending when a trigger fired; from here on everything would
        ; be work for the map the player has just left -- entity behaviour,
        ; camera follow, queued terrain, composed OAM. Not producing it is a
        ; cheaper and more certain way to satisfy section 9 item 9 than
        ; producing it and then discarding it.
        lda trans_pending
        bne main_loop

        ; Activation maintenance BEFORE the update, so an NPC activated this
        ; frame is updated and drawn on that same frame instead of appearing
        ; one frame late. On a map whose population fits the table this is a
        ; single branch that returns immediately.
        ; interact_update NO LONGER RUNS HERE. M1-D.4-A moved it INSIDE
        ; player_update, between the trans_pending early-out and
        ; start_step_if_idle -- the only point that is both after the step
        ; has committed its metatile and before continuous movement can
        ; begin another one. From out here, a held direction had already
        ; started the next step and a buffered request could never resolve.
        jsr npc_tick
        jsr ent_update_all
        jsr camera_update
        jsr stream_update
        jsr camera_commit
        jsr ms_begin                ; open the composition: ms_count = 0
        jsr player_draw             ; the player first, so it holds slots 0-3
        jsr ent_draw_all            ; entities into what is left
        jsr ms_end                  ; park what this frame vacated, publish

        ; ---- M2-A: THE STRESS BURST, ABSENT FROM THE PRODUCTION ROM ----
        ; At the END of the frame's work, which is the only place a far call
        ; can still be running when the NMI fires. See probe_stress's header:
        ; the hook above cannot be interrupted because it runs immediately
        ; after `wait_frame` returns inside vblank.
        .ifdef ::FARCALL_PROBE
        .import probe_stress
        jsr probe_stress
        .endif

        ; ---- M2-B TEXT DEMONSTRATION HOOK. ABSENT FROM PRODUCTION ----
        ; One queued text update per frame, which is the cadence wtext.s's
        ; 84-byte-budget contract allows beside a streaming frame. At the END
        ; of the frame's work so it cannot displace anything the engine does.
        .ifdef ::WTEXT_PROBE
        .import wtp_tick
        jsr wtp_tick
        .endif

        ; ---- M2-C PARTY VERIFICATION HOOK. ABSENT FROM PRODUCTION ----
        ; A full pass every PTP_PERIOD frames and nothing on the others, so
        ; the probe cannot dominate the frame. At the END of the frame's work
        ; so it displaces nothing the engine does. §7 forbids introducing
        ; per-frame party processing into PRODUCTION without a demonstrated
        ; requirement; this hook is test-only and compiles to nothing in the
        ; production ROM.
        .ifdef ::PARTY_PROBE
        .import ptp_tick
        jsr ptp_tick
        .endif
        jmp main_loop
.endproc

; -----------------------------------------------------------------------------
; load_scene -- rebuild the whole visible scene for demo_map / demo_region.
;
; Runs in forced blank, which is why it is a scene LOAD and not a per-frame
; update: it moves about a kilobyte of VRAM, far beyond a vertical blank's
; budget. There is no wait_frame anywhere between ppu_render_off and
; ppu_render_on -- invariant 6 of CLAUDE.md -- because NMI is disabled in that
; window and nothing would ever release the wait.
; -----------------------------------------------------------------------------
.proc load_scene
        lda #0
        sta demo_redraw

        jsr ppu_render_off

        ; Banking is re-asserted on every scene load rather than assumed. It
        ; costs a handful of cycles in forced blank and it means a scene can
        ; never render from the wrong bank, which is the kind of fault that
        ; looks like corrupt artwork rather than like a banking bug.
        jsr world_configure_banks

        lda demo_map
        jsr world_load_map
        bcc map_ok
        jsr count_error
        ; A rejected map leaves the previous one loaded. Fall through and
        ; redraw it: a visibly unchanged screen is a debuggable outcome, where
        ; rendering a rejected resource would be noise.
map_ok:
        jsr apply_region
        jsr world_load_palettes
        jsr ms_load_sprite_palette

        ; ---- stacked nametables: the approved arrangement ----
        ; MMC3 $A000 = 1 pairs the nametables VERTICALLY, giving a 32 x 60 tile
        ; virtual map. docs/decisions/0003 derives why this is the only
        ; arrangement that permits four-directional pixel scrolling on 2 KiB.
        lda #MMC3_MIRROR_HORZ
        jsr mmc3_set_mirroring

        ; The player and then the camera, in that order: the camera follows the
        ; player, so the player's position must be final first.
        jsr player_init
        jsr camera_init

        ; Entities are repopulated for the NEW map. The benchmark layouts are
        ; offsets from the spawn metatile, so a slot that survived a map change
        ; would place an NPC from the village in the middle of the overworld.
        ; ent_set_state re-reads ent_state, so the reviewer's chosen population
        ; follows them from map to map.
        jsr ent_set_state
        ; ---- THEN THE DESTINATION'S OWN AUTHORED NPCs ----
        ; §10: the source map's population is replaced with the destination's
        ; during the existing scene load, so the FIRST VISIBLE destination
        ; frame already carries coherent destination NPCs. This runs before
        ; the composition below, which is what makes that true.
        ;
        ; ent_set_state still owns the BENCHMARK populations and still runs
        ; first: it clears the table through ent_init and spawns whatever the
        ; selector asks for. npc_load then fills the remaining free slots
        ; with this map's authored NPCs, so neither system needs to know
        ; about the other. At the production default -- benchmark state 0,
        ; player only -- authored NPCs get the whole table.
        jsr npc_load

        ; ---- NO INTERACTION SURVIVES A SCENE LOAD ----
        ; §10: an interaction must not dispatch against the previous map's
        ; identity or reference. Two independent things prevent it: the frame
        ; ordering (a pending transition abandons the frame before
        ; interact_update runs) and this clear, which also cancels any
        ; feedback flash still counting down -- ppu_render_on rewrites
        ; ppu_mask wholesale, so a countdown crossing a load would be
        ; counting a bit that is no longer set.
        jsr interact_clear

        ; Both physical nametables are filled here, in forced blank. Assignment
        ; 007 section 9 permits rendering-disabled bulk initialisation at scene
        ; selection and forbids using forced blank to conceal ordinary
        ; scrolling updates -- this is the former, and nothing during walking
        ; disables rendering.
        jsr stream_init
        jsr stream_prepare_scene

        ; ---- M2-B: THE FORCED-BLANK TEXT CASE. ABSENT FROM PRODUCTION ----
        ; Here and not later: `ppu_mask` is still zero, so `wtext_emit` takes
        ; its direct `ppu_write_vram` path and the queue is not involved at
        ; all. After `ppu_render_on` it would be a queued write like any
        ; other.
        .ifdef ::WTEXT_PROBE
        .import wtp_init
        jsr wtp_init
        .endif

        ; Scroll is restored explicitly. The renderer writes PPUADDR, which
        ; shares the internal address register with the scroll latches, so
        ; leaving it alone would start the frame at an arbitrary offset.
        lda #0
        sta scroll_x
        sta scroll_y

        ; Sprites come from the pattern table at PPU $1000. The background is
        ; at $0000 and is unaffected: PPUCTRL bit 3 selects the SPRITE table
        ; only. Without this the player would be drawn from background tiles
        ; and appear as fragments of scenery.
        lda ppu_ctrl
        ora #PPUCTRL_SPRTBL_1000
        sta ppu_ctrl

        ; The scroll shadows and the vertical nametable select must be right
        ; BEFORE rendering resumes, or the first frame is drawn at whatever
        ; scroll the previous scene left. Section 9 requires a valid scroll
        ; state before rendering resumes.
        jsr camera_commit

        ; ---- COMPOSE THE DESTINATION'S SPRITES BEFORE UNBLANKING ----
        ; MEASURED STALE-OAM DEFECT, Assignment 009 §4. `ppu_render_on` sets
        ; `oam_dirty` so the shadow is pushed on the first frame -- but at
        ; that moment the shadow still holds the SOURCE map's composition,
        ; because `world_main` has not reached `player_draw` yet. The first
        ; DMA after a transition carried the player sprite at the source
        ; map's screen position: OAM slot 0 at (128, 206) on the first DMA
        ; against (120, 111) on every DMA after it, with the player at the
        ; same metatile throughout. One frame of the player standing where
        ; they used to be, in the new map.
        ;
        ; Composing here fixes it with the routines that already exist and
        ; the handshake that already exists: no second DMA path, no change to
        ; the publication contract. The committed camera is correct by this
        ; point -- `camera_commit` is the line above -- so the composition is
        ; the destination's.
        jsr ms_begin
        jsr player_draw
        jsr ent_draw_all
        jsr ms_end

        ; ---- AND PUT THEM IN THE PPU's OAM, NOT JUST IN THE SHADOW ----
        ; THE COMPOSITION ABOVE WAS NOT ENOUGH, and the owner found that by
        ; playtesting: a correct shadow that has not been DMA'd is not on
        ; screen. `ppu_render_on` re-arms `oam_dirty`, but the NMI's DMA is
        ; gated on `nmi_ready` as well, which `ppu_render_off` zeroed and only
        ; `wait_frame` sets -- a whole frame AFTER rendering resumes. So the
        ; first visible frame of every scene load was still drawn from the
        ; PREVIOUS map's OAM: 12 live sprite entries displayed where 8 had
        ; been composed, the player at (176, 80) where (112, 191) was
        ; composed. One frame, 16.6 ms, on every transition.
        ;
        ; Flushing here, still inside forced blank, is safe: sprite rendering
        ; is off, so there is no OAM-corruption hazard, and the DMA's 513
        ; cycles cost nothing in a window that is not timing-critical.
        ;
        ; NOT A SECOND OAM PATH. OAM_DMA_NOW is the same macro the NMI
        ; handler expands, moving the same shadow `ms_end` just composed and
        ; consuming the same `oam_dirty` flag that is its publication
        ; interface. CLAUDE.md section 6b forbids a second way of getting
        ; sprites on screen, not a second moment at which the one way runs.
        ;
        ; Measured: 12 stale frames across six connections walked both ways
        ; over two laps before this, zero after --
        ; tools/investigate_sprite_flash.py, and
        ; EmulatedTransitionSpriteComposition asserts it.
        OAM_DMA_NOW

        ; ---- THE APPROVED PRESENTATION COMPROMISE ----
        ; PPUMASK_BG_LEFT is deliberately NOT set: the leftmost 8 pixels of the
        ; BACKGROUND are permanently blanked and show the backdrop colour. That
        ; is what hides the horizontal tile seam, and it is the only thing that
        ; can -- there is no equivalent register for any other edge.
        ; Assignment 007-A section 2 approves it. docs/decisions/0003.
        ;
        ; PPUMASK_SPR_LEFT IS still set, and that is a separate decision:
        ; background clipping and sprite clipping are independently controlled
        ; (section 8), so the player remains visible when it walks into the
        ; blanked strip at the far left of a map rather than vanishing.
        lda #(PPUMASK_BG_ON | PPUMASK_SPR_ON | PPUMASK_SPR_LEFT)
        jsr ppu_render_on
        rts
.endproc

; -----------------------------------------------------------------------------
; apply_region -- place the viewport at aligned region demo_region.
;
; Regions tile the map in viewport-sized steps, left to right then top to
; bottom. Both the step and the count come from the map's own dimensions, so a
; one-screen map has exactly one region and an oversized map has as many as it
; has room for.
;
; Every origin produced here is even, because VIEW_MT_W is 16 and VIEW_MT_H is
; 15 -- and 15 is odd, which is why the vertical step is forced even below.
; Getting that wrong would offset the attribute grid; world_set_view would
; reject it, and this routine would silently render region 0 forever.
; -----------------------------------------------------------------------------
.proc apply_region
        jsr region_counts           ; tmp4 = columns, tmp5 = rows

        ; column = demo_region mod tmp4, row = demo_region div tmp4
        lda demo_region
        ldx #0
div_loop:
        cmp tmp4
        bcc div_done
        sec
        sbc tmp4
        inx
        jmp div_loop
div_done:
        sta tmp6                    ; column index
        stx tmp7                    ; row index

        ; x = column * VIEW_MT_W. VIEW_MT_W is 16, so this is a shift.
        lda tmp6
        asl a
        asl a
        asl a
        asl a
        sta tmp0

        ; y = row * (VIEW_MT_H rounded DOWN to even). VIEW_MT_H is 15, so the
        ; step is 14: an odd step would produce odd origins on alternate rows
        ; and break attribute alignment. The cost is that consecutive vertical
        ; regions overlap by one metatile row, which for an engineering
        ; selector is a feature -- it makes the seam visible.
        lda tmp7
        sta tmp1
        lda #0
        ldx tmp1
        beq y_done
y_mul:
        clc
        adc #(VIEW_MT_H - 1)
        dex
        bne y_mul
y_done:
        tay
        lda tmp0
        jsr world_set_view
        bcc ok
        jsr count_error
        ; Fall back to the origin every valid map accepts.
        lda #0
        ldy #0
        jsr world_set_view
ok:
        rts
.endproc

; -----------------------------------------------------------------------------
; region_counts -- tmp4 = horizontal regions, tmp5 = vertical regions,
;                  tmp3 = tmp4 * tmp5 (total, saturated at 255).
;
; Derived from the loaded map rather than from a table, so it is correct for
; any map the format allows.
; -----------------------------------------------------------------------------
.proc region_counts
        ; columns = 1 + (map_width - VIEW_MT_W) / VIEW_MT_W, floor
        lda map_width
        sec
        sbc #VIEW_MT_W
        bcs h_ok
        lda #0                      ; narrower than a viewport: one region
h_ok:
        lsr a
        lsr a
        lsr a
        lsr a                       ; / 16
        clc
        adc #1
        sta tmp4

        ; rows = 1 + (map_height - VIEW_MT_H) / (VIEW_MT_H - 1), floor
        lda map_height
        sec
        sbc #VIEW_MT_H
        bcs v_ok
        lda #0
v_ok:
        ldx #0
v_loop:
        cmp #(VIEW_MT_H - 1)
        bcc v_done
        sec
        sbc #(VIEW_MT_H - 1)
        inx
        jmp v_loop
v_done:
        inx
        stx tmp5

        ; total = tmp4 * tmp5
        lda #0
        ldx tmp5
t_loop:
        clc
        adc tmp4
        dex
        bne t_loop
        sta tmp3
        rts
.endproc

; -----------------------------------------------------------------------------
; handle_input -- one frame's worth of controller handling.
; -----------------------------------------------------------------------------
.proc handle_input
        ; A ALONE IS THE PRODUCTION INTERACTION BUTTON and is not handled
        ; here at all -- interact_update reads pad1_new itself, after
        ; player_update, so that a pending transition takes priority over an
        ; interaction. See src/world/interact.s.
        ;
        ; THE DIAGNOSTIC MAP SELECTOR IS NOW `B HELD + A`, which is the
        ; gesture shape `B held + SELECT` already established for the vblank
        ; timing band: B is a press-action, so holding it does nothing on its
        ; own and the combination is unambiguous.
        ;
        ; PRESSING B FIRST DOES CYCLE THE REGION, because B's own new-press
        ; fires on the frame it goes down. That is harmless HERE and nowhere
        ; else: the map change below resets demo_region to zero, so the
        ; region advance is erased by the action that modified it. The
        ; pre-existing `B held + SELECT` gesture has the same shape without
        ; the cancellation.
        lda pad1_new
        and #PAD_A
        beq try_b
        ; ---- M2-D: SELECT HELD + A ENTERS THE BATTLE SCENE ----
        ; §5 asks for a deliberate demonstration trigger that does not
        ; conflict with existing exploration controls, and this chord is free:
        ; A alone is an interaction, B + A cycles the map, and SELECT's own
        ; handler needs a NEW SELECT press rather than a held one.
        ;
        ; ENTRY ONLY AT A COMPLETED STEP. §5 requires it: a partially
        ; completed step has a committed source metatile and an uncommitted
        ; destination, and suspending exploration there would leave the player
        ; between tiles on return. `player_step` is the same boundary
        ; `interact_update` uses.
        lda pad1
        and #PAD_SELECT
        beq not_battle
        lda player_step
        bne done_a                  ; mid-step: ignore rather than queue
        jsr battle_enter            ; runs the WHOLE battle, then returns
        rts
not_battle:

        lda pad1
        and #PAD_B
        beq done_a                  ; A without B is an interaction, not this
        lda demo_map
        clc
        adc #1
        cmp #WORLD_MAP_COUNT
        bcc store_map
        lda #0
store_map:
        sta demo_map
        lda #0
        sta demo_region             ; a new map starts at its first region
        lda #1
        sta demo_redraw
done_a:
        rts

try_b:
        lda pad1_new
        and #PAD_B
        beq try_select

        ; THE CANDIDATE-SELECTION GESTURE IS GONE. START held + B used to
        ; cycle A -> B -> B2 so the owner could compare presentations in one
        ; ROM. The owner selected Candidate B2 and the artistic decision is
        ; final, so assignment 009's final approval §3 removes the temporary
        ; comparison machinery from normal gameplay. B now does only what it
        ; always did: cycle the region.
cycle_region:
        jsr region_counts           ; tmp3 = total regions
        lda demo_region
        clc
        adc #1
        cmp tmp3
        bcc store_region
        lda #0
store_region:
        sta demo_region
        lda #1
        sta demo_redraw
        rts

try_select:
        lda pad1_new
        and #PAD_SELECT
        beq try_start

        ; SELECT cycles the benchmark population, which is what a reviewer
        ; needs to reach. The vertical-blank band is an engineer's instrument
        ; and moves to B HELD + SELECT -- B is a press-action, so holding it
        ; does nothing on its own and the gesture is unambiguous.
        lda pad1
        and #PAD_B
        beq cycle_population
        lda band_on
        eor #$01
        sta band_on
        rts

cycle_population:
        lda ent_state
        clc
        adc #1
        cmp #ENT_BENCH_STATES
        bcc store_state
        lda #0
store_state:
        sta ent_state
        jsr ent_set_state
        ; The benchmark selector clears the whole table, so the authored
        ; NPCs have to be re-instantiated or cycling populations would
        ; silently empty the map until the next scene load.
        jsr npc_load
        ; POPULATION REPLACEMENT INVALIDATES ANY PUBLISHED INTERACTION: the
        ; identity it named may no longer be in the table, and a synthetic
        ; entity's ent_def is a slot index rather than an authored identity.
        jsr interact_clear
        rts

try_start:
        lda pad1_new
        and #PAD_START
        beq done

        lda #0
        sta missed_count
        sta missed_count + 1
        sta demo_errors
        sta demo_errors + 1
        sta player_blocked
        sta player_blocked + 1
        sta ent_refused
done:
        ; The D-pad is NOT read here. player_update reads it directly, because
        ; movement needs the HELD state and a step in progress needs to see a
        ; new press in the same frame it arrives. Splitting that across two
        ; routines would mean deciding here what the player state machine is
        ; allowed to know, which is exactly the coupling this avoids.
        rts
.endproc

; -----------------------------------------------------------------------------
; count_error -- saturating increment of the rejected-operation counter.
;
; The demonstration deliberately counts rather than hides a rejection: the
; stability test asserts this stays zero, so a silent fallback would make the
; test meaningless.
; -----------------------------------------------------------------------------
.proc count_error
        inc demo_errors
        bne done
        inc demo_errors + 1
        bne done
        lda #$FF                    ; saturate rather than wrap
        sta demo_errors
        sta demo_errors + 1
done:
        rts
.endproc
