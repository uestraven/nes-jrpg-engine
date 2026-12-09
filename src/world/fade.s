; =============================================================================
; fade.s -- Candidate B: the palette fade for map transitions.
;
; Assignment 009's presentation amendment. ONE SHAPE IS POSSIBLE AND THE
; HARDWARE CHOOSES IT:
;
;     rendering ON    fade out    palette writes through the VRAM queue
;     rendering OFF   the load    about 26 frames of hard black, unavoidable
;     rendering ON    fade in     palette writes through the VRAM queue
;
; The fade CANNOT animate inside the load. `ppu_render_off` clears the PPUCTRL
; NMI bit and zeroes `nmi_ready`, and the measurement in M1D1_INVESTIGATION.md
; §2 confirms ZERO NMIs serviced across every scene load -- so the queue is
; not drained while the screen is blank. The fade brackets the blank instead
; of hiding it.
;
; NO NEW PPU PATH AND NO NEW PUBLICATION PATH. Writes go through
; `queue_write_bytes`, which the main thread fills and the NMI drains, so
; invariant 4 holds: the main thread never writes a PPU register while
; rendering is enabled. There is no second OAM DMA path and no change to
; interrupt or PPU ownership.
;
; THE BASE COLOURS STAY IN ROM. `world_palettes` and `player_sprite_palette`
; remain the only copy of the authored values; each step recomputes the
; darkened bytes from them into `fade_buf`. That is not a palette shadow --
; nothing durable is held in RAM -- and it is what the amendment §2 asks for
; when it says to consider reusing the ROM-resident sprite palette rather
; than duplicating immutable data.
;
; BOTH LAYERS FADE. §2 is explicit that the player and NPCs must not stay
; brightly visible while the environment darkens, so the sprite palette is
; faded with the background.
;
; PALETTE MIRRORING IS RESPECTED. $3F10 mirrors $3F00 -- the shared backdrop
; -- so the sprite write starts at $3F11 and covers three entries. Writing
; $3F10 would write the backdrop a second time, with a value computed from a
; different base, and the two could disagree.
; =============================================================================

.include "world.inc"

.segment "WORLD2"

; -----------------------------------------------------------------------------
; fade_colour -- A = an authored colour, fade_level = how dark. -> A darkened.
;
; Each level subtracts $10, which steps down one brightness row: the tileset's
; own notes record $01/$11/$31 as "dark blue, blue, pale blue" and $06/$16/$30
; as "dark red, red, white", so a lower high nibble is darker at the same hue.
; A colour that cannot be darkened further becomes COLOUR_BLACK.
;
; COLOUR_UNSAFE IS REFUSED HERE AS WELL AS AT BUILD TIME. The architect
; confirmed through NESdev's Errata that $0D can cause video instability on
; some televisions. No authored colour has low nibble $D, so a build-time
; check already makes this unreachable -- but it costs four cycles on a path
; that runs twenty times per fade frame, and a palette entry that reached the
; PPU would be a visible hardware fault rather than a wrong pixel.
;
; CLOBBERS A AND tmp7 ONLY. X AND Y ARE BOTH PRESERVED, deliberately:
; every caller is a palette loop and indexes with one of them.
;
; THIS ROUTINE USED TO COUNT DOWN IN X, and that was a defect the architect
; found: every caller indexes a palette, and the only register a palette
; index can live in is X or Y. `fade_apply` held the ROM offset in X, called
; this, and then did `inx` on a register this routine had just loaded with
; `fade_level` -- so entries 2 and 3 of every background palette were staged
; from the wrong address and came out as copies of entry 1. The fade still
; LOOKED like a fade, which is why blackness and OAM checks did not catch it.
;
; Counting in a zero-page temp instead means no caller has to know, and the
; two callers that index with Y were never affected either way.
; -----------------------------------------------------------------------------
.proc fade_colour
        ; NEITHER INDEX REGISTER IS TOUCHED. The level is copied to a temp
        ; around the colour, which lives in A, and the countdown is `dec` on
        ; the temp. A first attempt at this fix counted in Y instead of X,
        ; which merely moved the defect: `fade_apply` indexes with X, and
        ; `world_load_palettes` and `ms_load_sprite_palette` both index with
        ; Y. A routine every palette loop calls can own neither.
        pha                         ; the colour
        lda fade_level
        sta tmp7
        pla                         ; the colour, back in A
loop:
        dec tmp7
        bmi finish                  ; every level applied (or there were none)
        cmp #$10
        bcc black                   ; already in the darkest row
        sec
        sbc #$10
        jmp loop
