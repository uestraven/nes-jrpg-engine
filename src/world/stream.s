; -----------------------------------------------------------------------------
; stream.s -- incremental terrain streaming into the stacked nametables. M1-C.
;
; Engine-owned and reusable. This file is the ONLY place a physical nametable
; address is computed; everything else works in world or camera coordinates.
;
; -----------------------------------------------------------------------------
; THE RING MAPPING
;
; 2 KiB of nametable RAM, stacked by MMC3 horizontal mirroring, is a 32 x 60
; tile torus. A world tile coordinate maps to physical memory by:
;
;   vcol = world_tile_x mod 32
;   vrow = world_tile_y mod 60
;   base = vrow < 30 ? $2000 : $2800
;   addr = base + (vrow mod 30) * 32 + vcol
;
; The two moduli are different numbers for a hardware reason, not a stylistic
; one: coarse X wraps at 31 and toggles PPU address bit 10, which this
; mirroring ignores, so 32 columns is all there is; coarse Y wraps at 29 and
; toggles bit 11, which selects the other nametable, so the rows run 0..59
; across both. https://www.nesdev.org/wiki/PPU_scrolling (read 2026-12-07).
; A nametable has 30 usable tile rows -- 30 and 31 are the attribute table.
;
; -----------------------------------------------------------------------------
; THE INVARIANT
;
;   vcol = W mod 32 holds world tile column W, for the 32 consecutive world
;   columns the screen needs; vrow = R mod 60 holds world tile row R, for the
;   rows the screen needs plus margin.
;
; Horizontally there is NO margin: 32 columns for a 32-column screen. The
; column holding the last partially visible world column is the same memory as
; the one holding the first, and the first is behind the permanently blanked
; 8 pixels. That is the approved compromise; docs/decisions/0003.
;
; Vertically there are 30 rows of margin, so an incoming row is written well
; away from the picture.
;
; -----------------------------------------------------------------------------
; WHY A STREAMED COLUMN NEED NOT COVER ALL 60 ROWS
;
; A column write covers the rows the screen currently shows. The rest of that
; column is left stale, which is safe because the only way to expose it is to
; move vertically -- and a vertical move streams a ROW, which writes all 32
; columns including this one. Each axis repairs the other, and neither needs a
; buffer proportional to the map.
;
; -----------------------------------------------------------------------------
; ATTRIBUTES, AND THE APPROVED SCHEDULE
;
; An attribute quadrant is 16 pixels wide and the mask is 8, so the quadrant
; owning the aliased column also owns a VISIBLE column, and one of the two must
; take the wrong palette. That residual seam is measured, bounded and accepted:
; up to 7 pixels wide, full height, during 8 of every 16 pixels of horizontal
; travel. docs/milestones/M1C_ATTRIBUTE_SEAM_GATE.md.
;
; Assignment 007-B section 3 selects the measured best schedule:
;
;   phase 0 (cam_x mod 16 == 0)   LATE  -- write the quadrant from the pair
;                                 PARTNER's palette. The aliased column has no
;                                 right-edge sliver at phase 0, so favouring
;                                 the partner costs nothing and the artifact
;                                 width is zero.
;   phases 1-7                    EARLY -- write it from the ALIASED column's
;                                 palette, because its sliver is now visible
;                                 and widening while the partner's visible
;                                 part shrinks.
;   phases 8-15                   no conflict exists; the quadrant boundary
;                                 falls between quadrants at odd coarse X.
;
; That costs ONE extra 8-byte attribute update per 16 pixels of travel, at the
; phase 0 -> 1 transition, and str_attr_phase is the flag that makes it happen
; once rather than every pixel. Section 11 forbids rewriting attributes on
; every pixel of camera movement.
;
; THE SHADOW. attr_shadow is 128 bytes, 64 per physical nametable, indexed by
; PHYSICAL position. It is the read source for a partial update, so a 2-bit
; field is changed and the WHOLE byte is written. $2007 is never read: with the
; DMC enabled a read collision costs three extra reads on the 2A03, which
; invariant 13 of CLAUDE.md forbids outright.
;
; Clobber discipline: this file runs on the MAIN THREAD only and uses
; str_tmp0-str_tmp3 plus tmp0-tmp3. It never touches nmi_tmp*.
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; stream_tile_addr -- physical VRAM address of a nametable position.
;
;   str_tmp0 = vcol  (0..31)
;   str_tmp1 = vrow  (0..59)
;
; Returns tmp0 = address high, tmp1 = address low, in the order ppu_write_vram
; and the update queue both expect.
;
; Clobbers A, X, tmp0, tmp1, str_tmp2.
; -----------------------------------------------------------------------------
.proc stream_tile_addr
        lda str_tmp1
        cmp #NT_ROWS
        bcc first
        sec
        sbc #NT_ROWS
        sta str_tmp2
        lda #>NT_SECOND
        jmp build
first:
        sta str_tmp2
        lda #>NT_BASE
build:
        sta tmp0                    ; high byte of the nametable base
        ; low = (row mod 30) * 32 + vcol, and row*32 overflows into the high
        ; byte every 8 rows, so the shifts carry.
        lda #0
        sta tmp1
        lda str_tmp2
        ldx #5
:       asl a
        rol tmp1
        dex
        bne :-
        ; A is now (row * 32) low, tmp1 holds the bits that carried out
        clc
        adc str_tmp0
        sta str_tmp2                ; low byte
        lda tmp0
        clc
        adc tmp1
        sta tmp0                    ; high byte adjusted
        lda str_tmp2
        sta tmp1
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_index -- shadow index for a nametable position.
;
;   str_tmp0 = vcol, str_tmp1 = vrow
; Returns A = index 0..127.
;
; Clobbers A, str_tmp2.
; -----------------------------------------------------------------------------
.proc attr_index
        lda str_tmp1
        cmp #NT_ROWS
        bcc first
        sec
        sbc #NT_ROWS
        sta str_tmp2
        lda #64                     ; second nametable's half of the shadow
        jmp rowpart
first:
        sta str_tmp2
        lda #0
rowpart:
        sta str_tmp3
        lda str_tmp2
        lsr a
        lsr a                       ; row / 4
        asl a
        asl a
        asl a                       ; * 8
        clc
        adc str_tmp3
        sta str_tmp3
        lda str_tmp0
        lsr a
        lsr a                       ; vcol / 4
        clc
        adc str_tmp3
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_shift -- the 2-bit field position for a nametable position.
;
;   str_tmp0 = vcol, str_tmp1 = vrow
; Returns A = 0, 2, 4 or 6.
;
; The quadrant is chosen by the position's parity WITHIN the attribute byte --
; which is a property of where it lands in the nametable, not of where it came
; from in the map. That is the same rule M1-B established for the static
; renderer and the reason an odd camera origin is now harmless.
;
; Clobbers A, str_tmp2.
; -----------------------------------------------------------------------------
.proc attr_shift
        lda str_tmp1
        cmp #NT_ROWS
        bcc :+
        sec
        sbc #NT_ROWS
:       and #$02                    ; bit 1 of the row: which half vertically
        asl a                       ; -> 0 or 4
        sta str_tmp2
        lda str_tmp0
        and #$02                    ; bit 1 of the column -> ALREADY 0 or 2,
                                    ; which is the shift this contributes.
                                    ; An earlier version shifted it right to
                                    ; 0 or 1 and produced field shifts of 5
                                    ; instead of 6, so three of the four
                                    ; quadrants landed on overlapping bits.
                                    ; Every attribute write in M1-C was
                                    ; affected and the screen still looked
                                    ; like terrain.
        clc
        adc str_tmp2
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_attr_apply -- put a palette into one quadrant and queue the byte.
;
;   str_tmp0 = vcol, str_tmp1 = vrow, A = palette 0..3
;
; Reads the shadow, replaces the quadrant's two bits, writes the shadow back,
; and queues the WHOLE byte. The PPU is never read.
;
; NOTE ON SCRATCH. queue_write_bytes takes tmp0-tmp3 as its own parameters --
; tmp2 is its FLAGS byte, which an earlier version of this routine was using
; for the shifted palette. This one keeps its working values in tmp4-tmp7 and
; only fills tmp0-tmp3 at the call boundary.
;
; Clobbers A, X, Y, ptr, tmp0-tmp7, str_tmp2, str_tmp3.
; -----------------------------------------------------------------------------
.proc stream_attr_apply
        and #MT_PALETTE_MASK
        sta tmp4                    ; the palette

        jsr attr_index
        sta tmp5                    ; shadow index 0..127
        jsr attr_shift
        sta tmp6                    ; field shift 0/2/4/6

        ; tmp7 = palette << shift
        lda tmp4
        ldy tmp6
        beq val_done
val_shift:
        asl a
        dey
        bne val_shift
val_done:
        sta tmp7

        ; keep-mask = ~(3 << shift), then merge into the shadow
        lda #$03
        ldy tmp6
        beq mask_done
mask_shift:
        asl a
        dey
        bne mask_shift
