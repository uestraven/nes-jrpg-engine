# Production memory map

The internal-RAM allocation for the production engine ROM
(`build/jrpg-engine-demo.nes`). The accepted diagnostic ROM's allocation is
separate and unchanged: `docs/architecture/MEMORY_MAP.md`.

Authority: `src/world/ram_world.s` is the single place the production engine
reserves internal RAM. Enforced by `tests/test_host_world.py`
(`HostWorldMemoryAllocation`), which reads the linker map rather than the
source, so it checks what was actually laid out.

---

## 1. Why this is not the diagnostic layout

Assignment 005 §6 forbids the production runtime reserving RAM because the M0
diagnostic needed it, and §7 forbids assuming the diagnostic layout is
appropriate. Both matter here: roughly 40 bytes of the diagnostic's zero page
are test counters, screen cursors, bank-sweep state and save-record scratch
that mean nothing to a map renderer, and the renderer needs pointers and row
buffers the diagnostic never had.

What *is* deliberately identical is the top-level split, because the hardware
forces it: the OAM DMA source must be page aligned (`$4014` takes a page
number), and the vertical-blank update queue is reused unchanged.

| Region | Range | Size |
|---|---|---|
| Zero page | `$0000-$00FF` | 256 B |
| CPU stack | `$0100-$01FF` | 256 B |
| OAM shadow | `$0200-$02FF` | 256 B |
| PPU update queue | `$0300-$03FF` | 256 B |
| Working memory | `$0400-$07FF` | 1024 B |

**Nothing is allocated in `$0800-$1FFF`.** Those are mirrors of `$0000-$07FF`;
using them aliases four addresses onto one byte. Invariant 2 of `CLAUDE.md`,
and there is a test.

---

## 2. Zero page

### 2a. State the shared hardware services require

These names and sizes are fixed by `src/runtime/frame.s`,
`src/hardware/ppu/ppu.s`, `apu.s`, `input.s` and `mapper/mmc3.s`, which this
ROM links **unchanged**. Renaming anything here would mean forking a mature
routine for no reason.

| Symbol | Bytes | Purpose |
|---|---|---|
| `frame_count` | 2 | 16-bit frame counter, incremented by the NMI |
| `nmi_count` | 1 | wraps every 256 NMIs; the main thread spins on changes |
| `nmi_ready` | 1 | main → NMI: this frame's updates are prepared |
| `missed_count` | 2 | saturating count of missed frame deadlines |
| `idle_lo`, `idle_hi` | 2 | live idle-loop counter |
| `spare_lo`, `spare_hi` | 2 | idle count latched at the previous frame boundary |
| `ppu_ctrl`, `ppu_mask` | 2 | shadows of `$2000`, `$2001` |
| `scroll_x`, `scroll_y` | 2 | scroll shadow, restored by the NMI |
| `ppubuf_len` | 1 | bytes used in the update queue |
| `oam_dirty` | 1 | non-zero: perform OAM DMA this frame |
| `band_on` | 1 | vertical-blank timing band — see below |
| `pad1`, `pad1_prev`, `pad1_new` | 3 | controller port 1 |
| `pad2`, `pad2_prev`, `pad2_new` | 3 | controller port 2 |
| `mmc3_select`, `mmc3_mirror`, `mmc3_ram_prot` | 3 | MMC3 register shadows |
| `mmc3_banks` | 8 | shadow of R0–R7 |
| `ptr` | 2 | main-thread pointer |
| `tmp0`–`tmp7` | 8 | main-thread scratch |
| `cnt0`, `cnt1` | 2 | main-thread counters that survive a `jsr` |
| `nmi_tmp0`–`nmi_tmp3` | 4 | NMI-private scratch |
| | **50** | |

`band_on` is kept on purpose. It tints the screen for exactly as long as the
NMI handler runs, which makes a vertical-blank overrun directly visible, and it
is the one timing instrument that behaves identically on real hardware and in
an emulator. One byte.

The APU driver's five bytes (`audio_channel`, `audio_playing`, `audio_timer`,
`audio_step`, `enabled_mask`) are **absolute, in working memory, not zero
page** — `src/engine.inc` declares them absolute and `apu.s` is assembled
against that, so putting them in zero page would be an address-size mismatch
and `apu.s` would read the wrong addresses. Matching the shared service is the
point of reusing it.

### 2b. World engine state — allocated

Every byte here is read or written by code in this ROM.

