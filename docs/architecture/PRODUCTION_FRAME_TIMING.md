# Production frame timing

The timing budget for the production engine ROM. The diagnostic ROM's budget is
separate and unchanged: `docs/architecture/FRAME_TIMING.md`.

Assignment 005 §14 is explicit that the production runtime must **not** simply
inherit the diagnostic application's measured workload as its budget. It does
not. Every figure below was measured against this ROM.

Source: `tools/container/harness/qualify_world_timing.lua`, using the PPU access
instrumentation qualified during M0 (`REFERENCE_EMULATOR.md` §7).
**Emulation-verified under Mesen 2.1.1.** Not a hardware measurement.

---

## 1. The structural distinction

The production runtime has two kinds of frame, and conflating them would make
every number meaningless.

| | Scene load | Steady state |
|---|---|---|
| Rendering | **disabled** (forced blank) | enabled |
| VRAM written | 1,040 bytes | 0 bytes |
| Cost ceiling | none — no vblank involved | the 96-byte queue budget |
| How often | on a map or region change | every other frame |
| NMI | disabled for the duration | normal |

A scene load writes about a kilobyte, which is roughly ten times what a
vertical blank can carry. That is why it runs in forced blank, which §12
permits for bulk initialisation and forbids pretending otherwise.

---

## 2. Steady state — measured

300 frames, fixed viewport, no scene load, **with the player on screen**.

| Measurement | M1-A | M1-B |
|---|---|---|
| VRAM bytes per frame | 0.00 | **0.00** |
| PPU register writes per frame | 4.00 | **261.00** |
| OAM DMA bursts per frame | 0.00 | **1.00** |
| Accesses during active rendering | 0 | **0** |
| Accesses on the pre-render line | 0 | **0** |
| Missed frame deadlines | 0 | **0** |
| Main-thread slack | 2,065 iterations ≈ 28,910 cycles | **1,900 iterations ≈ 26,600 cycles** |

Two figures changed and the change in each is worth naming.

**The register count jumped from 4 to 261 and VRAM traffic did not move.** The
instrumentation sees OAM DMA as 256 writes to `$2004`, so the raw count is
256 + 4 + 1: the DMA, the four NMI shadow writes M1-A already paid, and one
write to `$2003` (OAMADDR) to reset the OAM pointer before the DMA begins. Those are not VRAM writes, do not go through `$2007`, and do not count
against the 96-byte queue budget. The two are reported separately rather than
summed because they compete for the vertical blank in completely different
ways: a queued VRAM write costs about 8 cycles a byte and can be split across
frames, while OAM DMA is one indivisible 513- or 514-cycle halt.

**Slack fell by 2,310 cycles a frame**, from 28,910 to 26,600 — about 8% of a
frame's 29,780 cycles. That is the whole per-frame cost of the player: reading
the controller's held state, advancing the step, the animation counter, parking
64 OAM Y bytes and composing four OAM entries. The main thread still has 89% of
the frame idle.

### The movement speed does not affect any of this

The owner-approved speed change (Assignment 006-A: 2 px/frame → 1 px/frame,
8-frame steps → 16) changed **no** figure in this section. The per-frame work
is identical — one controller read, one step advance, one animation tick, one
metasprite composition, one OAM DMA — and a slower walk simply spreads the same
per-frame cost over more frames.

Re-measured after the change rather than reasoned about: steady-state VRAM
traffic 0.00 bytes, OAM DMA 1.00 per frame, main-thread slack 1,900 iterations,
0 missed deadlines. The scene-load figure is also unchanged at 1,044 bytes,
because a scene load does not involve the player.

### OAM DMA is the one large per-frame charge

`$4014` halts the CPU for 513 or 514 cycles — **about 23% of the 2,273-cycle
vertical blank**. The frame handler performs it first, before any queued VRAM
write, which is the M0 ordering and is unchanged. M1-A performed none, so the
whole vblank was available to the queue.

What this means for M1-C: the vblank has roughly 1,760 cycles left after the
DMA, and the 96-byte queue budget was derived against the full 2,273. **The
budget figure should be re-derived when scrolling actually queues bytes**, not
assumed to be still 96 with a sprite on screen. That re-derivation is M1-C's,
and it is flagged here rather than left to be discovered.

The five remaining register writes per frame are the NMI's original fixed cost:

| Register | Per frame | What |
|---|---|---|
| `$2000` | 1.00 | PPUCTRL shadow |
| `$2001` | 1.00 | PPUMASK shadow |
| `$2005` | 2.00 | scroll X and Y |
| `$2006` | 0.00 | no address latch needed — nothing queued |
| `$2007` | 0.00 | no VRAM data |

M1-A renders a fixed viewport, so there is genuinely nothing to do per frame.
The NMI still polls the controller and ticks the APU driver, but neither
touches the PPU.

