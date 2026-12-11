# M2-D battlefield compositing — artistic review

**Assignment 020-D §6.** This is the **artistic review gate**, not a release.
The formal `release-m2d/` package is deliberately **not** regenerated, and the
full milestone qualification deliberately **not** run: §6 says to stop here
until the corrections are approved.

| | |
|---|---|
| source revision | `5b4315eb6a2b6794a24757061c48044d9a1aeb9f` |
| | **WITH UNCOMMITTED CHANGES** |
| captures | frames the independent emulator rendered during the authentic `world-battle` qualification item |
| scaling | integer nearest-neighbour — 3x for full frames, 4x for close-ups. No filtering, so a pixel is a pixel |

---

## §3 — the rectangles are gone, and not by colour matching

020-C matched each enemy's filler colour to a flat ground colour. You
confirmed that is a material artistic defect, and it is: it hides the
rectangle only where the ground happens to be that one flat colour, and it
**erases every texture, scenery edge and horizon rim inside the enemy's
bounding box**.

Enemy artwork now carries an **explicit transparency mask** — `.` in the tile
sheet — and the enemy is **composited over the battlefield at build time**.
Three kinds of cell, and only one of them costs anything:

| cell | what it costs | what you see |
|---|---|---|
| **clear** — every pixel transparent | **no tile and no VRAM write** | the battlefield, untouched |
| **opaque** — no pixel transparent | one pattern, shared by both environments | the creature |
| **partial** | one composite per (enemy cell, battlefield tile) pair | the creature with the terrain around it |

So the terrain's texture runs continuously up to and between the creature's
edges, and the horizon rim passes behind it. The close-ups below are the
evidence.

**No runtime compositing, no CHR-RAM, no extra framebuffer** — §4 forbids all
three and none is used. Everything is in ROM, decided by the asset compiler.

### The palette constraint, since §3 asked for it explicitly

An attribute quadrant gives one palette to 16 × 16 pixels, so a composite
has to be drawable in a single four-colour palette. **It always is, and that
is enforced rather than lucky:** the compiler already refuses an enemy unless
every quadrant it covers is *already* its own palette, in *every*
environment. Both sides of a composite are therefore colour indices into the
same four entries, and a composite can never need a fifth colour. An enemy
that crossed a palette boundary would be a **build error**, not a rendering
artifact.

---

## §2 — the figures read as numbers now

`0048` became `  48`. The fields are fixed width and right aligned, unused
positions are the font's space glyph, zero shows a single `0`, and the field
is rewritten whole so a shrinking value cannot leave a stale digit.

**And that paid for the eight-character name.** 020-C spent two of the
panel's sixteen interior columns on separators and could afford only six
characters of name; §2 was right to refuse that as a permanent limitation.
Right-aligned figures put the whitespace *inside* the number instead, so the
layout is now exactly `8 + 4 + 4`, and the roster's original eight-character
contract is intact.

`wtext_dec`, `wtext_dec8` and `wtext_dec16` are **unchanged** — §2 requires
existing behaviour preserved for other callers — and the new right-aligned
entry point is a separate one.

---

## The measured figures — §4 and §6

```
  battle battle: 241 authored background tiles, 24 shared terrain + interface, 353 composited patterns, in 3 background CHR banks (6144 bytes of CHR)
    bg bank 0: CHR units 14-15, 122 of 128 tiles (95.3%), 1952 of 2048 bytes -- MEADOW/FOUR GRUBS, MEADOW/MIXED, MEADOW/THE WARDEN
    bg bank 1: CHR units 20-21, 109 of 128 tiles (85.2%), 1744 of 2048 bytes -- MEADOW/COLOSSUS, CAVERN/FOUR GRUBS, CAVERN/COLOSSUS
    bg bank 2: CHR units 22-23, 118 of 128 tiles (92.2%), 1888 of 2048 bytes -- CAVERN/MIXED, CAVERN/THE WARDEN
    enemy GRUB: 32x32 px (4x4 tiles), palette 2, cells 16 = 0 opaque + 14 partial + 2 CLEAR, artwork bounds 30x24 px at (1,7), 45% ink, class small
    enemy CRAWLER: 48x48 px (6x6 tiles), palette 2, cells 36 = 2 opaque + 29 partial + 5 CLEAR, artwork bounds 45x40 px at (3,7), 49% ink, class medium
    enemy WARDEN: 64x64 px (8x8 tiles), palette 2, cells 64 = 7 opaque + 49 partial + 8 CLEAR, artwork bounds 64x63 px at (0,0), 62% ink, class large
    enemy COLOSSUS: 80x80 px (10x10 tiles), palette 2, cells 100 = 40 opaque + 50 partial + 10 CLEAR, artwork bounds 80x79 px at (0,0), 72% ink, class major
      COLOSSUS    COLOSSUS  80x80 at tile (2,6) = px (16,48)
    environment MEADOW: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
    environment CAVERN: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
```

