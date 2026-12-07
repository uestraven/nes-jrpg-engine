# 0003 — Four-directional scrolling: nametable, seam and attribute strategy

**Status:** **ACCEPTED AND CLOSED.** The mirroring and nametable strategy was
approved by Assignment 007-A §2. The residual attribute seam was accepted by
007-B §2 as a bounded presentation limitation, then **optimized to 4 pixels**
by 007-D..F under the **visibility-weighted ownership policy** (008 §3 asks
that this record state the final policy, below) and granted final owner
acceptance by Assignment 008 §1.
**Superseded within this record:** the "late at phase 0, early afterwards"
schedule of 007-B §3, and the 7-pixel and 8-pixel bounds reported against it.
**Date:** 2026-12-07, status updated 2026-12-07 after 007-B
**Authority:** Engineering Assignment 007 §6, §6.1, §11
**Supersedes:** the open version of this record, which posed the attribute
question only. **Related:** `docs/decisions/0004` (M1-C prerequisites).

---

## 1. The decision, in one paragraph

**Stacked nametables (MMC3 horizontal mirroring, `$A000 = $01`), giving a
32 × 60 tile virtual map. Vertical scrolling is seamless. Horizontal scrolling
rewrites the nametable column that aliases the one arriving at the right edge,
and that write is hidden by clearing PPUMASK bit 1, which blanks the leftmost 8
pixels of the background.** Attributes are managed through a 128-byte CPU-side
shadow, two 64-byte halves, with complete bytes written to VRAM and never read
back.

The cost is **8 pixels of the left edge showing the backdrop colour,
permanently**: 3.1% of the picture's width. That is a presentation compromise,
and §6 requires architectural approval before it is locked. §8 is the request.

---

## 2. Why one axis must have a seam — the arithmetic

This is forced, not chosen.

| | |
|---|---|
| Nametable RAM on the cartridge | **2 KiB** — two physical nametables. The hardware contract forbids adding more |
| Screen | 32 × 30 tiles, 256 × 240 pixels |
| Stacked (horizontal mirroring) | **32 × 60** tiles — 30 rows of vertical margin, **zero** columns of horizontal margin |
| Side by side (vertical mirroring) | **64 × 30** tiles — 32 columns of horizontal margin, **zero** rows of vertical margin |

Quoting <https://www.nesdev.org/wiki/Mirroring> (read 2026-12-07):

> "A vertical arrangement of the nametables results in **horizontal
> mirroring**, which makes a **32x60 tilemap**. … This is most commonly used
> for games which only scroll vertically **or in all directions**."

> "A horizontal arrangement of the nametables results in **vertical
> mirroring**, which makes a **64x30 tilemap**. … This is most commonly used
> for games which only scroll horizontally."

The screen consumes the whole of one axis in either arrangement. So in that
axis the tile line that must be rewritten for the incoming edge **is the same
physical memory** as the line still displayed at the outgoing edge. There is no
off-screen copy to prepare. Four-directional pixel scrolling on 2 KiB cannot
avoid that aliased write.

### Why the masked axis must be horizontal

The only tool the PPU offers for hiding an edge is PPUMASK, and it is
one-sided. From <https://www.nesdev.org/wiki/PPU_registers> (read 2026-12-07):

> Bit 1: "1: Show background in leftmost 8 pixels of screen, 0: Hide"

and when hidden those pixels are "transparent and thus drawing the backdrop
color there". **There is no equivalent register for the top, bottom or right
edge.** So if the artifact is to be hidden at all, it must be on the left,
which means the seam must be horizontal, which means the nametables must be
**stacked**.

That is the whole derivation. The mirroring choice is a consequence of where
the hardware can hide things, not a preference.

---

## 3. Approaches evaluated

