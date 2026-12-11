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
; THE COMPOSITION LIFECYCLE (008-B, Lever 1). src/world/demo.s drives it:
;
;   ms_init         once, at startup: park all 64 entries, ms_prev = 0.
;                   Establishes the invariant rather than inheriting it.
;   ms_begin        ms_count = 0. Parks NOTHING.
;   player_draw     composes the player, taking entries 0..3
;   ent_draw_all    composes the entities into what follows
;   ms_end          parks entries ms_count..ms_prev-1, sets ms_prev = ms_count,
;                   sets oam_dirty
;   wait_frame      publishes by setting nmi_ready
;   NMI             DMAs the published page
;
; WHY ms_end MOVED OUT OF draw_player. It used to be a tail call from there,
; which set oam_dirty before ent_draw_all had composed a single NPC. That was
; harmless -- nmi_ready, not oam_dirty, is what makes a frame's work
; publishable, and it is 0 throughout the main-loop body -- but a park cannot
; live there: draw_player has no way to know how many entries ent_draw_all is
; about to add. So both ends of the composition now belong to the caller and
; the two draw routines are pure producers.
;
; WHAT LEVER 1 DOES NOT DO. The NES still performs a full 256-byte OAM DMA on
; every frame the buffer is dirty. This saves MAIN-THREAD composition work and
; nothing else; the transfer is unchanged.
; -----------------------------------------------------------------------------

