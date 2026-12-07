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
| Cost ceiling | none — no vblank involved | the queue budget, **84 bytes** (§4) |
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
against the queue budget. The two are reported separately rather than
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
assumed to be still 96 with a sprite on screen.

**That re-derivation has since been done — §4.** It gave 84 bytes, and the
measured fixed charge is 671 cycles rather than the 513 estimated here, because
OAM DMA is not the only fixed cost in the window. The projection flagged in this
paragraph was right to flag it and wrong in its arithmetic; §4.5 says how.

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

* **per-frame VRAM traffic stays at zero** against the queue budget, because
  this work is in forced blank and not in vblank;
* **no frame deadline is missed**, because the frame scheduler knows rendering
  is off.

If M1-C's incremental updates need the per-row cost lower, the attribute byte
index is the thing to carry incrementally instead of recomputing it from
`rend_row` and `rend_col` for every metatile.

---

## 4. The budget — re-derived by measurement (M1-C)

**`Q_BUDGET_WORLD` is 84 bytes.** The production ROM does **not** use the
diagnostic ROM's `Q_BUDGET_BYTES` of 96. Assignment 007 §13 required the figure
be re-derived rather than inherited, and it was, by measurement.

Evidence class: **emulation-verified** (the verification emulator, cycle
counts). Not physically verified.

### 4.1 What interval has to fit, and the mistake made first

The NMI handler's **last PPU register write is the second `PPUSCROLL` store**.
After it, `input_poll`, `apu_tick` and the frame counters run, and they touch no
PPU register — so they may legitimately continue once rendering has resumed.
They need only finish before the next NMI, 29,780 cycles away.

**The first attempt timed the whole handler and reached a false conclusion.**
Whole-handler cost is `1,276 + 15.9 × queue_bytes` cycles, which at the measured
peak of 59 bytes is 2,217 of the 2,273 available — an apparent margin of 56
cycles, and at an earlier revision an apparent *overrun* of 174. Both readings
were artifacts of timing an interval about 610 cycles longer than the one that
must fit inside the vertical blank. This is recorded because the wrong interval
is the easy mistake to make here, and acting on it cost a schedule change to the
attribute streamer that was later reverted for buying nothing.

### 4.2 The measured cost model

Superseded by a better one. The first model was linear in *queue bytes*:
`671 + 15.88 × queue_bytes`. It fits the workloads the streamer happens to
produce, and it cannot answer "what does the worst permitted workload cost",
because two workloads of the same byte count differ by their **command count**.

Assignment 007-C §3 asked for the permitted extremes to be exercised directly.
They were, by installing crafted command streams in the queue and timing the
resulting NMI:

```
vblank-critical cycles = 667 + 61.6 × commands + 16.13 × payload_bytes
```

| Workload | cmds | payload | predicted | **measured** | Δ |
|---|--:|--:|--:|--:|--:|
| empty queue (fixed cost) | 0 | 0 | 667 | **667** | 0 |
| 59 B contiguous | 1 | 55 | 1,616 | **1,620** | +4 |
| 74 B contiguous | 1 | 70 | 1,858 | **1,860** | +2 |
| 79 B contiguous — the stability peak | 1 | 75 | 1,939 | **1,940** | +1 |
| 84 B contiguous | 1 | 80 | 2,019 | **2,019** | 0 |
| 84 B worst real column (2 tile runs + 9 attribute bytes) | 11 | 40 | 1,990 | **1,993** | +3 |
| 48 B worst real row (1 tile run + 1 attribute run) | 2 | 40 | 1,435 | **1,440** | +5 |
| 80 B maximally fragmented (16 one-byte commands) | 16 | 16 | 1,911 | **1,911** | 0 |

Every real workload is predicted within 5 cycles, so the two coefficients are a
measurement and not a curve fit.

**A command costs 61.6 cycles and a payload byte 16.13.** The fixed 667
includes the OAM DMA, which the verification emulator charges at 513 or 514
cycles (`tools/nesemu/nes.py:417`).

#### Fragmentation is expensive per payload byte and *cheap* per queue byte

This corrects a claim in `docs/decisions/0003` §11 and in an earlier comment of
mine, both of which asserted that fragmented transfers are the worst case.
Both things are true and they are easy to confuse:

* **For a fixed payload**, fragmentation is costly. A column's 9 attribute
  bytes as 9 commands cost `9 × 61.6 = 554` cycles of overhead where one
  command would cost 62. That is why grouping the quadrant fields into whole
  bytes mattered.