| Approach | Outcome |
|---|---|
| **Stacked + left-8 mask** | **SELECTED.** Seamless vertical, horizontal seam hidden in 8 masked pixels. Cost: 8 px of permanent backdrop at the left edge |
| Side by side + masked vertical seam | **Impossible.** No register hides the top or bottom 8 pixels |
| Side by side, relying on CRT overscan to hide a vertical seam | **Rejected.** This is an emulator-first project; Mesen presents all 240 lines under the pinned configuration. It would also make correctness depend on the player's television |
| Cover the seam with sprites | **Rejected.** An 8 × 240 strip is 30 sprites — half of OAM — and one of the 8 sprites per scanline across the whole screen height. That is a material compromise to future sprite capacity, for a worse result than a register bit |
| Switch mirroring with the direction of travel | **Rejected.** Changing `$A000` reinterprets the existing contents of both nametables, so the picture would scramble on every turn unless both were redrawn. Not viable for continuous turning |
| Whole-tile (8 px) scroll steps in the seam axis | **Rejected**, and forbidden: §6 requires pixel scrolling at all fine-scroll offsets |
| Restrict the world to 32 tiles wide | **Rejected.** §14 asks for a 64 × 60 metatile environment, 128 tiles wide |
| Four-screen mirroring | **Rejected.** Requires extra cartridge RAM; the hardware contract forbids it |
| Reduce the playfield vertically with a status bar | **Rejected for now.** It would give vertical margin at the cost of far more than 8 pixels, and M1-C has no status bar to justify |

Per §6, **no competing complete renderer was implemented.** One bounded
instrumented experiment answered the one question the choice turns on (§7).

---

## 4. Physical nametable organisation

With `$A000 = $01`, from `BANKING_CONTRACT.md` (established by the M0 mirroring
diagnostic and re-confirmed in §7):

```
logical $2000 ≡ $2400  -> physical nametable A   virtual tile rows  0..29
logical $2800 ≡ $2C00  -> physical nametable B   virtual tile rows 30..59
```

* **Coarse X wraps at 31** and toggles PPU address bit 10, which horizontal
  mirroring ignores — so horizontal wrap stays inside the same physical
  nametable. This is the aliasing.
* **Coarse Y wraps at 29**, not 31, and toggles bit 11, which selects the
  physical nametable — so vertical wrap crosses from A to B seamlessly.

That `29` is from <https://www.nesdev.org/wiki/PPU_scrolling> (read
2026-12-07): the Y increment resets coarse Y and toggles the vertical nametable
bit **at 29**; at 31 it wraps without toggling, and rows 30–31 address the
attribute table rather than tiles. **A nametable has 30 usable tile rows, not
32** — §11 of the assignment names this explicitly and it is the reason the
virtual map is 60 rows rather than 64.

The engine therefore treats VRAM as a **ring buffer in both axes**: 32 columns
modulo 32, and 60 rows modulo 60 across two physical nametables. A world tile
coordinate maps to physical VRAM by

```
vram_col = world_tile_x mod 32
vram_row = world_tile_y mod 60
nametable = (vram_row < 30) ? $2000 : $2800
address   = nametable + (vram_row mod 30) * 32 + vram_col
```

**World, camera, logical nametable address and physical nametable memory are
four different things** (§6 warns against conflating them), and the mapping
above is the only place the engine converts between the last two.

---

## 5. Expected seam behaviour

Measured in §7 rather than predicted. **§5 as originally written was wrong
about the horizontal axis** and is corrected here: it claimed nothing visible
remains, which is true of tiles and false of attributes.

| Axis | Tiles | Attributes |
|---|---|---|
| **Vertical** | **no seam** — 30 rows of off-screen margin, confirmed 0 errors through the physical nametable boundary and the row-59 wrap | **no seam** |
| **Horizontal** | **no visible seam** — the incoming column is written into the masked strip | **a visible artifact up to 8 px wide and 240 tall, during 8 of every 16 scroll phases** |

The attribute artifact exists because a palette region is 16 pixels wide and
the mask is 8: the quadrant owning the masked column also owns its visible
neighbour, and one of the two must take the wrong palette. Full measurement,
per-phase profile, schedule comparison and magnified screenshots:
`docs/milestones/M1C_ATTRIBUTE_SEAM_GATE.md`.

At fine X scroll *s* with coarse X *c*, nametable column *c* is displayed at
screen x `0 .. 7-s` **and** the same memory supplies screen x `256-s .. 255`.
The left occurrence is entirely inside the masked strip; the right occurrence
shows the newly written content, which is what should be there. The column is
written when coarse X advances — once per 8 pixels of travel — before any of it
is exposed on the right.

