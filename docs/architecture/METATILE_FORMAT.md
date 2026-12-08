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
  pixels and is divided into four 2-bit fields, one per 16 × 16 quadrant — so
  one field is exactly one metatile. Palette is a per-metatile property in the
  hardware as well as in this format. §4.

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

**Collision behaviour is implemented in M1-B.** Assignment 005 §8 asked M1-A to
record the metadata without acting on it; `src/world/player.s` now reads it.
Three things about how it is used:

* **Only the collision class is consulted**, not the terrain class. `doorway`
  is enterable because its collision class is `open`, not because the engine
  knows what a door is.
* **`water` blocks in M1-B** and remains a class of its own, so a later
  milestone can give it a boat or a bridge without re-authoring maps.
* **Nothing reads the terrain class yet.** It is there for footstep sounds,
  encounter tables and the like, none of which exist.

See `MOVEMENT_AND_COLLISION.md` §4.

---

## 4. Palette: one per metatile

> **Erratum, 2026-12-06.** Through M1-A this section asserted that one
> attribute byte selects a single palette for a 32 × 32 pixel area, and
> therefore that four metatiles sharing a cell cannot have different palettes.
> **That was false.** The engine was restricted accordingly and the pipeline
> rejected anything else. Both are **corrected in M1-B**; the record of how the
> error happened is `docs/milestones/M1A_ERRATUM.md`.

### What the hardware actually does

From <https://www.nesdev.org/wiki/PPU_attribute_tables>, read 2026-12-06:

> "Each byte controls the palette of a 32×32 pixel or 4×4 tile part of the
> nametable and is divided into **four 2-bit areas**."

Each area is 16 × 16 pixels, or 2 × 2 native tiles — **exactly one metatile**.
The encoding is:

```
value = (bottomright << 6) | (bottomleft << 4) | (topright << 2) | (topleft << 0)
```

So **every metatile can have its own background palette.** Palettes 0, 1, 2, 3
assigned to the four quadrants give `$E4`. The metatile grid and the attribute
quadrant grid are the same grid, which is the third reason 16 × 16 is the right
unit — not a constraint to work around.

The one wrinkle the hardware does impose: a nametable is 30 tile rows, and an
attribute byte covers 4, so the last attribute row's **bottom** two fields
address tile rows 30–31, which do not exist. For the bottom metatile row of a
screen only the top-left and top-right fields are meaningful.

### How the engine writes it

Each metatile writes **its own field and nothing else**. The field is chosen by
the metatile's position in the **destination nametable** — not by its position
in the source map, which is what keeps this right for any map size, any even
viewport origin and the partial last attribute row:

```
quadrant = (nametable_metatile_row & 1) * 2 + (nametable_metatile_col & 1)
```

Two ROM tables (20 bytes, `src/world/renderer.s`) turn that into a masked merge
with no variable-length shift: `attr_keep[quadrant]` preserves the other three
fields, `attr_field[quadrant * 4 + palette]` is the palette already shifted
into place. The merge is a read-modify-write of **RAM**; the byte still reaches
`$23C0` as one complete write out of `attr_buf`, so there is **no PPU
read-modify-write** and attribute generation cannot corrupt a neighbouring
cell. That property comes from writing whole bytes, not from the fields being
equal — which is why it survived the correction unchanged.

Masking rather than OR-accumulating also makes one metatile's contribution
idempotent, so M1-C can re-decode a single row into a dirty `attr_buf` without
clearing all 64 bytes.

**What it cost.** Measured under this project's emulator, instruction by
instruction: the forced-blank window of one scene load went from 59,571 CPU
cycles (2.00 NTSC frames, 18,095 instructions) to 89,354 (3.00 frames, 27,569
instructions) — one extra frame of black screen on a map change. The merge now
runs 240 times per scene instead of 60. Per-frame VRAM traffic is **unchanged
at zero** against the 96-byte budget, because this work is in forced blank and
not in vblank. If M1-C's incremental updates need the per-row cost lower, the
byte index is the thing to carry incrementally rather than recompute.

### What this asks of an author

**Nothing.** Any metatile may use any of the four background palettes, and a
palette boundary may fall on any 16-pixel line in either axis. The pipeline has
no opinion about which palettes sit next to each other.

`assets/world/maps/palette_demo.json` is the test pattern that demonstrates it:
44 of its 64 attribute bytes carry more than one palette, 13 distinct byte
values appear on screen, and the eight bytes of one attribute row read `$E4`.
**That map could not be compiled under M1-A at all.**

The three M1-A demonstration maps are unchanged and still have **zero** mixed
attribute bytes — they were authored under the restriction, which is why they
look as blocky as they do.

### The view origin must be even

The attribute grid is anchored to the nametable, not to the map. A viewport
starting on an odd metatile would put each metatile in the opposite half of an
attribute byte from the one the renderer writes, so the palettes would land one
quadrant out.

`world_set_view` **refuses an odd origin**, and the pipeline refuses an odd
`init_view`. Both are tested. This constraint is real and survived the palette
correction — it is a property of the attribute grid's anchoring, not of the
withdrawn uniform-palette rule.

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
