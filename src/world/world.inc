; -----------------------------------------------------------------------------
; world.inc -- shared declarations for the production world engine.
;
; The production counterpart of src/engine.inc. It declares the hardware
; registers and the shared-service symbols the reused runtime needs, plus the
; world engine's own state and routines.
;
; It deliberately does NOT include engine.inc. engine.inc also declares the
; diagnostic application's variables, and while an unreferenced import costs no
; bytes, importing forty names this ROM has no business touching would make it
; impossible to tell by reading what the production engine actually uses.
;
; Engine-owned, per decision record 0002: nothing here names a map, a tileset,
; a character or a place. The only generated identifiers come from
; world_defs.inc, which the asset pipeline writes from the authored resource
; set.
; -----------------------------------------------------------------------------

.ifndef WORLD_INC
WORLD_INC = 1

.include "nes.inc"
.include "world_defs.inc"

; ============================================================ RAM symbols ===
; Allocated in src/world/ram_world.s, the single production RAM module.

; ---- shared hardware service state (names fixed by the reused services) ----
.globalzp frame_count, nmi_count, nmi_ready, missed_count
.globalzp idle_lo, idle_hi, spare_lo, spare_hi
.globalzp ppu_ctrl, ppu_mask, scroll_x, scroll_y, ppubuf_len, oam_dirty
.globalzp band_on
.globalzp pad1, pad1_prev, pad1_new, pad2, pad2_prev, pad2_new
.globalzp mmc3_select, mmc3_mirror, mmc3_ram_prot, mmc3_banks
.globalzp ptr
.globalzp tmp0, tmp1, tmp2, tmp3, tmp4, tmp5, tmp6, tmp7, cnt0, cnt1
.globalzp nmi_tmp0, nmi_tmp1, nmi_tmp2, nmi_tmp3

; ---- world engine state ----
.globalzp map_id, map_width, map_height, map_palette, map_rows_ptr
.globalzp view_mt_x, view_mt_y
.globalzp row_ptr, mt_index, rend_row, rend_col, vram_hi, vram_lo
.globalzp demo_map, demo_region, demo_redraw, demo_errors

; ---- player entity (M1-B) ----
.globalzp player_mt_x, player_mt_y, player_off_x, player_off_y
.globalzp player_dir, player_step, player_move_dir
.globalzp player_pose, player_walk, player_buffer, player_blocked
.globalzp ms_count

; ---- provisional, M1-C ----
.globalzp camera_x, camera_y

.global audio_channel, audio_playing, audio_timer, audio_step
.global enabled_mask
.global oam_buffer, ppu_queue
.global row_buf_top, row_buf_bot, attr_buf, scene_tmp

; ====================================================== shared services ===
; Reused unchanged from the accepted M0 foundation.

.global reset_handler, nmi_handler, irq_handler
.global frame_init, wait_frame, frame_begin
.global ppu_init, ppu_render_off, ppu_render_on, ppu_load_palette
.global ppu_set_addr, ppu_fill_vram, ppu_write_vram
.global ppu_write_byte, ppu_read_byte
.global ppu_clear_nametables, ppu_clear_oam
.global queue_reset, queue_write_bytes, queue_write_fill, queue_flush
.global palette_default
.global apu_init, apu_silence, apu_tick
.global input_init, input_poll
.global mmc3_init, mmc3_default_banks, mmc3_set_prg_a, mmc3_set_prg_b
.global mmc3_set_chr_reg, mmc3_set_mirroring, mmc3_set_chr_mode
.global mmc3_prg_ram_on, mmc3_prg_ram_readonly, mmc3_prg_ram_off, mmc3_irq_off

; The application entry point reset.s jumps to. Each ROM target defines its
; own; this indirection is what lets the boot sequence be shared rather than
; forked. See src/world/app_entry.s.
.global app_main

; ========================================================= world engine ===
.global world_main
.global world_load_map, world_render_view, world_set_view
.global world_load_palettes, world_configure_banks

; ---- player entity and movement (M1-B) ----
.global player_init, player_update, player_try_step, player_screen_pos
.global player_terrain_at, player_can_enter

; ---- metasprite rendering (M1-B) ----
.global ms_begin, ms_draw_16x16, ms_end, ms_load_sprite_palette

; ====================================================== compiled resources ===
; Linked into PRG bank 0 at $8000 (tileset) and bank 1 at $A000 (maps), and
; read through the mapped windows with no pointer fixup. See
; docs/architecture/MAP_FORMAT.md.
.global world_tileset_header, world_palettes
.global mt_tile_tl, mt_tile_tr, mt_tile_bl, mt_tile_br, mt_flags
.global world_map_table
.global player_sprite_palette, player_frame_tile

; ============================================================== constants ===

; Resource banks. Window A holds the tileset, window B the maps, and neither
; moves during M1-A, so a metatile lookup needs no bank switch.
WORLD_BANK_TILESET  = 0
WORLD_BANK_MAPS     = 1

; CHR: background pattern table at PPU $0000-$0FFF comes from CHR units 0-3
; through the MMC3's two 2 KiB registers. R0 selects units 0-1, R1 units 2-3.
; The 2 KiB registers ignore bit 0, which is why these are 0 and 2.
WORLD_CHR_BG_R0     = 0
WORLD_CHR_BG_R1     = 2

; Map header field offsets. See MAP_FORMAT.md.
MAP_OFF_MAGIC       = 0
MAP_OFF_VERSION     = 2
MAP_OFF_ID          = 3
MAP_OFF_WIDTH       = 4
MAP_OFF_HEIGHT      = 5
MAP_OFF_TILESET     = 6
MAP_OFF_PALETTE     = 7
MAP_OFF_VIEW_X      = 8
MAP_OFF_VIEW_Y      = 9
MAP_OFF_FLAGS       = 10
MAP_OFF_ROWS        = 12
MAP_HEADER_BYTES    = 16
MAP_MAGIC0          = $4D   ; 'M'
MAP_MAGIC1          = $50   ; 'P'

