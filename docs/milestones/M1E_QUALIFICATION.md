# M1-E — animated terrain: final qualification

Assignment 014-B. Baseline `c06555e`. The design is `M1E_INVESTIGATION.md`
(Outcome B), the prototype `M1E_REPORT.md`, the boundary defect
`M1EA_INVESTIGATION.md` and its correction `M1EA_REPORT.md`.

| | |
|---|---|
| **production ROM** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| runtime bytes | **identical to the owner-accepted corrected ROM** — §11's condition is met, so **no additional owner playtest is required** |
| diagnostic ROM | `1d8f972237f87475fe5caff01048f33a170081b29e62ef9f343862be45e842de` |
| gate | **769 / 769**, zero failures, errors, skips, missing, duplicated or unexpected |
| authentic Mesen | **41 items, 1,801 checks, 0 items failed** |
| determinism | **both targets byte-identical** across a complete second build |

**One real failure was found by the full Mesen qualification and fixed** — §9b.
**The rendered tearing criterion is replaced by instruction-level mapper timing
qualification under an explicit architectural exception** — §6, authorised by
014-C §2.

---

## 1. Acceptance records

### Owner artistic acceptance — Candidate B

| item | result |
|---|---|
| water animation looks natural | **PASS** |
| animation cadence feels appropriate | **PASS** |
| water movement is not distracting | **PASS** |
| shoreline appearance is preserved | **PASS** |
| scrolling remains visually smooth | **PASS** |
| map transitions remain correct | **PASS** |
| no graphical corruption or tearing observed | **FAIL → resolved**, see below |

Executive observation, recorded verbatim: *"I noticed a graphical issue. When I
walk across then bridge facing right, the roughly 7 paces past the bridge where
the scroll ends, the left edge of the screen, which is a vertical strip of
water, turns green"*.

**Candidate B is artistically approved: four frames, sixteen game frames
between changes.**

### Camera boundary acceptance — M1-E-A retest

| item | result |
|---|---|
| original green water-strip defect eliminated | **PASS** |
| water correct while stationary at the eastern boundary | **PASS** |
| vertical movement along the boundary produces no corruption | **PASS** |
| leaving and re-entering the boundary produces no corruption | **PASS** |
| Candidate B animation remains visually satisfactory | **PASS** |
| no new graphical defects observed | **PASS** |

**Executive observations: none.** The boundary correction is accepted and the
owner-accepted ROM is `2e14dbc3…`, preserved.

**The defect was never caused by animated water.** It was identical on the
accepted M1-D.5 ROM `e21ebecf…` and on the M1-E static baseline, and M1-D.5's
river crossing is what made a latent M1-C streaming state reachable.

---

## 2. Production design lock

Locked by §2. **No further artistic exploration is authorised.**

| | locked value |
|---|---|
| animation frames | **4** |
| game frames between changes | **16** |
| water artwork | the approved tiles — each row rotated left by the frame's offset, sequence 0, 1, 2, 1 |
| CHR bank sequence | **0, 8, 10, 12** — units 0-1, 8-9, 10-11, 12-13 |
| runtime | `water_tick`, `water_init`, one write to MMC3 R0 |
| animation phase | derived from `frame_count`; **no stored phase** |
| boundary correction | the `stream_column` out-of-map guard |
| additional persistent RAM | **zero** |
| additional VRAM queue consumption | **zero** |

Pinned in code and tests: `HostWaterAnimation` asserts the bank sequence is
`(0, 8, 10, 12)` **and that it is not an arithmetic progression**, so if it
ever becomes one the comment explaining why the runtime indexes a table fails
with it. `WATER_FRAMES`, `WATER_PERIOD` and the animated tile indices are
generated from the authored tileset and reconciled against three Mesen data
files by one host test.

---

## 3. Binding production workload — forced coincidence

§3 is correct that the previous figure did not bound the coincidence: the
single-run worst frame was not an animation frame.

**The animation phase is a pure function of `frame_count`, so inserting k idle
frames before the measured route shifts the alignment.** Sixteen offsets cover
the period. **This is AUTHENTIC** — controller input and idle frames only;
nothing is written to emulated memory, no state is injected, no save state is
loaded. §3 asks for authentic and instrumented work to be distinguished, and
**no instrumented phase alignment was used anywhere in this qualification.**

