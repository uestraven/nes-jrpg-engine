# M1-C — smooth camera scrolling and map streaming

**Authority:** Engineering Assignment 007, with 007-A (gate resolution), 007-B
(seam acceptance and continuation) and 007-B's independent repository review
addendum.
**Branch:** `m1c-camera-streaming`. **Not merged, not tagged, not pushed.**
**Status:** implementation complete and verified at the levels stated in §6.
**Not owner-accepted.** **Not physically verified.**
**Date:** 2026-12-07

---

## 1. What was built

A reusable four-directional pixel-scrolling world renderer for the production
ROM, over a 64 × 60 metatile (16-screen) demonstration map.

| Module | Role |
|---|---|
| `src/world/camera.s` | tracking, 16-bit signed clamping, the committed camera |
| `src/world/stream.s` | the VRAM ring, incremental column/row streaming, attribute streaming, the budget gate |
| `assets/world/maps/expanse.json` | 64 × 60 metatiles, period-7 and period-11 marker columns, an adversarial palette block |

Movement is **unchanged**. 007-B §6 requires it, and the four behaviours frozen
by `M1B_HOLD.md` §2 — speed, directional animation, the input buffer, viewport
confinement — are untouched except for confinement, whose removal 007 §8
requires.

Architecture documents: `CAMERA_SYSTEM.md`, `MAP_STREAMING.md`,
`NAMETABLE_MANAGEMENT.md`, `ATTRIBUTE_STREAMING.md`, and
`PRODUCTION_FRAME_TIMING.md` §4.

---

## 2. The architecture, and why it was forced

**Horizontal mirroring (`$A000 = $01`), giving a 32 × 60 tile virtual map, with
the horizontal seam hidden in the leftmost 8 pixels by clearing PPUMASK bit 1.**

This is not a preference. 2 KiB of nametable RAM means the screen consumes the
whole of one axis in either arrangement, so in that axis the tile line written
for the incoming edge *is* the memory still displayed at the outgoing edge.
PPUMASK can hide the leftmost 8 pixels and **nothing can hide the top, bottom
or right edge** — so the seam must be horizontal, so the nametables must be
stacked. `docs/decisions/0003` §2 carries the derivation; approved by 007-A §2.

**Cost: 8 pixels of the left edge show the backdrop colour permanently.**
Visible playfield 248 × 240, a 3.1% reduction in width.

---

## 3. The gate, and what it caught

007 §6 required stopping at an architecture review gate if the design introduced
visible edge artifacts. It did, and the gate worked — but only after a claim of
mine was rejected and turned out to be wrong.

**I reported that the 8-pixel mask concealed the seam, on the strength of the
tile-seam experiment alone. 007-A §3 rejected that and was right.** A background
tile is 8 pixels; an attribute palette region is 16; the mask is 8. The quadrant
owning the masked column also owns its visible neighbour, so one of the two must
take the wrong palette, and only one is behind the mask. Tiles are concealed;
attributes are not.

A bounded adversarial experiment then measured it against an **independently
computed expected viewport** (007-A §5 forbids comparing against another PPU
rendering): a full-height artifact up to 8 pixels wide, during 8 of every 16
scroll phases, 7 pixels under the best schedule.

**007-B §2 accepted Option A** — a bounded residual seam as an accepted
provisional presentation limitation, subject to owner playtesting — and §3
mandated the measured best schedule: late at phase 0, early afterwards.

### The addendum's item 3, and why it mattered

007-B's review addendum asked that the pixel oracle be hardened so a systematic
palette error could not pass through its learned colour equivalence. It could
have, two ways: the mapping was learned from the same pixels it judged, and it
never checked injectivity, so a palette *swap* was invisible. Both are closed,
plus a dominance threshold. **The figures did not move** — the ≤7 px the
acceptance rests on survives a calibration that cannot launder it.
`ATTRIBUTE_STREAMING.md` §2a.

---

## 4. The budgets — both of them

