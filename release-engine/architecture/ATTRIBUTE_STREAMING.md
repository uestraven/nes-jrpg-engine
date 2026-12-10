# Attribute streaming

How background palette assignment is maintained while the camera scrolls, and
the one artifact it cannot eliminate.

**Authority:** Assignment 007 §11, 007-A §3–§8, 007-B §2–§5, 007-D..F, and
Assignment 008 §1 (final owner acceptance).
**Decision record:** `docs/decisions/0003` §5a carries the **final accepted
policy**. **Gate submission:** `docs/milestones/M1C_ATTRIBUTE_SEAM_GATE.md`.
**Measurement history:** `docs/milestones/M1C_SEAM_OPTIMIZATION.md`.

> **ACCEPTED BOUND: 4 PIXELS.** Sections 2, 3 and 3a below describe the
> schedules that preceded it and their 7- and 8-pixel bounds. Those are
> **superseded**; they are kept because the measurements that rejected them are
> the reason the final policy is what it is. For the policy in force, read
> `0003` §5a.

Read `METATILE_FORMAT.md` first for what an attribute byte is, and
`MAP_STREAMING.md` for the ring mapping this follows.

---

## 1. The problem, stated exactly

Three different widths collide, and no arrangement of them divides evenly.

| | Width |
|---|---|
| A background tile | **8 px** |
| An attribute palette region (one quadrant) | **16 px** |
| The PPUMASK left-edge window | **8 px** |

Horizontal scrolling on 2 KiB of nametable RAM requires rewriting the tile
column that **aliases** the one arriving at the right edge — `0003` §2 derives
why that is forced rather than chosen. The 8-pixel mask hides the tile write
completely, which the tile-seam experiment established (`0003` §7).

It does **not** hide the attribute write, because **the quadrant that owns the
masked column also owns its visible neighbour**. One 16-pixel palette region
spans both. Whichever palette that quadrant is given, one of the two tile
columns it covers is wrong, and only one of them is behind the mask.

**This was initially claimed to be concealed, on the strength of the tile
experiment alone. Assignment 007-A §3 rejected that claim and was right to.** A
bounded adversarial experiment then measured it.

---

## 2. What was measured

`tools/container/harness/experiment_attr_seam.lua`, **instrumented** mode — it
writes CHR, PPU memory and registers to build a fixture the ROM cannot produce.
Per `REFERENCE_EMULATOR.md` §4, **none of it is evidence about the engine**, and
its output goes to the instrumented evidence directory.

Compared against an **independently computed expected viewport**, derived from
the fixture's world model, the CHR pattern bits and palette RAM — never against
another PPU rendering, which Assignment 007-A §5 explicitly forbids.

| | Result |
|---|---|
| Maximum artifact width | **8 px** naive, **7 px** under 007-B's schedule — **superseded: 4 px under the accepted policy**, `0003` §5a |
| Height | full screen, 240 px |
| Scroll phases affected | **8 of 16** — the conflict depends on coarse-X parity |
| Affected edge, travelling right | left, at x 8–15, immediately outside the mask |
| Affected edge, travelling left | right, at x 249–255 |
| Direction reversal | **2 px** worst |
| Vertical scrolling, including across the physical nametable boundary and the row-59 wrap | **0 px** |
| Unmasked, for contrast | up to **79 px** — the mask does remove the bulk |

Phases 8–15 are the clean parity, measured as **exactly zero** at every
schedule and in both directions.

The fixture is adversarial by design — the palette changes every metatile — so
the artifact is always present in it. In ordinary content it appears only where
terrain colour changes across roughly one screen width.

### 2a. The oracle was strengthened, and the figures did not move

Assignment 007-B's review addendum, **item 3**, asked that the pixel oracle be
hardened so that a *systematic* palette error could not pass through its
learned colour equivalence. It could have, in two ways, and both are now closed.

The oracle groups sampled pixels by their expected NES colour index, learns
which rendered value stands for each, and counts disagreements. The weaknesses:

1. **It learned from the same pixels it judged.** An error wide enough to be the
   majority of its colour group in a row would define itself as correct. The
   mapping is now learned **only from x 32–223**, a band that excludes both the
   left seam (x 0–15) and the right edge (x 248–255), and is then *applied* to
   the region under test. A seam error can no longer vote on the standard that
   measures it.
