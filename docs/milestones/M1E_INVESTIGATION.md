# M1-E — animated terrain: technical feasibility investigation

Assignment 014 §3–§12. Baseline `7b778b7`, production ROM `e21ebecf…`.
Water only; no runtime or asset change has been made.

---

## 0. Recommendation: **OUTCOME B**

**Feasible, and cheaper than the Executive's concern implies — but it needs
one asset-layout modification and one byte of RAM, and it is NOT free on the
frame that matters.**

| | |
|---|--:|
| per-frame cost on an **ordinary** frame | **≈ 9 cycles** (projected) |
| per-frame cost on an **animation** frame | **≈ 85 cycles** (projected; the 54-cycle mapper write is **measured**) |
| **VRAM queue bytes** | **0** — nametable indices never change |
| new persistent RAM | **1 byte** (margin 35 → 34) |
| CHR-ROM for 4 frames | **6 KiB of the 254 KiB that is currently all zero** |
| mapper-subsystem change | **none** |
| nametable, map format, palette, collision change | **none** |
| **worst case the write lands in vblank** | **measured, 104 of 104 samples** |

**The one number that should decide this.** The worst frame measured anywhere
is **4,770 cycles idle, +270** against the 4,500-cycle production reservation.
If an animation frame coincides with it — and over time it will — the
projection is **4,686, +186**. That is a **31% reduction of an already thin
margin**, for a secondary visual enhancement, and §2 is explicit that
gameplay systems come first.

**So the recommendation is B with a condition**: approve the mechanism, and
require the coincident worst case to be **measured** before implementation is
accepted. §7 already says estimates are not qualification evidence, and the
85-cycle figure is a projection of code that does not exist yet.

**What makes the mechanism attractive is that its worst-case cost does not
grow.** Adding frames or changing the cadence costs CHR-ROM and nothing else:
the per-frame work is one comparison and, occasionally, one 54-cycle register
write, whatever the frame count. An eight-frame, half-second-cadence version
costs the same per frame as a two-frame one.

**Outcome C is defensible and I am not choosing it**, for one reason: the
mechanism needs no new runtime subsystem, no VRAM bandwidth and no
per-frame PPU work, so it does not foreclose anything. If the owner's artistic
evaluation is unenthusiastic, deleting it costs nothing either.

---

## 1. Current CHR bank allocation

`chr_initial_mode` is **0** — MMC3 `$8000` bit 7 clear:

| PPU range | size | register | granularity |
|---|--:|---|---|
| `$0000-$07FF` | 2 KiB | **R0** | 2 KiB (bit 0 of the value ignored) |
| `$0800-$0FFF` | 2 KiB | **R1** | 2 KiB |
| `$1000-$13FF` | 1 KiB | R2 | 1 KiB |
| `$1400-$17FF` | 1 KiB | R3 | 1 KiB |
| `$1800-$1BFF` | 1 KiB | R4 | 1 KiB |
| `$1C00-$1FFF` | 1 KiB | R5 | 1 KiB |

Background pattern table is `$0000-$0FFF` (PPUCTRL bit 4 clear); sprites are
`$1000-$1FFF` (`PPUCTRL_SPRTBL_1000`, set in `load_scene`).

### What is actually in CHR-ROM

**262,144 bytes = 256 × 1 KiB units. Exactly two units contain a single
non-zero byte between them.**

| unit(s) | role | occupancy |
|---|---|--:|
| **0** | the whole village tileset — 39 tiles, bytes 0–623 | **507 non-zero bytes of 1,024** |
| 1 | padding inside R0's window | **0** |
| 2–3 | R1's window — **entirely unused** | **0** |
| **4** | the player sprite set, 12 frames of 16×16 | **579 non-zero bytes of 1,024** |
| 5–7 | reserved for the sprite set, unwritten | **0** |
| **8–255** | unallocated, zero filled | **0** |