007 §13 required the vertical-blank budget be **re-derived by measurement**
rather than inherited. It was, and the first attempt measured the wrong
interval, which is worth recording because it nearly caused a bad decision.

### 4.1 The vertical blank

Timing the *whole* NMI gives `1,276 + 15.9 × queue_bytes` cycles, which at the
measured peak reports 2,217 of 2,273 — an apparent margin of 56 cycles, and at
one revision an apparent *overrun*. **That is the wrong interval.** The
handler's last PPU write is the second `PPUSCROLL` store; `input_poll`,
`apu_tick` and the counters follow it, touch no PPU register, and may
legitimately run once rendering has resumed. Timing entry to the final scroll
write:

```
vblank-critical cycles = 671 + 15.88 × queue_bytes
```

| | |
|---|---|
| Ceiling | **100 queue bytes** (2,273 − 13 interrupt entry − 671 fixed) |
| **Budget `Q_BUDGET_WORLD`** | **84** — the worst single crossing plus room |
| At the 84-byte bound, worst shape | 2,032 cycles incl. entry, **89.4%**, margin 241 (10.6%) |
| At the 36,230-frame peak of **79** bytes | 1,953 cycles incl. entry, **85.9%**, margin 320 (14.1%) |
| At the 1,600-frame peak of 59 bytes | 1,622 cycles, 71.4%, margin 651 (28.6%) |

**Lower than M0's 96**, because 96 would leave 65 cycles and 65 cycles is not a
margin anyone can document. Enforced at runtime by `stream_queue_bytes`, which
refuses a command **whole** and counts the refusal; both enforcement tests were
confirmed to fail with the gate bypassed.

### 4.2 The main thread — the budget that was actually being violated

§13 asked about the vertical blank. **The vertical blank was never the binding
constraint.** Streaming's expensive work runs on the main thread, by design, and
a line can sit inside the 84-byte VRAM budget while overrunning the frame.

Measured with the ROM's own `spare` counter: a column crossing consumed **the
entire main-thread slack** at worst (min spare 0 of ~1,835), costing
14,500–22,100 cycles. Two scheduling defects followed, neither visible in runs
shorter than ten minutes:

| Defect | Rate | Consequence |
|---|---|---|
| A frame serviced **both** axes | 2 in 3,000 | 84 + 48 = **132 queue bytes** against 84; ~30,000 cycles against 29,780 |
| A frame appended after a **missed deadline** | 36 in 36,230 | the NMI gates `queue_flush` on `nmi_ready`, so the stale line stayed and the next append was refused |

Both are now prevented. **A refused attribute update is permanent**, because
`attr_mirror` records it as sent and skip-if-unchanged then declines to repair
it — so counting a refusal was not the same as handling it.

| After the fix, **36,230 frames** | |
|---|---|
| missed deadlines | **0** (was 36) |
| updates refused | **0** (was 48) |
| queue peak | **79** of 84 |
| tile columns / rows streamed | 1,692 / 1,526 |
| min spare on a column frame | **685** (was 0) |
| camera, final vs limits | (393, 704) against (768, 720) |

---

## 5. Defects found, and the pattern in them

Twelve in the engine, all found by **measurement against the compiled map or
the ROM's own counters**, none by reading the code.

