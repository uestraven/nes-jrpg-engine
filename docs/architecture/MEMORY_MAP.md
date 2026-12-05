# Memory map and allocation contract

`src/runtime/ram.s` is the single place in the project where internal RAM is
reserved; no other module declares storage. The figures below are read back from
the linker's own map file and are enforced by `tests/test_host_memory_map.py`
and `tools/validate_rom.py`, so this document cannot drift from the build.

## 1. CPU address space

| Range | Size | Purpose | Notes |
|---|---|---|---|
| `$0000-$00FF` | 256 | Zero page variables | `ZEROPAGE` segment |
| `$0100-$01FF` | 256 | CPU hardware stack | reserved; never used as storage |
| `$0200-$02FF` | 256 | OAM shadow buffer | `OAM` segment; the OAM DMA source page |
| `$0300-$03FF` | 256 | PPU update queue | `PPUQUEUE` segment |
| `$0400-$07FF` | 1024 | Diagnostic working memory | `BSS` segment |
| `$0800-$1FFF` | — | Internal RAM mirrors | **never used**; see §4 |
| `$2000-$3FFF` | — | PPU registers and mirrors | only `$2000-$2007` are accessed |
| `$4000-$4017` | — | APU, OAM DMA, controller ports | only documented registers |
| `$4018-$401F` | — | CPU test registers | **never accessed** |
| `$4020-$5FFF` | — | Cartridge expansion region | **no dependency**; never accessed |
| `$6000-$7FFF` | 8192 | Cartridge PRG NVRAM | `SRAMDATA` segment (addresses only, no data) |
| `$8000-$9FFF` | 8192 | PRG window A, switchable (MMC3 R6) | also the mapper register window |
| `$A000-$BFFF` | 8192 | PRG window B, switchable (MMC3 R7) | |
| `$C000-$DFFF` | 8192 | PRG bank 62, fixed | diagnostic application |
| `$E000-$FFFF` | 8192 | PRG bank 63, fixed | boot, runtime, handlers, vectors |

## 2. Measured internal RAM usage

Internal CPU RAM is 2048 bytes. As built:

| Region | Reserved | Used | Free |
|---|---|---|---|
| Zero page `$0000-$00FF` | 256 | **58** (`$00-$39`) | 198 |
| Stack `$0100-$01FF` | 256 | 256 reserved | — |
| OAM shadow `$0200-$02FF` | 256 | 256 | 0 |
| PPU queue `$0300-$03FF` | 256 | 256 | 0 |
| Working memory `$0400-$07FF` | 1024 | **180** (`$0400-$04B3`) | 844 |
| **Total** | **2048** | **1006** | **1042** |

Stack depth: the deepest call chain in the ROM is the NMI handler interrupting a
main-thread screen handler, which nests at most six `jsr` levels below the
interrupt frame. Worst-case stack use is therefore well under 32 bytes against
the 256 reserved. The stack page is never used for data, which
`tests/test_host_memory_map.py::test_stack_page_is_not_used_as_storage` enforces.

### Compiler runtime overhead: zero

The ROM is **pure ca65 assembly**. No C is compiled, so there is no cc65
software stack (`sp`), no `__ZP_START__` runtime block and no library
initialisation. The measured compiler-generated stack and runtime overhead is
therefore exactly **0 bytes**, and the manifest records it as such.

If a later milestone introduces C, it will need a documented software-stack
region carved out of working memory, plus the cc65 zero-page reservations. That
is a change to this contract and must be recorded here before it is made.

## 3. Zero-page allocation

Ordered as allocated. The grouping is by *owner*, which is what makes the
interrupt-safety argument in `docs/architecture/FRAME_TIMING.md` checkable.

| Address | Name | Bytes | Owner |
|---|---|---|---|
| `$00` | `frame_count` | 2 | NMI writes, main reads |
| `$02` | `nmi_count` | 1 | NMI writes, main reads (frame handshake) |
| `$03` | `nmi_ready` | 1 | main sets, NMI clears (frame handshake) |
| `$04` | `frame_missed` | 1 | NMI writes |
| `$05` | `missed_count` | 2 | NMI writes, main reads |
| `$07` | `idle_lo`, `idle_hi` | 2 | main increments, NMI latches |
| `$09` | `spare_lo`, `spare_hi` | 2 | NMI writes, main reads |
| `$0B` | `ppu_ctrl` | 1 | PPU shadow |
| `$0C` | `ppu_mask` | 1 | PPU shadow |
| `$0D` | `scroll_x`, `scroll_y` | 2 | PPU shadow |
| `$0F` | `ppubuf_len` | 1 | main writes, NMI clears |
| `$10` | `oam_dirty` | 1 | main sets, NMI clears |
| `$11` | `band_on` | 1 | vblank-overrun instrument flag |
| `$12` | `pad1`, `pad1_prev`, `pad1_new` | 3 | NMI writes, main reads |
| `$15` | `pad2`, `pad2_prev`, `pad2_new` | 3 | NMI writes, main reads |
| `$18` | `mmc3_select` | 1 | MMC3 shadow, main only |
| `$19` | `mmc3_mirror` | 1 | MMC3 shadow, main only |
| `$1A` | `mmc3_ram_prot` | 1 | MMC3 shadow, main only |
| `$1B` | `mmc3_banks` | 8 | MMC3 R0-R7 shadow, main only |
| `$23` | `ptr` | 2 | main scratch |
| `$25` | `tmp0`-`tmp7` | 8 | main scratch |
| `$2D` | `cnt0`, `cnt1` | 2 | main scratch |
| `$2F` | `nmi_tmp0`-`nmi_tmp3` | 4 | **NMI scratch only** |
| `$33` | `app_state`, `app_prev_state` | 2 | application state |
| `$35` | `menu_index` | 1 | application state |
| `$37` | `sub_page` | 1 | application state |
| `$38` | `rng` | 2 | stress-test LFSR |

