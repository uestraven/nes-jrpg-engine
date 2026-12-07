# 0004 — M1-C architecture prerequisites

**Status: CLOSED with M1-C** (Assignment 008 §3, `M1C_CLOSURE.md`). All six
items are designed, implemented and qualified; each section below is left as
written, because it records what was *known* before implementation and the gap
between that and what was measured is itself the useful part.

| # | Item | Where it was resolved | Caveat |
|--:|---|---|---|
| 1 | vblank and queue budgets accounting for OAM DMA | `Q_BUDGET_WORLD = 84`, re-derived by measurement -- `PRODUCTION_FRAME_TIMING.md` section 4 | the **main thread's frame**, not the vertical blank, turned out to be the binding constraint |
| 2 | attribute streaming | `docs/decisions/0003`, final policy in section 5a; `ATTRIBUTE_STREAMING.md` | a 4-pixel residual seam is accepted, not eliminated -- `M1C_CLOSURE.md` section 6.2 |
| 3 | nametable ownership and mirroring | `NAMETABLE_MANAGEMENT.md`; horizontal mirroring, the two wrap moduli | -- |
| 4 | four-directional seam management | `MAP_STREAMING.md`; `stream_update` streams at most one line per **frame** | only **1 px/frame** is qualified -- `M1C_CLOSURE.md` section 6.5 |
| 5 | camera-relative sprite positioning | `CAMERA_SYSTEM.md`, `src/world/metasprite.s` | qualified for **one** entity, the player. Capacity for more is M1-D.0's subject |
| 6 | bounded resource decoding and streaming | `MAP_STREAMING.md`, `METATILE_FORMAT.md`; nothing scales with map area | -- |

Earlier status lines recorded items 4, 5 and 6 as open and item 1's budget as
requiring measurement. That was true when written and is superseded by the
table above.
**Date:** 2026-12-07
**Authority:** *M1-B — Architectural Acceptance and Validation Hold*
**Affects:** M1-C (scrolling). **Supersedes:** nothing. **Absorbs:** nothing —
decision record 0003 remains the live record for item 2.

---

## Why this exists before M1-C does

The hold instruction is explicit: the M1-C architecture must **independently
establish** six things, and **no implementation is to begin**. This record
exists so that what M1-B already knows about each is written down while it is
still fresh, without that knowledge being mistaken for a design.

Each item below says what is **established**, what is **open**, and — where it
matters — what M1-B did that constrains the answer. Nothing below is a decision.

**M1-C is not authorised.** No code for any of these exists, and none is to be
written.

---

## 1. Production vblank and VRAM queue budgets accounting for OAM DMA

**Established, measured in M1-B:**

| | |
|---|---|
| NTSC vertical blank | 2,273 CPU cycles |
| OAM DMA | 513 or 514 cycles, **22.6%** of it, once per frame while any sprite is on screen |
| Position in the vblank | first, before any queued VRAM write — the M0 frame handler's ordering |
| Remaining after the DMA | roughly **1,760 cycles** |
| Queue traffic used in M1-B steady state | **0 bytes** of the 96-byte ceiling |

**Open:** whether `Q_BUDGET_BYTES` is still 96.

The 96-byte figure was derived in M0 against a vertical blank with nothing else
in it (`FRAME_TIMING.md` §2). M1-B put a 23% occupant in front of it. The 96
bytes remain entirely unspent, so nothing is broken today — but a scrolling
camera is the first thing that will actually queue bytes, and it will do so in
the 1,760 cycles that are left, not the 2,273 the number came from.

**This must be re-derived, not inherited.** A re-derivation needs: the per-byte
cost of a queue flush, the fixed NMI cost, the DMA, and a margin for the DMC
DMA cycle theft that neither emulator models (~20 cycles by derivation). The
enforcing test (`test_every_screen_respects_the_documented_vram_byte_budget`)
reads the constant, so changing it changes what is enforced — which is the
right coupling, and the reason the constant must be right.

---

## 2. Attribute streaming strategy

**Open, and already recorded in full:**
`docs/decisions/0003-attribute-streaming-for-scrolling.md`.

That record predates this one, states the conflict (the attribute grid is
anchored to the nametable and requires an even metatile view origin; a
pixel-scrolling camera cannot hold one), lists three candidate approaches with
their costs, and fixes five constraints that are **not** open — chiefly that
there is never a PPU read-modify-write and that the per-frame queue budget
still binds.

**Nothing has changed about it.** It is listed here for completeness so that a
reader of this record does not conclude item 2 is unaddressed.

---

## 3. Nametable ownership and mirroring strategy

**Established:**

