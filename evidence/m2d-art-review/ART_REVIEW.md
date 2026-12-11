# M2-D battlefield presentation — artistic review

**Assignment 020-C §8.** This is the **artistic review gate**, not a release.
The formal `release-m2d/` package is deliberately **not** regenerated: §8 says
to stop here until the revised presentation is approved.

| | |
|---|---|
| source revision | `b24c272b73e58e4e2dc979f5fb3bdb9a3266269c` |
| | **WITH UNCOMMITTED CHANGES** |
| captures | frames the independent emulator rendered during the authentic `world-battle` qualification item |
| scaling | integer, 3x nearest-neighbour — no filtering, so a pixel is a pixel |

---

## What changed, and why

### §3 — formations are two-dimensional

The four-grub line is gone. It is now **two rows and two columns**, the front
pair lower and further left so the arrangement has depth. The mixed formation
places a 48 × 48 and two 32 × 32 at **three** depths with no overlap.

### §4 — the size hierarchy

| class | §4 range | this demonstration | tiles |
|---|---|---|--:|
| small | 16–32 | **GRUB, 32 × 32** | 4 × 4 |
| medium / humanoid boss | 33–48 | **CRAWLER, 48 × 48** | 6 × 6 |
| large | 49–64 | **WARDEN, 64 × 64** | 8 × 8 |
| major | 65–80 | **COLOSSUS, 80 × 80** | 10 × 10 |

Every creature was composed from shapes in **continuous coordinates and
rasterised at its own size**. §4 forbids nearest-neighbour upscaling and this
is not it: a 64 × 64 design carries 64 × 64 worth of detail. Authoring tile by
tile is what made the previous boss read as a rectangle — a silhouette is a
property of the whole figure.

### §5 — a coherent combat surface

**The ground now begins at tile row 6 instead of row 12.** The party's feet
are at y = 56, 84, 112 and 140; the old horizon at y = 96 left the top two
members standing in the sky, which is what you reported. Scenery — clouds,
trees, hills, the cave roof — sits **above** the horizon, behind the combat
area, where it cannot break an enemy silhouette or a targeting indicator.

That boundary was not expressible before. The compiler modelled the
battlefield as two fixed bands changing only at row 12; see the correction
below.

### §5 — the rectangles around the enemies are gone

An enemy is a rectangle of background tiles and **there is no transparency**,
so the question is what the unused part of that rectangle is filled with.
Enemies now stand in the **ground** palette, whose colour 1 is the flat ground
in *both* environments — so the filler is invisible in MEADOW *and* in CAVERN
without a per-environment composited tile set.

### §6 — cancelling ATTACK

B from target selection now returns **straight to the command list** for
ATTACK, ITEM, DEFEND and FLEE, and to the ability list only for MAGIC and
SKILL, which are the only two that opened one.

### §6 — HP *and* MP

The panel showed HP only and the architecture document described that as the
design. The approved interface is restored rather than the document reduced:
the panel's interior is sixteen columns, which is a six-character name, a
four-digit HP and a four-digit MP with a space between each. **Four digits,
not five** — five would not fit twice beside a name — so the asset compiler
refuses a character whose maximum HP or MP exceeds 9999. That is the
outstanding limitation, and it is a compile-time guarantee rather than a
runtime clamp.

### §7 — the attribute-region correction

An attribute **byte** covers a **32 × 32 pixel** region (4 × 4 tiles) and
selects a palette **independently for each of its four 16 × 16 pixel (2 × 2
tile) quadrants**. The compiler previously collapsed that to "the palette is a
function of the tile row, changing only at row 12", which is stricter than the
hardware and is exactly what pinned the horizon down there. The real rule is
now enforced: each 2 × 2 tile quadrant holds one palette, and **any even tile
row or column may be a boundary**.

---

## The measured figures — §8

