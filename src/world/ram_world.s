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
map_trans_ptr:  .res 2      ; -> this map's transition list, window B.
                            ; Zero when the map has no connections, which is
                            ; why the COUNT is what the scan tests: a null
                            ; pointer with a non-zero count would be a
                            ; corrupt resource, and the runtime refuses it
                            ; rather than dereferencing it.
map_trans_count: .res 1     ; records in that list, 0..MAX_TRANSITIONS

; ---- map format 4: this map's NPC list ----
; A POINTER AND A COUNT, NOT A COPY. §5 forbids duplicating NPC definition
; tables in internal RAM; the records stay in ROM and are read through
; window B exactly as the transition list is.
map_npc_ptr:    .res 2      ; window-B pointer to this map's NPC records
map_npc_count:  .res 1      ; how many it holds; 0 = this map has no NPCs

; ---- viewport origin, in metatiles ----
; RETAINED for the static renderer and the diagnostic selector. With a camera
; the viewport is derived from cam_x/cam_y every frame and these are only the
; scene-load starting point.
;
; THE EVEN-ORIGIN RULE IS GONE. M1-B refused an odd origin because the static
; renderer wrote one attribute byte per 2x2 metatile block from the block's
; top-left, so an odd origin put every block half in one byte. M1-C derives
; every quadrant from its own position in the DESTINATION nametable, which is
; what makes any origin and any fine scroll correct -- and Assignment 007
; section 6 forbids imposing even-metatile camera alignment.
view_mt_x:      .res 1
view_mt_y:      .res 1

; ---- the authored spawn, from the map header ----
map_init_mt_x:  .res 1
map_init_mt_y:  .res 1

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

; ---- the row path's hoisted camera coordinates (008-A, Lever 0) ----
; c0 = cam_x >> 3 and r0 = cam_y >> 3, computed ONCE per stream_row invocation
; and read by both staging loops instead of being recomputed 98 times.
;
; WHY THESE ARE NOT IN tmp0-tmp7 OR str_tmp0-str_tmp3. The comment above
; cam_tile_col in stream.s already rules out tmp0-tmp7: stream_attr_apply
; clobbers all eight on its way through the update queue. str_tmp0-str_tmp3 are
; worse -- they are where cam_tile_col and cam_tile_row RETURN their results,
; and both staging loops consume them in place, which is the whole reason the
; recomputation existed. A cache has to live somewhere its readers do not
; write.
;
; LIFETIME: one stream_row invocation, entirely inside one main-thread frame.
; NOT a cross-frame cache -- Assignment 008-A section 5 forbids one, and the
; values would be wrong by one pixel the moment camera_update ran again.
; str_cam_valid is cleared on entry and set after the two computations, so a
; path that reached a consumer without priming the cache fails a test rather
; than reading a stale coordinate.
;
; The NMI cannot invalidate them: it uses nmi_tmp0-nmi_tmp3 only (invariant 3)
; and writes neither cam_x nor cam_y.
str_cam_col:    .res 2      ; c0 = cam_x >> 3, 16-bit, low byte first
str_cam_row:    .res 2      ; r0 = cam_y >> 3, 16-bit
str_cam_valid:  .res 1      ; non-zero: the two above describe this invocation

; ---- metasprite composition ----
; The OAM write cursor: how many native sprites the current frame has placed.
; Reset by ms_begin, incremented by ms_draw_16x16, read by nothing else. One
; byte rather than a pointer because OAM is 64 entries and a slot index times
; four is the byte offset.
ms_count:       .res 1

; PREVIOUS OCCUPANCY: how many hardware sprite entries the last COMPLETED
; composition used (008-B, Lever 1).
;
; THE INVARIANT IT CARRIES: entries ms_prev..63 of the OAM shadow are hidden.
; Entries 0..ms_prev-1 may hold live sprites. ms_end is the only writer, and it
; writes only after both sprite producers have returned -- so a missed frame
; deadline, which leaves the composition unpublished but finished, cannot leave
; this describing a composition that never completed.
;
; ONE BYTE, NOT PER-SPRITE METADATA. The occupied entries form a strictly
; contiguous prefix (metasprite.s places each at ms_count * 4 and increments by
; one), so a single count describes the whole occupancy exactly.
;
; Counts HARDWARE ENTRIES, never NPCs. A clipped metasprite places one, two or
; three entries instead of four, and an entirely off-screen one places none, so
; no population figure can stand in for this.
;
; Initialised by ms_init, which also parks the whole buffer -- the invariant is
; established rather than inherited from the RAM clear.
ms_prev:        .res 1

; The signed 16-bit screen position ms_draw_16x16_at places a metasprite at.
; Four bytes of zero page rather than four of tmp, because the quadrant loop
; already needs tmp0-tmp6 and an entity's position must survive it.
;
; WHY SIGNED AND SIXTEEN BITS. The player cannot leave the screen -- the camera
; follows it -- so M1-B and M1-C could place a metasprite from an 8-bit screen
; coordinate. An NPC can be anywhere in a 4,095-pixel world while the camera is
; anywhere else, so its screen position is a difference that may be negative or
; may exceed 255, and an 8-bit subtraction would wrap it onto the opposite edge.
ms_px:          .res 1      ; screen X of the left edge, low byte
ms_px_hi:       .res 1      ; high byte: 0 on screen, $FF just off the left
ms_py:          .res 1      ; TRUE screen Y of the top edge, low byte
ms_py_hi:       .res 1

; -----------------------------------------------------------------------------
; Part 3b: the entity table (M1-D.0 qualification).
;
; PARALLEL ARRAYS, ONE PER FIELD, not an array of structures. With structures
; of 11 bytes, reaching field F of entity N costs a multiply or a pointer; with
; parallel arrays it is `lda ent_field, x` with x the entity index -- four
; cycles, one instruction, no pointer. The cost is that the arrays are eleven
; separate reservations, which is why they are all here together.
;
; WHAT IS NOT HERE. No entity owns a screen position, a metasprite address, a
; palette or an OAM slot. Screen position is recomputed every frame from the
; committed camera and thrown away (the same rule player_screen_pos follows,
; and for the same reason: a stored screen coordinate is stale the moment the
; camera moves). The metasprite and the interaction are references into the
; ROM definition, not copies of it.
;
; ent_def IS THE SLOT'S OCCUPANCY. $FF means free; any other value is an index
; into the ROM definition table, which carries identity, behaviour, appearance
; and interaction. Assignment 008 section 7 asks that immutable ROM-backed
; definitions be distinguished from mutable RAM-backed state, and this is the
; whole of the distinction: one byte of RAM per entity points at six of ROM.
;
; 11 bytes x ENT_MAX. At the benchmark's twelve that is 132 bytes; see
; PRODUCTION_MEMORY_MAP.md for what a smaller production capacity would cost.
; -----------------------------------------------------------------------------
ent_count:      .res 1      ; slots occupied, 0..ENT_MAX. The ACTIVE population
ent_visible:    .res 1      ; recomputed by ent_draw_all: inside the viewport
ent_drawn:      .res 1      ; recomputed by ent_draw_all: given OAM slots
ent_refused:    .res 1      ; saturating: metasprites refused for want of OAM
ent_state:      .res 1      ; benchmark population state, 0..ENT_BENCH_STATES-1

; SATURATING: an eligible NPC that found no free slot. A DIAGNOSTIC BACKSTOP
; AND NOT AN ORDINARY OUTCOME -- the asset compiler rejects any authored map
; where overflow is reachable for any camera position, so a non-zero value in
; the demonstration is a defect rather than a designed-for condition.
npc_refused:    .res 1

; WHICH ACTIVATION TIER THIS MAP USES, computed once per scene load. 0 = the
; population fits the table, so it was instantiated whole and npc_tick does
; nothing at all; 1 = a bounded activation window is maintained per frame.
; One byte to keep the common case a single branch.
npc_tier2:      .res 1

; -----------------------------------------------------------------------------
; Part 4: the camera and the terrain streamer (M1-C).
;
; FOUR COORDINATE SPACES, and Assignment 007 section 6 warns against confusing
; them. They are kept in separate variables with separate names:
;
;   WORLD      pixels from the map's top-left. 16-bit. The player's
;              interpolated position and the camera both live here.
;   CAMERA     the world position of the screen's top-left corner: cam_x/cam_y.
;   SCREEN     pixels from the screen's top-left, 0-255 and 0-239. Derived,
;              never stored, except as the OAM bytes themselves.
;   PHYSICAL   an address in the 2 KiB of nametable RAM. Derived from world
;              tile coordinates by the ring mapping in stream.s, and nothing
;              outside that file computes one.
;
; OVERFLOW. A map is at most 255 metatiles per axis, so a world pixel
; coordinate is at most 255 * 16 + 15 = 4,095 and fits 12 of the 16 bits with
; room to spare. Intermediate values are signed where a subtraction can go
; negative -- the camera target before clamping, and the player's screen
; position -- and those are computed as 16-bit with an explicit sign test
; rather than relying on unsigned wraparound, which is what section 8 forbids.
; -----------------------------------------------------------------------------

