# World renderer

`src/world/renderer.s`. Renders a viewport-sized region of a compiled map into
the nametable from metatile resources in PRG ROM.

---

## 1. The central idea

**The working set is one metatile row, not one map.**

A 32 × 30 metatile map is 960 bytes in PRG ROM. Rendering any region of it
costs **64 bytes of RAM** — two 32-byte row buffers — and copies no part of the
map anywhere. A map ten times larger would still cost 64 bytes.

That is what makes Assignment 005 §9's requirement structurally true rather
than true by luck: there is no code path that could hold a whole map in RAM,
because the renderer never asks for more than a row.

---

## 2. Interface

| Routine | Does | Returns |
|---|---|---|
| `world_configure_banks` | maps bank 0 → window A, bank 1 → window B, CHR units 0–3 → background | — |
| `world_load_map` | A = map id. Validates magic and version, copies the 16-byte header to zero page, applies the authored view | carry set on reject |
| `world_set_view` | A = metatile x, Y = metatile y | carry set on reject |
| `world_load_palettes` | writes 16 background palette entries. **Forced blank only** | — |
| `world_render_row` | decodes metatile row `rend_row` into the row buffers and updates `attr_buf` | — |
| `world_render_view` | builds the whole visible scene. **Forced blank only** | — |

`world_render_row` is deliberately separate from the VRAM write. M1-C's
incremental scrolling needs exactly that: decode a row, then hand the bytes to
the bounded update queue instead of writing them directly. The split cost
nothing to make now, and it is the reusable interface §12 asks for.

---

## 3. Scene rendering

`world_render_view`, in forced blank:

1. Clear `attr_buf` — attribute cells the viewport does not cover must still be
   defined, or the bottom of the screen inherits whatever was there.
2. For each of the 15 metatile rows:
   * `world_render_row` decodes 16 metatiles into `row_buf_top` and
     `row_buf_bot` (32 nametable bytes each) and fills in the attribute bytes
     for the cells this row starts.
   * Write both rows to VRAM with `ppu_write_vram` — two bulk writes rather
     than 32 small ones.
3. Write all 64 attribute bytes at `$23C0` in one go.

Total: **1,040 bytes through `$2007`** — 960 nametable + 64 attribute + 16
palette. Measured exactly, which is a useful check that the renderer is doing
what the format says.

### Metatile expansion

```asm
        ldy mt_index
        lda mt_tile_tl, y
        sta row_buf_top, x      ; x = 2 * rend_col
        lda mt_tile_bl, y
        sta row_buf_bot, x
        inx
        lda mt_tile_tr, y
        sta row_buf_top, x
        lda mt_tile_br, y
        sta row_buf_bot, x
```

Metatile column `c` occupies tile columns `2c` and `2c+1`, so the buffer offset
is a single shift. The structure-of-arrays metatile layout is what makes each
lookup one indexed load — see `METATILE_FORMAT.md` §2.

---

## 4. Attribute generation

> **Erratum, 2026-12-06.** Through M1-A this section described the attribute
> byte as selecting *the* palette for a 32 × 32 pixel area, and cited
> `PPU_attribute_tables` in support of the opposite of what that page says. The
> byte holds **four independent 2-bit palette selections**, one per 16 × 16
> quadrant — one per metatile. Corrected in M1-B; the record is
> `docs/milestones/M1A_ERRATUM.md`.

An attribute byte covers 32 × 32 pixels — 2 × 2 metatiles — as four 2-bit
fields:

```
value = (BR << 6) | (BL << 4) | (TR << 2) | TL
```

So one field is one metatile. Every metatile writes **its own field and no
other**, and which field that is comes from the metatile's position in the
**destination nametable**:

```asm
        lda rend_row
        and #$01
        asl a                   ; row parity -> 2 (bottom) or 0 (top)
        sta tmp1
        lda rend_col
        and #$01
        ora tmp1
        sta tmp1                ; quadrant 0 TL, 1 TR, 2 BL, 3 BR
        ...
        lda attr_field, y       ; palette already shifted into its field
        sta tmp2
        ldy tmp1
        lda attr_keep, y        ; the other three fields' bits
        and attr_buf, x
        ora tmp2
        sta attr_buf, x
```

Two 20-byte ROM tables replace a variable-length shift loop: `attr_keep[q]` is
the mask of the three fields this metatile must not disturb, and
`attr_field[q * 4 + palette]` is the palette pre-shifted into field `q`.

Deriving the quadrant from the destination rather than from the source map is
the part that matters. It is what makes the same code correct for a viewport
origin away from (0,0), for maps whose width or height is odd, and for the
partial last attribute row — none of which the source-map alignment would tell
you about.

**There is no PPU read-modify-write.** The merge above reads and writes `RAM`;
the byte reaches `$23C0` as one complete write out of `attr_buf`, so attribute
generation cannot corrupt a neighbouring cell. That follows from writing whole
bytes, not from the fields being equal — which is why it survived the
correction untouched.

Masking rather than OR-accumulating makes a metatile's contribution
**idempotent**, so a single row can be re-decoded into a dirty `attr_buf`
without clearing all 64 bytes. M1-C needs exactly that.

The byte index is `(row / 2) × 8 + (col / 2)`.

### Measured cost of the correction

The merge runs once per metatile (240 per scene) instead of once per 2 × 2
block (60). Measured instruction by instruction under this project's emulator,
`tests/test_emulated_world.py`:

