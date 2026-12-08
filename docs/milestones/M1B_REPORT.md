# M1-B — player movement, collision and animation

Engineering handoff. Engineering Assignment 006, §5–§20.

**Date:** 2026-12-06
**Branch:** `m1b-player-movement`
**Push state:** no push was performed by the engineering session, and no tag
exists. One commit — `04d06a5`, the §4 palette correction — was pushed to
`origin/m1b-player-movement` by the repository owner on 2026-12-06 at 22:55
UTC. Everything after it is local only, and `origin/main` is 23 commits behind
local `main`. Corrected and evidenced in `M1B_HOLD.md` §3.

---

## 0. Summary

The engine has something that moves. A reusable player entity walks four
environments on a 16-pixel grid with smooth two-pixel interpolation, collides
with terrain read from the compiled map data, animates in four directions, and
is drawn as a native 16 × 16 metasprite through the accepted M0 OAM path. The
camera is fixed, which is what this milestone specifies.

| | |
|---|---|
| Host, tool and emulated tests | **361**, OK, up from 298 |
| Mesen qualification, world items | **145 assertions across 3 items, 0 failed** |
| Stability run | **18,210 frames / 303.0 emulated seconds**, the player walking for **15,420** of them |
| Missed frame deadlines | **0** |
| Determinism | both ROM targets byte-identical across independent clean builds |
| Accepted M0 diagnostic ROM | **unchanged** — exactly 7 bytes differ, the embedded build identifier, now asserted by a test |
| Owner-playable package | `release-demo/`, 8 of 8 checksums verified |

Two things found by instrumentation rather than by looking at the screen, both
fixed, both now pinned by tests: a sprite-clipping threshold one row too strict
that dropped half the character on the bottom viewport row, and a one-frame
hitch at every metatile boundary. §13.

---

## 1. Section 4 carried forward: the palette correction

Assignment 006 §4 was completed and accepted before this work began
(revision `04d06a5`, owner: "technically accepted"). Every attribute byte now
carries a separate palette for each 16 × 16 metatile.

What M1-B adds to it: **all four demonstration environments now use the
capability.**

| Environment | Attribute bytes carrying more than one palette |
|---|---|
| village | **4** of 64 |
| interior | **2** of 64 |
| overworld (region 0) | **1** of 64 |
| palette test pattern | **44** of 64 |

M1-A's figure for the first three was 0 of 64 in each. Full record:
`docs/milestones/M1A_ERRATUM.md`.

---

## 2. The reusable player entity (§5)

`src/world/player.s`, 11 bytes of zero page plus 1 for the OAM cursor.
Architecture: `docs/architecture/PLAYER_ENTITY.md`.

**The position is logical.** `player_mt_x` / `player_mt_y` are coordinates in
the **map**, in metatiles, and mean the same thing whatever the viewport shows.
The screen position is derived every frame by `player_screen_pos` and stored
nowhere. That is what §5 requires and what makes M1-C's camera a change to one
subtraction rather than a change to movement and collision.

**Why metatile + offset rather than a 16-bit pixel position.** Both are four
bytes. The metatile coordinate *is* the collision lookup — no divide by 16 on
every query, which is the operation collision performs at every step — and the
step arithmetic stays 8-bit. The cost is that a sub-metatile position is two
values, which one routine keeps consistent.

**Overflow, stated rather than left to be discovered.** A map dimension is one
byte, so a metatile coordinate cannot overflow. A *pixel* position in the map
would: metatile 16 is already pixel 256. None is ever computed. The player's
offset from the view origin is 0–15 metatiles by construction, so
`(mt - view) * 16 + offset` is at most `15 × 16 + 15 = 255` — fitting a byte
exactly, which is not luck but the reason the viewport is 16 metatiles wide.

**What is honestly not reusable yet:** there is one entity and its state is in
fixed variables rather than an array. `PLAYER_ENTITY.md` §6 records the shape a
second would take — including that the metasprite renderer needs no change —
rather than building it.

---

