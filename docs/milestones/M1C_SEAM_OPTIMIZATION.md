# 007-D / 007-E — the four-pixel seam optimization

**Authority:** Engineering Assignment 007-D.
**Status:** **TARGET NOT MET.** Eastward travel reaches 4 px; westward travel
remains at 7 px. Reported under §13 rather than accepted.
**Accepted baseline:** untouched and verified reproducible — §5.
**Date:** 2026-12-07

---

## 1. The outcome in one table

Measured on the production ROM, authentic mode, `qualify_seam_pixels.lua`,
25 checks:

| Condition | Worst run | Edge | §5 target |
|---|--:|---|--:|
| travelling **east** | **4 px** | left, x 8–11 | 4 ✅ |
| stopped after east | **4 px** | left | 4 ✅ |
| vertical at a phase left by east travel | **4 px** | left | 4 ✅ |
| adversarial region — east, west, vertical, stationary | **0 px** | — | ✅ |
| clamped east | **0 px** | — | ✅ |
| collision stop | **0 px** | — | ✅ |
| stationary at spawn | **0 px** | — | ✅ |
| east, far field | **0 px** | — | ✅ |
| **travelling west** | **7 px** | right, x 249–255 | 4 ❌ |
| **stopped after west** | **7 px** | right | 4 ❌ |
| reversal | 5 px | right | 4 ❌ |

Per-phase worst across all conditions, against §5's target:

| phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| **target** | 0 | 1 | 2 | 3 | 4 | 3 | 2 | 1 | 0 |
| **measured** | **0** | **1** | **2** | **3** | **4** | 5 | 6 | 7 | **0** |

Phases 0–4 and 8–15 meet the target exactly. Phases 5–7 do not, and they are
reached only by westward travel. Integrated width **28** pixel-frames against a
target of 16 — unchanged from the accepted baseline.

**Phase 0 went from 8 px to 0** along the way, which is worth noting because an
intermediate revision of this work made it worse before the direction handling
was corrected.

---

## 2. What was implemented

The ownership rule §4 asked for, derived from visible pixel widths rather than
inherited terminology.

With fine scroll `s` and coarse column `C`:

* physical column `C` appears **twice** — at screen x 0..7-s, entirely inside
  the 8-pixel mask, and again at x 256-s..255. Its **visible** width is `s`,
  at the right edge;
* its partner `C+1` appears once at x 8-s..15-s, of which the mask hides x < 8.
  Its **visible** width is `8-s`, at the left edge;
* they share an attribute field only when `C` is **even**. At odd `C` the two
  members hold adjacent world columns — the halves of one metatile — so they
  share a palette and there is no conflict. Measured: phases 8–15 are 0 at
  every condition.

Favour the wider, so the error is `min(s, 8-s)`: 0 1 2 3 4 3 2 1.
`ATTR_OWN_PARTNER_MAX = 4` in `world.inc` fixes the tie at s = 4 in favour of
the partner, deterministically, as §4 requires.

**Direction does not enter the ownership rule.** Measured, the aliased physical
column holds world column `C+32` travelling both east and west, so the rule is
direction-free — which is what §4 asked to be established rather than assumed.

Implementation:

| Piece | What it does |
|---|---|
| `attr_stage` / `attr_stage_part` | both candidate palettes staged per quadrant row, in the map-row lookups the staging loop already performs — no second decode pass |
| `attr_set_owner` | the ownership rule, in one place |
| `attr_track_owner` | rewrites the field only when the owner the **next** displayed frame wants differs from what VRAM holds (`str_ownnow`) |
| `stream_row_attrs`, scene preparation | resolve the contested member through the same rule, so vertical streaming and scene loads cannot undo it (§6) |

Two things this got wrong before measurement corrected them, both recorded
because they are the interesting part:

1. **A write computed at frame `s` lands at `s+1`.** With the switch placed at
   `s = 5`, where it reads naturally, the field still held the partner's palette
   throughout s = 5 and changed only at s = 6 — profile `0 1 2 3 4 5 2 1`,
   maximum 5. One phase of latency, one pixel over target.
2. **A fixed phase number is direction-dependent even when the ownership rule
   is not.** Travelling west `s` decreases, so "switch at s = 4" writes the
   owner for the wrong side of the boundary. Replaced by `attr_track_owner`,
   which asks what the next frame needs and therefore needs no direction
   special case.

