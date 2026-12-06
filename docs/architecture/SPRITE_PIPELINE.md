# The sprite pipeline

Authored character artwork to compiled CHR and PRG resources. M1-B.

An extension of `tools/gen_world_assets.py`, which already compiles the
background tileset and the maps — see `ASSET_PIPELINE.md` for the shared
principles. This document covers only what sprites add.

---

## 1. Inputs

```
assets/world/sprites/<name>.sprites    the artwork, as text
assets/world/sprites/<name>.json       palette, frame order, CHR placement
```

Exactly **one** sprite set is compiled, like the tileset. A second would need a
runtime selector nothing asks for yet.

### Frames as text, authored whole

```
frame down_stand
................
.....333333.....
....33333333....
....33222233....
....32222223....
....32122123....
...
```

`frame <name>` followed by exactly 16 rows of exactly 16 characters. `.` is
colour 0, `1`–`3` are the palette's three drawable colours.

**Authored as whole 16 × 16 frames, not as four 8 × 8 tiles.** A character
drawn in quarters is a character nobody can see while drawing it. The split into
native tiles happens in `encode_sprite_frame`.

**Colour 0 is transparency, not a colour.** Sprite colour 0 is not drawn at
all — it leaves the background alone — which is why the character has a
silhouette rather than a box around it. This is the one place the sprite format
differs meaningfully from the background tile format, where colour 0 is the
shared backdrop and *is* drawn.

### Which tone goes where is the palette's business

The sheet says which *part* of the character a pixel belongs to — tunic, face,
hair — and the JSON says what colour that is. The two are separate because the
assignment is a contrast decision that needs changing without redrawing:

```json
"palette": ["0F", "12", "27", "07"]
```

Entry 3 is the hair and boots, and it is **dark**. A light value there made the
character read as a white blob at 16 × 16 against bright grass, with the face
lost inside it. Three colours plus transparency is the whole sprite budget, so
which tone goes where is the only contrast control there is.

---

## 2. Outputs

| File | Contents |
|---|---|
| `world_chr.bin` | CHR unit 4 now holds the 48 native sprite tiles; units 0–3 unchanged |
| `world_sprites.inc` | `RESSPR` segment in PRG bank 0: the sprite palette and the frame tile table |
| `world_defs.inc` | `SPR_FRAME_COUNT`, `SPR_POSE_COUNT`, `SPR_FACING_COUNT`, `SPR_TILES_PER_FRAME`, `SPR_CHR_UNIT` |

`RESSPR` shares PRG bank 0 with the tileset because both are read through
window A and neither is large: the tileset tables are 135 bytes and the sprite
palette and frame table together are 16.

The counts are generated so the engine's animation and metasprite code never
hardcodes how much artwork exists.

---

## 3. The CHR layout

| CHR units | PPU | Contents |
|---|---|---|
| 0–3 | `$0000-$0FFF` | background tileset, **untouched by M1-B** |
| 4 | `$1000-$13FF` | the 12 player frames, 48 tiles, 768 bytes |
| 5–7 | `$1400-$1FFF` | zero; mapped by R3–R5 so the shadow is honest |

A frame's four quadrant tiles are **consecutive**: frame *f* occupies tiles
4*f* … 4*f*+3, in the order top-left, top-right, bottom-left, bottom-right.
That order is the engine's contract — the renderer adds 0, 1, 2, 3 and places
the results at pixel offsets (0,0), (8,0), (0,8), (8,8).

The alternative convention places the quadrants at +0, +1, +16, +17 so a
character appears as a 2 × 2 block when the pattern table is viewed as a
16-wide grid. It is friendlier to a tile editor and leaves gaps unless the
frame count is a multiple of 8. Consecutive packing was chosen because this
project has no tile editor and 12 is not a multiple of 8.

**Sprites must not land in CHR units 0–3.** That is the background pattern
table; a sprite set placed there would overwrite the tileset and the result
would look like corrupt scenery rather than like a misplaced sprite. The
pipeline rejects it, and
`test_the_background_pattern_table_is_untouched_by_sprites` compares a CHR
image built with and without sprites byte for byte.

---

## 4. Validation

Every rejection has a test that proves it fires
(`HostWorldSpriteRejects`, 12 tests).

| Rejects | Why it matters |
|---|---|
| Facings not exactly `["down", "up", "left", "right"]` | the engine computes `facing * 3 + pose`; a reordered list silently makes the character face the wrong way |
| The wrong number of poses | the frame index arithmetic assumes 3 |
| A first pose that is not `stand` | the animation controller selects pose 0 when idle |
| A frame named by a facing and pose but missing from the sheet | that direction would draw whatever follows it in CHR |
| A palette that is not 4 entries | hardware |
| A colour outside `$00-$3F` | hardware |
| `chr_unit` inside the background table | would overwrite the tileset |
| `chr_unit` past the sprite table | would not be reachable through R2–R5 |
| Frames that overflow one CHR unit | would run into unit 5 |
| A frame with the wrong row count, or a row of the wrong width | names the line |
| A pixel character other than `.0123` | names the line and the character |

A frame defined in the sheet but used by no facing and pose is a **warning**,
not an error: a sheet may hold work in progress. But it says so, because
artwork nobody draws is usually a typo in a name.

---

## 5. Determinism

Unchanged from the shared pipeline: the sprite resources are emitted in the
order the facings and poses declare, from committed files only, with no
timestamp, path or counter anywhere. `make validate` performs a complete second
build and compares both ROMs byte for byte, and
`tools/check_determinism.py --target world` is part of `make world-validate`.

Verified for this milestone: **both ROM targets byte-identical across
independent clean builds**, with the sprite resources in place.

---

## 6. What is deliberately not here

* **No animation metadata in the resource.** Frame durations, loop points and
  pose sequences are engine constants (`WALK_FRAMES`), not authored data. A
  data-driven animation system is a later milestone's problem and would be a
  speculative abstraction now.
* **No flipping support.** See `ANIMATION.md` §4.
* **No multi-size metasprites.** Everything is 16 × 16, which is the metatile
  size. A 16 × 32 character would need a frame height in the resource and a
  loop in the renderer; neither exists because nothing needs them.
* **No second sprite set**, and no runtime switching between sets.