2. **It never checked injectivity.** If two distinct expected colours resolved
   to the same rendered value, a palette *swap* between them was completely
   invisible. Distinct expected colours must now render distinctly, and a
   collision is a reported failure.

A third guard was added: the winning rendered value must account for **≥80%**
of its group, so a group with no clear majority fails rather than being
resolved by vote. A pixel whose expected colour never appears in the
calibration band is counted as **unjudged** and reported, never as correct.

All three are asserted, not merely computed. Measured: **0 calibration
problems, 0 unjudged pixels.**

**The conclusions did not change**, which is the point of reporting this:

| Schedule | Masked worst | Where |
|---|--:|---|
| early | **8 px** | x 8–15, phase 0 |
| **late / visible** | **7 px** | x 8–14, phase 1 |
| unmasked, same camera position | 12 px | x 0–11 |

So the **≤ 7 px** figure that 007-B §4's acceptance boundary rests on survives a
calibration that cannot launder it. Had the figures moved, the earlier
acceptance would have been based on a measurement artifact.

**That boundary has since been superseded by a stricter one.** 007-D..F
replaced the schedule measured here, and the accepted bound is **4 px** — the
arithmetic minimum of `min(s, 8−s)`. `0003` §5a; the measurements are in
`M1C_SEAM_OPTIMIZATION.md`, taken by the authentic-mode pixel oracle
`tools/container/harness/qualify_seam_pixels.lua`, which is a stronger
instrument than the one used for the table above.

### The negative control, and the one thing it cannot cover

Assignment 007 §16 asks for negative controls, and `CLAUDE.md` §5 is blunter: a
test that cannot fail is not a test. "0 bad pixels" is the same number a blind
oracle reports, so the oracle is shown to answer differently when the picture
is wrong.

**One attribute byte is forced to its complement** — a *localised* systematic
palette error, which is the class the architecture can actually produce and the
class the seam belongs to. Measured: `$23DB` forced from `$22` to `$DD` gives
**32 bad pixels across 32 columns, x 96–127**, which is exactly the span that
byte serves. The fixture is then re-measured and asserted clean, so the control
leaves no damage behind for later measurements to read.

**What it cannot cover, stated so the guarantee is not overread.** A palette
permutation applied **uniformly to the whole frame** is invisible to
colour-equivalence *by construction*: the learned mapping simply learns the
permuted colours, stays injective, and reports nothing. That is a deliberate
trade — it is what lets the comparison work with no emulator palette table at
all — and it is precisely why the mapping is calibrated away from the seam
rather than trusted blindly.

A uniform permutation is also not a failure mode of streaming. It would be a
palette-upload defect, and `qualify_world.lua` checks palette RAM against the
tileset directly (`verifyPalettes`).

The three Python oracles have matching controls in
`EmulatedOracleNegativeControls`, including one that pins the width of the
masked-column exemption to **exactly one column** — because that exemption is
otherwise a place for a real error to hide, and the scene-prep defect in §3b
lived at screen x 8–15, immediately beside it.

---

## 3. The schedule, and why this one

Three schedules were compared. **Early** gives the quadrant the aliased
column's own palette; **late** gives it the pair partner's; **visible** picks by
which column has more visible pixels.

**None eliminates the artifact.** They reshape it:

| | Max width | Time-integrated width over 16 phases |
|---|--:|--:|
| early, right | 8 | 36 |
| late / visible, right | 7 | 40 |
| early / visible, left | 7 | 28 |
| late, left | 8 | 36 |
| **per-phase optimum** | **7** | **28** |

The optimum is **late at phase 0, early at phases 1–7**, giving widths
`0,7,6,5,4,3,2,1`. In plain terms: hold the old palette while the aliased
column has no right-edge sliver, then switch as soon as one appears. A 30%
reduction in time-integrated area against the naive schedule, and 1 pixel off
the maximum.

**Assignment 007-B §3 mandated this schedule.** It is implemented by two
routines in `src/world/stream.s`:

| Routine | When | What |
|---|---|---|
| `stream_attr_column` | the crossing frame (phase 0) | at **odd** coarse X writes the aliased column's own palette — no conflict exists in that parity. At **even** coarse X writes nothing: that is the "late" half |
| `stream_attr_early` | phase 1, once per 16-pixel cycle, guarded by `str_attr_phase` | at even coarse X, switches the quadrant to the aliased column's palette now that its sliver is visible |