; ---- the camera, in world pixels ----
cam_x:          .res 2
cam_y:          .res 2
; The camera the NMI last PRESENTED. The main thread may advance cam_x/cam_y
; after the NMI has taken its copy, and the OAM shadow must agree with whatever
; scroll the PPU was given for the same frame -- section 8 and section 12. The
; committed copy is what sprite positions are derived from.
cam_shown_x:    .res 2
cam_shown_y:    .res 2
; Clamp limits, recomputed per scene load from the map's size. Kept rather than
; recomputed per frame because they are a property of the map, not the frame.
cam_max_x:      .res 2
cam_max_y:      .res 2

; ---- streaming cursors, in world TILE coordinates ----
; The last tile column and row the streamer has satisfied. A crossing is
; detected by comparing these against the camera's current tile position, which
; makes the streamer idempotent: if a frame is missed, the next one catches up
; rather than losing a line.
str_col:        .res 2      ; world tile column
str_row:        .res 2      ; world tile row
str_attr_phase: .res 1      ; non-zero once the phase-1 attribute fix-up for
                            ; the current 16-pixel cycle has been applied

; ---- scratch for the streamer, main thread only ----
str_tmp0:       .res 1
str_tmp1:       .res 1
str_tmp2:       .res 1
str_tmp3:       .res 1

; ---- streaming instrumentation (section 12 requires it) ----
; Queue exhaustion must not happen during qualified gameplay, and "must not
; happen" is only a claim if something counts it. These saturate rather than
; wrap, like every other counter in this engine.
; ---- the camera's tile position for the current streaming pass ----
; Dedicated bytes, NOT tmp scratch. stream_attr_apply reaches
; queue_write_bytes and clobbers tmp0-tmp7, so the camera position cannot live
; there across a streaming call. An earlier version kept it in tmp6/tmp7 and
; the attribute pass destroyed it, after which stream_update read garbage as
; the camera row and performed a SPURIOUS ROW STREAM on every column crossing
; -- 50 extra queue bytes and 32 extra map lookups per crossing, which
; overran the frame. Four bytes of real storage instead.
cam_tcol:       .res 2      ; camera tile column
cam_trow:       .res 2      ; camera tile row

; ---- streaming loop state ----
; Dedicated bytes rather than tmp scratch. stream_attr_apply clobbers tmp0-tmp7
; on its way through queue_write_bytes, so anything a loop needs across that
; call cannot live there. An earlier version tried to stack-juggle it and was
; inventing save-variables as it went, which is how a subtle streaming bug gets
; written. These cost four bytes and make every loop obviously correct.
str_i:          .res 1      ; loop index
str_vcol:       .res 1      ; physical column being written
str_sel:        .res 1      ; which world column the attribute write uses
str_dir:        .res 1      ; $00 forward, $FF backward
str_sel_pal:    .res 1      ; palette being inserted
str_row_phys:   .res 1      ; physical row of the attribute row being rebuilt
str_keep:       .res 1      ; the three fields a partial update preserves
str_winbase:    .res 1      ; low byte of the column window's first member

; ---- grouping a column's quadrant writes into whole attribute bytes ----
; An attribute byte holds two vertically stacked quadrants, so a column's 16
; quadrant rows SHOULD cost 8 byte writes. They cost 8 or 9, and which depends
; on the camera, because the byte boundaries are fixed in VRAM at every fourth
; tile row while the camera's top row is wherever the player put it. The pass
; therefore groups by the byte index it computes rather than assuming a pairing:
; str_qbyte is the byte being accumulated, $FF when none is.
str_qbyte:      .res 1      ; shadow index of the byte being accumulated
str_qnew:       .res 1      ; shadow index this quadrant row belongs to

; ---- did anything in the line now being streamed get refused? -------------
; Cleared when a line starts, set by stream_count_overflow. The cursor only
; advances when it is still clear, so a line the queue could not take is
; retried rather than skipped. Assignment 007-C section 5.
str_failed:     .res 1      ; non-zero: this line was not fully accepted

; ---- the contested quadrant's VISIBLE partner --------------------------
; At even coarse X the aliased column is hidden behind the 8-pixel mask and
; shares its attribute quadrant with the visible column one to its right. That
; column's palette is fetched in the SAME map-row lookup as the aliased
; column's, because resolving the row pointer is most of the cost: a separate
; pass of sixteen world_palette_at calls consumed 99% of the main thread's
; slack on a crossing frame, against 745 of 1,835 spin iterations before it.
str_partcol:    .res 1      ; the OTHER contested member's METATILE column,
                            ; $FF when off the map
str_stagedali:  .res 1      ; non-zero: the column being streamed IS the
                            ; aliased member (true eastward, false westward)
str_partpal:    .res 1      ; its palette for the metatile row just fetched

; ---- BOTH candidate palettes are staged, for the visibility-weighted
; ---- schedule (Assignment 007-D section 4). ---------------------------
; The contested quadrant's owner CHANGES WITHIN an 8-pixel step: the partner
; owns it while its visible width is the greater, the aliased column once the
; aliased column's right-edge sliver overtakes it. So both palettes must be
; available at the switch, and re-reading the map at that moment would be a
; second decode pass -- which 007-C showed costs 97% of the frame's slack.
; Sixteen more bytes of RAM instead.
str_usepart:    .res 1      ; non-zero: the quadrant belongs to the partner
str_ownnow:     .res 1      ; the owner VRAM currently holds, so a rewrite
                            ; happens only when ownership actually changes
str_staged:     .res 1      ; non-zero once a real column stream has filled
                            ; attr_stage. Until then attr_track_owner must not
                            ; write: a scene load leaves the staging arrays
                            ; zeroed, and a spurious rewrite from them clobbers
                            ; nine attribute bytes of a freshly drawn scene --
                            ; measured as 15 wrong palette fields and 9 extra
                            ; $2007 writes per scene load.
str_switched:   .res 1      ; retained: reset marker for the step

; ---- the column staging cache ----
; A column of 31 tile rows is only 16 METATILE rows: each metatile supplies a
; top tile and a bottom tile. Caching the metatile lookup across the two rows
; it serves halves the map reads, and capturing the palette at the same time
; removes the attribute pass's lookups entirely. Together that took a crossing
; frame from overrunning its deadline to roughly 40% of one.
str_mtrow:      .res 2      ; the metatile row currently cached, +1 = none
str_mtidx:      .res 1      ; its metatile index
str_mtpal:      .res 1      ; its palette

str_overflow:   .res 2      ; VRAM updates the queue refused
str_cols:       .res 2      ; tile columns streamed
str_rows:       .res 2      ; tile rows streamed
str_attrs:      .res 2      ; attribute bytes queued
str_skipped:    .res 2      ; attribute writes skipped as redundant
; The high-water mark of queue occupancy the MAIN THREAD built, recorded before
; the NMI consumes it. Sampling ppubuf_len at a frame boundary always reads
; zero because the flush has already happened, so the figure the vertical-blank
; budget actually needs has to be recorded here, at the moment it is true.
str_qpeak:      .res 1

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

; -----------------------------------------------------------------------------
; Entity occupancy instrumentation (M1-D.3).
;
; TWELVE BYTES, and each one answers a measurement Assignment 011's approval
; section 4 and section 6 name explicitly. The approval authorises no
; additional persistent RAM "unless a concrete implementation requirement
; emerges"; the requirement is that the production ROM has no text renderer,
; so a figure a test must read has to be a named variable the Mesen symbol
; profile exports (CLAUDE.md section 6b). None of these is per-slot, so none
; of them scales with ENT_MAX.
;
; ALL SIX ARE 16-BIT AND SATURATE AT $FFFF rather than wrapping. Eight bits
; would wrap roughly every 255 queries, which over a 36,230-frame stability
; run would silently report a small number; a saturated counter is at least
; visibly saturated. A walked route issues of the order of a few thousand
; queries, so sixteen bits is the right width, not a precaution.
;
; Little-endian, low byte first, as the OCC_COUNT macro in occupancy.s and
; the harness's 16-bit reads both assume.
occ_queries:    .res 2      ; every call to tile_occupied
occ_src_refuse: .res 2      ; refused because an entity STANDS on the tile
occ_dst_refuse: .res 2      ; refused because a mover RESERVED the tile
occ_mover_seen: .res 2      ; queries that evaluated at least one step in
                            ; progress. Counts what was EXAMINED, not what
                            ; exists: a query refused by a source test exits
                            ; before reaching any later slot's reservation
