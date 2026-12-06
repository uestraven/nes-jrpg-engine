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

One NES attribute byte selects the palette for a 32 × 32 pixel area, which is
2 × 2 metatiles. The renderer:

* writes an attribute byte only on **even** metatile rows and columns, i.e.
  once per block;
* takes the palette of that block's **top-left** metatile;
* replicates it into all four 2-bit fields, because the asset pipeline has
  already proved the other three metatiles agree.

```asm
        lda tmp0                ; palette 0-3
        sta tmp1
        asl a
        asl a
        ora tmp1                ; pp pp
        asl a
        asl a
        asl a
        asl a
        ora tmp1                ; pppppppp
```

**There is no read-modify-write**, so attribute generation cannot corrupt a
neighbouring cell. That is a direct consequence of the build-time guarantee,
not a lucky property: because all four fields take the same value, a whole byte
can be written blind.

The byte index is `(row / 2) × 8 + (col / 2)`.

### The even-origin rule

The attribute grid is anchored to the nametable. A view origin on an **odd**
metatile would put every 2 × 2 palette block half in one attribute cell and half
in the next, and the guarantee would silently stop holding.

`world_set_view` refuses an odd origin and returns carry set. The pipeline
refuses an odd `init_view`. Both are tested, and `qualify_world.lua` asserts the
live origin is even for every rendered scene.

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

## 8. Limitations

* **Fixed viewport.** M1-A renders a region and stops. Smooth scrolling is
  M1-C.
* **One nametable.** The renderer writes `$2000` only. Scrolling will need the
  second nametable and the mirroring mode to match.
* **Vertical region step is 14, not 15.** `VIEW_MT_H` is 15, which is odd, so
  an even vertical step must round down — consecutive vertical regions overlap
  by one metatile row. For an engineering selector that makes the seam visible;
  a real camera scrolls by pixels and will not have this property.
* **Column access is not O(1).** Fetching a vertical strip costs one row-table
  lookup per row. Fine today; worth measuring if vertical scrolling becomes the
  hot path.
* **No sprites.** M1-A renders no sprites, so sprite palettes are deliberately
  left alone rather than written with values nothing uses.
