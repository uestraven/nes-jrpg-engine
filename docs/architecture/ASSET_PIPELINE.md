# Asset pipeline

`tools/gen_world_assets.py`. Converts authored world resources into native NES
binaries and ca65 sources.

```
python3 -I tools/gen_world_assets.py --config config/engine-demo.json \
    --resource-root assets/world --out build/generated
```

Or `make world-assets`. The build runs it automatically.

---

## 1. Inputs — human-readable, all original work

```
<root>/tiles/<sheet>.tiles      8x8 indexed pixel artwork, one char per pixel
<root>/tilesets/<name>.json     palettes, tile order, metatile definitions
<root>/sprites/<name>.sprites   character artwork, 16x16 frames as text
<root>/sprites/<name>.json      sprite palette, frame order, CHR placement
<root>/maps/<name>.json         ASCII map art with a legend
```

### Tile artwork as text

A tile is a `tile <name>` line followed by exactly 8 rows of exactly 8
characters:

```
tile grass_a
11111111
12111121
11111111
11211111
11111111
11112111
11111111
21111112
```

`.` or `0` is colour 0 (the shared backdrop); `1`, `2`, `3` are palette
entries 1–3.

**Why text and not PNG.** Three reasons, in order of weight:

1. **No dependency.** The project is pure Python standard library. Adding
   Pillow to read a PNG would add a dependency to the build of a ROM, and the
   build's reproducibility is a documented property.
2. **Reviewable in a diff.** A changed pixel shows up as a changed character.
   A changed PNG shows up as "binary files differ".
3. **The indexing is explicit.** An indexed PNG still needs a convention for
   which palette index is which; writing `2` means 2.

The format is deliberately boring, and `--resource-root` means a game
repository that prefers a different authoring front end can generate `.tiles`
files and keep everything downstream.

### Maps as ASCII art

```json
{ "name": "village", "id": 0, "tileset": "village", "palette": 0,
  "init_view": [0, 0], "width": 16, "height": 15,
  "legend": { ".": "grass", "T": "tree", "#": "path", "~": "water" },
  "rows": [ "T..............T", "..RRRR....RRRR..", ... ] }
```

This matters more than it sounds. A map that is legible as text is a map whose
geometry can be checked against an error message in the same window — which is
how the (now withdrawn, see §5) palette restriction was made liveable, and how
collision and terrain mistakes are found generally.

---

## 2. Outputs — all deterministic

| File | Contents |
|---|---|
| `world_chr.bin` | the 256 KiB CHR image; background tileset in units 0–3 |
| `world_tileset.inc` | `RESTILE` segment: header, palettes, metatile tables |
| `world_sprites.inc` | `RESSPR` segment: sprite palette and frame tile table — `SPRITE_PIPELINE.md` |
| `world_maps.inc` | `RESMAP` segment: map table, headers, row tables, row data |
| `world_defs.inc` | assembly-time constants: counts, versions, map ids |

Only compiled binary resources reach the NES runtime. The authoring formats are
never parsed on target.

### Determinism

Required by `CLAUDE.md` §8 and by the claim that a ROM can be rebuilt from a
commit.

* Tiles, metatiles and maps are emitted in the order the **authored files
  declare**, never in dictionary or filesystem order.
* Map files are discovered with `sorted()`, then ordered by map id.
* Nothing carries a timestamp, hostname, path or build counter. There is a test
  that greps the generated files for all four.
* Outputs are written **only when changed**, so `make` does not relink a ROM
  that cannot differ.

Tested three ways: CHR bytes identical across two runs, emitted assembly
identical across two runs, and `make validate`-style full rebuild comparison.

---

## 3. CHR encoding

8 × 8 colour indices → 16 bytes of NES 2-bitplane pattern data: plane 0 holds
bit 0 of each pixel for all eight rows, then plane 1 holds bit 1. The leftmost
pixel is bit 7.

That is the hardware layout, not a convention of this project —
<https://www.nesdev.org/wiki/PPU_pattern_tables>, read 2026-12-06.

Tested against a hand-computed expectation rather than against the tool's own
output, so the test can fail if the tool is wrong.

**Tile index 0 is `blank` by convention**, so an uninitialised nametable byte
renders as backdrop rather than as noise. Tested.

---

## 4. Validation

**This is the point of the tool as much as conversion is.** A converter that
silently accepts a broken map produces a ROM that renders noise on a 256 × 240
screen, and noise is very hard to attribute after the fact. Every check raises
with the authored location.

### Tile sheet

| Rejects | Message names |
|---|---|
| A row that is not 8 characters | file, line, tile, actual length |
| A tile that is not 8 rows | file, tile, actual count |
| A truncated final tile | file, tile |
| An unknown pixel character | file, line, tile, the character |
| Pixel data before any `tile` line | file, line |
| A duplicate tile name | file, line, name |

### Tileset

