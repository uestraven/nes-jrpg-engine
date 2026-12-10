; -----------------------------------------------------------------------------
; player.s -- the player entity: state, grid movement, collision, animation.
;
; Engine-owned and reusable. Nothing here names a map, a tileset, a character
; or a place; it reads terrain through the compiled metatile tables and draws
; through whatever sprite frames the asset pipeline compiled. A game repository
; replaces the artwork and the maps, not this file.
;
; -----------------------------------------------------------------------------
; THE POSITION MODEL
;
; The player's position is LOGICAL: player_mt_x and player_mt_y are coordinates
; in the map, in metatiles, and they mean the same thing whatever the viewport
; is showing. Screen pixels are derived every frame by player_screen_pos and
; stored nowhere. Assignment 006 section 5 requires that separation, and it is
; what lets a camera be added in M1-C without touching movement or collision.
;
; A step in progress is the metatile position PLUS a pixel offset:
;
;   player_mt_x/y    the metatile the player is LEAVING FROM
;   player_off_x/y   pixels travelled into the step, 0..15
;   player_move_dir  which way the step is going
;   player_step      frames left in the step; 0 means idle
;
; The metatile coordinate updates at the END of a step, not the start. That is
; a deliberate choice with a consequence worth knowing: for the whole 8 frames
; of a step the player is "at" the metatile behind them, so a collision query
; mid-step answers about where they came from. Movement never queries mid-step
; -- a new step can only begin when player_step is 0 -- so the two never
; disagree. An M1-C feature that needs to know which metatile the player
; OCCUPIES visually (a trigger tile, say) must account for it, which is why it
; is written down here rather than left to be discovered.
;
; -----------------------------------------------------------------------------
; THE MOVEMENT MODEL
;
; Four directions, no diagonals. 16 pixels per step at 2 pixels per frame is 8
; frames per metatile, which at 60.0988 fps is 133 ms. The three constants are
; not independent: MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES must equal MT_PIXELS,
; or the player would arrive between metatiles. A test asserts that rather than
; trusting this comment.
;
; Two pixels per frame, not one or four. One would be 266 ms per metatile,
; which feels like wading. Four would be 4 frames per step and the walk cycle
; would have 2 frames per pose, which reads as a twitch. Two is also the only
; value that divides 16 into a step count that divides evenly by the 2-pose
; walk cycle.
;
; DIRECTION PRIORITY. The D-pad can report two directions at once -- a real
; controller does this constantly while rolling a thumb between directions, and
; both are electrically valid. Diagonal movement is out of scope, so one must
; win. The order is VERTICAL FIRST: up, then down, then left, then right. Any
; fixed order is arguable; what matters is that it is fixed, documented and
; tested, because an unspecified order shows up as a character that
; occasionally goes the wrong way on a diagonal press and is very hard to
; attribute later.
;
; INPUT BUFFERING. A direction pressed DURING a step is remembered in
; player_buffer and applied the moment the step completes. Without it, a player
; holding a direction through a corner has to time the release to the frame,
; which feels broken. The buffer is one direction deep and is overwritten by a
; later press, so the last thing asked for is what happens. It is cleared when
; consumed, and when the step it was buffered during is refused.
;
; A HELD direction needs no buffer: handle_input looks at the held state, not
; just at new presses, so holding a direction walks continuously.
;
; -----------------------------------------------------------------------------
; COLLISION
;
; From the compiled metatile flags, bits 6-5: 0 open, 1 solid, 2 water. A step
; is tested BEFORE it starts, against the target metatile, and refused whole --
; there is no partial movement and nothing to back out of. Refusals are counted
; in player_blocked so a test can assert that a wall was actually hit rather
; than that the player merely failed to move.
;
; WATER IS IMPASSABLE IN M1-B. The class exists separately from `solid` because
; a later milestone will want to distinguish them -- a boat, a bridge, a
; swimming state -- and the metatile data already records which is which. M1-B
; treats both as blocking and says so rather than quietly aliasing water onto
; solid, which would lose the distinction the map data carries.
;
; THE MAP EDGE blocks too, and it is checked first: a metatile coordinate
; outside the map would read whatever follows the map in ROM, which is other
; map data, and the player would walk through a wall into terrain from a
; different scene.
;
; -----------------------------------------------------------------------------
; THE CAMERA FOLLOWS THE PLAYER (M1-C)
;
; M1-B confined the player to the fixed viewport and counted a step that would
; leave it as a blocked move. That is gone: camera.s now tracks the player and
; clamps itself to the map, so the only thing bounding exploration is the map
; edge and the terrain.
;
; The player's SCREEN position is derived from the COMMITTED camera -- the one
; the NMI last gave the PPU -- and not from the live camera, because the OAM
; shadow and the scroll registers must describe the same frame. Deriving it
; from the live camera would show the player one pixel out of place on any
; frame where the camera advanced after the sprite was composed, which reads
; as jitter rather than as a logic error.
;
; References:
;   https://www.nesdev.org/wiki/PPU_OAM (read 2026-12-06)
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; player_init -- place the player at the map's declared spawn.
;
; M1-B placed the player at the centre of the fixed viewport, which was the
; right answer when the viewport was the world. With a camera there is no
; viewport to centre on, so the spawn comes from the MAP: the compiled
; init_view, reinterpreted as a spawn metatile. The camera then follows.
;
; If the centre metatile is not enterable -- it may be a building or water --
; the player is placed there anyway and simply cannot move in whichever
; directions are blocked. Searching for a free tile would be map-dependent
; behaviour in engine code, and a player standing on a wall is a visible,
; diagnosable outcome rather than a silent relocation.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc player_init
        ; ---- where, and facing which way ----
        ; THE MAP'S AUTHORED SPAWN unless a transition asked for somewhere
        ; else. `entry_valid` is consumed here, so it affects exactly one
        ; scene load: a later diagnostic map change gets the authored spawn
        ; again rather than inheriting a destination from a transition that
        ; happened minutes ago.
        lda entry_valid
        beq use_spawn

        lda entry_mt_x
        sta player_mt_x
        lda entry_mt_y
        sta player_mt_y
        lda entry_dir
        and #$03                    ; DIR_* is two bits; a corrupt record
        sta player_dir              ; cannot select outside the frame table
        sta player_move_dir
        lda #0
        sta entry_valid             ; consumed
        jmp common

