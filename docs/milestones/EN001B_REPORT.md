# EN001-B — the approved Thorn Hare, integrated into the Celestina game

**An ASSET integration. Bank 4, bank 5 and bank 6's code are byte-for-byte
the figures 025-G left, so no engine behaviour is in scope** — which is why
the qualification below is targeted and the engine experiments are not
repeated.

---

## 1. What was integrated, and from where

| | |
|---|---|
| source package | `EN001-A-R2-Thorn-Hare-production` |
| authoritative sources | `thorn_hare.battletiles`, `mask.json` (the package names the mask as the authority, not the sheet) |
| staged into | `game/celestina-demo/resources-ch002c/battle/en001/` |
| native size | **32 × 32**, 4 × 4 tiles |
| cell classes | **2 clear, 2 opaque, 12 partial** — exactly as delivered |
| palette slot | **2**, the ground band — the same slot the placeholder used |
| compiled | `enemy THORN HARE: 32x32 px (4x4 tiles), palette 2, cells 16 = 2 opaque + 12 partial + 2 CLEAR, artwork bounds 32x31 px at (0,0), 52% ink, class small` |

**The artwork is preserved exactly.** `tools/stage_en001_hare.py` reconstructs
the staged sheet's sixteen tiles into a 32 × 32 matrix and compares it against
`mask.json` row by row: **32 of 32 reconstruct**. A single-pixel perturbation
of one tile fails it — measured, and restored.

## 2. The one structural change, and why it was necessary

`battle.json` carries **one** `tile_sheet` key, so an enemy's artwork cannot
come from a second file without a compiler feature — and the directive
authorizes no engine development. `resources-ch002c/battle/field.battletiles`
was a **symlink** into `assets/world/battle/`, so replacing the placeholder
through it would have reached the engine tree and every generic fixture.

The game therefore owns its sheet, as it already owns `battle.json`,
`celestina.battlesprites` and `sprites/`. **A copy is a drift risk, so the
copy is derived and checked:**

* `stage_en001_hare.py` passes every non-enemy tile through **byte for byte**
  from the engine's sheet and replaces only the sixteen at the enemy's grid
  positions.
* The tile **names** do not change, so `battle.json`'s enemy record needs no
  edit, no tile is added or removed, and the CHR arithmetic stays comparable.
* `--check` re-derives the file, and `GameHostEn001HareArtwork` runs it.
* `test_the_game_owned_tile_sheet_differs_only_in_the_enemy_artwork` asserts
  every other tile still equals the engine's — which is what replaces the
  protection the symlink used to give structurally.

**The engine keeps its placeholder**, and that is asserted rather than
assumed: the engine sheet must *not* reconstruct the Hare's mask.

## 3. Naming

**No enemy name is displayed anywhere.** The battle message repertoire is ten
fixed strings (`BT_MSG_CHOOSE` … `BT_MSG_TOGGLE`); nothing renders an enemy's
name, for the Hare or for any other creature. The `name` field is a
build-time identifier — it appears in compiler diagnostics and in the resource
ledger.

So the approved name goes in whole: the enemy is **`THORN HARE`**.

**A formation name IS displayed** — written at column 13 of the message area,
and the compiler bounds it at `BT_NAME_MAX = 10`. `FOUR THORN HARES` is 16
characters and is refused; the formation reads **`FOUR HARES`**, which is the
count-plus-creature form the other three formations use. `THORN HARE` is
exactly 10 and would fit, but as a formation name it would lose the count.

## 4. What was retained

| | |
|---|---|
| combat statistics | **unchanged** — hp 18, attack 9, defense 4, agility 7, magic 0, resistance 2, luck 3 |
| behaviour class | **unchanged** — `aggressive` |
| formation placement | **unchanged** — four members at the same tile coordinates |
| palette | **unchanged** — slot 2, and the authored codes match the manifest's approved `MEADOW 0F 1A 0A 28` / `CAVERN 0F 00 10 27` |
| engine tree | **untouched** |
| every other Celestina asset | **untouched** |

No new ability, palette, animation system or balance decision.

## 5. Resource ledger

| segment | 025-G | EN001-B | delta |
|---|---|---|---|
| BANK04 | 3,901 | **3,901** | **0** |
| BANK05 | 4,959 | **4,959** | **0** |
| BTRES (bank 6) | 3,805 | **3,805** | **0** |
| CHR image | 262,144 | **262,144** | **0** |
| background CHR banks | 3 | **3** | **0** |
| composited patterns | 353 | **349** | **−4** |