**What the player sees:** an 8-pixel column of backdrop colour down the left
edge of the screen, always, whether scrolling or not. No tearing, no garbage,
no flicker, and no change in behaviour at any fine-scroll offset.

---

## 5a. THE FINAL ACCEPTED POLICY — visibility-weighted ownership

This supersedes §5's schedule discussion and 007-B §3's phase-based mandate.

The contested quadrant serves two physical columns. With fine scroll `s`:

| | Visible width | Where |
|---|--:|---|
| the **aliased** column | `s` | right edge, x 256−s..255 (its other occurrence, x 0..7−s, is entirely inside the 8-pixel mask) |
| its **partner** | `8 − s` | left edge, x 8..15−s |

**The quadrant is given to whichever member has more pixels on screen**, so the
error is `min(s, 8−s)`:

| phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| error (px) | 0 | 1 | 2 | 3 | 4 | 3 | 2 | 1 | **0** |
| edge | — | R | R | R | R | L | L | L | — |

Maximum **4 px**, integrated **16 pixel-frames** per 16-phase cycle. `s = 4` is
a tie and goes to the partner, deterministically
(`ATTR_OWN_PARTNER_MAX` in `world.inc`).

**Four pixels is the arithmetic minimum of this choice, not a tuning result.**
Whichever member is favoured, the other is wrong by `min(s, 8−s)`, which peaks
at 4. Going below it requires different hardware, not a better schedule.

**Phases 8–15 are free of conflict** because at odd coarse X the field's two
members hold adjacent world columns — the halves of one metatile — and
therefore share a palette. Measured 0 at every condition.

**The artifact alternates edges** within each 8-pixel step as ownership
changes. That is a consequence of the policy and is documented rather than
treated as a defect.

Three properties the implementation must preserve, each of which was a measured
defect before it was an invariant:

1. **Ownership describes the presented frame.** The queue prepared during frame
   N is flushed by the NMI at frame N+1 together with the scroll written from
   `cam_shown`, so ownership is computed from `cam_x` with no phase offset and
   no direction test.
2. **The staging arrays are keyed to the contested members, not to the streamed
   column.** Eastward the streamed column is the aliased member; westward it is
   the partner.
3. **Re-ownership applies only while the staged column still shares the
   contested quadrant**, and only after a real column stream has staged
   palettes.

Full measurement history: `docs/milestones/M1C_SEAM_OPTIMIZATION.md`.

## 6. Attribute management

**A 128-byte CPU-side shadow: 64 bytes per physical nametable.** This is the
allocation §11 proposes, and it is accepted rather than replaced by
resource-derived reconstruction, for one reason: the alternative must re-derive
all four 2-bit fields of a byte from map data to write that byte safely, and
three of the four belong to metatiles that are not the one that changed. The
shadow makes a partial update a masked insert into a byte the engine already
has, which is the same operation the M1-B renderer already performs on
`attr_buf` and which is already proven idempotent.

| Requirement from §11 | How it is met |
|---|---|
| Independent palette per 16 × 16 metatile | unchanged from M1-B; each metatile writes its own 2-bit field |
| All four quadrants | the quadrant comes from the **destination** nametable position, as in M1-B |
| Partial attribute-byte updates | masked insert into the shadow, then the **whole** byte is queued |
| No unsafe PPU read-modify-write | the shadow is the read source; `$2007` is never read |
| Physical nametable reuse | the shadow is indexed by physical nametable, so a reused byte is tracked where it actually lives |
| Odd world alignments | no even-alignment requirement exists; §6 forbids imposing one |
| Bottom nametable attribute region | attribute row 7 of each nametable covers tile rows 28–29 in its top quadrants only; its bottom quadrants address rows 30–31, which are not displayed, and are never written from map data |
| Vertical wrapping at 30 rows | the row ring is modulo 60 across two nametables, and the attribute shadow follows the same mapping |
| Not rewriting on every pixel | attribute bytes are touched only when a tile row or column is streamed — once per 8 pixels of travel, not once per pixel |
| Tracked by occupancy, not camera origin | the shadow is indexed by physical VRAM position, which is what occupancy means |
| The uniform-palette restriction stays withdrawn | nothing here reintroduces it; `M1A_ERRATUM.md` records why |