use_spawn:
        lda map_init_mt_x
        sta player_mt_x
        lda map_init_mt_y
        sta player_mt_y
        lda #DIR_DOWN               ; facing the viewer, the conventional
        sta player_dir              ; resting pose for a four-way character
        sta player_move_dir

common:
        ; EVERYTHING BELOW IS WHAT SECTION 10 ASKS FOR, and it was already
        ; here: no partial step, no stale buffered direction, a known pose.
        lda #0
        sta player_off_x
        sta player_off_y
        sta player_step
        sta player_pose
        sta player_walk
        lda #DIR_NONE
        sta player_buffer

        ; SUPPRESS A TRIGGER AT THE ARRIVAL METATILE, and only there. The
        ; player may be standing on the reciprocal trigger of the transition
        ; that brought them here -- the normal case for a two-way door -- and
        ; firing it would bounce them straight back. Suppressing the one tile
        ; rather than disarming triggers wholesale is what lets the player
        ; walk directly onto an exit that happens to be adjacent.
        lda player_mt_x
        sta trans_sup_x
        lda player_mt_y
        sta trans_sup_y
        lda #1
        sta trans_sup_valid
        rts
.endproc

; -----------------------------------------------------------------------------
; player_update -- one frame of player behaviour.
;
; Order matters. Advancing a step in progress comes first, so that a step
; completing this frame frees the player to start another from the buffer in
; the same frame -- otherwise a buffered direction costs an extra frame of
; standing still at every metatile boundary, which is visible as a stutter when
; walking a long line.
;
; Clobbers A, X, Y and tmp0-tmp6.
; -----------------------------------------------------------------------------
.proc player_update
        lda #0
        sta player_arrived

        jsr advance_step

        ; ---- the transition trigger, at the logical movement boundary ----
        ; Only on the frame a step COMPLETED: offset zero, metatile
        ; committed, and no new step begun yet. A check that ran every frame
        ; would fire while the player stood still, and one that ran before
        ; `advance_step` would fire partway through a step.
        lda player_arrived
        beq no_arrival
        jsr trans_check
