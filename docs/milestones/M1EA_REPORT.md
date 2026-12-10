# M1-E-A — eastern camera-boundary correction: report

Assignment 014-A, under the correction approval at `9318656`. The
investigation is `M1EA_INVESTIGATION.md`.

| | |
|---|---|
| **corrected production ROM** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| determinism | **byte-identical** across a complete second build |
| Candidate B | **unchanged** — 4 frames, period 16, same artwork, same CHR sequence |
| new persistent RAM | **0 bytes** |
| boundary conditions verified | **18**, all with 0 attribute and 0 tile mismatches |

---

## 1. The correction

One guard in `stream_column`, at the point where it has computed the world
column a crossing would stream and before anything is staged or queued.

```
    moving right: world column = c0 + 32
      metatile column = that >> 1
      if metatile column >= map_width:
          str_col  <- cam_tcol      ; acknowledge the crossing
          str_staged <- 0           ; nothing staged, nothing republishable
          return                    ; queue nothing, stream nothing
```

**Why the invariant needed it.** `stream_column`'s own header says the
nametable holds world columns `[c0+1, c0+32]`. **The camera stops before the
map does**: at `cam_x == cam_max_x` the rightmost real column is `c0+31`, so
the crossing that happens *as the camera clamps* asks for a column one past
the end.

### Each requirement in §2, and what satisfies it

| §2 | how |
|---|---|
| minimum bounds guard on the eastern column | one 16-bit range test against `map_width`, on the crossing path only |
| preserve valid in-map streaming | the guard's condition is `metatile column >= map_width`; for `c0 = 31` the streamed column is 63, the last valid one. **It fires at one camera position and nowhere else** |
| **the skipped crossing must be acknowledged by the cursor** | `str_col` is recomputed from `cam_x`, exactly as the accepted path does |
| **do not leave `str_col` behind `cam_tcol`** | it is set *to* `cam_tcol`'s value, so `stream_update` sees no crossing next frame |
| **prevent `attr_track_owner` publishing obsolete staged attributes** | `str_staged` is cleared. That is the flag `attr_track_owner` already gates on — "nothing to re-own until a column stream has actually staged palettes" — so this reuses the existing contract rather than adding one |
| preserve queue and mirror consistency | nothing is offered to the queue and the mirror is not touched |
| **preserve vertical streaming while clamped** | measured: **29 vertical row streams while horizontally clamped**, 15,638–17,146 cycles |
| **distinguish a skipped crossing from a refused VRAM operation** | a refusal is a resource failure; this is a deliberate no-op. No queue byte is offered, so `str_failed` stays as `stream_update` cleared it and `str_cols` is **not** advanced — a skipped crossing is not a streamed column. Its observable signature is `str_staged == 0` with the camera at its limit, which needs no counter |
| **no repeated per-frame boundary retry** | measured: **exactly one** skipped crossing in 760 instrumented frames of walking into, along and away from the clamp |
| no additional persistent RAM | **none.** 547 bytes free, 35-byte margin, unchanged |

**Existing state and control paths only**: `str_col`, `str_staged`,
`map_width` and `cam_x` all already existed, and `attr_track_owner`'s gate was
already there for this purpose.

---

## 2. The causal chain, completed — §3

The architect's independent inspection of `column_metatile` is confirmed.
`src/world/stream.s:636`:

```
blank:
        lda #0
        sta str_mtidx
        sta str_mtpal
        sta str_partpal
        rts
```

**The blank path clears `str_partpal` — the PARTNER's palette — as well as its
own fields.** So an out-of-range lookup for the aliased column destroys the
cached palette of a column that is perfectly valid and on screen. That is why
`attr_stage_part` measured as all zeros at the clamp even though world metatile
column 17 is palette 1 everywhere the viewport showed it.

The full chain:

1. the camera clamps at `cam_x = cam_max_x`, so `c0` reaches 32;
2. `stream_column` computes the streamed world column as `c0 + 32 = 64`;
3. the map is 64 world tiles wide, so column 64 does not exist;
4. `column_metatile` takes its blank path and clears `str_mtidx`, `str_mtpal`
   **and `str_partpal`**;
5. both `attr_stage` and `attr_stage_part` are staged as palette 0;
6. the streamed column's physical index is `64 mod 32 = 0`, hidden by the
   8-pixel mask — **but it shares an attribute quadrant with physical column
   1, which the player can see**;