; Metatile flags byte.
MT_PALETTE_MASK     = %00000011
MT_TERRAIN_MASK     = %00011100
MT_TERRAIN_SHIFT    = 2
MT_COLLISION_MASK   = %01100000
MT_COLLISION_SHIFT  = 5

; Nametable geometry.
NT_BASE             = $2000
NT_ATTR_BASE        = $23C0
NT_TILES_W          = 32
NT_ATTR_BYTES       = 64

; ---- player entity and movement (M1-B) --------------------------------------

; Facings. The order is a contract with the compiled sprite set: the frame
; index is facing * SPR_POSE_COUNT + pose, and the asset pipeline rejects a
; sprite set whose facings are not declared in this order.
DIR_DOWN            = 0
DIR_UP              = 1
DIR_LEFT            = 2
DIR_RIGHT           = 3
DIR_NONE            = $FF   ; also the empty value of player_buffer

; Animation poses, in the compiled frame order.
POSE_STAND          = 0
POSE_STEP_A         = 1
POSE_STEP_B         = 2

; ---- THE MOVEMENT CONFIGURATION ------------------------------------------
;
; This block is the ONLY place walking speed is set. Four constants, and the
; relationships between them are enforced at assembly time below rather than
; left to a comment and a test, because a combination that does not satisfy
; them produces a player that arrives between metatiles -- and every collision
; query after that is against the wrong tile.
;
; A step crosses exactly one metatile:
;
;   MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES == MT_PIXELS
;
; and the walk cycle divides the step into exactly two poses:
;
;   MOVE_STEP_FRAMES / WALK_FRAMES == 2
;
; SUPPORTED CONFIGURATIONS. Any pair whose product is MT_PIXELS works; these
; are the ones that also give a whole number of frames per walk pose. Speeds
; are at the NTSC frame rate of 60.0988 fps.
;
;   px/frame  frames/step  WALK_FRAMES  ms/metatile  metatiles/s
;   --------  -----------  -----------  -----------  -----------
;      1          16            8          266.2         3.75     <- DEFAULT
;      2           8            4          133.1         7.51
;      4           4            2           66.6        15.02
;      8           2            1           33.3        30.05
;
;   16 px/frame in 1 frame is arithmetically legal and is NOT supported: a step
;   would complete in the frame it began, so WALK_FRAMES could not divide it
;   into two poses and the character would teleport a metatile at a time.
;
; THE DEFAULT IS 1 PIXEL PER FRAME, set by the project owner after playtesting
; the 2 px/frame build and reporting it as too fast (Engineering Assignment
; 006-A §1-2). It is the default for the reusable engine, not a property of the
; demonstration: a game built on this engine changes these four numbers and
; nothing else.
;
; WHY THE WALK CADENCE IS 8 AND NOT 4. The walk cycle is tied to DISTANCE, not
; to time: 1 px/frame for 8 frames is 8 pixels per pose, which is exactly what
; 2 px/frame for 4 frames was. The character's stride covers the same ground
; per footfall as the accepted build and simply takes longer to get there,
; which is what makes a slower walk look slower rather than look wrong.
MT_PIXELS           = 16
MOVE_PX_PER_FRAME   = 1
MOVE_STEP_FRAMES    = 16
WALK_FRAMES         = 8

; Enforced at assembly time: a bad configuration fails the BUILD, which is
; stronger than failing a test, because it cannot produce a ROM at all.
.assert MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES = MT_PIXELS, error, "movement: px/frame * frames/step must equal MT_PIXELS"
.assert MOVE_STEP_FRAMES = WALK_FRAMES * 2, error, "movement: WALK_FRAMES must divide a step into exactly two poses"
.assert MOVE_STEP_FRAMES > 1, error, "movement: a step must span more than one frame"

; Collision classes, from mt_flags bits 6-5. Engine-owned vocabulary.
COLL_OPEN           = 0
COLL_SOLID          = 1
COLL_WATER          = 2

; ---- sprites and OAM --------------------------------------------------------
; OAM holds 64 sprites of 4 bytes. The player's 16x16 metasprite is four of
; them, drawn first so that it has the highest priority and is never the sprite
; dropped by the hardware's 8-per-scanline limit.
OAM_BYTES           = 256
OAM_SPRITES         = 64
OAM_ENTRY_BYTES     = 4
OAM_OFF_Y           = 0     ; screen Y MINUS ONE; see metasprite.s
OAM_OFF_TILE        = 1
OAM_OFF_ATTR        = 2
OAM_OFF_X           = 3
OAM_Y_OFFSCREEN     = $FF   ; any Y >= 239 hides a sprite

; Sprite attribute byte: palette in bits 1-0, priority bit 5, flips 6-7.
OAM_ATTR_PAL0       = 0
OAM_ATTR_BEHIND_BG  = $20
OAM_ATTR_FLIP_H     = $40
OAM_ATTR_FLIP_V     = $80

; A palette is four entries, background or sprite.
PALETTE_ENTRIES     = 4

; CHR registers for the sprite pattern table. The MMC3's R2-R5 are 1 KiB each
; and fill PPU $1000-$1FFF; the player set is in CHR unit SPR_CHR_UNIT, which
; the asset pipeline generates.
MMC3_CHR_SPR_R2     = 2
MMC3_CHR_SPR_R3     = 3
MMC3_CHR_SPR_R4     = 4
MMC3_CHR_SPR_R5     = 5

.endif
