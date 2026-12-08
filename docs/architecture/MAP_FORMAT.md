# Map format

The production map representation. Version 1.

Authored in `assets/world/maps/<name>.json`, compiled by
`tools/gen_world_assets.py` into PRG bank 1, consumed by
`src/world/renderer.s`.

---

## 1. The requirement that shaped it

Assignment 005 §9: maps must not be limited to one screen, the format must
support future large environments, and **an entire large map must not have to
be decompressed into the 2 KiB of internal RAM**.

That last clause rules out the obvious design — load the map into RAM, index
it — and it is the right constraint. The answer here is that the engine reads
the map **in place, out of ROM, through a mapped window**, one row at a time.
The renderer's working set is one metatile row (64 bytes), whatever the map's
size.

---

## 2. Binary layout

Linked at `$A000` in PRG bank 1 and mapped into window B, so every label is a
real `$A000`-range address and no pointer fixup is needed.

```
$A000  world_map_table            one 16-bit pointer per map, indexed by map id

       map_<name>:                16-byte header
       +0   'M','P'
       +2   format version (1)
       +3   map id
       +4   width in metatiles
       +5   height in metatiles
       +6   tileset id
       +7   palette id
       +8   initial view x (metatiles, must be even)
       +9   initial view y (metatiles, must be even)
       +10  flags            (reserved, 0)
       +11  reserved
       +12  row pointer table address (16-bit)
       +14  reserved x2

       map_<name>_rows:           `height` 16-bit pointers, one per row
       map_<name>_r0:             `width` bytes, one metatile index each
       map_<name>_r1:             ...
```

### Random access

Metatile `(x, y)` is:

```asm
        ; row_ptr = row_table[y]
        lda view_mt_y
        clc
        adc rend_row
        asl a                   ; 16-bit entries
        tay
        lda (ptr), y            ; two indexed loads
        sta row_ptr
        iny
        lda (ptr), y
        sta row_ptr + 1
        ; index = row_ptr[x]
        lda view_mt_x
        clc
        adc rend_col
        tay
        lda (row_ptr), y        ; one indexed load
```

**No multiplication.** The obvious `y * width + x` would need a multiply on a
CPU that has none, and `width` is not constrained to a power of two. A row
pointer table costs 2 bytes per row and removes the problem entirely.

### Why a row table rather than a flat array

The row table is deliberately the seam where compression goes later. The
renderer only ever asks *"give me row Y"*. Today a row pointer points at
`width` raw bytes; a later milestone could point it at a run-length-encoded
row, or at a chunk index, and **the renderer would not change**.

Assignment 005 asks for the simplest architecture that does not obstruct later
streaming. This is it: the indirection that makes compression possible is the
same indirection that removes the multiply, so it is not speculative — it pays
for itself now.

---

## 3. Capacity

| | Value | Set by |
|---|---|---|
| Max width | 255 metatiles (4,080 px) | one byte |
| Max height | 255 metatiles (4,080 px) | one byte |
| Max encoded size, one map | **8,000 bytes** | must fit one 8 KiB PRG bank |
| Max maps | 127 | the map table is 16-bit entries in one bank |
| Encoded size | `16 + 2 × height + width × height` | |

The byte budget binds before the dimension limits do. Some shapes:

| Dimensions | Screens | Encoded bytes | Fits? |
|---|---|---|---|
| 16 × 15 | 1.0 | 286 | yes |
| 32 × 30 | 4.0 | 1,036 | yes |
| 64 × 60 | 16.0 | 3,976 | yes |
| 88 × 88 | 34.4 | 7,920 | yes, just |
| 128 × 60 | 32.0 | 7,816 | yes |
| 255 × 255 | 289 | 65,551 | **no** — 8× over budget |

`tools/gen_world_assets.py` rejects anything over the budget, naming the
breakdown. Tested.

### The bank boundary, stated plainly

**For M1-A a map must fit in one PRG bank, and all maps together must fit bank
1.** The three demonstration maps plus the map table total 1,614 bytes of
8,192.

That is a real limit and it is the main thing a later milestone has to lift.
The route is already visible: `world_configure_banks` is the single place
banking is decided, so a map that declared its own resource bank would change
that routine and the header, not the renderer. Streaming a map larger than a
bank is M1-C work and is out of scope here.