no_arrival:

        ; A pending transition abandons the rest of the frame. There is no
        ; point starting a step, animating, or -- in world_main -- composing
        ; OAM and queueing terrain for a map the player has just left.
        lda trans_pending
        bne leaving

        ; ---- THE MOVEMENT-COMPLETION BOUNDARY (M1-D.4-A) ----
        ; An interaction resolves HERE: after advance_step has committed the
        ; arrival metatile, after a transition has had its chance to claim
        ; the frame, and BEFORE start_step_if_idle can begin the next step.
        ;
        ; That ordering is the whole of buffered interaction. Called from
        ; main_loop -- where it used to be -- a held direction had already
        ; started the next step by the time it ran, so `player_step` was
        ; non-zero again and a buffered request could never be attempted
        ; while the player was standing. Continuous movement swallowed every
        ; one.
        ;
        ; NOTHING ABOUT MOVEMENT CHANGES: no step is cancelled or shortened,
        ; the speed and step length are untouched, directional buffering is
        ; untouched, and no lock is taken. A resolved interaction does NOT
        ; suppress the step below -- assignment 012-A §5 permits that
        ; priority and does not require it, and declining it keeps
        ; continuous movement uninterrupted. When the target is a solid NPC,
        ; start_step_if_idle's own collision check stops the player anyway.
        jsr interact_update

        jsr start_step_if_idle
        jmp advance_animation
leaving:
        rts
.endproc

; -----------------------------------------------------------------------------
; player_draw -- compose the player's metasprite. Call AFTER camera_commit.
;
; Split out from player_update in M1-C so the demo can commit the camera
; between advancing the player and drawing it. The sprite's position is derived
; from the committed camera, so the two must happen in that order.
; -----------------------------------------------------------------------------
.proc player_draw
        jmp draw_player
.endproc

; -----------------------------------------------------------------------------
; advance_step -- move 2 pixels if a step is in progress, and finish it.
; -----------------------------------------------------------------------------
.proc advance_step
        lda player_step
        bne :+
        rts                         ; idle
:
        ; ---- advance the pixel offset in the direction of travel ----
        lda player_move_dir
        cmp #DIR_UP
        beq up
        cmp #DIR_DOWN
        beq down
        cmp #DIR_LEFT
        beq left

        ; right
        lda player_off_x
        clc
        adc #MOVE_PX_PER_FRAME
        sta player_off_x
        jmp tick

left:
        lda player_off_x
        sec
        sbc #MOVE_PX_PER_FRAME
        sta player_off_x
        jmp tick

down:
        lda player_off_y
        clc
        adc #MOVE_PX_PER_FRAME
        sta player_off_y
        jmp tick

up:
        lda player_off_y
        sec
        sbc #MOVE_PX_PER_FRAME
        sta player_off_y

tick:
        dec player_step
        bne done                    ; still travelling

        ; THE STEP COMPLETED. `player_arrived` is set so the caller can
        ; evaluate a transition trigger at a point where the position is
        ; integral -- offset zero, metatile committed. It is the only
        ; well-defined movement boundary there is, and section 8 requires the
        ; trigger be evaluated at one.
        lda #1
        sta player_arrived

        ; ---- the step has completed: commit the metatile coordinate ----
        ; The offset returns to zero and the logical position moves by one
        ; metatile. Doing it in this order means the derived screen position is
        ; continuous across the boundary: mt+1 with offset 0 is the same pixel
        ; as mt with offset 16.
        lda #0
        sta player_off_x
        sta player_off_y

        lda player_move_dir
        cmp #DIR_UP
        beq fin_up
        cmp #DIR_DOWN
        beq fin_down
        cmp #DIR_LEFT
        beq fin_left
        inc player_mt_x
        rts
fin_left:
        dec player_mt_x
        rts
fin_down:
        inc player_mt_y
        rts
fin_up:
        dec player_mt_y
        rts
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; start_step_if_idle -- begin a step from held input or the buffer.
; -----------------------------------------------------------------------------
.proc start_step_if_idle
        lda player_step
        beq idle
        ; A step is in progress. Record any newly pressed direction so it can
        ; be applied the instant the step ends.
        jsr direction_from_new
        cmp #DIR_NONE
        beq no_buffer
        sta player_buffer
no_buffer:
        rts

idle:
        ; A held direction wins over a stale buffered one: the buffer exists to
        ; cover the gap between a press and the end of a step, not to override
        ; what the player is asking for right now.
        jsr direction_from_held
        cmp #DIR_NONE
        bne have_dir

        lda player_buffer
        cmp #DIR_NONE
        beq nothing
        ; Consume the buffer whether or not the step succeeds. A buffered
        ; direction that survived a refusal would retry against the same wall
        ; every frame, which looks like the controller is stuck.
        ldx #DIR_NONE
        stx player_buffer

