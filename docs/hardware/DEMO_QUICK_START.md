# Engine demonstration — quick start

How to look at the M1-C world engine demonstration. About five minutes, on your
own PC or Mac. No NES, no cartridge, no compiler, no Docker, no development
tools.

**This is not a game, but it is playable.** It is an engineering demonstration:
you walk a character around five compiled environments, with collision against
the terrain, a walking animation, and **a camera that follows you smoothly in
all four directions** across an environment sixteen screens in size. There is
no story, no NPC, no combat and no inventory. Those absences are deliberate,
not unfinished work.

---

## The one thing I need you to look at

**This build halves the colour seam you reported, from 7 pixels to 4, in both
directions. What I need from you is whether that is now acceptable** — walk
east and west across the large map and watch both screen edges. Everything else in this ROM is verified by machine.
That judgement is not, and cannot be.

### What is there by design

1. **The leftmost 8 pixels of the background are blank.** Permanently,
   scrolling or not. This is the standard NES solution and the reason the
   hardware has a register bit for it: it is where the seam of a
   four-directional scroll is hidden. The playfield is 248 × 240 rather than
   256 × 240.

2. **A column up to 4 pixels wide can show the wrong palette while you are
   moving horizontally.** Not the wrong *picture* — the shapes are right and
   the colours are wrong.

   **It appears at BOTH screen edges, alternating**: the right edge for the
   first half of each 8-pixel step, the left edge for the second half. Earlier
   builds put it at one edge and up to 7 pixels wide; this one halves the
   worst case by giving the shared palette region to whichever of its two
   columns has more pixels on screen at that moment.

   It appears only where the terrain's colour changes across roughly one screen
   width, so on open ground you will not see it at all.

### What was measured, so you know what to trust

Measured on this exact ROM, under an independent emulator, driving the
controller and only reading memory — `qualify_seam_pixels.lua`, 25 checks:

| Horizontal scroll phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Wrong pixels, width | 0 | 1 | 2 | 3 | 4 | 3 | 2 | 1 | **0** |
| Edge | — | R | R | R | R | L | L | L | — |

Absent for half of every 16 pixels of travel, and at worst **4 pixels** wide.
Total across a full cycle: 16 pixel-frames, against 28 in the build you
validated — a 43% reduction.

**Both directions are now equal.** The build you tested was 7 pixels
travelling west; this one is 4 in both directions.

**Standing still:** at the spawn, clamped against the map edge, after a step
refused by terrain, and inside the deliberately hostile palette region, every
case measured **0**. But a camera that stops *mid-step* keeps the artifact of
the phase it stopped on — up to 4 pixels — so if you halt while walking
sideways you may see it sitting there. That is expected, and it is measured
rather than described as clean.

### Why it cannot simply be fixed

A background tile is 8 pixels wide, a palette region is 16, and the only
register that can hide a screen edge hides 8. With 2 KiB of nametable memory a
four-directional scroll must reuse the column at one edge, so one 16-pixel
palette region always straddles the join — and one of its two columns must
take the other's colours.

Four pixels is the arithmetic minimum for that choice: the two columns are
visible for `s` and `8 − s` pixels, so whichever you favour, the other is wrong
by `min(s, 8 − s)`, which peaks at 4. **This build is at that minimum.**
`docs/decisions/0003` §3 lists the alternatives; the measurements are in
`docs/architecture/ATTRIBUTE_STREAMING.md`.

**If it still reads as a bug, say so.** The honest alternatives — a 16-pixel
border, a status bar, or a smaller world — each cost more than 4 pixels.

---

## What this is

The production engine ROM, built from the same architecture the game will use.
What you are looking at is the actual renderer reading actual compiled
resources — not a picture, and not a diagnostic routine that happens to draw
something.

The artwork is **temporary engineering artwork**. It is original work, it
establishes no setting, characters, story or art style, and a real game would
replace all of it. Its only job is to show the engine working.

---

## 1. Get the emulator

The same pinned Mesen 2.1.1 the diagnostic ROM uses. If you already have it
from the M0 validation, skip to §2.

Full instructions, including which file to download for your machine and how to
get past the unsigned-application warnings:
**`EMULATOR_VALIDATION.md` §1**.

---

## 2. Load the ROM

**File → Open** → `jrpg-engine-demo.nes`.

A village should appear immediately: green fields, a dirt path across the
middle, two red buildings with white roofs, a small pond, trees at the corners
and fences.

---

## 3. Apply the reference settings

The two that matter are **on by default in Mesen and should be turned off**:

| Setting | Must be |
|---|---|
| Enable HD packs | **off** — it would replace the engine's own graphics |
| Remove sprite limit | **off** |
| Region | **NTSC** |

Full list and the reason for each: `EMULATOR_VALIDATION.md` §5 and
`reference-emulator/contract.json`.

---

## 4. Controls

Keyboard defaults: arrow keys for the D-pad, **X** = A, **Z** = B,
**Return** = Start, **Right Shift** = Select.

