# The battle scene

**The living description of the M2-D battle scene.** Published for assignment
020 §4 and §13.

The approved design is `docs/design/BATTLE_SYSTEM_DESIGN.md`. **That document
is the design; this one is the status.**

**NO MECHANIC IS IMPLEMENTED.** §14 excludes turns, initiative, damage, enemy
AI, magic, skills, Resonance execution, status processing, rewards, encounter
scheduling and saving. What exists is a scene with presentation, animation
playback and a navigable interface.

---

## 1. Why a separate scene, and what "separate" means

§4: the battle scene **must not run concurrently with exploration
simulation**. It is not a mode flag inside the exploration loop; it is a
different loop, and exploration's per-frame work does not run at all while it
is on screen.

| Suspended during battle | Because |
|---|---|
| `player_update` | no exploration movement, and no partial step can advance |
| `ent_update_all` / NPC behaviour | nothing to move, and no interaction can fire |
| `camera_update` | the battle scene does not scroll |
| `stream_update` | **the critical one**: the streamer owns `$2000-$23BF` and would overwrite the battlefield |
| `water_tick` | it writes MMC3 R0, which the battle scene needs for its own CHR |
| `interact_update` | it runs inside `player_update`, so suspending that suspends it |

**The streamer is why this cannot be a mode flag.** `stream_column` and
`stream_row` queue VRAM writes into nametable 0 from the loaded map, and a
single crossing would punch exploration terrain through the battlefield. The
battle loop simply never calls them, which is stronger than any guard.

---

## 2. Where the code lives

**The scene body is in a switchable bank and is entered through the qualified
far-call convention** — §4, and `BANKED_EXECUTION.md` is the ABI.

| | Bank | Why |
|---|---|---|
| the battle scene body | **switchable, `BATTLE_BANK`** | §4: "place substantial battle-specific execution and resources in appropriate switchable banks" |
| the entry/exit trampoline and return logic | **fixed, bank 63** | it has to run while the bank is being changed |
| battlefield and enemy background data | **switchable** | large, read through a window, never executed |
| shared services — queue, OAM, text, party, mapper, fade | **fixed, 62/63** | §4: "preserve shared runtime services" |

### One far call per frame, and no nesting

§4 forbids nested far calls and `BANKED_EXECUTION.md` records that nesting is
**designed safe and not qualified**. So:

* the battle loop makes **exactly one** far call per frame, at the scene
  level;
* the scene body calls fixed-bank services with an **ordinary `jsr`**, which
  is legal and costs nothing extra — banks 62 and 63 are always mapped;
* **the scene body never calls `far_call`**, and a host test asserts it names
  no far-call symbol.

**Window A holds the battle bank while battle code runs, so the exploration
tileset is not addressable there.** That is safe only because exploration is
suspended — `column_metatile`, `row_metatile`, `world_palette_at` and
`player_terrain_at` all read the tileset through window A, and
`BANKED_EXECUTION.md` records that swapping it under them returns garbage.
It is also why the far call is made at the top of the battle loop and not
from inside any engine service.

### The NMI is unaffected, and must stay so

The handler runs entirely from fixed bank 63, reads no resource through
either window, and writes no mapper register (invariant 3). So an NMI during
banked battle execution is harmless, exactly as M2-A qualified it — 99 NMIs
during banked execution, 7 inside the switch sequence, 0 failures.

---

## 3. Entry and return

### Entry

Entry is by a **deliberate demonstration gesture** (§5), not the production
encounter scheduler, which §5 excludes.

**Entry occurs only at a completed movement step.** §5 requires it, and the
condition is `player_step == 0` — the same boundary `interact_update` uses,
and for the same reason: a partially completed step has a committed source
metatile and an uncommitted destination, and suspending exploration there
would leave the player between tiles on return.

The approved **B2 twelve-frame palette fade** is the presentation baseline
(§5). The ramp `1,1,1,1,2,2,2,2,3,3,4,4` is owner-approved and locked;
`HostApprovedFadeRamp` holds it and M2-D does not touch it.

