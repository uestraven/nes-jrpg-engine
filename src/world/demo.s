; -----------------------------------------------------------------------------
; demo.s -- the M1-A engineering demonstration application.
;
; A controller-operated selector that renders the compiled maps so a reviewer
; can see the engine working. Assignment 005 section 13 permits this and is
; explicit that it must NOT be presented as exploration gameplay: there is no
; player, no movement and no collision here, and section 19 puts all three out
; of scope.
;
; Controls:
;   LEFT / RIGHT   previous / next map
;   UP / DOWN      previous / next aligned viewport region of the current map
;   SELECT         toggle the vertical-blank timing band
;   START          reset the frame and error counters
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

        lda #0
        sta demo_map
        sta demo_region
        sta demo_errors
        sta demo_errors + 1
        lda #1
        sta demo_redraw

main_loop:
        lda demo_redraw
        beq steady
        jsr load_scene

steady:
        jsr wait_frame
        jsr handle_input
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
        jsr world_render_view

        ; Scroll is restored explicitly. The renderer writes PPUADDR, which
        ; shares the internal address register with the scroll latches, so
        ; leaving it alone would start the frame at an arbitrary offset.
        lda #0
        sta scroll_x
        sta scroll_y

        lda #(PPUMASK_BG_ON | PPUMASK_SPR_ON | PPUMASK_BG_LEFT | PPUMASK_SPR_LEFT)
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
        lda pad1_new
        and #PAD_RIGHT
        beq try_left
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
        rts

try_left:
        lda pad1_new
        and #PAD_LEFT
        beq try_down
        lda demo_map
        bne dec_map
        lda #WORLD_MAP_COUNT
dec_map:
        sec
        sbc #1
        sta demo_map
        lda #0
        sta demo_region
        lda #1
        sta demo_redraw
        rts

try_down:
        lda pad1_new
        and #PAD_DOWN
        beq try_up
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

try_up:
        lda pad1_new
        and #PAD_UP
        beq try_select
        jsr region_counts
        lda demo_region
        bne dec_region
        lda tmp3                    ; wrap to the last region
dec_region:
        sec
        sbc #1
        sta demo_region
        lda #1
        sta demo_redraw
        rts

try_select:
        lda pad1_new
        and #PAD_SELECT
        beq try_start
        lda band_on
        eor #$01
        sta band_on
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
done:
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