`str_attr_phase` is what keeps this to once per cycle. Assignment 007 §11
forbids rewriting attributes on every pixel, and without the guard the phase-1
condition holds for seven consecutive frames.

### A deferral that was tried and reverted

Moving the odd-parity write to phase 1 as well — so that no single frame ever
carried both a tile column and its attribute bytes — was implemented, measured
and reverted. It changed the worst frame's queue occupancy **not at all**,
because skip-if-unchanged already drops more than half of all attribute writes
and the two were rarely co-resident. And it would have put a one-frame palette
artifact into the coarse-X parity measured as **exactly zero**. Cost with no
benefit. The reasoning that motivated it — a vertical-blank overrun — was itself
an artifact of timing the wrong interval; `PRODUCTION_FRAME_TIMING.md` §4.1.

---

## 3a. The residual seam in the shipped renderer — measured

§2 measured an adversarial fixture under an instrumented script. This measures
the **production ROM** on the coherent 64 × 60 demonstration map, by the
displayed-region oracle in `EmulatedWorldAttributePalettes`, which maps every
displayed quadrant through the ring and compares it against the compiled map.

| Direction | Worst | Where | Frames affected |
|---|---|---|---|
| right | **one quadrant** | screen x 8–15 | **24 of 96** — phases 2–7 |
| left | **one quadrant** | screen x 8–15 | **4 of 96** — phase 7 |
| down | **none** | — | 0 of 96 |
| up | **none** | — | 0 of 96 |
| **stationary, 120 frames** | **none** | — | **0** |

**What this does and does not establish.**

* The affected region is the **visible half of the leftmost attribute
  quadrant**. A quadrant is 16 px and the mask is 8, so x 0–7 is hidden and
  x 8–15 is not. That is the conflict §1 describes, in the shipped code, at the
  edge §2 predicted. **Under the accepted policy the affected edge alternates**
  between there and the right edge, by phase — `0003` §5a.
* **This oracle resolves quadrants, not pixels.** It can say the quadrant at
  x 8–15 holds the wrong palette; it cannot say how many of those 8 pixels
  visibly differ. §2's figure of **7 px** comes from a pixel-exact comparison
  and is the number that speaks to 007-B §4's boundary. **The ≤7 px claim rests
  on §2, not on this table**, and Assignment 007-B's review addendum item 6
  asks for exactly that distinction.
* **The low frame counts are a content effect, not an architectural
  improvement.** The seam appears only where the two world metatile columns
  sharing a quadrant use different palettes, and on a coherent map that is rare.
  §2's fixture changes palette every metatile and is the bound: **8 of 16
  phases**. Nothing here supersedes it.
* **Vertical scrolling is seam-free in the production ROM**, not merely in the
  fixture, including across the physical nametable boundary and the row-59 wrap
  (`test_palettes_stay_correct_across_the_nametable_row_boundary`).
* **A stationary camera shows nothing *from the streamer*** — it does no work
  when the camera does not move, because the cursors are compared rather than
  counted. 007-B §5 asked for this to be established and it is.

  **But that was not the whole stationary story, and the first version of this
  section was wrong.** Scene *preparation* had a defect of exactly the shape
  007-B §5 was asking about: with the camera stationary at x = 0, the leftmost
  visible metatile column rendered in the wrong palette — 8 pixels wide, full
  height, permanently, with no scrolling involved. §3b.

### The defect this measurement found

The first run of this oracle did **not** report a bounded seam. It reported a
run of wrong metatiles **16 metatile columns from the camera** — the ring period
— growing by one per column crossed and never repaired.

The cause was in `stream_attr_quadrants`, which grouped a column's 16 quadrant
rows into 8 attribute bytes by pairing rows 2k and 2k+1. **That pairing is only
valid when the camera's top tile row is a multiple of four.** Attribute byte
boundaries are fixed in VRAM at every fourth tile row; the camera's top row is
wherever the player left it. At `cam_trow = 14` the four tile rows of k = 0
straddle two bytes, the second field was merged into the first byte's index, and
a neighbouring metatile's palette was destroyed.

It was **permanent** rather than transient for the reason §5 gives: `attr_mirror`
recorded the wrong value as sent, so skip-if-unchanged declined to repair it.
The mechanism that makes the streamer cheap is the same one that makes a bad
write stick.