### THE DIRECT-LOAD PATH MUST BE AT FULL BRIGHTNESS BEFORE IT LOADS

**This was M2-D's blocking defect, and it shipped a black screen past a
passing qualification.**

`load_scene` installs the destination's palettes through
`world_load_palettes` and `ms_load_sprite_palette`, and **both apply
`fade_colour`**. So the brightness state at the moment of the load decides
what is installed — and `main_loop` cleared `fade_level` **after** the load,
not before.

A **walked** transition is fine: it fades out, loads dark *deliberately*, and
fades in. A **direct** load following a `fade_out` is not: the palettes go in
black, and clearing the variable afterwards changes the variable without
rewriting the PPU.

> **If a scene load takes the no-fade path, the brightness state must already
> be full brightness when the scene's palettes are installed.**

Measured on `8f781b9`: `load_scene` entered at `fade_level` 4, both palette
loaders ran at 4, the returned background palette was **all `$0F`**, and
`ppu_mask` was 28 with 24 live sprites over a correct nametable. **Every
logical return assertion passed**, and the shipped
`world-battle-battle-returned.png` was 256 × 240 with **exactly one distinct
colour**.

**The battle exit is the only thing that reaches it** — it is the one
producer of "`fade_out`, then a direct load" — but the flaw is in the
direct-load path, so that is where it is corrected: `fade_level = 0` moved to
**before** `load_scene`, and the post-load clear removed as redundant.

### THE RAMP IS SHARED AND THE PALETTE SOURCE IS NOT

**`fade_in` cannot be used to fade a battle up.** It walks the approved ramp
calling `fade_apply`, which reads `world_palettes` and
`player_sprite_palette` — the loaded **map's** palettes and the overworld
character's. A battle has neither, so calling it after composing a battle
scene replaced every battle palette with the overworld's: measured, the
battle background palette came back **byte-identical to exploration's** and
the interface text rendered orange instead of white. The composition was
right and the colours were the previous scene's.

**AND THE EXIT HAD THE MIRROR OF THE SAME DEFECT.** `battle_enter` used the
generic `fade_out` on the way out, which wrote darkened **exploration**
palettes over the still-visible battlefield. Measured: on the first frame of
the exit fade, background palette 1 went from the battle's `0F 21 30 18` to
`0F 0F 01 21` — exploration's `0F 01 11 31` darkened one step. The
battlefield visibly changed colour as it began to darken. `battle_fade_out`
now mirrors `battle_fade_in`. **Entry's `fade_out` is correct and stays**,
because exploration is on screen there and the map's palettes are the right
source.

So `battle_fade_in` walks **`fade_seq` itself** — the same table, exported
rather than copied, because a second copy of an owner-approved presentation
constant is what `HostApprovedFadeRamp` exists to prevent — and far-calls
`bt_fade_apply`, which re-applies the **battle's** palettes through
`fade_colour` and the budgeted queue gate. It borrows `fade_buf`, fade.s's
four-byte staging buffer, which is safe because exploration's fade cannot be
running while a battle is; §10 authorises no new RAM for a staging buffer.

**Cost: 60 of the 84-byte queue budget per ramp step** — four background
commands of four bytes and four sprite commands of three — and a fade frame
queues nothing else.

### Return — and it needs NO new RAM

**The battle scene does not modify any exploration variable**, so
`demo_map`, `player_mt_x`, `player_mt_y` and `player_dir` are still intact
when it exits. Return therefore reuses the **qualified transition arrival
path** rather than inventing a restoration mechanism:

1. copy the live `player_mt_x` / `player_mt_y` / `player_dir` into
   `entry_mt_x` / `entry_mt_y` / `entry_dir`;
2. set `entry_valid`;
3. request a scene load.

