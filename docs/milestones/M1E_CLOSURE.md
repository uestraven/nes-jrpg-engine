# M1-E closure — animated terrain (water)

**Architecturally and owner-accepted.** Assignment 014-C grants conditional
architectural acceptance and §6 of it directs this record on successful
targeted timing qualification, which §4 below reports.

| | |
|---|---|
| **owner-accepted production ROM** | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| runtime bytes | **identical to the owner-accepted artifact** — **no additional owner playtest is required** |
| diagnostic ROM | `1d8f972237f87475fe5caff01048f33a170081b29e62ef9f343862be45e842de` |
| gate | **769 / 769**, zero failures, errors, skips, missing, duplicated, unexpected |
| authentic Mesen | **41 items, 1,801 checks, 0 items failed** |
| determinism | both targets byte-identical across a complete second build |
| branch | `m1e-animated-terrain` — **published by the owner**; not merged and not tagged |

The qualification is `M1E_QUALIFICATION.md`; the design, prototype, boundary
investigation and boundary correction are `M1E_INVESTIGATION.md`,
`M1E_REPORT.md`, `M1EA_INVESTIGATION.md` and `M1EA_REPORT.md`.

---

## 1. Acceptance

**Accepted by the architect** (014-C §1): the Candidate B artistic selection,
the owner graphical retest at 6/6 PASS, the camera boundary correction, the
final CPU and synthetic workload measurements, the RAM and VRAM ledger, the
full reconciled 769-test gate, the authentic Mesen qualification, the
deterministic build results, and the animation-aware `world-stress` mapper
assertions.

**Owner acceptance.** Candidate B is artistically approved — four animation
frames, sixteen game frames between changes, the approved water artwork and
shoreline. Six of seven artistic items passed on first presentation; the
seventh, "no graphical corruption or tearing observed", failed on a defect that
**predated M1-E** and was corrected and retested with **all six retest items
PASS and no Executive observations**.

**No production runtime changes were authorised by 014-C and none were made.**

---

## 2. THE ARCHITECTURAL EXCEPTION

**The rendered tearing acceptance criterion is replaced by instruction-level
mapper timing qualification.** Authorised by 014-C §2 and recorded here as
required.

| | |
|---|---|
| **this is** | an explicit architectural exception |
| **this is NOT** | a successful rendered tearing test |
| accepted criterion | `tools/measure_water_vblank.py` — §4 below |
| the spatial comparison | **retained as supplementary regression coverage** (`qualify_world_tear.lua`) |
| why | the method 014-B §6 specified was implemented faithfully and **does not discriminate** the deliberately mistimed build, whose write is verified at **scanline 33–169**. Four rendered-frame methods have been tried; all four passed on the broken build |
| **the reason** | **UNKNOWN.** No Mesen rendering defect or limitation is claimed as conclusively established, and no further investigation into emulator rendering internals is authorised for this milestone |

Full detail: `M1E_QUALIFICATION.md` §6.

---

## 3. What M1-E delivers

**Animated background water at one MMC3 register write per animation step.**

