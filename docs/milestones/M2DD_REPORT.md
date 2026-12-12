# 020-D — battlefield compositing and numeric readability

**Assignment 020-D, baseline `7c2e2c8`.** Two corrections from the Executive's
artistic review: real compositing of enemy artwork over the battlefield, and
numeric fields that read as numbers.

**This stops at the artistic review gate.** §6 is explicit: the full milestone
qualification is not run and the formal `release-m2d/` package is not
regenerated until the corrections are approved. The review material is
`evidence/m2d-art-review/`.

---

## 1. What was approved and left alone

The Executive approved the 32 × 32 grubs and their formation, the 48 × 48
mixed formation, the 64 × 64 Warden, the 80 × 80 Colossus appearance, both
environments' direction, and command navigation and cancellation. **None of
those changed.** No enemy was resized or redesigned; the four pixel grids are
byte-identical apart from their *mask*, which is additive.

---

## 2. §3 — compositing, and why colour matching could never work

020-C matched each enemy's filler colour to a flat ground colour. The
Executive confirmed the visible rectangles remain a material artistic defect,
and the diagnosis is exact: **a matched colour hides the rectangle only where
the ground is uniformly that one colour, and erases every texture, scenery
edge and horizon rim inside the enemy's bounding box.** 020-D §3 names the
failure in one line — "do not simulate transparency merely by replacing
surrounding textures with a uniform color" — and that is precisely what the
previous approach did.

### The architecture, as §3 preferred it

| §3 asked for | what was built |
|---|---|
| explicit enemy artwork transparency masks | `.` in a `.battletiles` row is `BT_TRANSPARENT`. Only enemy tiles may use it; the compiler refuses it anywhere else, because nothing is behind a terrain tile and a `.` there would encode as the opaque backdrop |
| offline composition of enemy and environment tiles | `bt_composite` in the asset compiler. Per pixel: the battlefield's own pixel where the mask is clear, the enemy's where it is not |
| deduplication of resulting CHR tiles | identical 16-byte patterns are interned once per bank |
| environment- and formation-specific CHR allocation | the allocation unit is now a **(environment, formation) pair** — a SCENE. `bt_scene_chr` gives each the CHR unit it needs in R0 |
| ROM-backed composition data | `bt_scene_tiles_<env>_<form>`, a (col, row, tile) triple list per scene. Nothing is composed at run time |

### Three kinds of cell, and only one costs anything

| cell | tiles | VRAM writes | what shows |
|---|--:|--:|---|
| **clear** — every pixel transparent | 0 | **0** | the battlefield, untouched |
| **opaque** — no pixel transparent | 1, shared across environments | 1 | the creature |
| **partial** | 1 per (enemy cell, battlefield tile) pair | 1 | the creature with terrain around it |

A clear cell is **absent from the triple list entirely**, so the corners of a
large creature's bounding box cost nothing and their terrain is not even
rewritten. That is what makes compositing affordable.

### The palette constraint — §3 asked for it to be reported

An attribute quadrant gives one palette to 16 × 16 pixels, so a composite must
be drawable in a single four-colour palette.

> **It always is, and that is enforced rather than lucky.** `validate_battle`
> already refuses an enemy unless **every 2 × 2-tile quadrant it covers is
> already its own palette, in every environment**. Both sides of a composite
> are therefore colour indices into the same four entries, so a composite can
> never need a fifth colour. An enemy that crossed a palette boundary is a
> **build error**, not a rendering artifact.

No bounded solution is needed because the constraint is not reached. What
*would* reach it is an enemy spanning the sky/ground boundary, and the
compiler names the quadrant and refuses.

### What is NOT used

§4 forbids CHR-RAM, runtime image compositing, additional framebuffers and the
M2-E overlay. None is used: every composite is in CHR ROM, decided at build
time, and the runtime writes tile indices exactly as it did before.

---

## 3. §2 — numeric presentation

`0048` became `  48`.

| §2 required | how |
|---|---|
| fixed-width, right-aligned fields | `wtext_decr`, four digits |
| leading unused positions filled with spaces | the font's space glyph, not tile 0 — a test distinguishes them, because an untouched field and a written one would otherwise look identical |
| zero displayed as a single zero | the blanking stops one short of the units place |
| no stale digits after a value decreases | the field is written **whole** every time: 1000 → 999 writes `' 999'` over it |
| correct four-digit boundary rendering | 9999 and 1000 are pinned |
| existing text-renderer behaviour preserved for other callers | `wtext_dec`, `wtext_dec8` and `wtext_dec16` are **unchanged**. The conversion was factored into `wtext_digits` and `wtext_dec` is now `jsr wtext_digits` / `jmp wtext_emit` — bit-for-bit what it was |