## 3. Four-directional movement with pixel interpolation (§6, §7)

`docs/architecture/MOVEMENT_AND_COLLISION.md`.

| | Value |
|---|---|
| Grid | 16 pixels — one metatile |
| Speed | 2 pixels per frame |
| Step | 8 frames, 133 ms at 60.0988 fps |
| Diagonals | none |

`MOVE_PX_PER_FRAME × MOVE_STEP_FRAMES` must equal `MT_PIXELS` or the player
arrives between metatiles and every later collision query is against the wrong
tile. `test_a_step_crosses_exactly_one_metatile` asserts it instead of trusting
the comment.

Interpolation is measured frame by frame, not just at the endpoints:

```
frame   1    2    3    4    5    6    7    8
off_y  -2   -4   -6   -8  -10  -12  -14    0   (and mt_y -= 1)
step    7    6    5    4    3    2    1    0
```

**Direction priority: up, down, left, right.** A D-pad reports two directions
at once constantly as a thumb rolls between them. Any fixed order is arguable;
what matters is that it is in one routine, documented and tested, because an
unspecified order shows up as a character that occasionally goes the wrong way
and is very hard to attribute later.

**Input buffering**, one direction deep: a press during a step is applied when
the step completes. Beaten by a held direction, because the buffer covers the
gap between a press and the end of a step and must not override what is being
asked for now. Consumed whether or not the step succeeds — a buffered direction
that survived a refusal retries against the same wall every frame and looks
like a stuck controller.

---

## 4. Terrain collision (§8)

From `mt_flags` bits 6–5, compiled from authored tilesets.

| Class | M1-B |
|---|---|
| `open` | enterable |
| `solid` | blocks |
| `water` | **blocks**, and stays a distinct class |

Terrain class is **not** consulted. `doorway` is enterable because its
*collision* class is open, not because the engine knows what a door is.

**Tested before the step and refused whole.** No partial movement, nothing to
back out of, so the player is never inside a blocking metatile at any point
rather than merely at rest. The facing still changes on a refusal: it is the
only acknowledgement of a press that cannot move, and it is how a player lines
up with a doorway.

**The map edge is checked before anything reads the map.** One metatile past
the edge would read the next map's data, and the player would walk through a
wall into terrain from a different scene. Decrement cases check for coordinate
0 first, because `dec` on 0 wraps to 255 and 255 is inside a large map.

Water keeps its own class rather than being aliased onto solid because the map
data carries the distinction and a later milestone will want it — a boat, a
bridge, a swimming state.

---

## 5. Native metasprite rendering (§9)

`src/world/metasprite.s`, `docs/architecture/METASPRITE_RENDERER.md`.

Composes into the **existing** OAM shadow page at `$0200` and the **existing**
DMA in the NMI handler. Nothing about the accepted M0 frame handler changed;
the only new thing is what fills the buffer.

16 × 16 is **four 8 × 8 sprites, not two 8 × 16**, because 8 × 16 is a global
`PPUCTRL` mode bit — every sprite on screen becomes 8 × 16 — and choosing it
for the player would constrain every later sprite in the game.

`ms_begin` parks all 64 Y bytes every frame. That is 64 stores and it makes a
forgotten sprite impossible; tracking last frame's count and clearing the
difference is a bug waiting for the first frame that draws fewer.

Each quadrant is clipped independently against thresholds taken from the
hardware reference rather than guessed — see §13 for the two I got wrong first.

**The 8-sprite limit is not worked around.** One metasprite is 2 sprites on any
scanline it covers, so M1-B uses 2 of 8, counted from real OAM by
`test_the_player_stays_within_two_sprites_per_scanline`. Nothing flickers or
reorders, because with one entity there is nothing to evade and a mechanism
built now for a crowd that does not exist is the speculative work the project's
rules forbid.

---

## 6. Directional standing and walking animation (§10)

`docs/architecture/ANIMATION.md`. Twelve frames of **original** artwork: four
facings × three poses (stand, step A, step B).

