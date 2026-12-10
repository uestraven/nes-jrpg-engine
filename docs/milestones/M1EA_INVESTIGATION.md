# M1-E-A — eastern camera-boundary palette defect: investigation

Assignment 014-A. Baseline `49b3edc`. **No correction implemented.**

---

## 0. Summary

**Reproduced, root-caused, and it is not animated water.**

| | |
|---|---|
| what the player sees | the leftmost **visible** background column, **8 px wide at screen x 8–15**, shows water tiles in the **grass palette** |
| extent | **208 px of 240** vertically; persists **indefinitely** while the camera is clamped |
| tiles or palette | **palette only.** The tile oracle reports **0** wrong displayed tiles |
| present on | **all five builds, identically — including the accepted M1-D.5 ROM `e21ebecf…`** |
| caused by M1-E | **no.** Independent of animation, cadence and phase |
| **made reachable by** | **M1-D.5's river crossing.** Before it, the eastern clamp could not be reached at all |
| against the M1-C seam contract | the contract predicts **0 px** of error at this phase. Observed: **8 px, permanent** |

**Root cause: at the eastern clamp, `stream_column` stages world column
`c0 + 32`, which is one column past the end of the map, and the attribute
quadrant it then wins is shared with a column the player can see.** The same
defect was found and fixed once before — in `stream_prepare_scene` — and the
comment there describes it in the same words, including "8 pixels wide at
screen x 8-15, full height". **The scrolling path never got the same guard.**

The Executive's observation was exact, including the distance: the clamp is
reached at metatile x 23, **six metatiles past the far end of the bridge**.

---

## 1. Reproduction

§3's route, ordinary controller input, no diagnostic selector:

1. boot into the village at (8,7);
2. south down column 8 to the exit trigger at (8,13);
3. arrive on the overworld at (8,15);
4. hold RIGHT along the path row, over the river crossing at columns 14–17;
5. continue east; the camera clamps at `cam_x = 256` with the player at
   metatile x **23**;
6. the leftmost visible column — the river — renders green.

| | |
|---|--:|
| `cam_max_x` | **256** (32 metatiles × 16 − 256) |
| camera at the clamp | `cam_shown_x = 256`, `cam_shown_y = 128` |
| player when it clamps | metatile **(23,15)** |
| player when movement stops | metatile (31,15), the map edge |

**At `cam_x = 256` the viewport shows world tile columns 32–63.** Screen x 0–7
is physical column 0 (world tile 32) and is hidden by the permanent 8-pixel
background mask; **screen x 8–15 is physical column 1 (world tile 33)**, and
both are world metatile column **16** — the river, palette 1.

### Artifact classification — §6

| | |
|---|---|
| **maximum visible width** | **8 px**, screen x **8–15** |
| **vertical extent** | **208 px of 240** — runs y **0–95** and y **128–239** |
| the correct 32 px | y 96–127, the path band (world metatile rows 14–15), which is palette 0 anyway |
| **duration** | **indefinite.** Still wrong after the player walks on to the map edge and stops |
| **persists after movement stops** | **yes** |
| **disappears on reversing** | only once the camera actually **unclamps** — measured: still 26 wrong regions after 40 frames west (`cam_x` still 256), **0** after 120 frames (`cam_x` 198). **It returns the moment the camera re-clamps** |
| **tiles or palette** | **palette.** `EmulatedWorldNametableTiles.check` reports **0** wrong displayed tiles; the screenshot shows the water speck pattern intact in grass colours |
| **outside the 8-pixel mask?** | **YES — all 8 px of it.** The mask covers x 0–7; the entire artifact is at x 8–15 |

### Against the approved M1-C seam contract

The contract accepts a transient attribute error at the ring seam of at most
**4 px**, and `attr_set_owner`'s own derivation states the error as
`min(s, 8-s) = 0 1 2 3 4 3 2 1` across the fine-scroll step.

**At the clamp `s = cam_x & 7 = 0`, where that formula gives ZERO.** The
observed error is **8 px and permanent**. It is outside the contract on both
axes, and §6 is right that proximity to the screen edge does not make it
acceptable: it is *outside* the mask the contract pays for.

---

## 2. Baseline comparison — §4