| Defect | How it hid |
|---|---|
| Signed `player_off_x` added as unsigned | M1-B's 8-bit arithmetic wrapped mod 256 to the right answer; the 16-bit camera jumped a full screen |
| `attr_shift` column bit via `lsr` gave 0/1 not 0/2 | quadrants overlapped |
| `str_vcol` never set on the column path | every attribute write hit the wrong column, and skip-if-unchanged then reported them redundant — the bug looked like an optimisation working |
| `attr_stage` 8 bytes where 16 were needed | stepping by 4 touched one vertical half only |
| `attr_stage` indexed from the camera, not the attribute grid | wrong whenever `cam_trow` was odd — half the time |
| Quadrant rows paired 2k/2k+1 into byte k | valid only when `cam_trow ≡ 0 (mod 4)`; **permanently** destroyed a neighbour's palette |
| Camera tile position kept in `tmp6`/`tmp7` | the attribute pass clobbered it, so every column crossing also looked like a row crossing |
| Scene prep wrote world row `r0+i` at physical row `i` | terrain shifted by a few rows still looks like terrain |
| `stream_row_attrs` shared a borrow | — |
| A frame serviced both axes | 2 in 3,000 frames |
| Appending after a missed deadline | 36 in 36,230 frames |
| Scene prep gave the leftmost attribute quadrant to the **aliased** column instead of the visible one | only at `cam_x = 0`, i.e. only on maps whose camera cannot move — so only the Mesen qualification could see it |

**The pattern.** Three were actively disguised by a correctness mechanism — the
skip-if-unchanged check, `attr_mirror`, or the plausibility of shifted terrain.
Three were written from the structure of the *column* rather than of the
*attribute table*. Two needed ten emulated minutes to appear at all. One was
invisible to every Python test because the large map's spawn happens to put the
camera at x = 40 rather than 0 — an incidental property of one fixture that
turned out to be load-bearing for the coverage.

That is the case for the displayed-region oracle, the stability run and the
independent Mesen qualification all existing, and for preferring measurement to
inspection in this codebase. **Each of the three found defects the others could
not.**

Four defects were in my own **test and experiment** code, recorded in
`ATTRIBUTE_STREAMING.md` §7 — including a worst-case "masked" measurement taken
after the mask was switched off, which the architect caught (addendum item 5).

---

## 6. Verification status, by evidence class

The project's honesty rule is that a claim may not be promoted above its
evidence. Precisely:

| Class | What it covers | Status |
|---|---|---|
| `Host*` | the artifact is well formed; map and sprite pipelines reject bad input | pass |
| `Tool*` | the verification emulator | pass, unchanged |
| `Emulated*` | `EmulatedCameraTracking`, `EmulatedWorldAttributePalettes`, `EmulatedWorldNametableTiles`, `EmulatedProductionVblankBudget`, `EmulatedStreamingScheduler`, `EmulatedWorldStability` (36,200 frames), plus the M1-B player classes | pass |
| independent emulator (Mesen 2.1.1), **authentic** | all five world items: scene correctness on every map through the ring, the player, scrolling with 20 continuous captures, the frame budget, and a 110-second stress run | **pass, 223 checks, 0 failed** — this *is* evidence about the engine |
| independent emulator (Mesen 2.1.1), instrumented | the attribute seam experiment, with the hardened oracle | pass, 3 checks — **instrumented mode, not evidence about unmodified gameplay** |
| **physical hardware** | — | **never attempted.** No claim is made |

**Sampled, not exhaustive** (addendum item 6): the displayed-region oracle
checks every displayed attribute *quadrant* — all 16 × 15 of them — against the
compiled map. It does **not** compare rendered pixels; the Mesen experiment does
that, on a fixture, in instrumented mode. So the quadrant-level claim is strong
and general; the **pixel-level ≤7 px claim rests on one instrumented fixture**.

### 6a. Authentic-mode qualification of the shipped ROM

`qualify_scroll_visual.lua`, **authentic** mode — the harness replaces the
memory-write, state-injection and cheat entry points, so this cannot have
touched the ROM's execution. 13 checks, 0 failed, 20 screenshots through the
motion. What it established on the real artifact:

| | |
|---|---|
| Mirroring | `$A000 = $01`, the approved stacked arrangement, **asserted in force** |
| Mask | `ppu_mask = $1C` — bit 1 clear, so the leftmost 8 background pixels are blanked |
| Sprites at the left edge | **not** clipped (`PPUMASK` bit 2 set), so the player stays visible in the masked strip. 007-A §8 asked for this interaction to be documented; it is a deliberate choice, and the two bits are independent |
| Horizontal travel | camera 40 → 385 |
| Vertical clamp | `cam_y` reached 720 and stopped, which is `cam_max_y` exactly |
| Corner behaviour | cam (400, 720), clamped |
| **VRAM updates refused** | **0** |
| **Missed frame deadlines** | **0** |