---

## 3. Why westward does not meet the target

**Honestly: I established part of this and not all of it.**

What is established: the crossing's attribute write also lands one frame late.
Travelling **east** the coarse column changes at `s = 0`, where the error is 0
whichever palette the field holds, so the latency is free. Travelling **west**
the coarse column changes at `s = 7`, which is where the aliased column's
right-edge sliver is **widest** — so the stale value is displayed at the worst
possible phase. That accounts for 7 px at phase 7.

What is **not** established: phases 5 and 6 measure 5 px and 6 px westward,
where the mechanism above predicts 3 px and 2 px. The field appears to hold the
partner's palette for the whole westward step rather than switching. The most
likely explanation — that the westward crossing streams world column `c0`
rather than `c0+32`, making the two staged palettes identical so that switching
owner changes nothing — is **consistent with the measurement but not
confirmed**: the probe needed a position where the two columns' tiles differ and
did not find one before §13's prohibition on open-ended investigation applied.

**I am not claiming the westward limit is inherent.** It may be a defect in the
westward column path that this optimization merely exposed.

---

## 4. Performance — better, not worse

§7 required this be measured and that capacity for M1-D not be reduced.

| | 007-C accepted | 007-D | |
|---|--:|--:|---|
| Worst column-frame main-thread slack used | 86% | **75%** | improved |
| Min spare on a column crossing (of ~1,835) | 275 | **512** | improved |
| Queue high-water mark | 79 B | **59 B** | improved |
| Missed frame deadlines | 0 | **0** | — |
| Refused VRAM updates | 0 | **0** | — |
| Attribute bytes queued / skipped | 14,977 / 20,091 | 608 / 1,376 over 1,400 frames | fewer writes |
| Zero page | 133 B | **141 B** | +8 |
| Working memory | 421 B | **437 B** | +16 (`attr_stage_part`) |

> **The "133 B" in this and the following progression tables is wrong**, and so
> is every zero-page delta derived from it. The accepted 007-C build measures
> **138**, re-read from its own linker map during 008 §3. The tables are left as
> they were written — they are the record of what was reported at the time — but
> the figure to cite is the reconciliation under F9 †: **138 → 143, +5 zero
> page, +16 working memory, +21 total.**

It is *faster* than the accepted build because `attr_track_owner` writes only
when ownership actually changes, where the superseded schedule rewrote the
quadrant once per 8-pixel step unconditionally. The 007-C attempt that consumed
97% of the frame's slack is not repeated: both candidate palettes come from the
map-row lookups the staging loop already does.

No correctness regression in the fast oracles: 0 palette regions wrong away
from the seam, 0 displayed tiles wrong, across 1,400 frames of four-directional
travel.

**The full 406-test suite and the 36,230-frame stability run have NOT been
re-run for this change**, because the target is not met and it is therefore not
offered as a release. §10's qualification is deliberately incomplete.

---

## 5. The accepted baseline is untouched

§3's requirement, verified rather than asserted:

| | |
|---|---|
| `release-demo/jrpg-engine-demo.nes` | still SHA-256 `56e3e2d3…`, the owner-tested ROM |
| Build ID | `94482635` |
| Runtime revision | `9448263` |
| Reproducibility | a clean build in a worktree at `9448263` produced **byte-identical** output |

Nothing in `release-demo/` was rewritten, and the optimization is **not**
represented as the optimized build.

---

## 6. An incidental coverage gap worth fixing

While measuring this I noticed that `EmulatedWorldNametableTiles` skips the
whole aliased column (`tx == tx0`) — including its **visible right-edge
sliver** at x 256-s..255. A wrong tile in that sliver would be invisible to the
tile oracle.

That is the same shape as the exemption-width problem
`test_the_tile_oracle_does_not_excuse_an_error_as_the_left_seam` was written to
catch, one column over. It is not a defect in the ROM — the pixel oracle checks
those columns and reports no tile errors — but it is a hole in the cheap oracle
that runs 36,230 times.

---

## 7. Recommendation

The decision is the architect's. Three options, stated with their costs:

1. **Accept the partial gain.** Eastward travel — the direction the owner
   actually reported — improves from 7 px to 4 px, phase 0 from 8 px to 0,
   performance improves, and 24 bytes of RAM are spent. Westward is unchanged
   at 7 px. Requires the full §10 qualification before release.
2. **Revert to the accepted baseline.** Costs nothing; the owner keeps the
   build they validated, with its one accepted limitation.
3. **Authorise a bounded investigation of the westward column path**, which §3
   of this document says is the open question. If the westward crossing is
   writing the wrong world column, fixing it may deliver the target in both
   directions and may also be a latent defect worth finding on its own.

My recommendation is **(3) then (1)**: the unexplained westward phases 5–6 are
the kind of discrepancy that has twice in this milestone turned out to be a real
defect rather than a limit, and I would rather know which it is before either
accepting or discarding the work.


---
---

# Assignment 007-E — westward resolution

**Status:** **TARGET STILL NOT MET.** One root cause found and corrected; a
second mechanism measured but not fully isolated. Reported under §10.
**Date:** 2026-12-07

## E1. Phase-by-phase, after the correction

| phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| **target** | 0 | 1 | 2 | 3 | 4 | 3 | 2 | 1 | 0 |
| **measured** | **0** | **1** | **2** | **3** | **4** | 5 | 6 | 7 | **0** |

| Condition | 007-C | 007-D | **007-E** | target |
|---|--:|--:|--:|--:|
| travelling east | 7 | 4 | **4** | 4 ✅ |
| stopped after east | 7 | 4 | **4** | 4 ✅ |
| vertical at a phase from east | 7 | 4 | **4** | 4 ✅ |
| **reversal** | 5 | 5 | **3** | 4 ✅ |
| adversarial ×4, clamped, collision, stationary, far field | 0 | 0 | **0** | ✅ |
| **travelling west** | 7 | 7 | **7** | 4 ❌ |
| **stopped after west** | 7 | 7 | **7** | 4 ❌ |

Integrated 28 against a target of 16. Eastward and reversals meet the target;
westward phase 7 does not.

## E2. Root cause found — §4, frame presentation alignment

**The 007-D candidate's own "next phase" correction was the first defect, and
it was mine.** §4 asked for the complete relationship to be reviewed. It is:

```
frame N    main thread: stream_update queues attribute writes from cam_x,
                        then camera_commit copies cam_x -> cam_shown
frame N+1  NMI: flushes that queue AND writes the scroll registers from
                cam_shown
frame N+1  displays the queued attributes together with the scroll they were
           computed for
```

**The queue and the committed camera are already in step.** A write prepared
from `cam_x` is presented with `cam_x`'s scroll, so ownership must be computed
for `cam_x` itself — no phase offset, and therefore no direction test.

007-D computed ownership for "the next phase" and picked that phase by travel
direction. That double-counted a latency which does not exist. Eastward the
error cancelled, because the coarse column changes at s = 0 where the artifact
is 0 whichever palette is held; westward the column changes at s = 7, where the
stale choice lands on the widest phase. That is exactly the 7 px 007-D could
not explain, and it accounts for the direction asymmetry entirely.

An earlier probe of mine appeared to show a one-frame lag and was **itself off
by one**: it compared VRAM after frame N — which the NMI had filled from frame
N−1's queue — against `cam_x` as of frame N.

Correcting it removed the direction logic altogether and brought **reversals
from 5 px to 3 px** and eastward onto the predicted edge.

## E3. What remains, measured but not isolated — §3

The hypothesis §3 named is **confirmed in effect and not in cause.**

Measured at a deliberately contested column (partner palette 2, aliased 0),
travelling west through C = 16, two samples at the same `cam_x = 135`, s = 7,
with ownership `A` throughout:

| | field |
|---|--:|
| before the crossing's write landed | **0** — the aliased palette, error 1 px, left edge, **on target** |
| after it landed | **2** — the partner's palette, error 7 px, right edge |

So the westward crossing's own attribute write **overwrote a correct value with
the partner's palette while ownership said aliased**. That can only mean the
palette it staged for the aliased slot was the partner's — i.e. both staged
palettes came from the same metatile, which is what §3 asked to be confirmed or
rejected.