The frame index is `facing * 3 + pose`, computed arithmetically, so the
compiled order is load bearing in both directions — the asset pipeline
**refuses** a sprite set whose facings are not `down, up, left, right` or whose
first pose is not `stand`, because a reordered sheet would make the character
face the wrong way and the defect would be attributed to the artwork.

Two walk poses alternating every 4 frames — twice per step. The timer is not
reset between steps, so a long walk is one continuous cycle rather than the
same foot restarting at every boundary. A step starts on a walk pose, not the
standing pose, or a single step looks like a slide.

**No horizontal flipping.** The OAM attribute byte could halve the artwork, but
a mirrored character has its features swapped sides, and the whole set is 768
bytes of a 256 KiB CHR ROM. `test_every_facing_uses_different_artwork` asserts
the four standing frames encode differently — if two were identical, a flip
would have been the cheaper answer and the artwork would be lying about being
four-directional.

---

## 7. Fixed-camera exploration (§11)

The player is confined to the metatiles the viewport is showing. A step whose
target is outside it is refused by the same routine as a collision and counted
the same way.

**This is a limitation of the milestone, not of the engine** — two comparisons
in `target_metatile` — and it is deliberately not disguised as a wall: the
region selector moves the viewport and the player goes with it, so every part
of an oversized map is reachable.

`test_the_player_cannot_leave_the_fixed_viewport` uses the overworld's *second*
region, where the viewport edge is not also the map edge, so it tests
confinement rather than the bounds check.

**Controls were reassigned**, as §11 asks, because the D-pad now belongs to the
player:

| | |
|---|---|
| D-pad | walk |
| A | next environment |
| B | next region of the current environment |
| SELECT | timing band |
| START | reset counters |

---

## 8. The sprite asset pipeline (§12)

`docs/architecture/SPRITE_PIPELINE.md`. An extension of the existing pipeline,
not a second one.

Frames are authored as whole 16 × 16 text grids — a character drawn in quarters
is a character nobody can see while drawing it — and split into native tiles at
compile time. Colour 0 is **transparency**, not a colour, which is the one
place the sprite format differs meaningfully from the background tile format.

Compiled into CHR unit 4, which the MMC3 maps to the **sprite** pattern table
at PPU `$1000` through R2. Units 0–3 are the background table, and the pipeline
rejects a sprite set that would land there and overwrite the tileset — a defect
that would look like corrupt scenery rather than a misplaced sprite.

12 rejection tests, one per branch. A frame defined but unused is a **warning**,
not an error: a sheet may hold work in progress, but artwork nobody draws is
usually a typo in a name.

---

## 9. Memory (§13)

Read from the linker map, not from the source.

| Region | M1-A | M1-B |
|---|---|---|
| Zero page | 80 | **87** |
| OAM shadow | 256 | 256 |
| PPU queue | 256 | 256 |
| Working memory (BSS) | 149 | 149 |
| **Internal RAM free** | — | **1,224 of 2,048** |

The player cost **14 bytes** of zero page (11 state + 1 OAM cursor + 2 for the
blocked counter), and the M1-A provisional reservation it replaced was **10**.

That 4-byte miss is worth recording, because it is the argument for reserving
small: three of the four guesses in the reservation were wrong. A 16-bit
sub-pixel position was the obvious model and was rejected once implemented;
`player_anim` turned out to be two bytes; and nothing anticipated the step state
machine or the input buffer, which are four bytes between them. Had the
reservation been 40 bytes the mis-estimate would have been invisible and the
layout would have been built around a position model that was never used.

### ROM

| | Bytes |
|---|---|
| PRG non-fill total | 5,147 of 524,288 |
| bank 0 — tileset + sprite resource | 135 |
| bank 1 — four maps | 1,902 |
| bank 62 — renderer, player, metasprite, demo | 1,501 |
| bank 63 — boot, scheduler, services, vectors | 1,609 |
| CHR | 100% by construction; sprites occupy unit 4, 768 bytes |

---

## 10. Timing (§13)

`docs/architecture/PRODUCTION_FRAME_TIMING.md` §2. Measured with the player on
screen, 300 frames.

