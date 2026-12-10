# M1-E — animated water: technical prototype and measurements

Assignment 014 §2–§10, under the feasibility approval at `358debf`. The
approved investigation is `M1E_INVESTIGATION.md`; the §1 corrections were
committed separately at `a19d9c4`.

**Outcome: the resource contracts are preserved and the prototype works.** The
binding production workload measures **4,748 cycles idle, +248** against the
4,500-cycle reservation, with animation running. The cost is **22 cycles on
that frame**, not the 85 the feasibility projection suggested, because the
worst frame pays the ordinary-tick path and not the animation path.

**Two things went wrong that reading the code did not catch, and one gap
remains open.** §9's tear requirement is met by cycle measurement and **not**
by rendered output — §5 of this report.

---

## 1. Measured costs — no projection is reported as a measurement

§5 forbids reporting the investigation's 9-cycle and 85-cycle projections as
results. They are not reported anywhere below. Every figure here is from
`tools/measure_water.py` unless stated.

| | measured |
|---|--:|
| `water_tick`, **ordinary** frame, entry to return | **14 cycles** |
| …**with the caller's `jsr`** | **20 cycles** |
| `water_tick`, **animation** frame, entry to return | **92 cycles** |
| …**with the caller's `jsr`** | **98 cycles** |
| amortised over 400 consecutive frames | **18.9 cycles excluding the caller's `jsr`, ≈ 24.9 including it** |
| animation frames observed | **25 of 400 — 1 in 16.0**, against `WATER_PERIOD` 16 |
| `water_init`, entry to return | **80 cycles** |
| …with the caller's `jsr` | **86 cycles** |
| new persistent RAM | **0 bytes** |
| VRAM queue bytes | **0** |

**`water_init` runs once per scene load, inside forced blank with the NMI
disabled.** It is not a per-frame cost and must not be added to one.

**The projection was wrong in both directions.** The ordinary path came in
*cheaper* than projected (20 against 21) and the animation path dearer (98
against 85) — which is why §5 asks for measurements.

### Zero persistent bytes, and why that is not a corner cut

§5 approved one byte; §3 asks to avoid persistent state without a measured
requirement. There is none:

```
    step  = frame_count >> WATER_PERIOD_SHIFT
    frame = step & WATER_FRAME_MASK
```

`frame_count` is already maintained by the NMI. The projected free RAM in §7
was 546 bytes; the actual is **547 — unchanged**, and the 35-byte margin above
the 512-byte reservation is held exactly.

**A timer byte would have been cheaper per frame** — a `dec`/`bne` is 9 cycles
against the 14 measured here — and it was not worth one byte of a 35-byte
margin for 5 cycles on a frame that has 15,000 spare. That is the trade
stated rather than implied.

---

## 2. The bank sequence is a table, and §3 was right that it had to be

The approved allocation is units **0-1, 8-9, 10-11, 12-13**, so the values are
**0, 8, 10, 12**. §3 is explicit that the increment-by-two pseudocode in the
investigation does not traverse it, and it does not: adding two selects **unit
2**, which is MMC3 R1's window, and swaps 2 KiB of zeros into the background
pattern table. Units 4-7 are the sprite set and its reservation.

`water_banks` is generated from the compiler's `WATER_BANKS` as constants and
assembled into **one table in `water.s`'s own fixed-bank read-only segment**.
It is indexed, never computed.

**A first attempt emitted the table as a label in `world_defs.inc`**, which
every module includes through `world.inc` — so the table would have been
emitted into every object file.

### CHR allocation, and the three kinds of capacity §3 asks to distinguish