Same route, same held input, synchronized positions, five builds:

| build | ROM | bad regions at the clamp | screen x | got → want |
|---|---|--:|--:|---|
| **accepted M1-D.5** | `e21ebecf…` | **26** | 8 | 0 → 1 |
| M1-E static | `3e075357…` | **26** | 8 | 0 → 1 |
| Candidate A | `8c46e8b5…` | **26** | 8 | 0 → 1 |
| **Candidate B** | `7c454eb2…` | **26** | 8 | 0 → 1 |
| Candidate C | `04040aae…` | **26** | 8 | 0 → 1 |

Identical on every one, down to the state of the streamer:
`str_vcol = 0`, `str_ownnow = 255`, `str_usepart = 255`, `str_staged = 255`.

| §4's question | answer |
|---|---|
| predates M1-E | **yes** — identical on `e21ebecf…` |
| only in animated builds | **no** |
| depends on animation phase | **no** — the artifact is a palette index, and the animation changes patterns within palette 1 |
| **depends on horizontal camera clamping** | **yes.** It appears exactly when `cam_shown_x` reaches `cam_max_x` and clears when it leaves |
| depends on vertical streaming | **no**, but the vertical camera position changes how much of it is visible — 26 wrong regions at `cam_y = 128`, **12** at `cam_y = 0`, because that band contains fewer water rows |
| depends on previous direction of travel | **no.** It recurs on every re-clamp regardless of approach |

**The historical accepted ROM was not modified.** It was rebuilt from
`8bab1d8` in its own worktree and verified as `e21ebecf…` before the route was
walked.

### It is older than M1-E and newer than M1-D.4 *in reachability*

The eastern clamp needs `cam_x = 256`, which needs the player at metatile
x ≥ 23. **Before M1-D.5's river crossing the eastern half of the overworld was
unreachable** — the two components were 338 west and 343 east — and the
furthest east any row allowed was metatile 13, giving `cam_x ≈ 96`. So the
defect is in M1-C-era streaming code but **M1-D.5's eight-metatile crossing is
what made it reachable.** Stated as geometry from `M1D5_INVESTIGATION.md` §2
rather than measured on the M1-D.4 ROM.

---

## 3. Expected versus actual — §5

### The independent expected-viewport calculation

`EmulatedWorldAttributePalettes.check_displayed`'s logic, run against the
**overworld** rather than its usual map. It maps each displayed metatile
through the ring to the attribute byte and quadrant that actually serves it,
and compares against the compiled map read out of PRG.

**That oracle has never examined a clamped camera.** Its own docstring says
`MAP = 4  # the 64x60 streaming fixture, where nothing is clamped`. That is
the coverage gap this defect lived in.

### The offending attribute byte, tracked across the whole walk

`$23E0` — the byte serving physical columns 0–3, world tile rows 16–19:

| frame | `cam_shown_x` | `str_vcol` | `str_ownnow` | byte | quadrants |
|--:|--:|--:|--:|---|---|
| 0 | 8 | 0 | 0 | `$11` | 1, 0, 1, 0 |
| 22 | 21 | 2 | 0 | `$55` | **1, 1, 1, 1** — correct |
| **242** | **256** | **0** | **255** | **`$44`** | **0, 1, 0, 1** — the left half goes wrong |

**The wrong value is WRITTEN at the clamp frame.** It is not a stale byte that
was never updated: the byte held the correct `$55` for 220 frames and the
clamp frame actively overwrote the left half with palette 0.

### The staged arrays at the clamp

| | |
|---|---|
| `cam_tcol` | **32** (`c0`) |
| `str_col` | 32 |
| `str_vcol` | **0** |
| `str_stagedali` | 255 |
| `str_usepart` | **255** — the partner owns the quadrant |
| `attr_stage` | **all 16 entries 0** |
| `attr_stage_part` | **all 16 entries 0** |
| world metatile column 16, rows 0–13 | **all palette 1** |
| world metatile column 17, rows 0–13 | **all palette 1** |

**Both staged arrays hold palette 0, and both members of the contested
quadrant want palette 1.** The ownership *decision* is correct — at `s = 0`
the aliased column's visible width is 0 and the partner's is 8, so the partner
should own it. **The data the decision selects from is wrong.**