| | |
|---|--:|
| genuinely available CHR | **254 KiB (248 units unallocated + units 2–3 unused + units 5–7 reserved)** |
| allocated and used | **2 units**, 1,086 non-zero bytes total |
| duplicated data | **none** |

**The background pattern table is 15.2% full** (624 of 4,096 bytes) and the
upper half of it has never held anything.

### Water is three tiles, and they are contiguous

| tile | index | CHR bytes |
|---|--:|---|
| `water_a` | **8** | 128–143 |
| `water_b` | **9** | 144–159 |
| `water_edge` | **10** | 160–175 |

Two metatiles use them, both collision class `water`, both palette 1:

* `water` → `[water_a, water_b, water_b, water_a]`
* `water_edge` → `[water_edge, water_edge, water_a, water_b]`

**48 bytes of CHR are the entire animated surface.**

### Where water appears

| map | water metatiles | share |
|---|--:|--:|
| overworld | **115** | 12.0% |
| village | **18** | 7.5% |
| expanse *(M1-C fixture)* | 286 | 7.4% |
| palette_demo *(M1-B fixture)* | 29 | 12.1% |
| interior, storeroom | 0 | — |

**The two production environments that would animate are the overworld's river
and the village's pond and two puddles.** The shoreline is `water_edge`, which
shares `water_a` and `water_b` in its lower half — so it animates
automatically and consistently with the open water, at no extra cost. §3's
"shoreline graphics, only if technically and artistically appropriate" is
therefore a purely artistic question, not a technical one.

---

## 2. Proposed animation-bank layout — switch **R0**, duplicate the window

**Every authored tile is inside R0's window** (bytes 0–623 of 2,048), so the
whole background is one 2 KiB bank. That makes the layout almost trivial.

```
  CHR unit pair   R0 value   contents
  ------------------------------------------------------------------
  0-1             0          frame 0: the tileset exactly as today
  8-9             8          frame 1: byte-identical, water tiles replaced
  10-11          10          frame 2:      "
  12-13          12          frame 3:      "
```

Animation is **one write to R0**. Nametable tile indices never change,
metatile tables never change, and no PPU memory is touched.

### Why switch R0 rather than R1

The obvious alternative is to move the water tiles above index 128 so they
land in R1's window and switch R1 alone. **It is worse on every axis:**

| | switch **R0**, duplicate | switch R1, relocate water |
|---|---|---|
| tile indices | **unchanged** | every water index changes |
| metatile tables | **unchanged** | regenerated |
| compiler layout logic | emit N copies | a two-region tile allocator |
| CHR per frame | 2 KiB | 2 KiB (97% padding) |
| unrelated tiles in the switched bank | **byte-identical copies** | not in the bank at all |
| risk to unrelated terrain | **none — the bytes are the same** | none |

§5 asks for "stable tile indices across animation banks" and "unchanged
graphics for every unrelated tile within switched banks". **Duplication
satisfies both literally**, and the 2 KiB cost is identical either way because
R0 and R1 have the same granularity. There is no reason to pay for an
allocator.

### Granularity and alignment, explicitly

**Individual 8×8 tiles are NOT independently switchable.** In mode 0 the
background is two 2 KiB windows; the smallest background switch is 2 KiB. R0
and R1 ignore bit 0 of their value, so **the bank value must be an even unit
number** — 0, 8, 10, 12 above. 48 bytes of water therefore cost 2 KiB per
frame, and that is the price of the mechanism. With 254 KiB free it is not a
constraint: **even 64 frames would fit.**

**CHR inversion (mode 1) was considered and rejected.** It would give the
background four 1 KiB windows — finer granularity — but it moves the sprite
table to two 2 KiB windows, changes `chr_initial_mode`, changes the sprite
unit allocation, and buys nothing: 2 KiB per frame is already free. §10
requires the existing MMC3 contract preserved, and mode 0 stays.

---

## 3. Mapper ownership and safety — **no change to the mapper subsystem**

§6 is the mandatory area, and the answer turned out to be favourable for a
reason that had to be measured rather than assumed.