`load_scene` → `player_init` consumes `entry_valid` and places the player
exactly there; `camera_init` then **derives** the camera from the player, so
the camera is correct without being saved. `player_init` also **arms
`trans_sup_*`** at the arrival tile, which is the transition suppression §5
asks about — **it comes free from reusing the arrival path**, and without it
returning onto a tile that happens to be a transition trigger would fire it
immediately.

| §5 requires preserved | How |
|---|---|
| map identity | `demo_map` is never written by the battle scene |
| player tile position | live variables, replayed through `entry_mt_x/y` |
| player facing | `entry_dir` |
| **correct camera position** | **derived** by `camera_init` from the player |
| persistent party state | the battle scene never calls `party_put`; a host test forbids it |
| transition suppression | **armed by `player_init`** at the arrival tile |
| interaction suppression | `player_init` clears `player_step`, pose and buffered direction; `act_pending` is cleared on entry |

### NPC restoration semantics — investigated, and NOT silently changed

§5 requires this be explicit, and the honest answer has a consequence:

> **Returning from battle re-instantiates every NPC from the map's authored
> records, at its authored tile.** A pacer that had wandered three metatiles
> from its origin is back at its origin.

That is **exactly what a map transition already does** — `load_scene` →
`world_load_map` → `npc_spawn_all` — so it introduces no behaviour the engine
did not already have, and it is why return reuses that path rather than a new
one. It is nonetheless **observable**, so it is recorded here rather than left
for someone to find:

* **no NPC is duplicated**: the entity table is rebuilt, not appended to, and
  an emulated test asserts the population after return equals
  `map_npc_count`;
* **no interaction fires twice**: `act_pending` is cleared on entry and
  `player_init` clears the step state, so no buffered press survives;
* **a pacer's position is not preserved**, and preserving it would mean
  storing per-NPC state across a battle — new RAM, and a behaviour change
  rather than a restoration.

---

## 4. Screen composition

256 × 240 pixels, 32 × 30 tiles, **tile-aligned throughout**. Nametable 0
only; the battle scene does not scroll, so no ring and no second nametable.

```
 tile rows   0 .. 17   BATTLEFIELD           enemies left, party right
 tile row   18         separator
 tile rows  19 .. 21   MESSAGE AREA          one 28-character line
 tile rows  22 .. 29   COMMAND (left)  |  PARTY STATUS (right)
                       cols 0..13      |  cols 14..31
```

| Region | Tiles | Contents |
|---|---|---|
| battlefield | rows 0–17 | environment background, enemy artwork (background tiles) |
| message | rows 19–21 | demonstration feedback, ≤ 28 characters |
| command menu | rows 22–29, col 1 cursor, cols 2–12 labels | ATTACK, MAGIC, SKILL, DEFEND, ITEM, FLEE |
| party status | rows 22–29, cols 15–31 | **one row per member**: `NAME` then the HP figure |

**Party and enemy sprites live over the battlefield region**; the two
interface regions are **background tiles only**, so no interface text can be
lost to a sprite-per-scanline limit.

### The command cursor, and why it is a background glyph

**The Executive's playtest found there was no visible selection at all:**
"there is no cursor telling me my current selection." `BT_F_CURSOR` was
defined in `world.inc` and set by `bt_input`'s `redraw_cursor` on every move,
and **nothing ever read it** — so the menu navigated perfectly and invisibly.
`bt_cmd` was always correct, which is why `EmulatedBattleInterface`'s
navigation tests and two Mesen checks that read it passed throughout.

`bt_cursor_draw` writes a **`>` at column 1** of the command panel, one row
per command, derived from `bt_cmd` alone:

| | |
|---|---|
| where | column 1 — the panel border is column 0 and the labels start at column 2 |
| what | `>` on the selected row, a space on the other five |
| when | once in `bt_static_text`, and on any frame `BT_F_CURSOR` is set |
| cost | **six one-character writes = 30 of the 84-byte queue budget**, and only on a frame where the selection moved |
| RAM | **none.** The selection is already in `bt_cmd` |