| Symbol | Bytes | Purpose |
|---|---|---|
| `map_id` | 1 | active map identifier |
| `map_width`, `map_height` | 2 | metatiles |
| `map_palette` | 1 | palette identifier |
| `map_rows_ptr` | 2 | → row pointer table, in window B |
| `view_mt_x`, `view_mt_y` | 2 | viewport origin in metatiles, always even |
| `row_ptr` | 2 | → the map row being decoded |
| `mt_index` | 1 | metatile being expanded |
| `rend_row`, `rend_col` | 2 | renderer counters |
| `vram_hi`, `vram_lo` | 2 | nametable address being written |
| `demo_map`, `demo_region`, `demo_redraw` | 3 | demonstration selector |
| `demo_errors` | 2 | saturating count of rejected operations |
| | **20** | |

The 16-byte map header is **copied** into zero page at load time rather than
re-read through a pointer. It is read on every row decode, so the copy pays for
itself immediately; the map *data* is never copied anywhere.

### 2c. The player entity — allocated in M1-B

Every byte below is read and written by code in this ROM. The full rationale
for the position model is `PLAYER_ENTITY.md` §2-3.

| Symbol | Bytes | Purpose |
|---|---|---|
| `player_mt_x`, `player_mt_y` | 2 | **logical** position: metatile coordinates in the map |
| `player_off_x`, `player_off_y` | 2 | pixels travelled into the step in progress |
| `player_dir` | 1 | facing, 0-3 |
| `player_step` | 1 | frames left in the step; 0 = idle |
| `player_move_dir` | 1 | direction of the step in progress |
| `player_pose` | 1 | animation pose, 0-2 |
| `player_walk` | 1 | frames until the walk cycle advances |
| `player_buffer` | 1 | direction buffered during a step; `$FF` none |
| `player_blocked` | 2 | saturating count of refused steps |
| `ms_count` | 1 | OAM write cursor for metasprite composition |
| | **14** | |

**This replaced M1-A's 10-byte provisional reservation**, which named
`player_x`, `player_y` (a 16-bit sub-pixel position), `player_dir` and
`player_anim`. Three of those four guesses were wrong, which is a useful
illustration of why the project reserves provisionally and in small amounts:

* a 16-bit pixel position was the obvious model and was rejected once it was
  implemented, because it needs a divide by 16 on every collision query — see
  `PLAYER_ENTITY.md` §3;
* `player_anim` turned out to be two bytes, a pose and a timer;
* nothing anticipated the step state machine (`player_step`, `player_move_dir`)
  or the input buffer, which are four bytes between them.

The reservation was 10 bytes and the reality is 14. Had it been 40, the
mis-estimate would have been invisible and the layout would have been built
around a position model that was never used.

### 2d. Camera and streaming (M1-C) — allocated

**This replaces the 4-byte provisional `camera_x`/`camera_y` reservation.** The
camera alone came in at 16 bytes, four times the reservation, for reasons §2c's
player entity will recognise: the guess named the thing and not its bookkeeping.

| Symbol | Bytes | Purpose |
|---|---|---|
| `cam_x`, `cam_y` | 4 | WORLD pixel position of the screen's top-left corner, 16-bit |
| `cam_shown_x`, `cam_shown_y` | 4 | the camera the NMI last gave the PPU. Sprites are placed against this, not the live camera, so the OAM shadow and the scroll registers describe the same frame |
| `cam_max_x`, `cam_max_y` | 4 | clamp limits, recomputed per scene from the map size |
| `cam_tcol`, `cam_trow` | 4 | the camera's tile position, as a dedicated copy |
| | **16** | |

`cam_tcol`/`cam_trow` are 4 bytes that look redundant — they are derivable from
`cam_x`/`cam_y` by a shift — and they exist because of a defect. The crossing
detector originally kept them in `tmp6`/`tmp7`, which `stream_attr_quadrants`
clobbers, so every column crossing also appeared to be a row crossing and the
streamer wrote a spurious tile row. Scratch is caller-owned (`CLAUDE.md` §3);
state that must survive a call is not scratch.

| Symbol | Bytes | Purpose |
|---|---|---|
| `str_col`, `str_row` | 4 | the camera tile position as of the last satisfied crossing. **Compared, not counted**, which is what makes streaming idempotent — a frame that does no work leaves the cursor behind and the next frame catches up |
| `str_attr_phase` | 1 | guards the phase-1 attribute fix-up so it happens once per 16-pixel cycle, not once per pixel |
| `str_tmp0`-`str_tmp3` | 4 | streaming's own scratch. Separate from `tmp0`-`tmp7` because `queue_write_bytes` owns several of those as parameters |
| `str_i`, `str_vcol`, `str_sel`, `str_dir`, `str_sel_pal`, `str_row_phys`, `str_keep`, `str_winbase` | 8 | attribute-update working state |
| `str_mtrow`, `str_mtidx`, `str_mtpal` | 4 | a one-metatile-row decode cache. The map format is row-indexed, so streaming a *column* would otherwise cost one row-table lookup per tile row |
| | **21** | |