```
  battle battle: 241 authored background tiles, 24 shared terrain + interface, in 2 background CHR banks
    bg bank 0: CHR units 14-15, 114 of 128 tiles (89.1%), 1824 of 2048 bytes -- FOUR GRUBS, MIXED, THE WARDEN
    bg bank 1: CHR units 20-21, 76 of 128 tiles (59.4%), 1216 of 2048 bytes -- COLOSSUS
    enemy GRUB: 32x32 px (4x4 tiles), palette 2, filler colour 1, 15 distinct of 16 cells, artwork bounds 30x24 px at (1,7), 45% ink, class small
    enemy CRAWLER: 48x48 px (6x6 tiles), palette 2, filler colour 1, 31 distinct of 36 cells, artwork bounds 45x40 px at (3,7), 49% ink, class medium
    enemy WARDEN: 64x64 px (8x8 tiles), palette 2, filler colour 1, 49 distinct of 64 cells, artwork bounds 64x63 px at (0,0), 62% ink, class large
    enemy COLOSSUS: 80x80 px (10x10 tiles), palette 2, filler colour 1, 52 distinct of 100 cells, artwork bounds 80x79 px at (0,0), 72% ink, class major
    formation FOUR GRUBS: 4 enemy(s), bg bank 0, span 14x10 tiles at (2,6), 64 tiles occupied, 114 of 128 mapped
      GRUB      32x32 at tile (6,6) = px (48,48)
      GRUB      32x32 at tile (12,6) = px (96,48)
      GRUB      32x32 at tile (2,12) = px (16,96)
      GRUB      32x32 at tile (8,12) = px (64,96)
    formation MIXED: 3 enemy(s), bg bank 0, span 16x10 tiles at (2,6), 68 tiles occupied, 114 of 128 mapped
      CRAWLER   48x48 at tile (2,10) = px (16,80)
      GRUB      32x32 at tile (10,6) = px (80,48)
      GRUB      32x32 at tile (14,12) = px (112,96)
    formation THE WARDEN: 1 enemy(s), bg bank 0, span 8x8 tiles at (4,8), 64 tiles occupied, 114 of 128 mapped
      WARDEN    64x64 at tile (4,8) = px (32,64)
    formation COLOSSUS: 1 enemy(s), bg bank 1, span 10x10 tiles at (2,6), 100 tiles occupied, 76 of 128 mapped
      COLOSSUS  80x80 at tile (2,6) = px (16,48)
    environment MEADOW: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
    environment CAVERN: palette 1 on tile rows 0-5, palette 2 on tile rows 6-17
```

**The figure that binds is simultaneously mapped background CHR, not the
total.** One 2 KiB window is 128 tiles. The four sizes together need more than
that, so a formation declares the window it wants and the compiler packs them:
the three shipped sizes share one, and the 80 × 80 major boss gets its own.
A single-enemy encounter never needs the other enemies' tiles mapped. CHR ROM
was free — units 20–255 were unallocated.

---

## The captures

### grubs-meadow

FOUR GRUBS in MEADOW -- the two-row, two-column formation of §3, the high horizon of §5 and the command cursor.

* native — `grubs-meadow.png`
* 3x — `grubs-meadow-x3.png`

### grubs-cavern

FOUR GRUBS in CAVERN -- the same formation and the same cursor against the second environment.

* native — `grubs-cavern.png`
* 3x — `grubs-cavern-x3.png`

### mixed

MIXED -- a 48x48 medium and two 32x32 smalls at three depths, which is §3's differently sized enemies without overlap.

* native — `mixed.png`
* 3x — `mixed-x3.png`

### warden-64

THE WARDEN -- the 64x64 large boss of §4.

* native — `warden-64.png`
* 3x — `warden-64-x3.png`

### colossus-80

COLOSSUS -- the 80x80 major-boss feasibility case of §4, in its own background CHR window.

* native — `colossus-80.png`
* 3x — `colossus-80-x3.png`


---

## What to judge

§8 asks for the five captures above and nothing else; the questions still open
are items **2**, **6** and **8** of the validation checklist.

| | |
|---|---|
| **2 battlefield composition** | does the screen read as two sides on one surface? |
| **6 enemy artwork and formations** | do all four sizes read, and does the 64 × 64 Warden have presence now? |
| **8 menu navigation** | is the current selection always obvious, and does cancelling ATTACK land where you expect? |

**On boss size.** Item 6 was a HOLD, not a rejection. The WARDEN is now a real
64 × 64 — four times the area of the thing you judged, which was 32 × 32
however the documents described it. The 80 × 80 COLOSSUS is included so the
next size up can be judged against something rather than argued about.

**The artwork remains provisional.** It establishes no character, setting or
style, and §4's instruction was to author artwork that uses the larger canvas
— not to commission final art.
