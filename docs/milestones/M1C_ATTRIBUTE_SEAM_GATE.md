# M1-C architecture review gate — the attribute seam

**Submitted:** 2026-12-07
**Authority:** Engineering Assignment 007-A §9
**Status:** **STOPPED at the gate. A visible palette artifact remains.**

Assignment 007-A §3 was right, and my earlier conclusion was incomplete. The
tile-seam experiment did not establish concealment of *attribute* aliasing, and
measurement now shows it is **not** concealed.

**Implementation of the production scrolling renderer has not begun.**

---

## 0. The finding in one paragraph

A native background tile is 8 pixels wide; a native palette region is 16; the
PPUMASK window is 8. So the attribute quadrant that owns the masked column also
owns its visible neighbour, and one of the two must get the wrong palette.
Measured: **a full-height artifact up to 8 pixels wide, immediately adjacent to
the masked strip when scrolling right and at the right screen edge when
scrolling left, present during 8 of every 16 pixels of horizontal travel —
8 consecutive frames out of 16 at the approved walking speed.** Vertical
scrolling is unaffected and seamless. No update schedule removes it; the best
reduces the maximum from 8 pixels to 7 and the time-integrated area by about
30%.

---

## 1. Representative Mesen screenshots

All in `evidence/instrumented/`, native 256 × 240 with no overscan cropping.
**Instrumented mode** — the script writes CHR, PPU memory and registers to
build a fixture the M1-B ROM cannot produce and to perform the writes a
renderer would. **None of it is evidence about the engine.**

| File | Shows |
|---|---|
| `experiment_attr_seam-attr-fixture-stationary.png` | the fixture with no aliasing — the model-validation baseline |
| `experiment_attr_seam-attr-aliased-stationary-masked.png` | the aliased layout, stationary, mask on |
| `experiment_attr_seam-attr-seam-worst-masked.png` | the worst measured case, mask on |
| `experiment_attr_seam-attr-seam-worst-unmasked.png` | the same with the mask off, for contrast |
| `magnified/attr-seam-worst-masked-x0-32.png` | **x 0–31 at 10×, rule every 8 source pixels** |
| `magnified/attr-seam-worst-unmasked-x0-32.png` | the same, unmasked |
| `magnified/attr-aliased-stationary-masked-x0-32.png` | the stationary aliased case magnified |

The magnified image is the one that settles it. Reading left to right:

| Source x | What is there | Correct? |
|---|---|---|
| 0–7 | black — the masked strip | yes, by design |
| **8–11** | **orange/brown** | **no — should be blue** |
| 12–23 | blue checkerboard | yes |
| 24–31 | brown | yes |

Four pixels of a visible column rendered in a neighbouring metatile's palette,
with the tile pattern correct. That is an attribute error and nothing else: the
fixture uses flat and checkerboard tiles whose patterns are identical across
palettes, specifically so a palette fault cannot be mistaken for a tile fault.

Magnification was done by `tools/magnify_png.py`, written for this because an
8-pixel artifact in a 256-pixel screenshot is invisible at native size and PIL
is not installed in this environment.

---

## 2. Maximum measured artifact width and duration

Measured against an **independently computed expected viewport** — derived from
the fixture's world model, the CHR pattern bits and palette RAM, never from
another PPU rendering (§5). Comparison is by colour-equivalence per scanline,
so no emulator palette table is needed.

### Width by scroll phase, mask on

Widths in pixels, indexed by `camera_x mod 16`:

| Direction | Schedule | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 | max |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| right | early | 8 | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 | **8** |
| right | late | 0 | 7 | 6 | 5 | 4 | 5 | 6 | 7 | 0 | **7** |
| right | visible | 0 | 7 | 6 | 5 | 4 | 5 | 6 | 7 | 0 | **7** |
| left | early | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 0 | **7** |
| left | late | 8 | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 | **8** |
| left | visible | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 0 | **7** |

