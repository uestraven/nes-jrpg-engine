; -----------------------------------------------------------------------------
; ram_world.s -- the entire internal-RAM allocation for the production engine.
;
; This is the production counterpart of src/runtime/ram.s, and the same rule
; applies within its own ROM: it is the SINGLE place the production engine
; reserves internal RAM, and no other module may declare storage.
;
; Invariant 1 of CLAUDE.md said "src/runtime/ram.s is the only place storage is
; reserved". That was written when there was one ROM. It now reads: ONE RAM
; module per ROM target. The two never link together, so there is still exactly
; one allocation per built artifact and the test that reads the linker map
; still has a single authority to check against.
;
; Why the production engine does not simply reuse the diagnostic layout:
; Assignment 005 section 6 forbids reserving RAM because the diagnostic needed
; it. Roughly 40 bytes of the diagnostic's zero page -- test counters, screen
; cursors, bank-sweep state, save-record scratch -- mean nothing here, and the
; world engine needs pointers and row buffers the diagnostic never had.
;
; What IS deliberately identical is the top-level split, because the hardware
; forces it: the OAM DMA source must be page aligned, and the vertical-blank
; update queue is reused unchanged.
;
;   $0000-$00FF  zero page        (variables below)
;   $0100-$01FF  CPU stack        (reserved, never used as storage)
;   $0200-$02FF  OAM shadow       (OAM DMA source page)
;   $0300-$03FF  PPU update queue
;   $0400-$07FF  world engine working memory
;
; Byte-level table and the rationale for every reservation:
; docs/architecture/PRODUCTION_MEMORY_MAP.md.
; -----------------------------------------------------------------------------

.include "world.inc"

; =============================================================== zero page ===
.segment "ZEROPAGE"

; -----------------------------------------------------------------------------
; Part 1: state the SHARED hardware services require.
;
; These names and sizes are fixed by the services in src/runtime/frame.s,
; src/hardware/ppu/ppu.s, apu.s, input.s and mapper/mmc3.s, which this ROM
; links unchanged. Changing a name here would fork a mature routine for no
; reason, which Assignment 005 section 6 also forbids.
; -----------------------------------------------------------------------------

; ---- frame scheduler (shared between main thread and NMI) ----
frame_count:    .res 2      ; 16-bit frame counter, incremented by the NMI
nmi_count:      .res 1      ; wraps every 256 NMIs; main thread spins on changes
nmi_ready:      .res 1      ; main -> NMI: this frame's updates are prepared
missed_count:   .res 2      ; saturating count of missed frame deadlines
idle_lo:        .res 1      ; live idle-loop counter (main thread)
idle_hi:        .res 1
spare_lo:       .res 1      ; idle count latched at the previous frame boundary
spare_hi:       .res 1

; ---- PPU shadow state (written to hardware only during vertical blank) ----
ppu_ctrl:       .res 1      ; shadow of $2000
ppu_mask:       .res 1      ; shadow of $2001
scroll_x:       .res 1
scroll_y:       .res 1
ppubuf_len:     .res 1      ; bytes currently used in the PPU update queue
oam_dirty:      .res 1      ; non-zero: perform OAM DMA this frame
band_on:        .res 1      ; non-zero: tint the screen for the NMI's duration.
                            ; Kept in production on purpose: it is the one
                            ; timing instrument that behaves identically on
                            ; hardware and in an emulator, and it costs 1 byte.

; ---- controller state ----
pad1:           .res 1      ; held buttons, port 1
pad1_prev:      .res 1
pad1_new:       .res 1      ; buttons newly pressed this frame
pad2:           .res 1
pad2_prev:      .res 1
pad2_new:       .res 1

; ---- MMC3 shadow: the mapper is write-only, so the shadow is authoritative ----
mmc3_select:    .res 1      ; last value written to $8000
mmc3_mirror:    .res 1      ; last value written to $A000
mmc3_ram_prot:  .res 1      ; last value written to $A001
mmc3_banks:     .res 8      ; shadow of R0..R7

