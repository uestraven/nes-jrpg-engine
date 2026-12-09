# Map transitions

How the player gets from one map to another. This is the living description of
the **final** M1-D.1 implementation; the candidate comparison that produced
its presentation is history and lives in
`docs/milestones/M1D1_TRANSITION_REVIEW.md`.

Read with `MAP_FORMAT.md` for the record layout in context,
`MOVEMENT_AND_COLLISION.md` for what a "completed step" means, and
`CAMERA_SYSTEM.md` for what a scene load rebuilds.

---

## 1. What a transition is

A **transition** is a connection from one metatile of one map to one metatile
of another, triggered by the player walking onto it. It is entirely
**data-driven**: the records live in the compiled map resource, the runtime
only scans and applies them, and adding a connection means editing a map's
JSON and rebuilding.

There is no scripting, no conditional connection, no locked door and no
trigger type other than walk-on. Those are not oversights; nothing beyond
this is authorised for M1-D.1.

---

## 2. The record, and where it lives

Map format **3**. The header is 20 bytes; the transition count is at offset
18, and the records follow the header.

| offset | bytes | meaning |
|--:|--:|---|
| 0 | 1 | trigger metatile X, in this map |
| 1 | 1 | trigger metatile Y, in this map |
| 2 | 1 | destination map id |
| 3 | 1 | entry metatile X, in the destination |
| 4 | 1 | entry metatile Y, in the destination |
| 5 | 1 | facing on arrival (`DIR_*`) |

**Six bytes, and 16 records maximum per map** (`MAX_TRANSITIONS_PER_MAP` in
`tools/gen_world_assets.py`). The cap exists because the count is one byte
and the runtime scan is linear; the compiler refuses a seventeenth rather
than letting the runtime truncate.

The records are read **through window B as data** and never executed —
`BANKING_CONTRACT.md` rule 11. `map_trans_ptr` (2 bytes, zero page) and
`map_trans_count` (1 byte) are set by `world_load_map`.

### 2a. Everything the compiler refuses

A transition that is wrong in any of these ways is a **build failure**, not a
runtime surprise. `validate_transitions` in `tools/gen_world_assets.py`:

* a destination map name or id that does not exist;
* a trigger outside this map's bounds;
* a trigger on a metatile the player cannot walk onto — such a transition
  could never fire, so it is a silently dead connection;
* two transitions on one metatile — the runtime scan takes the first and the
  second is dead code that reads as working;
* an entry coordinate outside the destination map;
* an entry coordinate whose metatile is not `open` — the player would arrive
  inside a wall and be stuck, the same failure a bad spawn causes;
* an unrecognised facing;
* an unknown or misspelled field, because a silently ignored field is a
  transition that does not do what the author wrote.

One-way connections are **reported and allowed**: a cliff edge or a trapdoor
is legitimate, so the pipeline must not refuse them.

`HostTransitionCompilerValidation` exercises every one of these rejections
against the real authored map set. The compiler already caught one genuine
authoring error this way — an interior door placed on a wall metatile.

---

## 3. The lifecycle

### 3a. Detection, at the logical movement boundary

`player_arrived` is set by `advance_step` on the frame a metatile step
completes. `player_update` then calls `trans_check` — **once per completed
step, never mid-step.** That is the only correct place: a trigger evaluated
mid-step would fire while the player is visually between two tiles.

`trans_check` clears a stale suppression, then linear-scans the record list
for the player's metatile.

### 3b. Arrival suppression

On arrival the engine records the arrival tile in `trans_sup_x`/`trans_sup_y`
and sets `trans_sup_valid`. While that is live, a matching trigger does
nothing. `trans_check` clears it as soon as the player's metatile differs.

**Why it is keyed to a position and not a flag.** The first implementation
used a bare one-shot flag and made interiors impossible to leave: the flag
was consumed by the arrival, and the next trigger — the exit the player was
standing next to — was suppressed instead. Suppressing *one tile* is what
lets the player walk directly onto an adjacent exit.

In the current demonstration topology **no arrival tile is also a trigger**,
so the suppression is insurance rather than load-bearing.
`test_arrival_suppression_is_armed_at_the_arrival_tile_and_clears` verifies
the state machine directly for exactly that reason — a test that crossed a
door and observed "no bounce" would pass with the suppression deleted — and
it asserts the topology fact, so authoring an overlap makes it say so.

### 3b-i. Destination validation, before anything is committed

`trans_check` reads the record's four destination fields into scratch and
calls **`trans_validate`** before writing any observable state. It refuses:

* a map id that is not below `WORLD_MAP_COUNT`;
* a header whose magic is not `MP` or whose version is not
  `WORLD_MAP_VERSION`;