7. `attr_set_owner` correctly gives the quadrant to the partner at `s = 0`,
   and `stream_attr_quadrants` writes palette 0 from the destroyed staging;
8. the camera never moves again, so nothing repairs it.

**The lookup and the attribute system were not redesigned**, per §3: the guard
prevents the invalid operation reaching step 4 at all.

---

## 3. Boundary coverage — §4

Every condition §4 names, each evaluated with the displayed-region attribute
oracle **and** the tile oracle, both against the compiled map read out of PRG:

| condition | camera | attr | tiles |
|---|---|--:|--:|
| arrival on the overworld | (8,15)→ | 0 | 0 |
| **arrival at the eastern clamp** | (256,128) | **0** | **0** |
| continued eastward after clamping | (256,128) | 0 | 0 |
| stationary at the clamp, 120 frames | (256,128) | 0 | 0 |
| **vertical travel (up) while clamped** | (256,0) | **0** | **0** |
| vertical travel (down) while clamped | (256,240) | 0 | 0 |
| leaving the clamp westward | (168,240) | 0 | 0 |
| **repeated eastward re-entry** | (256,240) | **0** | **0** |
| direction reversals at the boundary | (256,240) | 0 | 0 |
| western boundary | (0,…) | 0 | 0 |
| northern boundary | (…,0) | 0 | 0 |
| southern boundary | (…,240) | 0 | 0 |
| **scene init already clamped** — village, interior, storeroom, palette_demo | (0,0) | **0** | **0** |
| **non-scrolling maps, every edge pushed** | (0,0) | **0** | **0** |
| **expanse at its eastern clamp** | (768,112) | **0** | **0** |
| expanse southern / northern / western | — | 0 | 0 |

### `stream_row` — inspected, and no vertical correction made

§4 asks for the analogous southern hazard to be inspected and forbids a
speculative correction for symmetry.

**The structural hazard is present.** `stream_row` streams world row `r0 + 30`
moving down, and at the southern clamp `r0 + 30` is one row past the map in
exactly the way `c0 + 32` is one column past.

**It has no visible consequence, and the reason is the ring geometry.** The
horizontal ring is **32 columns against a 32-column viewport**, so the
out-of-map column lands *on screen* in the masked strip and shares an
attribute quadrant with a visible column. The vertical ring is **60 rows
against a 30-row viewport**, so the out-of-map row lands 30 rows *off screen*
— and its attribute byte is in the other physical nametable page from every
visible row, so it is not even shared.

**Measured, not assumed: 0 attribute and 0 tile mismatches at the southern
clamp on both the overworld and the expanse.** No evidence of a defect, so
**no vertical change was made**, per §4.

### A probe defect of mine, before anything is read into the numbers

The first coverage run reported **324 and 930 mismatches** on the village and
the storeroom. **That was my probe.** Pushing each edge for 200 frames walked
the player through a transition trigger — village → overworld, storeroom →
village — and I then compared the *new* map's VRAM against the *old* map's
compiled palettes. Re-run with a per-direction fresh session and a map-id
guard: **0 and 0**, with the two directions that legitimately exit the map
reported as not applicable rather than silently skipped.

---

## 4. Rendering acceptance — §5

At the aligned eastern clamp:

| | |
|---|---|
| incorrect visible tile indices | **0** |
| incorrect visible palette regions outside the mask | **0** |
| animated water | correct, and verified to still cycle 3 distinct patterns |
| attribute mirror | consistent; no refused attribute write |
| persistent corruption | **none** |
| additional forced blank | **none** |
| background mask | unchanged at 8 px |
| map geometry | unchanged |

**The unclamped seam profile is unchanged.** `EmulatedWorldAttributePalettes`
and `EmulatedWorldNametableTiles` — the existing unclamped oracles, including
their reversal coverage — pass unmodified, and the guard cannot affect them
because it fires only when the streamed column is off the map.

### Before and after, from actual video

`evidence/m1ea-clamp/`, authentic Mesen, 6× magnification of screen x 0–39:

| | x 0–7 | **x 8–15** | x 16–31 |
|---|---|---|---|
| `zoom-before-6x.png` (approach) | black (mask) | correct blue | correct blue |
| **`zoom-clamped-6x.png` (defect)** | black | **bright green with orange flecks** | correct blue |
| **`zoom-corrected-6x.png` (fixed)** | black | **correct blue water** | correct blue |

The green frame shows the water speck *pattern* intact in grass *colours* —
the visual form of "0 wrong tiles, 26 wrong palette regions".

---

## 5. Regression verification — §6

### The regression test

`EmulatedClampedCameraPalettes`, **7 tests**, on the **production overworld**
because §6 requires a map where the water palette differs from the erroneous
blank palette.

| | |
|---|---|
| route reaches the real maximum | asserted — `cam_shown_x == cam_max_x` before any result is evaluated |
| expected palettes | from `compiled_map_palettes`, read out of **PRG** — independent of `attr_stage`, `attr_stage_part` and all streamer state |
| vacuity guard | a test asserting the clamped left-edge column is **not** palette 0 |
| vertical travel at the clamp | covered |
| westward recovery and re-entry | covered |
| reversals at the boundary | covered |
| tiles at the clamp | covered |

**Why it cannot live on map 4.** At the expanse's own eastern clamp the defect
is present and **invisible**, because the leftmost visible column there is
palette 0 — the same value the broken path writes. Measured **0** mismatches
on the broken build. A test placed there would pass vacuously, which is a
large part of why this survived four milestones.

### Mesen rendered-output verification

`qualify_world_clamp.lua`, authentic, **21 checks, 0 failed**. It reads no
attribute byte and no mapper shadow — only pixels.

**Animation phase is controlled by construction, not by pinning it.** Candidate
B changes the water pattern every sixteen frames, so two screenshots of the
same correct scene usually differ. The harness compares **three vertical strips
of one frame**: x 8–15 (the corrupted edge, palette 1), x 16–31 (the shoreline,
also palette 1) and x 32–47 (grass, palette 0). The animation permutes *which
pixels* carry a colour and never introduces a colour outside the palette, so
the **set** of colours in a strip is phase-independent. The checks are then:
every colour in the left strip appears in the shoreline strip, and none belongs
only to the grass strip — plus an assertion that the grass strip *does* have a
colour the water strip lacks, so the comparison can discriminate.

Repeated at the clamp, after 90 stationary frames, after westward recovery and
re-entry, and at the north-east corner.

### Negative control

`tools/break_clamp_guard.py` removes the guard.

| must fail | result |
|---|---|
| `EmulatedClampedCameraPalettes` | **5 of 7 fail** — 26 wrong regions at screen x 8, palette 0 where the river wants 1 |
| `qualify_world_clamp.lua` | **7 checks fail**, including `$388700` — a green — present in the left-edge strip |

| must still pass — the discriminating half | result |
|---|---|
| `EmulatedWorldAttributePalettes` + `EmulatedWorldNametableTiles`, unclamped | **7 tests, OK** |
| the clamped **tile** test | passes — the defect is palette-only |
| the vacuity guard | passes — it is a property of the map, not the code |

**A control that failed everywhere would prove less.** The whole defect is
that one camera position was never examined; the control has to show the guard
is scoped to that position and changes nothing else.

---

## 6. Resource qualification — §7

**Nothing here is the projected 15–25 cycles.** Every figure is measured,
instruction by instruction, bucketed by what the frame actually did.
`stream_update` entry to return, the caller's `jsr` excluded.

| bucket | n | min | max | mean |
|---|--:|--:|--:|--:|
| **ordinary non-crossing frame** | 701 | **273** | 7,806 | **415.4** |
| **in-map horizontal crossing** | 28 | 15,197 | 15,687 | **15,441.9** |
| **SKIPPED boundary crossing** | **1** | **284** | 284 | **284.0** |
| **vertical row stream, clamped** | **29** | 15,638 | 17,146 | **16,332.0** |
| vertical row stream, unclamped | 1 | 16,307 | 16,307 | 16,307.0 |

**The two numbers that matter:**

* **A skipped crossing costs 284 cycles against an in-map crossing's 15,442** —
  it is about 54× cheaper, because it stages nothing and queues nothing. The
  correction *saves* work at the clamp.