; -----------------------------------------------------------------------------
; ms_init -- establish the selective-parking invariant.
;
; Parks all 64 entries and declares the previous occupancy empty. Called once
; from world_main.
;
; Section 7 of Assignment 008-B requires the invariant be established
; explicitly. It would in fact hold without this: reset_handler fills all 256
; bytes of the shadow with $FF and the RAM clear leaves ms_prev at 0. But that
; is a correctness argument that depends on the order of two unrelated loops in
; the boot path, and it would become silently wrong the day someone reorders
; them. A one-off 1,101 cycles buys independence from that.
;
; NOT zero -- $FF. OAM Y is the true screen Y minus one, so a Y byte of 0 puts
; a sprite on scanlines 1-8, plainly visible. $FF is in the $EF-$FF range the
; PPU treats as hidden (https://www.nesdev.org/wiki/PPU_OAM, read 2026-12-06).
;
; Clobbers A, X, ms_count, ms_prev.
; -----------------------------------------------------------------------------
.proc ms_init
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
        sta ms_prev
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_begin -- start a frame's sprite composition.
;
; Resets the write cursor and NOTHING ELSE. The previous composition's entries
; are left in place; ms_end parks whichever of them this composition does not
; reuse.
;
; WHAT THIS REPLACED, and why the old comment's objection was right but
; answerable. It used to park all 64 Y bytes here -- 1,101 measured cycles
; every frame -- and the comment said the alternative "is a bug waiting for the
; first frame that draws fewer". That is exactly the failure mode, and it is
; why the park moved to ms_end rather than being dropped: at ms_end both the
; new count and the previous one are known, so the frame that draws fewer is
; the one case the arithmetic is built around. Assignment 008-B section 8
; qualifies it directly, and a negative control proves the test can see it.
;
; Clobbers A, ms_count.
; -----------------------------------------------------------------------------
.proc ms_begin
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
; Returns carry CLEAR if the metasprite was offered to OAM, SET if it was
; refused for want of slots. CLEAR does NOT mean pixels were written: a
; metasprite every quadrant of which falls outside the picture is clipped away
; and still returns CLEAR, because it was not refused.
;
; AN 8-BIT WRAPPER over ms_draw_16x16_at. Kept as the player's entry point
; because a screen coordinate derived from a camera that follows the player
; cannot be negative, and because M1-B and M1-C qualified this signature.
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
        lda tmp0
        sta ms_px
        lda tmp1
        sta ms_py
        lda #0                      ; a screen coordinate, so on screen by
        sta ms_px_hi                ; construction: both high bytes are zero
        sta ms_py_hi
        jmp ms_draw_16x16_at
.endproc

; -----------------------------------------------------------------------------
; ms_draw_16x16_at -- place one 16x16 metasprite from a SIGNED 16-bit position.
;
;   ms_px / ms_px_hi = screen X of the left edge, signed 16-bit
;   ms_py / ms_py_hi = TRUE screen Y of the top edge, signed 16-bit
;   tmp2             = first native tile index of the frame
;   tmp3             = OAM attribute byte (palette in bits 1-0)
;
; Returns carry CLEAR if any quadrant was placed, SET if the metasprite was
; refused for want of OAM slots. A metasprite entirely off screen returns CLEAR
; with nothing placed: it was not refused, there was simply nothing to draw.
;
; WHY THE SIGN MATTERS, and why ms_draw_16x16 could get away without it. The
; player's screen position is a screen position by construction -- the camera
; follows it, so it is always 0..255. An entity's is a DIFFERENCE between two
; 16-bit world coordinates, and a metasprite straddling the left edge has a
; left edge at -8 while its right half is plainly visible. Computed as an
; unsigned byte, -8 is 248, which is inside the 0..248 the old code accepted,
; so the left half of the character would have appeared at the RIGHT edge of
; the screen. Testing the high byte is what prevents that.
;
; Clobbers A, X, Y, tmp4, tmp5, tmp6, ms_count.
; -----------------------------------------------------------------------------
.proc ms_draw_16x16_at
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
        lda ms_px
        ldy ms_px_hi
        ldx tmp4
        cpx #0
        beq x_done
        cpx #2
        beq x_done
        clc
        adc #8                      ; right-hand quadrants
        bcc x_done
        iny                         ; carried into the high byte
x_done:
        sta tmp5                    ; quadrant screen X, low byte
        ; High byte non-zero means the quadrant is off screen in one direction
        ; or the other: negative (high byte $FF) or past 255 (high byte 1).
        ; Either way there is nothing to draw and nothing to clamp.
        cpy #0
        bne next_quad

        ; X $F9-$FF is past the right edge and invisible; see the header.
        lda tmp5
        cmp #MS_CLIP_X
        bcs next_quad

        lda ms_py
        ldy ms_py_hi
        ldx tmp4
        cpx #2
        bcc y_done
        clc
        adc #8                      ; bottom quadrants
        bcc y_done
        iny
y_done:
        cpy #0
        bne next_quad
        ; OAM Y $EF-$FF hides a sprite, and OAM Y is the true Y minus one, so
        ; the first true Y that cannot be shown is 240. Anything below that is
        ; clipped by the hardware at scanline 239, which is what lets a
        ; character stand on the last metatile row of the viewport.
        cmp #MS_CLIP_Y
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
; ms_draw_8x8 -- ONE native sprite, for an indicator.
;
;   tmp0 = screen X, tmp1 = TRUE screen Y, tmp2 = tile, tmp3 = attribute
;
; -> C clear if offered, C set if refused for want of a slot.
;
; THE BATTLE SCENE'S THREE INDICATORS ARE WHY THIS EXISTS -- the active
; character, the targeting cursor and the Resonance mark. They are sprites
; rather than background tiles because each has to sit over arbitrary artwork
; and move between combatants between frames, and a background cursor would
; mean nametable writes inside an 84-byte frame budget.
;
; Same clipping rule as every other size, through the same named constants.
; Clobbers A, X, ms_count.
; -----------------------------------------------------------------------------
.proc ms_draw_8x8
        lda ms_count
        cmp #OAM_SPRITES
        bcs reject
        lda tmp0
        cmp #MS_CLIP_X
        bcs invisible
        lda tmp1
        cmp #MS_CLIP_Y
        bcs invisible

        ldx ms_count
        txa
        asl a
        asl a
        tax
        lda tmp1
        beq at_top
        sec
        sbc #1
at_top:
        sta oam_buffer + OAM_OFF_Y, x
        lda tmp2
        sta oam_buffer + OAM_OFF_TILE, x
        lda tmp3
        sta oam_buffer + OAM_OFF_ATTR, x
        lda tmp0
        sta oam_buffer + OAM_OFF_X, x
        inc ms_count
invisible:
        clc
        rts
reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_draw_16x24_at -- the BATTLE metasprite: 16 x 24, SIX native sprites.
;
;   ms_px / ms_px_hi = screen X of the left edge, signed 16-bit
;   ms_py / ms_py_hi = TRUE screen Y of the top edge, signed 16-bit
;   tmp2             = first native tile index; six CONSECUTIVE tiles
;   tmp3             = OAM attribute byte (palette in bits 1-0)
;
; -> C clear if the metasprite was offered to OAM, C set if it was refused for
;    want of slots. As with 16x16, CLEAR does not promise pixels: a metasprite
;    entirely off screen is clipped away and still returns CLEAR.
;
; SIX, NOT EIGHT, AND ASSIGNMENT 020 §7 REQUIRES IT. The obvious implementation
; is two ms_draw_16x16_at calls, which is eight sprites and two wasted tiles
; per frame -- and at four party members that is 32 sprites of the 64 instead
; of 24. So the top 16x16 reuses the QUALIFIED clipper and only the bottom
; 16x8 row is placed here.
;
; WHY ms_draw_16x16_at IS NOT REFACTORED INTO A SHARED CELL LOOP. It would be
; the tidier shape, and it would put a multiply in the per-frame exploration
; path that M1-B and M1-C qualified: ms_draw_16x16 runs for the player and
; every NPC, every frame, inside a reservation whose margin is 144 cycles.
; Perturbing it to save thirty lines here is the wrong trade. What the two
; MUST share is the clipping RULE, and they do -- MS_CLIP_X and MS_CLIP_Y are
; named constants in world.inc and HostMetaspriteClipConstants forbids either
; proc from spelling the number out again.
;
; SLOTS ARE CHECKED FOR ALL SIX UP FRONT, so the inner 16x16 call cannot
; refuse: half a character is harder to diagnose than no character, and a
; bottom row with no body above it is worse than either.
;
; Clobbers A, X, Y, tmp4, tmp5, tmp6, tmp7, ms_count. PRESERVES tmp2 and tmp3.
; -----------------------------------------------------------------------------
.proc ms_draw_16x24_at
        lda ms_count
        clc
        adc #6
        cmp #(OAM_SPRITES + 1)
        bcs reject

        ; ---- the top 16x16, through the qualified clipper ----
        jsr ms_draw_16x16_at        ; tiles tmp2+0..3; cannot refuse, see above

        ; ---- the bottom 16x8: cells 4 and 5, at y + 16 ----
        lda #0
        sta tmp7                    ; 0 = left cell, 1 = right
cell_loop:
        lda ms_px
        ldy ms_px_hi
        ldx tmp7
        beq x_done
        clc
        adc #8                      ; the right-hand cell
        bcc x_done
        iny
x_done:
        sta tmp5                    ; cell screen X
        cpy #0
        bne next_cell               ; off screen left or right; nothing to clamp
        lda tmp5
        cmp #MS_CLIP_X
        bcs next_cell

        lda ms_py
        ldy ms_py_hi
        clc
        adc #16                     ; the THIRD row of cells
        bcc y_done
        iny
y_done:
        cpy #0
        bne next_cell
        cmp #MS_CLIP_Y
        bcs next_cell
        sta tmp6                    ; cell true screen Y

        ldx ms_count
        txa
        asl a
        asl a
        tax                         ; byte offset = slot * 4

        ; OAM Y is the true Y minus one, and a true Y of zero has no
        ; representation -- the same hardware fact ms_draw_16x16_at's header
        ; decodes. Clamping to 0 draws one pixel low and visible; dropping
        ; the cell loses the character's feet.
        lda tmp6
        beq at_top
        sec
        sbc #1
at_top:
        sta oam_buffer + OAM_OFF_Y, x

        lda tmp2
        clc
        adc #4                      ; cells 4 and 5 follow the top four
        adc tmp7
        sta oam_buffer + OAM_OFF_TILE, x

        lda tmp3
        sta oam_buffer + OAM_OFF_ATTR, x

        lda tmp5
        sta oam_buffer + OAM_OFF_X, x

        inc ms_count

next_cell:
        inc tmp7
        lda tmp7
        cmp #2
        bne cell_loop

        clc
        rts

reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; ms_end -- close the composition: park what it vacated, then publish.
;
; MUST be called after EVERY sprite producer for this composition has returned.
; Called once per frame from world_main, after player_draw and ent_draw_all.
;
; THE SELECTIVE PARK. The previous completed composition used ms_prev hardware
; entries; this one used ms_count. Entries 0..ms_count-1 hold the new sprites.
; If ms_count < ms_prev, entries ms_count..ms_prev-1 are the ones it vacated
; and they still hold the PREVIOUS frame's live sprites -- those are parked
; here. Entries at or past ms_prev were already hidden and are left alone,
; which is where the saving comes from.
;
; ms_prev is updated only AFTER the parking is done, so an interrupt arriving
; mid-loop cannot find occupancy state that claims work the loop has not
; finished. (It could not do any harm with it either -- nmi_ready is 0
; throughout the main-loop body, so an NMI here performs no DMA -- but the
; ordering costs nothing and removes the question.)
;
; THE LOOP COUNTS ENTRIES, NOT BYTES, and that is deliberate. Full occupancy is
; 64 entries, whose byte offset is 256 -- zero in a byte. A loop bounded by
; `entry * 4 < ms_prev * 4` would compare against 0 at full occupancy and park
; nothing, exactly when a shrink matters most. Bounding on the entry index
; keeps every computed offset in 0..252. Assignment 008-B section 9 requires
; this boundary be verified rather than assumed;
; HostMetaspriteParkArithmetic and the 64-entry emulated cases do that.
;
; Y is the only byte written, which is what ms_begin used to write too: OAM Y
; in $EF-$FF hides a sprite whatever the other three bytes hold
; (https://www.nesdev.org/wiki/PPU_OAM, read 2026-12-06). The tile, attribute
; and X bytes of a parked entry keep their stale values, exactly as they always
; have -- so a byte-for-byte OAM comparison against the previous build still
; holds.
;
; Setting oam_dirty is the publication interface: the NMI performs the DMA at
; the top of the next vertical blank, before any queued VRAM writes, because
; OAM DMA costs 513 or 514 cycles of a 2,273-cycle vblank and must not be
; squeezed. That ordering is the M0 frame handler's, unchanged. The DMA is
; still a full 256-byte page; Lever 1 reduces composition work, not transfer.
;
; COST, measured at every magnitude (008-C section 13 corrected this):
;   no shrink      26 cycles
;   shrink of n    34 + 21n cycles
; The 8-cycle difference is the `txa / asl / asl / tay` that computes the
; first byte offset, which only runs on the shrink path. An earlier edition
; of this comment gave a single `26 + 21n`, which fitted the no-shrink case
; and was 8 cycles low on every other one.
;
; So it costs more than the unconditional 1,101-cycle park it replaced at
; n >= 51 (34 + 21*51 = 1,105). The largest shrink a reachable workload
; produces is 48 entries, at 1,042.
;
; Clobbers A, X, Y.  -- Y carries the byte offset through the park loop.
; -----------------------------------------------------------------------------
.proc ms_end
        ldx ms_count
        cpx ms_prev
        bcs no_shrink               ; ms_count >= ms_prev: nothing was vacated

        ; X is the ENTRY index and the loop is bounded on it. Y carries the
        ; byte offset, computed ONCE here as ms_count * 4 and stepped by four.
        ;
        ; The multiply is safe outside the loop because we only get here when
        ; ms_count < ms_prev <= 64, so ms_count <= 63 and ms_count * 4 <= 252.
        ; Inside the loop the last entry parked can be 63, offset 252; the
        ; four `iny`s after it wrap Y to 0, which is harmless because X has
        ; reached ms_prev by then and the loop exits without using Y again.
        txa
        asl a
        asl a
        tay                         ; Y = first vacated entry * 4

        lda #OAM_Y_OFFSCREEN
park_loop:
        sta oam_buffer, y
        iny
        iny
        iny
        iny
        inx
        cpx ms_prev
        bcc park_loop

no_shrink:
        lda ms_count
        sta ms_prev                 ; only now: the park is complete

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
        ; Faded with the background, for the same reason and at the same
        ; level: §2 forbids the player staying bright while the world darkens.
        ldy #0
:       lda player_sprite_palette, y
        jsr fade_colour
        sta PPUDATA
        iny
        cpy #PALETTE_ENTRIES
        bne :-
        rts
.endproc
