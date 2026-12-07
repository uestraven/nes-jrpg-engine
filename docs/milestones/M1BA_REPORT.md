# M1-B movement tuning — engineering handoff

Engineering Assignment 006-A. Owner-directed walking-speed reduction.

**Date:** 2026-12-07
**Branch:** `m1b-player-movement`
**M1-C:** not authorised, not begun.

---

## 1. Movement configuration changes

One block of four constants in `src/world/world.inc`. Nothing else about
movement was touched.

| Parameter | Before | After | Approved |
|---|---:|---:|---|
| `MOVE_PX_PER_FRAME` | 2 | **1** | yes |
| `MOVE_STEP_FRAMES` | 8 | **16** | yes |
| `MT_PIXELS` | 16 | 16 | unchanged |
| `WALK_FRAMES` | 4 | **8** | §3, cadence adjustment |

**Two invariants are now enforced by the assembler**, not only by tests:

```asm
.assert MOVE_PX_PER_FRAME * MOVE_STEP_FRAMES = MT_PIXELS, error, ...
.assert MOVE_STEP_FRAMES = WALK_FRAMES * 2,    error, ...
.assert MOVE_STEP_FRAMES > 1,                  error, ...
```

A bad configuration **fails the build**, which is stronger than failing a test
because it cannot produce a ROM at all. Verified by building a deliberately
broken configuration (`MOVE_STEP_FRAMES = 12`) and observing ca65 refuse it
with both messages.

### Supported configurations — §3 "document the supported configurations"

| px/frame | frames/step | `WALK_FRAMES` | ms/metatile | metatiles/s | |
|---:|---:|---:|---:|---:|---|
| **1** | **16** | **8** | **266.2** | **3.756** | **default, owner-approved** |
| 2 | 8 | 4 | 133.1 | 7.512 | the previously accepted speed |
| 4 | 4 | 2 | 66.6 | 15.025 | |
| 8 | 2 | 1 | 33.3 | 30.049 | |

16 px/frame in one frame is arithmetically legal and **excluded**: the step
would complete in the frame it began, the walk cycle could not divide it into
two poses, and the character would teleport a metatile at a time.

`test_every_documented_configuration_satisfies_the_invariants` checks every row
against the same relationships the assembler enforces, so this table cannot
drift into advertising something that would not build.

**Speed remains configurable for future games** (§2): a game changes these four
numbers and nothing else. The constants are engine-owned and carry no map,
tile or character name.

---

## 2. Measured movement distance and duration

Measured, not asserted — frame by frame, in two independent emulators.

### Under Mesen, authentic controller-driven execution

```
INFO measured walking speed: 1 px/frame x 16 frames = 16 px per step,
     266.2 ms per metatile, 3.756 metatiles/second at 60.0988 fps
```

| Check | Result |
|---|---|
| Travel on frame 1 of input | **1 pixel** — immediate initiation |
| Step counter on frame 1 | **15** — already ticked |
| Pixel rate, each of frames 1–15 | **exactly 1 px**, 0 deviations |
| Step incomplete at frame 15 | yes |
| Step complete at frame 16 | yes |
| Distance | **exactly one metatile**, 0 on the other axis |
| Aligned afterwards | `player_off_x` = 0, `player_off_y` = 0 |

### Under this project's emulator, per frame

```
frame   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16
off_y  -1  -2  -3  -4  -5  -6  -7  -8  -9 -10 -11 -12 -13 -14 -15   0
step   15  14  13  12  11  10   9   8   7   6   5   4   3   2   1   0
```

and `mt_y` decrements at frame 16. The expected values are **derived from the
configuration**, so this measures the engine against its own declared speed
rather than against a number typed into a test.

### Continuity

| | |
|---|---|
| Frames with no step in progress while a direction was held, over 4 metatiles | **0** |
| Step-counter restarts observed by Mesen over 4 steps | **3+**, consecutive |
| Metatiles walked while held for 64 frames | **4**, exactly |

---

## 3. Animation cadence adjustments

`WALK_FRAMES` 4 → 8. The reasoning matters more than the number:

**The cadence is a distance, not a duration.** `WALK_FRAMES ×
MOVE_PX_PER_FRAME` is the ground covered per footfall, and at every supported
configuration it is **8 pixels — half a metatile**. The stride is therefore
unchanged; the character takes longer between footfalls and covers the same
ground, which reads as *slower* rather than as *wrong*.

Leaving `WALK_FRAMES` at 4 would have doubled the paces per metatile: a scurry
at half speed.

### Measured cadence

Runs of consecutive identical poses over 64 held frames, in both emulators:

```
pose 1 for 7 frames, pose 2 for 8, pose 1 for 7, pose 2 for 8, ...
```

Seven and eight rather than eight and eight: `player_walk` is set when a step
begins and decremented in that same frame, and the boundary frame starts the
next step and its pose. One frame in sixteen — 17 ms. **Left alone
deliberately**; the accepted build had the same structure at 3 and 4 frames,
where the asymmetry was proportionally four times larger and was not reported.
The tests accept `WALK_FRAMES` or `WALK_FRAMES - 1` and say why.

