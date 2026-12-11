# The supported map contract

**The final M1 statement of what an authored map may be.** Published for
assignment 015-A §6, which asked for the contract to be established "through
source analysis and discriminating tests" rather than from the format's
theoretical range.

Two numbers moved as a result, and one of them was a real limit nobody had
noticed.

---

## 1. The contract

| | | Decided by |
|---|--:|---|
| **minimum width** | **16 metatiles** | the viewport. §3 |
| **minimum height** | **15 metatiles** | the viewport. §3 |
| maximum width | 255 metatiles | the format's one-byte field |
| **maximum height** | **128 metatiles** | **the runtime's row addressing. §4** |
| **binding maximum size** | **8,000 encoded bytes** | one PRG bank, less headroom. §5 |
| aggregate maximum | every map plus the map table in **8,192 bytes** | one PRG bank. §5 |

**The dimension caps are not reachable together.** 255 × 128 is 32,640
metatiles and 32,919 encoded bytes — four times the budget. The largest square
that fits is **88 × 88**; the largest full-width map is **255 × 31**.

**A map the compiler accepts is not thereby a map the runtime renders.** §6 of
015-A says so explicitly, and it is the reason §4 below exists: the compiler
accepted 255 rows for four milestones and the runtime could address 128.

---

## 2. What is qualified, and on what

| Dimensions | Where | Evidence |
|---|---|---|
| 16 × 15 | village, interior, storeroom, palette_demo | the production gate and the authentic Mesen qualification |
| 32 × 30 | overworld | the same, plus all four clamps and all four corners |
| 64 × 60 | expanse | the same, plus three 36,230-frame stability runs |
| **32 × 15** | the axis fixture's corridor | `EmulatedSingleAxisHorizontalScroll` — **test-only build** |
| **16 × 30** | the axis fixture's shaft | `EmulatedSingleAxisVerticalScroll` — **test-only build** |
| **60 × 128** | the capacity fixture | `EmulatedCapacityLimits` — **test-only build** |

**The three fixtures are separate ROMs**, built by `make axis-fixture` and
`make capacity-fixture` from resource trees under `tests/fixtures/`. An
observation on one is evidence about the **engine** in a state no authored map
can reach; it is not evidence about the shipped game, and no figure measured
on one may be quoted as a production measurement.

---

## 3. The minimum: one viewport, 16 × 15

`camera_limits` computes `cam_max = max(0, map_pixels - viewport)` and floors
it at zero. On a map smaller than the viewport the camera sits at zero and the
viewport extends past the map edge, where the renderer fills the remainder
from `column_metatile`'s blank path — tile 0 at palette 0.

**The engine does no padding, centering or special sub-viewport rendering, and
none is authorised.** So the compiler refuses the map, with an author-facing
error that names both the authored size and the minimum.

Before M1-F the compiler accepted 1 × 1. That was **unqualified rather than
known-broken**: nothing had ever compiled such a map, so nothing had ever
rendered one.

---

## 4. The maximum height is 128, and the RUNTIME decides it

**This is the finding.** The architect observed eight-bit indexing into
two-byte row-pointer tables and asked whether rows at or above 128 alias
earlier entries. **They would.**

Every map-row lookup in the engine computes the byte offset into the
row-pointer table like this:

```asm
        lda <row>
        asl a                       ; 16-bit entries
        tay
        lda map_rows_ptr
        sta ptr
        lda map_rows_ptr + 1
        sta ptr + 1
        lda (ptr), y                ; low byte of the row's address
        iny
        lda (ptr), y                ; high byte
```

The `asl` is on the 8-bit accumulator and **the carry is discarded**, and
`(ptr), y` reaches 256 bytes. At two bytes per entry that is **exactly 128
addressable rows: row 128 aliases row 0, row 129 aliases row 1.**

### Every site, investigated

§6 asked for every relevant lookup — rendering, streaming, collision and NPC
paths. There are **six**, and all six have the same shape:

| Site | File | Path |
|---|---|---|
| `world_render_row` | `src/world/renderer.s` | **rendering** |
| `player_terrain_at` | `src/world/player.s` | **collision**, and the NPC paths: `can_step` and `tile_occupied` reach terrain through it |
| `column_metatile` | `src/world/stream.s` | streaming, column |
| `row_metatile` | `src/world/stream.s` | streaming, row |
| `world_palette_at` | `src/world/stream.s` | streaming, attributes |
| `stream_prepare_scene`'s row walk | `src/world/stream.s` | scene preparation |

**Each site bounds-checks the row against `map_height` BEFORE the lookup.**
That rejects a row past the end of the map and does **nothing** about
aliasing: on a 200-row map every row index 128-199 is inside `map_height`, so
the check passes and the lookup returns row 0-71's address. The map would have
rendered and collided its bottom 72 rows as its top 72.

### What was done about it

* `config/engine-demo.json`'s `max_map_height_metatiles` is **128**, with a
  note naming all six sites and the aliasing;
* `validate_map` rejects 129 and above with an author-facing error that
  explains the aliasing rather than citing a number;
* `HostSupportedMapDimensions.test_every_row_lookup_still_uses_an_eight_bit_offset`
  **pins the cap to its justification in the source**. If someone widens the
  lookups to a 16-bit offset the cap can be raised, and that test is what
  will tell them, by failing. It also counts the `stream.s` sites, so a new
  one added in isolation is noticed;
