# Engine demonstration — quick start

How to look at the M1-A world engine demonstration. About five minutes, on your
own PC or Mac. No NES, no cartridge, no compiler, no Docker, no development
tools.

**This is not a game.** It is an engineering demonstration of the map renderer:
it shows that the engine draws real compiled map resources on real NES
hardware rules. There is no player character, no movement and no collision —
those are later milestones and are deliberately absent.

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
| **LEFT / RIGHT** | previous / next map |
| **UP / DOWN** | previous / next region of the current map |
| **SELECT** | toggle the vertical-blank timing band |
| **START** | reset the frame and error counters |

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
* Any map that does not change when you press RIGHT.
* Sluggishness, flicker or a picture that rolls.

**Not** a defect, and already known: in the three M1-A environments the colours
are laid out in blocky 32-pixel units — a terrain change never falls on an odd
16-pixel boundary. That was a restriction the engine imposed on itself, not an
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

**Does:** the engine's renderer, its map and metatile formats and its asset
pipeline work end to end, on NES hardware rules, from authored content through
to pixels.

**Does not:**

* anything about real hardware — this is an emulator, and physical validation
  is deferred to optional M9;
* anything about gameplay. There is no player, no movement, no collision and no
  scrolling in this build;
* anything about the final game's look. The artwork is a temporary fixture.

For the engineering detail: `docs/architecture/WORLD_RENDERER.md`,
`MAP_FORMAT.md`, `METATILE_FORMAT.md` and the M1-A report.