### Random-access cost

| Operation | Cost |
|---|---|
| Fetch one row pointer | 2 indexed loads + a shift |
| Fetch one metatile index | 1 indexed load |
| Expand a metatile to 4 tiles | 4 indexed loads |
| Decode one metatile row (16 wide) | ~16 × 5 loads + attribute work |
| Full scene (16 × 15 metatiles) | 240 metatiles, 1,040 VRAM bytes |

Measured scene load: **1,040 bytes through `$2007`** — 30 nametable rows of 32,
plus 64 attribute bytes, plus 16 palette entries. Exactly as predicted, which
is a useful check that the renderer is doing what the format says.

### Decoding scratch requirement

**64 bytes**, and it does not grow with the map:

| Buffer | Bytes |
|---|---|
| `row_buf_top` | 32 |
| `row_buf_bot` | 32 |
| `attr_buf` (whole screen, written once) | 64 |

A 32 × 30 map is 960 bytes in ROM and 64 bytes of RAM to render. A map ten
times larger would still be 64 bytes.

---

## 4. Viewport and regions

The viewport is **16 × 15 metatiles** = 256 × 240 pixels = exactly one
nametable (32 × 30 tiles). A map of exactly 16 × 15 is one screen; anything
larger has selectable regions.

**The view origin must be even in both axes.** The attribute grid is anchored
to the nametable, so an odd origin would offset every 2 × 2 palette block by
half an attribute cell. `world_set_view` refuses an odd origin and returns
carry set; the pipeline refuses an odd `init_view`. See
`METATILE_FORMAT.md` §4.

One consequence worth stating because it is visible: `VIEW_MT_H` is 15, which
is **odd**, so the demonstration's vertical region step is 14 rather than 15.
Consecutive vertical regions therefore overlap by one metatile row. For an
engineering selector that is a feature — it makes the seam visible — but a
real camera will scroll by pixels and will not have this property.

---

## 5. Future scrolling compatibility

M1-C needs incremental updates: as the camera moves, one new column or row of
tiles is pushed per frame through the bounded update queue.

What this format already provides:

* **Row access is O(1)** and needs no multiply, so fetching the row that just
  came into view is cheap.
* **`world_render_row` is separate from the VRAM write.** It decodes into the
  row buffers and returns; `world_render_view` then writes them. M1-C decodes
  the same way and hands the bytes to `queue_write_bytes` instead. That split
  exists now because it cost nothing.
* **The measured headroom is the whole queue budget.** Steady state uses 0.00
  of the 96 VRAM bytes per frame the queue allows, so an incremental update has
  the entire budget available. See `PRODUCTION_FRAME_TIMING.md`.

What it does not provide, honestly:

* **Column access is not O(1).** Fetching a vertical strip means one row-table
  lookup per row — 15 lookups for a screen-height column. That is fine (it is
  still ~45 loads) but it is asymmetric, and if vertical scrolling turns out to
  be the hot path a column-major or chunked variant may be worth measuring.
  Deciding that now, without the measurement, would be guessing.
* **Maps larger than one bank are not supported.** §3.

---

## 6. Authoring format

`assets/world/maps/<name>.json`, with the map drawn as ASCII art:

```json
{ "name": "village", "id": 0, "tileset": "village", "palette": 0,
  "init_view": [0, 0], "width": 16, "height": 15,
  "legend": { ".": "grass", "T": "tree", "#": "path" },
  "rows": [ "T..............T", "......,.........", ... ] }
```

Readable, diffable and reviewable in a terminal, which matters more than it
sounds: a mistake in terrain, collision or colour is visible in the same window
as the error message naming its coordinates. Validation covers row lengths, row
count, unknown legend characters, unknown metatiles, dimension and byte limits,
view bounds and view parity. Every one has a test that proves the rejection
fires.

M1-A additionally rejected any map whose aligned 2 × 2 block of metatiles used
more than one palette, described as a hardware requirement. It is not one — an
attribute byte carries a separate palette for each 16 × 16 metatile — and the
check was **withdrawn in M1-B**. See `docs/milestones/M1A_ERRATUM.md` and
`METATILE_FORMAT.md` §4.

Map ids must be **dense from 0**, so `world_map_table` can be indexed directly
by id.
