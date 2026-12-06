# 0003 — Attribute streaming is an unresolved M1-C requirement

**Status:** open — recorded, not decided
**Date:** 2026-12-06
**Authority:** Engineering Assignment 006 §4.5
**Supersedes:** nothing. **Affects:** M1-C (scrolling) and anything that moves
the viewport by less than a whole metatile.

---

## The problem

Now that every metatile carries its own palette (M1-B §4,
`docs/milestones/M1A_ERRATUM.md`), attribute data is **four times denser in
meaning** than it was: a 32 × 32 pixel byte can change because any of four
16 × 16 areas changed. That makes the question M1-A left open sharper rather
than softer.

Two facts that do not fit together:

1. **The attribute grid is anchored to the nametable, not to the map.** The
   engine therefore requires an **even** metatile view origin; `world_set_view`
   refuses an odd one and the asset pipeline refuses an odd `init_view`. Both
   are tested, and the Mesen run asserts the live origin is even for every
   rendered scene.
2. **A pixel-scrolling camera cannot keep the origin even.** Scrolling by two
   pixels a frame puts the viewport on an odd metatile boundary for half of its
   travel.

M1-A could paper over this because the whole screen was redrawn in forced blank
whenever the view changed, and the view only ever changed by whole regions.
M1-C's incremental updates have no such window.

---

## What this does NOT decide

The resolution is M1-C's to make. Recording it here is deliberate: the choice
has to be made **before** scrolling code is written, because each option
implies a different `world_render_row` interface, and discovering that after
the fact is how a renderer acquires a second, incompatible path.

Three candidate approaches, listed so the eventual decision has something to
be measured against — **none is chosen here**:

| Approach | What it would cost |
|---|---|
| Stream attribute bytes alongside nametable columns, through the existing 96-byte queue | the queue budget is currently entirely unspent, so there is room; but an attribute byte spans two metatile columns, so a one-column scroll step dirties bytes whose other half is off-screen |
| Decouple the attribute write from the metatile write: keep a shadow of the 64 bytes in RAM and queue only bytes that changed | 64 bytes of RAM, which the production map says is available; makes the dirty set exact rather than conservative |
| Keep the even-origin rule and scroll in whole-metatile steps | cheapest, and visibly not what a JRPG overworld looks like |

The second is where the current code already points: the per-metatile merge is
a masked insert into `attr_buf`, deliberately **idempotent**, so a single row
can be re-decoded into a dirty buffer without clearing all 64 bytes. That was
written for this.

---

## What must be true of whatever is chosen

These follow from the hardware and from invariants already enforced, so they
are not open:

1. **No PPU read-modify-write.** An attribute byte is assembled in RAM and
   written whole. Reading `$2007` to merge a field would be a second
   correctness problem and, with the DMC enabled, a hardware hazard
   (`CLAUDE.md` invariant 13).
2. **The per-frame queue stays within `Q_BUDGET_BYTES` (96).** Attribute
   traffic competes with nametable traffic for the same vblank.
3. **The last attribute row's bottom two fields are never written from map
   data.** They cover nametable tile rows 30–31, which the PPU does not
   display; reading a map row for them would be a read past the viewport.
4. **The quadrant must keep being derived from the destination nametable
   position**, not from source-map alignment. That is what makes the current
   code correct for any origin, and a scrolling camera makes the two diverge
   constantly rather than occasionally.
5. **Whatever is built must be verifiable against PPU memory**, not by
   screenshot — the existing comparison in `qualify_world.lua` reads all four
   fields of all 64 bytes and should keep being the pass/fail criterion.

---

## Why a decision record rather than a code comment

The M1-A palette defect reached a shipped milestone partly because a design
simplification was recorded only in the code that implemented it, where it read
as a fact about the hardware rather than as a choice someone made. A question
this open, with this much downstream consequence, belongs somewhere a reader
will find it before they start writing the thing it constrains.
