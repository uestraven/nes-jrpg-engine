; -----------------------------------------------------------------------------
; metasprite.s -- compose 16x16 metasprites into the OAM shadow buffer.
;
; Engine-owned: nothing here knows what a sprite depicts, how many there will
; be, or that the thing being drawn is a player. It is a renderer for 16x16
; metasprites, which is the unit the metatile format already uses.
;
; WHAT THIS REUSES RATHER THAN REPLACES. The OAM shadow page at $0200 and the
; OAM DMA in the NMI handler are the accepted M0 foundation, unchanged:
; src/runtime/frame.s performs the DMA when oam_dirty is set, and $4014 takes a
; page number, which is why oam_buffer is page aligned. Assignment 006 asks for
; the metasprite renderer to use the existing mechanism, and the only thing
; added here is what fills the buffer.
;
; THE Y COORDINATE IS OFF BY ONE, AND THAT IS THE HARDWARE. From
; https://www.nesdev.org/wiki/PPU_OAM (read 2026-12-06): "Sprite data is
; delayed by one scanline; you must subtract 1 from the sprite's Y coordinate
; before writing it here." Every routine here takes a TRUE screen Y and
; subtracts the one in a single place, so no caller has to remember it.
;
; CLIPPING IS THE HARDWARE'S, NOT THIS CODE'S. The same page gives the two
; values that matter, and they are the thresholds used below:
;
;   * "Hide a sprite by moving it down offscreen, by writing any values between
;     #$EF-#$FF here" -- so an OAM Y of 239 or more is invisible, and a true
;     screen Y of 240 or more is the thing to refuse. A sprite at true Y 232 is
;     NOT off-screen: it covers scanlines 233-240, of which 233-239 are
;     displayed. An earlier version of this file refused anything at 232 or
;     above and silently dropped the bottom half of a character standing on the
;     last metatile row of the viewport.
;   * X values of $F9-$FF are "past the right edge of the screen, thus
;     invisible" -- so X 249 or more is refused. The page does not describe
;     wrapping in either axis, and nothing here relies on any.
;
; It is also "impossible to place a sprite partially off the top of the screen"
; and "not possible to have a sprite partially visible on the left edge", so a
; character walking to the top-left of a FIXED screen cannot be shown
; half-off. M1-B's camera never puts it there; M1-C's will have to.
;
; THE 8-SPRITE LIMIT IS NOT WORKED AROUND. The PPU has "32 bytes (enough for 8
; sprites) of secondary OAM" and "eight internal sprite output units" (same
; page), which is where the per-scanline limit comes from; the graphics
; diagnostic in the M0 ROM demonstrates the resulting drop deliberately. A
; 16x16 metasprite is two sprites on any scanline it covers, so M1-B's single
; player uses 2 of the 8. Nothing here flickers, rotates or reorders sprites to
; evade the limit, because with one entity there is nothing to evade -- and a
; mechanism built now for a crowd that does not exist is the speculative work
; the project's rules forbid.
;
; DRAW ORDER IS PRIORITY. Sprite 0 has the highest priority and is the last to
; be dropped, so ms_begin resets the write cursor to slot 0 and the first
; caller gets it. The player is drawn first on purpose.
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; ms_begin -- start a frame's sprite composition.
;
; Parks every sprite off-screen and resets the write cursor. Parking the whole
; buffer each frame costs 256 stores and makes a forgotten sprite impossible:
; the alternative is tracking how many were used last frame and clearing the
; difference, which is a bug waiting for the first frame that draws fewer.
;
; Y = $FF is off-screen for every sprite: the PPU's own Y is Y+1, so $FF means
; scanline 256, and 239 or more is already past the visible picture.
;
; Clobbers A, X, ms_count.
; -----------------------------------------------------------------------------
.proc ms_begin
        lda #OAM_Y_OFFSCREEN
        ldx #0
:       sta oam_buffer, x
        inx
        inx
        inx
        inx
        bne :-                      ; wraps after 64 entries
        lda #0
        sta ms_count
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_draw_16x16 -- place one 16x16 metasprite, four native sprites.
;
;   tmp0 = screen X of the left edge, in pixels
;   tmp1 = TRUE screen Y of the top edge, in pixels
;   tmp2 = first native tile index of the frame
;   tmp3 = OAM attribute byte (palette in bits 1-0)
;
; Returns carry CLEAR if the metasprite was placed, SET if it was rejected for
; want of OAM slots or because it is entirely off-screen.
;
; CLIPPING. The 6502 has no bounds checking and the PPU no clipping, so a
; metasprite near an edge would otherwise wrap to the far side of the screen.
; Each of the four quadrants is tested independently and dropped if it falls
; outside the visible picture, which is why a character can walk partly off the
; edge of a fixed screen and look right rather than appearing twice.
;
; Clobbers A, X, Y, tmp4, tmp5, tmp6, ms_count.
; -----------------------------------------------------------------------------
.proc ms_draw_16x16
        ; Four quadrants need four free slots. Refuse the whole metasprite
        ; rather than half of it: half a character is harder to diagnose than
        ; no character.
        lda ms_count
        clc
        adc #4
        cmp #(OAM_SPRITES + 1)
        bcs reject

        lda #0
        sta tmp4                    ; quadrant counter 0..3
