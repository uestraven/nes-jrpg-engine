# 020-C — battlefield presentation revision

**Assignment 020-C, baseline `3adb165`.** Correct battlefield composition,
enemy formation placement and enemy scale, plus the interface items of §6.

**This stops at the artistic review gate.** §8 is explicit: the formal
`release-m2d/` package is not regenerated until the revised presentation is
approved. The review material is `evidence/m2d-art-review/`.

---

## 1. What the Executive asked, and what was found underneath it

The report was that the enemies' *horizontal arrangement and small dimensions*
did not give the traditional presentation. Both were true. Investigating them
turned up three things that were not in the report, and each changes what the
correction had to be:

| | |
|---|---|
| **the boss was 32 × 32, not 64 × 64** | a `tiles` entry is one 8 × 8 tile, and six places equated 4 × 4 tiles with 64 pixels. The thing judged as "feels small" had **a quarter** of the claimed area |
| **the horizon could not be raised** | the asset compiler modelled the battlefield as two fixed palette bands changing only at tile row 12. That is stricter than the hardware, and it is what pinned the horizon under the party's feet |
| **`bt_formation` could not draw an enemy over 85 tiles** | its triple cursor was `(ptr), y`, an 8-bit index over a 301-byte list. Found by building the 80 × 80 and looking at the screen |

None of the three is visible in the request, and none could be fixed by
redrawing artwork.

---

## 2. §3 — formations are two-dimensional

| formation | members | arrangement | span |
|---|--:|---|---|
| FOUR GRUBS | 4 | **two rows, two columns**, front pair lower and further left | 14 × 10 tiles |
| MIXED | 3 | a 48 × 48 and two 32 × 32 at **three** depths | 16 × 10 tiles |
| THE WARDEN | 1 | the 64 × 64 large boss | 8 × 8 tiles |
| COLOSSUS | 1 | the 80 × 80 feasibility case | 10 × 10 tiles |

Positions stay **resource-defined**: they are tile coordinates in
`battle.json` and nothing in the runtime knows a formation's shape. No
positional combat mechanic was added.

`HostBattleEnemyFacing.test_every_formation_is_two_dimensional` fails if a
multi-enemy formation ever puts every member on one tile row again, and
`test_no_formation_overlaps_and_every_member_is_on_the_field` checks the
even-alignment, the bounds and the overlap. Targeting indicators and Resonance
marks follow the authored positions because they always did — the cursor
position is emitted per member from the same coordinates.

---

## 3. §4 — the size hierarchy

| class | §4 range (px) | this demonstration | tiles | ink bounds | distinct patterns |
|---|---|---|--:|---|--:|
| small | 16–32 | **GRUB 32 × 32** | 4 × 4 | 30 × 24 | 15 of 16 |
| medium / humanoid boss | 33–48 | **CRAWLER 48 × 48** | 6 × 6 | 45 × 40 | 31 of 36 |
| large | 49–64 | **WARDEN 64 × 64** | 8 × 8 | 64 × 63 | 49 of 64 |
| major — *subject to qualification* | 65–80 | **COLOSSUS 80 × 80** | 10 × 10 | 80 × 79 | 52 of 100 |

**Not upscaled.** Each creature is composed from shapes in continuous
coordinates and rasterised at its own size, so a 64 × 64 design carries
64 × 64 worth of detail. §4 forbids nearest-neighbour upscaling explicitly,
and authoring tile by tile is what made the previous boss read as a rectangle:
the old 4 × 4 WARDEN shared one solid fill tile across its interior.

**The ink bounds are reported next to the declaration because they are a
different number.** A 64 × 64 declaration whose creature only inks a 30 × 28
box in the middle is a 64 × 64 enemy that *looks* small — the item-6 trap by
another route. The compiler refuses an enemy inking less than two thirds of
its longer side.

No copyrighted material was used. The designs are original and provisional.

---

## 4. §4 and §7 — the 80 × 80, and what "simultaneously mapped" means

The 80 × 80 **is supported**, and the measurement is what shows why the
question had to be asked that way.

| | tiles of 128 |
|---|--:|
| shared terrain + interface | 24 |
| + the three shipped sizes | **114** |
| + the 80 × 80 instead | **76** |
| all four at once | **162 — over** |

One 2 KiB background window (MMC3 R0) holds 128 tiles. So **a formation
declares the window it wants**: the compiler packs formations first-fit, emits
`bt_form_chr`, and `bt_load` writes that unit into R0. A single-enemy
encounter never needs the other enemies' tiles mapped, which is exactly what
§7's *simultaneously mapped* capacity is about.