* **For a fixed queue-byte budget**, fragmentation is *cheaper*. A command's
  4 header bytes buy 61.6 cycles (15.4 per queue byte) while a payload byte
  costs 16.13. So the most expensive thing 84 queue bytes can buy is **one
  command with 80 bytes of payload**, measured at 2,019 cycles — more than the
  real column (1,993) and more than maximal fragmentation (1,911).

The worst case inside the budget is therefore contiguous, not fragmented.

### 4.3 The ceiling, the budget, and the margin

| | Cycles |
|---|--:|
| NTSC vertical blank | 2,273 |
| **Measured** NMI sequence | **7** |
| Up to, for an in-flight instruction to retire before the NMI is taken | 6 |
| Worst-case interrupt entry charged | **13** |

The 7 is measured (12 samples, all 7). The additional 0–6 is a hardware
property of where the vertical blank falls relative to an instruction boundary
and is not observable as a single number here, so the worst case is charged.

**OAM DMA alignment: both costs occur.** Over 40 consecutive frames the charge
was 517 cycles on 26 and 518 on 14 — the modelled 513/514 plus the 4 cycles of
the `sta OAMDMA` instruction. The odd alignment is not hypothetical; it happens
about a third of the time.

| Occupancy | Shape | Cycles | + entry | % of vblank | Margin | Class |
|---|---|--:|--:|--:|--:|---|
| **48 B** | the **accepted final build's** 1,400-frame peak | 1,441 | 1,454 | **64.0%** | 819 (36.0%) | measured |
| **69 B** | the accepted final build's **36,230-frame** peak | — | — | — | — | **not separately measured**; bounded above by the 84-byte row |
| **84 B** | the budget bound, worst shape | 2,020 | 2,033 | **89.4%** | 240 (10.6%) | calculated bound |
| *59 B* | *superseded* — 1,600-frame peak at 007-B | *1,609* | *1,622* | *71.4%* | *651* | *measured* |
| *79 B* | *superseded* — 36,230-frame peak at **007-C** | *1,940* | *1,953* | *85.9%* | *320* | *measured* |

**Cite 1,454 cycles, 64.0%, as the worst measured vblank-critical cost of the
accepted build.** The 1,441 is entry-to-last-PPU-write per `CLAUDE.md`
invariant 5; the 13 added is the worst-case interrupt entry derived above.

**Why it fell.** The 007-D..F visibility-weighted ownership policy rewrites the
contested quadrant only when ownership actually changes, where the superseded
schedule rewrote it once per 8-pixel step unconditionally. That took attribute
bytes off the worst lines: the queue peak dropped from 79 bytes to **48** over
the 1,400-frame route and **69** over the 36,230-frame run.

**The 69-byte row is deliberately empty.** The long run reports the queue peak,
not a cycle count, and no 69-byte line was timed directly on the accepted
build. Do not interpolate one: the cost depends on the line's shape as well as
its length (§4.2). What can be said is that 69 bytes cannot cost more than the
84-byte bound, so **89.4% stands as the worst case and 10.6% as the floor on
margin.**

Two superseded claims are kept deliberately, because each was wrong in a way
worth remembering. **The 70.7% figure once recorded here described the 59-byte
occupancy and was presented as the engine's worst case**; it was not. And
**the 007-C peak rose from 74 to 79 bytes when that assignment's seam
corrections changed which palettes a crossing writes** — a presentation fix
moving a timing number, which is the kind of coupling that goes unnoticed. The
final policy moved it back down, for the same reason in reverse.

Every byte figure here is the *contiguous* cost, measured directly. §4.2 shows
contiguous is the most expensive shape for a given byte count, so each is an
upper bound on any real line of that length.

#### The budget stays at 84

007-C §3 asks that it be preserved only if the evidence supports it. It does:
the worst workload 84 queue bytes can express costs 2,032 cycles including
worst-case interrupt entry, leaving **241 cycles (10.6%)**. The budget admits
every line the streamer can produce, and no line it cannot.

#### Margin against DMC interference

**Measured: zero.** `dmc_fetches` is 0 after boot and after 120 frames of
walking. `apu_init` writes `$4015 = 0` and the enable mask only ever touches
the pulse, triangle and noise channels, so the DMC never fetches and
`CLAUDE.md` invariant 7 holds.

