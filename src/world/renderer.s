; -----------------------------------------------------------------------------
; renderer.s -- the production map renderer.
;
; Renders a viewport-sized region of a compiled map into the nametable from
; metatile resources in PRG ROM. Engine-owned: nothing here knows what the map
; depicts.
;
; THE CENTRAL IDEA. The working set is one metatile ROW, not one map. A
; 32x30-metatile map is 960 bytes in ROM; rendering it costs 64 bytes of RAM
; and never copies the map anywhere. That is what lets maps grow to the format
; limit without the 2 KiB of internal RAM becoming the constraint, which
; Assignment 005 section 9 requires.
;
; ADDRESSING. The tileset is in PRG bank 0, linked at $8000 and mapped into
; window A; the maps are in PRG bank 1, linked at $A000 and mapped into window
; B. Both stay mapped for the whole of M1-A, so a metatile lookup is one
; indexed load with no bank switch and no pointer arithmetic. The banking
; contract allows this: resources are READ through a mapped window and never
; executed, and the engine itself lives entirely in the two fixed banks.
;
; PPU ACCESS. A whole scene is far more than a vertical blank can carry, so
; scene loading runs in forced blank -- which Assignment 005 section 12 permits
; and FRAME_TIMING.md requires for bulk access. The renderer never writes a PPU
; register with rendering enabled; incremental updates for M1-C go through the
; bounded update queue instead, and world_render_row is written so that path
; can reuse it.
;
; ATTRIBUTE ALIGNMENT. One NES attribute byte selects the palette for a 32x32
; pixel area, which is exactly 2x2 metatiles. The renderer therefore takes the
; palette of the TOP-LEFT metatile of each 2x2 block, and the asset pipeline
; rejects any map whose 2x2 blocks disagree -- so the rule is enforced at build
; time and the renderer's choice is never actually a choice. It also means the
; view origin must be on an even metatile boundary, or every attribute cell
; would straddle two blocks. world_set_view enforces that.
;
; References:
;   https://www.nesdev.org/wiki/PPU_nametables       (read 2026-12-06)
;   https://www.nesdev.org/wiki/PPU_attribute_tables (read 2026-12-06)
; -----------------------------------------------------------------------------

.include "world.inc"

.segment "WORLD"

; -----------------------------------------------------------------------------
; world_configure_banks -- map the resource banks and the background CHR.
;
; Called once at boot and after any operation that could have disturbed
; banking. Idempotent.
;
; Clobbers A, X.
; -----------------------------------------------------------------------------
.proc world_configure_banks
        lda #WORLD_BANK_TILESET
        jsr mmc3_set_prg_a          ; bank 0 -> window A ($8000)
        lda #WORLD_BANK_MAPS
        jsr mmc3_set_prg_b          ; bank 1 -> window B ($A000)

        ; Background pattern table: PPU $0000-$07FF from R0, $0800-$0FFF from
        ; R1. The 2 KiB registers ignore bit 0, so these select CHR units 0-1
        ; and 2-3 respectively.
        lda #WORLD_CHR_BG_R0
        ldx #0
        jsr mmc3_set_chr_reg
        lda #WORLD_CHR_BG_R1
        ldx #1
        jsr mmc3_set_chr_reg
        rts
.endproc

; -----------------------------------------------------------------------------
; world_load_map -- A = map id. Reads the compiled header into zero page.
;
; Returns carry SET and leaves the previous map loaded if the id is out of
; range or the resource is not a map this engine revision understands. A
; caller that ignores the carry renders the previous scene, which is a visible
; and debuggable outcome; rendering a rejected resource would be noise.
;
; Clobbers A, X, Y, ptr, tmp0.
; -----------------------------------------------------------------------------
.proc world_load_map
        cmp #WORLD_MAP_COUNT
        bcc in_range
        sec                         ; unknown map id
        rts