### 2d-bis. Streaming instrumentation

Not debug aids — Assignment 007 §12 requires queue exhaustion be deterministic
**and** instrumented, and §17's stability run asserts on these.

| Symbol | Bytes | Purpose |
|---|---|---|
| `str_overflow` | 2 | VRAM updates the budget gate refused. **Non-zero is a defect**: a dropped tile leaves stale content no later crossing repairs |
| `str_cols`, `str_rows` | 4 | tile columns and rows streamed |
| `str_attrs`, `str_skipped` | 4 | attribute bytes queued, and skipped as already correct |
| `str_qpeak` | 1 | queue high-water mark, recorded by the **main thread** |
| | **11** | |

`str_qpeak` exists because `ppubuf_len` cannot be sampled usefully from outside:
a frame boundary is exactly where the NMI has just flushed the queue, so it
always reads zero. The budget in `PRODUCTION_FRAME_TIMING.md` §4 is enforced
against a figure the main thread records before the flush.

### 2e. Zero page total — measured, final

**These are the M1-C closure figures (revision `1b94a9e`), read from the
linker map.** Earlier editions of this section recorded 133 bytes; that was
measured before the 007-C seam correction and three later corrections added
storage, and it was never updated. Assignment 008 §3 asked for the
reconciliation, so the superseded intermediate figures are shown beside the
final ones rather than silently replaced.

| | Bytes | |
|---|---|---|
| Shared services | 50 | unchanged since M1-A |
| World engine, allocated | 22 | `map_init_mt_x/y` included |
| Player entity and metasprite cursor | 14 | M1-B |
| Camera | 16 | M1-C |
| Streaming state | 32 | M1-C, incl. the 007-C/F attribute-ownership flags |
| Streaming instrumentation | 9 | M1-C |
| **Used** | **143** | `ZEROPAGE` is `$0000-$008E` |
| **Free** | **113** | of 256 |

#### Reconciliation against the accepted 007-C baseline

| | 007-C accepted (`9448263`) | Final (`1b94a9e`) | Δ |
|---|--:|--:|--:|
| Zero page | `$0000-$0089`, **138** | `$0000-$008E`, **143** | **+5** |
| Working memory | `$0400-$05A4`, **421** | `$0400-$05B4`, **437** | **+16** |
| | | | **+21 bytes** |

The five zero-page bytes are `str_usepart`, `str_switched`, `str_ownnow`,
`str_staged` and `str_stagedali` — the attribute-ownership flags. The sixteen
working-memory bytes are `attr_stage_part`. A symbol diff of the two linker
maps shows exactly those six additions and no removals.

**The "+22 bytes" and "+24/25/26 bytes" figures in the 007-D..F reports were
wrong.** The correct figure is **+21**, and it is the one to quote.

### 2f. Superseded intermediate measurements

Recorded so that an intermediate number found in an older report is
recognisable as superseded rather than contradictory.

| Figure | Where it came from | Status |
|---|---|---|
| zero page 133 | this section, mid-M1-C; it was already out of date when 007-C was accepted at **138** | **superseded; the accepted build is 143** |
| RAM increase +22, +24, +25, +26 | my own arithmetic in 007-D..F, never reconciled against the map | **superseded; the measured figure is +21** |
| queue peak 59, 74, 79 | successive M1-C revisions | **superseded; the accepted peak is 69** over 36,230 frames, 48 over a short route |
| vblank utilisation 70.7%, 82.4%, 85.9% | successive revisions, and one attributed to the wrong occupancy | **superseded; the accepted figure is 64.0%** |
| residual seam 7 px / 8 px | 007-B..E schedules | **superseded; the accepted bound is 4 px** |

---

### 2g. The entity table — M1-D.0 qualification

**Not an approved allocation.** Assignment 008 §15 gates it;
`ENTITY_SYSTEM.md` and `M1D0_REPORT.md` carry the proposal and the
measurements. The figures are here because the memory map is the single
authority on what the production ROM reserves, and a qualification subject that
reserved RAM invisibly would break that.

Measured from the linker map of the build that carries it:

| | before M1-D.0 (`1b94a9e`) | with the entity table | Δ |
|---|--:|--:|--:|
| Zero page | 143 | **152** | +9 |
| Working memory | 437 | **569** | +132 |
| OAM shadow | 256 | 256 | — |
| PPU update queue | 256 | 256 | — |
| Stack page (hardware) | 256 | 256 | — |
| **Total committed** | 1,348 | **1,489** of 2,048 | +141 |
| **Unallocated** | 700 | **559** | −141 |

The +9 of zero page is four bytes of signed 16-bit metasprite position
(`ms_px`, `ms_px_hi`, `ms_py`, `ms_py_hi`) and five scalars (`ent_count`,
`ent_visible`, `ent_drawn`, `ent_refused`, `ent_state`).