**What is established:** the physical column holds world column c0+32 in *both*
directions (measured by comparing nametable contents against the compiled map).
The staged palettes are *not* always identical — at another contested column
they measured 2 and 3. So the fault is conditional, not structural.

**What is not established:** which world column the westward crossing actually
streams, and why its palette equals the partner's at C = 16 but not at C = 8. I
stopped here: §10 authorises one focused investigation and forbids a general
redesign, and the next step would be instrumenting `stream_column`'s world
column selection, which is the tile path rather than the attribute path.

## E4. A PRE-EXISTING DEFECT IN THE OWNER-TESTED BASELINE

Narrowing the tile oracle (§7) immediately found this, and it is **not** a
regression — the accepted 007-C ROM behaves identically, verified by building
it in a worktree at revision `9448263` and running the same oracle:

| | |
|---|---|
| Route | east 200, down 200, **west 200**, up 120 |
| End state | cam (40, 103) — fine Y scroll 7, so the top tile row shows **one scanline** |
| Symptom | tile columns 10–17 of tile row 12 hold tiles 1,2 repeating where 17,18 are required |
| Extent | 8 tile columns × 1 scanline, at the very top of the screen |
| Present in | **007-C baseline (owner-tested), 007-D, 007-E — identical** |

It needs a westward leg; a route without one produces no mismatches. The
existing `test_tiles_stay_correct_while_scrolling_in_all_directions` uses
`LEFT 120` and does not reach it.

This is **visible** — the project rejects relying on overscan
(`docs/decisions/0003` §3) — and it blocks §6's "zero unapproved tile
corruption" for *any* candidate, including the accepted baseline. It is almost
certainly the tile-path sibling of E3's palette symptom.

## E5. Tile oracle corrected — §7

`EmulatedWorldNametableTiles.check` exempted the aliased column outright. The
column appears **twice**: hidden at x 0..7−s and **visible** at x 256−s..255,
both reading the same memory. The exemption now covers the hidden occurrence
only:

* fine scroll 0 — the column is entirely behind the mask: exempt;
* fine scroll > 0 — the sliver is on screen and is checked against world column
  **tx0 + 32**, the column it actually displays.

Two negative controls, both passing:

| Control | Asserts |
|---|---|
| `test_the_masked_column_exemption_is_only_the_masked_pixels` | corrupting the aliased column **is** detected when the sliver is visible |
| `test_a_fully_masked_column_is_still_exempt` | corrupting it at fine scroll 0 is **not** flagged — concealed by design |

Tile-level and pixel-level checks stay distinct: the tile oracle compares
nametable bytes, `qualify_seam_pixels.lua` compares rendered pixels.

## E6. Performance — §8

| | 007-C | 007-D | **007-E** |
|---|--:|--:|--:|
| Worst column-frame main-thread slack used | 86% | 75% | **63%** |
| Min spare on a column crossing (of ~1,835) | 275 | 512 | **682** |
| Min spare on a row crossing | 253 | 249 | **250** |
| Queue high-water mark | 79 B | 59 B | **59 B** |
| Missed frame deadlines | 0 | 0 | **0** |
| Refused VRAM operations | 0 | 0 | **0** |
| Zero page | 133 B | 141 B | **141 B** |
| Working memory | 421 B | 437 B | **437 B** |

**Headroom improved, not sacrificed.** Removing the direction logic made the
candidate cheaper than 007-D, which was already cheaper than the accepted
build, because the quadrant is rewritten only when ownership actually changes.
The 84-byte budget and the 007-C queue-refusal integrity contract are
unchanged. 24 bytes of extra RAM.

Correctness spot checks over 1,400 frames of four-directional travel: 0 palette
regions wrong away from the seam, **0 tiles wrong under the narrowed oracle**.

## E7. Qualification not run — §9

§9 is conditional on the target being achieved. It is not, so the full
regression suite, the 36,230-frame stability run, the remaining Mesen items and
release packaging were **not** executed for this candidate, and no replacement
release was packaged. Both baselines are preserved: see §5 above and E8.

## E8. Recommendation