### The eight-character roster name, which §2 asked us to investigate

**Restored.** 020-C spent two of the panel's sixteen interior columns on
separators between the fields and could therefore afford only six characters
of name. Right-aligned figures put the whitespace *inside* the number instead,
so the layout is now exactly `8 + 4 + 4 = 16`:

| field | columns | width |
|---|---|--:|
| name | 15–22 | **8** |
| HP | 23–26 | 4 |
| MP | 27–30 | 4 |

`BT_PANEL_NAME_MAX` equals `PTY_NAME_MAX`, and
`HostBattlePanelMirror.test_the_name_field_is_the_full_roster_contract` fails
if the panel ever narrows it again. **The six-character restriction is gone
and was not established as an engine limitation.**

> **THE REMAINING LIMITATION, STATED.** The figures are **four digits**. Party
> state holds HP and MP as 16-bit, 0–65535; five digits would need 18 of the
> panel's 16 columns. Because a value too wide for its field renders *wrong*
> rather than clipping, the asset compiler **refuses a character whose maximum
> HP or MP exceeds 9999**. That is a compile-time guarantee rather than a
> runtime clamp, and it *is* a reduction against the stored range.
> Five-digit figures would need a wider panel or two rows per member — and two
> rows per member does not fit, because four members from row 23 reaches row
> 30, which is the attribute table.

---

## 4. A defect found on the way, and the test mirror that caused it

`support`'s panel-column constants kept 020-C's values after the ROM moved to
020-D's layout. The numeric test therefore read **one column left of the HP
field** and reported leading-zero suppression as broken while the panel was
perfectly correct — twenty minutes spent in the wrong half of the system.

`HostBattlePanelMirror` now pins every `BT_PANEL_*` constant in `support`
against `src/world/world.inc`, and checks that the three fields fill the
panel's sixteen interior columns exactly.

**A third, and it was mine rather than the code's.** After adding
`BT_BANK_RESERVE` I ran `make world-assets` and then the emulated suite
**without `make world` in between**, so the tests ran against a ROM whose
scene-to-bank assignment predated the change. The symptom was arithmetic that
could not be wrong: the generated table said CAVERN/COLOSSUS wanted CHR unit
20, the listing showed the multiply emitting `adc #04`, and the ROM behaved as
though the multiplier were 3. Twenty minutes went into the adder. CLAUDE.md
already states the rule — *serialise builds against verification runs* — and
the corollary worth adding is that **regenerating assets is a build**: the
generated tables and the linked ROM must be re-made together, because a test
that compares one against the other is otherwise comparing two different
builds.

**A second one, in a test helper.** `support.battle_tile_patterns()` filtered
pixel rows with `set(t) <= set("0123")`, so every *transparent* row of an
enemy tile was silently **dropped** and the remaining rows shifted up. A mask
lookup then returned the wrong pixel, and the symptom was the compositing test
failing against a correct ROM. Both of these are the same shape: a test's
model of the data drifting from the data.

---

## 5. Verification

### §5's named items

| item | where |
|---|---|
| leading-zero suppression | `EmulatedBattleNumericFields` — 7 tests, reading the **glyphs the panel drew** |
| zero and maximum display values | `test_zero_shows_one_zero_and_not_an_empty_field`, `test_the_four_digit_boundary_still_renders` |
| clearing stale digits | `test_no_stale_digit_survives_a_value_shrinking`, four before/after pairs |
| preservation of underlying textures in transparent enemy regions | `test_the_terrain_survives_under_every_transparent_pixel` — **rendered pixels** |
| palette-quadrant compatibility | `EmulatedBattleComposition.test_the_attribute_table_holds_one_palette_per_quadrant`, re-derived from the `.battlefield` text; and the compiler's own per-quadrant refusal |
| enemy artwork preservation | the same rendered-pixel test asserts every **opaque** pixel is the enemy's own colour |
| CHR bank capacity | `test_no_scene_needs_more_than_one_background_window`, `test_the_composite_preserves_the_tile_behind_the_mask` |
| formation switching and damage reactions | `EmulatedBattleFormations`, `EmulatedBattleInterface` |

### The rendered-pixel oracle, and what it is

`support.render_background_colours` rasterises the PPU background over a pixel
rectangle from the three things the hardware reads: the nametable, the
attribute table, and the pattern table **through the live mapper banking**. It
returns actual `$3F00` palette values, so two different palette entries
holding the same colour are the same pixel — which is the distinction that
made 020-C's enemies invisible.