**Extrapolated** (clearly labelled, because the condition does not occur): at
the fastest NTSC DMC rate, one fetch per 54 CPU cycles, a 2,019-cycle window
would take about 37 fetches at 4 cycles each, plus 2 extra for each of the ~9
landing inside the OAM DMA — about **166 cycles**. The 241-cycle margin at the
budget bound absorbs that with roughly 75 cycles left. So enabling the DMC
would not by itself break the budget, but it would reduce the margin to about
3%, and nothing here qualifies audio.

### 4.4 How it is enforced

A budget that is only a comment is not a budget. Every append the streamer makes
goes through **`stream_queue_bytes`**, which refuses any command that would
carry `ppubuf_len` past `Q_BUDGET_WORLD` (84) and counts the refusal in
`str_overflow`. Nothing in the production ROM calls `queue_write_bytes`
directly. A refused command is refused **whole** — never truncated — because a
partially applied tile run leaves a torn column that no later crossing repairs.

The queue's own 256-byte capacity protects nothing: it is more than three times
what the vertical blank can drain.

Assembly-time assertions in `world.inc` tie the budget to the derivation, so a
change to the column length, the header size or the nametable row count that
made a line no longer fit would fail the build rather than the display:

```
.assert Q_WORST_COLUMN <= Q_BUDGET_WORLD   ; 84 <= 84
.assert Q_WORST_ROW    <= Q_BUDGET_WORLD   ; 48 <= 84
.assert Q_BUDGET_WORLD <= 100              ; the measured ceiling
```

Five tests in `EmulatedProductionVblankBudget`:

| Test | Proves |
|---|---|
| `…interval_fits_with_a_documented_margin` | the worst measured frame fits, with ≥10% of the vblank spare |
| `…cost_model_still_predicts_the_budget` | the 671 and the 15.88 still hold, so the derivation is still valid — not merely that nothing has overrun yet |
| `…never_exceeds_the_budget_while_exploring` | `str_qpeak` ≤ 80 and no refusals during ordinary travel |
| `…gate_refuses_rather_than_exceeding_the_budget` | the gate accepts a command that exactly fills the budget and refuses one byte more, without modifying the queue |
| `…refused_command_is_counted_not_silently_dropped` | a refusal reaches `str_overflow` |

**Both enforcement tests were confirmed to fail when the gate is bypassed** (a
`jmp queue_write_bytes` inserted ahead of the check, built, run, reverted).
Per the rule in `CLAUDE.md` §5, a budget test that cannot fail is not a budget
test.

### 4.4a The OTHER budget — the main thread's frame

§4 so far is about the **vertical blank**, which is what §13 asked for. The
budget that M1-C actually violated is a different one: **the main thread's
29,780 cycles between NMIs.**

Streaming's expensive work — decoding 31 tile rows, merging 16 attribute
quadrants, preparing up to 10 queue commands — all happens on the main thread,
by design (§10 requires it, and `CLAUDE.md` invariants 3 and 4 depend on it).
None of it is in the vertical blank. So a line can sit comfortably inside the
84-byte VRAM budget and still overrun the frame.

**Measured with the ROM's own instrumentation.** `spare_lo`/`spare_hi` is the
idle count the main thread accumulates spinning in `wait_frame`, latched by the
NMI each frame. It is the right unit because it measures what is left, not what
was used.

007-C §3 asks that worst-case main-thread costs be documented **separately**
from vertical-blank costs. They are different budgets with different units and
different failure modes, and conflating them is what hid the overruns:

| | Vertical blank | Main thread |
|---|---|---|
| Budget | 2,273 cycles | 29,780 cycles between NMIs |
| Spent by | `queue_flush` and the register writes | decoding, attribute merging, queue preparation |
| Unit | cycles, measured directly | `spare` spin iterations, latched per frame |
| Failure | a PPU write lands during rendering | a missed frame deadline |
| Worst case | **89.4%** at the budget bound | **60%** of slack on a column crossing |

Measured before the fixes:

| Frame class | n | min spare | median | Interpretation |
|---|--:|--:|--:|---|
| idle | 1,255 | 1,347 | 1,835 | the full slack |
| row crossing | 68 | 259 | 326 | ~82% consumed |
| **column crossing** | 107 | **0** | 829 | **the entire slack, at worst** |

And after, on the ROM as shipped (1,400 frames, all four directions):

| Frame class | n | min spare | median | Worst consumption |
|---|--:|--:|--:|--:|
| idle | 1,255 | 1,346 | 1,835 | — |
| row crossing | 68 | **258** | 325 | 86% |
| column crossing | 107 | **745** | 835 | **60%** |