* the cartridge has **2 KiB of nametable RAM** — two nametables, not four
  (`HARDWARE_CONTRACT.md`);
* the MMC3 selects horizontal or vertical mirroring through `$A000`, and the
  shadow `mmc3_mirror` is authoritative because the register is write-only;
* **M1-B writes `$2000` only** and does not touch the mirroring register after
  boot. `world_render_view` targets `NT_BASE` and the attribute table at
  `$23C0`;
* the M0 mirroring diagnostic established that both modes behave as documented
  under the reference emulator.

**Open:** everything about how two nametables are shared between a visible
scene and the one being scrolled into.

The questions M1-C has to answer, stated as questions:

* which axis each mirroring mode serves, and whether a map that scrolls in
  **both** axes can use a fixed mode at all;
* who owns the second nametable, and whether ownership changes during a scroll;
* what happens at a seam when the mirroring mode must change mid-scroll, given
  that changing it reinterprets the *existing* contents of both nametables;
* whether the engine renders a whole second nametable in forced blank at a
  region boundary (as M1-B does for one) or streams into it.

**One thing M1-B settled that bears on this:** scroll is restored to the origin
after every scene load, and the stability run asserts it 93 times, because the
renderer writes `PPUADDR`, which shares the PPU's internal address register
with the scroll latches. Any streaming design inherits that hazard.

---

## 4. Four-directional scrolling seam management

**Established:** nothing. M1-B does not scroll.

**Open:** all of it. What is known is only what the other items imply:

* a column of 30 tiles or a row of 32 is 30–32 queued bytes, which fits a
  96-byte budget — but see item 1, because the budget itself is in question;
* a row or column update crosses attribute bytes, which is item 2;
* four directions means both axes, which is where item 3's mirroring question
  becomes unavoidable;
* diagonal movement does not exist (`MOVEMENT_AND_COLLISION.md` §3), so a seam
  is never crossed in two axes in the same frame — which may simplify this
  considerably, and is worth knowing before designing for the harder case.

---

## 5. Camera-relative sprite positioning

**Established, and deliberately prepared:**

The player's position is **logical** — map metatile coordinates — and the screen
position is derived every frame by `player_screen_pos` and stored nowhere
(`PLAYER_ENTITY.md` §3). That was done for this.

The seam is one subtraction: today the player is measured against
`view_mt_x`/`view_mt_y`; a camera replaces what it is measured against.

**Open:**

* the camera's own representation. M1-B reserves `camera_x`/`camera_y` as four
  provisional bytes for a **pixel** scroll position, which is a guess, and
  M1-B's experience of the M1-A provisional reservation is that three of four
  such guesses were wrong (`PRODUCTION_MEMORY_MAP.md` §2c);
* the arithmetic. M1-B's screen position needs **no 16-bit arithmetic** because
  the player's offset from the view origin is 0–15 metatiles by construction.
  A sub-metatile camera breaks that guarantee, and whether the replacement
  stays 8-bit is an open question rather than an assumption;
* sprite clipping at a scrolling edge. M1-B clips each quadrant of a metasprite
  against thresholds that come from the hardware (`METASPRITE_RENDERER.md` §4),
  and a character half-off a *scrolling* edge is a case M1-B never produces.

---

## 6. Bounded resource decoding and streaming

**Established:**

* the renderer's RAM cost **does not scale with content**: 64 bytes for any map
  the format allows, because the working set is one metatile row and not one
  map;
* `world_render_row` is **already separate** from the VRAM write, specifically
  so that incremental updates can decode a row and hand the bytes to the
  bounded queue instead of writing them directly;
* the per-metatile attribute merge is a **masked insert**, deliberately
  idempotent, so a single row can be re-decoded into a dirty `attr_buf` without
  clearing all 64 bytes;
* the map format is row-indexed through a pointer table, so a row is O(1) to
  find — but **column access is not**: it costs one row-table lookup per row
  (`MAP_FORMAT.md`).

**Open:**

* a **column** decoder. One does not exist, and the asymmetry above means
  vertical and horizontal scrolling will not cost the same. Measure before
  assuming they do;
* how a decode is split across frames when a scroll step needs more bytes than
  one vblank can carry;
* whether the row buffers are reused or a column buffer is added — which is RAM
  that is currently free and unreserved.

---

## What must not happen next

* **No implementation.** Not a prototype, not a seam, not a column decoder, not
  a camera variable that something reads.
* **No answer adopted by default.** Item 1 in particular: leaving
  `Q_BUDGET_BYTES` at 96 *is* a decision, and it would be one taken by silence.
* **No merge or tag of M1-B**, and no further work on it, until the owner's
  playtest result is recorded — `docs/milestones/M1B_HOLD.md`.