The +132 is the eleven per-entity arrays at `ENT_MAX = 12`. **It scales
linearly and visibly with capacity**, which is the point of a fixed-capacity
table:

| `ENT_MAX` | arrays | committed total | unallocated |
|--:|--:|--:|--:|
| 4 | 44 | 1,401 | 647 |
| **8** (the provisional production direction) | **88** | **1,445** | **603** |
| **12** (benchmarked, measured) | **132** | **1,489** | **559** |
| 16 | 176 | 1,533 | 515 |
| 24 | 264 | 1,621 | 427 |

### Through M1-D.0 and M1-D.1

The table above is the state at the entity table's introduction. Measured from
each later build's own linker map:

| | with the entity table | after 008-C.2 | **after M1-D.1** | Δ overall |
|---|--:|--:|--:|--:|
| Zero page | 152 | **158** | **161** | +9 |
| Working memory | 569 | **581** | **598** | +29 |
| **Total committed** | 1,489 | **1,507** | **1,527** of 2,048 | +38 |
| **Unallocated** | 559 | **541** | **521** | −38 |

**008-C.2, +12 bytes:** `ent_beh`, one per entity — the cached behaviour
classification that removed `def_byte_beh`. `ENTITY_SYSTEM.md` §2b-i.

**M1-D.1, +20 bytes:** the map-transition system.

| | bytes | |
|---|--:|---|
| zero page | 3 | `map_trans_ptr` (2), `map_trans_count` |
| destination entry | 4 | `entry_valid`, `entry_mt_x`, `entry_mt_y`, `entry_dir` |
| trigger re-arm | 3 | `trans_sup_valid`, `trans_sup_x`, `trans_sup_y` |
| lifecycle | 3 | `trans_pending`, `trans_was_walk`, `player_arrived` |
| **the approved fade** | **6** | `fade_buf` (4), `fade_level`, `fade_refused` |

**`fade_buf` is four bytes, not sixteen, and that was forced by the
reservation.** A sixteen-byte staging buffer put the total at 1,539 — 509
unallocated — which breaks the M1-D.0 promise that at least a quarter of
internal RAM stays free, enforced by
`test_internal_ram_still_has_documented_headroom`. Staging one palette at a
time instead costs four queue commands per fade frame rather than one, 44
bytes of the 84-byte VRAM budget rather than 21, and twelve bytes less RAM.
That is the right trade while the VRAM budget is idle during a fade and the
RAM reservation is not.

**`trans_style` is gone, and that is the final state.** It was the
presentation selector — one byte holding which of three candidates the
START + B gesture had chosen. The owner selected **Candidate B2**, the
twelve-frame palette fade; assignment 009's final approval §3 removed the
comparison machinery from the runtime rather than leaving a configurable
effects framework behind, so the byte returned to the unallocated pool.
**M1-D.1's total is 19 bytes, not 20**, and the final linked figure is
**1,526 committed, 522 unallocated (25.5%)**.

**The reservation holds by 10 bytes.** 522 against the 512 the
quarter-of-RAM promise requires. That is the tightest this project has been
and it is a real constraint on M1-D.2, not a comfortable margin: three more
bytes of per-entity state across twelve slots would breach it.

**Two free-space figures are in circulation and both are right.** 559 is this
build, measured, with twelve slots. **604** is the proposed eight-slot
production table — the 603 above plus one byte for `ent_state`, the benchmark
population selector, which production drops. The difference from 559 is exactly
45 bytes: 44 of arrays and 1 of `ent_state`. `M1D0_REPORT.md` §11f has the
reconciliation; cite 559 for the qualification build and 604 for the production
proposal, labelling the latter computed because no eight-slot build has been
linked.

**RAM is not the binding constraint on entity capacity; CPU time is.** Even at
24 slots, 427 bytes of internal RAM remain — more than M1-C's entire working
set. The capacity recommendation in `M1D0_REPORT.md` §8 is set by the frame
budget, and the table above exists so that nobody reads a low recommendation as
a memory problem.

**The arrays are in working memory, not zero page, on purpose.** They are read
with `lda arr,x` — absolute indexed, 4 cycles, the same as zero-page indexed.
It is the one addressing mode where zero page buys nothing, and zero page is the
scarcer resource (104 bytes free against 455).

**The ROM definitions cost no RAM at all.** Six bytes per defined NPC live in
`WORLDRO` and are read through a computed pointer when needed.
`HostWorldMemoryAllocation.test_the_entity_definitions_live_in_rom_not_ram`
enforces the separation.

---

## 3. Working memory, `$0400-$07FF`