| Rejects | Why it matters |
|---|---|
| Format version ≠ 1 | version skew with a pinned engine revision is a real failure mode |
| Not exactly 4 palettes, or not 4 colours each | hardware |
| A colour outside `$00-$3F` | not an NES colour |
| **Entry 0 differing between palettes** | real hardware has **one** backdrop colour for the whole background; four different values render as whichever was written last, which looks like an artwork bug |
| More than 256 tiles or 256 metatiles | a nametable byte and a map byte are 8 bits |
| A tile listed twice | ambiguous index |
| A metatile referencing an unlisted tile | would index past the tileset |
| A metatile without exactly 4 quadrants | malformed |
| An unknown terrain or collision class | |

A tile that is *drawn but not listed* is a **note, not an error** — a sheet may
hold work in progress — but it is reported, because an artist who draws a tile
and forgets to list it otherwise sees nothing on screen and has no clue why.

### Map

| Rejects | |
|---|---|
| Row length ≠ width, or row count ≠ height | |
| A character the legend does not define | names row and column |
| A legend entry naming an unknown metatile | |
| Width or height over the format limit | |
| Encoded size over the 8,000-byte bank budget | names the breakdown |
| An initial view outside the map | names the allowed range |
| **An odd initial view** | would offset every attribute cell by half a cell |
| A tileset declaration mismatch | |
| A palette outside 0–3 | |
| Map ids not dense from 0 | the map table is indexed by id |
### The one rejection that was WITHDRAWN

> **Erratum, 2026-12-06.** Through M1-A the pipeline also rejected any map
> whose aligned 2 × 2 block of metatiles used more than one palette, with the
> error *"an NES attribute byte covers 2x2 metatiles, so all four must share a
> palette."* **That clause is false.** The byte holds four independent 2-bit
> palette selections, one per 16 × 16 metatile, so all four may differ. The
> check enforced an engine simplification on map authors while claiming
> hardware authority. Record: `docs/milestones/M1A_ERRATUM.md`.

**The check is gone, and there is a test that keeps it gone** —
`test_mixed_palettes_in_one_attribute_cell_are_ACCEPTED` and
`test_no_rejection_message_claims_a_palette_must_be_shared`. The removal is
marked in `tools/gen_world_assets.py` with a comment rather than a blank line,
so that re-adding it has to be a deliberate act.

Two things about it are worth keeping in mind:

* **The diagnostic form was good.** It named every offending cell, every
  metatile in it and each one's palette, because "palette conflict" without
  coordinates means opening the map and counting squares. Only the rule was
  wrong. Future validation should aim for that level of detail.
* **A validator can be wrong in the author's favour and in their way at the
  same time.** This one never produced a bad ROM; it refused good maps. That is
  the failure mode a rejection test cannot catch, because the test asserts the
  rejection fires.

The *odd initial view* rejection is unaffected and remains: the attribute grid
really is anchored to the nametable, so an odd origin really would put each
metatile in the wrong quadrant of its byte.

### Every rejection path has a test

`tests/test_host_world.py` has 23 rejection tests across maps, tilesets and
tile sheets, each proving one branch fires, plus a baseline test proving the
valid input is accepted — without which the negative tests could all pass for
the wrong reason.

**A validator whose error branches are never exercised is a validator nobody
should trust.** And — the lesson of the withdrawn palette check — a rejection
test proves the branch fires, never that the rule is right.

---

## 5. The engine/game seam

Decision record 0002 requires resource loading to be able to consume content
from an external game repository. `--resource-root` is where that happens:

* The tool takes an input root and produces compiled resources. Which root it
  reads is a **build parameter** (`WORLD_ROOT` in the Makefile), not a constant.
* Map and metatile identifiers are emitted into `world_defs.inc`, generated
  from the authored set. That is the only place a map *name* appears in anything
  the ROM consumes — engine source names none.
* Compiled headers carry format versions, so an engine revision can reject a
  resource set it does not understand.

Tested: the parameter exists and is used, the generated identifiers are
generated, and no engine module names game content in code.

---

## 6. Current resource set

The M1-A demonstration content. **Temporary engineering fixtures**, original
work, establishing no setting, character, title or style.

| | |
|---|---|
| Tiles | 39 (624 bytes of CHR, of 4,096 available) |
| Metatiles | 19 (95 bytes of tables) |
| Palettes | 4: exterior, water, structure, interior |
| Maps | 3 |
| `village` | 16 × 15 metatiles, 286 bytes, 1.00 screens |
| `overworld` | 32 × 30 metatiles, 1,036 bytes, 4.00 screens |
| `interior` | 16 × 15 metatiles, 286 bytes, 1.00 screens |
| Total in PRG bank 1 | 1,614 bytes of 8,192 |

---

## 7. Not in scope

Assignment 005 §10 and §19: no graphical map editor. The comprehensive content
creation toolkit is M4. This pipeline is the minimum that compiles and
validates, and its job is to make a malformed resource fail the build rather
than the screen.