have_dir:
        jmp player_try_step

nothing:
        rts
.endproc

; -----------------------------------------------------------------------------
; player_try_step -- attempt a step in direction A.
;
; Turns the player to face A whether or not the step is possible, which is how
; a four-direction character is expected to behave: facing a wall is a visible
; acknowledgement of the press, and it is what lets a player line up with a
; doorway before walking into it.
;
; Returns carry CLEAR if the step started, SET if it was refused.
; Clobbers A, X, Y, ptr, tmp0-tmp3.
; -----------------------------------------------------------------------------
.proc player_try_step
        sta player_dir

        jsr target_metatile         ; tmp0 = target X, tmp1 = target Y, or C set
        bcs refuse

        jsr player_can_enter         ; tmp0, tmp1 -> carry clear if enterable
        bcs refuse

        ; ---- entity occupancy (M1-D.3) ----
        ; AFTER terrain, deliberately. Terrain is a static map lookup; this is
        ; a scan of the entity table, so asking it second means a step into a
        ; wall never pays for it.
        ;
        ; This refusal joins the existing one below, which is the point of
        ; hooking here: player_dir was already assigned at the top of the
        ; routine, so the player faces what blocked them, and the refusal path
        ; starts no step and leaves no partial state to unwind. Nothing about
        ; the accepted movement or input contract changes -- a held direction
        ; re-enters this routine from start_step_if_idle on every idle frame,
        ; so movement resumes automatically on the frame the tile is released,
        ; with no need to release and re-press.
        jsr player_tile_free
        bcc clear
        OCC_COUNT occ_player_blk    ; occupancy ALONE. player_blocked below has
                                    ; always counted terrain refusals too, and
                                    ; conflating the two would make walking
                                    ; into a wall indistinguishable from
                                    ; walking into an NPC
        jmp refuse
clear:

        lda player_dir
        sta player_move_dir
        lda #MOVE_STEP_FRAMES
        sta player_step
        lda #0
        sta player_off_x
        sta player_off_y
        ; Start the walk cycle on a step pose immediately. Leaving it on
        ; POSE_STAND for the first few frames makes a single step look like a
        ; slide, because the character would be mid-metatile in a standing pose.
        lda #POSE_STEP_A
        sta player_pose
        lda #WALK_FRAMES
        sta player_walk

        ; Take the first two pixels NOW, in the frame the step starts.
        ; player_update advances a running step before it starts a new one, so
        ; without this a step would cost nine frames: one to begin and eight to
        ; travel. That extra frame is a visible hitch at every metatile
        ; boundary when walking a straight line, and it would make the measured
        ; step length disagree with MOVE_STEP_FRAMES.
        jsr advance_step
        clc
        rts

refuse:
        inc player_blocked
        bne :+
        inc player_blocked + 1
        bne :+
        lda #$FF                    ; saturate rather than wrap
        sta player_blocked
        sta player_blocked + 1
:       lda #POSE_STAND
        sta player_pose
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; target_metatile -- the metatile one step from the player in player_dir.
;
; Returns tmp0 = X, tmp1 = Y, carry CLEAR. Carry SET means the step leaves the
; map or leaves the fixed viewport, and tmp0/tmp1 are then meaningless.
;
; The two checks are separate because they fail for different reasons: the map
; edge is permanent, the viewport edge is an M1-B limitation that M1-C removes.
; -----------------------------------------------------------------------------
.proc target_metatile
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

        ; right
        inc tmp0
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
        beq off_map                 ; row 0
        dec tmp1

bounds:
        ; ---- inside the map? ----
        lda tmp0
        cmp map_width
        bcs off_map
        lda tmp1
        cmp map_height
        bcs off_map

        ; M1-B confined the player to the fixed viewport here. M1-C removes
        ; that -- Assignment 007 section 8 -- because the camera now follows
        ; the player and there is no viewport to be confined to. The MAP
        ; boundary check above stays, and it is the only thing that bounds
        ; exploration.
        clc
        rts