occ_player_blk: .res 2      ; player steps refused by occupancy ALONE. Kept
                            ; apart from player_blocked, which has always
                            ; counted terrain refusals too and would conflate
                            ; walking into a wall with walking into an NPC
occ_npc_blk:    .res 2      ; NPC movement decisions refused by occupancy
                            ; alone. The denominator for section 6's blocked
                            ; turn frequency

; -----------------------------------------------------------------------------
; Interaction dispatch (M1-D.4). FIVE BYTES.
;
; THE FOUR RESULT BYTES ARE THE DISPATCH INTERFACE, not a cache: a future
; gameplay system reads them, and the production ROM has no text renderer, so
; a figure a test must see has to be a named variable the Mesen symbol
; profile exports. Nothing here is per-slot, so nothing scales with ENT_MAX.
;
; ONE-FRAME PUBLICATION. interact_update clears all four at its top and sets
; them only on the frame a deliberate press resolves. There is therefore no
; standing request for a later frame to misread, which is what assignment
; 012's approval section 6 asks for in preference to event machinery.
;
; act_map IS WHAT MAKES SCENE ISOLATION ENFORCEABLE. An authored identity is
; map-local and means nothing without the map it belongs to -- M1-D.2 lost a
; day to a test that compared one across a transition.
act_result:     .res 1      ; ACT_NONE / ACT_NO_REF / ACT_RESOLVED
act_def:        .res 1      ; authored identity of the target; ENT_FREE = none
act_id:         .res 1      ; the interaction reference; 0 = none
act_map:        .res 1      ; demo_map AT THE MOMENT OF DISPATCH

; THE DEMONSTRATION FEEDBACK COUNTDOWN, IN FRAMES, AND THE MAIN THREAD IS ITS
; ONLY WRITER. The NMI never touches it: the flash works by ORing
; ACT_FLASH_BIT into `ppu_mask`, the shadow the main thread already owns and
; the NMI merely publishes. So there is no interrupt/main-thread race to
; prevent, the NMI costs nothing extra, and src/runtime/frame.s -- which is
; SHARED WITH THE DIAGNOSTIC ROM -- needs no change at all.
act_flash:      .res 1

; ONE PENDING INTERACTION REQUEST, and one byte is enough (M1-D.4-A).
;
; Non-zero means "somebody pressed A and it has not been attempted yet". It
; carries NOTHING about the target: assignment 012-A section 6 forbids
; capturing a slot or a reference at press time, and the tile, identity,
; terrain and reference are all resolved when the attempt executes.
;
; A FLAG, NOT A COUNT, so several presses inside one step coalesce into one
; request for free. pad1_new is edge-triggered in the NMI, so holding A
; cannot generate a second one.
;
; CONSUMED BEFORE THE ATTEMPT, not after it: the request expires on the
; attempt whatever the outcome, so a press that finds nothing does not linger
; into the next step. It cannot span two steps anyway -- interact_update now
; runs at the movement-completion boundary, BEFORE start_step_if_idle can
; begin another one.
act_pending:    .res 1

; ---- the attribute shadow (M1-C) ----
; 64 bytes per physical nametable, 128 total, exactly as Assignment 007 section
; 11 proposes. This is the READ SOURCE for a partial attribute update, so a
; 2-bit field can be changed and the WHOLE byte written -- $2007 is never read
; back, which invariant 13 of CLAUDE.md forbids anyway with the DMC enabled.
;
; Indexed by PHYSICAL position, not by camera origin: half * 64 + (row within
; the nametable / 4) * 8 + column / 4. Section 11 requires attribute tracking
; to follow actual nametable occupancy, and this is what that means.
attr_shadow:    .res 128

; What VRAM is KNOWN to hold, so the skip-if-unchanged test compares against
; the PPU's contents rather than against the shadow we have just modified.
; Keeping one buffer for both made the comparison vacuous: the shadow was
; updated first, so it always equalled itself.
attr_mirror:    .res 128

; ---- streaming staging buffer ----
; One tile column is 30 bytes; one tile row is 32. The row buffers above are
; 32 bytes each and are used by the full-scene renderer, which never runs at
; the same time as incremental streaming, so a column is staged in row_buf_top
; rather than in 30 more bytes. This buffer is the ATTRIBUTE staging for a
; streamed line: 8 bytes, one per attribute row or column the line touches.
; SIXTEEN, not eight. A streamed tile column is one quadrant wide and 31 tile
; rows tall, which is 16 quadrant ROWS spread over 8 attribute bytes -- each
; byte covers 4 tile rows, so two quadrant rows. An earlier version wrote 8
; fields, stepping the world row by 4, and so only ever touched one vertical
; half of each byte; the other half kept whatever the scene load left there.
; Stationary screens were correct and scrolled ones were wrong in half their
; rows.
attr_stage:     .res 16     ; the ALIASED column's palette per quadrant row
attr_stage_part:.res 16     ; the visible PARTNER's, same indexing

; =========================== M2-E: THE SCENE-EXCLUSIVE OVERLAY ==============
; TWO HUNDRED AND EIGHTY-EIGHT BYTES AT $04A2-$05C1, AND NOT ONE BYTE OF NEW
; STORAGE. Assignment 021-B §4.2, Headquarters decisions D1 and D4.
;
; This is the same memory the four declarations above reserve. The battle
; scene uses it as working memory while a battle is running; exploration uses
; it as attribute-streaming state the rest of the time. Their lifetimes are
; disjoint and the disjointness is enforced STRUCTURALLY, not by convention --
; `battle_enter` does not return until the battle is over, so none of
; `stream_update`, `stream_column`, `stream_row` or `attr_track_owner` is
; CALLED while the battle owns these bytes, and the scene-return boundary in
; `world_main` stops exploration resuming before `load_scene` has rebuilt
; them. docs/architecture/BATTLE_SCENE.md §8 is the contract.
;
; WHY ALIASES AND NOT A SECOND RESERVATION. Invariant 1 says `ram_world.s` is
; the only place storage is RESERVED, and nothing below reserves anything:
; every name is an `=` alias onto storage already declared above. The
; precedent is `chr_readback = scene_tmp`, which has been in this file since
; M1-B. §4.2 forbids an alias creating an additional `.res`, and a `.res`
; here would also be invisible to ld65 as an overlap -- which is exactly why
; the two-MEMORY-region mechanism was rejected: the linker cannot tell a
; deliberate overlay from a mistake, so the one tool that would catch a
; 289th byte stops working. An alias plus an assertion moves the check from
; "nobody is looking" to "the build fails".
;
; WHAT IS DELIBERATELY NOT HERE. No roster, no enemy record, no action queue,
; no turn order. §3 forbids speculative combat structures and M2-E is a
; MEMORY mechanism, not combat. The interface a battle gets is a base, a size
; and a last byte; what it puts there is a later milestone's decision.

;: The overlay's first byte. A battle-side consumer indexes from here.
.export bov_base
bov_base      = attr_shadow

;: Its last byte, INCLUSIVE. Named so a boundary test can reach the final
;: byte without recomputing the arithmetic it is trying to check.
.export bov_last
bov_last      = attr_stage_part + 16 - 1

;: The exclusive end, for a containment test that reads naturally. Derived
;: from the alias and `BOV_SIZE`, which `world.inc` defines -- a constant
;: cannot be imported across modules, so the capacity lives there and the
;: address-valued names live here.
BOV_END       = bov_base + BOV_SIZE

; ---- the approved addresses, pinned as literals ----
; §4.2 requires the base, the exclusive end and the capacity be proven
; EXACTLY. Literals rather than derived expressions on purpose: a derived
; assertion would follow the declarations if they moved, which is precisely
; the failure it is supposed to catch.
.assert bov_base = $04A2, error, "the overlay base moved: D4 approves exactly $04A2"
.assert BOV_END  = $05C2, error, "the overlay's exclusive end moved: D4 approves exactly $05C2"
.assert BOV_SIZE = $0120, error, "the overlay capacity changed: D4 approves exactly 288 bytes"

; ---- the four physical members are contiguous and exactly fill it ----
; Inserting any declaration between them, or resizing one, fails here. Without
; these the overlay could silently come to cover someone else's storage.
.assert attr_mirror     = attr_shadow + 128,  error, "attr_mirror must follow attr_shadow: the M2-E overlay is one contiguous range"
.assert attr_stage      = attr_mirror + 128,  error, "attr_stage must follow attr_mirror: the M2-E overlay is one contiguous range"
.assert attr_stage_part = attr_stage + 16,    error, "attr_stage_part must follow attr_stage: the M2-E overlay is one contiguous range"
.assert attr_stage_part + 16 = BOV_END,       error, "the four overlay members no longer exactly fill $04A2-$05C1"