### The sweep, `tools/measure_interact_coincidence.py --phase-offset k`

| offset | worst idle | margin | | offset | worst idle | margin |
|--:|--:|--:|---|--:|--:|--:|
| 0 | 4,742 | +242 | | 8 | 4,745 | +245 |
| 1 | 4,742 | +242 | | 9 | 4,742 | +242 |
| 2 | 4,723 | +223 | | **10** | **4,644** | **+144** |
| 3 | 4,709 | +209 | | 11 | 4,664 | +164 |
| 4 | 4,742 | +242 | | 12 | 4,829 | +329 |
| 5 | 4,742 | +242 | | 13 | 4,826 | +326 |
| 6 | 4,751 | +251 | | 14 | 4,835 | +335 |
| 7 | 4,745 | +245 | | 15 | 4,826 | +326 |

| | |
|---|--:|
| **worst alignment — the minimum across the measured phase-sweep workloads** | **4,644 cycles, +144** |
| best alignment | 4,835, +335 |
| spread across the period | **191 cycles** |
| overruns, in all sixteen runs | **0** |
| missed deadlines, in all sixteen runs | **0** |

**The gap between the single-run 4,742 and the swept 4,644 is 98 cycles,
and that is all that is claimed.** It is *consistent with* the separately
measured animation-frame cost, but **the precise incremental animation cost of
that frame has NOT been established** — the two figures are minima from
different runs over different frames, and 014-C §4 is explicit that comparing
minima across runs does not establish one. **4,644 is the minimum across the
measured phase-sweep workloads**, which is what it is being preserved as; it is
not an exhaustive worst case and it is not an animation delta.

### A second route covering §3's remaining items

`tools/measure_forced_coincidence.py`, 16 offsets, **8,960 instrumented
frames**, every frame classified:

| condition §3 names | covered by |
|---|---|
| horizontal column streaming | `COLUMN` classes, 109+ frames |
| vertical row streaming | `ROW` classes |
| attribute ownership changes | inherent to horizontal scrolling |
| NPC movement decisions | `npc` tag, 1,936+ frames |
| collision queries | `coll` tag, confirmed by `occ_queries` advancing |
| buffered interaction dispatch | `DISPATCH` tag |
| camera-boundary arrival and reversal | the eastern clamp leg |

| | |
|---|--:|
| frames measured | **8,960** |
| animation-update frames | 560 |
| animation + streaming coincidences | 48 |
| worst animation + streaming frame | **6,072, +1,572** |
| worst frame of any class | 5,700, +1,200 |
| peak VRAM queue | 48 of 84 |
| overruns | 0 |

**This route does not reproduce the 4,644 condition** — its worst frame is
5,700 — so it broadens the coverage rather than tightening the bound. Both are
reported because neither alone answers §3.

**A defect of mine, found by its own output.** The first version of this route
*held* A for each leg and recorded **zero dispatch frames across 8,960
measured frames**: `pad1_new` is edge-triggered, so a held button produces one
press and then nothing. A is now pulsed.

**And a hypothesis I nearly recorded as fact.** When offsets 0 and 1 produced
the identical worst frame I began to write that a whole-route delay cannot
shift the relative phase, because the streamer's period follows camera
movement and both start together. **Offset 2 disproved it before I committed
the claim** (4,723), so the tool now states the observation instead of the
theory, and a mid-route pause — which advances `frame_count` with the camera
stopped — is available as a second, independent lever.

---

## 4. Synthetic workload qualification

§4 is explicit that a reservation must not be declared unaffected because NPC
behaviour has not changed. Each workload was re-measured with Candidate B and
the boundary correction active, **ordinary and animation-update frames
separately**, across 16 authentic phase offsets — **2,880 instrumented frames
per workload**, on map 4, with the approved populations selected through the
ROM's own gesture.

| workload | reservation | worst ORDINARY | worst ANIMATION | **margin** |
|---|--:|--:|--:|--:|
| state 0, "player only" | 4,500 | 8,711 | **8,638** | **+4,138** |
| state 1, "+2 NPCs" | 4,500 | 7,454 | **7,381** | **+2,881** |
| state 9, "8 active / 3 rendered, moving" | **3,750** | 5,050 | **4,602** | **+852** |