* an entry coordinate outside the **destination's** width or height;
* a facing that is not one of the four directions;
* an entry metatile whose collision class is not `COLL_OPEN`.

Carry set means refuse: nothing is committed, the refusal is counted through
`count_error`, and the player simply stands on the trigger with the source
map, their own position and the presentation all untouched.

**Why this is needed when `world_load_map` already validates.**
`world_load_map` does check the id, the magic and the version, and it commits
no state when it refuses — and `load_scene` then redraws the map that is still
loaded, which is coherent on its own and deliberate. **The player was the
incoherent part.** `trans_check` had already set `entry_valid`, so
`player_init` consumed the record's entry coordinates and placed the player at
them *in the map that was still loaded*, at a position never checked against
that map's bounds or collision data — and the fade ran, presenting a
transition that had not happened. A malformed destination applied its player
placement to the source scene. That is a partially applied destination, which
the validation contract forbids.

**It reuses the existing mechanisms** rather than inventing parallel ones: the
same `world_map_table`, the same `MAP_OFF_*` offsets and magic/version
constants `world_load_map` checks, the same `mt_flags` table and the same
`mt_collision` macro the player's own collision query uses. It uses
`tmp0`–`tmp5` and `ptr` only — **no new persistent RAM**.

**What it is not.** Not a transactional resource loader, and it checksums
nothing. A deliberately corrupted ROM can still defeat it; that is excluded
from scope. The asset compiler refuses every one of these conditions at build
time, so `trans_validate` is a runtime backstop for a malformed *resource*,
not a substitute for the compiler.

`EmulatedMalformedTransitionRecords` injects each malformed case into the
emulated cartridge's PRG — the compiler makes them unauthorable — and asserts
the refusal is coherent. It carries a negative control that walks the
**unmodified** record through the identical harness, because without it all
five refusal tests would pass against a transition system that simply never
fired. Against a build with `trans_validate` bypassed, **five fail and the
control still passes.**

### 3c. Application

`trans_check` sets `demo_map` to the destination, stores the entry
coordinates and facing in `entry_*`, sets `entry_valid`, and sets
`trans_pending` and `trans_was_walk`. `player_update` then returns
immediately: the rest of the frame is abandoned because the map the player
was standing in no longer applies.

`main_loop` picks up `trans_pending` at the top of the next iteration and
runs the fade and the scene load. `player_init` consumes `entry_valid`
**once**, placing the player at the authored tile and facing, and seeds the
suppression with it.

### 3d. The scene load

`load_scene` runs in forced blank and rebuilds everything that is a property
of the map: banking, the map resource, the region, both background palettes
and the sprite palette, nametable mirroring, the player, the camera and its
clamps, the entity population, and the streamer. Then it composes the
destination's sprites and flushes them to OAM (§5) before unblanking.

**`ent_set_state` runs here**, which respawns the population and
reinitializes `ent_beh`. That matters: 008-C.2's behaviour cache has one
initialization point, no invalidation point and no runtime check, so if this
were ever reordered out of the scene load the cache would silently describe
the previous map's entities and nothing rendered would look wrong.
`test_the_behaviour_cache_is_reinitialized_at_every_destination` pins it.

**A walked transition resets `demo_region` to 0**, so the destination always
opens at its first region. The diagnostic A button already did this when *it*
changed map; a walked transition did not, and arriving in a map with fewer
regions than the inherited index made `apply_region` compute an origin outside
the destination, so `world_set_view` rejected it — one engine error and a
blank screen. Found by the 18,100-frame authentic stress run, not by any
targeted test, because none of them cycled the region before crossing a door.

**Direct scene loading is retained** for initialization, the diagnostic map
selector and region changes. `trans_was_walk` is the single flag that
distinguishes a walked transition from those, and it is the only thing that
decides whether the fade runs.

---

## 4. The presentation: the approved twelve-frame fade

**Owner-approved, and locked.** The owner validated it by hand and selected
it over the abrupt alternative; `M1D1_TRANSITION_REVIEW.md` is the record.

```
    rendering ON    fade out    12 frames, palette writes through the queue
    rendering OFF   the load    ~26 frames of hard black, unavoidable
    rendering ON    fade in     12 frames, the exact reverse
```

The ramp is `1,1,1,1,2,2,2,2,3,3,4,4`, held in `fade_seq`. Both loops index
that one table — `fade_out` upward, `fade_in` downward — so the fade-in is
the reverse of the fade-out structurally rather than by a second table that
could drift.

**The fade cannot animate inside the load.** `ppu_render_off` clears the
PPUCTRL NMI bit and zeroes `nmi_ready`, and zero NMIs are serviced across a
scene load, so the queue is not drained while the screen is blank. The fade
brackets the blank; it does not shorten or hide it.