### What the slack figure means, and does not

28,910 cycles of an NTSC frame's 29,780.5 is about **97% of the frame idle**.

Honest caveats, the same ones `FRAME_TIMING.md` states for the diagnostic:

* The idle counter is a **relative** measure. It counts `wait_frame` spin
  iterations at a documented 14 cycles each; it cannot see time spent *inside*
  the NMI handler.
* It is why the PPU access counts above matter as well: together they say the
  main thread is nearly entirely free **and** the vblank is barely used.
* DMC DMA cycle stealing is not modelled by either emulator. The documented
  estimate is up to ~20 cycles per vblank.

---

## 3. Scene load — measured

| Measurement | Value |
|---|---|
| VRAM bytes written through `$2007` | **1,040** |
| All accesses classified | **`blanked`** |
| Accesses during active rendering | **0** |
| Accesses on the pre-render line | **0** |
| Missed frames across six consecutive loads | **0** |

The 1,040 bytes break down exactly as the format predicts:

| | Bytes |
|---|---|
| 30 nametable rows × 32 | 960 |
| Attribute table | 64 |
| Background palettes | 16 |
| **Total** | **1,040** |

That the measurement matches the prediction byte for byte is a useful check
that the renderer is doing what `MAP_FORMAT.md` says, not merely something that
looks right.

**Every one of those accesses is classified `blanked`**, which is what makes
them legitimate at any scanline. A single `raster-bad` here would mean the
engine wrote VRAM with rendering still on.

### Duration of the forced-blank window — measured

The byte count above says nothing about how long the screen is black. That is
measured separately, instruction by instruction under this project's own
emulator (`tests/test_emulated_world.py`), because only an emulator you can
single-step can answer it:

| Attribute path | Forced blank | Instructions |
|---|---|---|
| M1-A, one palette per attribute byte | 59,571 cycles — **2.00 NTSC frames** | 18,095 |
| M1-B, four palettes per attribute byte | 89,354 cycles — **3.00 NTSC frames** | 27,569 |

The M1-B palette correction (Assignment 006 §4) moved the attribute merge from
once per 2 × 2 block to once per metatile — 240 merges per scene instead of 60 —
which is **one extra frame of black screen on a map change**, about 17 ms.

Two things this does *not* change, both measured above and re-measured after
the correction:

* **per-frame VRAM traffic stays at zero** against the 96-byte budget, because
  this work is in forced blank and not in vblank;
* **no frame deadline is missed**, because the frame scheduler knows rendering
  is off.

If M1-C's incremental updates need the per-row cost lower, the attribute byte
index is the thing to carry incrementally instead of recomputing it from
`rend_row` and `rend_col` for every metatile.

---

## 4. The budget, and what is left

`Q_BUDGET_BYTES` remains **96** bytes of queued VRAM data per frame. The
diagnostic ROM's derivation of that figure (`FRAME_TIMING.md` §2) holds
unchanged, because it is a property of the vertical blank and the queue
implementation, both of which are shared.

| | Bytes/frame |
|---|---|
| Budget | 96 |
| Used in steady state, M1-B | **0.00** |
| **Available to M1-C** | **96** |

**But see §2**: the budget's derivation assumed a vertical blank with nothing
else in it, and M1-B now spends about 23% of the vblank on OAM DMA before the
queue runs. The 96 bytes are still unspent; whether 96 is still the right
ceiling is a question M1-C must re-derive rather than inherit.

### Headroom for scrolling and animation

Assignment 005 §14 asks for this figure explicitly.

**The entire queue budget is unspent.** A smooth-scrolling camera needs, per
frame of movement, one new column or row of tiles pushed into the nametable:

| Update | Bytes | Fits in 96? |
|---|---|---|
| One tile column (30 tiles) | 30 | yes |
| One tile row (32 tiles) | 32 | yes |
| A column plus its attribute strip (8 bytes) | 38 | yes |
| A row plus its attribute strip | 40 | yes |
| Column **and** row (diagonal movement) | 78 | yes |
| Plus both attribute strips | 94 | yes, just |

So diagonal scrolling with attribute updates fits the existing budget with
2 bytes to spare — and that is before considering that a 16-pixel metatile
means a new column is needed only every 8 frames at 2 px/frame, not every
frame.

Sprite work will also want OAM DMA, which costs 513 cycles of the vblank but no
queue bytes. The diagnostic ROM runs OAM DMA plus 56 queue bytes per frame
within budget, so the combination is known to fit.

**This is a projection from measured per-frame costs, not a measurement of
scrolling.** M1-C will measure the real thing.

---

## 5. Stability — measured

18,210 frames (5.05 emulated minutes), 93 scene loads, controller-driven map
and region selection throughout — and, in M1-B, **the player walking for 15,420
of those frames**.