| Symbol | Bytes | Purpose |
|---|---|---|
| `row_buf_top` | 32 | decoded nametable bytes, upper tile row |
| `row_buf_bot` | 32 | decoded nametable bytes, lower tile row |
| `attr_buf` | 64 | one full nametable's attribute table, scene load |
| `scene_tmp` | 16 | scene-load scratch |
| `attr_shadow` | 128 | **M1-C.** The attribute tables of both physical nametables, 64 bytes each |
| `attr_mirror` | 128 | **M1-C.** What VRAM is known to hold |
| `attr_stage` | 16 | **M1-C.** The ALIASED member's palette per quadrant row |
| `attr_stage_part` | 16 | **M1-C.** The visible PARTNER's, same indexing — both are needed because the contested quadrant's owner changes within an 8-pixel step |
| APU driver state | 5 | absolute, see §2a |
| **Used** | **437** | 421 at 007-C, 149 at M1-B |
| **Free** | **587** | of 1,024 |

### 3a. M2-E: the scene-exclusive overlay, `$04A2-$05C1`

**288 bytes carry two names, and not one byte of new storage.** Headquarters
decisions D1 and D4, assignment 021-B §4.2.

| | |
|---|---|
| range | **`$04A2-$05C1`**, exclusive end `$05C2`, capacity `$0120` = 288 |
| physical members | `attr_shadow` 128, `attr_mirror` 128, `attr_stage` 16, `attr_stage_part` 16 — contiguous, exactly filling it |
| battle-side names | `bov_base` = `$04A2`, `bov_last` = `$05C1`; capacity `BOV_SIZE` in `world.inc` |
| mechanism | **`=` aliases in `ram_world.s`.** No `.res`, no new segment, no new `MEMORY` region |
| physical RAM added | **zero.** ZEROPAGE 166, BSS 686, committed 1,620, unallocated 428 — all unchanged |

**Exploration owns these bytes outside a battle and the battle owns them
inside one, and the disjointness is STRUCTURAL rather than conventional.**
`battle_enter` does not return until the battle is over, so `stream_update`,
`stream_column`, `stream_row` and `attr_track_owner` are not *called* while the
battle owns them — not suspended by a flag, not called. A guard can be
forgotten; a loop that never calls a routine cannot be.

**Why aliases and not a second reservation.** Invariant 1 says `ram_world.s` is
the only place storage is *reserved*, and nothing here reserves anything. The
precedent is `chr_readback = scene_tmp`, in this file since M1-B. The
alternative — a second `MEMORY` region at the same address — was **rejected**:
two regions covering one range are invisible to ld65's overlap checking by
construction, so the one tool that would catch a 289th byte stops working.
Thirteen link-time assertions take its place, pinning the base, the exclusive
end and the capacity as **literals**, proving the four members contiguous, and
containing every alias.

**The reconstruction contract is 256 + 32, not 288.** Claiming all 288 are
rewritten would be false:

| field | bytes | disposition |
|---|--:|---|
| `attr_shadow` | 128 | **reconstructed completely** by `stream_prepare_scene` |
| `attr_mirror` | 128 | **reconstructed completely** by its `copy_mirror` pass |
| `attr_stage` | 16 | **explicitly invalidated** — `str_staged` cleared; `stream_column` fills all 16 before setting it again |
| `attr_stage_part` | 16 | same |

Measured per byte over three rounds on the overlay fixture: 128 of 128 and 128
of 128 written *inside* `load_scene`, `str_staged` clear afterwards, and **zero
reads of a staging byte not written since that load**.

**`attr_buf`, `scene_tmp` and `str_sel` are NOT in the overlay and are NOT
reclaimed.** Decision D3 retains them and defers reclamation. For the record,
and so nobody rediscovers it as a defect: `attr_buf`'s 64 bytes are reachable
only from `world_render_row` and `world_render_view`, **neither of which has a
caller**; only 1 of `scene_tmp`'s 16 bytes is used in production; and
`str_sel` ($0087) has no reader or writer at all, which is why ld65 omits it
from the map entirely.

**The entity arrays and the 16 battle-state bytes stay outside** (D5, D6). The
entity table is read *and written* on the post-battle continuation frame — 23
accesses measured — so it is not free when the battle releases; and `bt_sel`'s
lifetime crosses scene boundaries by design.

### 3b. M2-F.1: the combatant model, inside that overlay

**235 of the overlay's 288 bytes, and again not one byte of new storage.**
Assignment 022-C §9, as corrected by its interim implementation review.
`BATTLE_SCENE.md` §9 is the living description and
`M2F_SPECIFICATION_ADDENDUM.md` §6 the approved ledger.

