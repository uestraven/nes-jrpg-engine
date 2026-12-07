# 007-D — the four-pixel seam optimization: partial result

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