| Press | Does |
|---|---|
| **D-PAD** | walk. Four directions, no diagonals. Hold to keep walking |
| **A** | next environment (wraps) |
| **B** | next region of the current environment. A leftover of the fixed-camera build: it still works on the small maps, and on the large map the camera has made it pointless, because you can simply walk |
| **SELECT** | cycle the NPC population: none → 2 → 4 → 6 → 8 → 12 → 8 crowded → 12 crowded → none |
| **B held + SELECT** | toggle the vertical-blank timing band |
| **START** | reset the frame, error and blocked-move counters |

**The controls changed since the M1-A demonstration**, where LEFT/RIGHT chose
the map and UP/DOWN the region. The D-pad belongs to the character now, so the
two selectors moved to A and B.

If Select does nothing, bind it by hand in **Settings → Input** — Mesen's
auto-configuration left it unbound in our container.

---

## 5. What to look at

### The five environments — press A to cycle

| Map | What it shows |
|---|---|
| **Village** | buildings, a path, water, trees, fences. Four palettes in one scene. |
| **Overworld** | a forest band, open fields with tree clusters, a river down the right, a path across the middle. **Four times the size of the screen.** |
| **Interior** | a stone-walled room with a floor, a rug and two pillars. A completely different tile and palette set through the same code. |
| **Palette test pattern** | not a place — a deliberate checkerboard of all four palettes changing every 16 pixels. It looks like nothing, and that is the point: it is the case the engine could not render before M1-B. |
| **Expanse** | **the M1-C map: 64 × 60 metatiles, sixteen screens.** Marker columns at irregular intervals, so a streaming error cannot look like scenery, and one block of deliberately hostile palette changes. This is the one to walk around. |

### The large map — just walk

The expanse map is 64 × 60 metatiles: 1,024 × 960 pixels, or **sixteen
screens**. There is no region selector any more; you walk, and the camera
follows you one pixel at a time.

This is the part worth dwelling on. The engine never holds the map in memory.
The whole map is 3,976 bytes in ROM; **scrolling it uses one row or one column
at a time**, and a map ten times larger would cost exactly the same RAM. That
is what makes large environments possible on this hardware.

Walk to an edge. The camera stops at the map boundary while you keep
walking — so you end up off-centre rather than the view sliding past the edge
of the world. That is deliberate.

The overworld map still exists and is four screens; it no longer has regions
either. The old region selector overlapped consecutive views by one metatile
row, which was an artifact of stepping by whole screens and is gone, as is
`MAP_FORMAT.md` §4 if you are curious.

### Walking

The character moves one 16-pixel metatile per step, **one pixel a frame**, so a
step takes 16 frames — about a quarter of a second, or **3.8 metatiles a
second**.

**This is half the speed of the first demonstration build.** You reported that
one as too fast; everything else about movement passed. If this one is now too
slow, or still not right, the speed is four numbers in one place and changing
it is a few minutes' work — the engine *accepts* 1, 2, 4 and 8 pixels a frame,
and the walking animation adjusts itself to match so the stride always covers
the same ground.

**But only 1 pixel a frame has been qualified for scrolling.** The faster
settings are supported movement configurations and nothing more: at 2 px/frame
the engine needs a new column or row of the map every 4 frames instead of every
8, and that has not been measured. Changing the speed is a few minutes' work;
re-qualifying the streaming at the new speed is not, and must happen before a
faster setting ships. `docs/architecture/MAP_STREAMING.md` §5.

Things worth trying:

* **Walk into a wall.** The character turns to face it and stays put. Facing a
  wall is deliberate: it is how you line up with a doorway.
* **Walk into the pond** in the village. Water blocks, like a wall. The engine
  keeps water as a separate class from solid for a later milestone, but in this
  build you cannot swim.
* **Find the gap in the fence.** The village fence spans the screen with a
  two-metatile gap, and a single wall block sits above half of it, so getting
  from the north field to the path takes a moment's navigation.
* **Walk a long way in one direction.** The camera follows you one pixel at a
  time and the world keeps going — the large map is sixteen screens. Nothing
  confines you to the screen any more; that was the previous build.
* **Walk to the edge of the MAP.** The camera stops and you keep walking, so
  you end up off-centre rather than the view sliding past the edge of the
  world. That is deliberate.
* **Hold a direction and tap another mid-step.** The second one is remembered
  and happens as soon as the step finishes. At the slower speed a step lasts a
  quarter of a second, so this is easier to feel than it was before.
* **Tap a direction once.** Exactly one metatile, then a stop lined up with the
  grid. A direction change always finishes the step in progress first — the
  character never stops half-way between tiles.

### The NPC populations — press SELECT

**These are benchmark workloads, not a feature and not an approved NPC limit.**
They exist so that the cost of drawing entities can be measured on real
hardware behaviour rather than estimated. The NPCs look like the player
because reusing its artwork was deliberate: four sprites cost the same whatever
is in them.

Press SELECT to step through eight populations. What to notice:

* **None and 2** are the only ones that keep the frame deadline while walking.
  `docs/milestones/M1D0_REPORT.md` explains why, and it is not the entities'
  fault — a metatile row crossing already uses 84% of a frame.
* **4 and above** will stutter when you walk **up or down**, and look fine
  walking left or right. That asymmetry is the point: a row crossing is more
  expensive than a column crossing.
* **The two crowded populations** put every NPC on one row. You will see their
  halves wink in and out. **That is the NES doing exactly what it specifies** —
  it draws at most eight sprites on any scanline — and it is not a defect. The
  player never flickers, because the player is composed first and is the last
  thing the hardware drops.
* **Some NPCs are off screen** in the 12-NPC population. They are still being
  simulated; walk towards them and they appear where they should be.

### The timing band — press B and SELECT together

The screen tints for exactly as long as the engine's vertical-blank work takes.
Standing still there is almost nothing to do, so you should see little or no
tint. **Walking, you should see the band grow a little every eighth step-pixel**
— that is a row or column of the map being pushed into video memory. Measured,
the worst case uses about 71% of the available time, so the band should never
reach the bottom of the screen.

This is the one measurement that behaves identically in an emulator and on real
hardware, which is why it is worth knowing about now.

---

## 6. What would be wrong

Worth reporting:

* Garbled or noisy graphics, or a screen of one repeated tile.
* Colours bleeding between areas — for example a patch of grass taking the
  water's blue. The engine writes every attribute byte whole, so seeing it would
  be a real defect.
* A region that shows the wrong part of the map, or a visible tear.
* Any environment that does not change when you press **A**.
* Sluggishness, flicker or a picture that rolls.

And about the character specifically:

* **Part of it missing**, especially at the top or bottom edge of the screen.
  Half a character is a clipping defect; one was found and fixed during M1-B
  and there is a test for it now.
* **Stray tiles** anywhere on screen — fragments of the character left behind,
  or pieces of scenery that move.
* **Walking through** a wall, a building, a tree or the pond.
* **Standing inside** something solid.
* **Drifting between metatiles**: after you let go, the character should come to
  rest lined up with the grid, never half a tile over.
* **The wrong artwork for a direction** — facing left but drawn facing right.
* **A limp**: the walk cycle should be even, not two quick steps and a pause.
* **A scurry**: the legs should move at the speed the character travels, not
  faster. If the animation looks too busy for the pace, that is the walk
  cadence being wrong rather than the speed.
* **Any pause between metatiles** while a direction is held. Walking should be
  continuous.
* One **deliberate oddity**: standing on the very top row of the screen draws
  the character one pixel lower than it should be. That is a hardware limit —
  the top scanline is a position no NES sprite can occupy — and the engine
  chooses one pixel of error over making your head disappear.

**Not** a defect, and already known: in the three environments carried over
from M1-A the colours are laid out mostly in blocky 32-pixel units. That was a
restriction the engine imposed on itself, not an
NES limit, and those three maps were authored under it. It is logged in
`docs/milestones/M1A_ERRATUM.md`. **M1-B removes the restriction**; the fourth
map in the selector is a test pattern that changes palette every 16 pixels to
prove it.

Also worth reporting: anything in these instructions that is wrong. They have
been followed on Linux only.

Please include a screenshot (**Tools → Take Screenshot**) and the build
identifier if you can find it.

---

## 7. What this does and does not establish

**Does:** the engine's renderer, its map, metatile and sprite formats, its
asset pipeline, its player entity, grid movement, terrain collision, metasprite
rendering and animation all work end to end, on NES hardware rules, from
authored content through to pixels you can steer.

**Does not:**

* anything about **real hardware** — this is an emulator, and physical
  validation is deferred to optional M9;
* anything about **diagonal movement**. You move on one axis at a time, and the
  engine depends on that;
* anything about **how fast the camera can go**. One pixel per frame is the
  **only** speed qualified for scrolling, even though 2, 4 and 8 px/frame are
  configurable movement settings;
* anything about **the seam being confined to one edge**. It alternates
  between both edges within every 8 pixels of travel, by design — that is what
  keeps it to 4 pixels;
* anything about **stationary scenes being categorically clean**. Every
  stationary case measured was clean, which is a measurement of those cases and
  not a proof about all of them;
* anything about **a game**. No story, no NPC, no dialogue, no combat, no
  inventory, no progression, no saving of your position, no music;
* anything about **the final look**. The artwork and the character are
  temporary engineering fixtures and a real game replaces all of it;
* anything about **more than one moving thing**. One entity uses 2 of the
  hardware's 8 sprites per scanline, and nothing here has been tested with a
  crowd.

For the engineering detail: `docs/architecture/PLAYER_ENTITY.md`,
`MOVEMENT_AND_COLLISION.md`, `METASPRITE_RENDERER.md`, `ANIMATION.md`,
`SPRITE_PIPELINE.md`, `docs/architecture/WORLD_RENDERER.md`,
`MAP_FORMAT.md`, `METATILE_FORMAT.md` and the M1-A report.