off_map:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; player_terrain_at -- the metatile flags byte at (tmp0, tmp1).
;
; Reads the map row table in window B and the metatile flags in window A, the
; same way the renderer does. The caller is responsible for the coordinates
; being inside the map; target_metatile has already checked when this is called
; from movement.
;
; Returns A = the flags byte. Clobbers A, X, Y, ptr.
; -----------------------------------------------------------------------------
.proc player_terrain_at
        ; row_ptr = map_rows_ptr[tmp1]
        lda tmp1
        asl a                       ; 16-bit entries
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        sta tmp2
        iny
        lda (ptr), y
        sta tmp3

        ; metatile index = row[tmp0]
        lda tmp2
        sta ptr
        lda tmp3
        sta ptr + 1
        ldy tmp0
        lda (ptr), y

        ; flags = mt_flags[index]
        tay
        lda mt_flags, y
        rts
.endproc

; -----------------------------------------------------------------------------
; player_can_enter -- may the player stand on the metatile at (tmp0, tmp1)?
;
; Returns carry CLEAR if enterable, SET if blocked. Clobbers A, X, Y, ptr,
; tmp2, tmp3.
; -----------------------------------------------------------------------------
.proc player_can_enter
        jsr player_terrain_at
        mt_collision                ; world.inc -- the shared contract
        beq open                    ; COLL_OPEN is 0, so this is the fast path
        ; Everything else blocks in M1-B, including COLL_WATER. The class is
        ; kept distinct in the map data for a later milestone; see the header.
        sec
        rts
open:
        clc
        rts
.endproc

; -----------------------------------------------------------------------------
; direction_from_bits -- a controller button mask to a direction.
;
; THE PRIORITY ORDER IS HERE AND NOWHERE ELSE: up, down, left, right. A D-pad
; can report two directions at once and diagonals are out of scope, so one has
; to win; what matters is that the choice is in one place, documented and
; tested, rather than emerging from the order of some chain of branches.
;
; Returns A = DIR_UP / DIR_DOWN / DIR_LEFT / DIR_RIGHT, or DIR_NONE.
; Clobbers A, tmp0.
; -----------------------------------------------------------------------------
.proc direction_from_bits
        sta tmp0
        and #PAD_UP
        bne is_up
        lda tmp0
        and #PAD_DOWN
        bne is_down
        lda tmp0
        and #PAD_LEFT
        bne is_left
        lda tmp0
        and #PAD_RIGHT
        bne is_right
        lda #DIR_NONE
        rts
is_up:
        lda #DIR_UP
        rts
is_down:
        lda #DIR_DOWN
        rts
is_left:
        lda #DIR_LEFT
        rts
is_right:
        lda #DIR_RIGHT
        rts
.endproc

; Held buttons drive continuous walking; newly pressed buttons are what gets
; buffered during a step. Two entry points so the distinction is visible at
; every call site.
.proc direction_from_held
        lda pad1
        jmp direction_from_bits
.endproc

.proc direction_from_new
        lda pad1_new
        jmp direction_from_bits
.endproc

; -----------------------------------------------------------------------------
; advance_animation -- pick the pose for this frame.
;
; Standing still is POSE_STAND. Walking alternates POSE_STEP_A and POSE_STEP_B
; every WALK_FRAMES frames, which is twice per step. The timer is not reset
; between steps, so walking several metatiles in a line produces a continuous
; cycle rather than restarting the same foot at every boundary.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc advance_animation
        lda player_step
        bne walking

        lda #POSE_STAND
        sta player_pose
        rts

walking:
        dec player_walk
        bne done
        lda #WALK_FRAMES
        sta player_walk
        ; Alternate between the two step poses. POSE_STEP_A is 1 and
        ; POSE_STEP_B is 2, so toggling is an exclusive-or with 3.
        lda player_pose
        eor #(POSE_STEP_A ^ POSE_STEP_B)
        sta player_pose
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; player_screen_pos -- where the player is on screen THIS frame.
;
; Returns tmp0 = screen X, tmp1 = screen Y in pixels, carry CLEAR; carry SET
; means the player is off screen and must not be drawn.
;
; This is the ONLY place a screen coordinate exists, and it is recomputed every
; frame from the logical position and the COMMITTED camera. Nothing stores it.
;
; THE SUBTRACTION IS 16-BIT AND SIGNED, which M1-B's was not and could not be:
; M1-B's player was confined to a fixed viewport, so its offset from the origin
; was 0..15 metatiles by construction and 8-bit arithmetic sufficed. With a
; camera there is no such guarantee -- the player can be anywhere in a 4,095
; pixel world and the camera anywhere else -- so the difference is computed as
; a signed 16-bit value and range-checked.
;
; Assignment 007 section 8 is explicit about why: an unsigned 8-bit subtraction
; that borrowed would wrap, and the sprite would appear on the opposite side of
; the screen. The borrow is tested instead.
;
; Clobbers A, tmp0, tmp1, tmp2, tmp3.
; -----------------------------------------------------------------------------
.proc player_screen_pos
        ; ---- player world pixel X - cam_shown_x ----
        lda player_mt_x
        sta tmp2
        lda #0
        sta tmp3
        ldx #4