; ---- every battle-side alias is inside the approved range ----
; One pair per alias. §4.2 requires complete containment and no overlap
; outside the approved range; `bov_last` is tested against the INCLUSIVE end
; so an off-by-one in either direction fails.
.assert bov_base >= $04A2, error, "bov_base is below the approved overlay range"
.assert bov_base <  $05C2, error, "bov_base is above the approved overlay range"
.assert bov_last >= $04A2, error, "bov_last is below the approved overlay range"
.assert bov_last <  $05C2, error, "bov_last is above the approved overlay range"
.assert bov_last = BOV_END - 1, error, "bov_last is not the overlay's final byte"

; ---- the boundary bytes OUTSIDE the overlay, named so a test can watch them -
; `act_pending` is the byte immediately below and `ent_def` the byte
; immediately above. Both are legitimate mutable exploration fields, so a
; test must evaluate them during the correct ownership interval rather than
; demand they never change -- M2E_ARCHITECTURAL_ASSESSMENT.md §11B. They are
; asserted adjacent here so that if a future edit inserts padding, the test
; watching the wrong address fails loudly instead of watching nothing.
.assert act_pending + 1 = bov_base, error, "act_pending is no longer the byte below the overlay: the lower boundary sentinel would watch the wrong address"
.assert ent_def = BOV_END, error, "ent_def is no longer the byte above the overlay: the upper boundary sentinel would watch the wrong address"

; ================== M2-F.1: THE COMBAT MODEL, INSIDE THE OVERLAY ============
; TWO HUNDRED AND THIRTY-FIVE BYTES OF THE OVERLAY'S 288, AND NOT ONE BYTE OF
; NEW STORAGE. Assignment 022-C §9; the ledger is
; `M2F_SPECIFICATION_ADDENDUM.md` §6 and it is reproduced byte for byte below.
;
; EVERY NAME HERE IS AN `=` ALIAS onto `bov_base`, which is itself an alias
; onto `attr_shadow`. Nothing below reserves anything, so invariant 1 holds
; and the 021-B §4.2 prohibition on an alias creating an additional `.res`
; holds with it. The lifetime argument is M2-E's and is unchanged: these bytes
; are exploration's attribute-streaming state except while `battle_enter` is
; on the stack, and `battle_enter` does not return until the battle is over.
;
; WHY OFFSETS FROM `bov_base` AND NOT FROM EACH OTHER. A chain of
; `cb_flags = cb_id + CB_MAX` expressions is shorter to write and silently
; absorbs a mistake: insert one field and every later address shifts, and the
; containment assertions still pass because the whole chain moved together.
; An explicit offset per field makes the ledger and the code the same
; statement -- change one without the other and the field lands somewhere the
; ledger does not describe, where `HostCombatOverlayLedger` fails.
;
; THE LEDGER. Offsets are from `bov_base` = $04A2.
;
;   off  size  field(s)                                     group
;   ---  ----  -------------------------------------------  ---------------
;     0   160  cb_id .. cb_limit, 20 arrays of CB_MAX        per-combatant
;   160     8  cb_order                                     turn order
;   168     8  cb_vis_pose                                  presentation
;   176     8  act_tseq                                     target sequence
;   184     3  cb_round, cb_turn, cb_outcome                 round / turn
;   187    14  act_actor .. act_committed                    action singletons
;   201     3  act_entry_done, act_res_done, act_sec_done    execution guards
;   204    12  cmb_a .. cmb_h, cmb_prod                      arithmetic scratch
;   216     5  rng_state, rng_calls                          RNG
;   221    14  anm_* , dmg_show, mark_draw, q_*              presentation
;   ---  ----
;   235        TOTAL, against a 288-byte overlay: 53 spare
;
; WHAT M2-F.1 INITIALIZES AND WHAT IT ONLY DECLARES. §9 asks for the
; declaration; §11 asks for initialization; the mechanics are M2-F.2 and
; later and are NOT AUTHORISED. So `cb_initialize` establishes every one of
; these 235 bytes -- a field with no mechanic yet gets its documented initial
; representation, never whatever the previous owner left -- and nothing in
; this milestone writes any of them again. A field that is declared and never
; re-written is deliberate here and is not dead allocation: it costs no
; storage, because the storage is exploration's.

;: The combat model's first byte, and the overlay's. Named separately so a
;: test can state "the model starts at the overlay base" as a claim rather
;: than assume it.
.export cbv_base
cbv_base        = bov_base

; ---- the twenty per-combatant arrays, 20 x CB_MAX = 160 bytes -------------
; **THE ADJACENT-FIELD HAZARD IS THE PARTY LESSON AND IT APPLIES HERE.** The
; arrays are CB_MAX bytes each and consecutive, so `sta cb_id, x` with X = 8
; writes the first byte of `cb_flags` -- a different field of the same
; combatant, no fault, plausible result. Every write must come from an index
; that has been bounded against CB_MAX; `cb_initialize` is the only writer in
; M2-F.1 and it iterates a literal count rather than a variable.
;
; **AND THE TWO HALVES OF THE 16-BIT FIELD ARE ADJACENT, LOW FIRST**, for the
; reason `pty_hp_lo`/`pty_hp_hi` are: a future accessor reaching the high byte
; at `base + CB_MAX` is correct only while that holds. An assertion below
; pins it.
.export cb_id, cb_flags, cb_hp_lo, cb_hp_hi
cb_id           = cbv_base +   0    ; character id or enemy definition id; CB_EMPTY = none
cb_flags        = cbv_base +   8    ; CB_F_* -- liveness, side, and the round bits
cb_hp_lo        = cbv_base +  16    ; current HP, low
cb_hp_hi        = cbv_base +  24    ; current HP, high

; THE SIX EFFECTIVE COMBAT STATISTICS, and "effective" is the whole point.
; `PARTY_STATE.md` forbids storing a derived statistic in PERSISTENT RAM
; because base-plus-equipment has no finalized formula yet; a BATTLE-LOCAL
; snapshot is a different thing -- it is established once at initialization,
; read many times per round, and discarded with the scene. The party's
; persistent base values in `pty_*` remain the source of truth and are never
; written from here.
.export cb_eatk, cb_edef, cb_eagi, cb_emag, cb_eres, cb_elck
cb_eatk         = cbv_base +  32
cb_edef         = cbv_base +  40
cb_eagi         = cbv_base +  48
cb_emag         = cbv_base +  56
cb_eres         = cbv_base +  64
cb_elck         = cbv_base +  72

; Initiative and its tie-breaker. **`cb_tie` IS A FULL BYTE**, not three bits:
; addendum §3.2 measured a 3-bit draw leaving up to 2.5% of rounds decided by
; slot index, and a full byte takes that under 0.08% at no cost, because the
; byte is allocated either way.
.export cb_init, cb_tie
cb_init         = cbv_base +  80
cb_tie          = cbv_base +  88

; The four status bytes. Packed by DURATION rather than one byte per status,
; which is what keeps twelve statuses inside four bytes; `cb_st_pois_sil`
; carries poison and silence in one byte because neither needs more than a
; nibble of duration.
.export cb_st_incap, cb_st_speed, cb_st_pois_sil, cb_st_blind
cb_st_incap     = cbv_base +  96
cb_st_speed     = cbv_base + 104
cb_st_pois_sil  = cbv_base + 112
cb_st_blind     = cbv_base + 120

; The Resonance mark and its metadata. `cb_mark_meta` carries the round the
; mark was applied, which is what makes expiry `(cb_round - p) & 3` rather
; than a per-combatant countdown.
.export cb_mark, cb_mark_meta
cb_mark         = cbv_base + 128    ; mark id, or CB_NO_MARK
cb_mark_meta    = cbv_base + 136    ; the round of application

; The enemy AI class and the limit gauge. Declared, not used: M2-F.1 has no
; AI and no limit mechanic, and §9 asks for the model to be complete so the
; ledger can be checked once rather than renegotiated per milestone.
.export cb_ai, cb_limit
cb_ai           = cbv_base + 144
cb_limit        = cbv_base + 152

; ---- turn order, pose, target sequence: 3 x CB_MAX = 24 bytes -------------
; **`cb_count` IS DELIBERATELY ABSENT**, and it is the `ent_count` /
; `party_count` lesson for the third time: a stored population invites a
; prefix bound that skips every live combatant above a hole. Population is
; derived by scanning `cb_flags` for CB_F_LIVE, and nothing may iterate on
; the result.
.export cb_order, cb_vis_pose, act_tseq
cb_order        = cbv_base + 160    ; slot indices in initiative order
cb_vis_pose     = cbv_base + 168    ; the pose each combatant is DISPLAYED in
act_tseq        = cbv_base + 176    ; resolved target SEQUENCE, one per hit; $FF = consumed