**It is a software rasterisation of PPU state, not an emulator's video
output.** It models no sprites, no scroll and no mid-frame register change.
For this subject those are not approximations: the battle scene has zero
scroll and its enemies are background tiles. The independent emulator's actual
video output is the review package's screenshots.

Measured on the shipped build: **15,770 transparent pixels and 22,118 opaque
pixels examined across all eight scenes**, and **2,315 of the transparent ones
sit over terrain that differs from its own first pixel** — the texture. Every
one of those 2,315 is wrong under a flat filler.

### §5's textured-background regression

Two things, together:

1. **Texture was added under the enemy footprints.** Grass tufts and floor
   cracks are now authored *inside* the creatures' bounding boxes in both
   environments, deliberately, so the preservation is large and visible rather
   than incidental. The rendered-pixel test asserts the textured count exceeds
   200 and **fails if the battlefields ever become too flat under the enemies
   to tell the two approaches apart** — a fixture that cannot discriminate is
   the failure mode this project keeps finding.
2. **`tools/break_battle_flat_filler.py`**, the seventeenth negative control.
   It restores 020-C's flat filler in `bt_composite`.

> **THE CONTROL'S MUST-PASS HALF IS THE SHARPEST LESSON SO FAR.** With the
> flat filler restored, **every tile index is still correct and in the right
> place**, so `test_no_formation_writes_a_tile_outside_its_enemies` and
> `test_every_formation_composites_its_authored_tiles` both pass completely.
> Only rendered pixels see the defect. That is exactly why §5 required
> rendered-pixel evidence and not nametable indices or internal state.

---

## 6. Resources — §4

### Internal RAM — unchanged

| | |
|---|--:|
| BSS | **686** bytes |
| free | **428** |
| M1-D.0 reservation drawn | **97 of 124** authorised |
| remaining reservation | **415** |
| unreserved surplus | **13**, untouched |
| `resource_report.py` verdict | **HELD** |

**No additional internal RAM was allocated.** The 16-byte battle scene
allocation and the 13-byte protected surplus are both intact. `bt_scene_chr`
and the scene tile lists are ROM tables; `wtext_decr` reuses the scratch bytes
`wtext_digits` already owned; `bt_scene_index` uses `tmp6`.

### PRG

| segment | bytes | of |
|---|--:|--:|
| `BANK04` — the battle scene body and its scene tables | **5,468** | 8,192 |
| `WORLD` / `WORLDRO` (bank 62) | 6,541 / 328 | |
| `WORLD2` / `WORLDRO2` (bank 63) | 2,475 / 183 | |
| total used | 23,125 | |

`BANK04` grew from 3,868 to **5,468** because the tile lists are now per
(environment, formation): eight lists instead of four, and each carries a
triple per non-clear cell. 2,724 bytes of the switchable bank remain.

### CHR, and the figure that binds

| | |
|---|--:|
| background banks | **3**, at CHR units 14–15, 20–21 and 22–23 |
| background CHR consumed | **6,144 bytes** (3 × 2 KiB) |
| sprite CHR | 4,096 bytes, units 16–19 |
| composited patterns the compiler built | **353** |
| **simultaneously mapped tiles — the figure that binds** | **≤ 122 of 128** |

One 2 KiB window is 128 tiles and only one is mapped at a time, so what binds
is a single scene's composited tiles plus the 24 shared terrain and interface
tiles. The fullest bank is **122 of 128 (95.3%)**.

**The packer leaves a reserve.** First-fit filled one window to exactly 128 of
128 — legal and brittle, since the next tuft of grass authored under an enemy
would have failed the build. `BT_BANK_RESERVE` holds six tiles back when
packing a *second* scene into a bank; a single scene may still use the whole
window. CHR ROM is cheap: 2 KiB per bank against 234 unallocated units.

### The 80 × 80 Colossus, qualified in both environments — §4

| scene | bank | CHR unit | composited tiles | mapped | VRAM writes |
|---|--:|--:|--:|--:|--:|
| MEADOW / COLOSSUS | 1 | 20 | 90 | 109 of 128 | 90 of 100 cells |
| CAVERN / COLOSSUS | 1 | 20 | 90 | 109 of 128 | 90 of 100 cells |

Ten of its hundred cells are entirely transparent and cost **nothing** — no
tile and no VRAM write. Both scenes are captured in the review package.

## 7. What is NOT claimed

* **No full milestone qualification was run**, and no release package was
  regenerated — §6 defers both.
* **The `major` 65–80 px class is not approved**; it is *subject to
  qualification* and the 80 × 80 is a demonstration that it works.
* **The artwork remains provisional.**
* **The rendered-pixel oracle is a rasterisation of PPU state**, not video
  output. Said plainly above, and it must not be quoted as the latter.
