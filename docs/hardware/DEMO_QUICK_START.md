# Engine demonstration — quick start

How to look at the M1-A world engine demonstration. About five minutes, on your
own PC or Mac. No NES, no cartridge, no compiler, no Docker, no development
tools.

**This is not a game, but it is now playable.** It is an engineering
demonstration: you walk a character around four compiled environments, with
collision against the terrain and a walking animation. There is no story, no
NPC, no combat, no inventory and no scrolling — the screen does not follow you,
because a scrolling camera is the next milestone. Those absences are
deliberate, not unfinished work.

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
| **B** | next region of the current environment (wraps) |
| **SELECT** | toggle the vertical-blank timing band |
| **START** | reset the frame, error and blocked-move counters |

**The controls changed since the M1-A demonstration**, where LEFT/RIGHT chose
the map and UP/DOWN the region. The D-pad belongs to the character now, so the
two selectors moved to A and B.

If Select does nothing, bind it by hand in **Settings → Input** — Mesen's
auto-configuration left it unbound in our container.

---

## 5. What to look at

### The three environments — press RIGHT to cycle

| Map | What it shows |
|---|---|
| **Village** | buildings, a path, water, trees, fences. Four palettes in one scene. |
| **Overworld** | a forest band, open fields with tree clusters, a river down the right, a path across the middle. **Four times the size of the screen.** |
| **Interior** | a stone-walled room with a floor, a rug and two pillars. A completely different tile and palette set through the same code. |
| **Palette test pattern** | not a place — a deliberate checkerboard of all four palettes changing every 16 pixels. It looks like nothing, and that is the point: it is the case the engine could not render before M1-B. |

### The oversized map — press DOWN on the overworld

The overworld is 32 × 30 metatiles: 512 × 480 pixels, or **four screens**.
Pressing DOWN moves the viewport to the next region.

This is the part worth dwelling on. The engine renders any region of that map
**without ever holding the map in memory**. The whole map is 960 bytes in ROM;
rendering it uses 64 bytes of the console's 2 KiB of RAM, and a map ten times
larger would still use 64. That is what makes large environments possible on
this hardware.

You should see four distinct regions. Consecutive vertical regions overlap by
one row of metatiles — that is expected, and the reason is in
`MAP_FORMAT.md` §4 if you are curious.

### Walking

The character moves one 16-pixel metatile per step, **one pixel a frame**, so a
step takes 16 frames — about a quarter of a second, or **3.8 metatiles a
second**.

**This is half the speed of the first demonstration build.** You reported that
one as too fast; everything else about movement passed. If this one is now too
slow, or still not right, the speed is four numbers in one place and changing
it is a few minutes' work — the engine supports 1, 2, 4 and 8 pixels a frame,
and the walking animation adjusts itself to match so the stride always covers
the same ground.

Things worth trying:

* **Walk into a wall.** The character turns to face it and stays put. Facing a
  wall is deliberate: it is how you line up with a doorway.
* **Walk into the pond** in the village. Water blocks, like a wall. The engine
  keeps water as a separate class from solid for a later milestone, but in this
  build you cannot swim.
* **Find the gap in the fence.** The village fence spans the screen with a
  two-metatile gap, and a single wall block sits above half of it, so getting
  from the north field to the path takes a moment's navigation.
* **Walk to the edge of the screen.** You stop. The camera does not move in
  this build — that is the next milestone, not a bug — so you are confined to
  what is on screen. Press **B** to move the view to the next region and the
  character comes with it.
* **Hold a direction and tap another mid-step.** The second one is remembered
  and happens as soon as the step finishes. At the slower speed a step lasts a
  quarter of a second, so this is easier to feel than it was before.
* **Tap a direction once.** Exactly one metatile, then a stop lined up with the
  grid. A direction change always finishes the step in progress first — the
  character never stops half-way between tiles.

### The timing band — press SELECT

The screen tints for exactly as long as the engine's vertical-blank work takes.
With a fixed viewport there is almost nothing to do per frame, so you should see
little or no tint.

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
* anything about **scrolling**. The camera is fixed; M1-C;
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