in_range:
        sta tmp0

        ; ptr = world_map_table[id]. The table holds 16-bit pointers, so the
        ; index is doubled; a map count of 128 or more would need a different
        ; table, and WORLD_MAP_COUNT is generated so a test can catch that.
        asl a
        tax
        lda world_map_table, x
        sta ptr
        lda world_map_table + 1, x
        sta ptr + 1

        ; Reject anything that is not a map of a version we implement, BEFORE
        ; believing any other field in it.
        ldy #MAP_OFF_MAGIC
        lda (ptr), y
        cmp #MAP_MAGIC0
        bne reject
        iny
        lda (ptr), y
        cmp #MAP_MAGIC1
        bne reject
        ldy #MAP_OFF_VERSION
        lda (ptr), y
        cmp #WORLD_MAP_VERSION
        bne reject

        ldy #MAP_OFF_ID
        lda (ptr), y
        sta map_id
        ldy #MAP_OFF_WIDTH
        lda (ptr), y
        sta map_width
        ldy #MAP_OFF_HEIGHT
        lda (ptr), y
        sta map_height
        ldy #MAP_OFF_PALETTE
        lda (ptr), y
        sta map_palette
        ldy #MAP_OFF_ROWS
        lda (ptr), y
        sta map_rows_ptr
        iny
        lda (ptr), y
        sta map_rows_ptr + 1

        ; The authored initial view. world_set_view re-validates it rather
        ; than trusting the resource, because a map that asks for a view
        ; outside itself would otherwise read whatever follows it in the bank.
        ldy #MAP_OFF_VIEW_X
        lda (ptr), y
        tax
        ldy #MAP_OFF_VIEW_Y
        lda (ptr), y
        tay
        txa
        jsr world_set_view
        clc
        rts
reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; world_set_view -- A = metatile x, Y = metatile y. Sets the viewport origin.
;
; Returns carry SET and leaves the view unchanged if the origin is odd or would
; show metatiles outside the map.
;
; Odd origins are refused because the attribute grid is anchored to the
; nametable: a view starting on an odd metatile would put every 2x2 palette
; block half in one attribute cell and half in the next, and the palette
; guarantee the asset pipeline establishes would silently stop holding.
;
; Clobbers A, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc world_set_view
        sta tmp0                    ; wanted x
        sty tmp1                    ; wanted y

        lda tmp0
        and #$01
        bne reject                  ; odd x
        lda tmp1
        and #$01
        bne reject                  ; odd y

        ; x must satisfy x + VIEW_MT_W <= map_width.
        lda tmp0
        clc
        adc #VIEW_MT_W
        bcs reject                  ; wrapped: absurd origin
        cmp map_width
        beq x_ok
        bcs reject
x_ok:
        lda tmp1
        clc
        adc #VIEW_MT_H
        bcs reject
        cmp map_height
        beq y_ok
        bcs reject
y_ok:
        lda tmp0
        sta view_mt_x
        lda tmp1
        sta view_mt_y
        clc
        rts
reject:
        sec
        rts
.endproc

; -----------------------------------------------------------------------------
; world_load_palettes -- write the active map's background palettes.
;
; Forced blank only. Writes all four background palettes from the tileset
; resource. Entry 0 of each is the shared backdrop; the asset pipeline has
; already proved they agree, so writing all four is safe in any order.
;
; Sprite palettes ($3F10-$3F1F) are left alone: M1-A renders no sprites, and
; writing a palette for a layer that does not exist would be the speculative
; work the project's rules forbid.
;
; Clobbers A, X, Y, tmp0, tmp1.
; -----------------------------------------------------------------------------
.proc world_load_palettes
        ; Reading PPUSTATUS clears the address latch, so the two PPUADDR writes
        ; below are interpreted as high-then-low whatever happened before.
        lda PPUSTATUS
        lda #$3F
        sta PPUADDR
        lda #$00
        sta PPUADDR
        ; PPUDATA auto-increments, so sixteen sequential writes fill
        ; $3F00-$3F0F: the four background palettes, four entries each.
        ldy #0
loop:
        lda world_palettes, y
        sta PPUDATA
        iny
        cpy #16
        bne loop
        rts
.endproc

; -----------------------------------------------------------------------------
; world_render_row -- decode one metatile row into the two row buffers.
;
;   rend_row = metatile row within the viewport (0..VIEW_MT_H-1)
;
; On return row_buf_top and row_buf_bot hold 32 nametable bytes each, and
; attr_buf has been updated for the attribute cells this row starts.
;
; Separated from the VRAM write on purpose: M1-C's incremental scrolling needs
; exactly this -- decode a row, then hand the bytes to the bounded update queue
; instead of writing them directly. That is the reusable interface Assignment
; 005 section 12 asks for, and it exists because the split costs nothing now.
;
; Clobbers A, X, Y, ptr, row_ptr, tmp0-tmp3, mt_index.
; -----------------------------------------------------------------------------
.proc world_render_row
        ; ---- row_ptr = map_rows_ptr[view_mt_y + rend_row] ----
        lda view_mt_y
        clc
        adc rend_row
        asl a                       ; 16-bit entries
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y
        sta row_ptr
        iny
        lda (ptr), y
        sta row_ptr + 1

        lda #0
        sta rend_col