| | units | state |
|---|---|---|
| **allocated and used** | 0 (tileset, 507 non-zero bytes), 4 (sprites, 579) | in use |
| **allocated, zero-filled padding** | 1 (R0's upper half), 5-7 (sprite reservation) | reserved, must stay clear |
| **R1's window** | 2-3 | mapped but unused; **reserved, and the sequence skips it** |
| **animation banks** | **8-9, 10-11, 12-13** | now used — 6 KiB |
| **genuinely unallocated** | 14-255 | **242 KiB**, zero-filled |

Verified from the built image: units with any non-zero byte are **0, 4, 8, 10,
12**. Units 9, 11 and 13 are the padding halves of the animation banks and are
zero, exactly like unit 1.

### Every byte outside the three water tiles is identical — verified, not assumed

`build_chr` copies R0's window and patches it, so it is true by construction —
and a check that re-derived the construction would prove nothing. So
`verify_animation_banks` reads the **finished CHR image** back:

| bank | differing bytes vs frame 0 | tile indices |
|--:|--:|---|
| 8 | **14** | 8, 9, 10 |
| 10 | **14** | 8, 9, 10 |
| 12 | **14** | 8, 9, 10 |

Independently confirmed from the **mapped PPU pattern table** under Mesen: the
digest of every background byte outside those tiles is `1437745379` at all
four banks, and the sprite pattern table's digest is `2858806410` at all four.
**Neither figure is a mapper shadow**, which §9 forbids relying on.

---

## 3. Mapper safety — invariant 3 untouched

| hazard §6 names | what prevents it |
|---|---|
| interrupted bank-select/data sequence | the NMI writes **no** MMC3 register, and the only other writer — `world_configure_banks` — runs in forced blank with `PPUCTRL_NMI` cleared |
| accidental PRG bank change | `mmc3_set_bank` preserves the mode bits and writes only the indexed register; R6/R7 untouched |
| corrupted selection state | `mmc3_select`/`mmc3_banks` remain the authoritative shadow |
| **sprite graphics changing** | R0 maps `$0000-$07FF`; sprites are `$1000-$1FFF` via R2-R5, never written by the tick — **and verified from mapped pattern memory, not from the shadow** |
| visible mid-frame pattern change | the write is in vertical blank — §4 |
| scene load restoring the wrong bank | `water_init` derives the bank from the **same expression** `water_tick` uses |

**No interrupt masking, no new ownership rule, no mapper redesign.** The tick
calls `mmc3_set_chr_reg` unmodified, as §5 requires.

---

## 4. Vblank qualification

| | measured |
|---|--:|
| vblank window | cycles 27,394–29,670 — **2,276 cycles** |
| bank-data writes observed | **25** |
| **writes inside vblank** | **25 of 25** |
| **margin to the end of vblank** | **883–900 cycles**, median 892 |

This is a **controller-driven** walk on the overworld with streaming active —
not an instrumented phase alignment. §6 asks for the two to be distinguished:
**nothing in this measurement injects state or chooses a phase.** The
animation phase is a function of `frame_count`, so the tool cannot pick which
frames animate; it walks until the coincidences occur and then reports
whether they did.

**The NMI workload these margins were measured against** includes OAM DMA
every frame, VRAM queue processing, `input_poll` and `apu_tick` — the
production handler, unmodified.

### Mandatory requalification

**§6 requires this recorded, and it is the single most important caveat in
this report.** A main-thread CHR update is safe **only while the complete
applicable NMI workload leaves enough vertical blank**.

> **CORRECTED TWICE.**
>
> **014-B §5:** this paragraph read "883 cycles against a 98-cycle worst-case
> tick … more than about 780 cycles". **That subtracts the animation routine's
> cost twice.** The margin is recorded AT the write, so it is the vblank
> remaining *once the write has already happened* — the tick's cost is already
> spent — and it is therefore NMI-growth headroom directly.
>
> **SUPERSEDED BY A TIGHTER MEASUREMENT, Assignment 014-C §3.** The 883-cycle
> figure is correct for the workload it came from — an eastward walk — but that
> workload never produced a write following a **row-streaming** vertical blank,
> where the NMI drains 48 of the 84 queue bytes and finishes much later.
> `tools/measure_water_vblank.py` swept the production route and synthetic
> states 0, 1 and 9 across 16 phase offsets, **1,308 animation writes, all
> inside vblank**, and the minimum remaining vblank is **111 cycles** — every
> workload's minimum coinciding with a 48-byte queue drain. **111 cycles is the
> timing margin of record.** 883 was under-sampled.

**Any material change to NMI workload requires re-running
`tools/measure_water_vblank.py`**, which is the operative timing check and
fails on any rendering-enabled write outside vblank. A sound engine is the
obvious candidate, and **111 cycles is the budget it has** before the write
leaves vblank — not 883.

---

## 5. Rendered-frame verification — and the gap in it

`qualify_world_water.lua`, authentic mode, **22 checks, 0 failed**. Two
independent kinds of evidence, neither a mapper shadow:

| §9 requirement | evidence | result |
|---|---|---|
| water changes between intended frames | mapped pattern table, 5 steps | **3 distinct patterns**, matching the authored artwork |
| unrelated background tiles unchanged | mapped pattern table, all 2 KiB | identical digest at all 4 banks |
| sprite graphics unchanged | mapped `$1000-$17FF` | identical digest at all 4 banks |
| no new camera-streaming artifacts | video, moving camera | **0 flat frames**; 3 distinct patterns while scrolling |
| correct scene-load reset | mapped pattern after 3 loads | one of the animation frames every time |
| **no partial-frame animation or tearing** | — | **see below** |

**Three distinct patterns, not four**, and that is correct: the four-frame
sequence uses offsets 0, 1, 2, 1 — a sway rather than a drift, so it repeats
without a snap — and frames 1 and 3 are the same artwork in two different
banks. A first version of the harness expected one pattern per frame and
**failed on a correct ROM**; the compiler now counts the distinct patterns and
the generated plan carries the number.

### THE OPEN GAP: the mistimed-write control is not caught by video

§9 asks for tear detection from rendered output and for a negative control for
mistimed bank changes. **I have both, and the control passes the video
checks.**

`tools/break_water_timing.py` moves the write to before `wait_frame`, where
measurement puts it at frame cycle **10,409–25,938** — between scanline 33 and
169, at a different scanline every frame. **`measure_water.py` catches it
decisively: 0 of 25 writes inside vblank.** Three successive rendered-frame
tests did not:

1. "did the water change between step frames" — no, because each frame is
   internally torn but stable from frame to frame;
2. "does the step frame disagree with its successor" — the moved call site
   shifts the `frame_count` alignment by a frame;
3. "how many times does the water surface change per cycle" — **4 on both
   builds.**

**So §9's tearing requirement is currently met by cycle measurement rather
than by rendered evidence, which is weaker than §9 asks for.** I am reporting
that rather than letting a 22-check pass imply otherwise, and the harness
carries a comment saying so at the check that might be mistaken for it. I do
not have an explanation for why Mesen's output is indistinguishable, and I
would rather say so than invent one.

What the surviving count check *does* establish: the water changes exactly
once per bank change, which rules out a missed step, a duplicated step and a
bank that never changes.

### Negative controls

| control | build | what failed |
|---|---|---|
| `break_water_bank.py` — sequence by arithmetic | succeeds | **Mesen: unrelated-byte digest at steps 4 and 5** (unit 2 maps R1's zeros into the background), **51 flat frames** with the camera moving. Tick cost and vblank timing **unchanged**, so bank selection is isolated |
| `break_water_unrelated.py` — an animation bank also edits `grass_a` | **fails at build time** | `animation bank 8 differs from frame 0 at 1 byte(s) outside the animated tiles, first at offset 16 (tile index 1)` |
| `break_water_timing.py` — write before `wait_frame` | succeeds | **`measure_water.py`: 0 of 25 writes inside vblank.** Tick cost identical, so timing is isolated. **Not caught by the Mesen item** — above |

**`break_water_unrelated` failing the BUILD is the intended outcome.** The
check exists to make that class of defect unbuildable, not merely detectable.

---

## 6. CPU and RAM acceptance

Complete-frame accounting throughout — every cycle charged including the NMI.
§7 forbids subtracting an estimate from a historical minimum, so each workload
was **reproduced and re-measured with animation running**.

### The binding production workload

| | static (`e21ebecf…`) | **animated (`7c454eb2…`)** | delta |
|---|--:|--:|--:|
| **worst complete-frame idle** | 4,770 | **4,748** | **−22** |
| margin against 4,500 | +270 | **+248** | |
| dispatch + camera + row streaming | 6,674 | **6,660** | −14 |
| overruns | 0 | **0** | |
| missed deadlines | 0 | **0** | |

**The M1-D.5 dispatch-plus-row-streaming qualification is preserved**, which
§8 and §7 both require: 6,660 against 6,674, a 14-cycle difference consistent
with the measured 20-cycle ordinary tick.

**The worst frame pays the ORDINARY path, not the animation path.** It is a
row-streaming frame, and the animation step did not land on it in this run.

### The eastern-overworld walk, 2,025 measured frames

| class | n | worst idle | margin |
|---|--:|--:|--:|
| camera + ROW | 45 | **5,630** | **+1,130** |
| camera + ROW + npc | 35 | 5,977 | +1,477 |
| **WATER + camera + ROW** | **6** | **6,758** | **+2,258** |
| camera + COLUMN | 56 | 6,856 | +2,356 |
| WATER + camera + ROW + npc | 1 | 6,954 | +2,454 |
| WATER + camera + COLUMN | 2 | 7,804 | +3,304 |
| WATER + camera | 46 | 17,620 | +13,120 |
| WATER | 20 | 21,049 | +16,549 |

| | |
|---|--:|
| frames measured | **2,025** |
| water-update frames | **125** |
| **water + ROW streaming frames** | **9** |
| worst frame of **any** class | **5,630 (+1,130)** |
| overruns / missed deadlines | **0 / 0** |

**The coincidence §7 asks to be forced DID occur — 9 frames — and its worst is
6,758 (+2,258).** But it did not coincide with the *heaviest* row-streaming
frame, which measured 5,630 **without** water. **So the worst case for "an
animation step on the single heaviest streaming frame" remains unmeasured**,
and §7 forbids deriving it by subtraction. What is measured: every observed
combination holds the reservation with at least +1,130, and the binding
production figure is **4,748, +248**.

### Reservations

| | |
|---|---|
| production, 4,500 | **held — +248 measured** |
| eight-active / three-rendered synthetic, 3,750 | **unaffected** — no benchmark population or entity path changed |
| two-NPC synthetic, 4,500 | **unaffected** |
| protected internal RAM, 512 bytes | **held — 547 free, 35-byte margin** |
| VRAM queue, 84 bytes | **unaffected — the tick queues nothing** |
| actual deadline misses | **0** |

**No population was reduced and no expectation weakened.** No general
optimization was initiated.

---

## 7. Asset pipeline

The tileset gains an **optional** `animation` block naming, per frame, the
replacement for each animated tile. `load_water_animation` validates it; §4's
list and where each is enforced:

| §4 requirement | enforcement |
|---|---|
| legal tile patterns | `parse_tile_sheet`, unchanged |
| consistent frame counts | every frame must substitute the **same** tile set |
| correct bank alignment | every bank value must be even — R0 ignores bit 0 |
| reserved-bank protection | no bank may cover units 2-7 |
| stable tile indices | a replacement must **not** be in the `tiles` list |
| identical unrelated tile bytes | `verify_animation_banks`, from the finished image |
| deterministic output | committed files, fixed order; all four candidates verified |
| valid animation cadence | period ∈ {8, 16, 32, 64}; frame count ∈ {2, 4} |

**15 host tests**, including a control that corrupts a bank and asserts the
verifier catches it, and one asserting the approved sequence `(0, 8, 10, 12)`
is **not** an arithmetic progression — so that if it ever becomes one, the
comment explaining why the table lookup is load bearing fails with it.

**Metatile definitions, palettes, collision classifications, the map format
and all map content are unchanged.** The animated and static variants are not
variants at all: they share one metatile table, so identical collision is
structural rather than asserted.

**The replacement tiles are deliberately absent from the `tiles` list**,
because listing one would consume a background tile index and shift every
index above water. The compiler no longer reports them as "drawn but not
listed".

---

## 8. Scene lifecycle

| event | behaviour |
|---|---|
| boot and every `load_scene` | `water_init` sets R0 from the current phase, inside forced blank with the NMI off |
| a map with no water | **animates invisibly.** §8 permits this and it is the simplest qualified implementation; gating it per map would cost a branch to save nothing. **No per-map framework exists** |
| walked transition | unaffected; the fade writes palettes through the queue, the tick writes a mapper register |
| diagnostic selection | unaffected; `main_loop` does not run during the forced blank |
| M0 diagnostic ROM | **untouched** — separate link, separate CHR, and nothing was changed in `src/runtime` or `src/hardware` |

**Verified from mapped pattern memory after three scene loads: the water
pattern is always one of the animation frames.** No invalid bank survives a
load.

---

## 9. Artistic candidates — for owner evaluation, not for my selection

§10. Artwork: **each row's pixels rotated left by the frame's offset**, so the
pale highlight specks drift horizontally as a group. The base colour, the
palette and the speck count are untouched, and `water_edge` — the shoreline —
shares `water_a` and `water_b` in its lower half, so it animates consistently
for free. Offsets **0, 1, 2, 1**: a sway, not a drift, so the cycle repeats
without a snap.

| candidate | frames | period | ROM SHA-256 |
|---|--:|--:|---|
| **Static** | — | — | `3e0753578ac2e12a8652350f43cf7f304cb9e6c68825d21da3ad765f8746c249` |
| **A** | 2 | 16 | `8c46e8b505ef470deb0d3a5e3d41b641147e6d0e611c597a7761c65aaa6af5b2` |
| **B** | 4 | 16 | `7c454eb21c3de59efec51db2daa02f7af0bbc2ec216328e888221241953408ea` |
| **C** | 4 | 32 | `04040aae5d59734a54dc7f24e149573b53110f5a7f821c4e457f97bcec17204a` |

All four **verified deterministic** by a complete second build. ROMs and
`SHA256SUMS` are in `evidence/m1e-candidates/`. **No runtime selector exists**
— each is a separate build, produced by `tools/candidate_water_*.py` through
`tools/isolated_build.sh`. B is the committed build.

**The static candidate's CHR is byte-identical to pre-M1-E** —
`5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` in both —
so §4's rollback baseline is proved as bytes. **Its full ROM hash differs**
(`3e075357…` against `e21ebecf…`) because the PRG still carries `water_tick`
and `water_init` as two `rts` stubs and their two call sites. A true
byte-for-byte return to `e21ebecf…` means reverting the commits, not building
the static candidate.

**The cadence is free.** Frame count and period change CHR-ROM and how often
the 98-cycle path runs; they never change the worst single frame. C is
cheapest on average and identical to B at its worst.

### Owner evaluation instructions

**Load each ROM in turn and walk the same route**: from the village go south
to the overworld, follow the path east **over the river crossing**, then look
at the village pond (south of the fence, left of centre).

| | |
|---|---|
| **Static** | the baseline. Water does not move |
| **A** | two states, changing about 3.75 times a second |
| **B** | four states, same rate — a fuller sway |
| **C** | the same four states at half the rate, about 1.9 a second |

**What to judge** — §9's criterion, not a technical one:

* Does the water feel alive, or does it draw attention away from the
  characters and the exploration?
* Is the movement subtle rippling, or does it read as a pattern sliding?
* Does the shoreline still look like a shoreline?
* Is any of them distracting while you are walking?
* **Is Static preferable?** It is a legitimate answer and the build exists so
  that it can be chosen.

**I am not recommending one.** §10 forbids selecting on the Executive's
behalf, and the technical result — all four hold the reservation — does not
favour any of them.

---

## 10. Three defects of mine, recorded

**The call site was one line too early.** `water_tick` went *before*
`jsr wait_frame` rather than after. One line earlier in the source is a whole
frame earlier in time, because that position is the end of the previous
iteration's work — and the bank-data write landed at frame cycle 3,700–19,200,
squarely in the visible region. **Measurement caught it; reading the code did
not.** It is now `break_water_timing.py`.

**My "inside vblank" check was `margin > 0`**, which is also true for the
entire visible region. It reported **25 of 25 inside vblank** while every
write was mid-frame. The check now tests the window properly, and the control
proves it discriminates.

**The Mesen harness took the static-build path on an animated ROM.** It asked
`H.has("water_tick")`, which is false when the routine is not in the Lua
symbol prelude — and it was not. The script asserted the symbol's own absence
and **passed with one check while verifying nothing**. The discriminator is
now the generated `WATER_PLAN`, the routines are exported, and an animated
build asserts they are present. That is the sixth vacuous test this project
has found.

**And one ca65 fact worth keeping:** a global constant is **not** usable in
`.if` or `.repeat` inside a `.proc`. `.proc` opens a scope, directives resolve
a bare name in the current scope only, and the error is "Constant expression
expected" rather than anything about scope. The `::` qualifier is required;
instruction operands are resolved later and do not need it.

---

## 11. Limitations

1. **The vblank margin is a cliff, not a slope** — §4. 883 cycles today; a
   materially heavier NMI moves the write into the visible region.
2. **§9's tearing requirement is met by measurement, not by rendered
   evidence** — §5. The mistiming control passes every video check I could
   construct.
3. **An animation step on the single heaviest streaming frame is unmeasured**
   — §6.
4. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies.
5. **The artistic question is open** and is the Executive's.
6. **Nothing is physically verified.**
