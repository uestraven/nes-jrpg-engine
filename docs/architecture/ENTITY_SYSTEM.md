# The entity table

**Status: QUALIFICATION SUBJECT, NOT AN APPROVED ARCHITECTURE.** This page
describes what was built for M1-D.0 measurement under Assignment 008 §6–§14,
and the contract proposed on the strength of it. Assignment 008 §15 sets an
architecture review gate: nothing here is approved, and M1-D.1 is not
authorised.

**Authority:** Assignment 008 §6–§14.
**Measurements:** `docs/milestones/M1D0_REPORT.md`.
**Memory:** `PRODUCTION_MEMORY_MAP.md` §2g.
**Code:** `src/world/entity.s`, `src/world/metasprite.s`.

---

## 1. The four populations

Assignment 008 §7 insists these are not the same number, and the engine keeps
four separate counts because each one costs something different.

| Population | Where it lives | What it costs | Variable |
|---|---|---|---|
| **DEFINED** | ROM — 6 bytes per NPC | nothing per frame | — |
| **ACTIVE** | the RAM table — **12** bytes per slot | behaviour, every frame | `ent_count` |
| **VISIBLE** | recomputed, nothing stored | a camera-relative position and a range test | `ent_visible` |
| **RENDERED** | OAM — up to 4 entries | the metasprite placement | `ent_drawn` |

They differ in practice: on the large map with twelve defined, the measurement
run reports **12 active, 9 visible, 9 rendered**, and under the crowded layout
**12 active, 8 visible, 8 rendered**. A design that conflated them would charge
the per-entity draw cost for entities that are never drawn, and the capacity
recommendation would be wrong in the pessimistic direction.

**ACTIVE entities are simulated whether or not they can be seen.** An NPC that
stopped moving off screen would arrive in the wrong place when the player turned
round — a visible defect, not an optimisation. The price is that
`ent_update_all` scales with ACTIVE; it is **288 cycles per entity**, and an
active entity nobody can see still costs **471** once the draw pass's
visibility test is counted. That is the measured cost of the choice.

---

## 2. Storage: ROM definition, RAM state

### 2a. The ROM definition — 6 bytes, never copied

| Offset | Field | Purpose |
|--:|---|---|
| 0 | `ENT_DEF_MT_X` | spawn metatile X, signed offset from the map's spawn |
| 1 | `ENT_DEF_MT_Y` | spawn metatile Y |
| 2 | `ENT_DEF_BEH` | behaviour type |
| 3 | `ENT_DEF_FRAMES` | frame-table index — the appearance, by reference |
| 4 | `ENT_DEF_FLAGS` | the persistent `ent_flags` bits, e.g. `ENT_F_SOLID` |
| 5 | `ENT_DEF_INTERACT` | interaction id, reserved for M1-D.4 |

**Read from ROM every time it is needed, not cached.** Six bytes per NPC cached
would be 72 bytes of RAM at twelve, for fields read a few times a frame; the
read costs about 30 cycles through a computed pointer. §7 asks that map-wide NPC
tables not be loaded into internal RAM, and this is the same principle one level
down.

### 2b. The RAM state — 12 bytes per slot, parallel arrays

`ent_def`, `ent_mt_x`, `ent_mt_y`, `ent_off_x`, `ent_off_y`, `ent_dir`,
`ent_step`, `ent_pose`, `ent_walk`, `ent_flags`, `ent_timer`, **`ent_beh`** —
twelve arrays of `ENT_MAX` bytes in `src/world/ram_world.s`.

**Parallel arrays, not an array of structures, and the reason is the
instruction set.** Reaching field F of entity N in a 12-byte structure needs a
multiply and a pointer: `lda (ptr),y` after computing `ptr`. In parallel arrays
it is `lda ent_field,x` — one instruction, four cycles, no pointer. Over twelve
fields, twelve entities and sixty frames a second the difference is not a
micro-optimisation.

**`ent_def` is the slot's occupancy.** `ENT_FREE` ($FF) means empty; anything
else indexes the ROM definition. One byte of RAM points at six of ROM, which is
the whole of the ROM/RAM distinction §7 asks for.

### 2b-i. `ent_beh` — the cached behaviour classification

**The behaviour class is NOT derived per use any more.** Assignment 008-C.2
added `ent_beh`, copied out of the ROM definition record by `ent_set_state`
while that record is already open, and read with `lda ent_beh, x`. The routine
that used to derive it — `def_byte_beh` — is **gone**.

It cost **86 measured cycles** and ran **twice per active entity per frame**,
from `behaviour` and from `anim_advance`: **1,378 cycles on the binding frame,
55% of the entire entity update path**, to re-derive a byte that cannot change
while the entity exists. Removing it recovered **about 1,300 cycles a frame**
and is what closed the eight-active / three-rendered deficit.