The split between `tmp0-tmp7`/`ptr`/`cnt0`/`cnt1` (main thread) and
`nmi_tmp0-nmi_tmp3` (interrupt) is what makes the NMI handler safe to run at any
instruction boundary without masking interrupts anywhere.

## 4. Why the RAM mirrors are never used

`$0800-$1FFF` mirrors `$0000-$07FF` four times over. Treating a mirror as extra
storage would silently alias four addresses onto one byte — a bug that is
invisible until something overwrites something else. No segment is placed there,
and a test asserts it:
`test_host_memory_map.py::test_nothing_is_placed_in_the_internal_ram_mirrors`.

The same reasoning applies to the PPU register mirrors in `$2008-$3FFF`: the ROM
only ever names `$2000-$2007`.

## 5. PRG NVRAM layout (`$6000-$7FFF`)

| Offset | Address | Size | Purpose |
|---|---|---|---|
| `+$0000` | `$6000` | 32 | diagnostic save record, slot A |
| `+$0020` | `$6020` | 32 | diagnostic save record, slot B |
| `+$0040` | `$6040` | 8128 | `save_scratch`: scanned by the diagnostic, otherwise unused |

The region is declared as `bss` in the `SRAM` memory area, so the linker reserves
the addresses but emits no bytes into the ROM image. Nothing in the ROM can
therefore overwrite a player's save by accident.

**Reset never writes here.** `src/boot/reset.s` clears only `$0000-$07FF`, which
`tests/test_emulated.py::test_startup_never_writes_prg_nvram` checks by booting
with a pre-filled NVRAM image and asserting that not one write occurs.

### Save record format (preliminary, M0 only)

| Offset | Size | Field |
|---|---|---|
| `+$00` | 4 | magic `'N' 'J' 'D' '0'` |
| `+$04` | 1 | format version (1) |
| `+$05` | 2 | sequence number, little endian |
| `+$07` | 1 | payload length (16) |
| `+$08` | 16 | payload: `payload[i] = (seq_lo + i*17) EOR $A5` |
| `+$18` | 2 | checksum: 16-bit sum of bytes `+$00`-`+$17`, little endian |
| `+$1A` | 1 | validity marker `$5A`, written **last** |
| `+$1B` | 5 | reserved, written as `$00` |

Write ordering: the target slot's validity marker is cleared first, then the body
and checksum are written, then the marker is written. A power loss at any point
leaves the target slot detectably invalid while the other slot is untouched.

**Documented limitations.** This is a feasibility format, not the production save
system (which is M3 work):

* Single-fault tolerant only. A write that physically corrupts a byte it was not
  writing is not survivable.
* The checksum is a 16-bit sum. It catches the corruption the diagnostic injects
  and ordinary bit rot; it is not a cryptographic integrity check and will not
  catch a transposition of two bytes that sum the same.
* No wear levelling, no journal, no migration path between format versions.
* Battery retention across a genuine power cycle cannot be established in an
  emulator. The only evidence that counts is the physical procedure in
  `docs/hardware/PHYSICAL_VALIDATION.md`.

## 6. PPU address space

| Range | Contents |
|---|---|
| `$0000-$07FF` | CHR 2 KiB window, MMC3 R0 — font and UI tiles (units 0-1) |
| `$0800-$0FFF` | CHR 2 KiB window, MMC3 R1 — pattern tiles (units 2-3) |
| `$1000-$13FF` | CHR 1 KiB window, MMC3 R2 — sprite tiles (unit 4) |
| `$1400-$17FF` | CHR 1 KiB window, MMC3 R3 — unit 5 |
| `$1800-$1BFF` | CHR 1 KiB window, MMC3 R4 — unit 6 |
| `$1C00-$1FFF` | CHR 1 KiB window, MMC3 R5 — unit 7 |
| `$2000-$23FF` | nametable + attribute table, page A |
| `$2400-$27FF` | nametable + attribute table, page B |
| `$2800-$2FFF` | mirrors of the above, per `$A000` |
| `$3000-$3EFF` | mirror of `$2000-$2EFF` |
| `$3F00-$3F1F` | palette RAM |

Background tiles come from `$0000-$0FFF` and sprites from `$1000-$1FFF`
(`PPUCTRL` bit 3 set, bit 4 clear).

### Character encoding

The font occupies background tiles 0-62 for ASCII 32-94, so the tile index of a
character is simply `ascii - 32`. ASCII 95 (`_`) has **no glyph**: tile 63 of CHR
unit 0 is that unit's bank signature. `tests/test_host_assets.py` rejects any
string literal in the project that the font cannot render, and any literal wider
than the 28-column CRT-safe area.

## 7. CHR unit map

| Units | Contents |
|---|---|
| 0 | ASCII 32-94 as tiles 0-62; tile 63 = unit signature |
| 1 | UI tiles (cursor, box, solids, marks, patterns); tile 63 = signature |
| 2-3 | graphics-test patterns, colour ramps, scroll rulers; last tile = signature |
| 4-7 | sprite tiles; last tile of each = signature |
| 8-255 | CHR bank-test units: tiles 0-2 draw the unit's own decimal number, tiles 3-62 deterministic filler, tile 63 = signature |

Every unit carries a unique 16-byte signature in its last tile, which is what
makes the CHR bank diagnostic able to tell units apart rather than merely confirm
that a mapper register accepted a write.
