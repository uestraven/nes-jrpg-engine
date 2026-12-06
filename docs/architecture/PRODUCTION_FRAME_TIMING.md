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

300 frames, fixed viewport, no scene load.

| Measurement | Value |
|---|---|
| VRAM bytes per frame | **0.00** |
| PPU register writes per frame | **4.00** |
| OAM DMA bursts per frame | 0.00 |
| Accesses during active rendering | **0** |
| Accesses on the pre-render line | **0** |
| Missed frame deadlines | **0** |
| Main-thread slack | **2,065 spin iterations ≈ 28,910 CPU cycles** |

The four register writes per frame are the NMI's fixed cost:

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
| Used in steady state | **0.00** |
| **Available to M1-B and M1-C** | **96** |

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
and region selection throughout.

| Measurement | Value |
|---|---|
| Invalid PPU accesses | **0** in 3,720 sampled frames |
| PPU accesses counted in total | 206,351 |
| Missed frame deadlines | **0** |
| Unexpected resets | **0** |
| Engine errors (`demo_errors`) | **0** |
| Bank shadow drift | **0** |
| Scroll drift after a scene load | **0** |
| Uniform (blank) screens | **0** |
| Distinct screen fingerprints | 3 |
| Mutating emulator calls | **0** (authentic execution) |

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

| | Diagnostic (worst non-overload workload) | Production (steady state) |
|---|---|---|
| VRAM bytes/frame | 56 | **0.00** |
| vblank-critical cycles | 1,917 of 2,273 (84%) | fixed NMI cost only |
| Main-thread slack | 1,130 iterations | **2,065 iterations** |

The production runtime is cheaper because it does less: M1-A has a fixed
viewport, no player, no collision and no scrolling. **That headroom is the
budget M1-B and M1-C will spend**, and quoting the diagnostic's 1,917 cycles as
the production budget — which §14 explicitly warns against — would have
understated the available room by a wide margin.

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
* **Sprites.** M1-A renders none, so no OAM cost is included in the steady-state
  figure.
* **Audio playback.** The APU driver is initialised and ticked but plays
  nothing, so `apu_tick`'s note-boundary cost (up to ~300 cycles) is not in the
  steady-state measurement.
