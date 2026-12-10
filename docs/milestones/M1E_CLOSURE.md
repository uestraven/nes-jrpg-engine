# M1-E closure — animated terrain (water)

**PROPOSED.** Assignment 014-B §11 asks for a closure record; architectural
acceptance of this milestone has not been given, and **one verification gap is
returned to review** — §4 below. Nothing here should be read as self-granted
acceptance.

| | |
|---|---|
| production ROM | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| diagnostic ROM | `1d8f972237f87475fe5caff01048f33a170081b29e62ef9f343862be45e842de` |
| proposed at | `m1e-animated-terrain` |
| gate | 769 / 769, zero failures, errors, skips |
| authentic Mesen | 41 items, 1,801 checks, 0 items failed |
| determinism | both targets byte-identical |

The qualification is `M1E_QUALIFICATION.md`; the design, prototype, boundary
investigation and boundary correction are `M1E_INVESTIGATION.md`,
`M1E_REPORT.md`, `M1EA_INVESTIGATION.md` and `M1EA_REPORT.md`.

---

## 1. Owner acceptance

**Candidate B is artistically approved** — four animation frames, sixteen game
frames between changes, the approved water artwork and shoreline. Six of the
seven artistic items passed on first presentation; the seventh, "no graphical
corruption or tearing observed", failed on a defect that **predated M1-E** and
was then corrected and retested with **all six retest items PASS and no
Executive observations.**

**Runtime bytes are identical to the owner-accepted corrected ROM**, so §11's
condition is met and no further owner playtest is required.

---

## 2. What M1-E delivers

**Animated background water at one MMC3 register write per animation step.**

| | |
|---|--:|
| per-frame cost, ordinary frame | **14 cycles** (20 with the `jsr`) |
| per-frame cost, animation frame | **92** (98 with the `jsr`) |
| amortised | **18.9 cycles excluding the caller's `jsr`, ≈ 24.9 including it** |
| scene initialization, once per load in forced blank | 80 (86) |
| **new persistent RAM** | **0 bytes** |
| **VRAM queue bytes** | **0** |
| CHR-ROM added | **6 KiB** of 242 KiB that was unallocated |
| nametable, map format, palette, collision changes | **none** |

The mechanism switches R0 between four 2 KiB banks that are byte-identical
outside the three water tiles, so tile indices, metatile tables and the
streamer are untouched. The phase is a function of `frame_count`, so no state
is stored. **Invariant 3 is intact: the NMI still writes no MMC3 register.**

---

## 3. Resource contracts, all held

| contract | measured |
|---|--:|
| production, 4,500 cycles | **4,644 (+144)** — the minimum across the measured phase-sweep workloads, not an exhaustive worst case |
| 8-active / 3-rendered synthetic, 3,750 | **4,602 (+852)** |
| two-NPC synthetic, 4,500 | **7,381 (+2,881)** |
| 512-byte protected internal RAM | **547 free, 35-byte margin** |
| 84-byte VRAM queue | **peak 48** |
| missed deadlines, overruns, refused VRAM operations | **0 / 0 / 0** |

**The animation frame is the binding frame in all three synthetic
workloads** — the forcing worked rather than being hoped for.

---

## 4. The outstanding item, returned to review

**Rendered-frame tearing verification has not passed, and it is not claimed.**

The spatial method §6 specified is implemented — settled per-bank references,
independently derived region coordinates, sprites and camera excluded by
construction, every frame of a full cycle compared whole, mixtures detected.
It passes on the shipped build. **It also passes on the deliberately mistimed
build**, whose bank-data write is verified by cycle measurement to land at
**scanline 33–169**, inside the sampled region's scanlines 40–199.

So with the precondition satisfied, **Mesen's rendered output does not
discriminate a correct write from one placed part way down the picture.** Two
causes are possible — the exposed frame buffer may not carry per-scanline CHR
state, or Mesen's MMC3 CHR mapping may not take effect mid-frame for
background fetches — and **neither can be settled without Mesen-side
investigation or physical hardware.**

**The operative gate is therefore the cycle measurement**, which discriminates
decisively: 25 of 25 writes inside vblank on the shipped build, 0 of 25 on the
control. The spatial harness is retained because it is correct and will catch a
tear the moment one is rendered, and its own comment forbids reading a pass as
a guarantee.

---

## 5. Three defects found during M1-E, all by measurement

**The eastern camera-boundary palette defect**, found by the owner playing.
`stream_column`'s window invariant `[c0+1, c0+32]` is false at a clamped
camera, so the crossing staged a column one past the end of the map and —
through `column_metatile`'s blank path clearing `str_partpal` — destroyed a
*visible* column's palette. **8 px at screen x 8–15, 208 px tall, permanent.**
It predated M1-E, was identical on `e21ebecf…`, and M1-D.5's river crossing is
what made it reachable. The same defect had been fixed once before, in
`stream_prepare_scene` only.

**The animation call site was one line too early.** Above `jsr wait_frame` is a
whole frame earlier in time; the write landed at frame cycle 3,700–19,200, in
the visible region. Measurement caught what reading the code did not.

**`world-stress` asserted the whole MMC3 shadow never changes**, written when
R0 was a constant. The replacement is stricter: R1–R7 must never drift, and R0
must be one of the banks the asset compiler approved.

**And three of my own test and probe defects**, each caught before it was
believed: an "inside vblank" check written as `margin > 0`, true for the whole
visible region; a Mesen harness that used `H.has` to detect a static build and
passed with one check while verifying nothing; and a coverage probe that walked
through a transition and compared the new map's VRAM against the old map's
palettes.

---

## 6. Known limitations carried forward

1. **Rendered-frame tearing verification is open** — §4.
2. **The vblank margin is a cliff**: about **883 cycles** of NMI growth before
   the write leaves vblank. An audio driver is the likely claimant, and
   requalification is mandatory — `M1E_QUALIFICATION.md` §10 lists all seven
   triggers.
3. **`stream_row`'s analogous out-of-map hazard is unaddressed by choice**; no
   consequence is reachable today, measured.
4. **Sampled, not exhaustive.** The phase sweep covers the animation period
   systematically, not the space of workloads.
5. **Water only.** No grass, foliage, flames, weather, particles or palette
   cycling, and no environmental effects framework.
6. **Nothing is physically verified.**