A streamed **column** spans 30 tile rows = 8 attribute rows, so it touches 8
attribute bytes. A streamed **row** spans 32 tile columns = 8 attribute
columns, so also 8.

---

## 7. The bounded experiment, and what it measured

`tools/container/harness/experiment_scroll_seam.lua`, run in **instrumented**
mode because it writes PPU memory and registers directly to reach states the
M1-B ROM cannot. **Its evidence is not evidence about the engine** and is
written to the instrumented directory accordingly.

25 assertions, 0 failed.

| Measured | Result |
|---|---|
| `$2000` and `$2400` under `$A000 = $01` | **same** physical memory — a write to one appears at the other |
| `$2000` and `$2800` | **different** — the second nametable is genuinely available for vertical margin |
| `$2800` and `$2C00` | same |
| Writing the aliased column changes the leftmost 8 pixels | **true at every fine-X offset 0, 1, 3, 5, 7** |
| …changes the middle of the screen | **false at every offset** |
| …changes the right edge | true at offsets 5 and 7 — the new content correctly arriving |
| With PPUMASK bit 1 cleared, column 0 becomes a single uniform value | **true at every offset** |
| Masking changes anything outside the leftmost 8 pixels | **false** |
| Width of the masked strip, measured pixel by pixel | **exactly 8** |

Screenshots: `seam-fineX{0,1,3,5,7}-masked-{off,on}.png`, ten images, in
`evidence/instrumented/`.

**Two defects in the experiment itself**, both found by running it, both worth
recording because each would have produced a false conclusion:

* the first marker tile was index 0, which is `blank` and renders in the
  backdrop colour — the same thing the mask draws. Masked and unmasked
  screenshots came out **byte-identical** and the experiment appeared to show
  the mask doing nothing. The marker is now chosen by measurement: a tile whose
  pixels differ from the backdrop;
* the column was not restored between offsets, so four of the five iterations
  compared a marker-filled column against itself and reported **no artifact**.
  Had that been believed, the conclusion would have been that no mask is needed.

---

## 8. The approval this record is asking for

Per §6, presenting the compromise rather than locking it.

> **The leftmost 8 pixels of the background are permanently blanked, showing
> the backdrop colour. The visible playfield becomes 248 × 240 instead of
> 256 × 240 — a 3.1% reduction in width.**

| | |
|---|---|
| Visible edge artifacts | **none.** That is what the mask buys |
| Permanent masking | **yes, 8 pixels, left edge only** |
| Viewport reduction | 8 of 256 pixels of width; no reduction in height |
| Sprite capacity | **unaffected.** No sprite is spent on the seam. Sprites may still be shown in the leftmost 8 pixels independently (PPUMASK bit 2), and whether to is a later decision |
| Alternative with no compromise | **none exists** on this hardware contract — §2 and §3 |

This is the standard solution on the NES and the reason PPUMASK bit 1 exists.
If it is not approved, the honest alternatives are: a status bar or other
deliberate viewport reduction to buy vertical margin; restricting worlds to one
nametable's width; or abandoning pixel-accurate four-directional scrolling.
Each is a larger compromise than 8 pixels.

**Implementation of the streaming renderer has not begun**, and will not until
this is approved or redirected.

---

## 9. Estimated RAM cost

Derived, to be replaced by measurement during implementation (§15).

| | Bytes | Where |
|---|---|---|
| Camera world position | 4 | zero page — 4 already reserved as `camera_x`/`camera_y` |
| Committed camera copy, for frame coherence (§8, §12) | 4 | zero page |
| Streaming cursors — next tile column and row, per axis | ~8 | zero page |
| Attribute shadow, 2 × 64 | **128** | working memory |
| Column staging buffer, 30 bytes | 30 | working memory — the existing 64 bytes of row buffers may serve instead |
| VRAM queue | 256 | unchanged, `$0300` |
| OAM shadow | 256 | unchanged, `$0200` |

Expected totals: zero page ~**100** of 256 (87 today); working memory ~**310**
of 1,024 (149 today); internal RAM ~**920** of 2,048. **No allocation scales
with map area** — the working set is one row or one column, as in M1-B.