| | M1-A | M1-B |
|---|---|---|
| VRAM bytes per frame | 0.00 | **0.00** |
| OAM DMA per frame | 0.00 | **1.00** |
| PPU register writes per frame | 4.00 | **261.00** |
| Main-thread slack | 2,065 iterations ≈ 28,910 cycles | **1,900 ≈ 26,600** |
| Missed frame deadlines | 0 | **0** |
| Scene load, VRAM bytes | 1,040 | **1,044** |

**The jump from 4 to 261 register writes is not VRAM traffic.** The
instrumentation sees OAM DMA as 256 writes to `$2004`. They do not go through
`$2007` and do not count against the 96-byte queue budget, which is why the two
figures are reported separately rather than summed.

**The player costs about 2,300 main-thread cycles a frame** — 8% of 29,780 —
and the main thread still has 89% of the frame idle.

**The scarce resource moved.** OAM DMA is 513 or 514 cycles of a 2,273-cycle
vertical blank, about **23%** of it, and the frame handler performs it first.
The 96-byte queue budget was derived against a vertical blank with nothing else
in it. The 96 bytes are still entirely unspent, but **whether 96 is still the
right ceiling is a question M1-C must re-derive rather than inherit**, and the
timing document says so.

Scene load is 1,044 bytes, not 1,040: 960 nametable + 64 attribute + 16
background palette + **4 sprite palette**. The qualification now asserts the
exact figure rather than logging it.

Also measured, instruction by instruction under this project's emulator: one
scene load's forced blank is **89,358 cycles, 3.00 NTSC frames, 27,643
instructions**.

---

## 11. Automated test results (§14)

**361 tests, OK, in 273.8 s.** Up from 298 at the end of §4.

| Class | Count | Proves |
|---|---|---|
| `Host*` | **169** | the built artifacts and compiled resources are well formed |
| `Tool*` | **64** | the verification emulator is correct — unchanged by M1-B |
| `Emulated*` | **128** | the ROM behaves correctly under a hardware model |

New in M1-B: **33 host tests** (sprite encoding, frame order, 12 pipeline
rejection paths, the movement-constant relationships, and 3 asserting the
accepted diagnostic ROM is unchanged) and **38 emulated tests** across
movement, collision, camera confinement, animation, the metasprite, edge
clipping, input buffering and the demonstration counters.

The class prefixes are load bearing, per `CLAUDE.md` §5: a reader of the output
can tell a claim about a build artifact from a claim about behaviour under a
hardware model. No test in this milestone makes a claim about real hardware,
because none can.

### Mesen qualification

The **whole** suite was re-run on this revision, not only the world items, so
the M0 foundation is covered too: **27 items, 965 assertions, 0 items failed**.
That includes the M0 109,000-frame diagnostic stress run (473 s), the twelve-
process save chain, the determinism pair and the execution-mode guard.

The three M1-B items, **145 assertions, 0 failed**:

| Item | Assertions | Wall clock |
|---|---|---|
| `world-render` | 110 | 2.0 s |
| `world-timing` | 13 | 4.5 s |
| `world-stress` | 22 | 91.3 s |

The `mode-guard` item reports exit 95 and two failed checks **by design**: it is
the negative control that deliberately attempts a mutating emulator call in
authentic mode, and the guard refusing it is the pass. An item that could not
fail would not be testing the guard.

All in **authentic** execution mode: every transition is a controller press
through `emu.setInput`, and the harness guard replaces the mutating entry
points. `mutating_calls: 0` is recorded in the evidence.

The attribute verification reads **all four palette fields of all 64 attribute
bytes** out of Mesen's own PPU memory and compares them against the compiled
resources; the OAM checks read **real OAM** (`emu.memType.nesSpriteRam`, whose
availability was confirmed by enumerating `emu.memType` in the container rather
than assumed), not the engine's shadow buffer — a test that read the shadow
would pass even if the DMA never ran.

---

## 12. Stability (§14)