; ---- round and turn singletons, 3 bytes -----------------------------------
.export cb_round, cb_turn, cb_outcome
cb_round        = cbv_base + 184    ; round counter; mark expiry reads it modulo 4
cb_turn         = cbv_base + 185    ; cursor into cb_order
cb_outcome      = cbv_base + 186    ; none / victory / defeat / escape / abort

; ---- the fourteen action singletons, 14 bytes ------------------------------
; One action is in flight at a time, which is what makes these singletons
; rather than arrays. `act_cost_paid` and `act_committed` are ACTION-WIDE
; one-way latches and are counted here; the three PER-ENTRY guards are the
; group below.
.export act_actor, act_ability, act_target, act_kind, act_stage
.export act_hit_idx, act_hits, act_dmg_lo, act_dmg_hi, act_flags
.export act_mark_roll, act_react_src, act_cost_paid, act_committed
act_actor       = cbv_base + 187    ; acting combatant slot
act_ability     = cbv_base + 188
act_target      = cbv_base + 189    ; the primary target slot
act_kind        = cbv_base + 190    ; ATTACK / MAGIC / SKILL / DEFEND / ITEM / FLEE
act_stage       = cbv_base + 191    ; the resolution state machine's position
act_hit_idx     = cbv_base + 192    ; cursor into act_tseq
act_hits        = cbv_base + 193    ; authored hit count
act_dmg_lo      = cbv_base + 194    ; this entry's resolved magnitude, low
act_dmg_hi      = cbv_base + 195    ; high
act_flags       = cbv_base + 196    ; per-entry outcome bits 0-4, action-wide 5-6
act_mark_roll   = cbv_base + 197
act_react_src   = cbv_base + 198    ; whose mark a reaction consumed
act_cost_paid   = cbv_base + 199    ; the cost-deduction latch
act_committed   = cbv_base + 200    ; the double-execution latch

; ---- the three execution guards, 3 bytes -----------------------------------
; **THE PRIMARY GUARD IS PER SEQUENCE ENTRY, NOT PER COMBATANT** -- addendum
; §1.5, and getting that wrong would suppress hits 2 and 3 of a three-hit
; attack on one target. These three replace 022-A.1's `act_done`,
; `act_react_done` and `act_apply_done`: the same three bytes with different
; and now correct semantics.
.export act_entry_done, act_res_done, act_sec_done
act_entry_done  = cbv_base + 201    ; HP applied by the CURRENT entry's primary hit
act_res_done    = cbv_base + 202    ; BITMASK: which combatants' Resonance
                                    ; evaluation this ACTION has claimed
act_sec_done    = cbv_base + 203    ; secondary effects done for this entry

; ---- arithmetic scratch, 12 bytes -----------------------------------------
; `cmb_a` is the base of EIGHT consecutive scratch bytes, named as one array
; so a routine can index them; `cmb_prod` is a 32-bit product, which is what a
; 16-bit multiply needs and what the initiative formula's intermediate uses.
.export cmb_a, cmb_prod
cmb_a           = cbv_base + 204    ; cmb_a .. cmb_h, 8 bytes
cmb_prod        = cbv_base + 212    ; 4 bytes

; ---- the RNG, 5 bytes ------------------------------------------------------
; **THE RNG STATE LIVES IN THE OVERLAY AND THAT IS A DECISION.** It means a
; battle's random sequence does not survive the battle, which is correct for a
; combat RNG and wrong for anything exploration would want -- so exploration
; must not acquire one here. `rng_calls` is a counter a qualification run
; reads to prove the draws happened at all.
.export rng_state, rng_calls
rng_state       = cbv_base + 216    ; 4 bytes
rng_calls       = cbv_base + 220

; ---- presentation, 14 bytes ------------------------------------------------
; Separate from the model on purpose: `anm_*` and `q_*` are what the
; presentation side may advance while the resolution side may not write a
; `cb_*` field -- addendum §1.9's read/write split -- and keeping them in one
; contiguous run makes that split checkable by ADDRESS.
.export anm_stage, anm_timer, anm_subject, anm_kind, anm_shake
.export anm_epos, anm_eleft
.export dmg_show, mark_draw, q_pending, q_which, q_row, q_stage, q_cursor
anm_stage       = cbv_base + 221
anm_timer       = cbv_base + 222
anm_subject     = cbv_base + 223
anm_kind        = cbv_base + 224
anm_shake       = cbv_base + 225
dmg_show        = cbv_base + 226    ; 3 bytes
mark_draw       = cbv_base + 229
q_pending       = cbv_base + 230
q_which         = cbv_base + 231
q_row           = cbv_base + 232
q_stage         = cbv_base + 233
q_cursor        = cbv_base + 234

; ---- 024-E-R2 §B: the enemy animation's resumable paint, 3 bytes ----------
; `anm_epos` is the triple-list walker's position inside the composited scene
; list and `anm_eleft` the cells of the current enemy still to paint; zero
; means no pass is in progress. They are here, at the END of the presentation
; run, because §1.9's read/write split is checked BY ADDRESS and these are
; written by the presentation side only.
;
; **THE POSITION IS STATE BECAUSE THE PAINT CANNOT ALWAYS FINISH IN ONE
; FRAME.** Measured per enemy against the 84-byte production budget: GRUB 30
; queue bytes to repaint and 23-26 to blank, CRAWLER 55 and 48, WARDEN 92 and
; 68, COLOSSUS 134 and 111. The two large creatures exceed it, so the painter
; resumes -- and recomputing the walker from a cell index instead would need a
; 16-bit multiply and three 16-bit adds in bank 4, which is the scarcer
; resource. Both are single-enemy formations, so a partially repainted frame
; can never disturb a neighbour.
anm_epos        = cbv_base + 235    ; 2 bytes
anm_eleft       = cbv_base + 237

; ---- 025-C: battle-local party MP, 8 bytes -------------------------------
; **FOUR INDEPENDENTLY ADDRESSABLE 16-BIT PARTY VALUES**, and sixteen bits
; because the authored maximum is 999 -- WREN is deliberately the roster's
; 16-bit outlier, so an 8-bit field would truncate it.
;
; **PARTY SLOTS ONLY. ENEMY MP STORAGE IS NOT AUTHORIZED** and the arrays are
; PTY_MAX long rather than CB_MAX, so an enemy slot cannot be addressed at
; all: `cb_mp_lo + 4` is `cb_mp_hi + 0`, which is why the affordability path
; bounds the slot before it indexes. That is the `pty_resolve` adjacent-field
; hazard and it is the reason the bound is in ONE place.
;
; Low first and adjacent, like every other 16-bit pair here: an accessor
; reaches the high byte at `base + PTY_MAX`.
.export cb_mp_lo, cb_mp_hi
cb_mp_lo        = cbv_base + 238    ; PTY_MAX bytes
cb_mp_hi        = cbv_base + 242    ; PTY_MAX bytes

; ---- 027-D: the published reward, 2 bytes, A DRAW ON THE PROTECTED RESERVE
; **THIS IS NOT FREE SPACE AND IT IS NOT PERMANENT RAM EITHER.** The overlay's
; 42 spare bytes are a RATIFIED RESERVE, not a pool -- 026-H §3 fixed the
; ledger at 246 occupied and 42 protected -- so these two are a draw against it
; and are named in 027-A's consolidated request. Zero permanent RAM, which is
; what 027-A has none of to spend.
;
; 16-bit because four large rewards exceed a byte. It is PUBLISHED for the
; progression system M3 owns: nothing here accumulates it into a character,
; and `cb_initialize` zeroes it with the rest of the scene scalars.
.export cb_reward_lo, cb_reward_hi
cb_reward_lo    = cbv_base + 246
cb_reward_hi    = cbv_base + 247

;: The model's last byte, INCLUSIVE. Named so a boundary test can reach the
;: final byte without recomputing the arithmetic it is trying to check --
;: `bov_last` exists for the same reason and is 50 bytes higher.
.export cbv_last
cbv_last        = cbv_base + CBV_SIZE - 1

; ---- the approved footprint, pinned as literals ---------------------------
; §9 requires the model's extent be proven EXACTLY, and these are literals
; rather than derived expressions for the reason M2-E's are: a derived
; assertion follows the declarations if they move, which is the failure it is
; supposed to catch.
.assert cbv_base = $04A2, error, "the combat model's base moved: it must start at the overlay base $04A2"
.assert cbv_last = $0599, error, "the combat model's last byte moved: 027-D approves exactly 248 bytes ending at $0599 -- 246 plus the two published reward bytes"
.assert CBV_SIZE = 248, error, "the combat model's size changed: 024-E-R2's 238, 025-C's eight battle-local MP bytes and 027-D's two published reward bytes"
.assert CBV_SIZE + CBV_SPARE = BOV_SIZE, error, "246 + 42 must be the overlay's 288: the ledger and the capacity disagree"