**The animation frame is the binding frame in every one of the three**, which
is the forcing working rather than a coincidence: 22 animation + streaming
frames occurred per workload.

| | |
|---|--:|
| peak VRAM queue, all workloads | **48 of 84** |
| overruns | **0** |
| missed deadlines | **0** |

**The 448-cycle gap in state 9 is not the animation's cost.** The worst
ordinary frame (5,050) and the worst animation frame (4,602) are different
frames, at different offsets, in different classes — `ROW+npc` against
`WATER+ROW+npc`. Reporting the difference as an incremental cost is exactly
what §3 forbids.

**No benchmark expectation was weakened and no population was reduced.** The
three 36,230-frame stability runs are part of the gate and passed unmodified.

---

## 5. Vblank qualification — instruction-level, swept, and tighter than before

§2 of 014-C authorises **replacing the rendered tearing acceptance criterion
with this measurement, as an explicit architectural exception** — see §6. So
this is the operative gate, and `tools/measure_water_vblank.py` is built to
fail rather than to reassure: it returns a failure on **any** rendering-enabled
write outside vblank **and** on observing no animation updates at all, because
a sweep that never animated would otherwise report "no violations" while
proving nothing.

| | |
|---|--:|
| vblank window | cycles 27,394–29,670 — **2,276 cycles** |
| NMI handler | `$E0B6`, read from the vector in the PRG image |
| phase offsets per workload | **16**, authentic — idle frames only |
| **animation-update writes observed** | **1,308** |
| with rendering **enabled** | **1,308** |
| **inside vblank** | **1,308 of 1,308** |
| **rendering-enabled writes outside vblank** | **0** |
| forced-blank initialization writes in these routes | 0 — see below |

### Per workload, with the minimum attributed

| workload | writes | in vblank | **min remaining vblank** | at that write |
|---|--:|--:|--:|---|
| production: overworld, held movement, crossing, clamp, pulsed A | 734 | 734 | **113** | row streaming, phase 2, bank 10, **queue 48 bytes** |
| synthetic state 0, "player only" | 184 | 184 | 115 | south, phase 0, bank 0, queue 48 |
| synthetic state 1, "+2 NPCs" | 191 | 191 | 113 | south, phase 1, bank 8, queue 48 |
| **synthetic state 9, "8 active / 3 rendered, moving"** | 199 | 199 | **111** | south, phase 0, bank 0, **queue 48** |

**The minimum remaining vblank is 111 cycles, and in every workload it
coincides with the heaviest vertical blank** — the preceding NMI having
consumed **48 of the 84 queue bytes**, which is a row stream. The queue figure
is sampled at NMI *entry*, so each write is attributed to the vblank workload
that actually preceded it rather than to an average.

**Vblank safety is not inferred from frame headroom**, which §3 forbids: total
idle cycles say nothing about where in a frame a write landed. Only the
frame-cycle position is used.

### The 883-cycle figure is superseded, and it was under-sampled

> **M1-E's report gave the margin as 883–900 cycles, and 014-B §5 had already
> corrected a double-subtraction in how it was read.** Both of those still
> stand for the workload they came from — an eastward walk — but **that
> workload never produced a write following a row-streaming vertical blank.**
> With row streaming the NMI drains 48 queue bytes and finishes far later, and
> the write lands correspondingly later.
>
> **The margin of record is 111 cycles.** 883 described a light NMI, not the
> worst one.

The earlier correction's substance is unchanged and still matters: the margin
is recorded **at** the write, so the animation routine's cost is already spent
by then and **must not be subtracted from it again**.

### Forced-blank initialization, treated separately

`water_init` writes R0 inside `world_configure_banks`, during forced blank with
`PPUCTRL_NMI` cleared, so **no vblank constraint applies to it** and the tool
counts such writes in their own bucket from the PPUMASK **register** rather
than its shadow. The measured routes contain no scene load, so the bucket is
empty here; `water_init`'s own cost — **80 cycles, 86 with the `jsr`** — is
measured separately by `tools/measure_water.py`.

