# The player entity

The first moving thing in the engine. M1-B.

Implemented in `src/world/player.s`, state reserved in `src/world/ram_world.s`,
drawn through `src/world/metasprite.s`.

---

## 1. What makes this reusable rather than a demo character

Assignment 006 asks for a *reusable player entity*, so it is worth being
precise about what that means here, because "reusable" is easy to claim.

| | |
|---|---|
| Names no content | `player.s` contains no map name, no tile name, no character name and no place. The engine/game separation test in `tests/test_host_world.py` checks that mechanically. |
| Reads terrain through the format | collision comes from `mt_flags`, which the asset pipeline compiles from authored tilesets. Changing what is solid is a content change, not a code change. |
| Draws whatever was compiled | the frame index is arithmetic over the compiled sprite set, and the first tile of each frame is read from a generated table. New artwork needs no engine edit. |
| Owns no screen position | the player's position is logical; the screen position is derived. That is what lets a camera be added without touching movement. |
| Does not know it is alone | the metasprite renderer takes a position and a frame, and the OAM cursor is shared. A second entity needs a second state block, not a second renderer. |

What is **not** reusable yet, honestly: there is one player and its state lives
in fixed zero-page variables rather than in an entity array. M1-B has one
entity, and an array indexed by an entity number would be the speculative
abstraction the project's rules forbid. The shape it would take is in §6.

---

## 2. The state

Eleven bytes of zero page. Every one is read and written by code in the ROM —
there are no provisional reservations in this block.

| Bytes | Name | Meaning |
|---|---|---|
| 1 | `player_mt_x` | metatile column in the **map** |
| 1 | `player_mt_y` | metatile row in the map |
| 1 | `player_off_x` | pixels travelled into the step in progress, 0 to `MT_PIXELS - 1` |
| 1 | `player_off_y` | likewise, vertically |
| 1 | `player_dir` | facing: 0 down, 1 up, 2 left, 3 right |
| 1 | `player_step` | frames left in the step in progress; **0 means idle** |
| 1 | `player_move_dir` | direction of the step in progress |
| 1 | `player_pose` | 0 stand, 1 step A, 2 step B |
| 1 | `player_walk` | frames until the walk cycle advances |
| 1 | `player_buffer` | direction buffered during a step; `$FF` none |
| 2 | `player_blocked` | saturating count of refused steps |

`player_blocked` is there for the tests and the stability run: a movement test
that asserts "the player did not move" cannot tell a wall from a dropped input.
It counts **attempts**, not distinct obstacles — holding a direction against a
wall increments it once a frame, which is why the stability run reports figures
in the thousands rather than a small number. Note that the count scales with
the frame rate and not with the walking speed, so it is not comparable between
movement configurations.

---

## 3. Why the position is logical, and what that buys

`player_mt_x`/`player_mt_y` are coordinates in the map. They mean the same
thing whatever the viewport is showing. The screen position is computed by
`player_screen_pos` every frame and **stored nowhere**.

Assignment 006 §5 requires that separation. The reason it matters:

* **The camera becomes separable.** This held: M1-C's camera changed
  `player_screen_pos` and nothing else about movement, collision or animation,
  none of which know the camera exists. It was not quite "one subtraction" —
  see the correction below.
* **Collision is a map question.** The metatile under the player is
  `player_mt_x`, directly — no division, no subtraction of a scroll offset.
* **A save file can hold a position.** Two bytes, map-relative, meaningful
  across a power cycle. A screen position would not be.

### Metatile plus offset, not a 16-bit pixel position

A 16-bit pixel position is the obvious alternative. It was rejected:

| | 16-bit pixels | metatile + offset |
|---|---|---|
| Bytes | 4 | 4 |
| Finding the metatile under the player | divide by 16 — three shifts per axis, every collision query | it *is* the position |
| Step arithmetic | 16-bit add/subtract with carry | 8-bit |
| Sub-metatile position | one value | two values the step machine must keep consistent |

Collision happens at every metatile boundary, so making that lookup free is
worth making the step machine slightly more careful. The consistency is handled
in exactly one place, `advance_step`.

### Overflow, stated precisely

A map dimension is one byte, so a map is at most 255 metatiles in each axis and
the largest legal metatile coordinate is 254. A metatile coordinate therefore
cannot overflow a byte.

A **pixel** position in the map would: metatile 16 is already pixel 256. The
engine never computes one. `player_screen_pos` works from the player's offset
from the **viewport origin**, which is 0–15 metatiles by construction, so
`(mt - view) * 16 + offset` is at most `15 * 16 + 15 = 255` and fits a byte
exactly. That is not luck — it is why the viewport is 16 metatiles wide.