**18,210 frames, 303.0 emulated seconds, the player walking for 15,420 of
them.**

§14 forbids inheriting M1-A's static workload, and this does not: M1-A
exercised a renderer that drew once and then idled, so a long run mostly proved
nothing decayed. This run has OAM DMA every frame, a metasprite recomposed every
frame, collision queries at every metatile boundary and an animation counter
running continuously. Counted PPU accesses rose from 206,351 to **4,919,006**.

| | |
|---|---|
| Scene loads | 93 |
| Invalid PPU accesses | **0** in 3,720 sampled frames |
| Missed frame deadlines | **0** |
| Unexpected resets | **0** |
| Engine errors | **0** |
| Bank shadow drift | **0** — byte-identical at start and end |
| Scroll drift after a scene load | **0** |
| Uniform screens | **0** |
| Refused steps | **13,803** — collision exercised, not merely present |
| Logical position changes between samples | 71 |
| Facings seen | **4 of 4** |
| Times outside the fixed viewport | **0** |
| Times inside a blocking metatile | **0** |
| Times pose or facing out of range | **0** |
| Samples where OAM held other than 4 sprites | **0** |

That last row is the check that found a real defect; see §13.

---

## 13. Defects found during M1-B

Both were found by instrumentation. Neither would have been obvious on screen,
and that is the point worth taking from this section.

### The sprite clipping threshold was one row too strict

`ms_draw_16x16` refused any quadrant whose true screen Y was 232 or more. A
sprite at true Y 232 covers scanlines 233–240, of which **233–239 are
displayed** — so the bottom half of a character standing on the last metatile
row of the viewport was silently dropped.

It was found by the stability run's OAM check reporting **2 live sprites where
4 were expected**. I had looked at screenshots of the character and not noticed.

The cause was writing a threshold from reasoning about "the visible picture is
0–239" rather than from the hardware reference, which states the rule directly:
OAM Y `$EF-$FF` hides a sprite, and OAM Y is the true Y minus one, so the first
true Y that cannot be shown is **240**. Fixed, and
`test_the_whole_metasprite_survives_on_the_bottom_viewport_row` pins the exact
OAM Y values.

The same reading turned up two more things I had wrong:

* **A true Y of 0 has no representation at all.** `0 - 1` is `$FF`, which hides
  the sprite, and the page says plainly that it is "impossible to place a
  sprite partially off the top of the screen". A player on the top viewport row
  is at screen Y 0, so its head vanished. The engine now **clamps to OAM Y 0** —
  one pixel low and visible — because the hardware leaves no third option.
* **I had claimed in a comment that sprites wrap at the screen edges.** The page
  does not say that and does not describe wrapping in either axis. The X
  threshold of 249 happens to be right, because `$F9-$FF` is invisible, but the
  reason given for it was wrong.

`PPU_OAM` is now in `docs/hardware/REFERENCES.md` with the read date and the
verbatim quotations, as `CLAUDE.md` §3 requires. This is the **second** time in
this project that writing a hardware threshold without opening the page
produced a defect; the first was the M1-A attribute byte.

### A one-frame hitch at every metatile boundary

`player_update` advances a running step before starting a new one, which is
what makes holding a direction continuous. The consequence was that a newly
started step did not move until the following frame, so a step took **nine**
frames rather than eight.

Small enough to pass a casual look, and it made the measured step length
disagree with `MOVE_STEP_FRAMES`. `player_try_step` now takes its first two
pixels in the frame the step begins. Caught by the frame-by-frame measurement
in `test_one_step_takes_eight_frames_and_moves_one_metatile`, not by eye.

### Three test failures that were not engine defects

Worth distinguishing: three emulated tests failed on first run because the
routes they walked met the *new* map geometry — a wall block, a pond edge, and
a held direction starting the next step in the same frame the previous one
completed. The engine was correct in all three. The tests were corrected, and
one of them produced `tap_step`, a helper that makes route-based tests
deterministic.

---

## 14. Verification of the demonstration content