col_loop:
        ; ---- mt_index = row_ptr[view_mt_x + rend_col] ----
        lda view_mt_x
        clc
        adc rend_col
        tay
        lda (row_ptr), y
        sta mt_index

        ; ---- expand the metatile into four nametable bytes ----
        ; Buffer offset: metatile column c occupies tile columns 2c and 2c+1.
        lda rend_col
        asl a
        tax                         ; x = 2 * rend_col

        ldy mt_index
        lda mt_tile_tl, y
        sta row_buf_top, x
        lda mt_tile_bl, y
        sta row_buf_bot, x
        inx
        lda mt_tile_tr, y
        sta row_buf_top, x
        lda mt_tile_br, y
        sta row_buf_bot, x

        ; ---- attribute byte, from the top-left metatile of each 2x2 block ----
        ; Only even rows and even columns start a block, and the asset pipeline
        ; has proved the other three metatiles agree.
        lda rend_row
        and #$01
        bne next_col                ; odd metatile row: block already set
        lda rend_col
        and #$01
        bne next_col                ; odd metatile column: ditto

        ldy mt_index
        lda mt_flags, y
        and #MT_PALETTE_MASK
        sta tmp0                    ; palette 0-3

        ; Attribute byte index = (row/2) * 8 + (col/2), and within the byte the
        ; palette occupies a 2-bit field chosen by the cell's position. Because
        ; the engine only ever writes a whole cell from its top-left metatile,
        ; all four fields take the same value -- so the byte is the palette
        ; replicated four times. That is why there is no read-modify-write
        ; here, and why attribute generation cannot corrupt a neighbour.
        lda tmp0
        sta tmp1
        asl a
        asl a
        ora tmp1
        sta tmp1                    ; pp pp
        asl a
        asl a
        asl a
        asl a
        ora tmp1                    ; pppppppp
        sta tmp2

        lda rend_row
        lsr a                       ; row / 2
        asl a
        asl a
        asl a                       ; * 8
        sta tmp3
        lda rend_col
        lsr a                       ; col / 2
        clc
        adc tmp3
        tax
        lda tmp2
        sta attr_buf, x

next_col:
        inc rend_col
        lda rend_col
        cmp #VIEW_MT_W
        bne col_loop
        rts
.endproc

; -----------------------------------------------------------------------------
; world_render_view -- build the whole visible scene. FORCED BLANK ONLY.
;
; Writes 30 nametable rows and 64 attribute bytes: about 1,024 bytes of VRAM,
; which is far more than a vertical blank can carry, so the caller must have
; called ppu_render_off first. Assignment 005 section 12 permits exactly this
; for bulk scene initialisation and forbids pretending it fits in one vblank.
;
; Clobbers A, X, Y and all main-thread scratch.
; -----------------------------------------------------------------------------
.proc world_render_view
        ; Attribute bytes for rows the viewport does not cover must still be
        ; defined, or the bottom of the screen inherits whatever was there.
        ldx #0
        lda #0
clear_attr:
        sta attr_buf, x
        inx
        cpx #NT_ATTR_BYTES
        bne clear_attr

        lda #0
        sta rend_row

        ; vram = $2000, advanced by 32 per tile row written.
        lda #>NT_BASE
        sta vram_hi
        lda #<NT_BASE
        sta vram_lo

row_loop:
        jsr world_render_row

        ; ---- write the metatile row's two tile rows ----
        lda vram_hi
        sta tmp0
        lda vram_lo
        sta tmp1
        lda #NT_TILES_W
        sta tmp3
        lda #<row_buf_top
        sta ptr
        lda #>row_buf_top
        sta ptr + 1
        jsr ppu_write_vram
        jsr advance_row

        lda vram_hi
        sta tmp0
        lda vram_lo
        sta tmp1
        lda #NT_TILES_W
        sta tmp3
        lda #<row_buf_bot
        sta ptr
        lda #>row_buf_bot
        sta ptr + 1
        jsr ppu_write_vram
        jsr advance_row

        inc rend_row
        lda rend_row
        cmp #VIEW_MT_H
        bne row_loop

        ; ---- attributes, one bulk write ----
        lda #>NT_ATTR_BASE
        sta tmp0
        lda #<NT_ATTR_BASE
        sta tmp1
        lda #NT_ATTR_BYTES
        sta tmp3
        lda #<attr_buf
        sta ptr
        lda #>attr_buf
        sta ptr + 1
        jsr ppu_write_vram
        rts
.endproc

; -----------------------------------------------------------------------------
; advance_row -- vram_hi/vram_lo += 32.
; -----------------------------------------------------------------------------
.proc advance_row
        lda vram_lo
        clc
        adc #NT_TILES_W
        sta vram_lo
        bcc done
        inc vram_hi
done:
        rts
.endproc