**Why the whole column, every time.** Erasing only the previous row needs the
previous row remembered, and a remembered row can disagree with `bt_cmd` —
which is the stale-marker failure mode exactly. Rewriting all six from
`bt_cmd` makes a stale cursor *unrepresentable*.

**Why a background glyph rather than a sprite.** The acting-character arrow,
the targeting indicator and the Resonance mark are **all sprites**, so a
background character is unmistakably a different kind of thing from every one
of them. It also costs no sprite, so §5's 64-sprite budget and the
eight-per-scanline limit are untouched, and it cannot flicker.

**It does not change with the battlefield.** The command panel is background
palette 3, which is identical in MEADOW and CAVERN — and the Mesen item reads
the glyph out of the nametable in both rather than taking that on trust.

### Why the interface is at the bottom, and tile-aligned

The attribute table is one byte per 16 × 16 pixel quadrant, so a region
boundary that is not on a **4-tile** boundary shares a palette between the
battlefield and the interface. Rows 18 and 22 are both multiples of 2 but the
*attribute* rows are 4 tiles tall, so the boundaries that matter are rows 0,
4, 8, 12, 16, 20, 24, 28. **Row 18 and row 22 are not attribute boundaries**,
which means:

* the separator at row 18 shares its attribute row with battlefield rows
  16–17 and message row 19;
* the interface top at row 22 shares with message rows 20–21.

That is accounted for rather than avoided: the shared quadrants are authored
with a palette that suits **both** neighbours. §6 requires attribute-quadrant
boundaries be qualified and `M2D_REPORT.md` carries the measurement.

### Numeric field widths

Party state holds HP and MP as **16-bit, 0–65535** (`PARTY_STATE.md` §5), and
`wtext_dec16` prints **five digits with leading zeros**.

**ONE ROW PER MEMBER, AND TWO ROWS PER MEMBER DOES NOT FIT.** The panel's
interior is rows 23–28, six rows; four members at two rows each needs 23–30,
and **row 30 is the attribute table**. `wtext_check` refused slot 3's second
line as a caller bug — correctly — and the symptom was `wtext_bad` = 2 with
the last member's figures missing. So:

| | |
|---|--:|
| name, 8 characters | column 16 |
| HP figure, 5 digits | column 25 → **30 of 32** |
| rows used, four members | 23–26 of the 23–28 interior |

Two writes per row, because the two fields are not adjacent. **Every
supported value fits without truncation, overlap or attribute corruption** —
the authored 999-HP character exercises the wide case and a 65535 boundary
test the extreme.

---

## 5. Character rendering

| | |
|---|---|
| overworld | **16 × 16**, four hardware sprites — **unchanged**, and a test asserts it |
| battle | **16 × 24**, **six** hardware sprites, 2 wide × 3 tall |
| maximum party | **four**, so **24 sprites** for the party |
| **character designs** | **four distinct silhouettes**, one authored sheet per party **slot** |
| sprite CHR | **240 pose tiles + 3 icons**, CHR units 14+2..+5 through **R2–R5** |

### Four designs, not four palettes

The first version of this milestone shared one silhouette and distinguished
the four members by **sprite palette alone**. §7 asks for four *visually
distinguishable* characters and the architect required genuine designs before
the owner-validation package, so each party slot now has its own authored
sheet:

| Slot | Design | What distinguishes the silhouette |
|---|---|---|
| 0 | ROWAN | a rounded hood and a cloak that widens at the hem |
| 1 | SABLE | a conical hat, and the staff line down the left edge |
| 2 | BRIAR | a crested helmet, wide pauldrons, heavy boots |
| 3 | WREN | a streaming ponytail to the right, the bow on the left |

**Every sheet must carry the same ten poses in the same order**, because
`BT_POSE_*` names an *index* — a sheet that renamed or reordered one would
silently make `BT_POSE_ATTACK` mean something else for that character. The
compiler refuses it.