| | |
|---|---|
| **Maximum width** | **8 pixels** (7 with the best schedule) |
| **Height** | full screen, 240 pixels |
| **Maximum area** | 8 × 240 = **1,920 pixels**, 3.1% of the picture |
| **Affected edge, scrolling right** | left, at x 8–15 — **immediately outside the mask** |
| **Affected edge, scrolling left** | right, at x 249–255 |
| **Phases affected** | **8 of 16.** Phases 8–15 are clean at every schedule |
| **Consecutive frames** | **8 of every 16** while scrolling horizontally, at 1 px/frame |
| **Direction dependence** | yes — the affected edge swaps with direction |
| **Phase dependence** | yes — width falls monotonically across the affected run |
| **Concealed by PPUMASK?** | **No.** The mask conceals the tile seam entirely and the palette seam not at all |
| Unmasked, for contrast | up to **79 pixels** wide — so the mask does remove the bulk |
| Direction reversal | **2 pixels** worst |
| Vertical scrolling, seam region excluded | **0** at every position tested |

### Why 8 of 16 phases and not all

The conflict depends on coarse-X **parity**. The 32 consecutive world columns
the nametable must hold map one-to-one onto its 32 columns, and the boundary of
that range falls *inside* an attribute quadrant for one parity and *between*
quadrants for the other. Phases 8–15 are the clean parity, measured as exactly
zero at every schedule and both directions.

### Vertical scrolling is genuinely seamless

Measured separately, excluding the horizontal seam region (x 24–231), because
the horizontal artifact is present regardless of vertical motion and an earlier
run reported it as a vertical fault:

| Sweep | Worst width |
|---|---|
| down through the physical nametable boundary (row 30) | **0** |
| up through the same boundary | **0** |
| down across the row-59 wrap | **0** |

30 rows of off-screen margin is real margin. The stacked arrangement delivers
what it promised in that axis.

---

## 3. Best-performing update strategy

Three schedules were compared (§7): **early** writes the quadrant from the
aliased column's palette, **late** from its pair partner's, **visible** picks
by which column has more visible pixels.

**None eliminates the artifact.** They move it and reshape it:

| | Max width | Time-integrated width over 16 phases |
|---|--:|--:|
| early, right | 8 | 36 |
| late / visible, right | 7 | 40 |
| early / visible, left | 7 | 28 |
| late, left | 8 | 36 |
| **best achievable, per-phase optimum** | **7** | **28** |

The per-phase optimum is `late` at phase 0 and `early` at phases 1–7, giving
`0,7,6,5,4,3,2,1`. In plain terms: **hold the old palette while the aliased
column has no right-edge sliver, then switch to the new one as soon as it
appears.** That is a 30% reduction in time-integrated artifact area against the
naive schedule and a 1-pixel reduction in the maximum.

Deferring the *tile* write by one phase is what buys the zero at phase 0 — at
phase 0 the aliased column has no visible sliver, so it can still hold the old
world column and its quadrant is then consistent.

**Physical nametable occupancy tracking** and the **128-byte attribute shadow**
are both required by the chosen strategy and are unaffected by which schedule
is used; they are what make the update a masked insert into a byte already in
RAM rather than a read of `$2007`. **Resource-derived reconstruction** was
evaluated and rejected: it must re-derive all four 2-bit fields from map data to
write one byte safely, three of which belong to metatiles that did not change,
for no correctness gain and more CPU per update.

---

## 4. Expected RAM and timing costs

Unchanged by this finding — the artifact is a presentation matter, not a
resource one.

| | Bytes | Where |
|---|--:|---|
| Attribute shadow, 2 × 64 | **128** | working memory |
| Camera world position + committed copy | 8 | zero page |
| Streaming cursors | ~8 | zero page |
| Column staging | ≤30 | working memory, possibly the existing row buffers |

Projected: zero page ~**100** of 256 (87 today), working memory ~**310** of
1,024 (149 today), internal RAM ~**920** of 2,048. Nothing scales with map
area.

| | |
|---|---|
| Payload, one tile column | 30 tile + 8 attribute = **38 bytes** |
| Payload, one tile row | 32 tile + 8 attribute = **40 bytes** |
| Frequency at 1 px/frame | one line per **8 frames** |
| Averaged | ~5 bytes/frame |
| Column transfer | **one** address setup + 30 writes, using the `+32` VRAM increment (`PPUCTRL` bit 2) |
| Vertical blank available after OAM DMA | ~1,760 of 2,273 cycles |

