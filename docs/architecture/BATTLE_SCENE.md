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
 tile rows   0 ..  5   SKY / UPPER SCENERY   palette 1
 tile rows   6 .. 17   THE COMBAT SURFACE    palette 2 -- enemies left, party right
 tile row   18         separator
 tile rows  19 .. 21   MESSAGE AREA          one 28-character line
 tile rows  22 .. 29   COMMAND (left)  |  PARTY STATUS (right)
                       cols 0..13      |  cols 14..31
```

| Region | Tiles | Contents |
|---|---|---|
| sky / scenery | rows 0–5 | clouds, treeline, hills; the cave roof and walls |
| combat surface | rows 6–17 | the ground, and enemy artwork (background tiles) |
| message | rows 19–21 | demonstration feedback, ≤ 28 characters |
| command menu | rows 22–29, col 1 cursor, cols 2–12 labels | ATTACK, MAGIC, SKILL, DEFEND, ITEM, FLEE — **replaced** by the chosen command's ability list in SUBMENU, and **MAGIC and SKILL show different lists** (`ABILITIES_AND_STATUS.md` §8.3) |
| party status | rows 22–29, cols 14–31 | row 23 an `HP` / `MP` header, then **one row per member**: name, HP, MP |

**Party and enemy sprites live over the battlefield region**; the two
interface regions are **background tiles only**, so no interface text can be
lost to a sprite-per-scanline limit.

### The horizon is at tile row 6, and 020-C §5 is why

The party's feet are at **y = 56, 84, 112 and 140**. The horizon used to be at
tile row 12 — y = 96 — so the top two members stood in the sky, which is what
the Executive reported. The combat surface now begins at **tile row 6, y =
48**, above every member's feet, and the scenery sits **above** it where it
cannot break an enemy silhouette or a targeting indicator.

**That boundary was not expressible before**, and not for a hardware reason:
the asset compiler modelled the battlefield as two fixed bands that changed
only at row 12. See the correction below — the PPU allows a palette boundary
on any even tile row.

### The unified selection interface — 020-E, 020-E.1, 020-E.2

**ONE LOGICAL CURSOR, PRESENTED BY PHASE.** The Executive's playtest of M2-D
found no visible selection at all, and the round after it rejected having two
indicators on screen at once. The contract now:

| phase | acting member | the only visible cursor |
|---|---|---|
| command selection | ready position | the selected command |
| ability selection | ready position | the selected ability |
| single-enemy targeting | ready position | a pointer at that enemy |
| single-ally targeting | ready position | a pointer at that member |
| all-enemy / all-ally | ready position | a pointer at each **eligible** target |
| action animation | animation-controlled | **none** |
| exploration | — | none |

**The menu column IS whichever list the phase is choosing from.**
`bt_menu_draw` writes six rows of `cursor + six-character label`, deriving
every one from `bt_phase`, `bt_cmd` and `bt_sub` alone. Entering the ability
list *replaces* the command labels in place; the command cursor is not hidden
but absent. Nothing remembers a previous row or a previous list, so a stale
marker is **unrepresentable** at zero RAM.

| | |
|---|---|
| where | column 1 of the command panel; labels start at column 2 |
| cost | 6 × (7 + `Q_CMD_HEADER`) = **66 of the 84-byte budget**, only when it changes |
| RAM | **none.** The field is assembled in `wtext_buf`, which `wtext_emit` writes through the budgeted path already |

#### One queued text write per frame, and the budget forced it

The column is 66 bytes, a message line is 30 and the four party names are 48.
Any two exceed 84, and `stream_queue_bytes` refuses a command **whole** — so
one of them would simply not appear. `bt_update` therefore writes at most one
per frame, in priority order: the column, then the names, then the message.
`bt_message` only *publishes* (`bt_msg` plus `BT_F_MSG`); `bt_message_write`
does the work. All three flags are spare bits of `bt_flags` — §9 authorises no
new RAM.

> **An actor change redraws ONLY the names.** The column's content does not
> depend on the actor, and asking for both cost the highlight a frame for
> nothing.

#### The battlefield pointer

One 8 × 8 sprite, `ind_cursor`: a solid arrowhead with a **closed black
outline**, pointing **left** by default.

* an **enemy** is on the left, so the pointer sits off its **right** edge,
  between it and the party, unflipped — never behind or underneath the
  artwork;
* an **ally** is on the right, so the pointer sits off its **left** edge with
  OAM attribute bit 6 set, mirroring the same tile.

The outline is not decoration: MEADOW's enemy body is `$28` and the pointer's
fill is `$27`, **adjacent NES entries** that read as one orange at 8 × 8. All
four sprite palettes are `0F <body> 27 0F`, entry 3 is black in every one and
all four character sheets use it for their outlines, so `$27` over black is
the whole of the available contrast and widening the shape was the only lever.

#### Identifying the acting member

**Two cues, and the name highlight is the primary one.** There is no arrow —
020-E §4.1 removed it, and the `ind_active` icon with it.

1. **The ready position — APPROVED as the secondary cue.** The acting member
   stands `BT_READY_OFFSET` = 8 pixels toward the enemies. The Executive
   approved the eight pixels explicitly and confirmed the **name highlight is
   the primary indicator**; the 16-pixel displacement, extra stance and
   acting-character message that 020-E.1 §2 withdrew were never built. A presentation offset only: `bt_party_x` is
   never written, so the front/back row assignment is untouched and the offset
   applies equally to either row. It is withdrawn during the animation, which
   owns the position (§8) — compounding the two would make the advance start
   eight pixels further along.
2. **The name highlight**, 020-E.1 §2. The acting member's name in the status
   panel is **yellow**; the others and every figure stay white.

> **THE HIGHLIGHT IS A SECOND GLYPH SET, NOT A PALETTE CHANGE, AND THE
> HARDWARE DECIDED THAT.** An attribute quadrant is **two tile rows** and the
> member rows are 24–27, so quadrant 24–25 covers ROWAN *and* SABLE.
> Recolouring one name by palette would recolour the one below it — the
> artifact §2 forbids. So the highlight is the **same shapes at a different
> colour index**: `WTEXT_TILE_ALT_BASE` = 191, 63 glyphs in R1's window after
> the normal font, written by `wtext_write_alt`. **No attribute byte moves.**
>
> | | |
> |---|---|
> | CHR | 1,008 bytes at tiles 191–253; R1's window had 65 free → **2 spare** |
> | palette | UI palette 3 entry **2 was unused** — the frame tiles draw in indices 0 and 1 only — so it becomes `$28` and nothing existing changes appearance |
> | VRAM | 4 × (8 + `Q_CMD_HEADER`) = **48 of 84**, all four names rewritten so a stale highlight is unrepresentable |
>
> A 1-bit glyph has its pixels in plane 0 and colour 2 is plane 1, so the
> alternate tile is the normal one **plane-swapped**. The two sets cannot
> drift apart: they are one artwork.

#### Single and all targets

`SELECT` toggles inside target selection (020-E.1 §3) — the player never backs
out of the cursor to change mode. **Directional input is ignored while
all-target is set**, and that is what restores the previous single selection at
zero RAM: `bt_target` is unused in that mode, so not writing it leaves exactly
the target the player chose.

`bt_group_ok` decides whether the toggle is offered at all: ATTACK and the
direct commands never, and one illustrative ability (`BT_SUB_SINGLE_ONLY`) is
declared single-target only so the prohibited case exists to be tested.
**`BT_F_ALL` is cleared on entry unless the ability permits the mode** — it is
scene state, and WARD once inherited FLAME's all-target selection and entered
with four pointers SELECT could not clear.

#### The Resonance mark

**Removed from ordinary action playback** — 020-E.2 §2. The Executive saw a
"strange brown graphic" after every confirmation; it was `ind_mark`, and it had
three faults at once:

1. **it never expired** — nothing cleared `bt_mark`, and `bt_ehit` was
   "cleared" to **0**, which is *enemy 0* rather than none (`BT_NO_MARK` is
   `$FF`);
2. **it appeared for ally actions**, on an unrelated enemy: `bt_mark` took
   `bt_target` whatever side was chosen, and `bt_mark_pos` resolves through
   the **enemy** table;
3. **it did not read as a mark** — icon colour 1 is sprite palette 3's `$18`,
   a dark olive.

**The capability is deliberately kept** (§3): the artwork, the state, the
position helper and the draw path all remain, and `bt_draw_indicators` still
draws a mark whenever `bt_mark` is not `BT_NO_MARK`. **Nothing in M2-D sets
it**, so that path is unreachable today — it is the rendering half of an
approved mechanic whose rules are reserved, not dead code.
`EmulatedBattleResonanceMark.test_the_rendering_capability_is_preserved`
injects a mark and requires it to render, because otherwise it would rot
unnoticed.

> **THE VISUAL DAMAGE REACTION IS DEFERRED TO M2-F.** `bt_ehit` is written in
> three places and **never read**: the reaction assignment 020 §8 described
> renders nothing. Found while investigating the Resonance mark, reported
> rather than quietly implemented, and the Executive deferred it as an
> **authorized scope deferral, not an outstanding M2-D blocker** — a damage
> reaction belongs with functional damage processing.
>
> `bt_ehit` is **retained** for that implementation. It costs one byte of the
> scene's approved sixteen, it is cleared to `BT_NO_MARK` when an animation
> ends, and nothing reads it — so M2-F inherits a byte that already has the
> right lifecycle and needs only a consumer.

**024-E-R2 §C2 CLOSED IT, AND THE LIFECYCLE NEEDED ONE CORRECTION.**
`bt_hurt_tick` now names the struck enemy in `bt_ehit` when the victim is an
enemy slot, and `bt_enemy_want` is the consumer. The inherited claim that the
byte "already has the right lifecycle" was **not quite true**: `bt_hurt_tick`
runs from `bt_anim_tick`'s non-ANIM arm, so a reaction armed while damage
applies expires during the READING HOLD — after the animation completion has
already cleared the byte once. It then kept naming the struck enemy until the
end of the NEXT animation, which is the enemy's own turn, and the attack
cadence was suppressed for all 48 frames of it. The reaction's own expiry is
now the owner of the release; the completion's clear is retained because it
covers a reaction the action's end interrupts.

**`anm_stage` is set out of party range for an enemy reaction, on purpose.**
It names the slot whose pose the expiry restores and whose sprites
`bt_compose` withholds for the party impact flicker, and an enemy has neither
— so `PTY_MAX` makes both skip through bounds tests they already perform,
rather than through a second condition that could disagree.

### Why the interface is at the bottom, and tile-aligned### Why the interface is at the bottom, and tile-aligned

> **Correction, 020-C §7.** This section said *"the attribute table is one
> byte per 16 × 16 pixel quadrant, so a region boundary that is not on a
> 4-tile boundary shares a palette between the battlefield and the
> interface"*, and concluded that rows 18 and 22 are not attribute boundaries
> and therefore share quadrants with their neighbours. **Both halves were
> wrong**, and the conflation is the same one `M1A_ERRATUM.md` records for the
> world map:

| | covers | how many palettes |
|---|---|---|
| an attribute **BYTE** | **32 × 32 pixels** — 4 × 4 tiles | **four**, one per quadrant |
| an attribute **QUADRANT** | **16 × 16 pixels** — 2 × 2 tiles | **one** |

The four quadrants of a byte are **independently selectable**, so a palette
boundary may fall on **any even tile row or column** — not only on a 4-tile
boundary. Rows 18 and 22 are even, so:

* **nothing is shared.** The separator at row 18, the message panel at 19–21
  and the interface at 22 each get their own quadrants;
* **the battlefield's own horizon may sit on any even row**, which is what
  020-C §5 needed. It is now tile row 6; it used to be 12 because the asset
  compiler modelled the battlefield as two fixed bands changing only there —
  a rule stricter than the hardware, invented by the tool rather than imposed
  by the PPU.

What the compiler enforces now is the real rule: **each 2 × 2 tile quadrant
holds one palette**, derived from the authored battlefield grid, with the
offending quadrant named if it does not. `bt_quadrants` is the one definition
the validator and the attribute emitter share, so a quadrant the validator
approved cannot be a different quadrant in the table — and
`EmulatedBattleComposition` re-derives all 64 bytes from the `.battlefield`
text, because the compiler could be right and the emitter wrong.

### Numeric field widths — and §6's HP/MP reconciliation

> **020-C §6.** M2-D displayed **HP only**, and this document described that
> as the design. The approved interface is HP *and* MP, so the scope is
> **restored rather than the document reduced to match it**, and the
> limitation that remains is stated below rather than left implicit.

The panel's border is column 14 and column 31, so its **interior is sixteen
columns, 15–30**. That is exactly:

| field | columns | width |
|---|---|--:|
| name | 15–20 | **6** |
| | 21 | 1 |
| HP | 22–25 | **4** |
| | 26 | 1 |
| MP | 27–30 | **4** |

**Three writes, not one.** `WTEXT_MAX` is 16 and the fields are not adjacent.

**FOUR DIGITS, NOT FIVE, AND THAT IS THE OUTSTANDING LIMITATION.** Party state
holds HP and MP as 16-bit, 0–65535 (`PARTY_STATE.md` §5), and `wtext_dec16`
prints five digits — which cannot fit **twice** beside a name in sixteen
columns. So the panel calls `wtext_dec` with a width of four, and because a
value too wide for its field renders **wrong rather than clipping**, the asset
compiler **refuses a character whose maximum HP or MP exceeds 9999**. It also
refuses a name longer than six characters, for the same reason.

That is a compile-time guarantee instead of a runtime clamp, which is the
right trade here — but it *is* a reduction against the 16-bit field, and a
future design that needs five-digit figures needs a wider panel or two rows
per member. **Two rows per member does not fit**: four members from row 23 is
rows 23–30, and row 30 is the attribute table.

**One row per member, and row 30 is why.** `wtext_check` refuses row 30 as a
caller bug, which is correct and silent; the symptom when M2-D tried it was
`wtext_bad = 2` with the last member's figures missing. The header takes row
23 and the four members rows 24–27, inside the panel's six interior rows.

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

#### Enemies are COMPOSITED over the battlefield, at build time

An enemy is a rectangle of background tiles, and a background tile has **no
transparency**: every cell of that rectangle shows something. The question is
what the unused part shows, and there have been two answers.

**020-C's answer was a matched colour, and it was wrong.** The enemy's filler
was set to the ground's flat colour, which hides the rectangle only where the
ground is uniformly that colour — and **erases every texture, scenery edge and
horizon rim inside the box**. The Executive confirmed the visible rectangles
as a material artistic defect, and 020-D §3 named the failure: *do not
simulate transparency merely by replacing surrounding textures with a uniform
color.*

**020-D's answer is an explicit mask and offline composition.** `.` in a
`.battletiles` row is `BT_TRANSPARENT`; `bt_composite` takes the
battlefield's own pixel there and the enemy's everywhere else. Nothing is
composed at run time — §4 forbids CHR-RAM, runtime compositing and extra
framebuffers, and none is used.

Only enemy tiles may be transparent. There is nothing behind a terrain or
interface tile, so a `.` there would encode as colour 0 — the opaque shared
backdrop — and read as a black hole. The compiler refuses it.

| cell | tiles | VRAM writes | what shows |
|---|--:|--:|---|
| **clear** — every pixel transparent | 0 | **0** | the battlefield, untouched |
| **opaque** — none transparent | 1, shared across environments | 1 | the creature |
| **partial** | 1 per (enemy cell, battlefield tile) pair | 1 | the creature with terrain around it |

A clear cell is **absent from the triple list entirely**: the corners of a
large creature's bounding box cost nothing and their terrain is not even
rewritten. That is what makes compositing affordable.

##### The palette constraint, and why it is never reached

An attribute quadrant gives one palette to 16 × 16 pixels, so a composite must
be drawable in a single four-colour palette.

> **It always is, and that is enforced rather than lucky.** `validate_battle`
> refuses an enemy unless **every 2 × 2-tile quadrant it covers is already its
> own palette, in every environment**. Both sides of a composite are therefore
> colour indices into the same four entries, so a composite can never need a
> fifth colour. An enemy that crossed a palette boundary is a **build error**,
> not a rendering artifact.

##### A SCENE is an (environment, formation) pair

Composited artwork depends on what is behind it, so the same creature over
grass and over a stone floor are **different patterns in different banks**.
The allocation unit, the tile list and the CHR unit are all per pair:
`bt_scene_tiles_<env>_<form>` and `bt_scene_chr`, indexed by
`env * BT_FORM_COUNT + form`, which `bt_scene_index` computes.

`BT_BANK_RESERVE` holds six tiles back when packing a *second* scene into a
bank. First-fit filled one window to exactly 128 of 128 — legal and brittle,
since the next tuft of grass authored under an enemy would have failed the
build. A single scene may still use the whole window.

#### 020-C §4's size hierarchy, and what actually binds

| class | §4 range (px) | this demonstration | tiles | distinct patterns |
|---|---|---|--:|--:|
| small | 16–32 | GRUB, 32 × 32 | 4 × 4 | 15 |
| medium / humanoid boss | 33–48 | CRAWLER, 48 × 48 | 6 × 6 | 31 |
| large | 49–64 | WARDEN, 64 × 64 | 8 × 8 | 49 |
| major — **subject to qualification** | 65–80 | COLOSSUS, 80 × 80 | 10 × 10 | 52 |

Every creature is composed from shapes in **continuous coordinates and
rasterised at its own size**. §4 forbids nearest-neighbour upscaling, and
authoring tile by tile is what made the previous boss read as a rectangle: a
silhouette is a property of the whole figure and cannot be judged one cell at
a time.

**THE BINDING RESOURCE IS SIMULTANEOUSLY MAPPED BACKGROUND CHR, NOT THE
TOTAL.** One 2 KiB window — MMC3 R0 — is **128 tiles**, and the four sizes
need more than that between them:

| | tiles |
|---|--:|
| shared terrain + interface | 24 |
| the three shipped sizes on top of it | **114 of 128** |
| the 80 × 80 on top of it | **76 of 128** |
| all four at once | **162 of 128 — over** |

So **a formation declares the window it wants.** The compiler packs formations
first-fit, emits `bt_form_chr`, and `bt_load` writes that unit into R0 — a
single-enemy encounter never needs the other enemies' tiles mapped. The
**shared tiles occupy the same indices in every bank**, which is what lets one
environment tile map serve every formation. Identical 8 × 8 patterns are
deduplicated, which is what makes the hierarchy fit at all. CHR ROM was free:
units 20–255 were unallocated.

**A single formation may not exceed one window**, and the compiler says so by
name rather than overflowing the image.

#### The 64 × 64 Warden, and the figure that was wrong by 2× in each axis

A `tiles` entry is **one 8 × 8 tile**. Through M2-D a 4 × 4-tile enemy was
described as `64 × 64` in six places, and it is **32 × 32** — a quarter of the
claimed area. Nothing computed from the figure, so nothing behaved
incorrectly; what it did was make the Executive's *"the boss actually feels
small"* read as a judgement call when it was an accurate observation about a
wrong number. 020-C §4 then asked for a real 64 × 64 boss, which is 8 × 8
tiles, and that is what the WARDEN now is.

`HostBattleEnemyFacing` pins the arithmetic — both the pixel dimensions and
the absence of the old figure from the assets and the packager — and also
refuses an enemy whose **artwork** inks less than two thirds of its declared
longer side, because a declared size whose silhouette does not use it is the
same defect by another route.

#### `bt_formation`'s cursor is a 16-bit pointer, and the 80 × 80 is why

The triple list is walked by advancing `ptr`, not by `iny`. `(ptr), y`
reaches 256 bytes; a 10 × 10 enemy is 100 triples = **301 bytes**, so Y
wrapped at triple 85 and the loop re-read the structure from its start,
interpreting the count byte and the following triples as coordinates.
Measured on the defective build: **83 of 100 cells correct and 12 stray tiles
on a +33-stride diagonal across the battlefield.** The same 8-bit-offset class
as the 128-row map limit, and the pre-020-C test — "every enemy cell is
non-backdrop" — passed throughout it.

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
5. ~~**The scene-specific memory overlay is M2-E's**~~ — **CLOSED by M2-E.**
   288 of those bytes are now reusable by the battle side; see §8. The rest
   stay idle by decision: 93 are zero page, which no overlay may touch, and
   D3 retains `attr_buf`, `scene_tmp` and `str_sel` unreclaimed.
6. **Entries 1–3 of SPRITE palettes 1–3 are never written by the ROM**, and
   that predates M2-D. Proved by marking all sixteen sprite palette bytes
   with a value the ROM never writes and forcing a scene load: it rewrote
   sprite palette 0 and **only the backdrop mirrors** of palettes 1–3.
   Exploration draws all 24 of its sprites with palette 0, so nothing is
   affected; on hardware those entries are power-on indeterminate. After a
   battle they are **black** rather than indeterminate, because
   `battle_fade_out` darkens all four. Defining them is content work, out of
   M2-D's scope.
7. **An enemy may not cross a palette boundary.** 020-D §3 replaced the
   matched filler colour with real build-time compositing, so the visible
   rectangles are gone and the terrain's texture, scenery and horizon survive
   inside an enemy's box. What remains is a *constraint* rather than an
   artifact: a composite must be drawable in one four-colour palette, which
   holds because the compiler refuses an enemy unless every quadrant it covers
   is already its own palette in every environment. An enemy spanning the
   sky/ground boundary is a **build error** naming the quadrant.
8. **HP and MP are four digits, not five** — §4 above. The compiler refuses a
   character whose maximum exceeds 9999, or a name over six characters.
9. **The size hierarchy's `major` class is 65–80 pixels and is `subject to
   qualification`** in 020-C §4, not approved. The 80 × 80 COLOSSUS is a
   feasibility demonstration: it works, in its own background CHR window, and
   nothing about it is an approved size.
10. **A formation may not exceed one 2 KiB background window.** The compiler
    packs formations into windows and refuses a single formation that cannot
    fit one — 128 tiles including the shared terrain and interface. Today the
    three shipped sizes take 114 and the 80 × 80 takes 76 on its own.

---

## 8. The M2-E scene overlay, and who owns it when

**288 bytes at `$04A2-$05C1` are exploration's attribute-streaming machinery
outside a battle and the battle's working memory inside one.** Headquarters
decisions D1 and D4; assignment 021-B. The byte-level declaration is
`PRODUCTION_MEMORY_MAP.md` §3a; this section is the *ownership* contract.

### The interface

| name | value | |
|---|---|---|
| `bov_base` | `$04A2` | first byte; a battle-side consumer indexes from here |
| `bov_last` | `$05C1` | last byte, inclusive |
| `BOV_SIZE` | 288 | capacity, in `world.inc` |

**That is the whole interface, and deliberately so.** There is no roster, no
enemy record, no action queue and no turn order: M2-E is a memory mechanism,
and what occupies the capacity is a later milestone's decision.

### The nine phases

| # | phase | owner | transfer point |
|--:|---|---|---|
| 1 | exploration | exploration | — |
| 2 | exploration fade-out | **exploration** | `battle_enter` → `fade_out` |
| 3 | transfer in | *nobody* | — |
| 4 | battle acquisition and initialisation | **battle** | `battle_init_state` |
| 5 | composition, execution, recomposition | battle | `battle_compose`, `battle_frame` |
| 6 | battle fade-out | battle | `battle_fade_out` |
| 7 | battle release | *nobody* | `battle_restore` |
| 8 | exploration reconstruction | exploration | `load_scene` → `stream_init`, `stream_prepare_scene` |
| 9 | resumed exploration | exploration | `bt_phase` returns to `BT_PHASE_OFF` after the fade |

**Phase 2 retains EXPLORATION ownership, and that is not a technicality.** The
fade reads the loaded map's palettes and touches none of the 288 bytes —
measured, zero accesses of any kind during that phase — so a battle-side write
there has no visible consequence whatever. It is still a violation, and it is
why the premature-acquisition control has to detect ownership directly rather
than wait for corruption.

### The structural scene-return boundary

**Phases 7 → 8 used to leak a whole frame of exploration simulation.**
`battle_restore` returns through `handle_input` into `world_main`'s steady
path, and on the accepted baseline **eleven steady-state routines ran before
`load_scene` reconstructed anything** — `player_update`, `interact_update`,
`npc_tick`, `ent_update_all`, `camera_update`, `stream_update`,
`camera_commit`, `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end`.

The fix is one guard, and it costs no RAM:

* `battle_restore` leaves `bt_phase` at `BT_PHASE_EXIT` rather than clearing
  it;
* `world_main` tests `bt_phase` between `handle_input` and `player_update` and
  branches back to `main_loop`;
* the reload branch clears it to `BT_PHASE_OFF` **after** `load_scene` and the
  fade, which is the phase 8 → 9 boundary.

**Battle-specific by construction.** The map and region selectors also set
`demo_redraw`, so testing *that* would have changed their accepted behaviour;
`bt_phase` is non-zero outside a battle only on the return frame.

**Clearing it before `load_scene` is wrong**, and was tried: `bt_phase` then
reads OFF through the 27 frames the scene load spends in forced blank, and
anything polling it — `support.leave_battle` does — samples a half-built
scene. Three M2-D tests failed on a correct boundary.

### What may touch the overlay, and what proves it

| rule | oracle |
|---|---|
| no steady-state exploration routine executes in the transfer window | `tools/qualify_scene_lifecycle.py` — **11 entries on the baseline, 0 now** |
| every access is made by the owning side | `tools/qualify_overlay_ownership.py` — classifies by phase and by address, using ld65's module extents |
| 256 bytes reconstructed, 32 safely invalidated | `tools/qualify_overlay_reconstruction.py` — per byte |

**Three claims, three oracles, and no substitution between them.** A pass on
the lifecycle oracle means prohibited code did not *run*; it says nothing about
whether memory survived. The 021-A investigation measured that the
continuation frame reads none of the 288 bytes on this build, so a
corruption-only oracle reports the missing boundary as absent.

### The NMI, the far call and the shared services

**Unchanged, and all three were re-audited.** The NMI's whole call tree —
`queue_flush`, `input_poll`, `apu_tick` — touches `ppu_queue`, `oam_buffer`,
the pads, the frame counters and `audio_*`, and **not one byte inside
`$04A2-$05C1`**. No overlay operation is added to it. The far-call cadence is
untouched: one call per frame at the scene level, never nested. And no shared
service reads overlaid storage — `stream_queue_bytes` is the case that matters,
because it lives in the overlay's owning module and the *battle* calls it, and
it touches only `ppubuf_len` and `tmp3`.

---

## 9. M2-F.1: the combatant model, and who establishes it

Assignment 022-C, as corrected by its interim implementation review. This
section is the living description; `M2F1_COMBATANT_STATE_QUALIFICATION.md` is
the qualification record and `M2F_SPECIFICATION_ADDENDUM.md` §6 the approved
ledger.

**NO MECHANIC EXISTS.** No damage, no initiative, no turn lifecycle, no status
processing, no Resonance mechanics, no AI, no victory or defeat. What M2-F.1
delivers is the *state* those mechanics will read, established correctly at
every point a player can reach, and nothing that reads it.

### 9.1 What it is, and where it lives

**238 bytes of `=` aliases over the M2-E scene overlay at `$04A2–$058F`, 50
bytes spare of the 288, and ZERO new permanent RAM.** The declaration is in
`src/world/ram_world.s`, the names are in `src/world/world.inc`, and every one
of the 62 symbols is an alias onto storage that already existed.

| group | fields | bytes |
|---|--:|--:|
| per-combatant arrays, 20 × `CB_MAX` | 20 | 160 |
| `cb_order`, `cb_vis_pose`, `act_tseq` | 3 × 8 | 24 |
| round and turn singletons | 3 | 3 |
| action singletons | 14 | 14 |
| the three execution guards | 3 | 3 |
| arithmetic scratch | `cmb_a`…`cmb_h`, `cmb_prod` | 12 |
| RNG | `rng_state`, `rng_calls` | 5 |
| presentation | `anm_*`, `dmg_show`, `mark_draw`, `q_*` | 14 |
| **total** | | **235** |

**There is no `.res`, so there is no segment for ld65 to size and no overlap
for it to catch.** The only thing between a mistyped offset and two fields
sharing one byte is arithmetic, so the layout is pinned twice: about thirty
link-time assertions in `ram_world.s` on per-field adjacency and the extent,
and `HostCombatOverlayLedger`, which re-derives the ledger from the linker map
and asserts that no two fields share a byte **and** that the 238 bytes are
covered with no gap. A gap matters because it is a byte no initializer
establishes that a containment check still calls "inside the model".

**Eight combatants, split low-party.** Slots 0–3 are the party in party-slot
order and 4–7 the enemy instances in formation-member order, so a party index
taken from `pty_*` needs no adjustment. **`cb_count` is deliberately absent**
— population is derived by scanning `cb_flags`, for the reason `ent_count` and
`party_count` exist as routines, and nothing may iterate on the result.

### 9.2 Who establishes it, and when

`cb_initialize`, in **switchable bank 5**, reached by one far call from
`battle_init_combat` in bank 63. The initializer is **530 bytes**; the fixed
banks pay **21** — an 18-byte trampoline and its one 3-byte call site, inside
`battle_compose` after `ppu_render_off` and before the `bt_load` far call.

**One call site serves both paths**, which is what keeps the cost at 21 bytes.
A variant taking a mode in Y needs two call sites and costs 28, which would
have put M2-F.1 at 70 of the 68 fixed-bank bytes 022-C §5 authorises.

### 9.3 The three cases, and why nothing is compared

The interim review rejected an earlier design that compared the incoming
formation's `(definition id, slot presence)` against the outgoing one's and
reinitialized only what differed. **Two instances may share a definition id
AND a slot position and still differ in every mutable field**, so the
comparison carries a wounded creature forward under a fresh one's identity:
the player sees a new formation of full-health creatures that is in fact the
wounded previous one.

So `cb_initialize` compares nothing. It reads two bits of `bt_flags` and
writes unconditionally:

| `BT_F_REDRAW` | `BT_F_NEWFORM` | case | what it writes |
|---|---|---|---|
| clear | — | **battle entry** | all 238 bytes |
| set | set | **formation replacement** | all four enemy slots, whatever they held |
| set | clear | **environment only** | nothing at all |

**The environment case writes nothing, and that is the strongest form of
"preserve every combatant gameplay field".** A version that rewrote the
fields it believed unchanged would preserve them only as well as its belief;
not executing is not a belief.

**`BT_F_NEWFORM` is bit 7**, free since 022-C.1 retired Candidate A's
alternation bit. It is raised in `bt_next_form` (bank 4) and consumed in bank
5 — both switchable banks with thousands of free bytes — so distinguishing the
two recomposition cases costs **zero fixed-bank bytes**. `bt_next_env` does
not raise it.

**`BT_F_REDRAW` is cleared AFTER `battle_compose`, not before**, and the order
is the discriminator. `battle_init_state` sets `bt_phase` to `BT_PHASE_MENU`,
not `ENTER`, so the phase cannot tell an entry from a recomposition; the
redraw bit can, and only while it survives until the recomposition has run.
Clearing it first makes every recomposition look like an entry and
reinitializes the party mid-battle, with a correct-looking screen.

### 9.4 It never trusts what was there

At battle entry those 288 bytes hold exploration's attribute-streaming state,
which is perfectly capable of reading as a plausible combatant: `cb_id` could
hold 2, `cb_flags` could hold `LIVE|ENEMY|ALIVE`, `cb_hp_lo` could hold 90.
**Nothing in `cb_initialize` reads a model byte before writing it** — not as a
flag, not as an identity, not as provenance. `EmulatedCombatPoisonedOverlay`
fills all 288 bytes with five patterns and requires the resulting model
byte-identical across every one.

### 9.5 The party half is derived; the enemy half comes from the ROM

A party slot is established from `pty_*` — identity, current HP and the six
statistics. **The six `cb_e*` values are a battle-local snapshot, not a stored
derivation**: `PARTY_STATE.md` forbids storing a derived statistic in
*persistent* RAM because base-plus-equipment has no finalized formula, and a
snapshot that dies with the scene is a different thing. Today it equals the
base value because there is no formula to apply, and a test pins that
identity so that adding one cannot silently do nothing.

An enemy slot is established from the compiled definitions in **bank 6, read
through window B** — which is why 022-B.2 moved the window-B mapping ahead of
`battle_init_state`. Each enemy authors HP and the party's six statistics plus
an AI class; the asset compiler refuses a missing field, an out-of-range
value, an unrecognised class and a field M2-F.1 does not define. **The numbers
are provisional and unbalanced placeholders**: every balance parameter needs
Headquarters authorisation and none has been given.

**The AI class is recorded and nothing dispatches on it.** A host test asserts
that no production module names a `BT_AI_*` constant, so enemy behaviour
arriving in a later milestone is a code change and not a resource change.

### 9.6 What it costs, measured

`tools/measure_combat_lifecycle.py`, instruction-level, rendering read from
the **physical `$2001`** rather than the `ppu_mask` shadow:

| | cycles in `cb_initialize` |
|---|--:|
| battle entry | **2,156** |
| formation replacement | **844** |
| environment only | **23** (7 instructions: two flag tests and an `rts`) |

The far-call round trip at entry is 2,320, so the trampoline costs 164 — the
149-cycle `far_call` overhead plus the 15 cycles of `battle_init_combat`'s own
register setup. **None of it lands on an interactive frame.** The replacement
path measures

```
interactive → BOUNDARY (rendering off mid-frame; cb_initialize entered
              with rendering OFF) → maintenance (bt_load) → BOUNDARY
              (rendering back on) → interactive