---

## The captures

### meadow-grubs

FOUR GRUBS in MEADOW -- two rows and two columns, the high horizon, and the grass texture running continuously THROUGH the creatures' bounding boxes.

* native — `meadow-grubs.png`
* 3x — `meadow-grubs-x3.png`

### meadow-mixed

MIXED in MEADOW -- a 48x48 and two 32x32 at three depths.

* native — `meadow-mixed.png`
* 3x — `meadow-mixed-x3.png`

### meadow-warden

THE WARDEN in MEADOW -- the 64x64 large boss.

* native — `meadow-warden.png`
* 3x — `meadow-warden-x3.png`

### meadow-colossus

COLOSSUS in MEADOW -- the 80x80 major-boss case, in its own background CHR window.

* native — `meadow-colossus.png`
* 3x — `meadow-colossus-x3.png`

### cavern-grubs

FOUR GRUBS in CAVERN -- the same formation composited over stone, with the floor's cracks preserved.

* native — `cavern-grubs.png`
* 3x — `cavern-grubs-x3.png`

### cavern-mixed

MIXED in CAVERN.

* native — `cavern-mixed.png`
* 3x — `cavern-mixed-x3.png`

### cavern-warden

THE WARDEN in CAVERN.

* native — `cavern-warden.png`
* 3x — `cavern-warden-x3.png`

### cavern-colossus

COLOSSUS in CAVERN -- the 80x80 qualified in the second environment, which §4 asks for explicitly.

* native — `cavern-colossus.png`
* 3x — `cavern-colossus-x3.png`

### menu

the command menu, with the visible selection cursor and the right-aligned HP/MP figures.

* native — `menu.png`
* 3x — `menu-x3.png`

### targeting

target selection.

* native — `targeting.png`
* 3x — `targeting-x3.png`

### returned

the exploration frame after returning.

* native — `returned.png`
* 3x — `returned-x3.png`


## Close-ups — §6's textured terrain and scenery boundaries

### texture-meadow

the WARDEN's silhouette against grass. The stipple runs right up to the creature's edge and through the gaps in its horns and arm -- there is no rectangle, and no uniform patch where one would have been.

* 4x — `closeup-texture-meadow.png`

### texture-cavern

the same creature over stone. Different CHR, same preservation: the floor's cracks survive inside its bounding box.

* 4x — `closeup-texture-cavern.png`

### horizon-meadow

the HORIZON BOUNDARY behind the back-row grubs. Their boxes include the horizon rim at tile row 6, and the rim is continuous across them.

* 4x — `closeup-horizon-meadow.png`

### horizon-cavern

the same boundary in CAVERN.

* 4x — `closeup-horizon-cavern.png`


---

## What to judge

| | |
|---|---|
| **compositing** | does any enemy still sit in a visible rectangle, in either environment? |
| **texture and scenery** | does the terrain read as continuous behind and between the creatures, including at the horizon? |
| **numeric readability** | do HP and MP read as numbers at a glance? |
| **the 80 × 80** | it is qualified in BOTH environments now. Is its presence right, or should the class change? |

---

## Remaining limitations

1. **HP and MP are four digits.** Party state holds them as 16-bit (0–65535);
   five digits would need 18 of the panel's 16 columns. The asset compiler
   **refuses** a character whose maximum exceeds 9999, so this is a
   compile-time guarantee rather than a runtime clamp — but it is a reduction
   against the stored range, and five-digit figures would need a wider panel
   or two rows per member. Two rows per member does not fit: four members
   from row 23 reaches row 30, which is the attribute table.
2. **An enemy may not cross a palette boundary.** A build error, not an
   artifact — see above.
3. **The `major` (65–80 px) class is `subject to qualification`**, not
   approved. The 80 × 80 works in both environments; nothing about its size
   is an approved decision.
4. **The artwork is provisional.** It establishes no character, setting,
   title or style.
5. **The full milestone qualification has not been re-run and the formal
   release package has not been regenerated** — §6 defers both until these
   corrections are approved.