| | |
|---|--:|
| `water_tick`, ordinary frame | **14 cycles** (20 with the caller's `jsr`) |
| `water_tick`, animation frame | **92** (98 with the `jsr`) |
| amortised over 400 consecutive frames | **18.9 excluding the `jsr`, ≈ 24.9 including it** |
| `water_init`, once per scene load, in forced blank | 80 (86) |
| **new persistent RAM** | **0 bytes** |
| **VRAM queue bytes** | **0** |
| CHR-ROM added | **6 KiB** of 242 KiB that was unallocated |
| nametable, map format, palette, collision changes | **none** |

R0 switches between four 2 KiB banks that are byte-identical outside the three
water tiles, so tile indices, metatile tables and the streamer are untouched.
The phase is a function of `frame_count`, so no state is stored. **Invariant 3
is intact: the NMI still writes no MMC3 register.**

### Locked design — no further artistic exploration is authorised

four frames · sixteen game frames between changes · the approved artwork and
shoreline · CHR bank sequence **0, 8, 10, 12** · `water_tick` / `water_init` ·
`frame_count`-derived phase · the `stream_column` boundary guard · zero
additional RAM · zero additional queue consumption.

---

## 4. The final timing margin

**111 cycles of remaining vertical blank.**

| | |
|---|--:|
| animation-update writes observed | **1,308** |
| rendering-enabled | 1,308 |
| **inside vblank** | **1,308 of 1,308** |
| **outside vblank** | **0** |
| **minimum remaining vblank** | **111 cycles** of 2,276 |
| where | synthetic state 9, southward row streaming, phase 0, bank 0 |
| **the vblank it followed** | the preceding NMI consumed **48 of the 84 queue bytes** |

Swept across the production route and synthetic states 0, 1 and 9, sixteen
authentic phase offsets each. **In every workload the minimum coincides with
that 48-byte drain** — a row stream — which is why the earlier **883-cycle**
figure was wrong: it came from an eastward walk that never produced a write
after a row-streaming vertical blank. **883 was under-sampled; 111 is the
margin.**

**§5 of 014-C is explicit and it is restated here: 111 cycles is the current
timing margin, not an unconditional allowance for future features.**

Forced-blank initialization is treated separately and is not subject to the
vblank requirement: `water_init` runs with `PPUCTRL_NMI` cleared.

**The negative control still fails**, as required: `break_water_timing.py`
gives **160 of 160 writes outside vblank and exit code 1**, against the
shipped build's 0 and exit code 0.

---

## 5. Resource contracts, all held

| contract | measured |
|---|--:|
| production, 4,500 cycles | **4,644 (+144)** — the minimum across the measured phase-sweep workloads |
| 8-active / 3-rendered synthetic, 3,750 | **4,602 (+852)** |
| two-NPC synthetic, 4,500 | **7,381 (+2,881)** |
| player-only synthetic, 4,500 | 8,638 (+4,138) |
| 512-byte protected internal RAM | **547 free, 35-byte margin** |
| 84-byte VRAM queue | **peak 48** |
| missed deadlines, overruns, refused VRAM operations | **0 / 0 / 0** |

**The animation frame is the binding frame in all three synthetic workloads** —
the forcing worked rather than being hoped for.

**4,644 is a minimum across measured workloads, not an exhaustive worst case,
and not an animation delta.** Its 98-cycle difference from the single-run 4,742
is consistent with the separately measured animation-frame cost, but the two
are minima from different runs over different frames and **the precise
incremental animation cost of that frame has not been established.**

---

## 6. Four defects found during M1-E, all by measurement

**The eastern camera-boundary palette defect**, found by the owner playing.
`stream_column`'s window invariant `[c0+1, c0+32]` is false at a clamped
camera, so the crossing staged a column one past the end of the map and —
through `column_metatile`'s blank path clearing `str_partpal` — destroyed a
*visible* column's palette: **8 px at screen x 8–15, 208 px tall, permanent.**
It predated M1-E, was identical on `e21ebecf…`, and M1-D.5's river crossing is
what made it reachable. The same defect had been fixed once before, in
`stream_prepare_scene` only.

**The animation call site was one line too early.** Above `jsr wait_frame` is a
whole frame earlier in time; the write landed at frame cycle 3,700–19,200, in
the visible region. Measurement caught what reading the code did not.

**`world-stress` asserted the whole MMC3 shadow never changes**, written when
R0 was a constant. The replacement is stricter: R1–R7 must never drift, and R0
must be one of the banks the asset compiler approved. Its bank observations are
**sampled** — periodic shadow samples plus the end-of-run state — and are not
an exhaustive record of every mapper write.

**The 883-cycle vblank margin was under-sampled**, and separately had been
misread by subtracting the tick's cost from it twice. Both corrected; the
margin is 111 cycles.

**And three of my own test and probe defects**, each caught before it was
believed: an "inside vblank" check written as `margin > 0`, true for the whole
visible region; a Mesen harness that used `H.has` to detect a static build and
passed with one check while verifying nothing; and a coverage probe that walked
through a transition and compared the new map's VRAM against the old map's
palettes.

---

## 7. Future integration contract

**Animated water remains subordinate to core gameplay functionality.** It is
not a presentation framework, it has no runtime configuration, and **no
general-purpose environmental effects framework exists or is authorised.**

**Requalification is mandatory when a change materially affects any of:** NMI
execution duration, audio processing, VRAM queue processing, mapper ownership,
CHR bank allocation, background tileset layout, or frame-counter semantics.
`M1E_QUALIFICATION.md` §10 gives the check for each. The operative timing gate
is `tools/measure_water_vblank.py`, which fails on a rendering-enabled write
outside vblank **and** on observing no animation updates at all.

---

## 8. Known limitations, preserved

1. **Rendered-frame tearing verification has not passed**; it is covered by the
   architectural exception of §2. **The reason Mesen's output is
   indistinguishable remains unknown and no emulator limitation is claimed.**
2. **The vblank margin is a cliff, not a slope, and it is 111 cycles** after
   the heaviest measured vertical blank. An audio driver is the likely
   claimant.
3. **`stream_row`'s analogous out-of-map hazard is unaddressed by choice.** No
   consequence is reachable today, measured.
4. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies
   to every figure here. The phase sweep covers the animation period
   systematically; it does not enumerate workloads. `world-stress`'s bank
   observations are sampled.
5. **The ~100-second container process ceiling** still bounds the longest
   Mesen item.
6. **Water only.** No grass, foliage, flames, weather, particles or palette
   cycling.
7. **Nothing is physically verified.** No figure here describes real hardware.

---

## 9. Scope

**No additional gameplay features were added.** The branch has been
**published by the owner**, as recorded by the architect in assignment 015 §9;
it is **not merged and not tagged**. M1-F is authorised separately as an
integration assessment — `M1F_ASSESSMENT.md`.