| | |
|---|---|
| Environments | 4 — village, overworld (4 screens), interior, palette test pattern |
| Mixed-palette attribute bytes | 4 / 1 / 2 / 44 respectively |
| Movement geometry in the village | a fence spanning the screen with a 2-metatile gap, a wall block above half of it, a pond that blocks, two doorways that do not |
| Interior | an internal wall with a 5-metatile opening and two pillars that are `wall` (palette 2) rather than `stone_wall` (palette 3), so they actually mix palettes |
| Artwork | all original, all temporary engineering fixtures, game-owned per decision record 0002 |

The player's start tile had to be **moved into the fence gap**, because
`player_init` deliberately does not search for an enterable tile — so a map has
to put one where the player is placed. `test_the_starting_tile_is_enterable`
fails if a map forgets.

---

## 15. The demonstration ROM (§15)

```
release-demo/jrpg-engine-demo.nes   786,448 bytes
sha256  c935caf3ae63e37c246dd41e7ac3340acac91a600e8e24f6ff74aaa0ed4cb243
```

Five values, kept distinct because conflating them is how a release report
starts lying:

| | |
|---|---|
| **Source revision** | `861942da` — the engine the ROM was built from |
| **Manifest build identifier** | `861942DA` — derived from that revision |
| **Packaging revision** | `ae28001` — the commit containing `release-demo/` |
| **ROM SHA-256** | `c935caf3ae63e37c246dd41e7ac3340acac91a600e8e24f6ff74aaa0ed4cb243` |
| **Qualification evidence revision** | `ae28001` — the 27-item run in §11 |
| Working tree at build | **clean**, verified before packaging |
| Package checksums | **8 of 8 verified** |

The production ROM embeds **no** build identifier — it has no text renderer to
display one — so its bytes do not depend on the git state at all. The manifest
carries provenance instead. That is a limitation carried over from M1-A, not a
determinism claim; it does mean the ROM rebuilt at the packaging revision is
byte-identical to the packaged one, which was verified rather than assumed.

Determinism proper: both ROM targets are byte-identical across independent
complete clean builds (`tools/check_determinism.py`, part of
`make world-validate`).

### The accepted M0 diagnostic ROM is untouched

Exactly **7 bytes** differ from `release/m0-diagnostics.nes`: the embedded
8-character build identifier, which is derived from the git commit and
therefore moves with every commit. All 786,440 other bytes, including the whole
CHR image and the vectors, are identical.

That is now a **test** (`HostDiagnosticRomUnchanged`, 3 tests) rather than a
byte comparison done by hand, because "the diagnostic ROM is unaffected" is the
kind of claim that stays true until it quietly does not.

---

## 16. Owner validation

`release-demo/DEMO_QUICK_START.md`, rewritten for a playable build. It names
what to try — walk into a wall, walk into the pond, find the fence gap, walk to
the screen edge, tap a direction mid-step — and what would be a defect,
including the character-specific faults: part of it missing at a screen edge,
stray tiles, walking through scenery, drifting off the grid, the wrong artwork
for a direction, an uneven walk cycle.

It also names the one deliberate oddity, so it is not reported as a bug:
standing on the very top row draws the character one pixel low, because the top
scanline is a position no NES sprite can occupy.

---

## 17. Seventeen handoff items

1. **The position model is the architecture.** Logical metatile coordinates,
   derived screen position, nothing stored. Read `PLAYER_ENTITY.md` §3 before
   changing anything about movement or the camera.
2. **The metatile coordinate commits at the END of a step.** Mid-step, the
   player is "at" the tile it is leaving. Movement never asks mid-step, so
   nothing disagrees today — but a trigger tile, a damage floor or an encounter
   check will have to account for it. `PLAYER_ENTITY.md` §4.
3. **The vertical blank is the budget that shrank**, not the main thread. OAM
   DMA takes 23% of it. The 96-byte queue ceiling was derived against an empty
   vblank; **re-derive it, do not inherit it.**