### Why

`stream_column`'s own header states the invariant:

> The window of world columns the nametable holds is `[c0+1, c0+32]` … moving
> RIGHT: the new member is `c0+32`, at vcol `(c0+32) mod 32 = c0 mod 32`

At the clamp `c0 = 32`, so the streamed world column is **64** — and the map
is 32 metatiles = **64 world tiles** wide, columns 0–63. **Column 64 does not
exist.** Its physical column is `64 mod 32 = 0`, which is exactly the
`str_vcol = 0` observed, and an off-map column yields palette 0.

**The invariant `[c0+1, c0+32]` is false at a clamped camera**, because the
camera stops before the map does: at `cam_x = cam_max_x` the rightmost real
column is `c0 + 31`, not `c0 + 32`.

### This is a known defect class with a one-sided fix

`src/world/stream.s:896`, inside **`stream_prepare_scene`**:

> **THE ALIASED MEMBER MUST NOT WIN THIS QUADRANT.** Offset 31 is world column
> c0+32: the column ARRIVING at the right edge, which the ring puts in the
> same physical column as c0 and which the 8-pixel mask hides. It shares this
> attribute quadrant with the VISIBLE column c0+1 … On a one-screen map that
> column is off the map entirely, so the quadrant took the blank palette 0 and
> the leftmost VISIBLE metatile column rendered in the wrong palette — **8
> pixels wide at screen x 8-15, full height**, with the camera STATIONARY.

**Same width, same screen coordinates, same permanence, same cause.** The
guard was added to the scene-preparation path, where a one-screen map hits it
at load. **The scrolling path reaches the identical state at a clamp and has
no equivalent guard.**

### Why nothing caught it

| | |
|---|---|
| the attribute oracle | runs on map 4 "where nothing is clamped" |
| `qualify_world.lua` | checks maps whose camera *cannot* move — which is what caught the scene-preparation version |
| the 36,230-frame stability runs | run on map 4 |
| **map 4 at its own eastern clamp** | **the defect is present and INVISIBLE.** Measured: **0** wrong regions, because metatile column 48 is palette **0** in the rows on screen there — the same value as the stale one. Rows 28–29 of that column are palette 3, so a different `cam_y` would expose it |

**That last row matters for the regression test**: a test placed on map 4 at
the clamp would pass vacuously.

---

## 4. Authentic screenshots

`tools/container/harness/experiment_clamp_attr.lua`, authentic mode, in
`build/evidence-clamp/authentic/`. It asserts almost nothing by design — it
exists to produce evidence a human looks at.

| | |
|---|---|
| `clamp-before-233` … `clamp-before-255` | the approach, one per camera pixel |
| **`clamp-at-256`** | the frame the camera clamps |
| **`clamp-stationary`** | 30 frames after input stops |
| `clamp-after-reversal` | `cam_shown_x = 56`, unclamped |
| `clamp-returned` | `cam_shown_x = 256` again |

Magnified 6× over x 0–39 (`tools/magnify_png.py`):

* **`clamp-before-240`** — x 0–7 black (mask), **x 8–39 correct blue water**.
* **`clamp-stationary`** — x 0–7 black, **x 8–15 bright green with orange
  flecks**, x 16–31 correct blue, x 32–39 the far bank. The orange flecks are
  the water tiles' pale-highlight pixels rendered through the grass palette:
  **the pattern is right and the colours are wrong**, which is the visual
  confirmation of the tile oracle's 0 mismatches.

---

## 5. Proposed minimum correction

**Refuse the horizontal crossing when the world column it would stream lies
outside the map.** In `stream_column`, after the direction test:

```
    moving right: world column = c0 + 32
      if that column >= map tile width -> return without streaming
```

**Why this is sufficient, from the measurement rather than from reasoning:**
the byte held the correct `$55` from frame 22 until frame 242, and the clamp
frame's crossing is the only thing that changed it. Not performing that
crossing leaves the correct value in place.

**Why it is safe for tiles as well as attributes:** the physical column the
refused crossing would have written is the aliased column, which at `s = 0` is
**entirely inside the 8-pixel mask** — the tile oracle already exempts it at
`s = 0` for exactly that reason, and the tile oracle currently reports zero
errors at the clamp.