; ---- general scratch, main thread only; never touched by the NMI ----
ptr:            .res 2
tmp0:           .res 1
tmp1:           .res 1
tmp2:           .res 1
tmp3:           .res 1
tmp4:           .res 1
tmp5:           .res 1
tmp6:           .res 1
tmp7:           .res 1
cnt0:           .res 1
cnt1:           .res 1

; ---- NMI-private scratch; never touched by the main thread ----
nmi_tmp0:       .res 1
nmi_tmp1:       .res 1
nmi_tmp2:       .res 1
nmi_tmp3:       .res 1

; -----------------------------------------------------------------------------
; Part 2: world engine state. ALLOCATED -- every byte below is read or written
; by code in this ROM. Provisional reservations are in part 3.
; -----------------------------------------------------------------------------

; ---- active map, copied from the resource header at load time ----
; 16 bytes, read once per scene load and then used on every row decode. Copying
; the header is worth it: the alternative is keeping bank 1 mapped and
; re-reading through a pointer on every access, and these are read constantly.
map_id:         .res 1
map_width:      .res 1      ; metatiles
map_height:     .res 1      ; metatiles
map_palette:    .res 1
map_rows_ptr:   .res 2      ; -> row pointer table, in window B ($A000 range)

; ---- viewport origin, in metatiles. Must be even; see WORLD_RENDERER.md ----
view_mt_x:      .res 1
view_mt_y:      .res 1

; ---- renderer working pointers ----
row_ptr:        .res 2      ; -> the map row currently being decoded
mt_index:       .res 1      ; metatile index being expanded
rend_row:       .res 1      ; metatile row counter, 0..VIEW_MT_H-1
rend_col:       .res 1      ; metatile column counter, 0..VIEW_MT_W-1
vram_hi:        .res 1      ; nametable address being written
vram_lo:        .res 1

; ---- demonstration application state ----
; Engine-owned mechanism, game-owned content: the selector cycles whatever
; resource set was compiled in, and names no map.
demo_map:       .res 1      ; index into the compiled map table
demo_region:    .res 1      ; which aligned viewport of an oversized map
demo_redraw:    .res 1      ; non-zero: rebuild the scene on the next frame
demo_errors:    .res 2      ; saturating count of rejected operations

; -----------------------------------------------------------------------------
; Part 3: the player entity (M1-B).
;
; THE POSITION IS LOGICAL, NOT A SCREEN POSITION. player_mt_x and player_mt_y
; are coordinates in the MAP, in metatiles, and they mean the same thing
; whatever the viewport is showing -- which is what Assignment 006 section 5
; requires and what makes the camera's problem separable from the player's.
; Screen pixels are DERIVED, every frame, in player_screen_pos. Nothing stores
; them.
;
; Why metatile + offset rather than a 16-bit pixel position. A 16-bit pixel
; position would need 4 bytes, 16-bit arithmetic on every step, and a divide by
; 16 to find the metatile under the player for collision -- which is the
; operation collision needs on every step. Metatile plus a 0-15 offset makes
; that lookup free and the arithmetic 8-bit. The cost is that a sub-metatile
; position is two values rather than one, which the step state machine handles
; in one place.
;
; OVERFLOW. A map is at most 255 metatiles in each axis (the format's limit,
; because a map dimension is one byte), so a metatile coordinate fits a byte
; with 254 as the largest legal value. The PIXEL position of a metatile --
; mt * 16 + offset -- does NOT fit a byte beyond metatile 15, which is why no
; absolute pixel position is ever computed: the renderer only ever needs the
; offset of the player from the VIEWPORT origin, which is 0-15 metatiles by
; construction. See PLAYER_ENTITY.md section 3.
; -----------------------------------------------------------------------------
player_mt_x:    .res 1      ; metatile column in the map, 0..map_width-1
player_mt_y:    .res 1      ; metatile row in the map, 0..map_height-1
player_off_x:   .res 1      ; pixels travelled into the step in progress, 0-15
player_off_y:   .res 1
player_dir:     .res 1      ; facing: DIR_DOWN 0, UP 1, LEFT 2, RIGHT 3
player_step:    .res 1      ; frames left in the step in progress; 0 = idle
player_move_dir:.res 1      ; direction of the step in progress
player_pose:    .res 1      ; animation pose: 0 stand, 1 step_a, 2 step_b
player_walk:    .res 1      ; frames until the walk cycle advances
player_buffer:  .res 1      ; direction buffered during a step; $FF = none
player_blocked: .res 2      ; saturating count of refused moves, for tests