**The ramp's shape is not arbitrary and must not be "tidied".** Measured mean
screen brightness per level, against an unfaded 61.5: level 1 is **27.5**,
level 2 **12.7**, level 3 **4.5**, level 4 **0.0**. The steps are nowhere near
even — one level removes more than half the brightness — so levels 3 and 4 do
almost no visible work. The superseded six-frame candidate spent three of six
frames there and the owner **could not perceive it as a fade at all**. This
ramp spends eight of twelve in levels 1 and 2 and measures ten visible frames
against that candidate's four.

`HostApprovedFadeRamp` holds the ramp as a literal and fails if it changes,
deliberately duplicating the values so the test cannot move with the code it
pins.

Other properties, all verified:

* **Both layers fade.** The sprite palette is darkened with the background,
  so the player does not stay bright while the world goes dark.
* **`$3F10` mirrors `$3F00`**, so the sprite write starts at `$3F11` and
  covers three entries rather than writing the backdrop a second time from a
  different base.
* **The destination arrives already dark.** `world_load_palettes` and
  `ms_load_sprite_palette` apply `fade_level` too, so the forced-blank palette
  write lands at the intended darkness instead of being a full-brightness
  frame.
* **`$0D` is refused** at build time and again at runtime; `$0F` is this
  project's black.
* **44 of the 84-byte VRAM budget** per fade frame, in five queue commands.
  The streamer is idle during a fade, so the budget is free.
* **Zero steady-state cost.** Outside a transition `fade_level` is 0 and
  `fade_colour` returns on its first branch.

---

## 5. The OAM flush, and the defect that required it

**`load_scene` performs the OAM DMA itself, in forced blank, before
unblanking.** `OAM_DMA_NOW` in `src/oamdma.inc` is the one definition of that
sequence, shared with the NMI handler.

This is not decoration. `ppu_render_on` re-arms `oam_dirty`, but the NMI's
DMA is gated on `nmi_ready` as well; `ppu_render_off` zeroes `nmi_ready` and
only `wait_frame` sets it — a whole frame **after** rendering resumes. So the
first visible frame of every scene load was drawn from the PPU's internal OAM,
still holding the **previous map's** sprites: one frame, 16.6 ms, of the player
and NPCs at their source-map positions over the destination's background,
sometimes in a different population.

The owner found this by playing. Every automated check had passed it, and the
reason is worth keeping: the Mesen check read real sprite RAM, but at the
**frame boundary** — after that frame's DMA — and compared it against the
frame just *rendered*, drawn from OAM as it stood *before* that DMA. Video and
sprite state were one frame apart, so a composition stale for exactly one
frame agreed with itself across the gap.

A macro rather than a routine so the vertical blank pays no `jsr`/`rts`, and
one definition so the two expansion sites cannot drift. **It is not a second
OAM path**: both move the same shadow `metasprite.s` composes and consume the
same `oam_dirty` flag. The flush lives in the production ROM rather than in
the shared `ppu_render_on` because the diagnostic ROM is an accepted release
artifact whose bytes a test pins, and a production-only defect must not change
it.

`EmulatedTransitionSpriteComposition` samples at `VBLANK_END` — the instant
that determines what a frame is drawn from, which is the sampling point the
old check got wrong.

---

## 6. Cost

**The transition system costs nothing on a frame where no step completes**,
because `trans_check` does not run. On a step-completion frame:

| | cycles |
|---|--:|
| 1 transition record (interior, overworld, storeroom) | **101** |
| 3 transition records (village) | **166**, worst measured |
| per additional record | ~32 |
| the 16-record format maximum, computed | ~**580** |

**166 cycles is 0.56% of a frame and 3.7% of the 4,500-cycle future-system
reservation.** Averaged over a sixteen-frame step that is 10.4 cycles a frame
— a figure which is true and which describes no actual frame, and is reported
last for that reason.

`tools/measure_transition_cost.py` measures this from the routine's entry
until its `rts` has returned, by stack depth rather than by address range: a
first attempt took the extent from the next symbol in the debug file, found a
**local label** 19 bytes in, and reported 20 cycles for a routine that costs
an order of magnitude more.

---

## 7. What this is not

* **No multi-frame or distributed scene loading.** The load is one forced
  blank, ~26 frames, ~430 ms, and that duration is owner-accepted. It is a
  property of this loader and **not** a hardware-imposed minimum; no loader
  optimization has been attempted.
* **No configurable transition-effects framework.** One presentation, chosen
  by the owner. `trans_style` and the selection gesture are gone.
* **No screen wipe.** Refused analytically: it needs either a per-frame
  nametable rewrite that collides with the streaming budget, or a timed IRQ
  that invariant 7 forbids. `M1D1_TRANSITION_REVIEW.md` §4.
* **No interaction, dialogue or conditional connection.** Not authorised.