Two consequences beyond the fix:

* **`attr_stage` had the same misalignment.** It indexed palettes by
  `cnt0 / 2`, counting from the camera's top row, where quadrant rows begin at
  even tile rows. The index is `(cnt0 + (cam_trow & 1)) / 2`.
* **A column touches 9 attribute bytes, not 8**, three times in four. That
  raised the worst-case queue occupancy from 79 to 84 bytes and the production
  budget with it — `PRODUCTION_FRAME_TIMING.md` §4.3. An off-by-one in a
  grouping assumption turned out to be a budget change.

Both the pairing and the staging index were written from the structure of the
*column* rather than the structure of the *attribute table*, which is the same
mistake in two places.

## 3b. Scene preparation had the same conflict, resolved the wrong way

**Found by `qualify_world.lua` in authentic mode, not by any Python test.**

Scene preparation fills the nametables from a 32-column window `[c0+1, c0+32]`
— deliberately starting one past the camera's own column, because the masked
column is where the *incoming* column belongs. For tiles that is the whole
mechanism that makes scrolling possible.

For **attributes** it was wrong. The quadrant covering physical columns
`c0 mod 32` and `c0+1 mod 32` was written from the window member at offset 31,
which is world column **c0+32** — the incoming column, behind the mask. It
shares the quadrant with the *visible* column c0+1, and the mandated schedule
is LATE at phase 0: the quadrant must show the **visible** column's palette,
because the aliased column has no right-edge sliver yet.

**On a map no wider than one screen the incoming column is off the map
entirely**, so the quadrant took the blank palette 0.

Measured on the interior map: `$23C0` held `$CC` — the two left quadrants read
palette 0 where the map says 3, while the two right quadrants were correct. On
screen that is an 8-pixel column at x 8–15, full height, in the wrong palette,
**with the camera stationary at the origin**.

The fix is one comparison: offset 31 resolves to offset 0 instead. It only
arises when `c0` is even; for odd `c0` the quadrant's even member already
resolves to offset 30 — world column c0+31, the rightmost visible column — so
the loop picks a visible member unaided.

### Why no Python test saw it

Two reasons, both worth keeping.

1. **The displayed-region oracle starts at screen x 8** and the large
   demonstration map's spawn puts the camera at x = 40, so `tx0` was never 0
   and the leftmost quadrant of a *stationary, origin* camera was never the one
   under test. The Mesen qualification checks the small maps, whose camera
   **cannot** move off zero.
2. **There was no tile oracle at all.** The palette oracle existed; its tile
   counterpart did not. Two oracles' worth of surface, one oracle.

Both gaps are closed: `EmulatedWorldNametableTiles` checks every displayed tile
against the compiled map through the ring, on every map including the
one-screen ones, and
`test_the_leftmost_visible_metatile_has_the_right_palette` is the direct
regression test. It was confirmed to fail against the unfixed ROM.

**The general lesson** is the one the project keeps relearning: a check that
only ever runs in one configuration is testing that configuration, not the
engine. The camera's starting position was an incidental property of one map,
and it was load-bearing for the test coverage.

## 4. The accepted limitation

**Assignment 007-B §2 accepted Option A**: a bounded residual seam, as an
**accepted provisional presentation limitation**, subject to owner playtesting.

The acceptance boundary 007-B §4 sets:

| Condition | Status |
|---|---|
| Residual horizontal palette seam no wider than **7 px** | the mandated schedule's measured maximum is 7. **Since superseded:** the accepted policy measures **4 px**, and 4 is the arithmetic minimum — `0003` §5a |
| **No** vertical seams | measured 0 at every position tested |
| **No** stale attribute corruption | `attr_mirror` is what makes this true; §5 |
| **No** added masking | none added — the 8-pixel left mask is the approved one and nothing widened it |
| **No** forced blanking during ordinary exploration | forced blank is used only on a scene load |
| **No** reliance on overscan or artwork | no content constraint is imposed; see below |

**No palette constraint is placed on artwork.** Assignment 007-A §10 forbids
it, and it would reintroduce the M1-A defect in a new form — an engine
limitation handed to content authors as a rule. `M1A_ERRATUM.md` records why
that is not acceptable here.