| Option | Cost |
|---|---|
| **1. Authorise one more bounded step** on `stream_column`'s westward world-column selection | Likely resolves E3 *and* E4 together, since they are probably the same defect in the tile and attribute paths. E4 affects the accepted baseline regardless of this optimization |
| 2. Accept the 007-E candidate as a partial improvement | East 7→4, reversals 5→3, west unchanged at 7, performance better. Requires the full §9 qualification first |
| 3. Discard and keep the 007-C baseline | Keeps E4 unfixed, since it is already in that build |

**Recommended: (1).** E4 is a visible tile defect in the ROM the owner has
already validated, and it is reachable by ordinary westward-then-northward
walking. That matters more than the remaining three pixels of palette seam, and
the two are likely one cause.

---
---

# Assignment 007-F — streaming correctness resolution

**Status:** **Outcome A — four-pixel target achieved in both directions.**
Pending the full regression and stability run before packaging.
**Date:** 2026-12-07

## F1. THE REPORTED TILE DEFECT DOES NOT EXIST — my 007-E report was wrong

§3 asked me to reproduce it and add a regression test that fails on the
owner-tested baseline. **There is nothing to reproduce.** The correction
belongs in my oracle, not in the ROM.

`EmulatedWorldNametableTiles.check` and
`EmulatedWorldAttributePalettes.check_displayed` both derived the displayed
viewport from **`cam_x`/`cam_y`** — the camera the main thread has just
computed for the *next* frame. What is on screen is **`cam_shown`**, which the
NMI last gave the PPU. The two differ by one pixel while the camera moves.

So when the route ended with the camera having just crossed a tile row
boundary, the oracle evaluated a row the display had not yet reached, found the
ring partner's content there, and reported 8 corrupt tile columns. The same
route sampled after the streamer converges, or sampled against `cam_shown`,
is clean:

| Sampling | Result |
|---|---|
| against `cam_x`, crossing pending | 8 mismatches |
| against `cam_x`, after converging | **0** |
| against **`cam_shown`** (corrected), at every leg | **0** |

The Mesen pixel oracle always latched `cam_shown` and was never affected.

**The owner-tested release is not defective in this respect, and 007-F §1's
premise that it contains tile corruption is withdrawn on my evidence.** I
reported a defect in a build the owner had validated, on the strength of an
oracle fault. Both oracles now read `cam_shown`, with the reason recorded at
the call site.

## F2. The westward palette root cause — confirmed

§4 asked which world column the westward crossing streams. Measured, in
`stream_column`:

```
                     streamed world column     which contested member
  eastward           c0 + 32                   the ALIASED one
  westward           c0 + 1                    the PARTNER one
```

Both are **correct for tiles**: after moving west to c0, physical column
`(c0+1) mod 32` is claimed only by world column c0+1, so it must be rewritten,
while `c0 mod 32` already holds c0+32 from before the move.