; ---- COMPLETE CONTAINMENT IN THE OVERLAY ----------------------------------
; The whole point of declaring the model as aliases is that it cannot escape
; the overlay without the build failing. Both ends, so an off-by-one in either
; direction fails.
.assert cbv_base >= bov_base, error, "the combat model starts below the M2-E overlay"
.assert cbv_last <= bov_last, error, "the combat model ENDS PAST THE M2-E OVERLAY: it would alias ent_def and the entity table"
.assert cbv_last <  $05C2, error, "the combat model's last byte is outside the approved overlay range"

; ---- the field layout itself, field by field ------------------------------
; Each of these fails if a field moves, is resized, or is inserted between
; two others. Without them the ledger above would be prose: the code could
; disagree with it and nothing would notice until a routine wrote one field
; and a test read another.
.assert cb_flags       = cb_id + CB_MAX,          error, "cb_flags must follow cb_id"
.assert cb_hp_lo       = cb_flags + CB_MAX,       error, "cb_hp_lo must follow cb_flags"
.assert cb_hp_hi       = cb_hp_lo + CB_MAX,       error, "cb_hp_hi must be ADJACENT TO cb_hp_lo AND HIGHER: a 16-bit accessor reaches the high byte at base + CB_MAX"
.assert cb_eatk        = cb_hp_hi + CB_MAX,       error, "cb_eatk must follow cb_hp_hi"
.assert cb_edef        = cb_eatk + CB_MAX,        error, "cb_edef must follow cb_eatk"
.assert cb_eagi        = cb_edef + CB_MAX,        error, "cb_eagi must follow cb_edef"
.assert cb_emag        = cb_eagi + CB_MAX,        error, "cb_emag must follow cb_eagi"
.assert cb_eres        = cb_emag + CB_MAX,        error, "cb_eres must follow cb_emag"
.assert cb_elck        = cb_eres + CB_MAX,        error, "cb_elck must follow cb_eres"
.assert cb_init        = cb_elck + CB_MAX,        error, "cb_init must follow cb_elck"
.assert cb_tie         = cb_init + CB_MAX,        error, "cb_tie must follow cb_init"
.assert cb_st_incap    = cb_tie + CB_MAX,         error, "cb_st_incap must follow cb_tie"
.assert cb_st_speed    = cb_st_incap + CB_MAX,    error, "cb_st_speed must follow cb_st_incap"
.assert cb_st_pois_sil = cb_st_speed + CB_MAX,    error, "cb_st_pois_sil must follow cb_st_speed"
.assert cb_st_blind    = cb_st_pois_sil + CB_MAX, error, "cb_st_blind must follow cb_st_pois_sil"
.assert cb_mark        = cb_st_blind + CB_MAX,    error, "cb_mark must follow cb_st_blind"
.assert cb_mark_meta   = cb_mark + CB_MAX,        error, "cb_mark_meta must follow cb_mark"
.assert cb_ai          = cb_mark_meta + CB_MAX,   error, "cb_ai must follow cb_mark_meta"
.assert cb_limit       = cb_ai + CB_MAX,          error, "cb_limit must follow cb_ai"
.assert cb_order       = cb_limit + CB_MAX,       error, "cb_order must follow the twenty per-combatant arrays"
.assert cb_vis_pose    = cb_order + CB_MAX,       error, "cb_vis_pose must follow cb_order"
.assert act_tseq       = cb_vis_pose + CB_MAX,    error, "act_tseq must follow cb_vis_pose"
.assert cb_round       = act_tseq + CB_MAX,       error, "cb_round must follow act_tseq"
.assert cb_round + 3   = act_actor,               error, "the three round/turn singletons must exactly precede act_actor"
.assert act_actor + 14 = act_entry_done,          error, "the fourteen action singletons must exactly precede the three guards"
.assert act_entry_done + 3 = cmb_a,               error, "the three execution guards must exactly precede the arithmetic scratch"
.assert cmb_a + 8      = cmb_prod,                error, "cmb_prod must follow the eight cmb_a..cmb_h scratch bytes"
.assert cmb_prod + 4   = rng_state,               error, "rng_state must follow cmb_prod's four bytes"
.assert rng_state + 4  = rng_calls,               error, "rng_calls must follow rng_state's four bytes"
.assert rng_calls + 1  = anm_stage,               error, "the presentation group must follow the RNG"
.assert q_cursor + 1   = anm_epos,                error, "the enemy animation's paint cursor must follow the queued-figure group"
.assert anm_epos + 2   = anm_eleft,               error, "anm_eleft must follow anm_epos's TWO bytes: the painter writes a 16-bit position there"
.assert anm_eleft + 1  = cb_mp_lo,                error, "battle-local MP must follow the paint cursor"
.assert cb_mp_hi       = cb_mp_lo + PTY_MAX,      error, "cb_mp_hi must be exactly PTY_MAX above cb_mp_lo: an accessor reaches the high byte there, and separating the pair leaves every value looking plausible"
.assert cb_mp_hi + PTY_MAX = cb_reward_lo,        error, "027-D's published reward must follow the battle-local MP arrays"
.assert cb_reward_hi   = cb_reward_lo + 1,        error, "cb_reward_hi must be adjacent to cb_reward_lo, low first: the pair is read as a 16-bit figure and separating it leaves both halves looking plausible"
.assert cb_reward_hi   = cbv_last,                error, "cb_reward_hi must END the model: the ledger ends with it"

; ---- the twenty per-combatant arrays occupy exactly 160 bytes -------------
; Stated as its own claim because "20 arrays" is the figure the addendum
; ledger quotes and the figure a reader checks first.
.assert cb_order - cb_id = 20 * CB_MAX, error, "the per-combatant arrays no longer occupy exactly 20 * CB_MAX = 160 bytes"

; ---- the entity table's per-entity arrays (M1-D.0) ----
; Working memory rather than zero page: these are indexed with `lda arr, x`,
; which is 4 cycles absolute and 4 cycles zero-page-indexed on a 6502 -- the
; one addressing mode where zero page buys nothing. Zero page is the scarcer
; resource (113 bytes free against 587 here), so the arrays go where there is
; room and the scalars above stay where the saving is real.
;
; ent_off_x and ent_off_y are SIGNED, -15..15, exactly as player_off_x is, so
; that an entity mid-step between two metatiles has one position and not two.
ent_def:        .res ENT_MAX    ; ROM definition index; ENT_FREE = empty slot
ent_mt_x:       .res ENT_MAX    ; metatile X
ent_mt_y:       .res ENT_MAX    ; metatile Y
ent_off_x:      .res ENT_MAX    ; signed subtile offset within the metatile
ent_off_y:      .res ENT_MAX
ent_dir:        .res ENT_MAX    ; facing, DIR_DOWN..DIR_RIGHT
ent_step:       .res ENT_MAX    ; frames left in the step in progress; 0 = idle
ent_pose:       .res ENT_MAX    ; animation pose
ent_walk:       .res ENT_MAX    ; frames until the walk cycle advances
ent_flags:      .res ENT_MAX    ; ENT_F_*; VISIBLE and DRAWN are per-frame
ent_timer:      .res ENT_MAX    ; behaviour timer

; THE BEHAVIOUR CLASSIFICATION, CACHED FROM THE ROM DEFINITION.
;
; ENT_BEH_* for this slot, copied out of the ROM definition record by
; ent_set_state while that record is already open. It is NOT a second source
; of truth: the ROM record remains authoritative and this is a copy of one
; field of it, made once, at spawn.
;
; WHY A COPY IS SAFE HERE AND WOULD NOT BE FOR MOST FIELDS. The
; classification is a pure function of ent_def and ent_state, and both change
; only in ent_set_state, which respawns every slot when it runs. There is one
; initialization point and NO invalidation point, which is what makes a cache
; with no refresh logic correct rather than merely convenient.
;
; WHY IT EXISTS. Deriving it per use cost 86 cycles and happened twice per
; active entity per frame -- 1,378 cycles on the binding frame, 55% of the
; whole entity update path, to re-derive a byte that cannot have changed.
; Assignment 008-C.2; M1D0C_REPORT.md section 2 is the investigation.
;
; A FREE SLOT READS AS ENT_BEH_STILL, which is 0, so ent_init's clear is
; exactly what the removed def_byte_beh returned for ent_def == ENT_FREE.
; test_a_free_slot_caches_the_still_classification pins the coincidence.
;
; FUTURE REQUIREMENT. Any production operation that changes an INSTANTIATED
; entity's behaviour classification -- a scripted NPC that stops pacing, a
; cutscene that takes control -- must write this byte at the same time. There
; is deliberately no per-frame invalidation to catch it.
ent_beh:        .res ENT_MAX    ; cached ENT_BEH_*; see above