4. **Attribute streaming for scrolling is still an open decision** —
   `docs/decisions/0003`. Per-metatile palettes made it sharper, not easier.
   Decide it before writing scrolling code, because the choice implies a
   `world_render_row` interface.
5. **The even view-origin rule survives**, and a pixel-scrolling camera cannot
   honour it. That is the heart of item 4.
6. **`player_screen_pos` is the camera seam.** One subtraction. M1-C changes
   it and nothing else about movement or collision.
7. **The viewport confinement is two comparisons in `target_metatile`**, and
   M1-C removes them. It is counted as a blocked move today, which the tests
   rely on.
8. **Collision reads the collision class only**, never the terrain class.
   Terrain is there for footsteps and encounters, and nothing reads it yet.
9. **Water blocks but is its own class.** Do not alias it onto solid; the map
   data carries the distinction for a boat or a bridge.
10. **The frame index is arithmetic**, `facing * 3 + pose`, and the pipeline
    enforces the facing and pose order. Changing either means changing both.
11. **A second entity needs no renderer change.** `ms_draw_16x16` is
    entity-agnostic and the OAM cursor is shared; draw order is priority.
    `PLAYER_ENTITY.md` §6.
12. **The 8-sprite-per-scanline limit starts to bite at four entities** on one
    row. Nothing evades it today and nothing should until then.
13. **Sprite CHR must stay in units 4–7.** Units 0–3 are the background table;
    the pipeline rejects the mistake, and the test that compares a CHR image
    built with and without sprites is what keeps it honest.
14. **`player_blocked` counts attempts, not obstacles.** Holding against a wall
    increments it once a frame — 13,803 over a five-minute run. Tests use it to
    tell a wall from a dropped input.
15. **A map must put an enterable tile at the viewport centre**, because
    `player_init` does not search. There is a test.
16. **Open a hardware reference before writing a threshold.** Two defects in
    this project now trace to not doing it: the M1-A attribute byte and the
    M1-B sprite clipping. Both were cited from memory and both were wrong.
17. **Nothing here is evidence about real hardware.** Everything is this
    project's emulator or Mesen 2.1.1 under the pinned reference configuration.
    Physical validation remains deferred to optional **M9**.

---

## 18. Scope

**Implemented:** reusable player entity, four-directional grid movement, smooth
pixel interpolation, terrain collision, native metasprite rendering,
directional standing and walking animation, fixed-camera exploration, updated
mixed-palette demonstration environments, memory and timing qualification,
automated regression and stability testing, an owner-playable ROM.

**Not implemented, and not authorised:** camera scrolling, NPCs, combat,
dialogue, inventory, equipment, character progression, quests, story, saving the
player's position, production art, music, a desktop editor, PAL support, custom
mapper hardware, a production game repository.

The locked NES hardware contract is unchanged (`M0_CLOSURE.md` §5), and the
engine/game separation holds: `src/world/player.s` and `metasprite.s` name no
map, tile, character or place, and the separation test checks it mechanically.

---

## 19. Recommendation

**Recommend architectural review and owner playtesting of M1-B.**

> **Outcome, 2026-12-07:** architecturally accepted at the implementation
> boundary and **held** for owner playtesting. Movement speed, directional
> animation, the input buffer and viewport confinement are frozen pending that
> evaluation; the six M1-C prerequisites are recorded in
> `docs/decisions/0004`. See `docs/milestones/M1B_HOLD.md` — including a
> correction to this report's push-state claim.

The thing most worth the owner's attention is not a number: it is whether
walking around *feels* right. The measurements say the step length is exactly
8 frames and nothing misses a deadline over five minutes, but 133 ms per
metatile, two walk poses, and a one-deep input buffer are judgement calls that
only playing can settle. Those three are the ones to form an opinion about.

The thing most worth an architect's attention is item 3 and item 4 of §17: the
vertical blank now has a 23% occupant, and the attribute-streaming decision is
still open. Both are M1-C's problem and both are cheaper to settle before
scrolling code exists than after.

**M0 is not reopened. M1-C is not started. No claim is made that physical NES
compatibility has been verified.**
