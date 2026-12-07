# M1-C — engineering handoff

**Authority:** Engineering Assignment 007 §22, with 007-A, 007-B and 007-B's
review addendum.
**Branch:** `m1c-camera-streaming`. **Not merged, not tagged, not pushed.**
**Date:** 2026-12-07

> **A note on the numbering.** §22 enumerates twenty items. That enumeration is
> not recorded anywhere in the repository, so this document is organised by the
> engineering surface rather than by the assignment's numbers, and each section
> says what it answers. **If §22's list differs from this organisation, the
> mapping needs checking before this is treated as responsive to it.** Nothing
> here is withheld; the risk is only that something §22 asked for is filed
> under a heading that does not obviously match.

Companion documents: `M1C_REPORT.md` (status and evidence classes),
`ATTRIBUTE_STREAMING.md`, `MAP_STREAMING.md`, `CAMERA_SYSTEM.md`,
`NAMETABLE_MANAGEMENT.md`, `PRODUCTION_FRAME_TIMING.md` §4.

---

## 1. What was added, and where

| File | Lines | Role |
|---|--:|---|
| `src/world/camera.s` | 402 | tracking, 16-bit signed clamping, the committed camera |
| `src/world/stream.s` | 2,177 | the VRAM ring, incremental column/row streaming, attribute streaming, the budget gate |
| `assets/world/maps/expanse.json` | — | 64 × 60 metatiles, 16 screens, 3,976 bytes compiled |
| `tools/container/harness/qualify_scroll_visual.lua` | — | authentic-mode visual qualification |
| `tools/container/harness/experiment_attr_seam.lua` | — | the bounded instrumented seam experiment |

Modified: `player.s` (confinement removed, screen position made camera-relative
and signed), `demo.s` (mirroring, scene prep, main-loop order), `renderer.s`
(sprite CHR registers, spawn from the header), `ram_world.s`, `world.inc`,
`gen_world_assets.py` (map format 2, spawn validation).

## 2. Movement is unchanged

1 px/frame, 16 frames/step, ~3.756 metatiles/s, `WALK_FRAMES` 8. 007-B §6
requires it. Of the four behaviours frozen by `M1B_HOLD.md` §2 — speed,
directional animation, input buffer, viewport confinement — only confinement
changed, and 007 §8 requires that.

## 3. The architecture is forced, not chosen

Horizontal mirroring (`$A000 = $01`), 32 × 60 virtual tilemap, horizontal seam
hidden by clearing PPUMASK bit 1. 2 KiB of nametable RAM means the screen
consumes a whole axis either way; PPUMASK can hide only the **left** 8 pixels,
so the seam must be horizontal, so the nametables must be stacked.
`docs/decisions/0003` §2. Approved by 007-A §2.

**Cost: 8 pixels of the left edge show the backdrop permanently.** Playfield
248 × 240.

## 4. The ring has two different moduli

Columns modulo **32** and stay in the same physical nametable (coarse X wraps at
31 and toggles a bit this mirroring ignores — *this is the aliasing*). Rows
modulo **60** and do cross (coarse Y wraps at **29**, not 31, and toggles the
nametable select). A nametable has **30** usable tile rows, which is why the
map is 60 rows and not 64.

## 5. The vertical blank is not the binding constraint

```
vblank-critical cycles = 671 + 15.88 × queue_bytes
```

Ceiling 100 queue bytes; **`Q_BUDGET_WORLD` = 84**; measured peak 74 bytes at
**70.7%** of the vertical blank. Lower than M0's 96 because 96 leaves 65 cycles,
which is not a documentable margin.

**Time entry to the last PPU register write, not the whole handler.**
`input_poll`, `apu_tick` and the counters follow it and touch no PPU register.
Timing the whole handler overstates by ~610 cycles and produced one false
overrun report and one reverted change.

## 6. The main thread's frame IS the binding constraint

A column crossing costs 14,500–22,100 cycles of a 29,780-cycle frame. Measured
with the ROM's own `spare` counter: idle frames leave ~1,835 spin iterations, a
column frame left **0** at worst before the fixes and **685** after.

## 7. Two scheduling rules, both load-bearing

* **One line per FRAME, not one per axis.** A frame servicing both needed
  84 + 48 = 132 queue bytes and ~30,000 cycles. Happens without diagonal
  movement, because a direction change can leave one axis pending.
* **Never append to an occupied queue.** The NMI gates `queue_flush` on
  `nmi_ready`, so a missed frame leaves its line behind; appending on top of it
  turned a one-frame hiccup into permanent corruption.

Each costs one frame of latency, absorbed because the cursors are **compared,
not counted**.

## 8. A refused attribute write is permanent

`attr_mirror` records a byte as sent when it is queued, so skip-if-unchanged
declines to repair it. **Counting a refusal is not handling it.** `str_overflow`
must be zero; a non-zero value is a defect, not a slow frame.

## 9. The attribute seam, and what was accepted

