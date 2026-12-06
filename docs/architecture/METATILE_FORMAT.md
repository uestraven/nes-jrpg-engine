# Metatile format

The production terrain unit: a 16 × 16 pixel logical tile made of four native
8 × 8 background tiles. Version 1.

Authored in `assets/world/tilesets/<name>.json`, compiled by
`tools/gen_world_assets.py`, consumed by `src/world/renderer.s`.

---

## 1. Why 16 × 16

The NES draws 8 × 8 tiles, so 16 × 16 is a *logical* unit the engine imposes.
It buys three things that matter more than the indirection costs:

* **A map is a quarter the size.** A 32 × 30 metatile map is 960 bytes; the same
  area as raw tiles would be 3,840.
* **One metatile is one terrain decision.** Collision, terrain class and
  palette attach to a 16 × 16 unit, which is the scale a character occupies and
  the scale a map author thinks at.
* **It aligns with the attribute table.** An NES attribute byte covers 32 × 32
  pixels, which is exactly 2 × 2 metatiles. §4 is about making that
  work rather than fighting it.

The cost is that a metatile expansion is four indexed loads per unit. At 240
metatiles per screen that is 960 loads per scene load, in forced blank, once —
not per frame. Measured: `docs/architecture/PRODUCTION_FRAME_TIMING.md`.

---

## 2. Binary layout: structure of arrays

A tileset's metatile definitions compile to **five parallel arrays**, not an
array of records:

```
mt_tile_tl[N]     top-left native tile index
mt_tile_tr[N]     top-right
mt_tile_bl[N]     bottom-left
mt_tile_br[N]     bottom-right
mt_flags[N]       palette, terrain class, collision
```

Five bytes per metatile, no padding.

**Why not a 5-byte or 8-byte record?** Because the 6502 has no multiply
instruction. With parallel arrays a lookup is:

```asm
        ldy mt_index
        lda mt_tile_tl, y       ; one indexed load, 4 cycles
```

With a 5-byte record it would be a multiply by 5; with an 8-byte record, three
shifts plus 3 bytes of padding per metatile. The parallel layout is both
smaller and faster, and this is the standard NES answer to the question.

The arrays are emitted in `assets/world/tilesets/<name>.json` declaration
order, and that order **is** the metatile index stored in map data.

---

## 3. The flags byte

| Bits | Field | Values |
|---|---|---|
| 0–1 | background palette | 0–3 |
| 2–4 | terrain class | 0–7, see below |
| 5–6 | collision class | 0 open, 1 solid, 2 water |
| 7 | reserved | always 0 |

Terrain classes, which are **engine-owned vocabulary** — they name what the
renderer and collision need to distinguish, not story concepts:

| Code | Class | | Code | Class |
|---|---|---|---|---|
| 0 | `void` | | 4 | `water` |
| 1 | `grass` | | 5 | `structure` |
| 2 | `path` | | 6 | `doorway` |
| 3 | `forest` | | 7 | `floor` |

Two authoring aliases resolve at compile time: `stone` → `floor`,
`boundary` → `structure`. The engine does not need to tell stone from
floorboards; a game's artwork can.

**Bit 7 is one reserved bit, not a reserved byte.** It is earmarked for an
animated-tile flag that M1-A does not implement. Reserving a whole byte for
properties nothing reads would be the speculative abstraction this project's
rules forbid; reserving one bit in a byte that exists anyway costs nothing.

**Collision metadata is recorded; collision behaviour is not implemented.**
Assignment 005 §8 asks for exactly that split, and §19 puts collision
behaviour out of scope for M1-A. `mt_flags` is where M1-B will read it from.

---

## 4. The 2 × 2 palette rule

This is the one part of the format that constrains map authoring, and it comes
from the hardware.

**One NES attribute byte selects the background palette for a 32 × 32 pixel
area** — 2 × 2 metatiles. So four metatiles sharing an attribute cell cannot
have different palettes, however the format stores them.

Three ways to handle that, and why this project chose the third:

| Approach | Problem |
|---|---|
| Palette per 2 × 2 block, in a separate attribute layer | authors a map twice, in two grids with different resolutions |
| Palette per metatile, renderer blends or picks | colours become an accident of which metatile won |
| **Palette per metatile, build-time validation that each block agrees** | constrains authoring, but every map's colours are exactly what was authored |

### How it works

1. A metatile carries its own palette in `mt_flags` bits 0–1. Authoring is
   per-metatile, which is the natural unit.
2. **`tools/gen_world_assets.py` rejects any map where an aligned 2 × 2 block
   contains more than one palette**, naming every offending cell and the
   metatiles in it.
3. The renderer writes each attribute byte from the **top-left** metatile of
   the block. Because step 2 has already proved all four agree, that is not
   really a choice — and a map that *relied* on the top-left rule would be a
   map whose colours were an accident, which is why step 2 exists.
4. Because all four 2-bit fields of the byte take the same value, the byte is
   the palette replicated four times. **No read-modify-write**, so attribute
   generation cannot corrupt a neighbouring cell.

### What this asks of an author

Align a terrain change to an even metatile boundary, or give the metatiles a
common palette. In practice that is how NES maps are drawn anyway — buildings
and ponds are blocky.

The demonstration tileset is designed to make it painless: **grass, grass
tufts, dirt paths, trees and fences all share palette 0**, so a path can run
through a field without crossing an attribute boundary. Only water (palette 1),
structures (2) and interiors (3) differ, and those are naturally placed in
blocks.

### The view origin must be even

The attribute grid is anchored to the nametable, so a viewport starting on an
odd metatile would put every 2 × 2 block half in one attribute cell and half in
the next — and the guarantee established above would silently stop holding.

`world_set_view` **refuses an odd origin**, and the pipeline refuses an odd
`init_view`. Both are tested.

---

## 5. Limits

| | Limit | Why |
|---|---|---|
| Tiles per tileset | 256 | a nametable byte is 8 bits |
| Tiles in the background pattern table | 256 | PPU `$0000-$0FFF`, CHR units 0–3 |
| Metatiles per tileset | 256 | a map byte is 8 bits |
| Palettes | exactly 4 | the NES has four background palettes |
| Colours per palette | exactly 4 | hardware |
| Entry 0 of every palette | must be identical | real hardware has **one** backdrop colour for the whole background; four different values would render as whichever was written last, which looks like an artwork bug |

The demonstration tileset uses **39 tiles** (624 bytes of CHR) and **19
metatiles** (95 bytes of tables), so it is nowhere near the limits. Both counts
are emitted into `world_defs.inc` and checked in the compiled tileset header,
so a resource set that outgrew a limit would fail the build rather than the
screen.

---

## 6. Compiled tileset resource

Linked into PRG bank 0 at `$8000`, mapped into window A. Labels are real
`$8000`-range addresses, so a metatile lookup needs no pointer arithmetic and
no bank switch.

```
$8000  world_tileset_header
       +0   'T','S'
       +2   format version (1)
       +3   metatile count
       +4   tile count
       +5   reserved x3            -> 8-byte header
$8008  world_palettes              4 palettes x 4 entries = 16 bytes
$8018  mt_tile_tl[N]
       mt_tile_tr[N]
       mt_tile_bl[N]
       mt_tile_br[N]
       mt_flags[N]
```

The engine checks the magic and the version **before** believing any other
field. A pinned-revision submodule makes version skew a real, expected failure
mode (decision record 0002), so refusing a resource set the engine does not
understand is better than rendering it wrongly.

---

## 7. Authoring format

`assets/world/tilesets/<name>.json`:

```json
{ "name": "...", "version": 1, "tile_sheet": "tiles/<sheet>.tiles",
  "palettes": [ { "name": "...", "colours": ["0F","09","19","27"] }, ... ],
  "tiles": [ "blank", "grass_a", ... ],
  "metatiles": [
    { "name": "grass", "tiles": ["grass_a","grass_b","grass_b","grass_a"],
      "palette": 0, "terrain": "grass", "collision": "open" }, ... ] }
```

Tile artwork is authored as text — see `docs/architecture/ASSET_PIPELINE.md`.
Tile index 0 is `blank` by convention so an uninitialised nametable byte renders
as backdrop rather than as noise.