; ============================================ map transitions (M1-D.1) ===
;
; WHERE THE PLAYER ENTERS THE NEXT MAP. `player_init` reads the map's own
; authored spawn unless `entry_valid` says otherwise, which is the whole of
; the change destination-specific entry needs: a transition sets these three
; and the existing scene loader does the rest.
;
; `entry_valid` is a flag rather than a sentinel coordinate because every
; coordinate value is a legitimate place to stand -- the same reason the
; transition list has a count and not a terminator.
entry_valid:    .res 1      ; non-zero: use entry_mt_* and entry_dir
entry_mt_x:     .res 1      ; destination metatile, honoured once
entry_mt_y:     .res 1
entry_dir:      .res 1      ; DIR_* the player faces on arrival

; THE RE-ARM RULE: ONE SUPPRESSED METATILE, NOT A BARE FLAG.
;
; A trigger is ignored while the player is standing on the metatile they
; ARRIVED on, and only that one. The suppression is set to the entry
; coordinate by every scene load and cleared the moment the player completes
; a step anywhere else.
;
; WHY NOT A SINGLE ARMED FLAG, which is what this was first. A bare flag
; cleared on arrival and set again by stepping onto a non-trigger looked
; smaller, and it made the interiors IMPOSSIBLE TO LEAVE. The player arrives
; one tile inside the room, steps down onto the doorway -- which is the exit
; trigger -- and the flag was still clear, so nothing happened; they then had
; to step off it and back on. Found by walking the compiled routes, not by
; reading the code.
;
; Keyed on position, every case section 8 lists works out:
;
;   arriving ON a reciprocal trigger   suppressed, so no loop
;   arriving BESIDE the exit           the first step onto it fires
;   holding the button through         the held step lands elsewhere, which
;                                      clears the suppression
;   stepping off and back on           fires again, every time
;
; It is still an entry/re-arm rule and still has no timer and no cooldown.
trans_sup_valid: .res 1     ; non-zero: ignore a trigger at the coords below
trans_sup_x:    .res 1
trans_sup_y:    .res 1

; Set by `player_update` when a trigger fired, read and cleared by
; `world_main`. The main loop abandons the rest of the frame when it is set:
; nothing should compose OAM or queue terrain for a map the player has just
; left. Section 9 item 9 -- eliminating stale source-map work -- is mostly
; achieved by not producing it.
trans_pending:  .res 1

; Set by `advance_step` on the frame a step completed, cleared by
; `player_update` at the top of every frame. One byte, and it exists because
; the trigger must be evaluated at the logical movement boundary and nothing
; else in the engine needed to know when a step ended.
player_arrived: .res 1

; ---------------------------------------- transition presentation (009) ---
;
; `trans_style` USED TO LIVE HERE and is deliberately gone: one byte holding
; which of three transition candidates was selected, cycled by START held + B.
; The owner selected Candidate B2, the artistic decision is final, and
; assignment 009's final approval §3 removes the comparison machinery from the
; runtime rather than leaving a configurable effects framework behind. The byte
; is returned to the unallocated pool.

; HOW DARK, 0 = full brightness. Applied by world_load_palettes and
; ms_load_sprite_palette as well as by the fade itself, which is what makes
; the destination appear already dark instead of flashing at full brightness
; for a frame before the fade-in starts.
fade_level:     .res 1

; STAGING FOR THE QUEUED PALETTE BYTES. queue_write_bytes copies from a source
; ADDRESS, so the darkened values need somewhere addressable; they cannot be
; computed into the queue.
;
; THE BASE COLOURS STAY IN ROM. This is not a palette shadow -- nothing
; durable is kept here, and world_palettes and player_sprite_palette remain
; the only copy of the authored values. Each fade step recomputes from them.
fade_buf:       .res PALETTE_ENTRIES

; Saturating count of fade palette writes the VRAM queue refused. Should be
; zero: twenty bytes against an 84-byte budget with the streamer idle. A test
; asserts it.
fade_refused:   .res 1

; Non-zero when the pending scene load came from WALKING onto a trigger
; rather than from the diagnostic map selector. Only a walked transition is
; presented with a fade: the comparison the owner is making is about doors,
; and fading the debug selector would confuse it.
trans_was_walk: .res 1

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

; ================================== M2-A: the far-call ABI ===============
; FOUR BYTES, AND THEY ARE AN EXPLICIT ALLOCATION FROM THE GAMEPLAY
; RESERVATION, not an incidental one. Assignment 017 section 7 forbids
; spending that reservation implicitly, so: 547 bytes were free, 543 are now,
; and the surplus above the 512-byte reservation falls from 35 to 31.
; docs/milestones/M2A_REPORT.md carries the ledger.
;
; ABSOLUTE, NOT ZERO PAGE, deliberately. `jmp (abs)` takes a full 16-bit
; operand, so far_addr gains nothing from page zero, and `lda far_bank` costs
; one extra cycle per far call -- which happens once per frame at the scene
; level. Zero page has 90 free bytes and is the scarcer resource; the far-call
; ABI does not need to be the thing that spends it.
;
; far_bank and far_addr are set by the CALLER immediately before the call and
; are not live across it, so they are nesting-safe. far_retv is written only
; AFTER the callee has returned, which is why it is nesting-safe too. The
; outgoing bank is NOT here -- it is on the stack, because a variable would be
; overwritten by an inner call. See src/world/farcall.s.
far_bank:       .res 1      ; target PRG bank, 2..61
far_addr:       .res 2      ; target address, $8000..$9FFF
far_retv:       .res 1      ; far_call's own: the callee's A across the restore

; ================================= M2-B: the text renderer ==============
; EIGHTEEN BYTES, AND THEY ARE AN EXPLICIT ALLOCATION FROM THE GAMEPLAY
; RESERVATION. Assignment 018 §5 requires any new allocation be justified and
; recorded: 543 bytes were free, 525 are now, and the surplus above the
; 512-byte reservation falls from 31 to 13. docs/milestones/M2B_REPORT.md
; carries the ledger.
;
; wtext_buf IS SIXTEEN BYTES BECAUSE THE QUEUE BUDGET CHOSE IT, not because
; sixteen characters is a satisfying number. A queued byte run costs its
; payload plus FOUR header bytes -- measured, ppubuf_len advances by exactly
; 20 for a 16-character write -- the streamer's worst frame is a 48-byte row
; crossing, and 48 + 20 = 68 of the 84-byte budget: one text update coexists
; with the worst streaming frame and two (88) do not.
;
; THE TWO COUNTERS ARE SEPARATE ON PURPOSE. A queue refusal is ordinary back
; pressure a caller should retry; an out-of-range request is a programming
; error. One byte each, both saturating at 255, because a count that wraps to
; zero reads as "no failures".
wtext_buf:      .res 16     ; ASCII converted to production tile indices
wtext_refused:  .res 1      ; queued updates the 84-byte budget refused
wtext_bad:      .res 1      ; out-of-range requests: caller bugs

; ================================ M2-C: persistent party state ==========
; EIGHTY-ONE BYTES, AND THEY ARE THE FIRST DELIBERATE DRAW ON THE 512-BYTE
; GAMEPLAY RESERVATION. Every allocation before this one came out of the
; SURPLUS above the reservation; this one does not, and that is what
; assignment 019 §3 authorises and requires be charged explicitly:
;
;   free internal RAM         525 -> 444
;   of which the reservation  512 -> 431      <- the draw is 81, all of it here
;   unreserved surplus         13 ->  13      <- UNTOUCHED, and it must stay so
;
; §3 approved up to 124 bytes. **81 IS WHAT M2-C's REQUIREMENTS JUSTIFY** and
; the remaining 43 are NOT taken: there is no inventory buffer, no quest-flag
; region and no battle working memory here, because §3 forbids allocating them
; merely because the ceiling permits it. docs/milestones/M2C_REPORT.md §5
; carries the ledger and PARTY_STATE.md §2 the derivation.
;
; STRUCT OF ARRAYS, NOT ARRAY OF STRUCTS, for the reason the entity table is:
; `lda pty_hp_lo, x` with the member index in X is one instruction, where a
; record stride needs a multiply. The cost is that a 16-bit field is two
; arrays.
;
; THE TWO HALVES OF A 16-BIT FIELD MUST BE ADJACENT, low array first, because
; `party_get` reaches the high byte as `base + PTY_MAX`. That is an invariant
; of the accessor rather than a convention, so it is ASSERTED below -- reorder
; these declarations and the build fails instead of the field silently
; reading another field's bytes.
;
; NO ZERO PAGE. §3 forbids new zero-page allocation without approval, and
; nothing here needs it: the accessor reaches every array through a pointer it
; builds from a table, so an absolute base costs the same as a zero-page one.