finish:
        ; Guard the unsafe entry on the way out, which also covers an
        ; authored $0D at fade_level 0.
        cmp #COLOUR_UNSAFE
        beq black
        rts
black:
        lda #COLOUR_BLACK
        rts
.endproc

; -----------------------------------------------------------------------------
; fade_apply -- write both palettes at the current fade_level, through the
; VRAM queue.
;
; NINETEEN PALETTE BYTES IN FIVE COMMANDS: sixteen background bytes as four
; commands of four at $3F00, $3F04, $3F08 and $3F0C, plus three sprite entries
; at $3F11.
;
; TWO DIFFERENT COSTS, AND THEY ARE NOT THE SAME NUMBER:
;   * queue OCCUPANCY is 39 bytes -- 4 header bytes per command (`queue_write_
;     bytes` writes length, flags, address high, address low) plus the 19 of
;     data, plus one shared terminator.
;   * what the ADMISSION TEST CHARGES is 44, because that routine requires
;     `len + 5` bytes free per command: the 4 header bytes and a terminator
;     for each, so a command can always be terminated wherever it lands.
; 44 is the figure to compare against Q_BUDGET_WORLD's 84, since admission is
; what refuses a command. That is 52% of the budget.
;
; This header used to read "twenty bytes queued ... comfortable", which was
; the single-command version's figure and outlived the split below. It is
; still comfortable -- during a fade the player is frozen and the streamer is
; idle, so the whole budget is free -- but a reader sizing a future per-frame
; effect against the old comment would have been told a quarter of the budget
; where the real answer is over half.
;
; A REFUSED COMMAND IS NOT RETRIED AND NOT IGNORED. `queue_write_bytes`
; returns carry set when the queue is full and refuses the command whole --
; the integrity contract M1-C established. A refusal during a fade would show
; as one frame at the previous brightness, which is a cosmetic hiccup rather
; than a corrupt screen, and it is counted so a test can assert it never
; happens.
;
; Clobbers A, X, Y, tmp0-tmp3, ptr.
; -----------------------------------------------------------------------------
.proc fade_apply
        ; ---- the four background palettes, one queue command each ----
        ; FOUR BYTES OF STAGING, NOT SIXTEEN, and the reason is the M1-D.0
        ; RAM reservation. A 16-byte buffer put internal RAM at 1,539 of
        ; 2,048 committed, which breaks the documented promise that at least
        ; a quarter stays unallocated after M1-D.0 -- so the staging is one
        ; palette wide and the loop runs four times. It costs four queue
        ; commands instead of one (44 bytes of the 84-byte budget rather than
        ; 21) and twelve bytes of RAM less, which is the right trade while
        ; the budget is idle and the reservation is not.
        lda #0
        sta cnt1                    ; palette index 0..3
pal_loop:
        ; stage this palette's four entries
        lda cnt1
        asl a
        asl a
        tax                         ; X = palette * 4, the ROM offset
        ldy #0
stage:
        lda world_palettes, x
        jsr fade_colour
        sta fade_buf, y
        inx
        iny
        cpy #PALETTE_ENTRIES
        bne stage

        ; VRAM address = $3F00 + palette * 4
        lda #$3F
        sta tmp0
        lda cnt1
        asl a
        asl a
        sta tmp1
        lda #0
        sta tmp2
        lda #PALETTE_ENTRIES
        sta tmp3
        lda #<fade_buf
        sta ptr
        lda #>fade_buf
        sta ptr + 1
        jsr queue_write_bytes
        bcs refused

        inc cnt1
        lda cnt1
        cmp #4
        bcc pal_loop

        ; ---- the sprite palette, $3F11-$3F13 ----
        ; Entry 0 is skipped: $3F10 mirrors $3F00 and the background write
        ; above already set the backdrop. Writing it here would set the same
        ; physical byte a second time from a different base.
        ldy #1
spr_loop:
        lda player_sprite_palette, y
        jsr fade_colour
        sta fade_buf - 1, y
        iny
        cpy #PALETTE_ENTRIES
        bne spr_loop

        lda #$3F
        sta tmp0
        lda #$11
        sta tmp1
        lda #0
        sta tmp2
        lda #(PALETTE_ENTRIES - 1)
        sta tmp3
        lda #<fade_buf
        sta ptr
        lda #>fade_buf
        sta ptr + 1
        jsr queue_write_bytes
        bcs refused
        rts
refused:
        inc fade_refused
        bne :+
        dec fade_refused            ; saturate rather than wrap