## 10. Estimated VRAM traffic

At the approved 1 pixel per frame, a tile boundary is crossed **once every 8
frames**, and diagonal movement does not exist.

| Event | Payload |
|---|---|
| One tile column | 30 tile bytes + 8 attribute bytes = **38** |
| One tile row | 32 tile bytes + 8 attribute bytes = **40** |
| Per frame, averaged | 40 / 8 = **5 bytes** |

So the payload is small and the **transfer cost**, not the byte count, is what
§13 requires budgeting — a point that record takes seriously because a column
and a row cost differently:

* a **column** can use the `+32` VRAM increment (`PPUCTRL` bit 2, "1: add 32,
  going down") — **one address setup and 30 sequential writes**;
* a **row** uses the `+1` increment — one address setup and 32 writes.

Without the `+32` increment a column would need 30 address setups, which is
why that bit matters more than the byte count does.

## 11. Estimated CPU timing requirement

**Superseded by measurement: `PRODUCTION_FRAME_TIMING.md` §4.** The answer is
`671 + 15.88 × queue_bytes` cycles for the interval that must fit the vertical
blank, a ceiling of 100 queue bytes, and a budget of **80**. Three things this
section's framing got wrong, kept because they are the instructive part:

* **The per-byte cost is 15.88 cycles, not ~8.** The 8 below counts the two
  instructions and forgets the loop overhead and the 4-byte command header.
* **A column costs 79 queue bytes, not 38.** Headers dominate: a column's 8
  attribute bytes are 8 apart in the attribute table, so each needs its own
  command, and 8 headers cost 32 bytes against 8 of payload.
* **The fixed charge is 671 cycles, not the 513 of OAM DMA**; register save,
  `PPUMASK`, `PPUCTRL`, the `$2006` latch reset and two scroll writes are the
  other 158, and they are unavoidable.

The guess that "a single column or row looks affordable within one vertical
blank with margin" was nonetheless right, and the NESdev page's advice of about
64 bytes per NMI turned out to sit sensibly below the measured 100-byte ceiling.

The original arithmetic, for the record:

| | Cycles |
|---|---|
| NTSC vertical blank | 2,273 |
| OAM DMA | 513 or 514, ~23% |
| Remaining | ~1,760 |
| A `$2007` write from a buffer, 6502 | ~8 (`lda abs,y` + `sta abs`) plus loop overhead |
| 30-byte column, body only | ~240–330 |
| Address setup, `$2006` pair plus `$2000` increment-mode change | ~30 |

A single column or row therefore looks affordable within one vertical blank
with margin, and **the 96-byte M0 budget is not reusable** — it was derived
against a vertical blank with nothing else in it. The NESdev scrolling page
advises that most games write "no more than about 64 bytes of nametable data
per NMI", which is below the current nominal budget and is itself a reason to
re-derive rather than inherit.

## 12. Limitations and future extension implications

1. **8 pixels of the left edge are gone**, permanently, pending §8.
2. **Only one axis is free.** Any future feature wanting vertical margin — a
   status bar, a split-scroll effect — competes with nothing, but anything
   wanting *horizontal* margin has none.
3. **A world is at most 255 metatiles per axis** (the map format's byte-wide
   dimensions), unchanged by this decision.
4. **Column access is not O(1)**: the map format is row-indexed, so a column
   costs one row-table lookup per row. Vertical and horizontal streaming will
   not cost the same, and §16 requires both be measured rather than assumed.
5. **NPC sprites are unaffected** by the mask, but the 8-sprite-per-scanline
   limit is untouched and unmeasured beyond one entity.
6. **Animated terrain** would contend for the same VRAM queue as streaming;
   nothing here reserves room for it, and §13 forbids claiming unimplemented
   features have been timing-qualified.
7. **Movement rates.** This architecture sustains one tile line per 8 pixels of
   travel. At 1 px/frame that is one line per 8 frames. The supported movement
   configurations and what streaming can sustain are stated in
   `MAP_STREAMING.md` when it exists; §5 forbids silently claiming
   compatibility with configurations the streaming cannot sustain, and the
   faster documented configurations (4 and 8 px/frame) demand a line every 2
   frames and every 1 frame respectively and have **not** been qualified.
