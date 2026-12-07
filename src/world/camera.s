; -----------------------------------------------------------------------------
; camera.s -- the world camera. M1-C.
;
; Engine-owned and reusable: nothing here names a map, a tile or a character.
;
; -----------------------------------------------------------------------------
; WHAT THE CAMERA IS
;
; cam_x and cam_y are the WORLD PIXEL position of the screen's top-left corner.
; They are 16-bit, they move one pixel at a time, and they are independent of
; the player's coordinates -- Assignment 007 section 7 requires that
; separation, and it is what lets the player be clamped by terrain while the
; camera is clamped by the map edge.
;
; THE FOUR SPACES are listed in ram_world.s. The two this file converts between
; are WORLD and CAMERA; stream.s owns the conversion to PHYSICAL nametable
; addresses and player.s derives SCREEN positions.
;
; -----------------------------------------------------------------------------
; TRACKING
;
; The camera targets the player's centre:
;
;   target = player_world_pixel - CAM_CENTRE
;
; and is then clamped to the map. CAM_CENTRE_X is 120 rather than 128 because
; the player metasprite is 16 pixels wide and its centre is 8 pixels from its
; top-left; the same correction applies vertically.
;
; The camera is assigned, not eased. Assignment 007 section 7 forbids inertia,
; cinematic easing, shake and dead zones unless the basic contract needs them,
; and it does not: the player moves one pixel per frame, so an assigned camera
; already moves one pixel per frame. Adding a filter would make it move less
; than that and introduce the drift it was supposed to avoid.
;
; CONSEQUENCES OF ASSIGNMENT, all of which are the required behaviour:
;   * the camera is stable when the player is idle, because the target does not
;     change;
;   * it is stable when movement is blocked, for the same reason -- a refused
;     step does not move the player;
;   * it reverses cleanly, because there is no stored velocity to unwind;
;   * near a map edge it stops while the player keeps going, so the player
;     naturally leaves the centre of the screen rather than the view sliding
;     past the map boundary.
;
; -----------------------------------------------------------------------------
; CLAMPING, AND MAPS SMALLER THAN THE SCREEN
;
; cam_max_x is map_pixel_width - 256, and cam_max_y is map_pixel_height - 240.
; When a map is NARROWER or SHORTER than the screen that subtraction is
; negative, and the answer is that the camera does not move on that axis at
; all: cam_max is zero and the camera sits at zero. Section 7 asks for maps
; smaller than, equal to and larger than the playfield; equal gives
; cam_max = 0 by the same arithmetic, with no special case.
;
; The map's own terrain still bounds the player, so a map smaller than the
; screen shows its edge against whatever the nametable holds beyond it. That is
; a content decision, not an engine one -- a game that wants a border draws one.
;
; -----------------------------------------------------------------------------
; THE COMMITTED CAMERA
;
; cam_shown_x/cam_shown_y are what the NMI last gave the PPU. Sprite positions
; are derived from the COMMITTED camera, not the live one, because the OAM
; shadow and the scroll registers must describe the same frame -- Assignment
; 007 sections 8 and 12. Without it, a frame in which the camera advanced after
; the sprite was composed would show the player one pixel out of place, which
; reads as jitter.
;
; References:
;   https://www.nesdev.org/wiki/PPU_scrolling (read 2026-12-07)
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; camera_limits -- recompute the clamp limits from the loaded map.
;
; Called once per scene load. map_width and map_height are in metatiles, so the
; map is map_width * 16 pixels wide; the limit is that minus the screen, floored
; at zero.
;
;   cam_max_x = max(0, map_width * 16 - 256)
;   cam_max_y = max(0, map_height * 16 - 240)
;
; map_width is a byte, so map_width * 16 needs 12 bits and is computed as a
; 16-bit shift rather than in 8-bit arithmetic that would wrap at metatile 16.
;
; Clobbers A, X, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc camera_limits
        ; ---- tmp0/tmp1 = map_width * 16 ----
        lda map_width
        sta tmp0
        lda #0
        sta tmp1
        ldx #4