Two mechanisms make it work:

* **the shared terrain and interface tiles occupy the same indices in every
  bank**, so one environment tile map serves every formation;
* **identical 8 × 8 patterns are deduplicated.** Without it the hierarchy
  would need 216 enemy tiles against a 128-tile window; a large creature is
  mostly uniform interior and every enemy's filler is the same tile.

CHR ROM was free — units 20–255 were unallocated — so bank 1 sits at units
20–21, above the sprite region at 16–19. `config/engine-demo.json`'s
`chr_unit_roles` is updated.

**A single formation may not exceed one window**, and the compiler says so by
name rather than overflowing the image.

### The defect this exposed

`bt_formation` walks a (col, row, tile) triple list. It used `(ptr), y` with
`iny`, which reaches **256 bytes**; a 10 × 10 enemy is 100 triples = **301
bytes**. Y wrapped at triple 85 and the loop re-read the structure from its
start, interpreting the count byte and the following triples as coordinates.

Measured on the defective build: **83 of 100 cells correct and 12 stray tiles
on a +33-stride diagonal across the battlefield.** The cursor is now a 16-bit
pointer; the cost is a handful of cycles per tile in **forced blank**, once per
scene load.

**The test that existed passed throughout it.**
`test_every_formation_composites_its_authored_tiles` asserts every enemy cell
is non-backdrop, and the stray writes were non-zero. The new oracle needs no
generated data: every battlefield cell outside the enemies' rectangles must
hold whatever tile its authored code holds elsewhere — a stray write breaks
that mapping. `break_battle_formation_cursor.py` is the control, and its
must-pass half is the old check plus the three formations under 86 triples,
which are completely unaffected.

---

## 5. §5 — a coherent combat surface

**The ground begins at tile row 6, y = 48.** The party's feet are at y = 56,
84, 112 and 140; the old horizon at y = 96 left the top two members standing
in the sky.

| | MEADOW | CAVERN |
|---|---|---|
| rows 0–5 | sky, clouds, treeline, hills | cave roof, walls, stalactites |
| row 6 | the horizon rim | the floor rim |
| rows 7–17 | grass with sparse texture | stone floor with cracks |

Scenery sits **above** the horizon, behind the combat area, so it cannot break
an enemy silhouette or a targeting indicator.
`HostBattleEnemyFacing.test_the_horizon_is_above_every_party_member` and
`EmulatedBattleComposition.test_the_palette_boundary_is_above_the_highest_party_member`
both fail if it is ever lowered under a member's feet — one from the authored
grid, one from the attribute table the ROM wrote.

### The rectangles around the enemies

§5 asked whether they could be eliminated through palette-compatible
compositing. **They are**, and without a per-pair composited tile set:
enemies now stand in the **ground** palette, whose colour 1 is the flat ground
colour in *both* environments.

| index | role | MEADOW | CAVERN |
|--:|---|---|---|
| 0 | **forbidden inside an enemy** | black | black |
| 1 | filler | `$1A` grass | `$00` dark floor |
| 3 | body | `$28` tan | `$27` light orange |
| 2 | accent | `$0A` dark green | `$10` mid grey |

Colour 0 is the shared backdrop at `$3F00` and is **opaque**: a colour-0 pixel
punches a hole in the battlefield rather than showing what is behind it. The
compiler refuses one.

**What remains is the constraint, not an artifact.** A battlefield whose enemy
area was not a flat colour would show the rectangle again.

---

## 6. §6 — the interface corrections

### Cancelling ATTACK

B from target selection now returns **straight to the command list** for
ATTACK, ITEM, DEFEND and FLEE, and to the ability list only for MAGIC and
SKILL — the only two that opened one. It previously set `BT_PHASE_SUBMENU`
unconditionally, so cancelling an ATTACK landed in a list it had never opened
and needed a second B press to escape. The command cursor keeps its selection
through both paths.

### HP *and* MP — and the limitation that remains

The panel showed HP only and `BATTLE_SCENE.md` described that as the design.
§6 required the approved scope restored rather than the document reduced, so:

| field | columns | width |
|---|---|--:|
| name | 15–20 | 6 |
| HP | 22–25 | 4 |
| MP | 27–30 | 4 |