The attribute staging did not know that. It assumed the streamed column is
always the aliased member, and `str_partcol` computed the metatile of `c0+1`
unconditionally — which **westward is the streamed column itself**. So both
staged arrays received the same palette, and the visibility-weighted ownership
decision could not change anything. Measured directly: at `cam_x = 135`, s = 7,
ownership `A` throughout, the field read `0` (correct, 1 px) and then `2`
(the partner's, 7 px) once the crossing's own write landed.

**Correction**, `src/world/stream.s`:

* `str_partcol` now names the **other contested member** — `c0+1` going east,
  `c0+32` going west;
* `str_stagedali` records which member was streamed, so the capture files the
  two palettes under **aliased** and **partner** rather than *streamed* and
  *other*;
* and the swap applies **only where a conflict exists**, which is when `c0` is
  even. At odd `c0` the field's two members hold adjacent world columns — the
  halves of one metatile — so the streamed column's own palette is simply
  correct. Applying the swap there wrote the far column's palette into a
  quadrant that was never contested and measured as a **16-pixel band** at
  every westward phase; that intermediate state is recorded because the fix
  looked right and was not.

## F3. A SECOND REAL DEFECT, introduced by my own 007-D work

`attr_track_owner` rewrites the contested quadrant when ownership changes,
comparing against `str_ownnow` — the owner VRAM is believed to hold.
**`str_ownnow` is meaningless before any column has been staged.** After
walking and then loading a scene, it still described the old column while
`attr_stage` held that column's palettes, so the first frame after the load
rewrote nine attribute bytes of a freshly drawn scene from stale data.

Measured: **15 wrong palette fields per map and 9 extra `$2007` writes per
scene load** — on maps where no quadrant is contested at all. `qualify_world`
and `qualify_world_timing` both caught it; the 007-C baseline passes both, so
it was mine.

Fixed with `str_staged`, set when a column stream actually fills the staging
arrays and cleared by `stream_prepare_scene`. The regression test
`test_a_scene_load_is_not_clobbered_by_an_ownership_rewrite` walks first and
then switches maps, because a version that switched from rest **passed against
the unfixed ROM** — which is the one thing a regression test must not do.

## F4. Phase measurements — §9's target, met in both directions

`qualify_seam_pixels.lua`, authentic, 25 checks, 0 failed:

| phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8–15 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| **target** | 0 | 1 | 2 | 3 | 4 | 3 | 2 | 1 | 0 |
| **measured** | **0** | **1** | **2** | **3** | **4** | **3** | **2** | **1** | **0** |
| edge | — | R | R | R | R | L | L | L | — |

**Maximum 4 px. Integrated 16 pixel-frames** — both exactly on target, against
28 for the accepted baseline (a 42.9% reduction).

| Condition | 007-C | 007-D | 007-E | **007-F** |
|---|--:|--:|--:|--:|
| travelling east | 7 | 4 | 4 | **4** |
| travelling **west** | 7 | 7 | 7 | **4** |
| stopped after east | 7 | 4 | 4 | **4** |
| stopped after west | 7 | 7 | 7 | **3** |
| reversal | 5 | 5 | 3 | **3** |
| vertical at a phase from east | 7 | 4 | 4 | **4** |
| adversarial region — east, west, vertical, stationary | 0 | 0 | 0 | **0** |
| clamped east, collision stop, far field | 0 | 0 | 0 | **0** |
| stationary at spawn | 0 | 0 | 0 | **0** |

§9 asked that an initially stationary scene be distinguished from a camera that
becomes stationary after movement. Both are measured: `stationary at spawn` is
**0**, and `stopped after east` / `stopped after west` are **4** and **3** —
a stopped camera *retains* the artifact of the phase it stopped on, which is
reported rather than described as clean.

**The artifact alternates edges** as ownership changes: the right edge
(x 252–255) for phases 1–4, the left edge (x 8–10) for phases 5–7. §6 asked
that this be documented and measured; it is the direct consequence of favouring
the wider member.

## F5. Oracle corrections and negative controls — §7, §8

| Correction | |
|---|---|
| Both displayed-region oracles read `cam_shown` | F1 |
| The tile exemption covers the **masked pixels**, not the column | the sliver at x 256−s..255 is checked against world column tx0+32; at fine scroll 0 the column is genuinely exempt |

Negative controls, all demonstrated to fail when the matching corruption is
injected:

| Control | Covers |
|---|---|
| `test_the_masked_column_exemption_is_only_the_masked_pixels` | right-edge sliver tiles |
| `test_a_fully_masked_column_is_still_exempt` | concealed pixels are *not* flagged |
| `test_control_top_edge_partial_row` | top partial row |
| `test_control_bottom_edge_partial_row` | bottom partial row |
| `test_control_wrong_physical_nametable` | nametable selection, both directions |
| `test_control_attribute_ownership_overwrite` | a crossing overwriting established ownership |
| `test_every_axis_change_leaves_tiles_correct` | stale data across 8 axis changes |
| `test_a_scene_load_is_not_clobbered_by_an_ownership_rewrite` | F3 |
| `test_the_palette_oracle_notices_a_corrupted_attribute_byte`, `…tile_oracle_notices_a_corrupted_nametable_byte`, `test_the_collision_helper_reads_the_collision_class` | retained from 007-C |

The expected viewport is still derived from the compiled map, the metatile
tables, CHR pattern bits and palette RAM — never from the attribute table or
any other PPU contents.

## F6. Performance — §10

Same route and workload for every column.

| | 007-C accepted | 007-D | 007-E | **007-F** |
|---|--:|--:|--:|--:|
| Worst vblank-critical | 1,953 cy, **85.9%** of the vblank | — | — | **1,441 cy, 63.4%** (64.0% with entry) |
| Vblank margin | 320 cy | — | — | **819 cy** |
| Queue high-water mark | 79 B | 59 B | 59 B | **48 B** |
| Worst column frame, % of **idle slack** | 86% | 75% | 63% | **75%** |
| Worst row frame, % of **idle slack** | 86% | — | — | **88%** |
| Missed frame deadlines | 0 | 0 | 0 | **0** |
| Refused VRAM operations | 0 | 0 | 0 | **0** |
| Zero page | 133 B | 141 B | 141 B | **142 B** |
| Working memory | 421 B | 437 B | 437 B | **437 B** |

§10 asked that frame-capacity percentages be distinguished from idle-slack
percentages. The vblank figures are percentages of the **2,273-cycle vertical
blank**; the column and row figures are percentages of the **main thread's idle
slack** (~1,835 spin iterations), not of the whole frame.

**Materially better than the accepted baseline on the vertical blank** —
63.4% against 85.9%, because the queue carries 48 bytes where it carried 79.
The 84-byte budget and the queue-refusal integrity contract are unchanged.

**One regression to disclose:** the worst **row** frame now consumes 88% of
idle slack against 86% at 007-C. Two percentage points, no missed deadline, and
the row path was already the tightest of the three.

> **Corrected during 008 §3.** This paragraph originally read "the 25 bytes of
> extra RAM"; F9 said 22. **The measured figure is 21 bytes** —
> `attr_stage_part` (16) and five single-byte flags. See the note under F9.

## F7. Two further regressions of mine, found by comparison not by qualification

Neither was visible to the seam qualification, which passed 25/25 while both
were live. Both were found by running the accepted baseline through the same
route and oracle.

### The stale re-ownership rewrite

`attr_track_owner` rewrites the contested quadrant from `attr_stage`,
`attr_stage_part` and `str_vcol` — all of which describe the column of the
**last crossing**. Once the camera moved on, it applied those stale palettes to
a quadrant that had become an ordinary middle column.

| Same route, same oracle | mid-screen palette errors |
|---|---|
| 007-C accepted baseline | **0 of 20 samples** |
| 007-F before this fix | **9 of 20 samples, up to 36 at once** |

Mid-screen — nowhere near either edge — so the seam qualification could not see
it and a 1,400-frame walk did not reach it. Only the 36,230-frame run did.

Fixed by requiring that the staged column still share the contested quadrant.

### And that gate, first written too strictly

The first version required the staged column to **equal** the aliased column.
That is false westward, where the streamed column is `(c0+1) mod 32`, so it
blocked re-ownership in that direction entirely and put phase 0 back to 8 px.
The correct test compares the quadrant pair index — the column number with bit
0 masked — which accepts either member.

**Three times in this assignment a fix of mine looked right and measurement
said otherwise.** That is the argument for the baseline comparison being part
of the method rather than an afterthought.

## F8. Full qualification — §11

| | |
|---|---|
| Regression suite | **415 tests, 0 failures** |
| Stability | **36,230 frames** — 0 missed deadlines, 0 refused VRAM updates, queue peak 69 of 84, 451 direction changes, camera inside its limits, palette and tile oracles clean at all 30 samples |
| Monitoring classes | 36,230 frames EXHAUSTIVE, 30 SAMPLED, plus END-OF-RUN — unchanged from 007-C §6 |
| Mesen authentic, six items | `world` 103, `world-player` 72, `world-scroll` 13, `world-timing` 13, `world-seam` 25, `world-stress` 22 — **248 checks, 0 failed** |
| Determinism | `make world-validate` — both builds byte-identical |
| Oracle negative controls | 6 in `EmulatedOracleNegativeControls`, 5 in `EmulatedRendererInvariants`, each demonstrated to fail on its matching corruption |

§11 asked that stability cover the westward-to-northward combination: the route
includes `LEFT 90 → UP 90` and `LEFT 40 → …`, 451 direction changes in all.

## F9. Performance — §10, final

| | 007-C accepted | 007-D | 007-E | **007-F final** |
|---|--:|--:|--:|--:|
| Worst vblank-critical | 1,953 cy, **85.9%** | — | — | **1,441 cy, 64.0%** |
| Vblank margin | 320 cy | — | — | **819 cy** |
| Queue high-water mark | 79 B | 59 | 59 | **48 B** (69 over the long run) |
| Worst column frame, % of idle slack | 86% | 75% | 63% | **62%** |
| Worst row frame, % of idle slack | 86% | — | — | **87%** |
| Missed deadlines / refusals | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| Zero page | 138 B † | 141 | 141 | **143 B** |
| Working memory | 421 B | 437 | 437 | **437 B** |

Vblank percentages are of the 2,273-cycle vertical blank; column and row
percentages are of the main thread's **idle slack** (~1,835 spin iterations),
not of the whole frame.

**Better than the accepted build on the vertical blank** — 64.0% against
85.9%, with 819 cycles of margin instead of 320 — because the queue carries 48
bytes where it carried 79. The 84-byte budget and the queue-refusal integrity
contract are unchanged.

**Disclosed regression:** the worst **row** frame uses 87% of idle slack
against 86%. One percentage point, no missed deadline, and the row path was
already the tightest of the three.

**† The RAM figures, re-measured for 008 §3.** This table first recorded the
007-C zero page as 133 bytes and the increase as 22. Both were wrong. The
accepted revision `9448263` was rebuilt in a detached worktree and its linker
map read directly: **zero page 138, working memory 421**. Against the final
`1b94a9e` map (**143** and **437**) the increase is

| | 007-C accepted | final | Δ |
|---|--:|--:|--:|
| Zero page | 138 | 143 | +5 |
| Working memory | 421 | 437 | +16 |
| | | | **+21** |

and a symbol-by-symbol diff of the two maps accounts for every byte: six new
RAM symbols, none removed — `attr_stage_part` (16 B) plus `str_ownnow`,
`str_staged`, `str_stagedali`, `str_switched`, `str_usepart` (1 B each).
**Cite 21, not 22 or 25.** `PRODUCTION_MEMORY_MAP.md` §2e carries the
reconciliation and §2f lists every superseded intermediate figure.

## F10. Remaining limitations

* **4 pixels is the arithmetic minimum for this choice**, not a target that
  could be pushed further: the two columns are visible for `s` and `8−s`
  pixels, so whichever is favoured the other is wrong by `min(s, 8−s)`, peaking
  at 4. Going below it needs a different architecture, not a better schedule.
* **A camera stopped mid-step keeps the artifact of the phase it stopped on**,
  up to 4 px. Reported rather than described as clean.
* **Only 1 px/frame is streaming-qualified.** Unchanged.
* **No headroom analysis for a second entity, NPCs, animated terrain or
  music.** Unchanged.
* **Nothing about real hardware.** Optional M9. No claim is made.

## F11. Replacement release identity — §11

| | |
|---|---|
| ROM | `release-demo/jrpg-engine-demo.nes` |
| Size | **786,448** bytes |
| **Build ID** | **`1B94A9E3`** |
| **Runtime source revision** | **`1b94a9e`** |
| Packaging revision | the docs-only commit that follows; it does **not** change the ROM |
| **ROM SHA-256** | `56bb22b5a19616a8ea890ef1e8265e00c5a0b573a1e641a5c3ba3ed2ad60a420` |
| PRG SHA-256 | `aecb23909f619d15f0cf2cec6e2100925a450b31e2941de2d0251a426dd8388d` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |
| Manifest SHA-256 | `cd2bb7486256c3a69ba22b4769004b29966c70c608fadca9390005db1812df5c` |
| Clean-build reproducibility | `make world-validate`, **passed** |

The 007-C non-self-referential build identity mechanism is preserved: the ID is
the last revision to touch a ROM input, so this docs commit leaves the ROM
byte-identical.

### Both earlier baselines remain recoverable — §2

| Candidate | Runtime revision | ROM SHA-256 prefix |
|---|---|---|
| **007-C, owner-tested** | `9448263` | `56e3e2d3` |
| 007-D | `9448263`+ (superseded in place) | — |
| 007-E | `fa69f6f` | — |
| **007-F, this release** | `1b94a9e` | `56bb22b5` |

The owner-tested ROM reproduces byte-identically from `9448263` — verified by a
clean build in a separate worktree. **It is no longer described as free of
known unapproved rendering defects**, per §2: it carries the 7-pixel westward
seam this release reduces to 4. The tile corruption I previously attributed to
it was my own oracle fault and is withdrawn (F1).