| | |
|---|---|
| range | **`$04A2-$058F`**, 238 bytes, 50 spare of the overlay's 288 |
| battle-side names | `cbv_base` = `$04A2`, `cbv_last` = `$058F`; `CBV_SIZE` and `CBV_SPARE` in `world.inc` |
| mechanism | **`=` aliases onto `bov_base`**, which is itself an alias. No `.res` |
| symbols | 64, all address-valued aliases, all in the world Lua profile |
| physical RAM added | **zero.** ZEROPAGE 166, BSS 694, committed 1,628, unallocated 420 — unchanged from M2-C's RES/LCK draw |

**EVERY FIELD CARRIES AN EXPLICIT OFFSET FROM `cbv_base`, NOT A CHAIN.** A
chain of `cb_flags = cb_id + CB_MAX` expressions is shorter and silently
absorbs a mistake: insert one field and every later address shifts together,
so the containment assertions still pass. An explicit offset per field makes
the ledger and the code the same statement.

**AND THE LEDGER IS PINNED TWICE, BECAUSE ld65 CANNOT HELP HERE.** There is no
`.res`, so there is no segment to size and no overlap to detect — the same
reason 021-B rejected a second `MEMORY` region for the overlay. About thirty
link-time assertions in `ram_world.s` pin the base, the last byte, the
capacity, the 160-byte per-combatant block and every field's adjacency to its
predecessor; `HostCombatOverlayLedger` re-derives the whole ledger from the
linker map and asserts that no two fields share a byte and that the 238 bytes
are covered with **no gap**. A gap is a byte no initializer establishes that a
containment check still calls inside the model.

**The 16-bit pair is adjacent, low first.** `cb_hp_hi` is exactly `CB_MAX`
above `cb_hp_lo`, for the reason `pty_hp_hi` is above `pty_hp_lo`: an accessor
reaches the high byte at `base + CB_MAX`, and separating the pair leaves every
value looking plausible.

**The spare bytes are the approved remainder, not a pool.** No field may be
added without a new ledger, and the spare tail is asserted at exactly
`BOV_SIZE - CBV_SIZE`.

**024-E-R2 IS THAT NEW LEDGER AND IT DREW THREE OF THE FIFTY-THREE**, leaving
50. `anm_epos` (2 bytes at `cbv_base + 235`) is the enemy animation's paint
walker and `anm_eleft` (1 byte at `+ 237`) the cells of the current enemy
still to paint; zero means no pass is in progress. **The position is state
because the paint cannot always finish in one frame**: measured against the
84-byte production budget, repainting a WARDEN costs 92 queue bytes and a
COLOSSUS 134, so the painter resumes across a frame boundary — and
recomputing the walker from a cell index instead would need a 16-bit multiply
and three 16-bit adds in bank 4, which is the scarcer resource. Both are
single-enemy formations, so a partially painted frame cannot disturb a
neighbour. `M2F4R2_CORRECTION.md` §7 is the ledger; **zero new permanent RAM**.

### Why there are two attribute shadows and not one

`attr_shadow` is what the attributes **should** be; `attr_mirror` is what VRAM
**is** known to hold. The second one is what makes skip-if-unchanged correct.

A single buffer cannot do both jobs. An update computes the new byte *into* the
shadow and then asks whether it needs to be sent — but by then the shadow has
already been modified, so comparing against it always answers "unchanged" and
every write is suppressed. That is not a hypothetical: it happened, and the
symptom was a streamer reporting hundreds of redundant attribute writes while
the display went stale. The measured split today is 388 queued against 460
skipped, so more than half of all attribute traffic is genuinely avoided —
which only means anything because the comparison is against VRAM's contents.

`attr_mirror` is also why a dropped write would be permanent rather than
self-healing: the mirror records the attempt. The budget gate counts refusals in
`str_overflow` for exactly this reason, and no refusal has been observed during
ordinary exploration.

### Why `attr_stage` is 16 bytes and not 8

A streamed column spans 30 tile rows, which is 8 attribute **bytes** but 16
attribute **quadrant rows** — each byte holds two vertically-stacked quadrants.
An 8-byte staging buffer stepped by 4 touches only one vertical half of each
byte, which left the other half holding the previous world column's palette.
`METATILE_FORMAT.md` says an attribute byte is four independent 2-bit fields;
the staging buffer has to be indexed by field, not by byte.

### Why the row buffers are the whole story

**The renderer's working set is one metatile row, not one map.** The 32×30
overworld is 960 bytes of map data in PRG ROM; rendering any region of it costs
64 bytes of RAM and copies no part of the map anywhere.

That is what makes Assignment 005 §9's requirement — "do not require an entire
large map to be decompressed into the 2 KiB internal RAM" — structurally true
rather than true by luck. A map ten times larger would still cost 64 bytes.

### The entity arrays are in this region too