:       asl tmp2
        rol tmp3
        dex
        bne :-
        ; The offset is SIGNED; see camera.s for why adding it unsigned is
        ; wrong by 256 and why M1-B's 8-bit arithmetic hid that.
        lda player_off_x
        bpl sx_positive
        clc
        adc tmp2
        sta tmp2
        lda tmp3
        adc #$FF
        sta tmp3
        jmp sx_done
sx_positive:
        clc
        adc tmp2
        sta tmp2
        lda tmp3
        adc #0
        sta tmp3
sx_done:
        lda tmp2
        sec
        sbc cam_shown_x
        sta tmp0
        lda tmp3
        sbc cam_shown_x + 1
        bne outside                 ; high byte non-zero: negative, or >= 256

        ; ---- player world pixel Y - cam_shown_y ----
        lda player_mt_y
        sta tmp2
        lda #0
        sta tmp3
        ldx #4
:       asl tmp2
        rol tmp3
        dex
        bne :-
        lda player_off_y
        bpl sy_positive
        clc
        adc tmp2
        sta tmp2
        lda tmp3
        adc #$FF
        sta tmp3
        jmp sy_done
sy_positive:
        clc
        adc tmp2
        sta tmp2
        lda tmp3
        adc #0
        sta tmp3
sy_done:
        lda tmp2
        sec
        sbc cam_shown_y
        sta tmp1
        lda tmp3
        sbc cam_shown_y + 1
        bne outside

        ; Y must also be inside the 240-line picture; X cannot exceed 255
        ; because the high byte was checked to be zero.
        lda tmp1
        cmp #SCREEN_PIXELS_Y
        bcs outside

        clc
        rts
outside:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; draw_player -- compose the player's metasprite for this frame.
;
; The frame index is facing * SPR_POSE_COUNT + pose, which is the order the
; asset pipeline emits and refuses to emit any other way. The first tile of the
; frame comes from the compiled table rather than being computed, so a resource
; set that packs frames differently needs no engine change.
;
; Clobbers A, X, Y and tmp0-tmp6.
; -----------------------------------------------------------------------------
.proc draw_player
        ; A PURE PRODUCER since 008-B. ms_begin and ms_end moved to world_main,
        ; because the selective park in ms_end has to run after EVERY producer
        ; and this routine cannot know what ent_draw_all is about to add.
        ; metasprite.s documents the lifecycle.
        jsr player_screen_pos
        bcs offscreen               ; nothing to draw; the buffer is parked

        ; ---- frame = dir * SPR_POSE_COUNT + pose ----
        ; SPR_POSE_COUNT is 3, so this is dir * 2 + dir, which is two adds and
        ; no multiply routine.
        lda player_dir
        asl a
        clc
        adc player_dir
        clc
        adc player_pose
        tay
        lda player_frame_tile, y
        sta tmp2

        lda #OAM_ATTR_PAL0
        sta tmp3
        jsr ms_draw_16x16

offscreen:
        rts
.endproc

; -----------------------------------------------------------------------------
; trans_check -- is the player standing on a transition trigger?
;
; Called from player_update on the frame a step COMPLETED, so player_mt_x and
; player_mt_y are the new logical metatile and player_off_x/y are zero.
;
; On a match: fills entry_mt_x, entry_mt_y, entry_dir, sets demo_map to the
; destination, sets demo_redraw and trans_pending, and clears trans_armed.
; The actual scene change is performed by world_main at the top of the next
; iteration, through the scene loader that already exists.
;
; THE SCAN IS LINEAR over this map's own list, which is what Assignment 009
; section 7 asks for: a handful of connections per map, tested once per
; completed step. No index, no RAM copy, no map-specific branching. Section 15
; measures what it costs; an index would need measurement to justify.
;
; THE RE-ARM RULE lives here too, and it is the whole of the reciprocal-loop
; protection:
;
;   * a trigger fires only while trans_armed is set;
;   * firing clears it;
;   * completing a step onto a metatile that is NOT a trigger sets it.
;
; So the player arrives disarmed -- typically standing on the door they came
; through -- and must step off it before any trigger can fire. Holding the
; direction button through a transition is therefore safe: the first step on
; the destination is ordinary, and it re-arms only if it lands somewhere that
; is not itself a trigger.
;
; Clobbers A, X, Y, tmp0, tmp1, ptr.
; -----------------------------------------------------------------------------
.proc trans_check
        ; ---- clear the suppression once the player is somewhere else ----
        ; Done first, and unconditionally, so a trigger reached on the same
        ; frame the player leaves the suppressed tile is evaluated normally.
        lda trans_sup_valid
        beq have_scan
        lda player_mt_x
        cmp trans_sup_x
        bne moved_off
        lda player_mt_y
        cmp trans_sup_y
        beq have_scan               ; still standing on it