The 96-byte M0 queue budget is **not** reused; §13 of Assignment 007 requires
re-derivation with measurement, which has not been done because implementation
has not started.

---

## 5. Remaining presentation limitations

1. **The approved 8-pixel background mask stands and works** — it conceals the
   tile seam completely. That part of the architecture is sound.
2. **A palette artifact up to 8 pixels wide and 240 tall appears during half
   the horizontal scroll phases**, adjacent to the mask going right and at the
   right edge going left. It is **not** concealed.
3. It appears **only where the two world metatile columns involved use
   different palettes** — they are 31 tile columns apart, so in practice this
   means wherever the terrain's colour changes across roughly one screen width.
   The fixture is adversarial by design (palette changes every metatile) so it
   is always present there. **No content constraint is proposed as a fix**; §7
   forbids that and it would reintroduce the M1-A mistake in a new form.
4. **Vertical scrolling has no artifact at all**, including across the physical
   nametable boundary.
5. **Direction reversals are benign** — 2 pixels worst measured.
6. Nothing here is evidence about real hardware. Optional M9.

### Two defects in my own experiment, for the record

Both found by running it; each would have produced a false conclusion:

* **The model-validation baseline initially failed at 88 pixels** and the cause
  was neither the model nor the seam: the ROM's vertical-blank timing band
  applies PPUMASK colour emphasis for the NMI's duration, and the NMI outlasts
  the start of rendering, so the emphasis is cleared *part way along a
  scanline*. Some pixels of one row are tinted and some are not. The mapping is
  now built per scanline and the band is switched off.
* **Leftward sweeps first reported artifacts 152–247 pixels wide.** My
  `streamColumn` only implemented rightward streaming, so the fixture was
  simply never updated when travelling left. Had that been believed, the
  architecture would have been reported as catastrophically broken in one
  direction.

A third thing the baseline caught is worth naming because it *is* the
phenomenon: my fixture-building loop writes each attribute quadrant twice, once
per column of its pair, and both writes target the same two bits. When the two
columns hold non-adjacent world columns the second write wins and the first
column's palette is lost. The architecture's own defect appeared in the code
that was meant only to set up the test.

---

## 6. Recommendation

**I do not recommend accepting this as "artifact-free", and §3's instruction not
to claim that is correct.** What I recommend is a choice between three honest
options, and the decision is the architect's.

### Option A — accept an 8-pixel palette seam (recommended)

Proceed with the approved architecture and the per-phase-optimum schedule,
documenting the residual artifact precisely: up to 7 pixels, full height, half
the horizontal scroll phases, at one edge, only where terrain colour changes
across a screen width.

**Why I lean this way.** The artifact is adjacent to a strip that is already
blank, at the extreme edge of the picture, and is of the same kind and scale as
the colour fringing visible in many commercial NES games that scroll in four
directions. It costs nothing in RAM, CPU or sprite capacity. And it is bounded
and understood rather than lurking.

**What makes me hesitate.** It is a *moving* artifact in the player's
peripheral vision for half of all horizontal travel, which is different from a
static blanked strip the eye stops seeing. Only playtesting can say whether it
reads as "an NES game" or as "a bug", and that judgement is not mine.

### Option B — widen the concealment to 16 pixels

Blank 16 pixels rather than 8, hiding the whole attribute quadrant. PPUMASK
cannot do this, so it needs the leftmost two tile columns held at a constant
palette **and** the artifact column kept inside them — in effect a 16-pixel
border. Cost: 6.25% of the width, and §7 forbids adding permanent masking
without approval, which is why it is listed rather than done.

### Option C — accept a vertical seam instead

Side-by-side nametables make horizontal scrolling seamless and move the problem
to the vertical axis, where **nothing can hide it** — the artifact would be up
to 16 pixels tall across the full width, unmasked. Strictly worse. Listed for
completeness.

### What I would not do

Constrain the artwork so neighbouring palettes match across a screen width.
That is the M1-A palette defect's exact shape — an engine limitation presented
to content authors as a rule — and §7 rules it out.

---

**Awaiting the architect's evaluation.** On approval of Option A I will
implement the camera, streaming and attribute systems with the per-phase-optimum
schedule and the residual artifact documented in
`ATTRIBUTE_STREAMING.md`. Nothing further will be built until then.