Assignment 006 §14 requires the stability workload not to inherit M1-A's. It
does not: M1-A's run exercised a renderer that drew once and then idled, so its
length mostly proved that nothing decayed. This one has OAM DMA every frame, a
metasprite recomposed every frame, collision queries at every metatile boundary
and an animation counter running continuously.

| Measurement | M1-A | M1-B |
|---|---|---|
| Frames | 18,210 | **18,210** |
| Emulated time | 5.05 min | **5.05 min** |
| Scene loads | 93 | **93** |
| Frames with the player walking | — | **15,420** (85%) |
| PPU accesses counted in total | 206,351 | **4,919,006** |
| Invalid PPU accesses | 0 in 3,720 sampled frames | **0** in 3,720 sampled frames |
| Missed frame deadlines | 0 | **0** |
| Unexpected resets | 0 | **0** |
| Engine errors (`demo_errors`) | 0 | **0** |
| Bank shadow drift | 0 | **0** |
| Scroll drift after a scene load | 0 | **0** |
| Uniform (blank) screens | 0 | **0** |
| Distinct screen fingerprints | 3 | **4** |
| Mutating emulator calls | 0 | **0** (authentic execution) |

The 24-fold rise in counted PPU accesses is OAM DMA: 256 writes a frame where
M1-A had none.

### Player invariants over the run

Sampled 30 times, once per interval:

| | |
|---|---|
| Refused steps (`player_blocked`) | **13,803** — collision was exercised, not merely present |
| Logical position changes between samples | **71** |
| Distinct sampled positions | 13 |
| Facings seen | **4 of 4** |
| Times the player was outside the fixed viewport | **0** |
| Times the player was inside a blocking metatile | **0** |
| Times pose or facing left its range | **0** |
| Samples where OAM held other than the player's 4 sprites | **0** |

The OAM check is the one that caught a real defect: an earlier version of
`ms_draw_16x16` reported 2 live sprites when the player stood on the bottom
metatile row, which was the clipping threshold being one row too strict. See
`METASPRITE_RENDERER.md` §4.

The bank shadow was byte-identical at the start and end of the run. Scroll was
back at the origin after every one of the 93 scene loads — the check that
matters most there, because the renderer writes `PPUADDR`, which shares the
PPU's internal register with the scroll latches.

The PPU watcher is **gated** for a run this long: it classifies inside a
120-frame window per sampling interval and counts without classifying the rest
of the time. Ungated, one `emu.getState()` per access cut throughput to ~42 fps
during M0.

---

## 6. Comparison with the diagnostic ROM

| | Diagnostic (worst non-overload workload) | Production, M1-A | Production, M1-B |
|---|---|---|---|
| VRAM bytes/frame | 56 | 0.00 | **0.00** |
| vblank-critical cycles | 1,917 of 2,273 (84%) | fixed NMI cost only | fixed NMI cost **+ 513 for OAM DMA (23%)** |
| Main-thread slack | 1,130 iterations | 2,065 iterations | **1,900 iterations** |

M1-A's runtime was cheaper than the diagnostic because it did less: fixed
viewport, no player, no collision, no scrolling. **M1-B has now spent the first
part of that headroom**, and it is worth being precise about which part:

* the **main thread** gave up 2,310 cycles a frame, about 8%, and still has 89%
  of the frame idle;
* the **vertical blank** gave up 513 or 514 cycles, about 23%, to OAM DMA — and
  that is the scarce resource, because the queue budget was derived against the
  whole of it.

So the headroom that matters for M1-C is smaller than M1-A's figures suggest,
and in a different place than the main-thread slack would imply. Quoting the
diagnostic's 1,917 cycles as the production budget — which Assignment 005 §14
warned against — would still understate the room; quoting M1-A's empty vblank
would now overstate it.

---

## 7. What is not measured

Stated so the figures are not read as covering more than they do.

* **Real hardware.** Everything here is Mesen 2.1.1 under the pinned reference
  configuration. CPU/PPU alignment is fixed at one value; real silicon varies.
  Physical validation is deferred to optional M9.
* **DMC DMA cycle stealing.** Neither emulator models it. Up to ~20 cycles per
  vblank by derivation.
* **Scrolling and animation.** §4 is a projection from per-frame costs, not a
  measurement of a scrolling camera. M1-C measures it.
* **Sprites beyond one.** M1-B renders one 16 × 16 metasprite, so the measured
  OAM cost is one DMA and four entries. The per-scanline limit is not
  approached — two of eight — and nothing here measures what happens when it
  is.
* **Audio playback.** The APU driver is initialised and ticked but plays
  nothing, so `apu_tick`'s note-boundary cost (up to ~300 cycles) is not in the
  steady-state measurement.