| Check | Result |
|---|---|
| Standing pose while idle | `POSE_STAND` |
| Standing pose ever seen while walking | **never** |
| Pose changes over 64 frames of walking | 8 runs, alternating |
| Every run about `WALK_FRAMES` long | yes, 0 deviations outside 7–8 |
| Footfall covers half a metatile | yes |

---

## 4. Memory and timing impact

**None**, and that is a measurement rather than an inference. The per-frame
work is identical — one controller read, one step advance, one animation tick,
one metasprite composition, one OAM DMA — and a slower walk spreads the same
cost over more frames.

Re-measured after the change:

| | Before | After |
|---|---|---|
| Zero page | 87 bytes | **87** |
| Working memory (BSS) | 149 bytes | **149** |
| Steady-state VRAM bytes/frame | 0.00 | **0.00** |
| OAM DMA per frame | 1.00 | **1.00** |
| Main-thread slack | 1,900 iterations ≈ 26,600 cycles | **1,900** |
| Scene load VRAM bytes | 1,044 | **1,044** |
| Missed frame deadlines | 0 | **0** |

### Native PPU timing compliance

Classified over six metatiles of walking under Mesen:

| | |
|---|---|
| `raster-bad` (written while rendering) | **0** |
| `prerender` | **0** |
| OAM DMA bursts | **112**, all classified `vblank` |
| PPU accesses in the window | 29,232, of which 28,672 are OAM DMA writes |

### Mapper state preservation

| | |
|---|---|
| MMC3 shadow before vs after movement | **identical** (`0,2,4,5,6,7,0,1`) |
| `mmc3_ram_prot` | **`$C0`** — PRG RAM enabled and write protected, as at boot |
| Background, sprite rendering, vblank NMI | all still enabled |

---

## 5. Automated regression results

**372 tests, OK**, 317.4 s. Up from the 361-test baseline, which is preserved
in full.

| Class | Count |
|---|---|
| `Host*` | 173 |
| `Tool*` | 64 |
| `Emulated*` | 135 |

New coverage, one test per item Assignment 006-A §5 lists:

| §5 item | Test |
|---|---|
| Exact 16-pixel distance | `test_one_step_takes_the_configured_frames_and_moves_one_metatile` |
| Exact 16-frame duration | same, asserting `len(offsets) == STEP_FRAMES` |
| Continuous walking, no inter-step delay | `test_there_is_no_pause_between_steps` |
| Immediate initial response | `test_movement_begins_on_the_first_frame_of_input` |
| Brief directional input | `test_a_brief_press_completes_exactly_one_step` |
| Sustained directional input | `test_a_sustained_press_keeps_walking_until_released` |
| Direction changes | `test_changing_direction_mid_walk_finishes_the_step_first` |
| Stopping behaviour | `test_releasing_input_stops_at_the_next_metatile` |
| Collision and blocked movement | `test_a_solid_metatile_stops_the_player`, `test_water_stops_the_player` |
| Walking animation cadence | `test_the_walk_cadence_matches_the_configuration` |
| Standing animation | `test_standing_still_uses_the_standing_pose` |
| Viewport confinement | `test_the_player_cannot_leave_the_fixed_viewport` |
| Map and region selection | `test_changing_region_moves_the_player_with_the_viewport` |
| The approved default is what is built | `test_the_owner_approved_default_speed_is_what_is_built` |

**Frame counts in the emulated tests are now derived from the configuration**
rather than written out. A test that hardcoded 16 would stop testing the
engine's actual step length the moment the speed moved again.

### Five pre-existing tests failed on the first run, and the engine was right

They held a direction for a literal 10 or 12 frames — enough to complete an
8-frame step, not a 16-frame one. Diagonal priority, the diagonal refusal and
the input buffer all behaved correctly; the tests were measuring too early.
Corrected to derive their counts. Recorded because a test failure after a
parameter change is exactly the moment to check which side is wrong.

---

## 6. Mesen qualification results

**212 assertions across 4 items, 0 failed**, all in **authentic** execution
mode — every movement is a controller press through `emu.setInput`, and the
harness guard replaces the mutating entry points.

| Item | Assertions | Wall clock |
|---|---|---|
| `world-render` | 110 | 2.0 s |
| **`world-player`** (new) | **67** | 7.7 s |
| `world-timing` | 13 | 4.5 s |
| `world-stress` | 22 | 92.0 s |

`qualify_world_player.lua` is new and exists because §5 asks for verification
through automated tests **and** authentic controller-driven Mesen execution.
The two emulators are independent — one written for this project, one widely
used — so a shared bug would have to exist in both. It derives the step length
from its arguments and cross-checks it against measured behaviour, so it stays
correct if the speed changes again.

### Stability run

18,210 frames, 303.0 emulated seconds, the player walking for **15,420** of
them.