**When does the guard fire?** Only at the clamp. For `c0 = 31` the streamed
column is 63, the last valid one; `c0` cannot exceed `cam_max_x >> 3 = 32`.
So on the overworld it fires at one camera position and nowhere else.

### What I have NOT established, and would verify before implementing

1. **Westward behaviour after a clamp.** Moving west streams `c0 + 1`, which
   is always in range, so the refused column should be restored the first time
   the camera moves back — but I have not proved the restoration covers the
   aliased column's right-edge sliver once `s > 0`.
2. **Whether `attr_track_owner` also needs the guard.** It is gated on
   ownership *changing*, and at a stationary clamped camera it never fires
   again — so if the quadrant were ever left wrong by some other path, nothing
   would repair it. Refusing the crossing avoids creating that state rather
   than curing it.
3. **The southern and northern clamps.** `stream_row` has the analogous
   `[r0+1, r0+30]` window. I measured **0** wrong regions at the southern
   clamp on both maps, so no artifact is reachable there today — but the
   structural hazard is the same shape and I have not read `stream_row` for
   it. **It should be checked as part of the correction, not assumed absent.**

### An alternative I considered and do not prefer

Clamp the staged world column to the last in-map column rather than refusing
the crossing. It writes a correct quadrant instead of preserving one, but it
costs a clamp in both the tile and attribute paths and stages a column the
viewport does not contain. Refusing is smaller and the evidence says it
suffices.

### Estimated resource implications

| | |
|---|---|
| RAM | **0** — the map's tile width is already in the loaded header |
| VRAM queue | **0**, and at the clamp it **saves** a column's worth of queue bytes by not streaming |
| CPU | one 16-bit comparison per horizontal crossing frame — roughly 15–25 cycles, on crossing frames only, and it **removes** a column stream at the clamp |
| CHR, PRG | a few bytes of code |
| **estimates, not measurements** | per §7 of assignment 014; the correction is not implemented and nothing is measured here |

---

## 6. Proposed regression test and discriminating negative control

### Regression test

**Extend the attribute oracle to a clamped camera**, which is the gap:

* a new emulated test that reaches the overworld **through ordinary play**,
  walks east over the river crossing until `cam_shown_x == cam_max_x`,
  asserts the oracle reports **0** wrong displayed regions, then walks west to
  unclamp and east to re-clamp and asserts 0 at each stage;
* it must assert **`cam_shown_x == cam_max_x`** before checking, so a route
  that stopped short fails rather than passing vacuously;
* it must assert the clamped left-edge column **has a palette that differs
  from the stale one** — on the overworld that is palette 1 against 0. On map
  4 it does not, which is why that map cannot host this test;
* a **Mesen** counterpart that reads the rendered left-edge pixels, because
  only video can show that the *displayed* colours are right.

### Discriminating negative control

`tools/break_clamp_guard.py` — remove the bounds check and let the crossing
stream `c0 + 32` again.

| must fail | must still pass |
|---|---|
| the new clamped-camera attribute test, with **26** wrong regions at screen x 8 | every unclamped attribute test — the guard fires at one camera position only |
| the Mesen rendered left-edge check | the tile oracles, which report 0 either way |
| | the map-4 oracle and the stability runs, which never clamp |

**The "must still pass" column is the discriminating half.** A control that
broke the unclamped cases too would not show that the guard is scoped to the
clamp — and since the whole defect is that one camera position was never
examined, a control that fails everywhere would hide exactly the thing worth
demonstrating.

---

## 7. Scope

Nothing in §7's prohibition list was touched. **No correction was
implemented.** Candidate B's artwork and cadence are unchanged; the map
geometry, NPC placements, the background mask, mirroring and the mapper are
untouched; no forced blank was added and nothing was concealed with sprites.

All five ROMs and the historical accepted artifacts are preserved; the M1-D.5
ROM was rebuilt in a throwaway worktree and never modified.

**Candidate B's final technical acceptance remains withheld, correctly — but
this defect is not a reason to withhold it**, since it is present identically
in the accepted M1-D.5 ROM and in the static baseline.