Up to **7 px** wide, full height, at one edge, during 8 of 16 scroll phases on
an adversarial fixture — 24 of 96 frames travelling right on coherent content.
**007-B §2 accepted it as a provisional presentation limitation subject to owner
playtesting.** 007-B §3's schedule (late at phase 0, early afterwards) is
implemented. No content constraint is imposed; 007-A §10 forbids it and it would
reintroduce the M1-A defect's shape.

## 10. Three verification mechanisms, each of which found defects the others could not

| Mechanism | Found |
|---|---|
| Displayed-region oracles (Python) | the quadrant-pairing defect, `attr_stage` misalignment, `str_vcol`, scene-prep ring mapping |
| Stability run, 36,230 frames | both scheduling defects — 2 and 36 occurrences per thousands of frames |
| Mesen qualification, authentic | the scene-prep attribute conflict, visible only at `cam_x = 0` on maps whose camera cannot move |

**Keeping all three is the recommendation**, and the reason is in that table.

## 11. Twelve engine defects

Listed with their disguises in `M1C_REPORT.md` §5. The three worth carrying
forward:

* **Signed `player_off_x` added as unsigned.** M1-B's 8-bit arithmetic wrapped
  to the right answer; the 16-bit camera jumped a full screen. **Widening an
  arithmetic path exposes sign bugs the narrow path absorbed.**
* **Quadrant rows paired 2k/2k+1 into byte k.** Valid only when
  `cam_trow ≡ 0 (mod 4)`. Written from the structure of the column rather than
  the attribute table.
* **Scene prep gave the aliased column the shared quadrant.** Visible only at
  `cam_x = 0`; the large map's spawn at x = 40 hid it from every Python test.

## 12. RAM

Zero page **133** of 256 (87 at M1-B); working memory **421** of 1,024 (149);
internal RAM ~1,066 of 2,048. **Nothing scales with map area.** The M1-C
estimate in `0003` §9 was ~100 and ~310 — low by 2.6× and 2.1×, and the gap was
bookkeeping the estimate did not name. `PRODUCTION_MEMORY_MAP.md` §2d, §3, §5.

## 13. Map format 2

Adds a validated `spawn`. The pipeline **refuses** a spawn on a non-enterable
metatile (three rejection tests). M1-B derived the start as the viewport centre
and put the player inside a tree on the large map.

## 14. Automated verification

| | |
|---|---|
| Python suite | **397 tests, 0 failures**, stability and the negative controls included (see §19 for the caveat that matters) |
| Stability | **36,230 frames**, 0 missed deadlines, 0 refusals, queue peak 74 |
| Determinism | `make world-validate`, both builds byte-identical |
| Mesen, authentic | five world items: `world` 103, `world-player` 72, `world-scroll` 13, `world-timing` 13, `world-stress` 22 — **223 checks, 0 failed** |
| Mesen, instrumented | the seam experiment, 3 checks, hardened calibration |

## 15. Nine superseded assertions had to be corrected

The fixed viewport, the view-derived spawn, scroll pinned to the origin, the
single-nametable scene load, map format version 1, and the screen-to-VRAM
mapping the ring replaced. **Several had been passing for the wrong reason**,
which deserves more attention than the ones that failed — a test that passes
because two values coincide on one fixture is measuring the fixture.

## 16. What is NOT qualified

* **Only 1 px/frame.** 2, 4 and 8 px/frame are supported *movement*
  configurations and none is streaming-qualified. At 2 px/frame the one-frame
  deferrals in §7 have half the room.
* **No headroom analysis for a second entity, NPCs, animated terrain or music.**
  All take main-thread time on the same frames.
* ~~Negative controls~~ — **done** for all four oracles;
  `ATTRIBUTE_STREAMING.md` §2a states the one class they cannot cover.
* **Nothing about real hardware.** Optional M9. No claim is made.

## 17. Owner-facing release

`make world-package` builds it. `DEMO_QUICK_START.md` has been rewritten for
M1-C and now **leads with the one thing only the owner can judge**: the left
edge while walking sideways, and whether the residual palette seam reads as an
NES game or as a bug.

## 18. Repository status

Branch `m1c-camera-streaming`, **not pushed, not merged, not tagged**. The
reported remote-branch discrepancy and the incorrect `M1A-release-demo` tag are
**left unchanged**, per 007-A §10. No existing tag was moved or deleted.

## 19. A test I deleted, and the tripwire that now prevents it

A careless span-based edit removed `EmulatedWorldStability` outright. The suite
reported **392 tests and OK without it**, because a test that does not exist
cannot fail — the same failure mode this milestone documents in engine code.

`HostDocumentedTestsExist` now asserts that every test class named in the
architecture or milestone documents resolves to a real class, and was confirmed
to fail when one is removed. It protects only classes the documents name, which
is why they are named.

## 20. Before this can be offered for acceptance

1. ~~§16's negative controls~~ — done.
2. ~~§19's release package~~ — built: `release-demo`, build id `A72CCAE7` from a
   clean tree, 9 files, SHA256SUMS included.
3. **Owner playtesting of the residual seam** — what 007-B §2's acceptance is
   explicitly subject to, and not an engineering judgement.

**No part of M1-C is offered as complete.** It is verified at the levels in
`M1C_REPORT.md` §6 and nothing beyond them.