### The negative control still fails, as §3 requires

`tools/break_water_timing.py`, which moves the call above `jsr wait_frame`:

| | shipped build | mistimed control |
|---|--:|--:|
| rendering-enabled writes outside vblank | **0** | **160 of 160** |
| exit code | **0** | **1** |
| reported scanlines | — | ~30, ~50, ~54, ~55, ~58 |

### Mandatory requalification

**A main-thread CHR update is safe only while the complete applicable NMI
workload leaves enough vertical blank, and the budget is 111 cycles.** §5 of
014-C is explicit that this is **the current timing margin, not an
unconditional allowance for future features.** An audio driver is the obvious
claimant and 111 cycles is not much. Any material change to NMI duration
requires re-running `tools/measure_water_vblank.py`; §10 lists the full trigger
set.

## 6. Rendered-frame tearing — an ARCHITECTURAL EXCEPTION, not a pass

**014-C §2 authorises replacing the rendered tearing acceptance criterion with
the instruction-level mapper timing qualification of §5.** It is recorded here
as an **explicit architectural exception** and **not** as a successful
rendered tearing test.

### The method was built as specified, and it does not discriminate

`tools/container/harness/qualify_world_tear.lua`, authentic, **9 checks**:

| §6 step (014-B) | implementation |
|---|---|
| settled reference frames per approved pattern | captured at mid-period, one per bank, deduplicated — **3 distinct, matching the authored `distinct_patterns`** |
| independently established coordinates | screen x 8–31, y 40–199, **asserted** against `cam_shown` to be world metatile columns 16–17 from row 2 |
| sprites, camera and other motion excluded | camera at **both** clamps so it cannot move; the player's OAM position **asserted** outside the region |
| compare each frame against the settled states | all **64 frames** of a full cycle, whole-region, 3,864 pixels each |
| detect a mixture of incompatible states | a frame matching **no** reference is torn |

**On the shipped build: all 64 frames match exactly one settled reference.**
The check is not vacuous — it captures three real references and performs 64
whole-region comparisons.

**On the mistimed control: all 64 frames also match exactly one reference**,
and the screenshot CRC is **byte-identical** between the two builds. The
control's precondition is verified: **0 of 25 writes inside vblank**, positions
at **frame cycle 3,741–19,259 → scanline 33–169**, inside the region's
scanlines 40–199.

**Four rendered-frame methods have now been tried and all four passed on the
broken build**: whether the water changed between step frames; whether a step
frame disagreed with its successor; a count of surface changes per cycle; and
this whole-region comparison against settled references.

### What is and is not established

**The reason the mistimed build produces indistinguishable rendered output
remains UNKNOWN**, and 014-C §2 is explicit that **no Mesen rendering defect
or limitation may be claimed as conclusively established.** This report claims
none. Two causes are conceivable — the exposed frame buffer may not carry
per-scanline CHR state, or the mapper's CHR mapping may not take effect
mid-frame for background fetches in this configuration — and **nothing here
distinguishes them.** **No further investigation into emulator rendering
internals is authorised for this milestone.**

### Disposition

| | |
|---|---|
| acceptance criterion | **instruction-level mapper timing qualification** — §5 |
| recorded as | an **explicit architectural exception** |
| rendered tearing test | **not claimed as passed** |
| the spatial comparison | **retained as supplementary regression coverage** — it is correct, non-vacuous, and will catch a tear the moment one is rendered. Its own comment forbids reading a pass as a tear-free guarantee |
| production animation timing | **not modified to accommodate a test** |

## 7. Camera boundary regression

All M1-E-A verification retained and passing.

| §7 requirement | evidence |
|---|---|
| zero incorrect visible palette regions at aligned boundaries | `EmulatedClampedCameraPalettes`, **7 tests**; 18 boundary conditions all 0 |
| zero incorrect visible tile indices | the tile oracle, 0 at every condition |
| the approved four-pixel horizontal seam bound | unchanged — the guard fires only when the streamed column is off the map, so no unclamped phase is touched; `EmulatedWorldAttributePalettes` and `EmulatedWorldNametableTiles` pass unmodified |
| correct westward recovery and repeated entry | covered, emulated and in Mesen `world-clamp` |
| vertical streaming at the eastern clamp | measured: **29 row streams while clamped**, 15,638–17,146 cycles |
| the existing eight-pixel background mask | unchanged |
| no speculative vertical change | **none made.** `stream_row`'s analogous hazard is inspected, measured as having no reachable consequence, and left alone |