| | |
|---|---|
| Written with a real value | **`ent_set_state`'s spawn loop, and nowhere else** |
| Cleared | `ent_init`, to `ENT_BEH_STILL` (= 0, which is what the removed routine returned for a free slot) |
| **Invalidation points** | **none** — there is no per-frame refresh and no runtime check, deliberately: one would cost most of what the cache saves |

**THE STANDING REQUIREMENT.** Any operation that changes an *instantiated*
entity's behaviour classification **must write `ent_beh` at the same time** —
a scripted NPC that stops pacing, a cutscene that takes control, an
interaction that changes a villager into a merchant. Nothing will catch an
omission at runtime. The protection is `EmulatedBehaviourCache`, which
compares every active slot against its ROM record across every population.

**Entire ROM definition records are still not cached.** One field is, because
that field was on the hot path and the other five are not.

### 2c. What deliberately is NOT stored

No entity owns a screen position, a metasprite address, a palette or an OAM
slot. Screen position is recomputed every frame from the committed camera and
discarded — the rule `player_screen_pos` already follows, for the reason M1-C
established twice: **a stored screen coordinate is stale the moment the camera
moves.**

---

## 3. Camera-relative positioning, and the sign

An entity's screen position is a **signed 16-bit difference** between two world
coordinates. The player's is not: the camera follows the player, so its screen
position is 0..255 by construction and 8-bit arithmetic sufficed for M1-B
and M1-C.

`ms_draw_16x16_at` takes `ms_px`/`ms_px_hi` and `ms_py`/`ms_py_hi` and tests the
high byte of every quadrant. `ms_draw_16x16` is now an 8-bit wrapper over it,
kept as the player's entry point because that signature is what M1-B and M1-C
qualified.

**The defect this prevents, concretely.** A metasprite whose left edge is at
screen −8 has its right half plainly visible at x 0–7. Computed as an unsigned
byte, −8 is 248, which is inside the 0..248 the old clipping test accepted — so
the left half would have been drawn at the **far right** of the screen.
`EmulatedEntityRendering.test_an_entity_crossing_an_edge_places_only_its_visible_quadrants`
is the check, and
`EmulatedEntityOracleNegativeControls.test_the_count_oracle_notices_an_extra_sprite`
is the proof that the check can fail.

The visibility window is **−15..255 in X and −15..239 in Y** (`ENT_MARGIN`),
because a 16-pixel metasprite may legitimately straddle an edge. The cheap test
comes first: the whole draw pass costs **183 cycles** for an entity it rejects
and **948** for one it places, so an
off-screen entity costs about a fifth of a drawn one.

---

## 4. Ordering and priority

**Composition order is priority, and that is the hardware's rule.** OAM slot 0
has the highest priority and is the last sprite the PPU drops when more than
eight land on a scanline. So:

1. `ms_begin` resets the write cursor to slot 0 and parks all 64 entries.
2. `player_draw` runs **first** and takes slots 0–3.
3. `ent_draw_all` runs second, in table order, and takes what is left.

**The player therefore cannot be the sprite that disappears**, which is the one
property §9 asks for by name. No rotation, no sorting, no flicker is
implemented: §9 asks that a bounded deterministic ordering or rotation policy be
*evaluated*, and `M1D0_REPORT.md` §7 is that evaluation and its recommendation.

A metasprite is refused **whole** when fewer than four OAM slots remain, and the
refusal is counted in `ent_refused`. Half a character is harder to diagnose than
no character, and an entity silently missing is exactly what a benchmark must
not do.

---

## 5. The per-frame order, and why

From `src/world/demo.s`:

```
wait_frame → handle_input → player_update → ent_update_all
           → camera_update → stream_update → camera_commit
           → player_draw → ent_draw_all
```

**Entities update before the camera and draw after it**, for the same reason
the player does: behaviour decides where a thing *is*, and only the committed
camera can say where that *appears*. Composing before `camera_commit` would show
every entity one pixel out of place whenever the camera moved.

---

## 6. The benchmark harness, and what is not production

`ENT_MAX = 12` is the **benchmark** capacity, chosen because §8 asks for
populations up to twelve to be measured. The recommended production capacity is
a separate question answered by measurement in `M1D0_REPORT.md` §8.

Three things are explicitly benchmark-only:

* **Behaviour is synthetic** — stand, animate, pace horizontally, pace
  vertically. §8 permits this and forbids production dialogue, story events and
  pathfinding.
* **The NPC definitions are a static table in `WORLDRO`, not a section of the
  compiled map.** Adding an NPC table to the map format is M1-D.1's work and
  §15 gates it. A benchmark that changed the map format would commit the project
  to a format before the architecture it serves had been approved.