; ---- metasprite composition ----
; The OAM write cursor: how many native sprites the current frame has placed.
; Reset by ms_begin, incremented by ms_draw_16x16, read by nothing else. One
; byte rather than a pointer because OAM is 64 entries and a slot index times
; four is the byte offset.
ms_count:       .res 1

; -----------------------------------------------------------------------------
; Part 4: PROVISIONAL reservations.
;
; Reserved for M1-C, named so the allocation table is honest about the
; difference between memory that is used and memory that is promised. Nothing
; in this ROM reads or writes these. Assignment 005 section 7 forbids reserving
; most of RAM for speculative features; four bytes is the camera's whole
; footprint.
; -----------------------------------------------------------------------------
camera_x:       .res 2      ; PROVISIONAL (M1-C): pixel scroll position
camera_y:       .res 2      ; PROVISIONAL (M1-C)

; =============================================== page-aligned OAM shadow ===
.segment "OAM"
; 256 bytes at $0200. The OAM DMA source must start on a page boundary because
; $4014 takes a page number, not an address.
oam_buffer:     .res 256

; ==================================================== PPU update queue ===
.segment "PPUQUEUE"
; 256 bytes at $0300. Layout and the per-frame byte budget are unchanged from
; the diagnostic ROM; see docs/architecture/FRAME_TIMING.md.
ppu_queue:      .res 256

; ========================================================= working memory ===
.segment "BSS"

; ---- row decode buffers ----
; A metatile row expands to TWO nametable tile rows of 32 bytes each. The
; renderer decodes a whole metatile row into these and then writes both rows to
; VRAM, which is two bulk writes instead of 32 small ones.
;
; This is the reason the engine never needs the map in RAM: the working set is
; one row, not one map. A 32x30 metatile map is 960 bytes in ROM and 64 bytes
; of RAM to render.
row_buf_top:    .res 32
row_buf_bot:    .res 32

; ---- attribute buffer ----
; One attribute byte covers 2x2 metatiles. A full nametable needs 64 bytes
; ($23C0-$23FF), built in one pass and written once.
attr_buf:       .res 64

; ---- scene load scratch ----
scene_tmp:      .res 16

; ---- shared-service symbol satisfied without reserving memory ----
; src/hardware/ppu/ppu.s contains ppu_read_vram_tile, which reads pattern
; memory back through $2007 into a 16-byte buffer. Only the CHR bank
; diagnostic calls it, but ld65 does not strip unreferenced code, so linking
; the shared PPU translation unit requires the symbol to resolve.
;
; Assignment 005 section 6 forbids reserving RAM because the diagnostic needed
; it, so this is an ALIAS onto scratch the production engine already owns
; rather than 16 new bytes. It is safe because the production engine never
; calls ppu_read_vram_tile: no code path can have both uses live at once.
; If a later milestone does need pattern readback, it gets its own buffer and
; this alias goes away.
.export chr_readback
chr_readback = scene_tmp

; ---- APU driver state, required by apu_tick, which the NMI calls ----
; Absolute, not zero page: src/engine.inc declares these as absolute symbols
; and src/hardware/apu/apu.s is assembled against that, so putting them in
; zero page here would be an address-size mismatch and apu.s would read the
; wrong addresses. Matching the shared service is the whole point of reusing it.
audio_channel:  .res 1
audio_playing:  .res 1
audio_timer:    .res 1
audio_step:     .res 1
enabled_mask:   .res 1      ; shadow of $4015

; Everything from here to $07FF is UNALLOCATED and stays that way. See
; PRODUCTION_MEMORY_MAP.md for how combat, inventory, dialogue, NPC and save
; state are expected to fit without disturbing the above.