; ---- one-byte fields ----
pty_id:         .res PTY_MAX    ; character identity, or PTY_EMPTY
pty_level:      .res PTY_MAX
pty_atk:        .res PTY_MAX    ; BASE statistics. The effective value, base
pty_def:        .res PTY_MAX    ; plus equipment, is DERIVED and is not
pty_agi:        .res PTY_MAX    ; stored -- §4 forbids finalizing equipment
pty_mag:        .res PTY_MAX    ; effects, so the derivation does not exist yet
pty_eq_wep:     .res PTY_MAX    ; EQUIPMENT IDENTIFIERS ONLY. No effects.
pty_eq_arm:     .res PTY_MAX
pty_eq_acc:     .res PTY_MAX
pty_status:     .res PTY_MAX    ; persistent status flags, bit meanings TBD

; ---- 16-bit fields, low array first and the two halves adjacent ----
pty_xp_lo:      .res PTY_MAX
pty_xp_hi:      .res PTY_MAX
pty_hp_lo:      .res PTY_MAX
pty_hp_hi:      .res PTY_MAX
pty_hpmax_lo:   .res PTY_MAX
pty_hpmax_hi:   .res PTY_MAX
pty_mp_lo:      .res PTY_MAX
pty_mp_hi:      .res PTY_MAX
pty_mpmax_lo:   .res PTY_MAX
pty_mpmax_hi:   .res PTY_MAX

; THE ADJACENCY INVARIANT, asserted rather than trusted. party_get and
; party_put compute the high byte's address as base + PTY_MAX; if a future
; edit separates a pair, the field would read or write whatever array landed
; in between, and every value would still look plausible.
.assert pty_xp_hi    = pty_xp_lo    + PTY_MAX, error, "pty_xp_hi must follow pty_xp_lo: party_get reaches the high byte as base + PTY_MAX"
.assert pty_hp_hi    = pty_hp_lo    + PTY_MAX, error, "pty_hp_hi must follow pty_hp_lo: party_get reaches the high byte as base + PTY_MAX"
.assert pty_hpmax_hi = pty_hpmax_lo + PTY_MAX, error, "pty_hpmax_hi must follow pty_hpmax_lo: party_get reaches the high byte as base + PTY_MAX"
.assert pty_mp_hi    = pty_mp_lo    + PTY_MAX, error, "pty_mp_hi must follow pty_mp_lo: party_get reaches the high byte as base + PTY_MAX"
.assert pty_mpmax_hi = pty_mpmax_lo + PTY_MAX, error, "pty_mpmax_hi must follow pty_mpmax_lo: party_get reaches the high byte as base + PTY_MAX"

; ONE SATURATING COUNTER, for the reason wtext_bad is one: an out-of-range
; member index, field id or value is a PROGRAMMING ERROR, and a count that
; wrapped to zero would read as "no failures". There is no party equivalent of
; wtext_refused because nothing about party state is queued.
pty_bad:        .res 1

; ================================ M2-D: the battle scene ================
; SIXTEEN BYTES. Assignment 020 §10 caps an unapproved allocation at the
; 13-byte unreserved surplus and requires anything beyond it be presented for
; architectural approval first. It was, and 16 was approved.
;
; **ALL SIXTEEN COME FROM THE RESERVATION, NOT THIRTEEN FROM THE SURPLUS AND
; THREE FROM THE RESERVATION.** The proposal put to the architect described it
; the second way and the arithmetic was wrong: §3 requires the unreserved
; surplus still be 13 bytes AT the maximum authorised allocation, so the
; surplus is not a pool to spend at all -- it is a floor. Every byte above
; the floor is a reservation draw.
;
;   free internal RAM         444 -> 428
;   of which the reservation  431 -> 415      <- the draw is 16
;   unreserved surplus         13 ->  13      <- UNTOUCHED, as §3 requires
;
; Cumulative draw against §3's 124-byte ceiling: 81 (M2-C) + 16 = 97.
; `resource_report.py` computes it from the linker map and asserts both
; halves, which is how the error was caught.
;
; RETURN STATE IS ZERO BYTES, AND THAT IS THE DESIGN RATHER THAN A SAVING.
; The battle scene writes no exploration variable, so `demo_map`,
; `player_mt_x`, `player_mt_y` and `player_dir` are still intact when it
; exits -- return copies them into the EXISTING `entry_*` arrival record and
; lets `load_scene` replay them. `camera_init` then DERIVES the camera from
; the player and `player_init` ARMS `trans_sup_*` at the arrival tile, so the
; camera and the transition suppression §5 asks about both come free from
; reusing the qualified arrival path. BATTLE_SCENE.md §3.
;
; ALL SIXTEEN ARE TEMPORARY SCENE STATE, which §10 requires be distinguished
; from persistent return state. None of it means anything outside a battle,
; and M2-E's overlay is where it belongs -- §10 forbids implementing that
; here, so for now it is ordinary BSS.
;
; NO ZERO PAGE. §10 forbids overlaying zero page and nothing here needs it.
bt_phase:       .res 1      ; BT_PHASE_*: enter, menu, submenu, target, anim, exit
bt_actor:       .res 1      ; the active party slot, 0..PTY_MAX-1
bt_cmd:         .res 1      ; command cursor, 0..BT_CMD_COUNT-1
bt_sub:         .res 1      ; submenu cursor
bt_target:      .res 1      ; target index, 0..3
bt_flags:       .res 1      ; BT_F_*: target side, all-target, exit, redraw
bt_timer:       .res 1      ; animation and message timer
bt_msg:         .res 1      ; which demonstration message is displayed
bt_sel:         .res 1      ; environment in bits 0-3, formation in bits 4-7
bt_adv:         .res 1      ; advance/return pixel offset of the acting character
bt_pose:        .res PTY_MAX ; per-member demonstration pose, so the four
                            ; characters animate INDEPENDENTLY -- §7 asks for
                            ; four distinguishable characters, and one shared
                            ; pose byte would move them in lockstep
bt_mark:        .res 1      ; which combatant shows a Resonance mark, + side
bt_ehit:        .res 1      ; the struck SET, one bit per enemy slot

.assert (bt_ehit + 1 - bt_phase) = 16, error, "the battle scene's allocation is no longer the 16 bytes assignment 020 §10 approved"

; ================= M2-F.1: the eight authorized permanent bytes =========
; RES and LCK, the two attributes BATTLE_SYSTEM_DESIGN.md §2 named and M2-C
; deliberately did not allocate. Assignment 022-C §8 approves exactly eight
; bytes and nothing else. They are BASE statistics exactly like
; pty_atk..pty_mag: the EFFECTIVE value is derived into the battle overlay at
; initialization and nothing derived is stored here.
;
; **THEY ARE AT THE END OF BSS, AND THAT IS NOT TIDINESS -- IT IS THE ONLY
; PLACE THAT MOVES NOTHING.** Declared beside the other party arrays, where
; they belong logically, they pushed the battle scene's sixteen bytes up by
; eight: measured, `bt_phase` $069E -> $06A6 and twenty-three more.
; `HostBaselineRamAddresses` caught all twenty-four, and §18 makes "any
; existing RAM address moves" a STOP condition -- so the logical grouping
; costs an escalation and the physical position at the end costs nothing.
; BSS grows 686 -> 694, which §5.2 authorizes; RELOCATION is what is
; forbidden.
;
; §8.1's rule is satisfied a fortiori: being past every 16-bit array, they
; cannot lie between a low and a high half. The assertions below pin that
; rather than trusting the order to survive an edit.
pty_res:        .res PTY_MAX
pty_lck:        .res PTY_MAX

.assert pty_lck = pty_res + PTY_MAX, error, "pty_lck must follow pty_res"
.assert pty_res > pty_mpmax_hi, error, "pty_res/pty_lck must lie PAST every 16-bit party array, never between a low and a high half (022-C §8.1)"
.assert pty_res > bt_ehit, error, "pty_res/pty_lck must be the LAST BSS allocation: anything declared before an existing symbol relocates it, which §18 makes a stop condition"
.assert pty_res >= ::BOV_END_ADDR, error, "pty_res/pty_lck must lie outside the scene overlay"


; Everything from here to $07FF is UNALLOCATED and stays that way. See
; PRODUCTION_MEMORY_MAP.md for how combat, inventory, dialogue, NPC and save
; state are expected to fit without disturbing the above.