**The design follows the SLOT, not `pty_id`.** The sheets are authored in slot
order, so a party occupying slots 0 and 3 shows designs 0 and 3. The
character's overworld sprite reference in `PARTY_STATE.md` is deliberately
not reused for this.

**240 tiles is the whole sprite pattern table**, which is why the scene maps
**four** CHR units through R2–R5 rather than one. A tile index of 0..242
addresses straight through the 4 KiB.

A new `ms_draw_16x24_at` joins `metasprite.s` — the **same** module, the same
`ms_count` cursor, the same `ms_end` parking and the same `oam_dirty`
publication. §4 requires reusing that infrastructure and §10 forbids a second
OAM buffer.

### The sprite budget, and why enemies are background tiles

64 hardware sprites total.

| | sprites |
|---|--:|
| four party members at 16 × 24 | **24** |
| the active-character indicator | 1–2 |
| the targeting indicator | 1–2 |
| a Resonance mark | 1–2 |
| **sub-total** | **≈ 30** |
| **remaining** | **≈ 34** |

**Enemies are rendered as background tiles** (§8), which is what makes the
budget work: four enemies as sprites would need 24 more and a large boss far
more than that. It also means an enemy can be larger than any sprite
arrangement allows.

#### What a background enemy costs instead: no transparency, and a colour it must avoid

An enemy is a **rectangle** of background tiles composited into the
battlefield, so every cell of that rectangle shows *something*. There is no
transparency, and two consequences follow that the first version of the
artwork got wrong in both directions:

* **Colour 0 is the shared backdrop at `$3F00`, which is black.** A colour-0
  pixel inside an enemy does not show the sky behind it — it punches a black
  hole in it.
* **An enemy must sit in a band whose palette is its own** (the compiler
  enforces it), and in MEADOW that palette's **colour 1 is the sky**. The
  first artwork drew its bodies in colour 1 and its surroundings in colour 0,
  so the creatures were **invisible against the sky and their negative space
  was a black rectangle with two white eye dots in it**. That is what the
  Executive was reading as a front-facing face, and reorienting the
  silhouettes alone would not have changed it.

The contract is therefore: **colour 1 is the filler** — matching the MEADOW
sky exactly and the CAVERN wall closely — and the creature is drawn in
**colours 3 and 2**, which differ from the background in both environments.
`field.battletiles` states it at the site and `HostBattleEnemyFacing` asserts
it, including that no enemy uses colour 0 at all.

**The residual artifact is the CAVERN filler.** There, palette 1's colour 1
is a dark brown against a black field, so each enemy carries a faint box.
That is a palette-layout decision rather than a defect, and it is recorded as
a limitation.

#### The boss is 32 × 32 pixels, and six documents said double that

A `tiles` entry is **one 8 × 8 tile**, so the four-by-four WARDEN is
**32 × 32 pixels** — a quarter of the area the `64 × 64` figure claimed. The
figure was wrong in `battle.json`, `field.battletiles`, `M2D_REPORT.md`,
`M2D_HANDOFF.md`, `CLAUDE.md` and the validation package. Nothing computed
from it, so nothing behaved incorrectly; what it did was make the Executive's
"the boss actually feels small" read as a judgement call when it was an
accurate observation about a figure that was wrong. **No dimensional change
has been made** — the mass was redistributed inside the same box — and
`HostBattleEnemyFacing` now pins the pixel dimensions so the arithmetic
cannot drift again.

**Eight sprites per scanline is the hardware limit.** Four 16-pixel-wide
party members on the same scanline is **8 sprites exactly** — at the limit and
not over it — which is why the party positions are **vertically staggered**
(§6). The stagger is not decoration: it is what keeps the party off a shared
scanline, and §11 requires the maximum sprites-per-scanline be measured.

**No intentional flicker during ordinary battle presentation** (§7).

---

## 6. Proposed RAM allocation — PENDING ARCHITECTURAL APPROVAL