### Who writes MMC3 today

| writer | when | registers |
|---|---|---|
| `mmc3_init`, `mmc3_default_banks` | boot | all |
| `world_configure_banks` | `demo_init`, and every `load_scene` | R0, R1, R2–R5, R6, R7 |
| `mmc3_set_mirroring` | every `load_scene` | `$A000` |
| **the NMI handler** | **never** | **none** — invariant 3 |

**`ppu_render_off` clears `PPUCTRL_NMI`.** So every main-thread MMC3 write
today happens inside forced blank *with the NMI disabled*. The two potential
writers are disjoint in time, which is why the non-atomic `$8000`/`$8001` pair
has never needed interrupt masking.

### Where the animation write goes, and the measurement that decides it

A CHR bank switch takes effect on the next pattern fetch, so it must happen
**during vertical blank** or the screen tears mid-frame. The question is
whether the main thread is still in vblank when it resumes.

**Measured, on a walking overworld frame with streaming active:**

| | |
|---|--:|
| samples | 104 |
| vblank window | cycles 27,394–29,670 (**2,276 cycles**) |
| **`wait_frame` returns inside vblank** | **104 of 104** |
| `frame_cycle` at return | 28,686 – 29,333 |
| **vblank cycles remaining** | **337 – 984, median 975** |

**One complete CHR register update costs 54 cycles** — `mmc3_set_bank`'s body
**measured at 41 cycles**, plus `jsr`, the `jmp` through `mmc3_set_chr_reg`,
and the `lda`/`ldx`. That is **16% of the worst remaining vblank measured**.

So the animation write belongs **first in the main loop, immediately after
`wait_frame`**:

```
    main_loop
      wait_frame            ; returns inside vblank, >= 337 cycles left
      water_tick            ; <-- HERE: one comparison, occasionally one
                            ;     54-cycle R0 write, all inside vblank
      handle_input
      player_update
      ...
```

**Invariant 3 is untouched. The NMI still writes no MMC3 register.** No
masking, no new ownership rule, no redesign — §6's "prefer existing mapper
infrastructure" is satisfied by using `mmc3_set_chr_reg` unmodified.

### Every hazard §6 names, and what prevents it

| hazard | prevented by |
|---|---|
| interrupted bank-select/data sequence | the NMI writes no MMC3 register; the only other writer runs with the NMI **disabled** |
| accidental PRG bank change | `mmc3_set_bank` preserves the mode bits and writes only the indexed register; R6/R7 are never touched |
| corrupted mapper selection state | `mmc3_select` and `mmc3_banks` remain the authoritative shadow of a write-only device |
| **sprite graphics changing** | R0 maps `$0000-$07FF`; sprites are at `$1000-$1FFF` via R2–R5, which are **never written** by the tick |
| **visible mid-frame pattern change** | the write is inside vblank — **104 of 104 samples**, worst margin 337 cycles against 54 |
| scene loads restoring the wrong bank | `world_configure_banks` sets R0 to the frame-0 unit and reinitialises the timer, so a load is deterministic; the next tick re-derives from the shadow regardless |

**The 337-cycle minimum is a sampled worst case, not a proof.** M1-D.0's
fourth acceptance condition applies. The remaining vblank is smallest on the
heaviest row-streaming frames, which is exactly where a measurement before
acceptance has to look.

---

## 4. Persistent state — one byte

```
water_timer:  .res 1      ; frames until the next bank change
```

**The frame index needs no storage.** The tick advances R0 from its own
shadow, `mmc3_banks+0`, and wraps:

```
    dec water_timer         ; 6     zero page
    bne done                ; 3     <-- ORDINARY FRAME ENDS HERE
    lda #WATER_PERIOD
    sta water_timer         ; 5
    lda mmc3_banks          ; 4     current R0
    clc
    adc #2                  ; 4     next 2 KiB pair
    cmp #(WATER_CHR_BASE + 2 * WATER_FRAMES)
    bcc :+                  ; 4
    lda #WATER_CHR_BASE     ; 2
:   ldx #0                  ; 2
    jsr mmc3_set_chr_reg    ; 54    measured
done:
```

