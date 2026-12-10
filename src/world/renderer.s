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
; ATTRIBUTES. One attribute byte covers 32x32 pixels, divided into FOUR
; independent 2-bit fields of 16x16 pixels each -- so one field is exactly one
; metatile, and every metatile carries its own background palette. Each
; metatile writes only its own field, selected by its position in the
; DESTINATION nametable rather than by anything about the source map.
;
; The byte still reaches the PPU as one complete write out of attr_buf, so
; there is no PPU read-modify-write and attribute generation cannot corrupt a
; neighbouring cell.
;
; The view origin must still be on an even metatile boundary: the attribute
; grid is anchored to the nametable, so an odd origin would land every
; metatile in the wrong quadrant of its byte. world_set_view enforces that.
;
; M1-A got this wrong -- it replicated the top-left metatile's palette into all
; four fields and had the asset pipeline reject maps whose blocks disagreed,
; documented as a hardware constraint. It is not one. See
; docs/milestones/M1A_ERRATUM.md.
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
        ; ---- BACKGROUND R0: THE ANIMATION BANK, NOT A CONSTANT ----
        ; §8: the animation bank is initialized deterministically at boot and
        ; at every scene load. `water_init` derives it from the same
        ; expression `water_tick` uses, so a load can never leave a bank that
        ; disagrees with the phase -- and in the static build it is an `rts`
        ; and `WORLD_CHR_BG_R0` is what gets written below instead.
        ;
        ; `::` IS REQUIRED. `.proc` opens a ca65 scope, and an assembler
        ; DIRECTIVE -- .if, .repeat -- resolves a bare name in the current
        ; scope only, then reports "Constant expression expected" rather than
        ; searching the parent. Ordinary instruction operands are resolved
        ; later and do not need it. This cost twenty minutes.
.if ::WATER_FRAMES > 0
        jsr water_init
.else
        lda #WORLD_CHR_BG_R0
        ldx #0
        jsr mmc3_set_chr_reg
.endif
        lda #WORLD_CHR_BG_R1
        ldx #1
        jsr mmc3_set_chr_reg

        ; Sprite pattern table: PPU $1000-$1FFF from R2-R5, 1 KiB each. The
        ; compiled sprite set occupies CHR unit SPR_CHR_UNIT, which the asset
        ; pipeline guarantees is 4 or above -- a lower unit would land in the
        ; BACKGROUND table and overwrite the tileset.
        ;
        ; R3-R5 are set to the following units rather than left alone. They are
        ; not used by any sprite M1-B draws, but the mapper is write-only and
        ; powers up indeterminate, so leaving them unwritten means the shadow
        ; in mmc3_banks does not describe the hardware -- and a later sprite
        ; set that spills past 1 KiB would then be reading from wherever the
        ; console happened to start.
        lda #SPR_CHR_UNIT
        ldx #MMC3_CHR_SPR_R2
        jsr mmc3_set_chr_reg
        lda #(SPR_CHR_UNIT + 1)
        ldx #MMC3_CHR_SPR_R3
        jsr mmc3_set_chr_reg
        lda #(SPR_CHR_UNIT + 2)
        ldx #MMC3_CHR_SPR_R4
        jsr mmc3_set_chr_reg
        lda #(SPR_CHR_UNIT + 3)
        ldx #MMC3_CHR_SPR_R5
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
        ; The authored SPAWN -- where the player starts. Distinct from the
        ; initial view, which M1-B used for both and which is a viewport
        ; origin, not a place a character can stand. The asset pipeline refuses
        ; a map whose spawn metatile is not enterable.
        ldy #MAP_OFF_SPAWN_X
        lda (ptr), y
        sta map_init_mt_x
        ldy #MAP_OFF_SPAWN_Y
        lda (ptr), y
        sta map_init_mt_y

        ; ---- the transition list (map format 3) ----
        ; A pointer and a count, both read here so the per-step scan costs
        ; nothing but the scan. The COUNT is clamped: a resource claiming more
        ; records than MAX_TRANSITIONS would make the scan read past the list
        ; into whatever follows it in the bank, and a clamp is cheaper than
        ; rejecting the whole map for a field the engine can bound safely.
        ldy #MAP_OFF_TRANS_PTR
        lda (ptr), y
        sta map_trans_ptr
        iny
        lda (ptr), y
        sta map_trans_ptr + 1
        ldy #MAP_OFF_TRANS_COUNT
        lda (ptr), y
        cmp #(MAX_TRANSITIONS + 1)
        bcc count_ok
        lda #MAX_TRANSITIONS
count_ok:
        sta map_trans_count

        ; A NULL POINTER WITH A NON-ZERO COUNT IS A CORRUPT RESOURCE, and the
        ; scan must never dereference it. Forcing the count to zero makes the
        ; map load and behave as one with no connections, which is a
        ; debuggable outcome; the alternative is reading the bottom of the
        ; bank as transition records.
        lda map_trans_ptr
        ora map_trans_ptr + 1
        bne ptr_ok
        lda #0
        sta map_trans_count