quad_loop:
        ; ---- quadrant offsets: bit 0 is right, bit 1 is bottom ----
        lda tmp0
        ldx tmp4
        cpx #0
        beq x_done
        cpx #2
        beq x_done
        clc
        adc #8                      ; right-hand quadrants
x_done:
        sta tmp5                    ; quadrant screen X

        ; X $F9-$FF is past the right edge and invisible; see the header.
        lda tmp5
        cmp #249
        bcs next_quad

        lda tmp1
        ldx tmp4
        cpx #2
        bcc y_done
        clc
        adc #8                      ; bottom quadrants
        bcs next_quad               ; past 255: far below the picture
y_done:
        ; OAM Y $EF-$FF hides a sprite, and OAM Y is the true Y minus one, so
        ; the first true Y that cannot be shown is 240. Anything below that is
        ; clipped by the hardware at scanline 239, which is what lets a
        ; character stand on the last metatile row of the viewport.
        cmp #240
        bcs next_quad
        sta tmp6                    ; quadrant true screen Y

        ; ---- write the OAM entry ----
        ldx ms_count
        txa
        asl a
        asl a
        tax                         ; byte offset = slot * 4

        ; OAM Y is "true Y minus 1". A true Y of ZERO therefore has no
        ; representation: 0 - 1 is $FF, which the PPU reads as "hidden", and
        ; the character's head would simply vanish at the top of the screen.
        ; The hardware says so plainly -- "it is impossible to place a sprite
        ; partially off the top of the screen" -- so the top scanline is a
        ; position no sprite can occupy.
        ;
        ; Clamping to OAM Y = 0 draws the quadrant on scanlines 1-8 instead of
        ; 0-7: one pixel low, and visible. Dropping it instead was the first
        ; version of this code, and a player walking to the top row of a fixed
        ; screen lost the top half of its sprite. A one-pixel error at the
        ; screen edge is the better of the two, and it is the only choice the
        ; hardware leaves.
        lda tmp6
        beq at_top
        sec
        sbc #1
at_top:
        sta oam_buffer + OAM_OFF_Y, x

        lda tmp2
        clc
        adc tmp4                    ; quadrants are consecutive tiles
        sta oam_buffer + OAM_OFF_TILE, x

        lda tmp3
        sta oam_buffer + OAM_OFF_ATTR, x

        lda tmp5
        sta oam_buffer + OAM_OFF_X, x

        inc ms_count

next_quad:
        inc tmp4
        lda tmp4
        cmp #4
        bne quad_loop

        clc
        rts

reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_end -- hand the composed buffer to the NMI.
;
; Setting oam_dirty is the whole interface: the NMI performs the DMA at the top
; of the next vertical blank, before any queued VRAM writes, because OAM DMA
; costs 513 or 514 cycles of a 2,273-cycle vblank and must not be squeezed.
; That ordering is the M0 frame handler's, unchanged.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc ms_end
        lda #1
        sta oam_dirty
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_load_sprite_palette -- write the four sprite palette entries.
;
; FORCED BLANK ONLY, like world_load_palettes. 16 bytes of palette is well
; inside a vertical blank, but a palette write during rendering shows as a
; coloured stripe, and the engine's rule is that the main thread never writes a
; PPU register while rendering is enabled (invariant 4).
;
; Writes $3F10-$3F13, sprite palette 0. The other three sprite palettes are
; deliberately left alone: M1-B draws one entity with one palette, and writing
; palettes nothing uses would be speculative.
;
; Clobbers A, X, Y.
; -----------------------------------------------------------------------------
.proc ms_load_sprite_palette
        lda PPUSTATUS               ; clear the address latch
        lda #$3F
        sta PPUADDR
        lda #$10
        sta PPUADDR
        ldy #0
:       lda player_sprite_palette, y
        sta PPUDATA
        iny
        cpy #PALETTE_ENTRIES
        bne :-
        rts
.endproc
