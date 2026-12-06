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

### 2d. Provisional reservations

Named so the table is honest about the difference between memory that is used
and memory that is promised. **Nothing in this ROM reads or writes these.**

| Symbol | Bytes | For |
|---|---|---|
| `camera_x`, `camera_y` | 4 | M1-C: pixel scroll position |
| | **4** | |

### 2e. Zero page total

| | Bytes | |
|---|---|---|
| Shared services | 50 | unchanged since M1-A |
| World engine, allocated | 20 | unchanged |
| Player entity and metasprite cursor | 14 | **M1-B** |
| Provisional (M1-C camera) | 4 | |
| **Used** | **87** | 80 at M1-A |
| **Free** | **169** | |

Read from the linker map by `test_the_zero_page_does_not_overflow` and
`test_the_provisional_reservations_are_small`, so the figure is what was laid
out rather than what this table claims.

---

## 3. Working memory, `$0400-$07FF`

| Symbol | Bytes | Purpose |
|---|---|---|
| `row_buf_top` | 32 | decoded nametable bytes, upper tile row |
| `row_buf_bot` | 32 | decoded nametable bytes, lower tile row |
| `attr_buf` | 64 | one full nametable's attribute table |
| `scene_tmp` | 16 | scene-load scratch |
| APU driver state | 5 | absolute, see §2a |
| **Used** | **149** | |
| **Free** | **875** | |

### Why the row buffers are the whole story

**The renderer's working set is one metatile row, not one map.** The 32×30
overworld is 960 bytes of map data in PRG ROM; rendering any region of it costs
64 bytes of RAM and copies no part of the map anywhere.

That is what makes Assignment 005 §9's requirement — "do not require an entire
large map to be decompressed into the 2 KiB internal RAM" — structurally true
rather than true by luck. A map ten times larger would still cost 64 bytes.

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

## 5. How later systems fit

Assignment 005 §7 asks how combat, inventory, dialogue, NPC and save state
could coexist. The honest answer is that 169 bytes of zero page and 875 bytes
of working memory are free, and the following is a sketch of where things would
go — **not an allocation, and nothing below is reserved**.

| System | Likely home | Rough size | Note |
|---|---|---|---|
| Player entity (M1-B) | zero page, **allocated** | 14 B | §2c — the one row of this table that is now a measurement rather than an estimate, and it came in 4 bytes over the 10 that were reserved |
| Camera (M1-C) | zero page, reserved | 4 B | §2d |
| A second entity | zero page or working memory | 11 B each | the player's eleven bytes become a record; see `PLAYER_ENTITY.md` §6 |
| Column/row streaming buffers (M1-C) | working memory | 64–128 B | the same shape as the row buffers; incremental updates decode one column or row at a time |
| NPC table (M1-D) | working memory | 8–16 B per NPC | position, direction, animation phase; a small fixed cap, not a dynamic list |
| Dialogue (M2) | working memory | 64–256 B | one window's worth of decoded text; the script stays in ROM and is read through a window, as maps are |
| Party state (M3) | working memory, mirrored to NVRAM | 32–64 B | the authoritative copy is the save record |
| Inventory (M3) | working memory, mirrored to NVRAM | 32–64 B | |
| Combat (M5) | working memory, transient | 128–256 B | a battle is a scene: it can reuse the row buffers, which are idle while a battle is on screen |
| Save staging (M3) | working memory | 32 B | one record, built in RAM then written under lifted protection |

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

| | Diagnostic | Production |
|---|---|---|
| Zero page used | ~115 B | 80 B |
| Working memory used | ~900 B | 149 B |
| Reserved for future features | none | 10 B, named |
| `$6000-$7FFF` | save-record tests | unallocated |

The production engine uses less RAM than the diagnostic because it does less:
M1-A renders a fixed viewport and has no player, no collision and no scrolling.
That headroom is the budget M1-B and M1-C will spend, and
`docs/architecture/PRODUCTION_FRAME_TIMING.md` gives the matching figure for
CPU time.