**This is not physically verified.** It is emulation-verified, under one
emulator, in instrumented mode. Whether 7 moving pixels at the extreme edge of
the picture read as "an NES game" or as "a bug" is a playtest judgement and not
an engineering one.

---

## 5. The two shadows

| Buffer | Bytes | Holds |
|---|--:|---|
| `attr_shadow` | 128 | what the attributes **should** be — 64 per physical nametable |
| `attr_mirror` | 128 | what VRAM **is known to hold** |

`$2007` is never read. Assignment 007 §11 requires no unsafe PPU
read-modify-write, and `CLAUDE.md` invariant 13 forbids reading `$2007` with the
DMC enabled at all; the shadow is the read source instead.

**Why two and not one.** An update computes the new byte *into* the shadow and
then asks whether it needs sending. By then the shadow has already changed, so
comparing against it always answers "unchanged" and every write is suppressed.
That happened: the symptom was a streamer reporting hundreds of redundant
attribute writes while the display went stale. Comparing against `attr_mirror`
asks the right question.

The measured split while exploring is **388 queued against 460 skipped** — more
than half of all attribute traffic genuinely avoided, which is only meaningful
because the comparison is against VRAM's contents rather than the engine's
intentions.

`attr_mirror` also means a *dropped* write would be permanent rather than
self-healing, since the mirror records the attempt. That is why the budget gate
counts refusals in `str_overflow` and why a non-zero count is a defect rather
than a slow frame.

### `attr_stage` is 16 bytes, not 8

A streamed column spans 30 tile rows: **8 attribute bytes but 16 quadrant
rows**, because each byte holds two vertically-stacked quadrants. An 8-byte
staging buffer stepped by 4 touches only one vertical half of each byte and
leaves the other holding the previous world column's palette. The staging
buffer is indexed by **field**, not by byte.

---

## 6. Cost

| | |
|---|---|
| Column: **up to 9** attribute bytes, 8 apart in the attribute table | **one command each**, 5 queue bytes = **45** |
| Row: 8 attribute bytes, contiguous | **one command**, 12 queue bytes |
| RAM | 272 bytes — `attr_shadow` 128, `attr_mirror` 128, `attr_stage` 16 |
| Zero page | 8 bytes of working state, plus `str_attr_phase` |

The asymmetry is the whole cost story: a column's attribute bytes cost **more
in headers than in payload**. It is also why a column is the expensive crossing
and a row is not — `PRODUCTION_FRAME_TIMING.md` §4.3.

Attribute bytes are written **whole**, never as a partial `$2007` sequence, and
a partial update is a masked insert into a byte the engine already has in RAM —
the same operation M1-B's renderer already performed on `attr_buf` and already
proved idempotent.

---

## 7. Defects found by measuring this, for the record

All self-inflicted, all found by running the thing rather than reading it, and
each would have produced a false conclusion.

**In the engine:**

* `attr_shift` computed the quadrant's column bit with `lsr a`, giving 0 or 1
  where 0 or 2 was needed — a shift of 5 instead of 6, so the two horizontal
  quadrants overlapped.
* `str_vcol` was never set on the column path (only `cnt1` was), so every
  attribute write targeted the wrong column. Skip-if-unchanged then correctly
  reported them all as redundant, which made the bug look like an optimisation
  working.
* `stream_row_attrs` shared a borrow with a preceding subtraction instead of its
  own `sec`.

**In the experiment:**

* The model-validation baseline failed at 88 px for a reason that was neither
  the model nor the seam: the ROM's vblank timing band applies PPUMASK colour
  emphasis for the NMI's duration, and the NMI outlasts the start of rendering,
  so emphasis clears *part way along a scanline*. The colour mapping is now
  built per scanline and the band is switched off.
* Leftward sweeps first reported artifacts 152–247 px wide, because
  `streamColumn` only implemented rightward streaming — the fixture was never
  updated travelling left. Believed, that would have reported the architecture
  as catastrophically broken in one direction.
* The worst-case masked measurement was initially taken *after* `setMask(false)`
  and so was not a masked measurement at all. Corrected on Assignment 007-B's
  review addendum, item 5: masked 4 px at x 8–11, unmasked 12 px at x 0–11.

And one that is the phenomenon itself: the fixture-building loop wrote each
quadrant twice, once per column of its pair, both writes targeting the same two
bits — so the second won and the first column's palette was lost. **The
architecture's own defect appeared first in the code written to test it.**