:       rts
.endproc

; -----------------------------------------------------------------------------
; The darkness shown on each frame of the ramp. Four distinct levels stretched
; over FADE_FRAMES so the fade reads as a short ramp rather than four abrupt
; jumps; the repeats cost one queued write each and nothing else.
;
; MEASURED BRIGHTNESS OF EACH LEVEL, from tools/frame_luminance.py against the
; village (mean of every R, G and B sample; unfaded is 61.5):
;
;       level 0   61.5      full brightness
;       level 1   27.5      already less than half
;       level 2   12.7
;       level 3    4.5      very nearly black
;       level 4    0.0      black, indistinguishable from the forced blank
;
; So levels 3 and 4 do almost no visible work, and a ramp that spends frames
; there spends them on nothing. That is why Candidate B reads as no fade at
; all: of its six frames only about four are visible, 66 ms.
; -----------------------------------------------------------------------------
fade_seq:
        .byte 1, 1, 2, 3, 4, 4

; -----------------------------------------------------------------------------
; CANDIDATE B2's ramp: twelve frames, weighted into the levels the eye can
; actually see. Eight of the twelve sit at level 1 or 2 -- where B spent two of
; six -- and only four at the two near-black levels, which still reach black
; before the forced blank begins so the destination is never shown bright.
;
; A DIAGNOSTIC, NOT A PRODUCTION TIMING. Assignment 009's playtest correction
; section 4 asks for a deliberately slower fade to find out whether the effect
; is perceptible at all; it is not an approved transition duration, and it
; costs 12 frames each way against Candidate B's 6.
;
; The algorithm is UNCHANGED -- same `fade_colour`, same `fade_apply`, same
; queue path, same five levels. Only the table is new, which is what section 4
; asks for.
; -----------------------------------------------------------------------------
fade_seq_slow:
        .byte 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 4, 4

; -----------------------------------------------------------------------------
; fade_seq_at -- X = ramp index. -> A = the darkness level for that frame,
;                for whichever candidate is selected.
; fade_frames -- -> A = how many frames the selected candidate's ramp lasts.
;
; TABLE SELECTION IN A ROUTINE RATHER THAN A POINTER, because `fade_apply`
; clobbers `ptr` -- it uses it for the source address of each queued palette --
; so a table pointer could not survive the loop that calls it. `lda abs, x`
; preserves X, so the ramp index stays in the caller's counter.
;
; Clobbers A only. X is preserved.
; -----------------------------------------------------------------------------
.proc fade_seq_at
        lda trans_style
        cmp #TRANS_STYLE_FADE_SLOW
        beq slow
        lda fade_seq, x
        rts
slow:   lda fade_seq_slow, x
        rts
.endproc

.proc fade_frames
        lda trans_style
        cmp #TRANS_STYLE_FADE_SLOW
        beq slow
        lda #FADE_FRAMES
        rts
slow:   lda #FADE_FRAMES_SLOW
        rts
.endproc

; -----------------------------------------------------------------------------
; fade_out / fade_in -- walk the ramp, one frame per entry.
;
; `wait_frame` IS LEGAL HERE and that is not incidental: rendering is enabled
; and the NMI is on, so the wait completes. Invariant 6 forbids `wait_frame`
; between `ppu_render_off` and `ppu_render_on`, which is exactly why the fade
; brackets the blank rather than running inside it.
;
; Clobbers A, X, Y, tmp0-tmp3, ptr, cnt0.
; -----------------------------------------------------------------------------
.proc fade_out
        lda #0
        sta cnt0
loop:
        ldx cnt0
        jsr fade_seq_at             ; the selected candidate's ramp
        sta fade_level
        jsr fade_apply
        jsr wait_frame
        inc cnt0
        jsr fade_frames             ; A = this candidate's ramp length
        cmp cnt0
        bne loop
        ; Leave fade_level at its darkest so the scene load writes the
        ; destination's palettes already dark -- §2's "without an intervening
        ; full-brightness frame".
        lda #FADE_MAX_LEVEL
        sta fade_level
        rts
.endproc

.proc fade_in
        jsr fade_frames
        sta cnt0
loop:
        dec cnt0
        ldx cnt0
        jsr fade_seq_at
        sta fade_level
        jsr fade_apply
        jsr wait_frame
        lda cnt0
        bne loop
        ; Full brightness, and written through the queue like every other
        ; step so the last frame of the fade is not a special case.
        lda #0
        sta fade_level
        jsr fade_apply
        rts
.endproc