* **row 127 is qualified on a real ROM.** The capacity fixture is 60 × 128;
  its row 127 uses offsets 254 and 255, the last that exist, and its terrain
  there is wall at palette 2 where row 0 is water at palette 1 — so an aliased
  lookup shows as a palette mismatch rather than as nothing.
  `tools/break_row_alias.py` is the negative control: it folds the rows at 64
  and the test fails, while rows 0-63 and every other build stay correct.

**Row addressing was not redesigned.** §6 forbids redesigning it solely to
reach the format maximum, and nothing needs more than 128 rows: the encoded
budget binds at about 7,900 metatiles long before the row count does.

---

## 5. Encoded size, part by part

A compiled map is a 23-byte header, a two-byte-per-row pointer table, one byte
per metatile, six bytes per transition and seven bytes per NPC. The map table
adds two bytes per map, in the same bank.

```
total = 23 + 2*height + width*height + 6*transitions + 7*npcs
bank  = 2*maps + sum(total)
```

`tools/gen_world_assets.py`'s `map_encoded_bytes` is **the one definition** of
that arithmetic, and the build reports every part. **The authored set accounts
to 6,351 bytes and `ld65` laid out `RESMAP` at 0x18CF = 6,351.** The
reconciliation is exact and `HostEncodedSizeReconciliation` holds it.

### Two limits, two diagnostics

* **per map, 8,000 bytes.** The error states the breakdown, says explicitly
  that this is the per-map limit and not the bank's, and suggests splitting
  the map into connected maps joined by transitions.
* **aggregate, 8,192 bytes** — the PRG bank. This check **did not exist**
  before M1-F. Maps each inside the per-map budget can overflow the bank
  between them, and the failure would have been an `ld65` segment-overflow
  message naming a segment, which tells an author nothing about which map to
  shrink. `validate_map_bank` names the maps largest-first, gives the largest
  one's breakdown, and says it is the **total** that does not fit.

**No map-resource banking expansion is authorised.** `world_map_table`
carries no bank number, so a second resource bank needs a runtime change.

### Three size-reporting defects, corrected

None of them broke anything — the engine reaches the row table through the
pointer at header offset 12, not by header size — but a budget check that
understates a size can pass a map the bank cannot hold:

1. the budget check counted header, row table, tile data and transitions, and
   **no NPC records**: a map could pass and then overflow the bank by seven
   bytes per authored NPC;
2. the console report used a literal **16** for a header that has been 23
   bytes since map format 4. Every figure the build printed was low — the
   village's by 42 once its five NPC records are counted;
3. the generated `world_maps.inc` said "a 16-byte header" in its own comment,
   three map formats later.

---

## 6. What a map must satisfy, as the compiler checks it

| Rule | Why |
|---|---|
| dimensions inside §1 | above |
| every row exactly `width` characters, exactly `height` rows | a ragged grid has no defined meaning |
| every character in the legend; every legend entry a real metatile | a missing glyph renders as noise |
| **the spawn metatile must be enterable** | `player_init` does not search for one, so a player would start inside a wall and the demonstration would be unplayable |
| `init_view` inside the map, **on an even metatile boundary** | the attribute grid is anchored to the nametable; an odd origin shifts every attribute cell by half a cell |
| map ids dense from 0 | the map table is indexed by id |
| every transition's destination exists, its arrival metatile is inside that map and walkable, and no two transitions share a trigger | validated across the whole set, because every interesting check is cross-map |
| at most `NPC_MAX_ACTIVE` (8) NPCs per map | the supported activation policy is instantiate-all |
| **an NPC may not be placed where it could deny an essential route** | `_validate_npc_placement`, using a pacer's whole **terrain segment** and stating that it **cannot be assumed to vacate** it |

Two notes on the last rule, both of which cost something to learn:

* **A pacer's bound comes from terrain, not a radius.** `can_step` tests
  terrain first, so a pacer's reachable set along its axis is the maximal
  contiguous open run containing its authored tile. `_npc_envelope` derives
  exactly that and **requires the map and tileset** — it raises rather than
  fall back to a radius, because a silent fallback is how the unsound bound
  would return. The village merchant was authored on the full-width path row,
  whose segment covered the arrival tile from the overworld, six metatiles
  away: twice the old radius, so the old check accepted it.
* **A pacer's segment is the wrong obstacle set for CONNECTIVITY.** Treating
  it as a wall severed the overworld below row 20 and reported a reachable NPC
  unapproachable. Use `world_routes.parked_tiles` for stationary NPCs and the
  compiler's segment rule for pacers.

---

## 7. What is still unqualified

Stated so that nobody reads §1 as a guarantee it does not make.

* **Sub-viewport maps are rejected, not supported.** If a game ever needs one,
  the engine needs padding or centering and neither exists.
* **The height cap is qualified at 128 and nowhere between 61 and 127.** The
  capacity fixture is the only map above 60 rows that has ever run.
* **No map between 7,959 and 8,000 encoded bytes has been built.** The
  capacity fixture is the largest, at 7,959.
* **The aggregate bank check has no runtime counterpart**, because there is
  nothing to check at runtime: the link either fits or fails.
* **One-axis-only scrolling is qualified on test fixtures, not on authored
  content.** No authored map scrolls on one axis only, and
  `HostProductionMapAxisPremise` fails if one ever does — which is the signal
  that the fixtures' coverage has become production coverage.