```

so initialization and `bt_load` are in **different** frames, and no fully
interactive frame carries any part of the replacement. Far-call nesting peak
**1** across the whole trace — the two calls per compose are sequential, never
nested — and the stack peak is 21 bytes of 256.

### 9.7 What is deliberately absent

| | |
|---|---|
| any combat mechanic | M2-F.2 and later; not authorised |
| initiative, turn order | nothing sorts `cb_order`, which is the identity permutation |
| an RNG algorithm | `rng_state` is seeded and never drawn from; `rng_calls` stays 0 |
| enemy behaviour | the class is stored and nothing dispatches on it |
| victory, defeat, outcomes | M2-F.7 |
| rewards and drops | M2-F.6 |

**The RNG seed is fixed and non-zero, and both halves matter.** Non-zero
because a zero LFSR state is a fixed point, so every draw would return the
same value for ever — and a missing initializer would leave attribute data
there, usually non-zero, so the defect would hide until the one battle whose
overlay happened to be zero. Fixed because M2-F.1 has no entropy source it is
entitled to use: seeding from `frame_count` would make a battle's sequence
depend on when it started, which is the obvious choice, is not authorised, and
would make the qualification's exact-byte assertions unwritable. **M2-F.2 must
decide the entropy source when the first mechanic draws.**

---

## 10. The enemy animation — 024-E-R2 §B and §C2

The living description of the only thing that moves an enemy's artwork.

### 10.1 Why it is tile work

Three mechanisms could localise an effect to one enemy. Two were **rejected on
measurement**, not on taste:

| mechanism | cost | why it is wrong |
|---|---|---|
| an attribute tint of the enemy's quadrants | 5 queue bytes a byte | a composited enemy's **transparent pixels are the battlefield's own** and index the same four entries, so the tint recolours the terrain inside the creature's bounding box — 020-D's visible rectangle |
| a CHR bank swap | one mapper write | composited patterns are deduped **by resulting pattern**, so the four GRUBs of formation 0 share theirs and a flashed bank flashes all four |
| **writing the enemy's own cells** | 23–134 queue bytes | chosen |

`validate_battle` already guarantees every quadrant an enemy covers is its own
palette, so the tint would have been safe for *neighbours* — and still wrong
for the enemy itself. **Verify artwork by looking at the rendered frame, not
at what the hardware permits.**

### 10.2 The measured cost, and why the paint resumes

| enemy | composited cells | blank | repaint |
|---|---|---|---|
| GRUB | 14 | 23–26 | 30 |
| CRAWLER | 31 | 48 | 55 |
| WARDEN | 56 | 68 | **92** |
| COLOSSUS | 90 | **111** | **134** |

Against `Q_BUDGET_WORLD` = 84. GRUB and CRAWLER paint in one frame; the WARDEN
and the COLOSSUS do not, so the paint **resumes across frames** — `anm_epos`
is the walker's position and `anm_eleft` the cells remaining. Both large
creatures are **single-enemy formations**, so a partially painted frame cannot
disturb a neighbour by construction, and the measured transient is exactly
**two mid-paint frames per event**, one at each edge of the blink.

**The blank direction needs no staging and the repaint does.** A run's
battlefield tiles are contiguous in `bt_env_tiles_<env>`, so the queue reads
them in place; the composited tiles are every third byte of the triple list,
so they are staged through `fade_buf` — safe for the reason `bt_fade_apply`
borrows it, since exploration's fade cannot run during a battle and the
battle's own fades run at entry and exit, never during playback.

### 10.3 Where one enemy's cells are

Each formation's cursor block carries a per-enemy record — a **16-bit** offset
into the composited triple list and the enemy's cell count, 27 bytes of bank 6
for the authored set. The offset is 16-bit because a formation's triple list
reaches 270 bytes (COLOSSUS, 90 cells) and a one-byte offset would not reach
the last enemy of a large formation; the extra byte per record buys a 16-bit
multiply and two adds in bank 4, which is the scarcer resource.

**The table is environment-independent and the compiler proves it rather than
assuming it.** A CLEAR cell is absent from the triple list entirely, and
clearness is decided by `bt_cell_kind` from the **enemy artwork alone** — the
terrain underneath changes a cell from opaque to composited, never to clear.
The generator compares every environment's per-enemy counts and fails the
build if they ever differ.

### 10.4 The two cadences, and DEFEND

Both are read off countdowns that already exist, so there is no schedule to
keep in step with anything and no new timing state.

| event | derivation | measured |
|---|---|---|
| enemy attack | bit 2 of `bt_timer`, upper half of the playback only | **3 absences**, 11 frames absent of 47 |
| damage reaction | `anm_timer` above `BT_HURT_HIDE` (8 of 20) | **1 absence**, 12 frames |
| enemy DEFEND | suppressed on `act_kind` | **0 absences** |

Three fast pulses against one long absence is what makes "distinguishable from
its attacking animation" a measurement. **DEFEND does not animate**: the
honest distinction is that nothing strikes, and a third rhythm would read as
an attack that did nothing.

### 10.5 The queue contract

`bt_enemy_tick` runs **after every text writer** and only on a frame whose
`ppubuf_len` is still zero. `stream_queue_bytes` refuses a command WHOLE, so a
paint that went first would make a 66-byte menu column or an 84-byte status
panel **not appear at all** — the refusal would land on the text and be
counted in `wtext_refused`. The text has absolute priority; a deferred paint
costs one frame and nothing else.

`bt_update`'s own text chain carries the same gate, for the reason EX11
records: `battle_frame` may complete more than one logical iteration inside
one video frame, so "at most one per frame" is true of the chain and not of
the frame.

### 10.6 The state, and what it means

| byte | meaning |
|---|---|
| `anm_shake` | the one enemy whose tiles are currently BLANKED, or `BT_NO_MARK` |
| `anm_epos` | the triple-list walker's position, 2 bytes |
| `anm_eleft` | cells of the current enemy still to paint; 0 = no pass in progress |
| `bt_ehit` | the struck SET, one bit per enemy — accumulated by `do_apply`, cleared by `commit`, released by `do_retire` and by the reaction's expiry |
| `q_which` | the set currently BLANKED, one bit per enemy |

**`anm_shake` IS THE SUBJECT OF THE PASS IN FLIGHT, NOT THE HIDDEN ENEMY.**
It was the latter through 024-E-R2, when at most one enemy could ever be
hidden. `q_which` is the hidden set now and `anm_shake` names only the enemy
the current pass is painting, with the DIRECTION captured in its bit 7 at pass
start — 025-B §15's safeguard, which replaced re-reading `bt_enemy_want` at
completion because the want is mutable and a pass open across a cadence flip
would record the wrong creature. An earlier edition of this section said the
direction was derived rather than stored; that was true before 025-B and is
corrected here.

**`anm_shake` is `BT_NO_MARK` and not zero.** It names an enemy, so zero is
enemy 0 — the same sentinel hazard as `bt_mark`, `bt_ehit` and `mark_draw`,
and the third time this project has paid for it. `cb_initialize` writes it
beside `mark_draw` rather than with the zeroed group for exactly that reason.

### 10.7 Every struck enemy reacts — F5-PRES-001

The Executive reported that an all-target offensive ability visibly animates
damage on only **one** enemy. Measured on the accepted candidate, formation 0:
**four damaged, one reacted**. Three structural causes, not a missed case.

**`bt_ehit` was a single byte holding an INDEX.** One byte cannot name four
victims however many entries land, so the producer could only ever pick one.

**The producer read `act_target`.** For a multi-entry action that is the last
entry's target, and says nothing about which entries actually landed.

**`AF_PER_ENTRY` is cleared at the top of each entry.** `bt_hurt_tick` runs
from `bt_anim_tick`'s non-ANIM arm — during the reading hold, after every
entry has resolved — so by then only the last entry's missed and negated flags
survive. Presentation can read all of `act_tseq` but cannot tell which of
those entries landed, which is exactly what "every enemy that receives damage"
requires.

So the byte became a **set** and the producer moved into the resolver, at
`do_apply`'s HP arm, where an entry's landing is known. This is resolution
writing a presentation byte and it is the **approved Option A exception**:
`bt_ehit` is battle-scene BSS rather than a `cb_*` field, so nothing in the
combat model is written from there. It sits on the damage arm alone — a heal,
a revival and a cleanse must not produce a damage-receiving animation (§5.3),
and the cheapest guarantee is that their arms do not contain it.

**The lifecycle is three points and all three are load bearing.** `commit`
clears the set, so a previous action's cannot reach this one; `do_apply`
accumulates a bit per landed hit; `do_retire` releases it. Dropping the third
left the set standing for **30 consecutive frames** with `anm_kind` and
`anm_timer` both zero, because the reaction's own expiry only runs if a
reaction armed. And **the animation completion must not clear it** — it used
to, harmlessly, because `bt_hurt_tick` then rewrote the subject from
`act_target`; with the resolver owning the set the countdown armed over an
empty set and blanked nothing.

**"NONE" meant both *hold* and *restore*, and that was 30 Hz flicker.**
`bt_enemy_tick` compared the want against the hidden enemy and repainted the
moment they differed, so a set could never be held: enemy 0 blanked, the want
moved to enemy 1, enemy 0 restored on the next frame. The decision is between
the two masks now, with a third want value:

| `bt_enemy_want` | `bt_enemy_tick` does |
|---|---|
| an enemy index | start a BLANK pass on it, unless its bit is already in `q_which` |
| `BT_ENEMY_HOLD` (`$FE`) | nothing — every struck enemy is already hidden |
| `BT_ENEMY_NONE` (`$FF`) | repaint `q_which`'s lowest member, or nothing if it is empty |

**The protected attack cadence falls out of the same two rules.** Its want
alternates between the acting enemy and NONE, so it blanks, restores, blanks,
restores — the approved three pulses, driven by `anm_timer`, which this does
not move.

**Reactions are sequential, not simultaneous, and the finding permits that.**
One pass paints one enemy. The finding asked for simultaneity *preferably*;
the queue arithmetic allows it for formation 0 (72 bytes to blank, 72 to
repaint, against 84) and forbids it for the COLOSSUS (111 and 134), so a
simultaneous painter would have to be per-formation. All four enemies are
visibly absent inside the 20-frame reaction window either way.

**Measured after the correction**, formation 0, all-foes ability: **4 damaged,
4 reacted, mask `0b1111`**, no enemy outside the struck set changed.

#### The oracle's premise expired with the change

The struck mask now appears **48 frames before** the reaction it drives, where
the two used to coincide — `bt_hurt_tick` wrote the byte itself at arming
time. Measured on the single-target case: mask at playback frame 1, armed at
frame 49, blanked 49–60, restored at 61, released at 68. A 28-frame window
from the mask therefore closed 21 frames before the artwork ever left, and a
**correct** engine reported `its artwork never left the screen: states ['C']`.

`watch_reaction` runs until the set is released, bounded, and returns whether
the reaction armed at all — so a build whose reaction never arms fails saying
that, instead of looking like a painter defect.

### 10.8 The damage masks: where they live and who owns them

025-G item 4. **The two masks are in different storage classes with
different lifetimes, and nothing in the source said so.**

| | `bt_ehit` — the STRUCK set | `q_which` — the HIDDEN set |
|---|---|---|
| address | **`$06AD`** | **`$0589`** |
| storage | `.res 1` in **permanent BSS** | `=` **alias** over the M2-E overlay (`cbv_base + 231`) |
| declared in | `ram_world.s`, inside M2-D's 16-byte battle-scene allocation | `ram_world.s`, inside M2-F.1's 235-byte combat model |
| reclaimed by exploration | **never** | at the next `load_scene` |
| meaning | one bit per enemy slot: this creature took damage from the action in flight | one bit per enemy slot: this creature's composited tiles are currently blanked |
| written by | **bank 5** (`commit`, `do_apply`, `do_retire`) | **bank 4** (`bt_enemy_tick`) and bank 4's `bt_hurt_tick` |
| read by | bank 4 (`bt_enemy_want`) | bank 4 (`bt_enemy_want`, `bt_enemy_tick`) |

**Neither is a combatant NAME, which is why both are zero when empty.** Every
byte in this scene that names a combatant — `bt_mark`, `anm_shake`,
`mark_draw`, `bt_actor` — carries `$FF`, because zero is enemy 0 and this
project has paid for that four times. A mask's zero means "no enemy", so the
masks deliberately leave `cb_initialize`'s sentinel group and sit in its
zeroed one. A test that asserts `bt_ehit == 0xFF` after an ordinary action is
applying the sentinel rule to the wrong kind of byte.

**The struck set is permanent and the hidden set is not, and that asymmetry
is deliberate rather than accidental.** `bt_ehit` is written by the resolver,
which is bank 5 code reached by a far call, and read by the painter in bank 4
— two sides of a scene that both run inside one `battle_frame`. It predates
the overlay (M2-D allocated it) and moving it into the overlay now would buy
one byte of BSS and cost a documented ledger change for nothing. `q_which` is
pure presentation bookkeeping with no meaning outside a battle, so the
overlay is exactly where it belongs.

#### Ownership across the three lifecycle points

```
  commit     (bank 5)  bt_ehit <- 0        a previous action's set
                       q_which <- 0        cannot reach this one
  do_apply   (bank 5)  bt_ehit |= 1<<n     per entry, where the hit LANDS
  bt_hurt_tick (bank 4) arms anm_kind/anm_timer; on expiry clears BOTH
  do_retire  (bank 5)  bt_ehit <- 0        the action ends, armed or not
  bt_enemy_tick (bank 4) q_which tracks what the painter has blanked
```

**`do_retire`'s clear is not redundant with the expiry.** The expiry only runs
if a reaction ARMED, and an action can apply damage without one — a miss on
the last entry, or an action whose playback the phase leaves early. Without
it the set stood for 30 consecutive frames with `anm_kind` and `anm_timer`
both zero.

**And the animation completion must NOT clear `bt_ehit`.** It did until
F5-PRES-001, harmlessly, because `bt_hurt_tick` then rewrote the subject from
`act_target`. With the resolver owning the set the order is fatal: the
completion cleared it one frame before the countdown armed, and the painter
walked an empty set. `HostBattleResonanceMark` asserts the clear has not come
back, and `HostSchedulerDiscipline` asserts the completion's anchor is the
mark expiry alone.

**No test may infer one mask from the other.** They differ by construction
for the whole reaction: `bt_ehit` is the set that should be hidden and
`q_which` the set that is, and `bt_enemy_want` returns `BT_ENEMY_HOLD`
precisely when they agree.