* **The benchmark NPCs use the player's frame table**, so they look like the
  player. §8 forbids finished NPC artwork, and for a cost measurement what a
  sprite depicts is irrelevant — four OAM entries cost the same whatever is in
  them.

`SELECT` cycles the population through **ten** states; the vertical-blank band
instrument moved to **B held + SELECT**. `docs/hardware/DEMO_QUICK_START.md`
documents both. Two of the ten are resource fixtures rather than population
steps: **state 8 is eight active with three rendered and every entity
stationary**, retained unchanged so the measurements taken before movement
worked stay comparable, and **state 9 is the same population moving**. The
count is read from the sources by the tests rather than hardcoded — a
duplicated copy of it has already produced a false failure.

**No benchmark NPC moved before Assignment 008-C.1.** `can_step` compared the
raw `mt_flags` byte against `COLL_OPEN` instead of masking out the collision
class in bits 5–6, and only one metatile in the whole tileset has a raw byte of
zero, so 83 of 84 were refused. The root cause was `can_step`'s own header
comment, which claimed `player_terrain_at` returns a decoded collision class;
it returns the raw byte. Both paths now go through the `mt_collision` macro in
`world.inc` so they cannot diverge again, and `HostCollisionClassification`
asserts it.

---

## 7. What is measured and what is not

| Claim | Class |
|---|---|
| RAM, zero page, OAM and stack use at every population | **measured** — linker map and emulator |
| Per-entity CPU cost, fixed and marginal separated | **measured** — Python verification emulator, cycle counted |
| OAM occupancy, sprites per scanline, dropout | **measured** — both the Python emulator and authentic Mesen 2.1.1, sprite limits intact |
| Zero missed deadlines at two entities | **measured** — both mechanisms |
| **Twelve distributed** entities miss deadlines on a row crossing | **measured.** The boundary was four at M1-D.0, eight after Lever 0, twelve after Lever 1, **back to eight** when 008-C.1 made the entities actually move, and **twelve again** after 008-C.2's behaviour cache — at which point the twelve-entity *crowded* layout became clean too. Pinned from both sides; it has objected **four** times when a capacity claim went stale |
| Completed steps in all four directions, one pixel per frame, the logical metatile held until completion, no movement when refused | **measured** — `EmulatedEntityMovementCoverage`, instruction-level |
| Spawn placement of every entity in every population | **measured against an independent oracle** — `EmulatedSpawnClamp`, 1,536 clamp inputs and 68 placements |
| What a cheaper draw path or a split row crossing would allow | **calculated**, from measured components. Not implemented, not qualified |
| Cost of music, dialogue or event systems | **estimated**, from the platform's conventions. Reservations, not qualification |
| Behaviour of any of this on a real NES | **no evidence.** Optional M9 |

## 7a. The accepted resource envelope — M1-D.0, closed

| | |
|---|--:|
| Active NPCs | **8** |
| **Rendered NPCs, recommended workload** | **3** |
| Worst measured idle at 3 rendered, sustained 36,232 frames | **4,571** |
| **Margin on the 4,500-cycle reservation** | **+71** |
| Free internal RAM | 541 of 2,048 |

**This is a qualified synthetic resource envelope, not an unconditional
production capacity guarantee.** Four constraints bind any future entity
system — `M1D0_CLOSURE.md` §2:

1. **Four rendered NPCs can violate the reservation** (−511 to −161 measured,
   all row crossings) and also exceed the four-metasprite scanline limit.
   **Three rendered is binding on both axes.**
2. **Eight synchronized movement decisions during row streaming violate it**
   by **−567**. The benchmark is safe only because it phases the behaviour
   timers (`ent_timer = slot * 8 + 8`).
3. **A behaviour classification change must write `ent_beh` explicitly** —
   §2b-i.
4. **Sampled cycle measurements are not an exhaustive worst case.** 1,200 of
   36,232 frames were measured instruction-level; the binding class 23 times.

**The sustained run rendered more than three NPCs on 42.1% of its frames**,
because the fixture's NPCs pace and nothing manages visibility. Its duration
is **not** evidence that eight-active / three-rendered was maintained
throughout. Production visibility and activation management is M1-D.2's
subject.

---

**Every CPU figure published before Assignment 008-C.1 describes stationary
entities**, because of the `can_step` defect above. The population, OAM,
sprite-per-scanline and VRAM figures from that period stand — they do not
depend on movement. The per-entity costs, capacities and deficits do, and the
corrected baseline is in `M1D0C_REPORT.md`: the eight-active / three-rendered
deficit is **983 cycles** on a moving fixture, not the 867 measured when
nothing moved.

**Movement turned out to be cheaper than refusing to move.** `step_advance` is
48 cycles; a movement *decision* is about 247, and a mid-step entity skips
`anim_advance`'s behaviour lookup entirely. So the binding frame is the one
where entities are **idle and evaluating**, not the one where the most are
moving.