moved_off:
        lda #0
        sta trans_sup_valid

have_scan:
        lda map_trans_count
        beq done                    ; this map has no connections at all

        ; ptr = the transition list, in window B.
        lda map_trans_ptr
        sta ptr
        lda map_trans_ptr + 1
        sta ptr + 1

        ; tmp0 is the BASE OFFSET of the record under test; Y only ever
        ; indexes within that record. The first version kept the running
        ; offset in Y and undid the compare's `iny` with an `and #$FE`, which
        ; is obscure and wrong for odd record sizes.
        lda #0
        sta tmp0
        ldx #0                      ; record index

scan:
        ldy tmp0
        lda (ptr), y                ; TRANS_OFF_AT_X
        cmp player_mt_x
        bne next
        iny                         ; TRANS_OFF_AT_Y
        lda (ptr), y
        cmp player_mt_y
        beq found
next:
        lda tmp0
        clc
        adc #TRANSITION_BYTES
        sta tmp0
        inx
        cpx map_trans_count
        bcc scan
done:
        rts

found:
        ; A trigger, and tmp0 is its base offset. If the suppression is still
        ; live the player has not left the tile they arrived on, so this is
        ; the door they came through and it does nothing.
        lda trans_sup_valid
        bne done

        ; ---- READ THE DESTINATION INTO SCRATCH, COMMIT NOTHING YET ----
        ; The four destination fields are copied out of the record FIRST, so
        ; that validation can clobber `ptr` -- which it must, to reach the
        ; destination map's own header -- without losing the record walk.
        ; Nothing observable is written until the destination is known good.
        ldy tmp0
        iny
        iny                         ; TRANS_OFF_TO_MAP
        lda (ptr), y
        sta tmp2
        iny                         ; TRANS_OFF_TO_X
        lda (ptr), y
        sta tmp3
        iny                         ; TRANS_OFF_TO_Y
        lda (ptr), y
        sta tmp4
        iny                         ; TRANS_OFF_TO_DIR
        lda (ptr), y
        sta tmp5

        jsr trans_validate
        bcc commit

        ; ---- REJECTED: CHANGE NOTHING ----
        ; The source map, the player, the camera and the presentation are all
        ; untouched, so the player simply stands on the trigger. The refusal
        ; is counted because a malformed resource is an engine fault, not a
        ; gameplay event, and a silent refusal would be indistinguishable
        ; from a door that does nothing.
        jsr count_error
        rts

commit:
        lda tmp2
        sta demo_map

        ; ---- A NEW MAP STARTS AT ITS FIRST REGION ----
        ; The diagnostic A button already does this and says the same thing;
        ; a walked transition did not, and that was a real defect found by the
        ; 18,100-frame authentic stress run rather than by any targeted test.
        ;
        ; `demo_region` is an index into the destination's aligned viewport
        ; grid, and the stress run cycles it with B. Arriving in a map with
        ; FEWER regions than the index left over from the previous map made
        ; `apply_region` compute an origin outside the destination, so
        ; `world_set_view` rejected it: one engine error and a blank middle
        ; row, 4,200 frames in.
        lda #0
        sta demo_region

        lda tmp3
        sta entry_mt_x
        lda tmp4
        sta entry_mt_y
        lda tmp5
        sta entry_dir

        lda #1
        sta entry_valid
        sta demo_redraw
        sta trans_pending
        sta trans_was_walk          ; a walked transition, so it gets the
        rts                         ; approved presentation
.endproc