**No allocation of any kind.** The Hare occupies the same sixteen named cells
the placeholder did and composites to four *fewer* distinct patterns, so the
background banks' occupancy moved only within its existing windows:
bank 0 122/128 (unchanged), bank 1 109 → 108, bank 2 118 → 119.

Per-scene VRAM writes are **identical**: MEADOW/FOUR HARES and
CAVERN/FOUR HARES each write **56 of 64 cells**, exactly as the placeholder's
formation did, and each creature occupies **14 cells** — so a blank pass
costs 14 + `Q_CMD_HEADER` = 18 bytes and a repaint the same, unchanged and far
inside the 84-byte budget.

## 6. Qualification

The directive's ten points. Figures are from executed runs only.

| # | point | oracle | result |
|---|---|---|---|
| 1 | rendering in Meadow and Cavern | `test_four_hares_composite_completely_in_both_environments` — every composited cell read from the nametable, against the **game's own** generated tables | PASS, both |
| 2 | multiple instances | same test — four, in both environments | PASS |
| 3 | targeting and attack reactions | `test_a_struck_hare_leaves_the_screen_and_comes_back` | PASS |
| 4 | single-target and group damage reactions | that test plus `test_every_hare_a_group_ability_strikes_reacts` | PASS, every struck Hare blanks and returns |
| 5 | defeat and background restoration | `test_a_defeated_hares_artwork_is_restored_not_left_blanked` | PASS |
| 6 | CHR consumption and palette compatibility | `test_the_chr_cost_did_not_grow`, `test_the_environment_palettes_are_the_approved_ones`, `test_the_cell_classes_are_the_delivered_ones` | PASS |
| 7 | VRAM queue and frame timing | `test_the_paint_costs_no_more_than_the_placeholder_did` (compiled arithmetic) and `test_a_battle_with_reactions_refuses_nothing_and_misses_no_deadline` (`wtext_refused`, `wtext_bad`, `missed_count` — the engine's own counters) | PASS, all three counters unmoved |
| 8 | the corrected ability-cost display | `test_the_ability_cost_display_is_unaffected` — read from the game ROM's nametable against the game's own cost table | PASS |
| 9 | game regression | the whole game suite | **79 / 79** |
| 10 | byte-identical reproducible builds | a complete second build, compared | **identical** |

**The oracles read the GAME's generated tables, not the engine's.** Since
EN001-B the two trees' enemy artwork differs, so reading `build/generated`
would compare the game ROM against the engine's composited tiles and report a
correct integration as broken. `support.battle_scene_tables`,
`ability_tables`, `ability_cost_tiles` and `battle_scene_chr` now take the
directory; engine suites leave it unset and read what they always did.

### What point 5 can and cannot mean

**No defeat presentation exists** — victory and defeat are deferred, and
nothing erases a dead combatant's artwork, so a defeated Thorn Hare stays on
screen. That is inherited behaviour and not this integration's subject.

What *is* this integration's subject is the failure mode new artwork could
introduce: a creature struck down on its **last** hit has its cells blanked by
the reaction, and if the restore did not run its negative space would be left
in the battlefield permanently. The test defeats one and requires its cells to
hold the composited tile afterwards.

### Three inherited oracles stated pre-EN001-B premises

All three described the boundary this change was directed to move, and each is
now stricter about what EN001-B is *allowed* to change rather than merely
wider:

* `test_the_other_sheets_and_field_resources_are_symlinks` — `field.battletiles`
  left the list, and a new test asserts the game-owned copy is derived from
  the engine's tile for tile.
* `test_only_game_owned_keys_changed_in_the_battle_configuration` — the enemy
  roster is matched by **position** now, with exactly one rename permitted and
  named; the formation comparison normalises the member reference so it stays
  about **placement**.
* `test_only_slot_zero_battle_chr_and_palette_differ_from_ch001d` — a sixth
  intended region, bounded by symbol and by the generated tables' own declared
  lengths: the scene tile lists, the formation name string and the background
  CHR windows. It went from **1,809 unexplained bytes to 0**, via 4 — and
  those 4 were the formation name, which is how the displayed-name question
  got answered.

One of my own new tests also caught a real subtlety: requiring all sixteen
enemy tiles to differ failed on `gru00`, which is all-transparent in **both**
artworks. The claim is about the block; its exact content is the mask
comparison's.