A row crossing leaves less slack than a column one, which looks wrong and is
not: the row path is cheap in the vertical blank (48 bytes) and comparatively
expensive on the main thread, because 32 tiles of a row cost one map row-table
lookup each with no metatile cache to amortise them. Neither is near zero, and
neither misses a deadline.

A column crossing cost 14,500–22,100 cycles of `stream_update` alone, profiled
as roughly 6,700 staging, 5,400 attributes and 800 in the queue copy — **no
single hotspot**, which is why micro-optimisation was not the answer.

**Two scheduling defects, both found here and neither visible in shorter runs:**

| Defect | Rate | Why it was fatal |
|---|---|---|
| A frame serviced **both** axes | 2 in 3,000 | 84 + 48 = **132 queue bytes** against 84, and ~30,000 cycles against 29,780 |
| A frame appended after a **missed deadline** | 36 in 36,230 | the NMI gates `queue_flush` on `nmi_ready`, so the stale line stayed in the queue and the next crossing's append was refused |

Both are now **prevented** rather than counted: a column crossing returns
without testing the vertical axis, and `stream_update` returns immediately if
`ppubuf_len` is non-zero. Each costs one frame of streaming latency, which the
cursors absorb because they are compared rather than counted, and at one pixel
per frame there are eight frames between crossings.

| After the fix, **36,230 frames** (10:02 emulated) | at 007-C | **accepted final build** |
|---|---|---|
| missed deadlines | **0** (was 36) | **0** |
| updates refused | **0** (was 48) | **0** |
| queue peak | 74 bytes of 84 → 79 after the §4 seam corrections | **69** bytes of 84 |
| tile columns / rows streamed | 1,692 / 1,526 | 1,692 / 1,526 |
| attribute bytes queued / skipped | 14,981 / 12,455 | fewer queued — the final policy writes the quadrant only on a change of ownership |
| direction changes | 451 | 451 |
| **min spare on a column frame** | **685** (was 0) — 37% of the idle slack | **38%** of the idle slack |
| camera, final vs limits | (393, 704) against (768, 720) | (393, 704) against (768, 720) |
| palette and tile oracles after the run | clean |

`EmulatedWorldStability`, Assignment 007 §17's floor of 36,200 frames.

**Why a refusal mattered so much.** `attr_mirror` records an attribute byte as
sent the moment it is queued, so a refused attribute write is never retried:
skip-if-unchanged actively declines to repair it. The mechanism that makes
streaming cheap is the one that makes a dropped write permanent. **Counting a
refusal is not handling it** — the budget gate told us it happened, and it took
ten emulated minutes to show that what happened was unrecoverable.

### 4.4b What is still true, and what is not qualified

* The vertical blank is **not** the binding constraint: **64.0%** at the
  accepted build's worst measured line and **89.4%** at the 84-byte bound
  (85.9% at the superseded 007-C peak of 79 bytes), all
  including worst-case interrupt entry.
* The **main thread** is the binding constraint, at **60%** of the idle slack
  on a worst-case column crossing and **86%** on a row crossing.
* **Only 1 px/frame is qualified.** At 2 px/frame a line is needed every 4
  frames rather than every 8, so the one-frame deferrals above have half the
  room to absorb. Nothing here qualifies the faster configurations
  `world.inc` documents — `MAP_STREAMING.md` §5 says so plainly.
* There is **no headroom analysis for a second entity, NPCs or animated
  terrain**, all of which would take main-thread time on the same frames.
  §12 forbids claiming unimplemented features have been timing-qualified.

### 4.5 What the M1-B projection in this section got wrong

The superseded §4 projected that a column plus its attribute strip would cost 38
bytes and that a column **and** row together with both strips would cost 94,
fitting 96 "just". Three errors, all in the optimistic direction:

* it counted **payload bytes only**, ignoring the 4-byte command header — and
  for a column's 8 attribute bytes the headers cost 32 bytes, more than the
  payload;
* it assumed a column is **one** command; it is up to two, because of the
  nametable boundary;
* it budgeted for **diagonal movement**, which this engine does not have — the
  player moves on one axis at a time, so a column and a row never stream in the
  same frame. That error was conservative, and it is the only reason the
  optimistic arithmetic happened to land inside the real ceiling.

Net: the true worst case is 84 bytes where 38 was projected, and the real
constraint turned out to be the 671-cycle fixed charge rather than the byte
count at all.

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