| | |
|---|---|
| Scene loads | 93 |
| Logical position changes between samples | **135** |
| Facings exercised | **4 of 4** |
| Refused steps | 11,955 |
| Times outside the fixed viewport | **0** |
| Times inside a blocking metatile | **0** |
| OAM anomalies | **0** |
| Invalid PPU accesses | **0** in 3,720 sampled frames |
| Missed frame deadlines | **0** |
| Engine errors | **0** |

---

## 7. Release ROM

```
release-demo/jrpg-engine-demo.nes
786,448 bytes
sha256  d408ba60c839c07c52d3a04fd9e9596a6fbfcafc4572d8d45cebc568fabf5c69
```

| | |
|---|---|
| **Source revision** | `1c18b306` |
| **Manifest build identifier** | `1C18B306` |
| **ROM SHA-256** | `d408ba60c839c07c52d3a04fd9e9596a6fbfcafc4572d8d45cebc568fabf5c69` |
| Working tree at build | **clean**, verified before packaging |
| Package checksums | **8 of 8 verified** |
| Determinism | both ROM targets byte-identical across independent clean builds |
| Reference emulator configuration | `release-demo/reference-emulator/` — contract and generated settings |
| Controls and validation instructions | `release-demo/DEMO_QUICK_START.md` |

The diagnostic ROM remains unchanged apart from its embedded build identifier,
asserted by `HostDiagnosticRomUnchanged`.

---

## 8. Updated owner validation instructions

`release-demo/DEMO_QUICK_START.md`. What changed for this build:

* it states plainly that **this is half the speed of the build you played**,
  and that everything else about movement passed your review;
* it says the speed is four numbers in one place, lists the supported
  alternatives, and notes the animation adjusts itself so the stride always
  covers the same ground — so a further change is minutes of work;
* two new things to try: a single tap (exactly one metatile, stopped on the
  grid) and a direction change mid-step (the step in progress finishes first);
* two new fault descriptions: a **scurry** — legs moving faster than the
  character travels, which would be the cadence wrong rather than the speed —
  and **any pause between metatiles** while a direction is held.

§7's evaluation list maps onto it directly: comfort of the speed, input
responsiveness, continuous movement, stopping and turning, animation cadence,
map and region selection, and absence of new defects.

**Automated verification does not replace playtesting**, and nothing in §2–§6
above is evidence about how the speed *feels*.

---

## 9. Known defects and limitations

**No known defects in the delivered engine.**

Two defects were found and fixed during this work, both in the new Mesen
script, both mine, both found by running it rather than by reading it:

| Found | Nature |
|---|---|
| The harness holds buttons until explicitly cleared, and the script never released | A tapped step was measured as a held walk, so the step appeared to run long. The script now has named `hold`/`release` helpers and the comment says why. |
| The cadence check held `up` immediately after the collision check had deliberately left the player against a wall | Reported **zero pose changes as an animation defect** when it was a test defect. The direction is now chosen by finding one the player can actually walk in. |

Limitations, unchanged from `M1B_REPORT.md` §18 and restated because they bear
on what a playtest can conclude:

| | |
|---|---|
| 1 | The one-frame cadence asymmetry in §3 is **not** fixed. It is 17 ms and correcting it costs an instruction on the step-start path for no visible gain. |
| 2 | Fixed camera. The player is confined to the viewport; M1-C. |
| 3 | One entity, using 2 of the hardware's 8 sprites per scanline. Nothing is tested with a crowd. |
| 4 | `player_blocked` counts attempts, not obstacles, and scales with the frame rate rather than the walking speed — so it is **not comparable** between movement configurations. The figure fell from 13,803 to 11,955 across this change for that reason alone. |
| 5 | **Nothing here is evidence about real hardware.** Optional M9. |

---

## 10. Git commit identifiers

| Revision | |
|---|---|
| `1c18b30` | the owner-approved walking speed, 1 pixel per frame |
| `48b63dc` | M1-B architectural acceptance and validation hold |
| `548d142` | release provenance separated in the M1-B report |
| `ae28001` | M1-B documentation, handoff report and package |
| `861942d` | M1-B player entity, movement, collision, metasprites, animation |
| `d4739fd` | M1-A owner approval and palette-correction record |
| `04d06a5` | M1-B §4 palette correction |

Baseline: `m1a-complete` at `a1518f2`.

---

## 11. Repository status

| | |
|---|---|
| Branch | `m1b-player-movement` at `1c18b30` (plus this report) |
| Working tree | **clean** |
| `main` | `a1518f2` — **unchanged**, the `m1a-complete` baseline |
| Tags | `m0-complete`, `m1a-complete`. **No M1-B completion tag** |
| Merged into `main` | **no** |
| History rewritten | **no** |
| Pushed by this session | **no.** No `git push` was run |

**One earlier commit is on the remote**, pushed by the repository owner from
their own shell: `origin/m1b-player-movement` is at `04d06a5`, the §4 palette
correction. Everything after it — including all of this assignment — is local
only, and `origin/main` is 23 commits behind local `main`. Evidence and the
full account: `M1B_HOLD.md` §3.

---

**Stopping here for final owner validation.** The approved walking speed of
3.756 metatiles per second is implemented, measured in two emulators, and in
the playable ROM at §7.