**§10 requires approval before exceeding the 13-byte unreserved surplus, so
nothing in this table is allocated yet.**

### Return state: ZERO bytes

Derived above: the battle scene does not modify exploration state, so return
replays the live player variables through the existing `entry_*` mechanism.
**No saved copy of the map, position, facing, camera or suppression state is
needed.**

### Scene state: 16 bytes proposed

| Byte | Purpose |
|---|---|
| `bt_phase` | enter / menu / submenu / target / anim / exit |
| `bt_actor` | active party slot, 0–3 |
| `bt_cmd` | command cursor, 0–5 |
| `bt_sub` | submenu cursor |
| `bt_target` | target index, 0–3 |
| `bt_flags` | target side, all-target toggle, exit requested, redraw requested |
| `bt_timer` | animation and message timer |
| `bt_msg` | which demonstration message is displayed |
| `bt_sel` | environment selection and formation selection, one nibble each |
| `bt_adv` | advance/return pixel offset of the acting character |
| `bt_pose` × 4 | per-member demonstration pose, so four characters animate independently |
| `bt_mark` | which combatant shows a Resonance mark, and which side |
| `bt_ehit` | which enemy shows a damage reaction |

**APPROVED: 16 bytes.** And the arithmetic in the proposal was wrong in a way
worth recording, because it changes how the surplus should be thought about.

The proposal said "16 is 3 over the 13-byte surplus, so 13 come from the
surplus and 3 from the reservation". **That is not what §3 says.** §3 states
the unreserved surplus is 13 bytes at the baseline **and** 13 bytes at the
maximum authorised allocation — so the surplus is a **floor, not a pool**.
Every byte allocated above that floor is a reservation draw.

| | measured from the linker map |
|---|--:|
| free internal RAM before | 444 |
| **after** | **428** |
| remaining reservation | 431 → **415** |
| **unreserved surplus** | 13 → **13**, untouched |
| **the draw** | **16, all of it from the reservation** |
| cumulative against §3's 124 ceiling | 81 (M2-C) + 16 = **97** |

`resource_report.py` computes the draw from the map and asserts both the
ceiling and the floor, which is what caught the error.

---

## 7. Known limitations

To be completed against the implementation. The structural ones are already
clear:

1. **No mechanic is implemented** — §14.
2. **Returning from battle resets NPC positions to their authored tiles**,
   because return reuses the map-arrival path. §3 above.
3. **Artwork is provisional** — §6 permits it for this engineering milestone.
4. **Nested far calls remain unqualified**, so the scene body may not make
   one.
5. **The scene-specific memory overlay is M2-E's**, so exploration's 533
   bytes of idle working memory stay idle during battle rather than being
   reused.
6. **Entries 1–3 of SPRITE palettes 1–3 are never written by the ROM**, and
   that predates M2-D. Proved by marking all sixteen sprite palette bytes
   with a value the ROM never writes and forcing a scene load: it rewrote
   sprite palette 0 and **only the backdrop mirrors** of palettes 1–3.
   Exploration draws all 24 of its sprites with palette 0, so nothing is
   affected; on hardware those entries are power-on indeterminate. After a
   battle they are **black** rather than indeterminate, because
   `battle_fade_out` darkens all four. Defining them is content work, out of
   M2-D's scope.
7. **An enemy's rectangle has no transparency**, so in CAVERN its colour-1
   filler shows as a faint dark-brown box. §5 above carries the reasoning;
   removing it needs a different palette layout, not a redraw.
8. **Cancelling target selection returns to `BT_PHASE_SUBMENU` even for
   ATTACK**, which never opened one, so a second B press is needed to reach
   the command list. Found while qualifying the command cursor. Pre-existing,
   outside the playtest-correction scope, and recorded rather than silently
   changed — `EmulatedBattleCommandCursor` asserts the behaviour as it is so
   that a future change to it is a deliberate one.