Negative control `tools/break_clamp_guard.py`: **5 of 7 clamped tests fail**
and **7 Mesen `world-clamp` checks fail**, while the unclamped oracles still
pass — the discriminating half.

---

## 8. Resource ledger

| resource | contract | measured | status |
|---|--:|--:|---|
| **internal RAM available** | ≥ 512 protected | **547 bytes** | **held, 35-byte margin** |
| ZEROPAGE / BSS | — | 166 / 567 | unchanged since M1-D.4 |
| new persistent RAM for M1-E | 0 | **0** | held |
| **VRAM queue** | 84 bytes | **peak 48** | held |
| refused required VRAM operations | 0 | **0** | held |
| **production workload** | 4,500 cycles | **4,644 (+144)** | held |
| **8-active / 3-rendered synthetic** | 3,750 cycles | **4,602 (+852)** | held |
| **two-NPC synthetic** | 4,500 cycles | **7,381 (+2,881)** | held |
| player-only synthetic | 4,500 cycles | 8,638 (+4,138) | held |
| missed deadlines | 0 | **0** | held |
| frame overruns | 0 | **0** | held |
| PRG ROM used | 512 KiB capacity | **16,241 bytes** linked | unchanged capacity |
| of which compiled resources | — | RESTILE 119, RESSPR 16, RESMAP 6,351 | unchanged |
| **CHR ROM** | 256 KiB, mode 0 | **5 of 256 units carry data** — 0, 4, 8, 10, 12 | 6 KiB added for animation |
| MMC3 ownership | NMI writes no MMC3 register | unchanged | **invariant 3 intact** |

### Per-frame costs, measured