The last two are independent corroboration of §4.2's scheduling fixes under an
emulator that shares no code with the verification emulator.

### Residual seam in the shipped renderer, on the coherent map

| Direction | Worst | Where | Frames |
|---|---|---|--:|
| right | one quadrant | screen x 8–15 | 24 of 96 |
| left | one quadrant | screen x 8–15 | 4 of 96 |
| down / up | none | — | 0 |
| **stationary** | **none** | — | **0 of 120** |

**Correction to an earlier claim of mine.** I reported stationary behaviour as
clean on the strength of the table above, which was measured on the large map
only. It was not the whole story: scene preparation had a defect that showed an
8-pixel wrong-palette column at screen x 8–15, full height, **with the camera
stationary at the origin**, on every map whose camera cannot move off zero.
`ATTRIBUTE_STREAMING.md` §3b. It is fixed and has a direct regression test;
the table above is now true of the shipped ROM, but it was not when I first
presented it.

The low counts are a **content effect**, not an architectural improvement: the
seam appears only where two metatile columns sharing a quadrant use different
palettes. The adversarial fixture's **8 of 16 phases remains the bound.**

Vertical scrolling is seam-free in the production ROM, including across the
physical nametable boundary and the row-59 wrap.

---

## 7. What is NOT qualified

Stated because §5 forbids silently claiming compatibility.

* **Only 1 px/frame.** `world.inc` documents 2, 4 and 8 px/frame as supported
  *movement* configurations; none is streaming-qualified. At 2 px/frame a line
  is needed every 4 frames, so the one-frame deferrals in §4.2 have half the
  room to absorb.
* **No headroom analysis for a second entity, NPCs, animated terrain or music.**
  All would take main-thread time on the same frames. §12 forbids claiming
  unimplemented features have been timing-qualified.
* **Negative controls have now been run** for all four oracles — three Python
  and the Mesen pixel oracle — including one that pins the masked-column
  exemption to exactly one column. `ATTRIBUTE_STREAMING.md` §2a. What remains
  uncovered is stated there: a palette permutation applied *uniformly* to the
  whole frame is invisible to colour-equivalence by construction, and is checked
  instead by comparing palette RAM against the tileset.
* **A test that does not exist cannot fail.** During this milestone a careless
  span-based edit deleted `EmulatedWorldStability` outright, and the suite
  reported 392 tests and OK without it. `HostDocumentedTestsExist` is now the
  tripwire: a test class named in the architecture or milestone documents must
  resolve to a real class. It only protects classes the documents name, which
  is why the table above names them.
* **Nothing about real hardware.** Optional M9.

---

## 8. Open items before this can be offered for acceptance

1. ~~§7's visual qualification under Mesen in authentic mode~~ — **done**, see
   §6a. The remaining gap is that the adversarial *fixture* captures are
   instrumented; the adversarial content inside the coherent map is authentic.
2. §16's negative controls — **done**, see §7's note. Bringing the five Mesen
   world items back to green required fixing
   **nine superseded assertions** that were asserting M1-B behaviour — the
   fixed viewport, the view-derived spawn, the scroll pinned to the origin, the
   single-nametable scene load, map format version 1, and the screen-to-VRAM
   mapping the ring replaced. Several had been *passing* for the wrong reason,
   which is worth more attention than the ones that failed.
3. §19's release package and §22's 20-item handoff.
4. **Owner playtesting of the residual seam**, which is what 007-B §2's
   acceptance is explicitly subject to. Whether 7 moving pixels at the extreme
   edge read as "an NES game" or as "a bug" is not an engineering judgement.

**No M1-C work is offered as complete until those are done.** This report
describes an implementation that is verified at the levels in §6 and nothing
beyond them.