| | Forced blank per scene load | Instructions |
|---|---|---|
| M1-A, uniform byte | 59,571 cycles — 2.00 NTSC frames | 18,095 |
| Corrected, four fields | 89,354 cycles — 3.00 NTSC frames | 27,569 |

One extra frame of black screen when the scene changes. It is paid in forced
blank, so **per-frame VRAM traffic is unchanged at zero** against the 96-byte
budget, and no frame deadline is missed. If M1-C wants the per-row cost lower,
carry the attribute byte index incrementally instead of recomputing it from
`rend_row` and `rend_col` every metatile.

### The even-origin rule

The attribute grid is anchored to the nametable, not to the map. A view origin
on an **odd** metatile would offset each metatile by one quadrant from the field
the renderer writes, so palettes would land in the wrong 16 × 16 areas.

`world_set_view` refuses an odd origin and returns carry set. The pipeline
refuses an odd `init_view`. Both are tested, and `qualify_world.lua` asserts the
live origin is even for every rendered scene. This rule is genuine and outlives
the palette correction.

### The last attribute row

A nametable is 30 tile rows; eight attribute rows cover 32. The final attribute
row's **bottom** two fields therefore address tile rows 30–31, which are never
displayed. While all four fields held the same value this was invisible; once
they are independent, only the top-left and top-right fields of metatile row 14
are meaningful, and reading map data for the bottom pair would be a read past
the viewport. M1-B handles this explicitly.

---

## 5. Validation before trust

`world_load_map` checks, in this order:

1. `id < WORLD_MAP_COUNT` — the count is generated from the compiled resource
   set, not written into the engine.
2. Header magic `'M','P'`.
3. Format version equals `WORLD_MAP_VERSION`.
4. *Only then* does it read width, height, palette and the row table.

The order matters. Reading a width out of something that is not a map would
make the renderer walk arbitrary ROM, and the result would look like corrupt
artwork rather than like a rejected resource.

The authored initial view is re-validated through `world_set_view` rather than
trusted, because a map that asked for a view outside itself would otherwise
read whatever follows it in the bank.

---

## 6. PPU safety

The renderer never writes a PPU register with rendering enabled. Scene loading
runs in forced blank; incremental updates for M1-C go through the bounded queue.

Verified under Mesen by the qualified instrumentation
(`REFERENCE_EMULATOR.md` §7), which classifies every PPU access by the
scanline it landed on:

| Measurement | Result |
|---|---|
| Steady state, 300 frames | 0 accesses during active rendering, 0 on the pre-render line |
| One scene load | 1,040 accesses, **all** classified `blanked` |
| Six consecutive scene loads | 0 violations, 0 missed frames |
| Stability run, 3,720 sampled frames across 93 scene loads | 0 invalid accesses |

A single `raster-bad` in a scene load would mean the engine wrote VRAM with
rendering still on.

---

## 7. Verified against the resources, not against a screenshot

Assignment 005 §15 is explicit that capturing a screenshot is not proof of
correct rendering. `tools/container/harness/qualify_world.lua` therefore reads
the rendered nametable and attribute table out of Mesen's own PPU memory and
compares them, byte by byte, against what the **compiled resources** say should
be there — the metatile tables in bank 0 and the map rows in bank 1, read
through the same mapped windows the engine uses.

That makes it an end-to-end check of the whole chain: authored text art → host
conversion → compiled binary → metatile expansion → nametable addressing →
attribute generation.

Per environment: 960 nametable bytes and 64 attribute cells compared, plus the
16 palette entries, plus a check that the screen uses several distinct tiles
rather than being a uniform fill — because a renderer that silently stopped
working would still produce a screenshot.

**86 assertions, 0 failures**, across three environments and four distinct
regions of the oversized map.

---

## 8. What M1-C changed, and what this module still is

**This module is still the SCENE renderer — the whole-screen draw done in
forced blank on a map load.** M1-C did not replace it. The per-frame
incremental updates that keep the picture correct as the camera moves are a
separate module, `src/world/stream.s`, and the two share only the metatile
expansion idea described in §1.

| M1-A/M1-B limitation | Status after M1-C |
|---|---|
| **Fixed viewport** — renders a region and stops | **superseded.** The camera scrolls by pixels in four directions; `CAMERA_SYSTEM.md`. Viewport confinement is gone from normal exploration |
| **One nametable** — writes `$2000` only | **superseded.** Scene preparation fills both physical nametables through the ring mapping, and the mirroring register is set to horizontal; `NAMETABLE_MANAGEMENT.md` |
| **Vertical region step is 14, not 15** — consecutive regions overlap by a metatile row | **gone.** That was an artifact of stepping by whole regions. A pixel camera has no region step |
| **Column access is not O(1)** — one row-table lookup per tile row | **still true, and it is now the hot path.** Measured: a streamed column costs 14,500–22,100 cycles of main-thread work, against 8,000 for a row. `MAP_STREAMING.md` §3 and `PRODUCTION_FRAME_TIMING.md` §4.4a. A one-metatile-row decode cache halves the lookups; the asymmetry remains |
| **No sprites** | **superseded** by M1-B's player metasprite; `METASPRITE_RENDERER.md` |

### Still true of this module

* It renders **one metatile row at a time**, so its RAM cost does not scale
  with map size — §1, and the property M1-C's streamer inherited.
* It runs only in **forced blank**, so it is exempt from the vertical-blank
  byte budget that constrains streaming.
* A scene load now costs about **15–24 frames** rather than M1-B's three,
  because it fills both nametables. Nothing may assume a fixed number; see
  `NAMETABLE_MANAGEMENT.md` §5 for the 33 tests that assumed one.