| | cycles |
|---|--:|
| `water_tick`, ordinary frame, entry to return | **14** (20 with the caller's `jsr`) |
| `water_tick`, animation frame | **92** (98 with the `jsr`) |
| amortised over 400 consecutive frames | **18.9 excluding the caller's `jsr`, ≈ 24.9 including it** |
| `water_init`, once per scene load, in forced blank | **80** (86 with the `jsr`) |
| `stream_column`, skipped boundary crossing | **284** |
| `stream_column`, in-map horizontal crossing | 15,442 mean |

---

## 9. Authoritative final qualification

| | result |
|---|---|
| **full reconciled parallel gate** | **769 / 769 passed** |
| failures / errors / skips | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| expected failures / unexpected successes | 0 / 0 |
| wall clock | 1,333 s, 4 workers |
| artifacts after the run | **unchanged** |
| **authentic Mesen qualification** | **41 items, 1,801 checks, 0 items failed** |
| M1-E items | water **22**, visibility **24**, tear **9**, clamp **21**, stress **24** |
| **sustained stability runs** | the three 36,230-frame runs, inside the gate, **passed** |
| `world-stress` | 109,000 frames ≈ 30 emulated minutes, **24 checks, 0 failed**. Its bank observations are **sampled** — periodic shadow samples plus the end-of-run state — and are **not** an exhaustive record of every mapper write |
| **production ROM validation** | passed |
| **diagnostic ROM validation** | passed |
| **determinism, production** | `nes`, `prg`, `chr` **byte-identical** |
| **determinism, diagnostic** | `nes`, `prg`, `chr` **byte-identical** |

### 9b. The one real failure, and what it was

**The first full Mesen run failed `world-stress`** — 23 checks, 2 failed:

```
FAIL the resource bank shadow never drifted (got 24, want 0)
FAIL the bank shadow matches its initial value at the end of the run
     (got 12,2,4,5,6,7,0,1, want 0,2,4,5,6,7,0,1)
```

**R0 ended at 12, which is an approved animation bank, after 24 drift
events.** The check required the whole eight-register MMC3 shadow to equal its
initial value, and it was written when R0 was a constant. Animated water
changes R0 by design — §2 locks the sequence.

**The replacement is stricter, not weaker:**

| | contract |
|---|---|
| R1 – R7 | **must never drift at all** — the resource and sprite banks, which is the fault this check exists to catch |
| R0 | must be one of the banks the **asset compiler** approved, read from the generated `WATER_PLAN` rather than written into the harness. **Sampled**, like the drift count: the harness samples the shadow periodically and at the end of the run, so it bounds observed states rather than certifying every write |
| static build | `WATER_PLAN.banks` is empty, so the only permitted value is the initial one — **exactly the original check** |

23 checks with 2 failures became **24 checks with none**. The plan file is
generated from the same single pass as the water and tear plans, and one host
test reconciles all three copies, so two harnesses cannot disagree about the
approved banks.

### Historical artifact integrity

| | |
|---|---|
| `evidence/owner-validation/`, `release/`, `release-demo/` | **untouched since M1-D.5's closure** — verified by diff |
| `evidence/m1e-candidates/` | four ROMs, **`sha256sum -c` all OK** |
| M1-D.1 `97597124…`, M1-D.3 `2f493433…`, M1-D.4 `9b64132f…`, M1-D.5 `e21ebecf…` | preserved |
| **every M1-E source change** | confined to `src/world/` — `demo.s`, `renderer.s`, `stream.s`, `water.s`, `world.inc`. **Nothing** in `src/runtime`, `src/hardware`, `src/diagnostics` or `src/engine.inc` |

**The diagnostic ROM's contract is preserved and its hash necessarily moved.**
It changed from `41ca6a47…` to `1d8f9722…` because that ROM **displays the
build identifier**, which comes from the git commit — `build_id` appears only
in `src/diagnostics/*`. The production ROM does not embed it, which is why it
remains byte-identical to the owner-accepted artifact across every commit of
this assignment.

---

## 10. Future integration requirements

**Animated terrain is a subordinate visual capability.** It is not a
presentation framework, it has no runtime configuration, and **no
general-purpose environmental effects framework exists or is authorised.**

**Requalification is mandatory when a change materially affects any of:**

| trigger | why, and what to re-run |
|---|---|
| **NMI execution duration** | the bank write must stay inside vblank. Budget **111 cycles** of growth — a measured margin, not an allowance. `tools/measure_water_vblank.py`, which fails on any violation |
| **audio processing** | the most likely claimant on that budget. Same check |
| **VRAM queue processing** | a longer drain lengthens the NMI. Same check, plus the 84-byte budget |
| **mapper ownership** | the tick is the only per-frame MMC3 writer and the NMI writes none. Invariant 3 |
| **CHR bank allocation** | the sequence `0, 8, 10, 12` skips R1's window and the sprite units. `HostWaterAnimation` |
| **background tileset layout** | every authored tile must stay inside R0's 2 KiB window, and the animated tile indices are generated |
| **frame-counter semantics** | the animation phase is a pure function of `frame_count`; resetting or rescaling it changes the cadence silently |

---

## 11. Known limitations

1. **Rendered-frame tearing verification has not passed, and is covered by an
   architectural exception** — §6. The spatial method is implemented and does
   not discriminate the mistimed control; the instruction-level timing
   qualification does, and is the accepted criterion. **The reason Mesen's
   output is indistinguishable remains unknown and no emulator limitation is
   claimed.**
2. **The vblank margin is a cliff, not a slope, and it is 111 cycles** —
   measured after the heaviest vertical blank in each workload, a 48-byte
   queue drain. Beyond it the write leaves vblank. The earlier 883-cycle
   figure was under-sampled.
3. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here. The phase sweep covers the animation period
   systematically; it does not enumerate workloads.
4. **`stream_row`'s structural hazard is unaddressed by choice.** No
   consequence is reachable today, measured; a future change to the vertical
   ring or to map geometry could change that.
5. **The ~100-second container process ceiling** still bounds the longest
   Mesen item; `world-stress` completes at 112 s and is reported as passing on
   its own evidence.
6. **Nothing is physically verified.** No figure here describes real
   hardware.
7. **Animated terrain is water only.** Grass, foliage, flames, weather,
   particles and palette cycling are excluded and none is implemented.