* **It happened exactly once** across 760 instrumented frames of walking into
  the clamp, continuing east along it, and travelling north and south while
  clamped. That is the measured evidence for §2's "do not introduce a repeated
  per-frame boundary retry".

**Vertical streaming while clamped is preserved**: 29 row streams at normal
cost, which is what §2 required and what the old code would also have done —
the guard parks the horizontal cursor without touching the vertical one.

### Complete-frame accounting and the contracts

| | measured | contract | status |
|---|--:|--:|---|
| worst idle, clamp-focused walk (1,520 frames) | **5,613** | 4,500 | **+1,113** |
| **worst idle, binding production workload** | **4,742** | 4,500 | **+242** |
| dispatch + camera + streaming | 6,747 | 4,500 | +2,247 |
| worst idle, water workload (2,025 frames) | 5,728 | 4,500 | +1,228 |
| water + ROW streaming | 6,862 | 4,500 | +2,362 |
| **peak VRAM queue occupancy** | **48 bytes** | 84 | held |
| **internal RAM free** | **547** | ≥512 protected | **35-byte margin** |
| ZEROPAGE / BSS | 166 / 567 | — | unchanged |
| overruns | **0** | 0 | held |
| missed deadlines | **0** | 0 | held |
| refused required VRAM operations | **0** | 0 | held |

| reservation | status |
|---|---|
| production, 4,500 | **held, +242 measured** |
| eight-active / three-rendered synthetic, 3,750 | **unaffected** — no entity or benchmark path changed |
| two-NPC synthetic, 4,500 | **unaffected** |
| 512-byte protected internal RAM | **held** |
| 84-byte VRAM queue | **held, peak 48** |

**The binding production figure moved from 4,748 to 4,742** — six cycles,
which is at the level of which frame the sampler happened to catch rather than
a measurable cost, and the guard is not on that frame's path at all. No
contract is breached, so nothing stopped and no optimization was initiated.

**Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies.

---

## 7. Candidate B preserved — §8

| | |
|---|---|
| animation frames | **4** |
| game frames between changes | **16** |
| water artwork | unchanged |
| shoreline appearance | unchanged |
| CHR bank sequence | **0, 8, 10, 12** |
| animation runtime | unchanged — `water_tick`, `water_init`, one R0 write |

Verified: the Mesen water qualification still reports **22 checks, 0 failed**,
including the three distinct patterns and the identical unrelated-background
and sprite digests across all four banks.

**The only production change in this assignment is the boundary guard.**
Historical ROMs and the artistic comparison artifacts in
`evidence/m1e-candidates/` are untouched; the four candidate hashes are
unchanged on disk and remain the artifacts the owner evaluated.

---

## 8. Owner retest instructions

**ROM: `build/jrpg-engine-demo.nes`**, SHA-256
`2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`. NTSC,
MMC3, controller 1. This is Candidate B with the boundary fixed — the water
looks exactly as you approved.

**Walk the route you found it on.**

1. From the village, go **south** out of the bottom of the map.
2. Follow the path **east**, over the river crossing.
3. **Keep going east.** About six or seven paces past the bridge the screen
   stops scrolling and you keep walking.
4. **Look at the left edge of the screen.** There is a narrow vertical strip of
   river there. **It should be blue, and stay blue**, while you keep walking
   east, while you stand still, and while you walk up and down.
5. Walk **back west** until the screen scrolls again, then **east into the
   boundary a second time**. It should still be blue.
6. For completeness, go **north-east into the corner** and look at the same
   strip.

**What you should NOT see:** the 8-pixel-wide green strip, at the very left
edge just inside the black border. If it appears at any point, that is the
defect and it is not fixed.

**Everything else should be exactly as before** — the water animation, its
pace, the shoreline, the NPCs, transitions and interaction are all untouched.

---

## 9. Limitations

1. **The full regression gate has not been run** for this correction. §9
   permits it to follow the final M1-E qualification rather than duplicating a
   full-gate execution; targeted host, emulated and authentic Mesen
   verification are complete.
2. **Sampled, not exhaustive** — §6.
3. **`stream_row`'s structural hazard is unaddressed by choice.** No defect is
   reachable through it today, measured; §4 forbids a speculative correction.
   If a future map's geometry or a change to the vertical ring made the
   out-of-map row visible, the same guard would be needed there.
4. **Nothing is physically verified.**