| | projected |
|---|--:|
| ordinary frame | **9 cycles** |
| animation frame | **≈ 85 cycles** |

**A zero-RAM variant exists and is worse.** Deriving the phase from
`frame_count` instead costs ~27 cycles on *every* frame rather than 9, because
the shift-and-mask runs unconditionally. One byte buys a 3× cheaper ordinary
frame, and §7 permits "minimal animation state".

| | |
|---|--:|
| internal RAM available now | 547 |
| **after** | **546** |
| margin above the 512-byte reservation | 35 → **34** |

---

## 5. Asset pipeline changes

**This is the modification that makes it Outcome B rather than A.**

1. **The tileset format gains optional animation frames** for named tiles —
   `water_a`, `water_b` and `water_edge` would each declare N−1 additional
   8×8 patterns. Nothing else in the format changes.
2. **`build_chr` emits N copies of R0's 2 KiB window**, byte-identical except
   for the 48 bytes of water, at the unit pairs above. Today it emits one.
3. **`emit_defs_inc` exports `WATER_CHR_BASE`, `WATER_FRAMES` and
   `WATER_PERIOD`** so the runtime carries no literal the compiler could
   disagree with.
4. **A validator** that every animation frame has the same tile count and that
   the frame banks are 2 KiB-aligned and do not collide with the sprite units
   — the compiler already refuses a sprite unit below 4 for the same reason.
5. **Determinism is unaffected**: the frames are committed files enumerated in
   a fixed order.

**No new artwork is proposed here.** §9 forbids creating water artwork during
the technical investigation, and §5's "do not implement recurring tile-pattern
uploads" is satisfied by construction — nothing is uploaded at runtime.

---

## 6. Scene lifecycle

| event | behaviour |
|---|---|
| boot | `world_configure_banks` sets R0 = `WATER_CHR_BASE`, `water_timer` = `WATER_PERIOD` |
| every `load_scene` | the same, inside forced blank with the NMI off |
| a map with no water | **animates anyway, invisibly** — the tick is unconditional and the banks differ only in tiles the map does not use. Gating it on a per-map flag would cost a branch to save nothing |
| a walked transition | the fade and the bank change are independent; the fade writes palettes through the queue, the tick writes a mapper register |
| diagnostic map selection | identical — the tick is in `main_loop`, which does not run during the 27-frame forced blank |
| the M0 diagnostic ROM | **untouched.** It is a separate link with its own CHR and its own banking; nothing here is in `src/runtime` or `src/hardware` |

---

## 7. Compatibility risks

| risk | assessment |
|---|---|
| **the thin production margin** | **the real one.** +270 → projected +186 on a coincident worst frame |
| sampled vblank minimum | 337 cycles is from 104 samples on one workload; the heaviest row-streaming frames must be sampled before acceptance |
| CHR readback tests | the diagnostic ROM's CHR tests are a separate ROM and a separate image; the production ROM has no CHR readback |
| `HostWorldRom` / manifest hashes | the CHR image changes, so the ROM hash changes — expected, and `e21ebecf…` is preserved as the M1-D.5 record |
| palette assignments | unchanged; water stays palette 1 and the bank carries patterns, not colours |
| collision | **unchanged by construction** — §3 requires animated and static variants to have identical collision, and here there *are* no variants: the metatile table is the same table |
| the four-pixel seam, the camera, B2 transitions, buffered interaction | none of them touch the pattern table |
| **MMC3 scanline IRQ** | still disabled; the tick does not enable it and invariant 7 stands |

---

## 8. Proposed qualification strategy

§8's integrated workloads, and where each would be measured:

| workload | vehicle |
|---|---|
| horizontal + vertical camera streaming | `tools/measure_east_overworld.py`, which already walks both axes with complete-frame accounting |
| **dispatch + row streaming** | `tools/measure_interact_coincidence.py` — and §8 is right that this must be preserved: it is the **6,674-cycle, +2,174** o3 workload M1-D.5 established |
| NPC movement decisions, collision | `measure_collision.py`, the 8-active/3-rendered fixture at its 3,750-cycle reserve |
| buffered interaction dispatch | `measure_interact.py` |
| map transitions, diagnostic selection | `measure_transition.py`, `measure_scene_visibility.py` |
| audio tick | already inside every complete-frame measurement — `apu_tick` runs in the NMI |
| maximum qualified entity workloads | the three 36,230-frame stability runs, unchanged populations |
| **the animation frame itself** | a new measurement that **forces the tick's slow path onto the worst streaming frame**, rather than sampling and hoping they coincide |

**That last row is the one that matters and it is the one a naive
qualification would miss.** An animation frame is 1 in `WATER_PERIOD`; a
sampled run will mostly miss the coincidence with the worst row-streaming
frame. The measurement has to *construct* it.

**Rendered-frame evidence is required too**, not just cycles: a mid-frame tear
is invisible to the Python emulator, which models PPU memory and not video. A
Mesen item must compare the actual framebuffer across an animation boundary —
the same division of labour `world-visibility` established.

**Negative controls**: move the write out of vblank and the tear must appear;
point R0 at a bank whose non-water tiles differ and the unrelated-terrain
check must fail; remove the shadow comparison and the ordinary-frame cost must
rise.

---

## 9. Proposed artistic evaluation process

§9 requires technical qualification not to substitute for artistic approval,
and forbids creating artwork now. After architectural approval:

1. **Two to four candidates**, differing in frame count (2 vs 4) and cadence
   (≈ 8, 16 and 32 frames per step — 7.5, 3.75 and 1.9 changes per second).
2. **Each candidate is a separate ROM**, selectable only by building it —
   **not** a runtime selector. M1-D.1 removed the candidate-comparison
   machinery from the runtime deliberately and reintroducing a configurable
   effects framework is out of scope.
3. **Owner validation on real hardware or Mesen**, in the overworld river and
   the village pond, judging whether the water reads as alive without pulling
   attention from the characters — §9's actual criterion.
4. **The ramp the owner picks becomes a literal held by a host test**, as
   `HostApprovedFadeRamp` holds the B2 fade ramp.
5. **If none is satisfying, Outcome C is still available** at the cost of
   deleting one byte, one tick and some CHR.

**The cadence is the artistic variable and it is free.** Frame count and
period change CHR-ROM and the *frequency* of the 85-cycle path, never the
worst single frame.

---

## 10. What I am not proposing

* **No grass, foliage, flames, weather, particles or palette cycling** — §13.
* **No palette cycling in particular**: it would be cheaper in CHR and would
  change colours shared by other terrain, and it is excluded.
* **No CHR-RAM, no cartridge change, no mapper redesign, no mode change.**
* **No new terrain behaviour, no collision variants, no map format change.**
* **No per-map animation gating, no runtime effects framework, no runtime
  candidate selector.**
* **No general engine optimization** to recover the 84 cycles.

---

## 11. The question for the architect

**Is a secondary visual enhancement worth 31% of the production margin?**

The mechanism is as cheap as this hardware allows: zero VRAM bandwidth, one
byte, one register write, no new subsystem, and a cost that does not grow with
the artistic ambition. But the margin it spends is **+270 cycles on the worst
measured frame**, and §2 says environmental animation must not compromise
future gameplay systems — which will be competing for the same margin.

**My recommendation is B**: approve the mechanism and the asset-layout change,
and make acceptance conditional on measuring the animation frame *forced onto*
the worst streaming frame, with rendered-frame evidence that no tear occurs.
**If that measurement puts the frame under 4,500, the answer becomes C** and I
would recommend removing animated terrain rather than optimizing to afford it.