### What M1-C actually required — a correction to the paragraph above

The prediction was that "this arithmetic stays valid as long as the camera's
origin is what the player is measured against", and that a 16-bit pixel
position "would be needed only if something wanted a distance across a whole
map, which nothing does".

**Something did: the camera.** `cam_x`/`cam_y` are 16-bit world pixel
positions, because a 64-metatile-wide map is 1,024 pixels across. So
`player_screen_pos` now computes a **signed 16-bit intermediate** —
`player_mt * 16 + player_off − cam_shown` — and narrows to a byte only at the
end, once the result is known to be on screen.

The *conclusion* survives: the player's stored position is still two bytes and
still map-relative, and no absolute pixel position is stored anywhere. Only the
intermediate widened.

**The widening exposed a latent bug, which is the part worth remembering.**
`player_off_x` is two's complement: travelling left or up it holds −1 to −15 as
`$FF` down to `$F1`. M1-B added it as an *unsigned* byte and got away with it,
because the 8-bit result wrapped modulo 256 to the same value and the sprite
landed in the right place by accident. In 16-bit arithmetic the same expression
is wrong by exactly 256, and the camera jumped a full screen the first time the
player walked left. `CAMERA_SYSTEM.md` §5.

Widening an arithmetic path exposes sign errors the narrow path silently
absorbed. The M1-B code was not wrong; it was right for a reason that stopped
being true.

---

## 4. The metatile coordinate updates at the *end* of a step

For the whole eight frames of a step the player is "at" the metatile it is
leaving. `player_off_x`/`off_y` carry the visual progress; the logical position
commits only when the step completes.

This is a deliberate choice with a consequence worth knowing. A collision query
made mid-step answers about where the player **came from**. Movement never asks
mid-step — a new step can only begin when `player_step` is 0 — so the two never
disagree in M1-B.

**A later feature that needs the metatile the player visually occupies** — a
trigger tile, a damage floor, an encounter check — must account for it. The
honest options when that arrives are to commit the coordinate at the halfway
point, or to add a derived "occupied metatile" query. Neither is built now
because nothing needs it, and both are a line of code once something does.

---

## 5. Initial placement

`player_init` places the player at the centre of the current viewport:
`view + (8, 7)`. It runs after every scene load, because the viewport may have
moved and the map may have changed size.

**It does not search for an enterable tile.** If the centre is a wall the
player stands on the wall and simply cannot move in the blocked directions.
Searching would be map-dependent behaviour inside engine code, and a character
standing on a wall is a visible, diagnosable outcome rather than a silent
relocation to somewhere the map author did not choose.

The consequence is that **a map has to put an open metatile where the player is
placed**, and that is a real authoring constraint. The village map's fence gap
was moved to columns 7–8 for exactly this reason, and
`test_the_starting_tile_is_enterable` fails if a map forgets.

---

## 6. What a second entity would need

Not built. Written down so the shape is known before something needs it:

* the eleven bytes above become a record, and the variables become an array
  indexed by entity;
* `player_update` splits into `entity_update(index)` plus the input handling,
  which stays the player's alone;
* `ms_begin` / `ms_draw_16x16` already take an entity-agnostic position and
  frame and share an OAM cursor, so the renderer needs **no change** — draw
  order becomes sprite priority, which is why the player is drawn first;
* the 8-sprites-per-scanline limit starts to matter: four entities on one row
  is 8 sprites, and the fifth is dropped. That is when a flicker or priority
  rotation scheme becomes necessary, and not before.

NPCs are a later milestone and are **not** authorised.

---

## 7. Verification

| Claim | Evidence |
|---|---|
| Position is logical and screen position derived | `test_the_metasprite_is_where_the_logical_position_says` recomputes the screen position from the logical one and compares against real OAM |
| Starts where the map header's validated `spawn` says, on an enterable tile | `test_the_player_starts_where_the_map_header_says`, `test_the_starting_tile_is_enterable`, `test_the_player_spawns_where_the_map_says` |
| ~~Moves with the viewport when the region changes~~ | **superseded by M1-C** — there is no fixed viewport to move with. `EmulatedCameraTracking` replaces it |
| Never inside a blocking metatile | `test_the_player_never_ends_inside_a_blocking_metatile`, and the stability run samples it 30 times over 18,210 frames |
| State stays in range over a long run | the stability run's `player_state_out_of_range_events`, 0 |

All emulated figures come from this project's own emulator or from Mesen in
authentic mode. **Nothing here is evidence about real hardware**; physical
validation remains deferred to optional M9.