The panel's interior is **sixteen columns**, which that fills exactly. Row 23
is an `HP` / `MP` header — two bare figures side by side are ambiguous — and
the four members take rows 24–27.

> **THE OUTSTANDING LIMITATION, STATED RATHER THAN SMOOTHED OVER.** Party
> state holds HP and MP as 16-bit, 0–65535, and the panel's fields are **four
> digits**. Five would not fit twice beside a name. Because a value too wide
> for its field renders **wrong rather than clipping**, the asset compiler
> **refuses a character whose maximum HP or MP exceeds 9999**, and a name
> longer than six characters. That is a compile-time guarantee instead of a
> runtime clamp, and it *is* a reduction against the 16-bit field. Five-digit
> figures would need a wider panel or two rows per member — and two rows per
> member does not fit: four members from row 23 reaches row 30, which is the
> attribute table.

---

## 7. §7 — the documentation correction

| | covers | how many palettes |
|---|---|---|
| an attribute **BYTE** | **32 × 32 pixels** — 4 × 4 tiles | **four**, one per quadrant |
| an attribute **QUADRANT** | **16 × 16 pixels** — 2 × 2 tiles | **one** |

The four quadrants of a byte are **independently selectable**, so a palette
boundary may fall on **any even tile row or column**.

`BATTLE_SCENE.md` §4 said *"the attribute table is one byte per 16 × 16 pixel
quadrant, so a region boundary that is not on a 4-tile boundary shares a
palette"* and concluded that rows 18 and 22 share quadrants with their
neighbours. **Both halves were wrong** — the same conflation `M1A_ERRATUM.md`
records for the world map — and it is corrected in place, with the erratum
left visible.

The compiler now enforces the real rule: **each 2 × 2 tile quadrant holds one
palette**, derived from the authored grid, naming the offending quadrant if
not. `bt_quadrants` is the one definition the validator and the attribute
emitter share.

**The error message is worded to avoid two phrases**
(`more than one palette`, `must share a palette`) that
`HostWorldValidationRejects` forbids the pipeline from ever emitting, because
M1-A made exactly that claim about a world-map attribute byte where it is
false. Here the claim is about one 16 × 16 quadrant, where it is true — same
hardware, two different-sized regions. The guard stays as it is.

---

## 8. Verification

| | |
|---|--:|
| `HostBattleEnemyFacing` | **13 tests** |
| `HostBattleCommandCursor` | 8 |
| `EmulatedBattleCommandCursor` | 8 |
| `EmulatedBattleComposition` | 7 |
| `EmulatedBattleFormations` | 7 |
| Mesen `world-battle`, authentic | **80 checks, 0 failed** |
| negative controls | **16**, one new |

New coverage this assignment:

* `test_no_formation_writes_a_tile_outside_its_enemies` — the oracle that
  caught the 8-bit cursor, needing no generated data;
* `test_every_repeated_enemy_cell_uses_one_tile_index` — deduplication from
  the ROM's side, both directions;
* `test_each_formation_maps_the_background_bank_it_asked_for` — and it fails
  if every formation ever shares one window, so it cannot mistake a constant
  for a selection;
* `test_the_attribute_table_holds_one_palette_per_quadrant` — **re-derived
  from the `.battlefield` text**, replacing the band rule it used to assume;
* `test_the_palette_boundary_is_above_the_highest_party_member`;
* `test_the_panel_draws_name_hp_and_mp_from_party_state` and
  `test_the_panel_labels_its_two_figures`;
* `test_the_demonstration_set_covers_all_four_sizes`,
  `test_no_enemy_is_adrift_in_a_box_bigger_than_its_artwork`,
  `test_no_formation_needs_more_than_one_background_window`.

**No additional internal RAM was allocated.** No new variable; `bt_form_chr`
is a ROM table and the 16-bit cursor reuses `ptr`. The VRAM queue budget is
unchanged and no M2-E overlay was introduced.

---

## 9. What is NOT claimed

* **The `major` class is not approved.** §4 calls 65–80 *subject to
  qualification*; the 80 × 80 is a feasibility demonstration that works, and
  nothing about its size is an approved decision.
* **The artwork remains provisional.** It establishes no character, setting,
  title or style.
* **The full milestone qualification has not been re-run.** §8 says to stop at
  the artistic review gate, and a gate run against artwork that may change
  would be thrown away. What *has* run is the battle coverage above, the
  Mesen `world-battle` item and the asset compiler's own validation.
* **No release package was regenerated**, deliberately.