ptr_ok:

        ; ---- map format 4: this map's NPC list ----
        ; A CALL, NOT INLINE CODE, and the reason is mechanical: reading the
        ; two fields here added about twenty-five bytes and pushed three of
        ; this routine's existing relative branches past their 127-byte
        ; range. `ptr` already points at the map header, so npc_read_header
        ; needs nothing passed to it.
        jsr npc_read_header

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
; Clobbers A, X, Y, tmp0, tmp1, and tmp7 through fade_colour.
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
        ; THE CURRENT FADE LEVEL IS APPLIED HERE TOO, which is what makes a
        ; faded transition arrive already dark. Assignment 009's amendment §2
        ; requires the destination to begin at the intended dark state
        ; "without an intervening full-brightness frame" -- and this is the
        ; write that would otherwise be that frame, because it happens in
        ; forced blank before rendering resumes. At fade_level 0 it is the
        ; identity, so Candidate A is unaffected.
        ldy #0
loop:
        lda world_palettes, y
        jsr fade_colour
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
; On return row_buf_top and row_buf_bot hold 32 nametable bytes each, and each
; of this row's metatiles has written its own 2-bit field of the attribute byte
; it falls in -- the top fields on an even nametable metatile row, the bottom
; fields on an odd one. Two calls, for rows 2n and 2n+1, between them define
; attribute row n completely.
;
; The viewport is 15 metatile rows and an attribute byte spans two, so the LAST
; attribute row is only half written: metatile row 14 fills its top fields and
; there is no row 15. Those bottom fields cover nametable tile rows 30-31, which
; the PPU never displays, so leaving them at whatever cleared value attr_buf
; holds is correct -- and reading map data for them would be a read past the
; viewport.
;
; Separated from the VRAM write on purpose: M1-C's incremental scrolling needs
; exactly this -- decode a row, then hand the bytes to the bounded update queue
; instead of writing them directly. That is the reusable interface Assignment
; 005 section 12 asks for, and it exists because the split costs nothing now.
;
; Clobbers A, X, Y, ptr, row_ptr, tmp0-tmp2, mt_index.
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

        ; ---- this metatile's own 2-bit attribute field ----
        ; An attribute byte covers 32x32 pixels as FOUR independent 2-bit
        ; fields, one per 16x16 quadrant -- so one field is exactly one
        ; metatile, and every metatile carries its own palette to the PPU.
        ;   value = (BR << 6) | (BL << 4) | (TR << 2) | TL
        ; https://www.nesdev.org/wiki/PPU_attribute_tables (read 2026-12-06)
        ;
        ; Which field this metatile owns is decided by its position in the
        ; DESTINATION nametable, not by anything about the source map: bottom
        ; half of the byte pair if the nametable metatile row is odd, right half
        ; if the column is odd. Deriving it from the destination is what keeps
        ; this correct for any map geometry, including odd map dimensions and a
        ; viewport whose origin is not at (0,0).
        ldy mt_index
        lda mt_flags, y
        and #MT_PALETTE_MASK
        sta tmp0                    ; palette 0-3

        lda rend_row
        and #$01
        asl a                       ; row parity -> 2 (bottom) or 0 (top)
        sta tmp1
        lda rend_col
        and #$01
        ora tmp1
        sta tmp1                    ; quadrant 0 TL, 1 TR, 2 BL, 3 BR

        ; Attribute byte index = (row / 2) * 8 + (col / 2).
        lda rend_row
        lsr a
        asl a
        asl a
        asl a                       ; (row / 2) * 8
        sta tmp2
        lda rend_col
        lsr a
        clc
        adc tmp2
        tax                         ; 0..NT_ATTR_BYTES-1

        ; Merge: clear this quadrant's two bits, then OR the shifted palette in.
        ; The tables avoid a shift loop whose length would depend on the
        ; quadrant. This is a read-modify-write of RAM, never of the PPU -- the
        ; byte still reaches $23C0 as one complete write from attr_buf, so
        ; attribute generation cannot corrupt a neighbouring cell. That property
        ; came from writing whole bytes, not from the fields being equal.
        ;
        ; Masking rather than OR-accumulating also makes a single metatile's
        ; contribution idempotent, so M1-C can re-decode one row into a dirty
        ; attr_buf without clearing all 64 bytes first.
        lda tmp1
        asl a
        asl a
        ora tmp0
        tay                         ; quadrant * 4 + palette
        lda attr_field, y           ; palette shifted into its field
        sta tmp2
        ldy tmp1
        lda attr_keep, y            ; the other three fields' bits
        and attr_buf, x
        ora tmp2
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

; -----------------------------------------------------------------------------
; Attribute field tables.
;
; An attribute byte is four 2-bit fields; a metatile owns exactly one of them,
; chosen by its position in the destination nametable:
;
;   quadrant 0  top-left      bits 1-0
;   quadrant 1  top-right     bits 3-2
;   quadrant 2  bottom-left   bits 5-4
;   quadrant 3  bottom-right  bits 7-6
;
; Twenty bytes of ROM to avoid a variable-length shift loop in the inner
; rendering loop, which runs once per metatile -- 240 times per scene.
; -----------------------------------------------------------------------------
.segment "WORLDRO"

; attr_keep[quadrant]: the three fields this metatile must NOT disturb.
attr_keep:
        .byte $FC, $F3, $CF, $3F

; attr_field[quadrant * 4 + palette]: the palette shifted into its own field.
attr_field:
        .byte $00, $01, $02, $03    ; quadrant 0, palettes 0-3, bits 1-0
        .byte $00, $04, $08, $0C    ; quadrant 1, bits 3-2
        .byte $00, $10, $20, $30    ; quadrant 2, bits 5-4
        .byte $00, $40, $80, $C0    ; quadrant 3, bits 7-6