Eleven arrays of `ENT_MAX` bytes — 132 at the benchmarked twelve — sit after
`attr_stage_part`. They are deliberately NOT itemised in the table above,
because they are an **M1-D.0 qualification subject rather than an approved
allocation**: §2g carries their sizes, their scaling with capacity and the
review gate they are waiting on. When a capacity is approved they move into the
table above and §2g becomes history.

`chr_readback` is an **alias** onto `scene_tmp`, not a reservation.
`src/hardware/ppu/ppu.s` contains `ppu_read_vram_tile`, which only the CHR bank
diagnostic calls, but `ld65` does not strip unreferenced code so the symbol must
resolve. Aliasing it onto scratch the engine already owns satisfies the linker
without reserving a byte for the diagnostic's sake. It is safe because the
production engine never calls that routine, so the two uses can never be live
at once.

---

## 4. The 8 KiB persistent RAM, `$6000-$7FFF`

**The production engine allocates nothing here, and this is deliberate.**

Assignment 005 §7 warns against treating the battery-backed PRG NVRAM as
unrestricted working memory without an explicit ownership contract. The
contract for now is the simplest possible one:

* **It is not working memory.** It is a player's save, it survives power-off,
  and the engine does not use it as a scratch area because a crash mid-write
  would corrupt something the player cannot recover.
* **Boot leaves it write-protected** (`$A001 = $C0`). Only a save path lifts
  that, and each restores it. Invariant 8 of `CLAUDE.md`, verified under Mesen
  across twelve processes during M0.
* **The production save format is later-milestone work.** The M0 record format
  is preliminary and is not carried forward by assumption.

When a save system does arrive it gets an explicit map of this region with
named owners, in this document, before it gets code.

---

## 4a. M2-C: persistent party state, and the first draw on the reservation

**81 bytes, `$0400-$07FF`, non-overlaid.** Assignment 019 §3 authorised up to
124 and M2-C allocates 81. The full layout, the field table and the lifecycle
are in `PARTY_STATE.md`; what belongs here is the ledger and what it means.

| | bytes | |
|---|--:|---|
| one-byte fields × 4 slots | **40** | id, level, four base statistics, three equipment ids, status |
| 16-bit fields × 4 slots | **40** | XP, HP, HP max, MP, MP max — each a low array immediately followed by its high array |
| the refusal counter | **1** | `pty_bad`, saturating |
| **zero page** | **0** | deliberately: the accessor builds a pointer from a table, so an absolute base costs the same |

### THE 512-BYTE RESERVATION IS NOW BEING SPENT, AND THAT IS A CHANGE IN KIND

Every allocation up to and including M2-B came out of the **surplus above**
the reservation: M2-A took 4 of the 35-byte surplus, M2-B took 18 of the
remaining 31, and the reservation itself stayed whole at 512. M2-C is the
first **authorised draw on the reservation**.

| | before M2-C | after |
|---|--:|--:|
| free internal RAM | 525 | **444** |
| of which, the protected reservation | 512 | **431** |
| **unreserved surplus** | 13 | **13 — untouched** |
| drawn, against §3's ceiling of 124 | 0 | **81** |

**So "at least 512 bytes stay unallocated" is no longer the invariant**, and
pretending otherwise would have reported an authorised allocation as a
violation — which is how a reader learns to ignore a check.
`tools/resource_report.py` and
`test_internal_ram_still_has_documented_headroom` now assert **two** things,
both stricter than the old one:

* the draw must stay inside its authorisation (≤ 124);
* **the unreserved surplus must not be touched at all** (≥ 13).

**43 of the 124 authorised bytes are deliberately NOT taken.** §3 forbids
allocating speculative inventory buffers, quest flags or battle working
memory merely because the ceiling permits it, so none of those exists. The
estimate in §5 below that put party state at 32–64 bytes in M3 is superseded:
it is 81 bytes, in M2-C, in internal RAM, and **not** mirrored to NVRAM —
there is no save system.

---

## 4b. The two damage masks, and why they are in different places

025-G item 4. The battle scene carries two one-bit-per-enemy masks and they
do **not** share a storage class:

| byte | address | storage | reclaimed by exploration |
|---|---|---|---|
| `bt_ehit` — the **struck** set | `$06AD` | `.res 1`, permanent BSS, inside M2-D's 16-byte battle-scene allocation | **never** |
| `q_which` — the **hidden** set | `$0589` | `=` alias over the M2-E overlay, `cbv_base + 231` | at the next `load_scene` |

**Neither costs a byte that was not already allocated.** `bt_ehit` has been in
that 16-byte block since M2-D, where it was written in three places and read
nowhere; `q_which` was an M2-F.1 overlay declaration that nothing used. 025-F
gave both a reader and allocated nothing.