mask_done:
        eor #$FF
        ldx tmp5
        and attr_shadow, x
        ora tmp7
        ; ---- skip the VRAM write if nothing actually changed ----
        ; The shadow mirrors VRAM exactly, so a merged value equal to the one
        ; already there means the PPU already holds it. Skipping costs a
        ; compare and saves a whole queue command -- FIVE queue bytes and the
        ; call, being Q_CMD_HEADER plus this one payload byte; the terminator
        ; is written past ppubuf_len and overwritten by the next command, so
        ; it is never charged (assignment 019 §1; the same correction 018-A
        ; made to wtext_clear's fill) -- and most quadrant updates along a
        ; vertically uniform stretch
        ; of terrain change nothing. A bounded, measurable improvement of the
        ; kind Assignment 007-B section 3 permits; it cannot change WHAT is
        ; displayed, only whether a redundant write is made.
        cmp attr_shadow, x
        beq unchanged
        sta attr_shadow, x

        ; ---- the attribute address for this quadrant ----
        lda str_tmp1
        cmp #NT_ROWS
        bcc first_nt
        lda #>NT_ATTR_SECOND
        sta tmp0
        lda #<NT_ATTR_SECOND
        jmp addr_low
first_nt:
        lda #>NT_ATTR_BASE
        sta tmp0
        lda #<NT_ATTR_BASE
addr_low:
        sta tmp1
        lda tmp5
        and #63                     ; index within this nametable's 64 bytes
        clc
        adc tmp1
        sta tmp1
        bcc no_carry
        inc tmp0
no_carry:

        ; ---- queue the whole byte ----
        ldx tmp5
        lda attr_shadow, x
        sta scene_tmp               ; the queue COPIES the payload, so a
                                    ; transient one-byte source is safe
        lda #<scene_tmp
        sta ptr
        lda #>scene_tmp
        sta ptr + 1
        lda #0
        sta tmp2                    ; no fill flag
        lda #1
        sta tmp3
        jsr stream_queue_bytes
        bcs overflow
        inc str_attrs
        bne ok
        inc str_attrs + 1
ok:     rts
unchanged:
        inc str_skipped
        bne :+
        inc str_skipped + 1
:       rts
overflow:
        jmp stream_count_overflow
.endproc

; -----------------------------------------------------------------------------
; stream_queue_bytes -- queue_write_bytes, with the production budget enforced.
;
; Assignment 007 section 13 requires the re-derived budget be enforced in the
; implementation rather than merely documented. This is where. Every append the
; streamer makes goes through here; nothing in the production ROM calls
; queue_write_bytes directly.
;
; The check is against Q_BUDGET_WORLD (80), derived by measurement in
; world.inc, and NOT against the queue's 256-byte capacity -- which is four
; times the vertical blank's ability to drain it and so protects nothing. A
; command that would carry ppubuf_len past the budget is refused whole, never
; truncated, and the caller's existing carry handling counts it in
; str_overflow. A partially applied tile run would leave a torn column that no
; later crossing repairs.
;
; Parameters and the carry convention are queue_write_bytes': tmp0/tmp1 the
; VRAM address, tmp2 flags, tmp3 the payload length, ptr the source. Carry set
; on return means refused. tmp3 is not disturbed.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc stream_queue_bytes
        lda ppubuf_len
        clc
        adc tmp3                    ; the payload
        bcs refuse                  ; past 255 already
        clc
        adc #Q_CMD_HEADER           ; and this command's own header
        bcs refuse
        cmp #Q_BUDGET_WORLD + 1
        bcs refuse
        jmp queue_write_bytes       ; tail call: its carry is ours
refuse:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_count_overflow -- saturating count of refused VRAM updates.
;
; Section 12 requires deterministic handling of queue exhaustion and that it be
; instrumented. The deterministic handling is: the update is DROPPED and
; counted, never silently discarded without record, and never partially
; applied. A dropped tile or attribute byte leaves stale content that the next
; crossing in the same direction will not repair -- so a non-zero count is a
; defect, and the stability run asserts it stays zero.
; -----------------------------------------------------------------------------
.proc stream_count_overflow
        lda #$FF
        sta str_failed              ; this line was not fully accepted
        inc str_overflow
        bne done
        inc str_overflow + 1
        bne done
        lda #$FF
        sta str_overflow
        sta str_overflow + 1
done:   rts
.endproc

; -----------------------------------------------------------------------------
; world_tile_at -- the native tile index for a world TILE coordinate.
;
;   str_tmp0 = world tile column, low byte
;   str_tmp2 = world tile column, high byte
;   str_tmp1 = world tile row, low byte
;   str_tmp3 = world tile row, high byte
;
; A world tile coordinate is 9 bits: a map is at most 255 metatiles, so 510
; tiles. The metatile is the coordinate shifted right once, which fits a byte.
; Which QUADRANT of the metatile is the coordinate's low bit -- column parity
; picks left or right, row parity top or bottom.
;
; Returns A = tile index. Out-of-map coordinates return tile 0, which the
; tileset defines as `blank`: a map edge shows backdrop rather than whatever
; followed the map in ROM.
;
; Clobbers A, X, Y, ptr, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc world_tile_at
        ; ---- metatile row = row >> 1, and bounds-check it ----
        lda str_tmp3
        lsr a
        lda str_tmp1
        ror a                       ; (high:low) >> 1, low byte
        sta tmp1                    ; metatile row
        lda str_tmp3
        lsr a
        bne blank                   ; metatile row >= 256: outside any map
        lda tmp1
        cmp map_height
        bcs blank

        ; ---- metatile column = col >> 1, bounds-checked ----
        lda str_tmp2
        lsr a
        lda str_tmp0
        ror a
        sta tmp0                    ; metatile column
        lda str_tmp2
        lsr a
        bne blank
        lda tmp0
        cmp map_width
        bcs blank

        ; ---- metatile index from the compiled map ----
        lda tmp1
        asl a                       ; row * 2 -- the row pointer table is
        tay                         ; 16-bit entries
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        pha
        iny
        lda (ptr), y
        sta ptr + 1
        pla
        sta ptr
        ldy tmp0
        lda (ptr), y                ; the metatile index
        tay

        ; ---- pick the quadrant by the coordinate's low bits ----
        lda str_tmp1
        and #$01
        bne bottom
        lda str_tmp0
        and #$01
        bne top_right
        lda mt_tile_tl, y
        rts
top_right:
        lda mt_tile_tr, y
        rts
bottom:
        lda str_tmp0
        and #$01
        bne bottom_right
        lda mt_tile_bl, y
        rts
bottom_right:
        lda mt_tile_br, y
        rts
blank:
        lda #0
        rts
.endproc

; -----------------------------------------------------------------------------
; world_palette_at -- the background palette for a world TILE coordinate.
;
; Same inputs as world_tile_at. Returns A = 0..3. Outside the map, palette 0.
;
; Clobbers A, X, Y, ptr, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc world_palette_at
        lda str_tmp3
        lsr a
        lda str_tmp1
        ror a
        sta tmp1
        lda str_tmp3
        lsr a
        bne zero
        lda tmp1
        cmp map_height
        bcs zero

        lda str_tmp2
        lsr a
        lda str_tmp0
        ror a
        sta tmp0
        lda str_tmp2
        lsr a
        bne zero
        lda tmp0
        cmp map_width
        bcs zero

        lda tmp1
        asl a
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        pha
        iny
        lda (ptr), y
        sta ptr + 1
        pla
        sta ptr
        ldy tmp0
        lda (ptr), y
        tay
        lda mt_flags, y
        and #MT_PALETTE_MASK
        rts
zero:
        lda #0
        rts
.endproc

; -----------------------------------------------------------------------------
; column_metatile -- the metatile at (str_tmp0/str_tmp2, str_tmp1/str_tmp3),
; cached across the two tile rows it serves.
;
; A streamed column walks consecutive tile rows of ONE world column, so every
; second row hits the same metatile. The cache turns 31 map reads into 16, and
; it also records the palette, which is what lets the attribute pass do no map
; reads at all. str_mtrow is invalidated by setting its high byte to $FF.
;
; Returns A = metatile index, and leaves the palette in str_mtpal.
; Clobbers A, X, Y, ptr, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc column_metatile
        ; metatile row = row >> 1
        lda str_tmp3
        lsr a
        lda str_tmp1
        ror a
        sta tmp0                    ; low
        lda str_tmp3
        lsr a
        sta tmp1                    ; high

        ; cached?
        lda tmp0
        cmp str_mtrow
        bne fetch
        lda tmp1
        cmp str_mtrow + 1
        bne fetch
        lda str_mtidx
        rts

fetch:
        lda tmp0
        sta str_mtrow
        lda tmp1
        sta str_mtrow + 1

        ; out of the map vertically?
        lda tmp1
        bne blank
        lda tmp0
        cmp map_height
        bcs blank

        ; metatile column = col >> 1, bounds-checked
        lda str_tmp2
        lsr a
        bne blank
        lda str_tmp2
        lsr a
        lda str_tmp0
        ror a
        sta tmp1                    ; metatile column
        cmp map_width
        bcs blank

        ; row pointer -> metatile index
        lda tmp0
        asl a
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        pha
        iny
        lda (ptr), y
        sta ptr + 1
        pla
        sta ptr
        ldy tmp1
        lda (ptr), y
        sta str_mtidx
        tay
        lda mt_flags, y
        and #MT_PALETTE_MASK
        sta str_mtpal

        ; ---- the visible partner's palette, from the SAME row pointer -----
        ; ptr already addresses this metatile row, which is the expensive part
        ; of the lookup, so the partner column costs one more indexed read and
        ; a flags read -- about 20 cycles against the ~100 a separate
        ; world_palette_at call costs.
        ldy str_partcol
        cpy #$FF
        beq no_partner
        lda (ptr), y
        tay
        lda mt_flags, y
        and #MT_PALETTE_MASK
        sta str_partpal
        jmp partner_done
no_partner:
        lda #0
        sta str_partpal
partner_done:
        lda str_mtidx
        rts
blank:
        lda #0
        sta str_mtidx
        sta str_mtpal
        sta str_partpal
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_init -- reset the streamer for a new scene.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc stream_init
        ldx #0
        lda #0
clear:  sta attr_shadow, x
        inx
        cpx #128
        bne clear

        lda #0
        sta str_attr_phase
        sta str_overflow
        sta str_overflow + 1
        sta str_cols
        sta str_cols + 1
        sta str_rows
        sta str_rows + 1
        sta str_attrs
        sta str_attrs + 1

        ; The cursors start at the camera's current tile position, so the
        ; first frame after a scene load sees no crossing and streams nothing:
        ; stream_prepare_scene has already filled everything.
        lda cam_x
        sta str_col
        lda cam_x + 1
        sta str_col + 1
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col                 ; str_col = cam_x / 8

        lda cam_y
        sta str_row
        lda cam_y + 1
        sta str_row + 1
        lsr str_row + 1
        ror str_row
        lsr str_row + 1
        ror str_row
        lsr str_row + 1
        ror str_row                 ; str_row = cam_y / 8
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_prepare_scene -- fill BOTH physical nametables and the shadow.
;
; FORCED BLANK ONLY. Writes 1,920 tile bytes and 128 attribute bytes, which is
; two kilobytes and far beyond any vertical blank. Assignment 007 section 9
; permits rendering-disabled bulk initialisation at scene selection and
; forbids using forced blank to conceal ordinary scrolling updates -- this is
; the former.
;
; Both nametables are filled, not just the visible one: the whole point of the
; stacked arrangement is that 30 rows of off-screen terrain are already there,
; and leaving the second nametable unwritten would show its power-on contents
; the first time the player walked downward.
;
; Clobbers A, X, Y and all main-thread scratch.
; -----------------------------------------------------------------------------
.proc stream_prepare_scene
        ; The staging arrays describe no column yet, and the scene this routine
        ; is about to draw is correct by construction -- so nothing may re-own
        ; a quadrant until a real crossing stages one.
        lda #0
        sta str_staged
        sta str_ownnow
        sta str_usepart

        ; cnt0 = vrow counter 0..59
        lda #0
        sta cnt0

row_loop:
        ; ---- world tile row for this vrow, within the window [r0, r0+59] ----
        ; r0 = cam_y / 8. The window is anchored at the camera so that the
        ; visible rows are correct and the margin follows.
        lda cam_y
        sta str_tmp1
        lda cam_y + 1
        sta str_tmp3
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1                ; str_tmp1:str_tmp3 = r0
        lda str_tmp1
        clc
        adc cnt0
        sta str_tmp1
        bcc :+
        inc str_tmp3
:
        ; ---- build the row into row_buf_top, indexed by vcol ----
        lda #$FF
        sta str_mtrow + 1           ; invalidate the row-oriented cache
        lda #0
        sta cnt1                    ; j = 0..31, over the column window
col_loop:
        ; world tile column = c0 + 1 + j
        lda cam_x
        sta str_tmp0
        lda cam_x + 1
        sta str_tmp2
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0                ; c0
        lda str_tmp0
        clc
        adc #1
        sta str_tmp0
        bcc :+
        inc str_tmp2
:       lda str_tmp0
        clc
        adc cnt1
        sta str_tmp0
        bcc :+
        inc str_tmp2
:
        ; vcol = that mod 32
        lda str_tmp0
        and #31
        sta tmp6                    ; keep vcol; world_tile_at clobbers tmp0/1

        ; A tile ROW walks consecutive world columns of ONE metatile row, so
        ; every second column hits the same metatile. column_metatile's cache
        ; is keyed on the metatile ROW, which does not change across a row --
        ; so a row-oriented cache keyed on the metatile COLUMN is used instead,
        ; halving 1,920 map reads to 960 and the scene load with them.
        jsr row_metatile
        ldx tmp6
        sta row_buf_top, x

        inc cnt1
        lda cnt1
        cmp #VNT_COLS
        beq col_done
        jmp col_loop                ; the loop body is beyond branch reach
col_done:

        ; ---- write the 32-byte row at vcol 0 of its RING row ----
        ; The physical row is (r0 + i) mod 60, NOT i. An earlier version used
        ; i, so a scene prepared with a non-zero camera row placed every world
        ; row r0 rows away from where the PPU would fetch it. The screen still
        ; looked like coherent terrain -- shifted terrain does -- and it took
        ; an oracle that compares displayed palettes against the compiled map
        ; to catch it. Over i = 0..59 the expression is a permutation of the
        ; sixty ring rows, so every one is still written exactly once.
        lda cam_y
        sta tmp0
        lda cam_y + 1
        sta tmp1
        lsr tmp1
        ror tmp0
        lsr tmp1
        ror tmp0
        lsr tmp1
        ror tmp0                    ; r0
        lda tmp0
        clc
        adc cnt0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
        jsr vrow_reduce             ; tmp0 = (r0 + i) mod 60
        lda tmp0
        sta tmp2
        lda #0
        sta str_tmp0
        lda tmp2
        sta str_tmp1
        jsr stream_tile_addr        ; tmp0 = high, tmp1 = low
        lda #NT_TILES_W
        sta tmp3
        lda #<row_buf_top
        sta ptr
        lda #>row_buf_top
        sta ptr + 1
        jsr ppu_write_vram

        inc cnt0
        lda cnt0
        cmp #VNT_ROWS
        beq rows_done
        jmp row_loop
rows_done:

        ; ================= attributes =================
        ; Build all 128 shadow bytes from the world, then write each
        ; nametable's 64 in one bulk transfer.
        lda #0
        sta cnt0                    ; vrow, stepping 2 (one quadrant row)
attr_row:
        lda #0
        sta cnt1                    ; vcol, stepping 2
attr_col:
        ; world tile row = r0 + cnt0
        lda cam_y
        sta str_tmp1
        lda cam_y + 1
        sta str_tmp3
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1
        lda str_tmp1
        clc
        adc cnt0
        sta str_tmp1
        bcc :+
        inc str_tmp3
:
        ; world tile column: find the window member whose vcol is cnt1.
        ; The window is [c0+1, c0+32] and 32 consecutive values cover every
        ; residue exactly once, so the member is c0+1+((cnt1 - (c0+1)) & 31).
        lda cam_x
        sta str_tmp0
        lda cam_x + 1
        sta str_tmp2
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0
        lda str_tmp0
        clc
        adc #1
        sta tmp4                    ; low byte of c0+1
        lda str_tmp2
        adc #0
        sta tmp5                    ; high byte
        lda cnt1
        sec
        sbc tmp4
        and #31

        ; ---- THE ALIASED MEMBER MUST NOT WIN THIS QUADRANT --------------
        ; Offset 31 is world column c0+32: the column ARRIVING at the right
        ; edge, which the ring puts in the same physical column as c0 and which
        ; the 8-pixel mask hides. It shares this attribute quadrant with the
        ; VISIBLE column c0+1, and the approved schedule (007-B section 3) is
        ; LATE at phase 0 -- the quadrant shows the visible column's palette,
        ; because the aliased column has no right-edge sliver yet.
        ;
        ; Writing it from offset 31 instead gave the quadrant the incoming
        ; column's palette. On a one-screen map that column is off the map
        ; entirely, so the quadrant took the blank palette 0 and the leftmost
        ; VISIBLE metatile column rendered in the wrong palette -- 8 pixels
        ; wide at screen x 8-15, full height, with the camera STATIONARY at
        ; the origin and no scrolling involved at all.
        ;
        ; Measured on the interior map: $23C0 held $CC, so the two left
        ; quadrants read palette 0 where the map says 3, while the two right
        ; quadrants were correct. The displayed-region oracle never caught it
        ; because the large map's spawn puts the camera at x=40, not 0; the
        ; Mesen qualification caught it because it checks maps whose camera
        ; cannot move.
        ;
        ; This only arises when c0 is EVEN. For odd c0 the quadrant's even
        ; member already resolves to offset 30 -- world column c0+31, the
        ; rightmost VISIBLE column -- so the loop picks a visible member
        ; unaided.
        ; The same ownership question as the streaming paths, so a freshly
        ; loaded scene starts in the state the scheduler would have produced
        ; rather than one the first crossing has to correct.
        cmp #31
        bne member_resolved
        pha
        jsr attr_set_owner
        lda str_usepart
        beq prep_keep_aliased
        pla
        lda #0                      ; the partner owns it
        jmp member_resolved
prep_keep_aliased:
        pla                         ; the aliased column owns it: offset 31
member_resolved:
        clc
        adc tmp4
        sta str_tmp0
        lda tmp5
        adc #0
        sta str_tmp2

        lda cnt1
        sta tmp6                    ; preserve vcol
        jsr world_palette_at
        sta tmp4

        ; the RING row for this world row, as above
        lda cam_y
        sta tmp0
        lda cam_y + 1
        sta tmp1
        lsr tmp1
        ror tmp0
        lsr tmp1
        ror tmp0
        lsr tmp1
        ror tmp0
        lda tmp0
        clc
        adc cnt0
        sta tmp0
        lda tmp1
        adc #0
        sta tmp1
        jsr vrow_reduce
        lda tmp0
        sta tmp7                    ; physical row

        lda tmp6
        sta str_tmp0
        lda tmp7
        sta str_tmp1
        jsr attr_index
        tax
        jsr attr_shift
        tay
        lda tmp4
        cpy #0
        beq ap_done
ap_shift:
        asl a
        dey
        bne ap_shift
ap_done:
        ora attr_shadow, x
        sta attr_shadow, x

        lda cnt1
        clc
        adc #2
        sta cnt1
        cmp #VNT_COLS
        bcs attr_col_done
        jmp attr_col
attr_col_done:

        lda cnt0
        clc
        adc #2
        sta cnt0
        cmp #VNT_ROWS
        bcs attr_row_done
        jmp attr_row
attr_row_done:

        ; ---- bulk write both attribute tables ----
        lda #>NT_ATTR_BASE
        sta tmp0
        lda #<NT_ATTR_BASE
        sta tmp1
        lda #NT_ATTR_BYTES
        sta tmp3
        lda #<attr_shadow
        sta ptr
        lda #>attr_shadow
        sta ptr + 1
        jsr ppu_write_vram

        lda #>NT_ATTR_SECOND
        sta tmp0
        lda #<NT_ATTR_SECOND
        sta tmp1
        lda #NT_ATTR_BYTES
        sta tmp3
        lda #<(attr_shadow + 64)
        sta ptr
        lda #>(attr_shadow + 64)
        sta ptr + 1
        jsr ppu_write_vram

        ; The mirror now describes VRAM exactly, because both attribute tables
        ; were just written from the shadow.
        ldx #0
copy_mirror:
        lda attr_shadow, x
        sta attr_mirror, x
        inx
        cpx #128
        bne copy_mirror
        rts
.endproc

; -----------------------------------------------------------------------------
; row_metatile -- the tile at (str_tmp0/str_tmp2, str_tmp1/str_tmp3), with the
; metatile cached across the two tile COLUMNS it serves.
;
; The mirror image of column_metatile: a scene-preparation row walks
; consecutive world columns of one metatile row, so the cache is keyed on the
; metatile column. str_mtrow holds the cached metatile column here, and the
; key includes the row so a new row invalidates it.
;
; Returns A = tile index. Clobbers A, X, Y, ptr, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc row_metatile
        ; metatile column = col >> 1, metatile row = row >> 1
        lda str_tmp2
        lsr a
        lda str_tmp0
        ror a
        sta tmp0                    ; metatile column
        lda str_tmp3
        lsr a
        lda str_tmp1
        ror a
        sta tmp1                    ; metatile row

        ; cached? key = (metatile column, metatile row)
        lda tmp0
        cmp str_mtrow
        bne fetch
        lda tmp1
        cmp str_mtrow + 1
        bne fetch
        jmp quadrant

fetch:
        lda tmp0
        sta str_mtrow
        lda tmp1
        sta str_mtrow + 1

        ; bounds: both the high halves must be zero and both within the map
        lda str_tmp2
        lsr a
        bne blank
        lda str_tmp3
        lsr a
        bne blank
        lda tmp0
        cmp map_width
        bcs blank
        lda tmp1
        cmp map_height
        bcs blank

        lda tmp1
        asl a
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        pha
        iny
        lda (ptr), y
        sta ptr + 1
        pla
        sta ptr
        ldy tmp0
        lda (ptr), y
        sta str_mtidx
        tay
        lda mt_flags, y
        and #MT_PALETTE_MASK
        sta str_mtpal
        jmp quadrant
blank:
        lda #0
        sta str_mtidx
        sta str_mtpal

quadrant:
        ldy str_mtidx
        lda str_tmp1
        and #$01
        bne r_bottom
        lda str_tmp0
        and #$01
        bne r_tr
        lda mt_tile_tl, y
        rts
r_tr:   lda mt_tile_tr, y
        rts
r_bottom:
        lda str_tmp0
        and #$01
        bne r_br
        lda mt_tile_bl, y
        rts
r_br:   lda mt_tile_br, y
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_update -- one frame of incremental streaming. MAIN THREAD.
;
; Detects whether the camera has crossed a tile boundary since the last frame
; and, if so, streams the one line that crossing made necessary. Resource
; decoding and queue preparation both happen HERE, on the main thread, not in
; the NMI -- Assignment 007 section 10 asks for that and the NMI only copies
; bytes it was handed.
;
; THE CURSORS ARE COMPARED, NOT COUNTED. str_col and str_row hold the camera's
; tile position as of the last satisfied crossing. Comparing them against the
; current position makes this idempotent: a frame that does no work leaves the
; cursor behind and the next frame catches up, rather than a line being lost.
; A map change resets them, which is what invalidates obsolete requests.
;
; ONE LINE PER FRAME AT MOST -- per FRAME, not per axis. At one pixel per frame
; a crossing happens every eighth frame, so no more than one line is ever
; pending per axis, and section 12 forbids unbounded backlogs.
;
; But servicing BOTH axes in one frame does not fit, and an earlier version did.
; See the comment at one_line_is_enough below for the measurement. Any further
; difference is left to the next frame, which is safe because the cursors are
; compared rather than counted.
;
; Clobbers A, X, Y, ptr and all main-thread scratch.
; -----------------------------------------------------------------------------
.proc stream_update
        ; ---- DEFER IF THE PREVIOUS LINE IS STILL IN THE QUEUE ----------
        ; Normally the queue is empty here, because the NMI flushed it at the
        ; top of this frame. It is NOT empty if the previous frame missed its
        ; deadline: the handler gates the flush on nmi_ready, so a frame whose
        ; main-thread work overran leaves its line sitting in the queue.
        ;
        ; Appending on top of that is what turns a one-frame timing hiccup into
        ; PERMANENT corruption. Measured: a missed frame left 75 bytes in the
        ; queue, the next crossing's ninth attribute command was refused by the
        ; budget, and attr_mirror had already recorded it as sent -- so
        ; skip-if-unchanged declined to repair it, for good. 36 missed frames
        ; produced 48 refusals over ten emulated minutes.
        ;
        ; Deferring instead costs one frame of streaming latency and nothing
        ; else, because the cursors are COMPARED, not counted: this frame does
        ; no work, str_col and str_row stay where they were, and the next frame
        ; does the same work with the queue empty. That idempotence was already
        ; the design; this just uses it.
        lda ppubuf_len
        beq queue_clear
        rts
queue_clear:
        ; A fresh line starts with no refusals recorded against it. Cleared
        ; here rather than inside each line routine so that the flag covers
        ; everything a frame queues, including the phase-1 attribute fix-up.
        lda #0
        sta str_failed

        ; ---- current camera tile position, into DEDICATED storage ----
        ; Not tmp scratch: the attribute pass below reaches the update queue
        ; and clobbers tmp0-tmp7.
        jsr cam_tiles

        ; ---- horizontal crossing? ----
        lda cam_tcol
        cmp str_col
        bne h_cross
        lda cam_tcol + 1
        cmp str_col + 1
        beq h_same
h_cross:
        jsr stream_column
        jmp one_line_is_enough

h_same:
        ; ---- vertical crossing? Recompute, because stream_column's
        ; attribute pass went through the queue and clobbered everything. ----
        jsr cam_tiles
        lda cam_trow
        cmp str_row
        bne v_cross
        lda cam_trow + 1
        cmp str_row + 1
        beq v_same
v_cross:
        jsr stream_row
v_same:
one_line_is_enough:
        ; ---- ONE LINE PER FRAME, NOT ONE PER AXIS -----------------------
        ; A column crossing jumps straight here rather than also testing the
        ; vertical axis. The header comment used to say "a single step in each
        ; axis", and that was the defect: measured, a frame that streamed a
        ; column AND a row needed 84 + 48 = 132 queue bytes against an 84-byte
        ; budget, and about 30,000 cycles of main-thread work against the
        ; 29,780 a frame has. It overran the frame and had updates refused, and
        ; a refused attribute update is permanent (see attr_queue_byte).
        ;
        ; It happens without diagonal movement, which this engine does not
        ; have: a direction change can leave one axis' crossing still pending
        ; when the other axis crosses. Rare -- 2 frames in 3,000 of
        ; reversal-heavy travel -- which is exactly why it had to be measured
        ; rather than reasoned about.
        ;
        ; Deferring the other axis costs one frame of latency and nothing else,
        ; because the cursors are COMPARED, not counted: str_row is untouched,
        ; so the next frame sees the same difference and services it with an
        ; empty queue. At one pixel per frame there are eight frames between
        ; crossings, so a one-frame deferral cannot accumulate.

        ; ---- the phase-1 attribute fix-up -------------------------------
        ; The approved schedule (Assignment 007-B section 3): LATE at phase 0,
        ; EARLY from phase 1. At phase 0 the aliased column has no visible
        ; sliver, so the quadrant is left holding its partner's palette; from
        ; phase 1 the sliver is visible and widening, so the aliased column's
        ; palette becomes the better of the two. str_attr_phase makes this
        ; happen ONCE per 16-pixel cycle rather than on every pixel, which
        ; section 11 forbids.
        ;
        ; DEFERRING THE ODD-PARITY WRITE BY A FRAME WAS TRIED AND REVERTED.
        ; The idea was to keep a tile column and its attribute bytes out of the
        ; same vertical blank. Measured, it changed the worst frame's queue
        ; occupancy not at all -- skip-if-unchanged already drops more than half
        ; the attribute writes, so the two were rarely co-resident -- and it
        ; would have put a one-frame palette artifact into the coarse-X parity
        ; that M1C_ATTRIBUTE_SEAM_GATE.md measured as exactly zero at every
        ; schedule. Cost with no benefit.
        ;
        ; The VERTICAL BLANK was never the problem -- it runs at 70.7% of
        ; budget at the measured peak. The MAIN THREAD's frame was, and the two
        ; scheduling fixes that mattered are the one-line-per-frame rule and the
        ; occupied-queue deferral, neither of which touches this schedule.
        ; PRODUCTION_FRAME_TIMING.md section 4.4a.
        ; ---- THE MID-STEP OWNERSHIP SWITCH (007-D section 4) ------------
        ; The partner owns the contested quadrant for s = 0..4 and the aliased
        ; column for s = 5..7, so exactly ONE rewrite is needed per 8-pixel
        ; step, at s = 5. str_switched makes it happen once rather than on
        ; every pixel of 5..7, which section 6 forbids.
        ;
        ; At odd coarse X there is no conflict and no switch.
        ; ---- OWNERSHIP IS TRACKED, NOT SCHEDULED BY PHASE NUMBER --------
        ; A write computed during frame s lands in VRAM at frame s+1, so the
        ; owner to write is the one the NEXT displayed frame wants. Which frame
        ; that is depends on the direction of travel: eastward the next phase
        ; is s+1, westward it is s-1.
        ;
        ; A fixed "switch at s = 4" is therefore wrong in one direction, and
        ; measured as such: eastward it produced the target profile, while
        ; reversals kept the old 8-pixel error because westward the next frame
        ; is on the other side of the boundary. 007-D section 4 warned against
        ; carrying over direction-dependent reasoning; this removes the
        ; direction dependence instead, by asking what the next frame needs.
        ;
        ; A rewrite happens only when the answer differs from what VRAM already
        ; holds (str_ownnow), so a stationary camera writes nothing and a
        ; moving one writes twice per 16-pixel cycle -- not once per pixel,
        ; which section 6 forbids.
        jsr attr_track_owner
        jmp record_peak
phase_reset:
        lda #0
        sta str_attr_phase
        sta str_switched
record_peak:
        ; The queue occupancy this frame's streaming built, before the NMI
        ; consumes it. This is the number the vertical-blank budget is about.
        lda ppubuf_len
        cmp str_qpeak
        bcc :+
        sta str_qpeak
:       rts
.endproc

; -----------------------------------------------------------------------------
; cam_tiles -- the camera's tile position into cam_tcol / cam_trow.
;
; Clobbers A only.
; -----------------------------------------------------------------------------
.proc cam_tiles
        lda cam_x
        sta cam_tcol
        lda cam_x + 1
        sta cam_tcol + 1
        lsr cam_tcol + 1
        ror cam_tcol
        lsr cam_tcol + 1
        ror cam_tcol
        lsr cam_tcol + 1
        ror cam_tcol

        lda cam_y
        sta cam_trow
        lda cam_y + 1
        sta cam_trow + 1
        lsr cam_trow + 1
        ror cam_trow
        lsr cam_trow + 1
        ror cam_trow
        lsr cam_trow + 1
        ror cam_trow
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_column -- stream the tile column a horizontal crossing needs.
;
; The window of world columns the nametable holds is [c0+1, c0+32], where the
; member at the aliased column is the LAST one -- the first is behind the
; blanked 8 pixels and is never displayed.
;
;   moving RIGHT: the new member is c0+32, at vcol (c0+32) mod 32 = c0 mod 32
;   moving LEFT:  the new member is c0+1,  at vcol (c0+1)  mod 32
;
; The column covers the 31 tile rows the screen can show. The rest of that
; column is left stale deliberately: the only way to expose it is to move
; vertically, and a vertical move streams a row across all 32 columns, which
; repairs it. Neither axis needs storage proportional to the map.
;
; The write uses the +32 VRAM increment (Q_VERTICAL), so a run of rows costs
; ONE address setup instead of one per row. A run cannot cross the physical
; nametable boundary -- vrow 29 to 30 is a jump from $23A0 to $2800, not +32 --
; so the column is written as up to two runs split at that boundary.
;
; Clobbers A, X, Y, ptr and all main-thread scratch.
; -----------------------------------------------------------------------------
.proc stream_column
        ; ---- which world column, and which direction ----
        lda cam_tcol
        cmp str_col
        lda cam_tcol + 1
        sbc str_col + 1
        bmi moving_left

        ; right: world column = c0 + 32
        lda cam_tcol
        clc
        adc #32
        sta str_tmp0
        lda cam_tcol + 1
        adc #0
        sta str_tmp2
        jmp have_column
moving_left:
        ; left: world column = c0 + 1
        lda cam_tcol
        clc
        adc #1
        sta str_tmp0
        lda cam_tcol + 1
        adc #0
        sta str_tmp2
have_column:
        ; ---- THE EASTERN BOUNDARY GUARD (M1-E-A) ------------------------
        ; THE WINDOW INVARIANT IN THIS ROUTINE'S HEADER IS FALSE AT A CLAMPED
        ; CAMERA. It says the nametable holds world columns [c0+1, c0+32], but
        ; the CAMERA stops before the MAP does: at cam_x == cam_max_x the
        ; rightmost real column is c0+31, so the crossing that happens as the
        ; camera clamps asks for a column one past the end of the map.
        ;
        ; WHAT THAT COST, MEASURED. On the overworld c0 = 32 at the clamp and
        ; the streamed column is world tile column 64 of a 64-column map. Its
        ; physical column is 64 mod 32 = 0, which the 8-pixel mask hides -- but
        ; that column SHARES AN ATTRIBUTE QUADRANT with physical column 1,
        ; which the player can see. `column_metatile`'s blank path clears
        ; str_mtidx, str_mtpal AND str_partpal, so the out-of-range lookup
        ; destroys the VALID PARTNER's palette as well as its own; both staged
        ; arrays came out all zeros while both members of the quadrant wanted
        ; palette 1. The result was the river rendering in the GRASS palette,
        ; 8 px wide at screen x 8-15, 208 px of 240 tall, PERMANENTLY -- the
        ; camera never moves again, so nothing ever repaired it.
        ;
        ; `stream_prepare_scene` already guards the same hazard and its comment
        ; describes the same symptom in the same words. This is the scrolling
        ; path's equivalent. docs/milestones/M1EA_INVESTIGATION.md.
        ;
        ; map_width is in METATILES, so the streamed TILE column is out of
        ; range when (column >> 1) >= map_width.
        lda str_tmp0
        sta tmp0
        lda str_tmp2
        sta tmp1
        lsr tmp1
        ror tmp0                    ; metatile column of the streamed column
        lda tmp1
        bne column_off_map          ; >= 256 metatiles: off every map we build
        lda tmp0
        cmp map_width
        bcc column_in_map
column_off_map:
        ; ---- ACKNOWLEDGE THE CROSSING, STREAM NOTHING -------------------
        ; The cursor MUST advance. Leaving str_col behind cam_tcol would make
        ; stream_update see the same crossing on every frame for as long as the
        ; camera stayed clamped -- a per-frame boundary retry, which is exactly
        ; what the correction is required not to introduce.
        ;
        ; Advancing it is sound rather than merely convenient: the only column
        ; this crossing would have written is the out-of-map one, and every
        ; in-map column the viewport shows was streamed by an earlier
        ; crossing. The nametable is already correct.
        lda cam_x
        sta str_col
        lda cam_x + 1
        sta str_col + 1
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col

        ; ---- AND NOTHING STAGED, SO NOTHING CAN BE REPUBLISHED ----------
        ; attr_stage, attr_stage_part and str_vcol still describe the LAST
        ; REAL crossing. attr_track_owner is gated on str_staged for exactly
        ; this reason -- "nothing to re-own until a column stream has actually
        ; staged palettes" -- so clearing it stops an obsolete staged column
        ; from being written into a quadrant it no longer describes.
        lda #0
        sta str_staged

        ; NOT A REFUSED VRAM OPERATION, and the distinction matters because a
        ; refusal is a resource failure and this is a deliberate no-op. No
        ; queue byte is offered, so str_failed stays as stream_update cleared
        ; it, the attribute mirror is untouched, and str_cols is not advanced
        ; -- a skipped crossing is not a streamed column. The observable
        ; signature of the skip is str_staged == 0 with the camera at its
        ; limit, which needs no counter and so no new persistent RAM.
        rts
column_in_map:

        lda str_tmp0
        and #31
        sta cnt1                    ; vcol, for this routine's own run loop
        sta str_vcol                ; and for the attribute pass, which reads
                                    ; str_vcol. Setting only cnt1 sent every
                                    ; attribute write to whatever column a
                                    ; previous ROW stream had left in
                                    ; str_vcol, so the palettes were applied
                                    ; to the wrong column entirely -- and the
                                    ; skip-if-unchanged check then hid it by
                                    ; reporting most of them as redundant.

        ; ---- stage the 31 rows into row_buf_top, indexed by i ----
        ; row_buf_top is 32 bytes and the full-scene renderer is not running.
        ;
        ; The metatile lookup is CACHED across the two tile rows each metatile
        ; serves, and the palette is captured into attr_stage at the same time,
        ; so the attribute pass that follows performs no map reads.
        lda #$FF
        sta str_mtrow + 1           ; invalidate the cache

        ; ---- THE OTHER CONTESTED MEMBER'S METATILE COLUMN ----------------
        ; The contested quadrant holds physical columns c0 and c0+1 (c0 even).
        ; Which of them is being STREAMED depends on direction:
        ;
        ;   eastward  the streamed world column is c0+32 -> the ALIASED member
        ;   westward  the streamed world column is c0+1  -> the PARTNER member
        ;
        ; So the column whose palette must ALSO be staged is the other one:
        ; c0+1 going east, c0+32 going west. Computing c0+1 unconditionally --
        ; as this did -- means that westward the "other" column is the streamed
        ; column itself, both staged arrays come out identical, and the
        ; ownership decision cannot change anything. That is the whole westward
        ; discrepancy: measured, the crossing overwrote a correct aliased
        ; palette with the partner's while ownership said aliased.
        ;
        ; str_stagedali records which member was streamed, so the capture can
        ; file the two palettes under ALIASED and PARTNER rather than under
        ; STREAMED and OTHER.
        lda cam_x
        sta tmp4
        lda cam_x + 1
        sta tmp5
        lsr tmp5
        ror tmp4
        lsr tmp5
        ror tmp4
        lsr tmp5
        ror tmp4                    ; c0

        ; Which member is being streamed? str_tmp0 holds the world column
        ; stream_column chose: c0+32 eastward, c0+1 westward.
        ; THE SWAP APPLIES ONLY WHERE A CONFLICT EXISTS. A contested quadrant
        ; needs physical columns c0 and c0+1 to share a field, which happens
        ; only when c0 is EVEN. At odd c0 the field's two members hold
        ; ADJACENT world columns -- the halves of one metatile -- so there is
        ; nothing to arbitrate and the streamed column's own palette is simply
        ; correct.
        ;
        ; Swapping unconditionally wrote the far column's palette into a
        ; quadrant that was never contested, and measured as a 16-pixel band
        ; -- a whole metatile column -- at every westward phase.
        lda cam_x
        and #$08
        bne stage_as_streamed       ; odd c0: no conflict

        lda str_tmp0
        sec
        sbc tmp4
        cmp #2                      ; offset 1 = partner, 32 = aliased
        bcc streamed_partner
stage_as_streamed:
        lda #$FF
        sta str_stagedali           ; attr_stage takes the streamed palette
        ; the other contested member, for the even-c0 eastward case; harmless
        ; at odd c0 because nothing reads attr_stage_part there.
        clc
        lda tmp4
        adc #1
        sta tmp4
        bcc :+
        inc tmp5
:       jmp other_ready
streamed_partner:
        lda #0
        sta str_stagedali           ; streamed the PARTNER member (west)
        ; the other member is c0 + 32
        lda tmp4
        clc
        adc #32
        sta tmp4
        bcc :+
        inc tmp5
:
other_ready:
        lsr tmp5
        ror tmp4                    ; the other member's metatile column
        lda tmp5
        bne no_part
        lda tmp4
        cmp map_width
        bcs no_part
        sta str_partcol
        jmp part_ready
no_part:
        lda #$FF
        sta str_partcol
part_ready:

        lda #0
        sta cnt0
stage:
        ; world tile row = r0 + i
        lda cam_trow
        clc
        adc cnt0
        sta str_tmp1
        lda cam_trow + 1
        adc #0
        sta str_tmp3

        lda str_tmp0
        pha
        lda str_tmp2
        pha
        jsr column_metatile
        tay                         ; Y = metatile index

        ; quadrant: this column's parity picks left or right, the row's picks
        ; top or bottom
        lda str_tmp1
        and #$01
        bne bot_half
        lda str_tmp0
        and #$01
        bne tr
        lda mt_tile_tl, y
        jmp staged_byte
tr:     lda mt_tile_tr, y
        jmp staged_byte
bot_half:
        lda str_tmp0
        and #$01
        bne br
        lda mt_tile_bl, y
        jmp staged_byte
br:     lda mt_tile_br, y
staged_byte:
        ldx cnt0
        sta row_buf_top, x
        pla
        sta str_tmp2
        pla
        sta str_tmp0

        ; ---- capture the palette, indexed by QUADRANT ROW ----
        ; attr_stage[j] is the palette of quadrant row j, and quadrant rows
        ; begin at EVEN tile rows because that is where the attribute grid puts
        ; them -- not at the camera's top row, which is wherever the player
        ; happens to be.
        ;
        ; So the index is (cnt0 + (cam_trow & 1)) / 2, not cnt0 / 2. Dropping
        ; the correction shifted every staged palette by one quadrant row
        ; whenever the camera sat on an odd tile row, which is half the time,
        ; and wrote one metatile row's palette into its neighbour's field.
        ;
        ; 60 is even, so a world tile row and its vrow have the same parity and
        ; metatile boundaries coincide with quadrant boundaries. That is what
        ; makes this a one-bit correction rather than a remapping.
        ;
        ; Both tile rows of a metatile land on the same j and store the same
        ; value, so there is no parity test: storing twice is cheaper than
        ; branching, and correct.
        lda cam_trow
        and #$01
        clc
        adc cnt0
        lsr a
        tax
        cpx #16
        bcs no_capture
        ; BOTH candidates are staged. The owner of the contested quadrant
        ; changes WITHIN the 8-pixel step (007-D section 4), so the palette
        ; needed at the switch must already be in RAM -- re-reading the map at
        ; that moment would be a second decode pass, and 007-C measured what
        ; one of those costs.
        ; attr_stage is always the ALIASED member's palette and
        ; attr_stage_part always the PARTNER's, whichever of them was streamed.
        lda str_stagedali
        beq swap_capture
        lda str_mtpal               ; streamed the aliased member
        sta attr_stage, x
        lda str_partpal
        sta attr_stage_part, x
        jmp no_capture
swap_capture:
        lda str_partpal             ; streamed the partner: the OTHER lookup
        sta attr_stage, x           ; is the aliased member
        lda str_mtpal
        sta attr_stage_part, x
no_capture:
        inc cnt0
        lda cnt0
        cmp #31
        beq staged
        jmp stage
staged:
        lda #$FF
        sta str_staged              ; attr_stage/attr_stage_part are real now

        ; ---- write the column as runs, split at the nametable boundary ----
        ; The first run starts at vrow = r0 mod 60 and continues until either
        ; 31 rows are done or vrow reaches 30 or 60.
        lda #0
        sta cnt0                    ; rows written so far
run_loop:
        ; vrow = (r0 + cnt0) mod 60
        lda cam_trow
        clc
        adc cnt0
        sta tmp0
        lda cam_trow + 1
        adc #0
        sta tmp1
reduce60:
        lda tmp1
        bne do_sub60
        lda tmp0
        cmp #VNT_ROWS
        bcc reduced60
do_sub60:
        lda tmp0
        sec
        sbc #VNT_ROWS
        sta tmp0
        lda tmp1
        sbc #0
        sta tmp1
        jmp reduce60
reduced60:
        lda tmp0
        sta tmp4                    ; vrow for this run's first row

        ; how many rows until the boundary at 30 or 60?
        lda tmp4
        cmp #NT_ROWS
        bcc in_first
        lda #VNT_ROWS
        jmp span
in_first:
        lda #NT_ROWS
span:
        sec
        sbc tmp4
        sta tmp5                    ; rows available before the boundary
        ; clamp to the rows remaining
        lda #31
        sec
        sbc cnt0
        cmp tmp5
        bcs use_span
        sta tmp5
use_span:

        ; queue it: address from (vcol, vrow), length tmp5, Q_VERTICAL
        lda cnt1
        sta str_tmp0
        lda tmp4
        sta str_tmp1
        jsr stream_tile_addr        ; tmp0 = high, tmp1 = low
        lda tmp5
        sta tmp3
        lda #Q_VERTICAL
        sta tmp2
        lda #<row_buf_top
        clc
        adc cnt0
        sta ptr
        lda #>row_buf_top
        adc #0
        sta ptr + 1
        jsr stream_queue_bytes
        bcc run_ok
        jsr stream_count_overflow
run_ok:
        lda cnt0
        clc
        adc tmp5
        sta cnt0
        cmp #31
        bcc run_loop

        ; ---- the attribute quadrants this column touches ----
        jsr stream_attr_column

        ; ---- THE CURSOR ONLY ADVANCES IF THE WHOLE LINE WAS ACCEPTED -----
        ; Assignment 007-C section 5. str_failed is raised by
        ; stream_count_overflow, so if any run or any attribute byte of this
        ; column was refused the cursor stays where it was and the next frame
        ; streams the column again.
        ;
        ; Re-streaming is safe because it is idempotent: the same world column
        ; produces the same tile bytes at the same addresses and the same
        ; attribute fields. attr_mirror makes the accepted bytes skip
        ; themselves, so a retry costs only what was actually missed.
        ;
        ; BOUNDED. A retry can only happen while the queue is occupied, and
        ; stream_update refuses to run at all in that case, so at most one
        ; line is outstanding per axis and it clears on the next frame with an
        ; empty queue. There is no backlog to grow.
        lda str_failed
        beq column_accepted
        rts                         ; leave the cursor; retry next frame
column_accepted:

        ; Recomputed from the camera rather than incremented, because the run
        ; loop above reused tmp4 and tmp5. At one pixel per frame the camera
        ; has moved exactly one tile, so this is the same value either way --
        ; and recomputing is what makes a missed frame self-correcting.
        lda cam_x
        sta str_col
        lda cam_x + 1
        sta str_col + 1
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col
        lsr str_col + 1
        ror str_col

        inc str_cols
        bne :+
        inc str_cols + 1
:       lda #0
        sta str_attr_phase
        rts
.endproc

; -----------------------------------------------------------------------------
; cam_tile_col / cam_tile_row -- the camera's tile position, into the inputs
; world_tile_at and world_palette_at expect.
;
; Recomputed on demand rather than held in scratch. stream_attr_apply clobbers
; tmp0-tmp7 on its way through the update queue, so a loop cannot keep the
; camera position there, and six instructions is cheaper than the bookkeeping.
;
; cam_tile_col clobbers only str_tmp0, str_tmp2; cam_tile_row only str_tmp1,
; str_tmp3. Neither touches A's callers' scratch beyond that.
; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; cam_cache_prime -- compute c0 and r0 ONCE for this row-streaming invocation.
;
; Assignment 008-A, Lever 0. The row path called cam_tile_col 48 times and
; cam_tile_row 50 times per crossing -- 98 calls for two values that cannot
; change while it runs, because cam_x and cam_y are written only by
; camera_update, which has already returned. 4,723 measured cycles, 15.8% of a
; frame, recomputing two constants.
;
; The data-flow argument is in docs/milestones/M1D0A_REPORT.md section 1.5.
; The short form: each staging-loop iteration consumes str_tmp0-str_tmp3 in
; place, so the values are destroyed by their own consumers -- which is why the
; cache has to live somewhere the loops do not write, and does.
;
; Clobbers A, str_tmp0-str_tmp3 (via the two routines it calls).
; -----------------------------------------------------------------------------
.proc cam_cache_prime
        jsr cam_tile_col            ; str_tmp0:str_tmp2 = c0
        lda str_tmp0
        sta str_cam_col
        lda str_tmp2
        sta str_cam_col + 1

        jsr cam_tile_row            ; str_tmp1:str_tmp3 = r0
        lda str_tmp1
        sta str_cam_row
        lda str_tmp3
        sta str_cam_row + 1

        lda #1
        sta str_cam_valid
        rts
.endproc

; -----------------------------------------------------------------------------
; cam_cache_col / cam_cache_row -- restore a cached coordinate into the inputs
; world_tile_at and world_palette_at expect.
;
; These exist so that the call sites keep reading str_tmp0-str_tmp3 exactly as
; before. The alternative -- rewriting every consumer to load from the cache
; directly -- would save a further handful of cycles per site and touch far
; more of a qualified routine. Four loads and four stores against a 48-cycle
; recomputation is the smallest justified implementation, which section 5 asks
; for.
;
; cam_cache_col clobbers A, str_tmp0, str_tmp2 -- exactly cam_tile_col's
; contract. cam_cache_row clobbers A, str_tmp1, str_tmp3 -- exactly
; cam_tile_row's. Dropping them in as replacements therefore changes no
; caller's clobber assumptions.
; -----------------------------------------------------------------------------
.proc cam_cache_col
        lda str_cam_col
        sta str_tmp0
        lda str_cam_col + 1
        sta str_tmp2
        rts
.endproc

.proc cam_cache_row
        lda str_cam_row
        sta str_tmp1
        lda str_cam_row + 1
        sta str_tmp3
        rts
.endproc

.proc cam_tile_col
        lda cam_x
        sta str_tmp0
        lda cam_x + 1
        sta str_tmp2
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0
        lsr str_tmp2
        ror str_tmp0
        rts
.endproc

.proc cam_tile_row
        lda cam_y
        sta str_tmp1
        lda cam_y + 1
        sta str_tmp3
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1
        lsr str_tmp3
        ror str_tmp1
        rts
.endproc

; -----------------------------------------------------------------------------
; vrow_reduce -- reduce a 16-bit row number modulo 60, in place.
;   tmp0:tmp1 in, tmp0 out (0..59)
; -----------------------------------------------------------------------------
.proc vrow_reduce
loop:
        lda tmp1
        bne sub
        lda tmp0
        cmp #VNT_ROWS
        bcc done
sub:
        lda tmp0
        sec
        sbc #VNT_ROWS
        sta tmp0
        lda tmp1
        sbc #0
        sta tmp1
        jmp loop
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_track_owner -- rewrite the contested quadrant when, and only when, the
; owner the NEXT displayed frame wants differs from the one VRAM holds.
;
;   next phase  = s + 1 travelling east, s - 1 travelling west
;   owner(p)    = the partner while p <= ATTR_OWN_PARTNER_MAX, else the aliased
;                 column -- and always the aliased column at odd coarse X,
;                 where the two members of the field are halves of one metatile
;                 and share a palette anyway
;
; Direction comes from cam_x against cam_shown_x: stream_update runs before
; camera_commit, so cam_shown_x is still the previous frame's camera. Equal
; means the camera did not move, and nothing is written.
;
; A next phase outside 0..7 means the coarse column changes this frame, so a
; crossing is about to re-stage the column and write it; this routine leaves
; that to it.
;
; Clobbers A, X, Y, ptr, all tmp, str_tmp*, str_i -- it may call
; stream_attr_quadrants.
; -----------------------------------------------------------------------------
.proc attr_track_owner
        ; Ownership for the viewport ABOUT TO BE PRESENTED, which is the one
        ; cam_x already describes -- no phase adjustment, no direction test.
        ;
        ; THE SYNCHRONISATION, because 007-E section 4 asks for it explicitly
        ; and because getting it wrong is what broke westward travel:
        ;
        ;   frame N   main thread: stream_update queues from cam_x, then
        ;                          camera_commit copies cam_x -> cam_shown
        ;   frame N+1 NMI: flushes that queue AND writes the scroll registers
        ;                  from cam_shown
        ;   frame N+1 displays the queued attributes together with the scroll
        ;             they were computed for
        ;
        ; So a write prepared from cam_x is presented with cam_x's scroll. The
        ; queue and the committed camera are already in step, and ownership
        ; must be computed for cam_x itself.
        ;
        ; The 007-D candidate computed it for "the next phase" and chose that
        ; phase by travel direction. That double-counted a latency which does
        ; not exist. Eastward the error cancelled, because the coarse column
        ; changes at s = 0 where the artifact is 0 either way; westward the
        ; column changes at s = 7, where the stale choice is displayed at the
        ; widest phase -- which is precisely the 7 px that was measured and
        ; could not be explained.
        ;
        ; An earlier probe appeared to show a one-frame lag and was itself off
        ; by one: it compared VRAM after frame N, which the NMI had filled from
        ; frame N-1's queue, against cam_x as of frame N.
        ;
        ; Writes only when ownership actually changes, so a stationary camera
        ; writes nothing and a moving one writes twice per 16-pixel cycle.
        ; Nothing to re-own until a column stream has actually staged
        ; palettes. A freshly loaded scene has already been drawn correctly by
        ; stream_prepare_scene, and attr_stage is still zeroed.
        lda str_staged
        beq no_change

        ; ---- AND ONLY WHILE THE STAGED COLUMN IS STILL THE CONTESTED ONE --
        ; attr_stage, attr_stage_part and str_vcol all describe the column of
        ; the LAST crossing. Re-owning a quadrant means rewriting it from those
        ; arrays, which is only meaningful while that column is still the
        ; aliased one -- physical column (cam_x / 8) mod 32.
        ;
        ; Without this the rewrite fired after the camera had moved on, and
        ; applied a stale column's palettes to a quadrant that had since become
        ; an ordinary middle column. Measured against the accepted baseline on
        ; the same reversal-heavy route: 9 of 20 samples carried mid-screen
        ; palette errors, up to 36 at once, where the baseline had none. The
        ; artifact was nowhere near either edge, so neither the seam
        ; qualification nor a short walk saw it -- only the 36,230-frame run.
        lda cam_x
        sta tmp6
        lda cam_x + 1
        sta tmp7
        lsr tmp7
        ror tmp6
        lsr tmp7
        ror tmp6
        lsr tmp7
        ror tmp6
        ; The staged column must share the CONTESTED QUADRANT -- not merely
        ; equal the aliased column. The quadrant's two members are physical
        ; columns (c0 mod 32) and its pair partner, so comparing the pair
        ; indices (the column number with bit 0 masked off) accepts either
        ; member and rejects anything else.
        ;
        ; Requiring equality with the aliased column was too strict: westward
        ; the streamed column is (c0+1) mod 32, so it blocked re-ownership in
        ; that direction entirely and put phase 0 back to 8 px.
        lda tmp6
        and #$1E                    ; (c0 mod 32) with bit 0 cleared
        sta tmp7
        lda str_vcol
        and #$1E
        cmp tmp7
        bne no_change
        jsr attr_set_owner
        lda str_usepart
        cmp str_ownnow
        beq no_change
        sta str_ownnow
        jmp stream_attr_quadrants
no_change:
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_set_owner -- decide which column owns the contested quadrant NOW.
;
; Sets str_usepart: non-zero when the visible PARTNER owns it, zero when the
; aliased column does. stream_attr_quadrants reads it to pick its source array.
;
; THE DERIVATION, because section 4 of 007-D requires it be derived from actual
; visible pixel ownership rather than inherited from the old direction-based
; wording. With fine scroll s = cam_x & 7 and coarse column C = cam_x >> 3:
;
;   * physical column C appears TWICE, because the ring is 32 columns wide: at
;     screen x 0..7-s and again at x 256-s..255. The first occurrence is
;     entirely inside the 8-pixel mask whatever s is, so the aliased column's
;     VISIBLE width is s, at the right edge.
;   * its partner C+1 appears once, at x 8-s..15-s, of which the mask hides
;     x < 8 -- so its VISIBLE width is 8-s, at the left edge.
;   * they share an attribute field only when C is EVEN. When C is odd the two
;     members of the field hold adjacent world columns, which are the two
;     halves of one metatile and therefore the same palette: no conflict, and
;     the aliased palette is simply correct.
;
; Favour the wider, so the error is min(s, 8-s): 0 1 2 3 4 3 2 1 across the
; step, maximum 4. ATTR_OWN_PARTNER_MAX in world.inc fixes the tie at s = 4.
;
; DIRECTION DOES NOT ENTER THIS. The old implementation reasoned about
; travelling left versus right; visible width does not care. Travelling west,
; cam_x decreases and s runs 7,6,5,... -- the same s gives the same ownership,
; which is why reversals need no special case and why the measurement shows
; none.
;
; Clobbers A.
; -----------------------------------------------------------------------------
.proc attr_set_owner
        lda cam_x
        and #$08
        bne aliased_owns            ; odd coarse X: no conflict exists
        lda cam_x
        and #$07
        cmp #ATTR_OWN_PARTNER_MAX + 1
        bcs aliased_owns            ; s > 4: the aliased sliver is wider
        lda #$FF
        sta str_usepart
        rts
aliased_owns:
        lda #0
        sta str_usepart
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_attr_quadrants -- write the attribute BYTES a column touches.
;
;   str_vcol = physical column
;   attr_stage[0..15] = the palette of each of the column's 16 quadrant rows,
;                       indexed by quadrant row, aligned to the attribute grid
;
; EIGHT OR NINE queue commands, not sixteen, and which of the two depends on
; the camera. A column is one quadrant wide and 31 tile rows tall, which is 16
; quadrant rows, and those live in only 8 attribute BYTES because one byte
; spans four tile rows. Writing each field as its own command cost sixteen
; commands and sixteen payload bytes for eight bytes of actual change.
;
; THAT WAS NOT A STYLE PROBLEM. Measured, the sixteen-command version made the
; vblank-critical NMI interval long enough to matter; grouping both of a byte's
; quadrant fields into one write is the fix. See PRODUCTION_FRAME_TIMING.md §4.
;
; WHY IT GROUPS BY A COMPUTED INDEX RATHER THAN PAIRING 2k WITH 2k+1. The first
; version assumed quadrant rows 2k and 2k+1 share byte k and cover tile rows
; r0 + 4k .. r0 + 4k + 3. That is only true when r0 is a multiple of FOUR. The
; attribute byte boundaries are fixed in VRAM at every fourth tile row; the
; camera's top row is wherever the player left it. At r0 = 14 the four rows of
; k = 0 straddle TWO bytes, the second field merged into the first byte's index,
; and a neighbouring metatile's palette was destroyed -- permanently, because
; attr_mirror then recorded the wrong value as sent and skip-if-unchanged
; refused to repair it. It was caught by the displayed-region oracle as a run of
; metatiles exactly 16 metatile columns from the camera, which is the ring
; period, and the symptom grew by one metatile per column crossed.
;
; A column therefore touches 9 bytes when r0 mod 4 is not 0, since 31 tile rows
; starting at an unaligned row reach into one more byte row. Q_WORST_COLUMN in
; world.inc accounts for the 9.
;
; Clobbers A, X, Y, ptr, all tmp, str_tmp*, str_i, str_qbyte, str_qnew,
; str_winbase, str_keep, str_row_phys, str_sel_pal.
.proc stream_attr_quadrants
        ; ---- qrow0: the first quadrant row, rounded DOWN to an even row ----
        ; The camera's top tile row may be the BOTTOM half of a metatile, in
        ; which case the quadrant containing it starts one row above the screen.
        ; Its palette is still that metatile's, and the metatile's other half
        ; is on screen, so writing it is correct.
        lda cam_trow
        and #$FE
        sta str_winbase
        lda cam_trow + 1
        sta str_keep

        lda #$FF
        sta str_qbyte               ; nothing accumulated yet
        lda #0
        sta str_i
loop:
        ; ---- vrow of quadrant row str_i ----
        lda str_i
        asl a
        clc
        adc str_winbase
        sta tmp0
        lda str_keep
        adc #0
        sta tmp1
        jsr vrow_reduce             ; tmp0 = vrow mod 60
        lda tmp0
        sta str_row_phys

        ; ---- which attribute byte does this quadrant row live in? ----
        lda str_vcol
        sta str_tmp0
        lda str_row_phys
        sta str_tmp1
        jsr attr_index
        sta str_qnew

        ; A NEW BYTE: flush the one being accumulated first.
        cmp str_qbyte
        beq accumulate
        lda str_qbyte
        cmp #$FF
        beq nothing_pending
        sta tmp5
        jsr attr_queue_byte
nothing_pending:
        lda str_qnew
        sta str_qbyte
accumulate:
        lda str_qbyte
        sta tmp5

        ; ---- merge this quadrant row's palette into it ----
        ; Which staged array is the current owner's -- attr_set_owner decided.
        ldx str_i
        lda str_usepart
        beq own_aliased
        lda attr_stage_part, x
        jmp own_got
own_aliased:
        lda attr_stage, x
own_got:
        sta str_sel_pal
        lda str_vcol
        sta str_tmp0
        lda str_row_phys
        sta str_tmp1
        jsr attr_merge_field

        inc str_i
        lda str_i
        cmp #16
        beq flush
        jmp loop
flush:
        lda str_qbyte
        cmp #$FF
        beq done
        sta tmp5
        jmp attr_queue_byte
done:
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_merge_field -- put str_sel_pal into one quadrant of the shadow.
;
;   str_tmp0 = vcol, str_tmp1 = vrow, str_sel_pal = palette
;
; Shadow only: nothing is queued, and the PPU is never read. The caller writes
; the finished byte once.
;
; Clobbers A, X, Y, tmp4, tmp6, tmp7, str_tmp2, str_tmp3.
; -----------------------------------------------------------------------------
.proc attr_merge_field
        lda str_sel_pal
        and #MT_PALETTE_MASK
        sta tmp4
        jsr attr_shift
        sta tmp6

        lda tmp4
        ldy tmp6
        beq val_done
val_shift:
        asl a
        dey
        bne val_shift
val_done:
        sta tmp7

        lda #$03
        ldy tmp6
        beq mask_done
mask_shift:
        asl a
        dey
        bne mask_shift
mask_done:
        eor #$FF
        ldx tmp5
        and attr_shadow, x
        ora tmp7
        sta attr_shadow, x
        rts
.endproc

; -----------------------------------------------------------------------------
; attr_queue_byte -- queue shadow byte tmp5 to its attribute address.
;
; Skips the write when the byte already holds what VRAM holds. The shadow
; mirrors VRAM exactly, so a byte that has not changed needs no transfer, and
; along vertically uniform terrain most do not.
;
; Clobbers A, X, Y, ptr, tmp0-tmp3.
; -----------------------------------------------------------------------------
.proc attr_queue_byte
        ldx tmp5
        lda attr_shadow, x
        cmp attr_mirror, x
        beq unchanged
        ; NOTE: attr_mirror is NOT updated here. It is updated only after the
        ; queue has ACCEPTED the byte -- see accepted: below. Recording the
        ; byte as sent before offering it to the queue is the defect
        ; Assignment 007-C section 5 names: a refusal then left the mirror
        ; claiming VRAM held a value it had never been given, and
        ; skip-if-unchanged declined to retry it for the rest of the session.

        ; address = (index < 64 ? $23C0 : $2BC0) + (index & 63)
        cpx #64
        bcc first_nt
        lda #>NT_ATTR_SECOND
        sta tmp0
        lda #<NT_ATTR_SECOND
        jmp addr_low
first_nt:
        lda #>NT_ATTR_BASE
        sta tmp0
        lda #<NT_ATTR_BASE
addr_low:
        sta tmp1
        txa
        and #63
        clc
        adc tmp1
        sta tmp1
        bcc no_carry
        inc tmp0
no_carry:
        ldx tmp5
        lda attr_shadow, x
        sta scene_tmp
        lda #<scene_tmp
        sta ptr
        lda #>scene_tmp
        sta ptr + 1
        lda #0
        sta tmp2
        lda #1
        sta tmp3
        jsr stream_queue_bytes
        bcs overflow

        ; ---- ACCEPTED: now, and only now, record it as sent ----
        ldx tmp5
        lda attr_shadow, x
        sta attr_mirror, x
        inc str_attrs
        bne ok
        inc str_attrs + 1
ok:     rts
overflow:
        ; Refused. attr_mirror still describes what VRAM actually holds, so
        ; the next crossing that touches this byte will find it unequal and
        ; offer it again. Nothing is lost; it is deferred.
        jmp stream_count_overflow
unchanged:
        inc str_skipped
        bne :+
        inc str_skipped + 1
:       rts
.endproc

; -----------------------------------------------------------------------------
; stream_attr_column -- the crossing-frame half of the approved schedule.
;
; At the crossing the camera's fine offset is zero, so the aliased column has
; no visible right-edge sliver. The approved schedule is LATE at phase zero:
; leave the quadrant holding the palette of the column that IS visible.
;
; When coarse X is ODD there is no conflict -- the quadrant boundary falls
; between quadrants -- and the aliased column's own palette is written.
;
; When coarse X is EVEN the conflict exists and the visible partner's palette
; is already in the shadow and in VRAM from before, so the correct action is to
; write NOTHING. That is what makes phase zero cost zero queue commands and
; produce zero artifact.
; -----------------------------------------------------------------------------
.proc stream_attr_column
        ; The crossing frame is s = 0, where the partner always owns the
        ; quadrant: the aliased column has no visible width at all there. The
        ; decision is still taken by attr_set_owner rather than assumed, so
        ; there is one place that knows the policy.
        jsr attr_set_owner
        lda str_usepart
        sta str_ownnow              ; VRAM will hold this owner
        jmp stream_attr_quadrants
.endproc


; -----------------------------------------------------------------------------
; stream_attr_switch -- hand the contested quadrant to the aliased column.
;
; Called once per 8-pixel step, at s = ATTR_OWN_PARTNER_MAX + 1, when the
; aliased column's right-edge sliver becomes the wider of the two visible
; occurrences. Replaces the old phase-one "early" fix-up, whose schedule
; 007-D section 4 supersedes.
;
; Clobbers A, X, Y, ptr, all tmp, str_tmp*, str_i.
; -----------------------------------------------------------------------------
.proc stream_attr_switch
        ; Hand the contested quadrant to the aliased column, because from the
        ; next displayed frame its right-edge sliver is the wider of the two.
        ; attr_stage still holds that column's palettes from the crossing, so
        ; this costs no map reads -- and only the attribute bytes that actually
        ; change are queued, because attr_mirror suppresses the rest.
        ;
        ; The owner is forced rather than asked: attr_set_owner answers for the
        ; frame being displayed NOW, and this write is for the next one. One
        ; function per question is clearer than a function that has to know
        ; which frame its caller meant.
        lda #0
        sta str_usepart             ; the aliased column owns it from s+1
        jmp stream_attr_quadrants
.endproc

; -----------------------------------------------------------------------------
; stream_row -- stream the tile row a vertical crossing needs.
;
;   moving DOWN: world row r0 + 30, written 30 rows ahead of the picture
;   moving UP:   world row r0, which becomes the top visible row THIS frame.
;                It is queued during the vertical blank before that frame is
;                displayed, so the content is right when it appears.
;
; A row is 32 contiguous VRAM bytes and its eight attribute bytes are also
; contiguous, so a row costs TWO queue commands against a column's nine.
;
; Clobbers A, X, Y, ptr, all tmp, str_tmp*, str_i.
; -----------------------------------------------------------------------------
.proc stream_row
        ; ---- the camera's tile position, ONCE for this whole invocation ----
        ; Lever 0, Assignment 008-A. c0 and r0 cannot change while this routine
        ; runs: cam_x and cam_y are written only by camera_update, which the
        ; main loop has already run. Every one of the 98 call sites this
        ; replaced wanted the same two values.
        ; docs/milestones/M1D0A_REPORT.md section 1.
        jsr cam_cache_prime

        ; ---- direction, from the cursor ----
        lda cam_trow
        cmp str_row
        lda cam_trow + 1
        sbc str_row + 1
        bmi going_up
        lda #$00
        sta str_dir
        jmp stage
going_up:
        lda #$FF
        sta str_dir

stage:
        ; ---- stage 32 tiles into row_buf_bot, indexed by physical column ----
        lda #0
        sta str_i
stage_loop:
        ; ---- world column = c0 + 1 + str_i, read straight from the cache ----
        ; The two additions are folded: (c0 + 1) + str_i is one 16-bit add of
        ; (str_i + 1) to the cached c0. Identical result, and it removes the
        ; intermediate store the two-step version needed.
        lda str_i
        clc
        adc #1                      ; the window starts at c0 + 1
        clc
        adc str_cam_col
        sta str_tmp0
        lda str_cam_col + 1
        adc #0
        sta str_tmp2
        lda str_tmp0
        and #31
        sta str_vcol                ; physical column for this world column

        ; ---- world row: r0 + 30 travelling south, r0 itself travelling north
        lda str_dir
        bne up_row
        lda str_cam_row             ; down: r0 + 30
        clc
        adc #SCREEN_TILES_Y
        sta str_tmp1
        lda str_cam_row + 1
        adc #0
        sta str_tmp3
        jmp row_ready
up_row:
        lda str_cam_row             ; up: r0 itself
        sta str_tmp1
        lda str_cam_row + 1
        sta str_tmp3
row_ready:
        jsr world_tile_at
        ldx str_vcol
        sta row_buf_bot, x

        inc str_i
        lda str_i
        cmp #VNT_COLS
        beq staged
        jmp stage_loop
staged:

        ; ---- the physical row, modulo 60 ----
        jsr cam_cache_row
        lda str_dir
        bne up_addr
        lda str_tmp1
        clc
        adc #SCREEN_TILES_Y
        sta tmp0
        lda str_tmp3
        adc #0
        sta tmp1
        jmp reduce
up_addr:
        lda str_tmp1
        sta tmp0
        lda str_tmp3
        sta tmp1
reduce:
        jsr vrow_reduce
        lda tmp0
        sta str_i                   ; keep the physical row

        ; ---- queue the 32 tiles, one command ----
        lda #0
        sta str_tmp0                ; column 0
        lda str_i
        sta str_tmp1
        jsr stream_tile_addr        ; tmp0 = high, tmp1 = low
        lda #NT_TILES_W
        sta tmp3
        lda #0
        sta tmp2
        lda #<row_buf_bot
        sta ptr
        lda #>row_buf_bot
        sta ptr + 1
        jsr stream_queue_bytes
        bcc tiles_ok
        jsr stream_count_overflow
tiles_ok:

        ; ---- the row's eight attribute bytes, one command ----
        ; A tile row touches one quadrant row of the attribute table, and its
        ; eight bytes are consecutive, so they go as a single run out of the
        ; shadow. Every quadrant of those bytes is refreshed from the world,
        ; which is correct because a row spans all 32 columns.
        jsr stream_row_attrs

        ; ---- the cursor, on the same contract as the column ----
        lda str_failed
        beq row_accepted
        jmp row_done                ; refused: leave the cursor, retry
row_accepted:
        jsr cam_cache_row
        lda str_tmp1
        sta str_row
        lda str_tmp3
        sta str_row + 1
        inc str_rows
        bne :+
        inc str_rows + 1
:
row_done:
        ; The cache's lifetime ENDS HERE. Assignment 008-A section 5 forbids a
        ; persistent cross-frame cached camera coordinate, and one would be
        ; wrong by a pixel the moment camera_update ran again. Clearing the
        ; flag on both exits means a reader outside this invocation is
        ; detectable rather than silently served a stale coordinate --
        ; EmulatedStreamingCoordinateCache is the test that looks.
        lda #0
        sta str_cam_valid
        rts
.endproc

; -----------------------------------------------------------------------------
; stream_row_attrs -- refresh the attribute row a streamed tile row lands in.
;
;   str_i = physical row (0..59)
;
; All four quadrant fields of the eight bytes are rebuilt from world data,
; because a tile row crosses every column and the row's own quadrant is the
; only one that changed. The eight bytes are then written as ONE run.
;
; Clobbers A, X, Y, ptr, all tmp, str_tmp*, str_vcol.
; -----------------------------------------------------------------------------
.proc stream_row_attrs
        lda str_i
        sta str_row_phys

        ; rebuild the eight shadow bytes for this quadrant row
        lda #0
        sta str_vcol                ; stepping by 2: one per quadrant column
build:
        ; The world column whose ring position is str_vcol. The window is
        ; [c0+1, c0+32] and 32 consecutive values cover every residue exactly
        ; once, so the member is c0 + 1 + ((str_vcol - (c0+1)) mod 32).
        ;
        ; The subtraction needs its OWN carry. An earlier version wrote
        ; `sec / sbc str_tmp0 / sbc #1`, where the second sbc borrowed from
        ; the first's result -- so the column was off by one whenever the
        ; first subtraction borrowed, and a streamed row applied its palettes
        ; one column over for part of its width.
        ; c0 comes from the cache primed by stream_row. str_winbase is the low
        ; byte of c0 + 1, which is invariant too -- but it is one add from the
        ; cached value, and keeping it per-iteration leaves the subtraction
        ; below byte-for-byte as it was.
        lda str_cam_col
        clc
        adc #1
        sta str_winbase             ; low byte of c0 + 1
        lda str_vcol
        sec
        sbc str_winbase
        and #31

        ; ---- THE ALIASED MEMBER MUST NOT WIN THE CONTESTED QUADRANT ------
        ; The same correction the scene-load attribute pass needed, for the
        ; same reason. Offset 31 is world column c0+32: the column arriving at
        ; the right edge, which the mask hides at the left. It shares a
        ; quadrant with the VISIBLE column c0+1, and the approved schedule
        ; gives the quadrant to the visible member.
        ;
        ; Without this, VERTICAL travel undid the horizontal path's work: a
        ; streamed row refreshes every quadrant of the bytes it touches, so it
        ; rewrote the contested field with the hidden column's palette and
        ; reintroduced an 8-pixel error at x 8..15. It was measured at the
        ; CLAMPED eastern edge, where no column crossing can ever occur to
        ; repair it -- a persistent artifact on a stationary camera, which is
        ; the case 007-C section 4 singles out.
        ; ---- THE CONTESTED MEMBER GOES TO WHOEVER OWNS IT NOW ------------
        ; Offset 31 is the aliased column (world c0+32); offset 0 is its
        ; visible partner (world c0+1). A streamed row refreshes every quadrant
        ; of the bytes it touches, so if it always picked one of them it would
        ; overwrite the horizontal path's decision -- which 007-C measured as a
        ; persistent 8-pixel error at the clamped edge, and which 007-D
        ; section 6 requires cannot happen.
        ;
        ; So the row asks the same question the column does.
        cmp #31
        bne row_member_resolved
        pha
        jsr attr_set_owner
        lda str_usepart
        beq row_keep_aliased
        pla
        lda #0                      ; the partner owns it
        jmp row_member_resolved
row_keep_aliased:
        pla                         ; the aliased column owns it: offset 31
row_member_resolved:
        clc
        adc str_winbase
        sta str_tmp0
        ; The high byte comes from the CACHE, not from str_tmp2. The old code
        ; read str_tmp2 because cam_tile_col had just written c0's high byte
        ; there; with the call hoisted, str_tmp2 holds whatever the previous
        ; iteration left, so it has to be reloaded from the cache. This is
        ; exactly the kind of place a hoist goes wrong, and
        ; EmulatedStreamingCoordinateCache's negative control is pointed at it.
        lda str_cam_col + 1
        adc #0
        sta str_tmp2

        lda str_dir
        bne u
        lda str_cam_row
        clc
        adc #SCREEN_TILES_Y
        sta str_tmp1
        lda str_cam_row + 1
        adc #0
        sta str_tmp3
        jmp pal
u:
        lda str_cam_row
        sta str_tmp1
        lda str_cam_row + 1
        sta str_tmp3
pal:
        jsr world_palette_at
        sta str_sel_pal

        lda str_vcol
        sta str_tmp0
        lda str_row_phys
        sta str_tmp1
        jsr attr_index
        tax
        jsr attr_shift
        tay
        lda #$03
        cpy #0
        beq m
ms:     asl a
        dey
        bne ms
m:      eor #$FF
        and attr_shadow, x
        sta str_keep

        lda str_vcol
        sta str_tmp0
        lda str_row_phys
        sta str_tmp1
        jsr attr_shift
        tay
        lda str_sel_pal
        cpy #0
        beq v
vs:     asl a
        dey
        bne vs
v:      ora str_keep
        sta attr_shadow, x

        lda str_vcol
        clc
        adc #2
        sta str_vcol
        cmp #VNT_COLS
        bcs built
        jmp build
built:
        ; ---- one run of eight contiguous bytes ----
        lda str_row_phys
        cmp #NT_ROWS
        bcc first_nt
        sec
        sbc #NT_ROWS
        sta tmp4
        lda #>NT_ATTR_SECOND
        sta tmp0
        lda #<NT_ATTR_SECOND
        sta tmp1
        lda #64
        jmp shadow_base
first_nt:
        sta tmp4
        lda #>NT_ATTR_BASE
        sta tmp0
        lda #<NT_ATTR_BASE
        sta tmp1
        lda #0
shadow_base:
        sta tmp5                    ; shadow half offset
        lda tmp4
        lsr a
        lsr a                       ; quadrant row = row / 4
        asl a
        asl a
        asl a                       ; * 8 bytes
        sta tmp6
        clc
        adc tmp1
        sta tmp1
        bcc :+
        inc tmp0
:
        lda #<attr_shadow
        clc
        adc tmp5
        adc tmp6
        sta ptr
        lda #>attr_shadow
        adc #0
        sta ptr + 1
        lda #8
        sta tmp3
        lda #0
        sta tmp2
        jsr stream_queue_bytes
        bcc ok
        jmp stream_count_overflow
ok:     lda str_attrs
        clc
        adc #8
        sta str_attrs
        bcc :+
        inc str_attrs + 1
:
        ; keep the mirror in step with what was just sent
        lda #0
        sta str_i
mirror_row:
        lda tmp5
        clc
        adc tmp6
        clc
        adc str_i
        tax
        lda attr_shadow, x
        sta attr_mirror, x
        inc str_i
        lda str_i
        cmp #8
        bne mirror_row
        rts
.endproc