:       asl tmp0
        rol tmp1
        dex
        bne :-

        ; ---- cam_max_x = that - 256, floored at 0 ----
        ; Subtracting 256 is subtracting 1 from the high byte, so the low byte
        ; is unchanged and a borrow means the map is narrower than the screen.
        lda tmp1
        beq narrow_x                ; high byte 0: width <= 255, narrower
        sec
        sbc #1
        sta cam_max_x + 1
        lda tmp0
        sta cam_max_x
        jmp height
narrow_x:
        lda #0
        sta cam_max_x
        sta cam_max_x + 1

height:
        ; ---- tmp0/tmp1 = map_height * 16 ----
        lda map_height
        sta tmp0
        lda #0
        sta tmp1
        ldx #4
:       asl tmp0
        rol tmp1
        dex
        bne :-

        ; ---- cam_max_y = that - 240, floored at 0 ----
        lda tmp0
        sec
        sbc #<SCREEN_PIXELS_Y
        sta cam_max_y
        lda tmp1
        sbc #>SCREEN_PIXELS_Y
        sta cam_max_y + 1
        bcs done                    ; no borrow: the result is non-negative
        lda #0
        sta cam_max_y
        sta cam_max_y + 1
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; camera_init -- place the camera for a freshly loaded scene.
;
; Runs after the player has been placed, because the camera follows the player
; rather than the reverse. Leaves cam_shown equal to cam, so the first frame's
; sprites are derived from the same position the first scroll write uses.
;
; Clobbers A, X, Y, tmp0-tmp3.
; -----------------------------------------------------------------------------
.proc camera_init
        jsr camera_limits
        jsr camera_update
        jmp camera_commit
.endproc

; -----------------------------------------------------------------------------
; camera_update -- follow the player, then clamp. One frame.
;
; Clobbers A, X, Y, tmp0-tmp3.
; -----------------------------------------------------------------------------
.proc camera_update
        ; ---- horizontal ----
        ; tmp0/tmp1 = player world pixel X = player_mt_x * 16 + player_off_x
        lda player_mt_x
        sta tmp0
        lda #0
        sta tmp1
        ldx #4
:       asl tmp0
        rol tmp1
        dex
        bne :-
        ; ---- add the SIGNED step offset ----
        ; player_off_x is two's complement in one byte: travelling left or up
        ; it holds -1 to -15, stored as $FF down to $F1. Adding it as an
        ; UNSIGNED byte adds 241 to 255 instead of subtracting 1 to 15, which
        ; is wrong by exactly 256 -- and in 16-bit arithmetic that error is
        ; real rather than absorbed.
        ;
        ; M1-B could not see this. Its screen position was 8-bit, so
        ; (mt - view) * 16 + 252 wrapped modulo 256 to the same value as
        ; - 4 and the sprite landed in the right place by accident. The camera
        ; is 16-bit, so the moment the player walked left cam_x jumped 256
        ; pixels and the streamer fetched terrain from a screen away.
        lda player_off_x
        bpl add_x_positive
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #$FF                    ; sign extension of a negative byte
        sta tmp1
        jmp x_added
add_x_positive:
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
x_added:

        ; target = that - CAM_CENTRE_X, as a SIGNED 16-bit value. A negative
        ; target means the player is nearer the left edge than half a screen,
        ; and the camera belongs at zero. Testing the borrow is what keeps this
        ; from wrapping to 65,41x and scrolling to the far side of the map.
        lda tmp0
        sec
        sbc #CAM_CENTRE_X
        sta tmp2
        lda tmp1
        sbc #0
        sta tmp3
        bcc clamp_x_low             ; borrowed: target is negative

        ; clamp high: target > cam_max_x ?
        lda cam_max_x + 1
        cmp tmp3
        bcc clamp_x_high            ; max < target
        bne store_x                 ; max > target
        lda cam_max_x
        cmp tmp2
        bcs store_x                 ; max >= target
clamp_x_high:
        lda cam_max_x
        sta cam_x
        lda cam_max_x + 1
        sta cam_x + 1
        jmp vertical
clamp_x_low:
        lda #0
        sta cam_x
        sta cam_x + 1
        jmp vertical
store_x:
        lda tmp2
        sta cam_x
        lda tmp3
        sta cam_x + 1