The asymmetry is deliberate: `bt_ehit` is written by **bank 5** (the
resolver, which is the only code that knows which entries landed) and read by
**bank 4** (the painter), while `q_which` is bank 4's own bookkeeping with no
meaning outside a battle. Moving `bt_ehit` into the overlay would buy one
byte of BSS and cost a ledger change for nothing.

The full ownership table, including what clears each mask and when, is
`BATTLE_SCENE.md` §10.8.

## 5. How later systems fit

Assignment 005 §7 asks how combat, inventory, dialogue, NPC and save state
could coexist. The honest answer is that **113 bytes of zero page and 587 bytes
of working memory are free** after M1-C closure, and the following is a sketch of where
things would go — **not an allocation, and nothing below is reserved**.

| System | Likely home | Rough size | Note |
|---|---|---|---|
| Player entity (M1-B) | zero page, **allocated** | 14 B | §2c — the one row of this table that is now a measurement rather than an estimate, and it came in 4 bytes over the 10 that were reserved |
| Camera (M1-C) | zero page, **allocated** | 16 B | §2d — reserved as 4, came in at 16 |
| Streaming state and instrumentation (M1-C) | zero page, **allocated** | 32 B | §2d, §2d-bis — not estimated at all beforehand |
| Attribute shadows (M1-C) | working memory, **allocated** | 272 B | §3 — estimated at 128; the mirror and the staging buffer were both missed |
| A second entity | zero page or working memory | 11 B each | the player's eleven bytes become a record; see `PLAYER_ENTITY.md` §6 |
| Column/row streaming buffers (M1-C) | working memory, **allocated** | 0 B | the existing 64 bytes of row buffers served, as this row hoped they might — the one M1-C estimate that came in under |
| NPC table (M1-D) | working memory | 8–16 B per NPC | position, direction, animation phase; a small fixed cap, not a dynamic list |
| Dialogue (M2) | working memory | 64–256 B | one window's worth of decoded text; the script stays in ROM and is read through a window, as maps are |
| ~~Party state (M3)~~ | **ALLOCATED in M2-C: working memory, 81 B** | ~~32–64 B~~ | **§4a.** The estimate was low and the milestone was wrong. It is **not** mirrored to NVRAM: there is no save system, and the authoritative copy is internal RAM |
| Inventory (M3) | working memory, mirrored to NVRAM | 32–64 B | |
| Combat (M5) | working memory, transient | 128–256 B | a battle is a scene: it can reuse the row buffers, which are idle while a battle is on screen |
| Save staging (M3) | working memory | 32 B | one record, built in RAM then written under lifted protection |

**M1-C is now three measurements in this table rather than three estimates,
and the estimates were low by 2.6x in zero page and 2.1x in working memory.**
The pattern is consistent with §2c's: what gets estimated is the thing, and what
gets missed is its bookkeeping — a mirror to compare against, a staging buffer
indexed the way the hardware actually works, and the counters without which a
dropped update is invisible. Later rows in this table should be read in that
light.

Two structural points that make this plausible rather than wishful:

1. **Resources stay in ROM and are read through a mapped window.** That is
   already how maps and metatiles work, and it is why the renderer's RAM cost
   does not scale with content. Dialogue scripts, monster tables and item
   tables are the same shape of problem and get the same answer.
2. **Scenes are mutually exclusive.** The map renderer's buffers are not needed
   while a battle or a dialogue window is up. Reusing them is a decision for
   the milestone that needs it, taken with a measurement in hand — not a
   partition drawn now.

---

## 6. Comparison with the diagnostic ROM

| | Diagnostic | Production, M1-A | Production, now (M1-C) |
|---|---|---|---|
| Zero page used | ~115 B | 80 B | **143 B** |
| Working memory used | ~900 B | 149 B | **437 B** |
| Reserved for future features | none | 10 B, named | **none — all of it spent** |
| `$6000-$7FFF` | save-record tests | unallocated | unallocated |

At M1-A the production engine used less RAM than the diagnostic because it did
less: a fixed viewport, no player, no collision, no scrolling. **That headroom
was the budget M1-B and M1-C have now spent**, and the production ROM's zero
page is within 20 bytes of the diagnostic's.

The two never link together, so this is a comparison and not a sum. What it is
useful for is the trend: two milestones consumed 53 bytes of zero page and 272
of working memory, and the next milestone's estimates in §5 should be read
knowing that M1-B and M1-C both came in over.

`docs/architecture/PRODUCTION_FRAME_TIMING.md` §4 gives the matching figure for
CPU time: the accepted final M1-C build's **worst measured** vblank-critical
line costs **64.0%** of the vertical blank, and the 84-byte budget bound
**89.4%**. (The 85.9% that stood here described the superseded 007-C build.) Both include worst-case interrupt entry. The binding constraint is not
the vertical blank at all but the main thread's frame — §4.4a.