; -----------------------------------------------------------------------------
; trans_validate -- is the destination in tmp2 (map id), tmp3 (entry x),
;                   tmp4 (entry y), tmp5 (facing) one this engine can enter?
;
; Returns carry CLEAR if the destination is good, SET to refuse it.
; Clobbers A, X, Y, ptr, tmp0, tmp1. tmp2-tmp5 are READ ONLY.
;
; WHY THIS EXISTS. `trans_check` used to write `demo_map`, `entry_*` and
; `entry_valid` straight out of the record. `world_load_map` does validate --
; it refuses an unknown id, a bad magic or an unsupported version, and commits
; no state when it refuses -- and `load_scene` then redraws the map that is
; still loaded, which is coherent on its own.
;
; What was NOT coherent is the player. `entry_valid` had already been set, so
; `player_init` consumed the record's entry coordinates and placed the player
; at them IN THE MAP THAT WAS STILL LOADED -- a position never checked against
; that map's bounds or its collision data. A malformed destination therefore
; applied its player placement to the source scene: the destination partially
; applied, which is exactly what the validation contract forbids. The fade ran
; too, presenting a transition that had not happened.
;
; So the fix is to check the destination BEFORE anything is committed, and the
; checks are the ones the contract names: map identity, supported format,
; entry coordinates, facing, and walkability of the entry metatile.
;
; REUSES THE EXISTING MECHANISMS rather than inventing parallel ones: the same
; `world_map_table`, the same MAP_OFF_* header offsets and magic/version
; constants `world_load_map` checks, the same `mt_flags` table and the same
; `mt_collision` macro the player's own collision query uses. It is not a
; transactional loader and it does not checksum anything -- a deliberately
; corrupted ROM can still defeat it, which section 1 excludes from scope.
;
; NO NEW PERSISTENT RAM: tmp0-tmp5 and ptr are main-thread scratch, and
; `trans_check` owns them for the duration of the call.
; -----------------------------------------------------------------------------
.proc trans_validate
        ; ---- 1. the map id must name a map that exists ----
        lda tmp2
        cmp #WORLD_MAP_COUNT
        bcs refuse

        ; ---- ptr = world_map_table[id] ----
        asl a                       ; 16-bit entries
        tax
        lda world_map_table, x
        sta ptr
        lda world_map_table + 1, x
        sta ptr + 1

        ; ---- 2. it must be a map, of a format this engine implements ----
        ; The same three checks `world_load_map` makes, and in the same order:
        ; believe no other field until the header identifies itself.
        ldy #MAP_OFF_MAGIC
        lda (ptr), y
        cmp #MAP_MAGIC0
        bne refuse
        iny
        lda (ptr), y
        cmp #MAP_MAGIC1
        bne refuse
        ldy #MAP_OFF_VERSION
        lda (ptr), y
        cmp #WORLD_MAP_VERSION
        bne refuse

        ; ---- 3. the entry coordinate must be inside THAT map ----
        ldy #MAP_OFF_WIDTH
        lda (ptr), y
        sta tmp0                    ; destination width, in metatiles
        cmp tmp3
        beq refuse                  ; x == width is outside
        bcc refuse                  ; x > width
        ldy #MAP_OFF_HEIGHT
        lda (ptr), y
        sta tmp1                    ; destination height
        cmp tmp4
        beq refuse
        bcc refuse

        ; ---- 4. the facing must be a direction ----
        lda tmp5
        cmp #(DIR_RIGHT + 1)
        bcs refuse

        ; ---- 5. the entry metatile must be one the player can stand on ----
        ; The destination's row table, then the row, then the metatile index,
        ; then its collision class -- the same decode `player_terrain_at`
        ; performs, against the destination's header rather than the loaded
        ; map's `map_rows_ptr`, because the destination is not loaded yet.
        ldy #MAP_OFF_ROWS
        lda (ptr), y
        sta tmp0
        iny
        lda (ptr), y
        sta tmp1
        lda tmp0
        sta ptr
        lda tmp1
        sta ptr + 1

        ; row pointer = rows[y], 16-bit entries
        lda tmp4
        asl a
        tay
        lda (ptr), y
        sta tmp0
        iny
        lda (ptr), y
        sta tmp1
        lda tmp0
        sta ptr
        lda tmp1
        sta ptr + 1

        ; metatile index = row[x], then its flags
        ldy tmp3
        lda (ptr), y
        tay
        lda mt_flags, y
        mt_collision                ; world.inc -- the shared contract
        bne refuse                  ; COLL_OPEN is 0; anything else blocks
        clc
        rts
refuse:
        sec
        rts
.endproc