vertical:
        ; tmp0/tmp1 = player world pixel Y
        lda player_mt_y
        sta tmp0
        lda #0
        sta tmp1
        ldx #4
:       asl tmp0
        rol tmp1
        dex
        bne :-
        ; the signed offset again, vertically
        lda player_off_y
        bpl add_y_positive
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #$FF
        sta tmp1
        jmp y_added
add_y_positive:
        clc
        adc tmp0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
y_added:

        lda tmp0
        sec
        sbc #CAM_CENTRE_Y
        sta tmp2
        lda tmp1
        sbc #0
        sta tmp3
        bcc clamp_y_low

        lda cam_max_y + 1
        cmp tmp3
        bcc clamp_y_high
        bne store_y
        lda cam_max_y
        cmp tmp2
        bcs store_y
clamp_y_high:
        lda cam_max_y
        sta cam_y
        lda cam_max_y + 1
        sta cam_y + 1
        rts
clamp_y_low:
        lda #0
        sta cam_y
        sta cam_y + 1
        rts
store_y:
        lda tmp2
        sta cam_y
        lda tmp3
        sta cam_y + 1
        rts
.endproc

; -----------------------------------------------------------------------------
; camera_commit -- publish the camera for this frame.
;
; Copies cam into cam_shown and derives the PPU scroll shadows the NMI writes.
; Everything that must agree about "where the screen is" for one frame reads
; cam_shown, so this is the single point at which a frame's camera becomes
; final.
;
; THE VERTICAL NAMETABLE SELECT. The virtual map is 60 tile rows -- 480 pixels
; -- across two stacked nametables, and PPUSCROLL only expresses 0-239. The
; ninth bit of the Y scroll is PPUCTRL bit 1:
;
;   cam_y mod 480 < 240  ->  scroll_y = that,       PPUCTRL bit 1 = 0
;   cam_y mod 480 >= 240 ->  scroll_y = that - 240, PPUCTRL bit 1 = 1
;
; Values of 240-255 in PPUSCROLL are not a legal Y scroll -- the reference
; notes they read as negative -- and the subtraction above never produces one.
;
; The horizontal select is NOT touched: coarse X wrapping toggles address bit
; 10, which this mirroring ignores, so there is no second nametable to select
; horizontally and cam_x mod 256 is the whole scroll.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc camera_commit
        lda cam_x
        sta cam_shown_x
        lda cam_x + 1
        sta cam_shown_x + 1
        lda cam_y
        sta cam_shown_y
        lda cam_y + 1
        sta cam_shown_y + 1

        ; Horizontal: the low byte is the scroll, the high byte is the tile
        ; column beyond 256 and is expressed by which columns hold what, not
        ; by a register.
        lda cam_shown_x
        sta scroll_x

        ; Vertical: reduce modulo 480, then split at 240.
        ; cam_y is at most 4,095 so the reduction is a loop of at most nine
        ; subtractions, done once per frame.
        lda cam_shown_y
        sta tmp0
        lda cam_shown_y + 1
        sta tmp1
reduce:
        lda tmp1
        cmp #>VNT_PIXELS_Y
        bcc reduced
        bne do_sub
        lda tmp0
        cmp #<VNT_PIXELS_Y
        bcc reduced
do_sub:
        lda tmp0
        sec
        sbc #<VNT_PIXELS_Y
        sta tmp0
        lda tmp1
        sbc #>VNT_PIXELS_Y
        sta tmp1
        jmp reduce
reduced:
        ; tmp0/tmp1 is now 0..479. Is it >= 240?
        lda tmp1
        bne second_half             ; >= 256, so certainly >= 240
        lda tmp0
        cmp #NT_PIXELS_Y
        bcs second_half

        ; first nametable
        sta scroll_y
        lda ppu_ctrl
        and #<~PPUCTRL_NT_2800
        sta ppu_ctrl
        rts

second_half:
        lda tmp0
        sec
        sbc #<NT_PIXELS_Y
        sta scroll_y
        lda ppu_ctrl
        ora #PPUCTRL_NT_2800
        sta ppu_ctrl
        rts
.endproc
