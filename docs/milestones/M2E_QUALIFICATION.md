# M2-E formal technical qualification — the scene-specific RAM overlay

**Assignment 021-C.** Formal technical qualification of the Headquarters-approved
288-byte scene-specific BSS overlay.

**M2-E IS NOT CLOSED.** 021-D Executive validation has not begun, nothing is
merged, tagged or published, and no functional combat exists.

**THE MESEN GATE NOW PASSES COMPLETE: 47 items, 2,410 checks, 0 items failed.**

**ONE ITEM FAILED WHEN THIS REPORT WAS FIRST WRITTEN AND THAT FAILURE IS NOT
ERASED.** The inherited `world-visibility` item failed on the frozen candidate
`3cc48cf`; 021-C.1 investigated it, 021-C.2 replaced its **proxy** criterion
with a **direct** one, and §4 below carries the original failing output, the
investigation, the corrected contract and the 29th control objective that now
holds the corrected oracle honest. **The oracle was made STRICTER, not
weaker** — the bound 021-C.1 forbade raising was removed rather than
loosened — and **no production executable changed at any point**: the ROM is
`3a78f482…` on the frozen candidate and on the corrected revision alike.

---

## 1. Frozen candidate identity

| | |
|---|---|
| branch | `m2e-scene-overlay` |
| 021-C frozen candidate | `3cc48cf9e631d8245b298f846a1047b6f3674623` |
| **final qualification revision** | **`33c1f17`** — the corrected visibility oracle and its 29th control. **Every result in this report was measured at this revision**; `3fbfaf5` then corrected the control driver's worktree handling (§8.4) and `4762403` is this report |
| what separates them | **six files: one harness script, two control scripts, the control driver and two investigation tools.** Zero changes under `src/`, `Makefile` or `config/` — verified by `git diff --stat` |
| working tree | **clean**, 0 modified files |
| **production ROM** | **`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`** |
| diagnostic ROM | `784cff3ec3de3121766bc982f3b9a2696e6b0e75f528ccdd1185ca6a6a8423a7` |
| overlay fixture ROM | `6ebb1966c6ff4deafd5956543edd90ae28c0ca8c647ce071a2fa6ea693195736` |
| toolchain | `cc65` pinned at source tag **V2.19** (the binaries self-report `V2.18`; the manifest records both) |
| Mesen | **2.1.1**, `Mesen_2.1.1_Linux_x64.zip`, SHA-256 `7a99475…`, image `nes-jrpg-mesen:2.1.1` |
| Python | 3.15.2 |

The production ROM identity matches the one 021-C §4 names. **No executable
change was made during 021-C or 021-C.2**, so the ROM identity is unchanged
across the whole qualification — including across the revision change §13a
reconciles.

Evidence: `evidence/m2e-qual/`, separate from 021-A's `evidence/m2e-overlay/`
and 021-B's `evidence/m2e-impl/`.

---

## 2. Full regression inventory and results

`make test-parallel` — the established complete gate, which reconciles its
inventory as set algebra over test identifiers.

```
tests expected / executed  1287 / 1287
passed                     1287
failed                     0
errored                    0
skipped                    0
expected failures          0
unexpected successes       0
TOTAL WALL CLOCK           1630.2 s   (4 workers, 0.89 parallel efficiency)
ROM SHA-256                3a78f48201cce2ed...
VERDICT: PASS -- inventory reconciled, artifacts unchanged
```

**Zero missing, zero duplicated, zero unexpected identifiers**, which the runner
treats as individually fatal rather than reporting a count.

### Every inventory change, explained

**Measured by collecting test identifiers without running them**, in each tree,
with the same definition the gate reconciles against — the collector's total
for this candidate is **1,287**, which is exactly what the gate executed.

| revision | collected | Δ | what changed |
|---|--:|--:|---|
| `e980821` — the revision M2-D's authoritative gate ran on | **1,211** | — | M2-D's published figure |
| `a04f4b8` | **1,215** | **+4** | `HostNegativeControlAnchors` — its four tests, added **after** that gate run and before closure |
| `334c5eb` — M2-D closure | **1,215** | 0 | verified by collection |
| `46aa581` — 020-G closure | **1,216** | **+1** | `test_control_validation_is_mandatory_for_a_qualification` |
| `fad70a8` — the merge, 021-A's baseline | **1,216** | 0 | tree identical to `46aa581` |
| 021-A, 021-A.1 | **1,216** | 0 | assessment and preservation only |
| 021-B | **1,270** | **+54** | +35 `test_host_world.py`, +19 `test_emulated_overlay.py` |
| **021-C** | **1,287** | **+17** | +17 `test_emulated_overlay_lifecycle.py` |

**Every test is accounted for and no file changed except those three.**
Collected per file, candidate against `fad70a8`:

| file | `fad70a8` | candidate | Δ |
|---|--:|--:|--:|
| `test_host_world.py` | 390 | **425** | **+35** |
| `test_emulated_overlay.py` | 0 | **19** | **+19** |
| `test_emulated_overlay_lifecycle.py` | 0 | **17** | **+17** |
| `test_emulated_battle.py` | 86 | 86 | 0 |
| `test_emulated_world.py` | 265 | 265 | 0 |
| every other file | — | — | **0** |
| | 1,216 | **1,287** | **+71** |

**M2-D's published 1,211 is correct for the revision it was measured on, and is
4 short of its own closure commit.** That is a pre-existing bookkeeping gap, not
an M2-E change: the four tests are `HostNegativeControlAnchors`'s, added by
`a04f4b8` after the authoritative gate had run. It is recorded here because §9
requires every inventory change be explained, and comparing 1,287 against 1,211
without it would leave four tests unaccounted.

### 021-C added no host test

**021-C's 17 additions are all emulated.** The host suite is **614** at this
candidate and was 614 at the end of 021-B.

| revision | host tests | |
|---|--:|---|
| `334c5eb` M2-D closure | **578** | |
| `46aa581` 020-G closure | **579** | **+1** |
| `fad70a8` 021-A's baseline | **579** | 021-A and 021-A.1 added none |
| 021-B | **614** | **+35**, all in `test_host_world.py` |
| `3cc48cf` this candidate | **614** | **+0** |

The 021-B report's "baseline before 021-B was 610" was wrong twice: 610 was a
mid-assignment count, and 021-A.1 added no host test. Corrected in that report.

**The host count is artifact-dependent and any figure must state its build
state.** `test_host_memory_map.py`, `test_host_signatures.py`,
`test_host_assets.py` and `test_host_rom.py` generate cases per ROM target, so
the *same revision* reports **525** with only `make world` built and **579**
after `make all`. That invalidates a careless cross-worktree comparison, and it
is how the 578/579 distinction was initially missed.

---

## 3. Mesen qualification

`make mesen-qualify` equivalent, pinned Mesen 2.1.1, all items.

| | M2-D accepted | frozen candidate `3cc48cf` | **final `33c1f17`** |
|---|--:|--:|--:|
| items | 44 | **47** | **47** |
| checks | 2,022 | **2,410** | **2,410** |
| items failed | 0 | **1** (§4) | **0** |

**All 44 accepted items are retained** and the three new overlay items add
**388 checks**. The complete 47-item suite was re-executed on the corrected
revision and reports `47 items, 2410 checks, 0 items failed`. Evidence:
`evidence/m2e-qual/mesen_full.log` (the **original**, retaining the failure)
and the corrected run, blobs and JSON under
`build/evidence/{authentic,instrumented}/`.

### 3.1 Production-authentic — `world-overlay`, 58 checks, 0 failed

The **unmodified production ROM**, driven entirely through the controller. No
emulated memory written, no state injected, no cheat, no save state.

**It reaches the EASTERN OVERWORLD CLAMP**, and every leg of the route is
asserted rather than assumed. Walking straight down column 8 from the authored
spawn steps onto the trigger at (8,14) and returns to the village — so the route
goes east of column 8 first, down to the river crossing at rows 14–15 (the row
asserted), then east. Reached `cam_shown_x == cam_max_x == 256` with `demo_map`
checked at every leg.

Verified: the overlay aliases **resolve through the generated prelude**
(`bov_base` = `$04A2`, `bov_last` = `$05C1`, both present — the thing R7 would
have broken); `attr_shadow` aliases the same address; `act_pending` and
`ent_def` are still the boundary bytes; player position, facing, map, region;
camera and clamp limits; transition suppression armed and no pending
transition; NPC population and zero refusals; CHR R1 never switches; the
background palette **byte-for-byte**; the first visible restored frame; OAM
composed; subsequent streaming on both axes with zero refusals; all 81 party
bytes; and the M2-D counters (`wtext_bad`, `wtext_refused`, `fade_refused`,
`pty_bad`, `demo_errors`) all zero.

**It does NOT claim reconstruction under overwrite.** §5.1 forbids presenting
the production ROM's unchanged memory during a battle as that evidence, because
the production build has no battle-side overlay writer. The item logs that as an
observation and says so explicitly in its own output.

### 3.2 Fixture-authentic — `overlay-fixture`, 205 checks, 0 failed

The isolated overlay-qualification ROM running **unmodified**; what differs from
§3.1 is the artifact, not the method. Its battle-side writer puts all 288 bytes
through the approved aliases with **executed 6502 instructions** and reads them
back.

| requirement | result |
|---|---|
| all 288 bytes written through battle-side aliases | yes, per round |
| both endpoints explicitly observed | `$04A2` by its pattern value, `$05C1` as the result block's final byte |
| all five poison patterns exercised | **5 of 5**, each asserted present |
| probe mismatch | **0** in every pass, every round |
| repeated battle transitions | **3 rounds** |
| exploration restored after each | map, position, facing, fade, rendering |
| valid subsequent streaming | both axes, `str_failed` 0, `str_overflow` 0 |
| party and shared state | 81 bytes intact, NVRAM untouched, `pty_bad`/`wtext_bad`/`demo_errors` 0 |

Reconstruction observed directly: the 256 shadow and mirror bytes no longer hold
the writer's pattern, and the mirror is a byte-for-byte copy of the shadow.

**EVIDENCE CLASS: about the ENGINE MECHANISM, not shipped gameplay.** An
observation on a fixture ROM describes the engine in a state no authored map can
reach. The fixture's **absence from the production ROM** is proved where it can
be — against the production linker map, by `HostOverlayFixtureIsolation`, which
checks `ovp_init`, `ovp_tick`, `ovp_pattern` and `overlay_probe` are all absent.

### 3.3 Instrumented — `world-overlay-poison`, 125 checks, 0 failed

**This script writes emulated memory.** Its evidence is in
`build/evidence/instrumented/` and **may not be cited as unmodified gameplay**.
It is the fourth instrumented script and is registered as such in
`REFERENCE_EMULATOR.md` §4a.

Five patterns — `$00`, `$FF`, `$AA`, `$55`, address-dependent — on the
**production** ROM. Per pattern: the injection is proved to have taken (288 of
288), the boundary bytes are untouched, the battle survives and still renders,
and after the return the 256 are reconstructed, the mirror copies the shadow,
`str_staged` is clear, position and facing are restored, the background palette
matches byte-for-byte, the frame is not blank, OAM is composed and streaming
works.

**The save-RAM transport is never used in this script**, because §5.3 forbids it
in any test claiming NVRAM integrity — the channel would overwrite the bytes
under test. Save RAM is read only: 64 bytes compared before and after all five
rounds, plus `mmc3_ram_prot`, all unchanged.

---

## 4. `world-visibility` — the original failure, the investigation, and the corrected oracle

**THIS ITEM FAILED AND THE FAILURE IS RETAINED HERE, NOT ERASED.** What follows
is, in order: the failure exactly as it was first reported on the frozen
candidate `3cc48cf` (§4, below); the 021-C.1 investigation that diagnosed it
(§4a); the 021-C.2 correction to the oracle (§4b); and the results on the
baseline, the candidate and two negative controls (§4c). **It did not "pass
before correction" and is not presented as having done so.**

**An INHERITED item, not one of the three added.** As first run it passed on the
accepted baseline and failed on the candidate.

| | baseline `fad70a8` | frozen candidate `3cc48cf` |
|---|---|---|
| `world-visibility` | **24 checks, 0 failed** | 24 checks, **1 failed** |

Original output retained at `evidence/m2e-qual/mesen_full.log`. The failing
check was `shadowOnWhileFlat <= 1` on **pass 2 of 3**:

```
FAIL visibility: pass 2 the ppu_mask SHADOW claimed rendering on 2 flat
     frames; more than one would mean the register really lagged a whole frame
```

| pass | baseline | candidate |
|---|---|---|
| 1 | 27 flat frames, shadow-on **1** | 27, **1** |
| 2 | 25 flat frames, shadow-on **1** | **26**, **2** |
| 3 | 25 flat frames, shadow-on **1** | 25, **1** |

### The diagnosis — measured, not argued

`tools/measure_scene_load.py` on both builds:

| | baseline | candidate | Δ |
|---|--:|--:|--:|
| worst scene load | 799,969 cyc | 799,970 cyc | **+1** |
| worst visible blank | 773,869 cyc | 773,870 cyc | **+1** |
| blank frames | 25.99 | 25.99 | **0** |

**The engine's forced-blank interval is unchanged to within one cycle.** And it
sits **436 cycles short of a 26-frame boundary** — 1.5% of a frame — while
`shadowOnWhileFlat` is counted at **frame granularity**, once per `H.wait(1)`.
So what moved is the sampling phase relative to the frame boundary, not the
blank.

**The consequence the bound exists to catch is measured ABSENT.** On the same
failing pass, the candidate still reports as PASS:

* `showed 0 flat frames AFTER the scene was visible` — **0**
* `the destination became visible after the forced-blank interval`
* `no frame deadline was missed` — **0**
* `a diagnostic selection must not leave a fade part way through` — **0**

A real post-load black frame is exactly what `lateFlat` tests directly, and it
is zero. The failing check is a **proxy** whose stated reasoning ("two or more
would mean the register really lagged a whole frame") is an inference from a
frame-granular count with a 436-cycle margin.

### What was deliberately NOT done, during 021-C

**The bound was not touched.** Weakening a proxy oracle to clear a result is
what 021-C §8.2 forbids in the analogous case, and the candidate was frozen. No
executable change was made either: the engine is correct. The item was reported
for disposition rather than cleared, which is how 021-C.1 and then 021-C.2 came
to be assigned. **021-C.2 did not raise the bound either** — §4b replaced the
proxy with a direct criterion and the result is stricter, not looser.

### What has not been isolated

**The precise origin of the few-hundred-cycle phase shift.** The scene load's
duration is identical to within one cycle, so the shift is upstream of it — in
the press-to-load phase — and the candidate's per-frame additions are the
guard's 6 cycles (`lda bt_phase` + `bne`) and the reload branch's 6
(`lda #BT_PHASE_OFF` + `sta`). Accumulated across the frames between passes that
is of the right order, **but the specific contribution is not isolated** and
this report does not claim it is.

### 4a. The 021-C.1 investigation — the chronology, measured

The question 021-C.1 set was whether the two shadow-on observations were a real
one-frame register lag or an artifact of **where in the frame the harness
sampled**. Instruction-level tracing of both builds answers it.

**On the failing pass the two builds are identical.** `tools/investigate_visibility.py`:

| | baseline `fad70a8` | candidate | Δ |
|---|---|---|--:|
| `ppu_mask` SHADOW written | frame 168, cycle **12,285** | frame 168, cycle **12,285** | **0** |
| physical `$2001` written | frame 168, cycle **27,418** | frame 168, cycle **27,418** | **0** |
| shadow → register delay | **15,133 cyc** | **15,133 cyc** | **0** |

15,133 cycles is **0.5081 of a frame**, and both writes land in **the same
frame** — the register does **not** lag a whole frame, and no frame boundary
falls between them. The register write is **24 cycles past the start of
vblank** (frame cycle 27,394), which is `ppu_render_on` tail-calling
`frame_begin`, waiting for vblank and writing PPUMASK directly — exactly as
CLAUDE.md records.

**So the shadow is on, for half a frame, inside the forced-blank interval, by
design.** Any frame-granular sampler that happens to read twice inside that
window counts 2; read once and it counts 1. That is the whole defect in the
old criterion, and it is a property of the sampler, not of the ROM.

**The sampling-phase source.** `tools/measure_scene_load.py` on both builds
gives the worst scene load as **799,969 vs 799,970 cycles** and the worst
visible blank as **773,869 vs 773,870** — one cycle each, **25.99 frames on
both**, which sits **436 cycles short of a 26-frame boundary** (1.5% of a
frame). A one-cycle change is enough to move which side of a frame boundary a
`H.wait(1)` lands on. The **specific** instruction contributing the cycle is
**not isolated** and this report does not claim it is; what is established is
that the forced-blank interval itself did not change.

**Direct consequence verification (021-C.1 §4).** The destination picture
completes at **Mesen frame 207** on the candidate and **206** on the baseline —
one frame later, in a build whose blank is one cycle longer. A **newly rendered
black frame** is distinguished from a **previously completed forced-blank
frame** by the register, not the shadow: `experiment_visibility_phase.lua`
reproduced the count of 2 and found the **physical register reading `$00` on
both samples**, consecutive, with **REGISTER-on-while-flat = 0 on both
builds**. Authentic execution was preserved throughout — observation only, no
emulated memory written and no state injected.

Evidence: `evidence/m2e-qual/world_visibility_disposition.txt` (both builds'
complete 24-check lists side by side, plus the investigation appended under
021-C.1).

### 4b. The corrected oracle contract — 021-C.2

`tools/container/harness/qualify_world_visibility.lua` was **modified, not
replaced**, and the reason is documented at the site with the cycle figures
above.

**Removed.** `H.check(shadowOnWhileFlat <= 1, …)` — a proxy with a
1.5%-of-a-frame margin. 021-C.1 forbade raising the bound to 2 and the bound
was **not** raised; the criterion was **replaced by a direct one**.

**Added.** `registerBits()`, reading `ppu.mask.backgroundEnabled` and
`ppu.mask.spritesEnabled` from `emu.getState()` — the **physical** register,
not the ROM's shadow byte.

**The register observation is attributed to the COMPLETED video frame.**
`emu.getScreenBuffer()` returns the last *completed* frame, so the sampling
loop brackets it: `regEntering` is the previous sample's register state and
`regNow` is this sample's, and a violation is counted **only when both show
rendering enabled**. A frame that was already black before rendering was
switched on cannot be charged to it, and a frame drawn with the bits on for its
whole duration cannot escape.

**The assertion is now `registerOnWhileFlat == 0`** — zero completed flat
frames rendered with the PPUMASK rendering bits enabled, reported as *"a real
black frame"*.

**`shadowOnWhileFlat` is retained as logged diagnostic evidence** and asserts
nothing, which is what 021-C.1 §5 required.

**Every other inherited assertion is preserved unchanged** — the map changed,
the flat-frame count is large enough that sampling did not start late, the
destination became visible after the forced-blank interval, zero flat frames
*after* visibility, no missed frame deadline, and no fade left part way
through. **Authentic execution is preserved**; the script still declares
`H.mode("authentic")`. **No production assembly, linker configuration or
gameplay was altered.**

### 4c. Results — baseline, candidate and both controls

| build / variant | `world-visibility` | the intended assertion |
|---|---|---|
| **accepted M2-D baseline `fad70a8`** | **24 checks, 0 failed** | `registerOnWhileFlat == 0`, all 3 passes |
| **M2-E candidate `33c1f17`** | **24 checks, 0 failed** | `registerOnWhileFlat == 0`, all 3 passes |
| `break_visibility_black_frame` (29a) | **24 checks, 10 failed** | **FAILS all 3 passes: 212 / 214 / 214 real black frames** |
| `break_visibility_transient_black` (29b) | **24 checks, 5 failed** | **FAILS all 3 passes: exactly 1 real black frame each** |

The corrected oracle therefore passes the build the old one passed, passes the
build the old one failed, and **fails a deliberately broken one through the
named assertion** — 3 of 29a's 10 failing checks and 3 of 29b's 5 are the
register criterion itself, quoted verbatim in the control logs.

**29b is the one that matters for strictness.** 021-C.2 §4 required proof that
the corrected oracle catches a **transient one-frame** rendering defect and not
only a permanently black destination. 29b clears `fade_level` one frame *after*
`load_scene` rather than before, so the destination is black for **exactly one
completed frame** and correct thereafter — and the oracle reports exactly 1,
three times out of three, while `became` and `lateFlat` still pass. **A
one-frame defect is visible to this criterion and was invisible to the old
one.**

29b also trips two collateral checks on pass 1 (the map did not change, and
only 1 flat frame was observed where ~27 are expected), which are artifacts of
the control's altered timing rather than the criterion; they are reported here
rather than filtered out.

Evidence: `evidence/m2e-qual/control_visibility_black_frame.txt`,
`control_visibility_transient_black.txt`, their must-pass halves, and
`control_visibility_sweep.txt`.

---

## 5. Lifecycle coverage matrix

Every §11C scenario, with the **reached state asserted** — §4 of 021-C is
explicit that pressing a button is not coverage.

| condition | test | environment | map / scenario | reached-state assertion | outcome |
|---|---|---|---|---|---|
| stationary map | `EmulatedOverlaySelectorLifecycle`, `…NpcLifecycle` | emulated, production ROM | village 16×15 | `cam_max_x == 0` | PASS |
| scrolling map | `EmulatedOverlayClampLifecycle` | emulated | overworld 32×30 | `cam_max_x == 256` asserted > 0 | PASS |
| nonzero camera | `…ClampLifecycle`, `…RepeatedLifecycle` | emulated | overworld | `(cam_x, cam_y) != (0,0)` asserted | PASS |
| horizontal clamp | `test_the_eastern_clamp…`, `test_the_western_clamp…` | emulated | overworld | committed camera `== (256,128)` / `(0,128)` | PASS |
| **eastern overworld clamp** | as above **and** `world-overlay` | emulated **and Mesen authentic** | overworld | `cam_shown_x == cam_max_x` | PASS |
| vertical clamp | `test_the_northern…`, `test_the_southern…` | emulated | overworld | `== (216,0)` / `(216,240)` | PASS |
| all four facings | `test_every_facing_is_restored` | emulated | overworld | `player_dir == DIR[name]` per facing, 4 distinct values | PASS |
| authored transition tile | `EmulatedOverlayTransitionTileLifecycle` | emulated | overworld arrival tile | an authored trigger is **adjacent**, suppression armed at the arrival tile | PASS |
| NPC population | `EmulatedOverlayNpcLifecycle` | emulated | selector-reached map with NPCs | `map_npc_count > 0` **and** `ent_count > 0` | PASS |
| authored NPC restoration | same | emulated | same | population and `ent_def` per slot after return; `npc_refused == 0` | PASS |
| pending interaction | `test_a_buffered_interaction…` | emulated | overworld | `act_pending`/`act_result` 0 after return | PASS |
| held input | `test_a_direction_held_through_the_exit…` | emulated | overworld | direction held across the exit; map, `str_failed`, `str_overflow` | PASS |
| every battle environment | `EmulatedOverlayEnvironmentCoverage` | emulated | — | ≥2 distinct `bt_sel` observed; rendering on at each | PASS |
| every enemy formation | same | emulated | — | environment/formation pairs enumerated from `bt_sel` | PASS |
| battle recomposition | same, and `world-overlay` | emulated **and** Mesen | — | `BT_F_REDRAW` served; rendering left on | PASS |
| repeated entry/return | `EmulatedOverlayRepeatedLifecycle` | emulated | overworld | **6 rounds**, state and palettes checked each | PASS |
| repeated, fixture | `overlay-fixture` | Mesen fixture-authentic | — | 3 rounds, writer verified each | PASS |
| map selector | `test_the_map_selector_still_cycles` | emulated | — | ≥2 distinct `demo_map`; `bt_phase == 0`; rendering on | PASS |
| region selector | `test_the_region_selector_still_cycles` | emulated | oversized map | `bt_phase == 0`; rendering on | PASS |
| selector after a battle | `test_a_selector_press_after_a_battle…` | emulated | — | `demo_map` changed | PASS |
| subsequent H+V streaming | `test_streaming_still_works_at_the_eastern_clamp…` | emulated | overworld, from the clamp | `str_cols` **and** `str_rows` both increased | PASS |
| **first correctly rendered frame** | `EmulatedOverlayFirstRestoredFrame` | emulated | overworld | see §6 | PASS |

**The two vertical clamps are coverage of those camera positions, not a
discriminating palette oracle** — at `cam_y = 0` and `cam_y = 240` the extreme
row is the bridge, uniform palette 0, which is the value an out-of-map lookup
also leaves. That asymmetry is pre-existing and `EmulatedOverworldClampCoverage`
asserts both halves of it.

**No authored arrival lands ON a trigger.** Read from the compiled data: every
`enter` tile is merely adjacent to the reciprocal one — (8,15) against the
overworld's (8,14), (6,12) against the interior's (6,13), (7,12) against the
storeroom's (7,13). The engine handles arriving on a reciprocal trigger but **no
shipped map exercises it**, and the first version of that test asserted
otherwise and failed on a correct build. The test now asserts the state that
exists and additionally proves the trigger still fires when the player
deliberately steps onto it.

---

## 6. Visual restoration

§11D, from actual frame, nametable, attribute, palette and OAM observation.

### The emulated oracle

`EmulatedOverlayFirstRestoredFrame` finds the **first** frame after the return on
which `bt_phase == 0` and rendering is enabled, and asserts on that frame:

* the background palette is **not uniform** — the direct test for the black-return
  defect that shipped past a passing M2-D qualification;
* the background palette equals the pre-battle one **byte-for-byte**;
* `fade_level == 0`;
* the logical state is restored;
* **the displayed attribute quadrants agree with the compiled map**, through
  `displayed_palette_mismatches` — the ONE displayed-palette oracle, reused, not
  copied;
* OAM slots 0–3 carry an on-screen player sprite rather than the parked value;
* the frame did not advance during the assertions.

Every clamp round and all six repeated rounds also run the displayed-palette
oracle after the return.

### The framebuffer oracle, and its masking methodology

`world-overlay` compares the **actual framebuffer** before the battle and on the
first visible restored frame. Two corrections were required to make that
comparison valid, and both are recorded because each produced a false failure
first:

**1. A physical nametable row is not the picture.** Comparing `$2000 + 4×32`
before and after reported **all 32 tiles different** while the two screenshots
had **identical CRC32**. The scene is redrawn into the ring at a phase derived
from the camera, so the same displayed column lands at a different physical
address after a reload. The comparison is the framebuffer.

**2. The water animation's period is 64 frames, not 16.** The bank is
`(frame_count >> WATER_PERIOD_SHIFT) & WATER_FRAME_MASK` = `(frame_count >> 4) & 3`,
so waiting for `frame_count % 16 == 0` aligns the **update boundary** and not the
**bank**, and every water tile still differed. Alignment is now on the **R0 bank
value itself** — the sequence 0, 8, 10, 12 is not an arithmetic progression, so
nothing computes it.

**3. Authored NPC reset moves sprite pixels**, which §6 requires be accounted
for: the return reloads the map, so NPCs come back at their authored tiles. The
background hash excludes the **union** of the before and after sprite boxes
(8×16 per live OAM entry, covering both sprite heights), applied to **both**
hashes so the comparison stays symmetric. The surviving sample is asserted large
(`> 40,000` pixels) so the mask cannot swallow the picture, and the two pixel
counts are asserted equal.

**Result: the background pixels are identical**, and the two retained PNGs carry
the same SHA-256:

```
87dfb91287ca36be49932d80fc78ce81b2de9cb6519cc67643e8638bbeb6479b  world-overlay-overlay-explore-east-clamp.png
87dfb91287ca36be49932d80fc78ce81b2de9cb6519cc67643e8638bbeb6479b  world-overlay-overlay-explore-restored-first-frame.png
```

### Screenshots retained

**Original, unmasked PNGs** — the masking exists only inside the comparison, and
the preserved images are what Mesen rendered:

| class | location | captures |
|---|---|---|
| production-authentic | `build/evidence/authentic/world-overlay-*.png`, copied into `release-m2e/` | east clamp, battle composed, battle recomposed, restored first frame, after streaming |
| fixture-authentic | `build/evidence/authentic/overlay-fixture-*.png` | 3 battle rounds, 3 restored rounds |
| **instrumented** | `build/evidence/instrumented/world-overlay-poison-*.png` | one restored frame per poison pattern |

The masking methodology and the water-bank alignment are in
`tools/container/harness/qualify_world_overlay.lua`, committed at the candidate
revision, and the water-realignment check appears as a named check in the item's
JSON.

**A nonzero PPUMASK is nowhere substituted for a visual assertion**, and neither
is a correct logical coordinate.

---

## 7. Memory isolation, ownership and reconstruction

All three qualifiers re-executed against the final candidate; all exit 0.
Evidence: `lifecycle_oracle.txt`, `ownership.txt`, `reconstruction.txt`.

| requirement | result |
|---|---|
| zero incompatible accesses during ownership transfer | **0** — both transfer windows crossed with **no access of any kind** |
| zero prohibited exploration continuation entries | **0**, both scenarios; **11 on the baseline** |
| 128 shadow bytes reconstructed completely | **128 of 128**, every round |
| 128 mirror bytes reconstructed completely | **128 of 128**, every round |
| both 16-byte staging arrays safely invalidated | `str_staged == 0` after reconstruction, every round |
| no read before initialization | **0** staging reads of a byte not written since the load |
| correct subsequent staging initialization | `stream_column` fills all 16 before setting the gate; every reader enumerated |
| no corruption outside the approved overlay | `$04A1` and `$05C2` unchanged through the correct ownership interval |
| all 81 persistent party bytes preserved | **0 drift**, emulated + both Mesen classes |
| no accidental NVRAM writes | **0** writes to `$6000-$7FFF`; `$A001` unchanged |
| correct mapper write-protection behaviour | `mmc3_ram_prot` unchanged across all rounds |

**256 reconstructed + 32 safely invalidated = 288, and the distinction is
load-bearing.** Claiming all 288 are rewritten would be false: the staging
arrays are *invalidated* by clearing `str_staged`, and nothing may read them
until `stream_column` has refilled all sixteen entries.

**Ownership is decided by ADDRESS, not by name.** ld65's module list gives
`overlay_probe.o`'s exact extent in `WORLD2` (`$EFD2–$F0B5`, 228 bytes), so a
program counter inside it is the battle side and anything else is not. Measured:
**1,756 battle-side writes during the battle** — more than the 288 that would
make the run non-vacuous — and **zero** exploration-side accesses then.

**The adjacent boundary bytes are evaluated during the correct interval, and
individually.** `act_pending` ($04A1) and `ent_def[0]` ($05C2) are legitimate
mutable exploration fields, so they are bracketed across the battle — during
which no exploration code runs at all — rather than asserted never to change.
The other legitimately mutable shared and exploration state is accounted for by
name rather than by an exclusion mask: `frame_count`, `nmi_count`, `idle_*`,
`spare_*`, the pad bytes, `fade_level`, `bt_*`, `demo_redraw`, the saturating
counters, and `entry_*`/`trans_sup_*` which the return deliberately writes.
`$0100-$01FF` is excluded as scratch by definition.

---

## 8. Negative controls — 29 of 29 discriminating

### 8.1 The nine overlay controls

Run on the frozen revision. `evidence/m2e-qual/negative_controls.txt`.

| # | control | must FAIL — selection and outcome | must PASS — selection and outcome |
|--:|---|---|---|
| 1 | `bounds` | **static**: build rejected by the named assertion `"bov_last is above the approved overlay range"` | — |
| 2 | `party` | `test_the_party_survives_every_transition` — 1 genuine assertion failure of 1 | `test_the_attribute_shadow_is_rebuilt_after_every_transition` — 1 passed |
| 3 | `early_claim` | `qualify_overlay_ownership.py` — oracle reported FAIL | `EmulatedOverlayRestoration` — **5 passed** |
| 4 | `no_boundary` | `qualify_scene_lifecycle.py` FAIL; `test_battle_restore_leaves_the_phase_set_and_asks_for_a_reload` 1 of 1; `EmulatedOverlayFirstRestoredFrame` 1 of 1 | `EmulatedBattleReturnLifecycle` **10 passed**; `EmulatedOverlayPoisonInstrumented` **4 passed**; `EmulatedOverlayClampLifecycle` **5 passed** |
| 5 | `no_shadow_rebuild` | `qualify_overlay_reconstruction.py` FAIL; the mirror test 1 of 1 | `EmulatedOverlayBattleSideWrites` — 6 passed |
| 6 | `stale_staging` | reconstruction qualifier FAIL; `test_the_staging_arrays_are_invalidated_not_merely_left` 1 of 1 | `EmulatedOverlayBattleSideWrites` — 6 passed |
| 7 | `shared_service` | `qualify_overlay_ownership.py` — FAIL | `EmulatedOverlayBattleSideWrites` — 6 passed |
| 8 | `arrival` | `EmulatedOverlayArrivalRecord` — 2 genuine assertion failures of 2 | `test_nothing_immediately_outside_the_range_is_overwritten` — passed |
| 9 | `uninitialised` | `test_the_probe_runs_and_reports_no_mismatch` 1 of 1; `test_the_whole_range_holds_the_pattern…` 1 of 1 | `test_the_staging_arrays_are_invalidated…`, `test_the_party_survives_every_transition`, `test_exploration_is_controllable_and_streams…` — 3 passed |

**The §8.1 evidence discrepancy, reconciled.** The 021-B report described the
*corrected* driver's selections for controls 8 and 9 while the retained output
came from an *earlier* sweep. The table above is what the **final** driver
executed on the frozen revision; the retained log carries the full sweep plus
both re-runs, so the earlier and final selections can be compared directly.

**Two selections changed after the full sweep, and neither weakened anything.**
Both were diagnosed from the actual assertion before being touched:

* **`no_boundary`** — `EmulatedOverlayFirstRestoredFrame` failed as a must-pass
  and **belongs in must-fail**. Without the boundary, `battle_restore` clears
  `bt_phase` immediately, so there is a window where `bt_phase` reads OFF and
  rendering is ON while `battle_fade_out`'s palette is still installed: the
  first frame matching "exploration is back" has a **uniform `$0F`** background.
  A lifecycle defect with a visible consequence, which is why the three oracles
  beside it still pass. **That is §8.2's required demonstration**: the
  independent lifecycle oracle detects the violation where the memory-integrity
  oracle (all five poison patterns) and the displayed-palette oracle do not.
* **`uninitialised`** — the control **removes the premise** of one test.
  `test_the_attribute_shadow_is_rebuilt_after_every_transition` asserts the 256
  bytes *changed* across the return, which only means something if the battle
  left a hostile pattern; with the write pass gone nothing poisons the overlay,
  so before and after are legitimately identical. Verified by dumping the bytes
  — they are real attribute data. Narrowed to the three tests whose premises
  survive.

### 8.2 The matched poisoned-memory workload

§8.2 requires it on both builds, on the scenarios already shown to produce no
overlay access on the continuation frame.

| build | lifecycle oracle | poison workload (5 patterns) | displayed-palette / clamp |
|---|---|---|---|
| corrected candidate | **PASS**, 0 prohibited entries | **4 passed** | **5 passed** |
| `no_boundary` broken | **FAIL**, 11 prohibited entries | **4 passed** | **5 passed** |

**Poisoning revealed no corruption on the broken build**, so there is nothing to
report separately under §8.2's second clause, and no corruption oracle was
weakened.

### 8.3 The 19 inherited controls

Re-run on the frozen revision. `evidence/m2e-qual/inherited_controls.log`.

| | |
|---|---|
| controls executed | **19** |
| must-fail outcomes that failed as required | **23** |
| must-pass outcomes that passed as required | **34** |
| stale keys / zero-test selections | **0** |
| build, discovery or loader failures | **0** |
| "too broad" must-pass failures | **0** |
| driver exit | **0** |

### 8.4 The 29th objective — the visibility oracle's own control

**A corrected oracle needs its own control, or the correction is unverified.**
021-C.2 §4 required the visibility control be retained, formally qualified and
integrated into the maintained inventory as the 29th objective. It is
registered in `tools/run_overlay_controls.py` and runs in that driver, so the
anchor and zero-test guards apply to it like any other.

| # | control | must FAIL — selection and outcome | must PASS — selection and outcome |
|--:|---|---|---|
| 29a | `visibility_black_frame` | **mesen** `world-visibility` — failed through the intended assertion, **212 / 214 / 214** real black frames across 3 passes | `HostHarnessHygiene` — **8 passed** |
| 29b | `visibility_transient_black` | **mesen** `world-visibility` — failed through the intended assertion, **exactly 1** real black frame per pass | `HostHarnessHygiene` — **8 passed** |

**A new check kind was needed.** The driver gained `mesen()`, which runs a
pinned Mesen item in the mutated worktree and requires the failure text to
contain `"drawn with the PPUMASK rendering bits enabled"` — a generic item
failure is not evidence, the same rule the static controls already obey. The
must-pass half is `HostHarnessHygiene`, which asserts every harness script
declares its execution mode and that instrumented scripts are documented —
so a control cannot pass by quietly breaking the harness contract.

**Two of this report's own numbers come from fixing the driver.** The first run
of both controls reported `NOT PROVEN` for reasons that had nothing to do with
the oracle: `HostHarnessHygiene` selected **no tests** (wrong file pattern), and
the worktree cleanup hid its own failure behind `shutil.rmtree(…,
ignore_errors=True)` — an aborted Mesen run leaves
`.mesen-home/.config/Mesen2/Debugger` without owner write permission, so the
removal raised `PermissionError`, the stale directory survived, and
`isolated_build.sh` correctly refused it with `FATAL: … already exists`. Both
are corrected: the driver now uses a **unique worktree path per run** and
**reports** a cleanup it could not perform. **A control that cannot build is
not a control that discriminates**, and the summary line said `BUILD FAILED`
rather than anything about rendering — which is why 020-G §4's rule to read the
per-control halves rather than the summary is what caught it.

**Total inventory: 19 inherited + 9 overlay + 1 visibility (two variants) = 29
controls, all discriminating on both halves.** The gate additionally runs
`HostNegativeControlAnchors`, which applies every control's patch to a copy of
the sources and checks every driver key names a class or method that exists —
the mandatory anchor and zero-test guards of 020-G §4 are preserved and
passing.

---

## 9. Resource reconciliation

`evidence/m2e-qual/resource_report.txt`, from the candidate's own linker map.

| resource | required | measured | |
|---|--:|--:|---|
| zero page | 166 B | **166** | |
| stack page | 256 B | **256** | reserved, never storage |
| OAM | 256 B | **256** | |
| PPU queue | 256 B | **256** | |
| BSS | 686 B | **686** | |
| committed RAM | 1,620 B | **1,620** | of 2,048 |
| unallocated RAM | 428 B | **428** | 20.9% |
| reservation draw | 97 / 124 B | **97 / 124** | 27 authorised bytes remain |
| protected surplus | 13 B | **13** | untouched |
| **additional permanent RAM** | **0 B** | **0** | |
| logical overlay | 288 B | **288** | `$04A2–$05C1` |

`resource_report.py` **VERDICT: HELD** — the draw is authorised and the surplus
is intact.

**Every pre-existing physical declaration address reconciled.**
`HostBaselineRamAddresses` compares all 224 symbols in the preserved 021-A
reconciliation — recorded at `fad70a8` before any M2-E change — against this
candidate: **zero relocated, zero vanished**. `str_sel` is compared through the
**debug record**, which is the only place its address appears because it has no
reader or writer and ld65 omits it from the map entirely.

**Exact overlay extent verified**: base `$04A2`, exclusive end `$05C2`, capacity
`$0120`, pinned as **literals** by link-time assertions, with the four physical
members contiguous and exactly filling the range.

**No linker-region overlap and no duplicate physical allocation**: one `MEMORY`
region, one `SEGMENTS` entry, no second `.res` over the range. The only new RAM
*names* are `bov_base`, `bov_last` and `BOV_END`, all inside the approved range
and all aliases.

**Preserved unreclaimed**, per decision D3: `attr_buf` (64 B, reachable only
from the uncalled `world_render_row`/`world_render_view`), `scene_tmp` (15 of 16
bytes unused in production), `str_sel` (1 B, no reader or writer), the entity
arrays (96 B) and the existing 16-byte battle state.

### PRG

| bank | baseline | candidate | Δ |
|---|--:|--:|--:|
| 62 (`WORLD`+`WORLDRO`) | 6,869 | **6,879** | **+10** |
| 63 (`CODE`+`RODATA`+`WORLD2`+`WORLDRO2`) | 4,232 | **4,227** | **−5** |
| 4 (`BANK04`, battle scene) | 6,020 | **6,020** | 0 |
| | | | **net +5** |

Contiguous free: ~1,313 B above `$DAD4` in bank 62, ~3,709 B above `$F087` in
bank 63. **CHR unchanged.** The fixture's `overlay_probe.o` contributes 228 B to
`WORLD2` and 4 B to `WORLDRO2` **in the fixture build only**.

---

## 10. Timing

All on the final candidate. `evidence/m2e-qual/`.

### Water-vblank margin — all four workloads

| workload | minimum remaining vblank | M2-D |
|---|--:|--:|
| production route | **113** | 113 |
| synthetic state 0 | **113** | 113 |
| synthetic state 1 | **115** | 113 |
| synthetic state 9 | **109** | 109 |
| **rendering-enabled writes OUTSIDE vblank** | **0** | 0 |

**The binding minimum is unchanged at 109 cycles** and one workload improved by
2. Sixteen authentic phase offsets per workload. **109 is a sampled measured
constraint, not a spending allowance**, and M2-E draws nothing from it: no
overlay operation was added to the NMI.

### Exploration frame — a controlled comparison

`frame_budget.py`, complete-frame accounting over **70 conditions**. The same
tool was run on `fad70a8` in its own worktree and the conditions matched
pairwise, because a delta is citable where an absolute is not.

| | baseline | candidate |
|---|--:|--:|
| conditions | 70 | 70 |
| **frame overruns** | **0** | **0** |
| unaccounted cycles | 0 | 0 |
| minimum idle, worst condition | 1,336 | **1,328** |

| the delta | |
|---|--:|
| largest idle **loss** on any condition | **−17 cycles** |
| largest idle gain | +8 |
| conditions where idle decreased | 51 of 70 |

**At most 17 cycles of idle out of 1,328 on the worst of 70 conditions — 1.3%
— with zero overruns on either build.** The guard is 6 of those cycles
(`lda bt_phase` + `bne`); the remainder is alignment and page-crossing noise
from 15 bytes of code motion, the same effect that moved the water margin
111 → 109 at M2-D.

### Battle frame, queue, sprites, stack, NMI

| | measured | ceiling |
|---|--:|--:|
| VRAM queue high-water | **66** | 84 |
| queue refusals / partial drains | **0 / 0** | — |
| maximum OAM occupancy | **28** | 64 |
| maximum sprites per scanline | **4** | 8 |
| sampled stack depth | **16** (12 outside the NMI) | 256 |
| NMI entry → last PPU write | **1,674** (max of 40; min 624) | 2,276 |
| `battle_compose`, render_off → render_on | **84,563** cyc (2.8 frames) | — |

### Scene transition

| | frames | cycles |
|---|--:|--:|
| exploration → battle | 28 total, 2 forced blank | 833,854 |
| battle → exploration | 39 total, 25 forced blank | 1,161,440 |
| worst exploration scene load | 25.99 blank frames | 799,970 / blank 773,870 |

### Fixture costs, measured separately

§11 forbids quoting the fixture's artificial workload as production battle
performance, and none of the figures above comes from it. The fixture's
battle-side writer performs **288 writes and 288 reads plus a 4-byte result
block per battle frame** — about 3,000–4,000 cycles of a frame that is otherwise
the production battle frame. **That is a qualification workload and describes no
shipped behaviour.**

### Disposition

**No material degradation.** RAM is byte-for-byte unchanged; PRG grows 5 bytes
into banks with over a kilobyte free; the vblank minimum is unmoved with zero
writes outside vblank; no queue refusals; no frame overruns; the worst
exploration condition lost 17 cycles of 1,328. The only item requiring
disposition is §4's, and it is a test-side frame-granularity proxy rather than a
resource or timing regression.

---

## 11. Reproducibility

Fresh complete second builds, compared byte for byte.

| target | command | result | SHA-256 |
|---|---|---|---|
| diagnostic | `check_determinism.py --target build` | **passed** | `784cff3e…` |
| production | `--target world` | **passed** | `3a78f482…` |
| **overlay fixture** | `--target overlay-fixture` | **passed** | `6ebb1966…` |

All three report `determinism check passed: both builds are byte-identical`.
Raw logs and hashes: `evidence/m2e-qual/reproducibility.txt`.

---

## 12. Remaining limitations and uncertainties

### U1, U4, U5 — the 021-A uncertainties

| | disposition |
|---|---|
| **U1** — every measurement is a sample | **NARROWED, NOT CLOSED.** The matrix in §5 is complete and every condition's reached state is asserted. But the lifecycle coverage is a set of *scenarios*, not a proof over all inputs: 70 frame conditions, 16 phase offsets per water workload, 3–6 battle rounds per scenario, one scrolling production map. **Nothing here is exhaustive proof** and §3 of 021-C forbids characterising it as such |
| **U4** — the boundary's cost was derived, not measured | **RESOLVED, and reconfirmed on the final candidate.** PRG +10/−5, net +5. Cycles by controlled comparison: at most 17 cycles of idle lost across 70 matched conditions, 0 overruns either side |
| **U5** — no figure described a battle using the overlay | **PARTIALLY RESOLVED, and the three claims are distinct.** See below |

### U5, decomposed as §12 requires

| claim | status |
|---|---|
| **demonstrated capacity and ownership mechanism** | **QUALIFIED.** 288 bytes at a verified extent, ownership enforced structurally, both transfer windows crossed with zero access, reconstruction proved per byte |
| **demonstrated fixture consumer** | **QUALIFIED.** A real 6502 writer covers all 288 bytes through the approved aliases, five patterns, zero mismatches, across repeated transitions, on an unrelated emulator |
| **production battle consumers** | **DO NOT EXIST.** No production code writes the overlay. **No production consumer was implemented to close U5**, which §12 forbids |

> **INHERITED OBLIGATION, RECORDED EXPLICITLY.** Any future subsystem that
> occupies the overlay inherits the whole contract and is **not** qualified by
> this report: it must initialise what it reads, confine itself to
> `$04A2–$05C1`, acquire only between `battle_init_state` and `battle_restore`,
> and leave reconstruction to the existing scene load. A future consumer
> requires its own qualification against §7's oracles.

### Limitations carried forward

Every M2-D limitation stands, including the **visual damage reaction deferred to
M2-F** with `bt_ehit` retained, and **NPC positions resetting to authored tiles
on return** (M1-D.1 behaviour, not an M2-E defect — and the condition §6's
sprite masking exists to account for).

New, recorded:

1. **`world-visibility` failed on the 021-C frozen candidate `3cc48cf`** — and
   was **RESOLVED** by 021-C.2's register-based criterion, §4b. This entry was
   written when it was awaiting disposition and is corrected rather than
   deleted; the original failing output is retained at
   `evidence/m2e-qual/mesen_full.log`. **What remains open is item 5**, the
   phase shift's origin.
2. **Three dead allocations retained by decision D3**: `attr_buf` 64 B,
   `scene_tmp`'s upper 15 B, `str_sel` 1 B. `world_render_view` remains
   `.global` and in the Lua prelude with no caller.
3. **The stage-2 extension to the row buffers is not approved** — D4 says
   "exactly 288". `stream_row`'s writes are not gated the way `attr_stage` is,
   so §7's trace and §9's audit would both need re-running first.
4. **The overlay's alias visibility depends on ld65 recording `seg=`** for an
   address-valued equate. A toolchain change could drop it silently;
   `HostAddressValuedAliasVisibility` fails loudly if it does.
5. **The precise origin of §4's phase shift is not isolated.**

---

## 13. Corrective changes and commit inventory

**No PRODUCTION executable change was made during 021-C, 021-C.1 or 021-C.2.**
The frozen revision moved once, for qualification-only reasons, and §13a
reconciles what that does and does not invalidate.

Branch `m2e-scene-overlay`, from `3606e7c` (021-A.1), itself from `fad70a8`.

| commit | assignment | stage |
|---|---|---|
| `9f126f6` | 021-B | the structural scene-return boundary and the lifecycle oracle |
| `994f157` | 021-B | the centrally declared overlay and alias visibility |
| `60df9c5` | 021-B | the qualification-only consumer and its tests |
| `e8e7bda` | 021-B | the reconstruction and ownership qualifiers |
| `f382b3e` | 021-B | the living documents |
| `f84c86d` | 021-B | the nine controls, the measurements and the implementation report |
| `cd78a08` | **021-C** | the lifecycle and visual coverage matrix (17 tests) |
| `7269d6c` | **021-C** | three Mesen overlay items |
| `933b619` | **021-C** | the scripts' execution-mode headers and the instrumented register |
| `802b440` | **021-C** | the Executive-validation package tool |
| `8652aaa` | **021-C** | the candidate package |
| `3a7b594` | **021-C** | the frozen gate and §8.2's matched poison workload |
| `3cc48cf` | **021-C** | the frozen negative-control sweep — the 021-C frozen candidate |
| `39b5ba9` | **021-C** | the formal technical qualification report |
| `0fab7e5` | **021-C.1** | the world-visibility exception investigation |
| **`33c1f17`** | **021-C.2** | **the register-based visibility criterion, and its 29th control — the revision every result here was measured at** |
| `3fbfaf5` | **021-C.2** | the control driver's unique worktree per run and its reported cleanup failure (§8.4) |
| `4762403` | **021-C.2** | this report |

021-C's, 021-C.1's and 021-C.2's code changes are **test, harness, tooling and
documentation only**.

### 13a. Evidence applicability across the qualification-only revision change

021-C.2 §5 permits not repeating an unaffected expensive gate when its
applicability is established through **unchanged executable artifacts,
unchanged relevant test code and documented source differences**, and requires
that authorization be invalidated if production executable code changes. It did
not.

**The complete source difference `3cc48cf..33c1f17` is six files.** Measured
with `git diff --stat`, not asserted:

| file | kind |
|---|---|
| `tools/container/harness/qualify_world_visibility.lua` | the corrected oracle |
| `tools/break_visibility_black_frame.py` | control 29a |
| `tools/break_visibility_transient_black.py` | control 29b |
| `tools/run_overlay_controls.py` | the driver's `mesen()` kind, the two registrations, the worktree fix |
| `tools/container/harness/experiment_visibility_phase.lua` | 021-C.1 investigation instrumentation |
| `tools/investigate_visibility.py` | 021-C.1 investigation tool |

**`git diff --stat 3cc48cf..33c1f17 -- src Makefile config` is EMPTY.** No
production assembly, no linker configuration, no build rule and no asset.

| claim | re-executed at `33c1f17`? | why it applies |
|---|---|---|
| production ROM `3a78f482…` | **yes** | rebuilt and hashed; **byte-identical** |
| **47-item Mesen suite** | **yes — 47 items, 2,410 checks, 0 items failed** | not inherited; re-run in full |
| 1,287-test parallel gate | **no** | the ROM is byte-identical and **no file under `tests/` differs**; the only changed test-adjacent code is harness and control infrastructure, which §5 required be covered — and it was, by the 614-host-test run and the two controls below |
| 614 host tests | **yes — `Ran 614 tests … OK`, 5.2 s, at `33c1f17`** | covers `HostHarnessHygiene` and `HostNegativeControlAnchors`, the two guards that govern the changed infrastructure |
| 29 negative controls | **19 + 9 at `3cc48cf`, 29a/29b at `33c1f17`** | the inherited and overlay controls patch files that did not change; the two new ones are new |
| determinism, resources, timing (§9–§11) | **no** | every figure derives from the ROM, the map file and the debug file, all byte-identical |
| reproducibility (§12) | **no** | same artifacts |

**If production executable code had changed, this authorization would be
invalid and the matter would return for Manager disposition.** It did not, and
the ROM hash is the evidence.

---

## 14. Executive-validation candidate package — verified

`release-m2e/`. **A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE**, which
the README states in those words.

| | |
|---|---|
| production ROM | `jrpg-engine-demo.nes`, **`3a78f482…`** — identical to the built artifact, re-verified at `33c1f17` |
| build manifest | `jrpg-engine-demo-manifest.json` |
| checksums | `SHA256SUMS.txt` over every ROM, capture and manifest — **re-verified, 7 of 7 `OK`, `sha256sum -c` exit 0** |
| captures | 5, from the **authentic** Mesen run |
| controller instructions | exploration and battle, including the entry gesture and that entry is refused mid-step |

`release-m2d/` and every earlier release package are **untouched** — the
packager refuses to write into any of them, by name. The 021-A and 021-B
evidence directories are likewise unmodified.

---

## 15. Stop condition

**Formal technical qualification is complete.** The Mesen gate passes in full —
47 items, 2,410 checks, 0 items failed — with the one item that previously
failed now resolved by a **stricter** oracle (§4b) that is itself held honest
by the 29th control objective (§8.4). The production ROM is unchanged at
`3a78f482…` throughout.

**The original failure is retained** at `evidence/m2e-qual/mesen_full.log` and
in §4; it is not represented as having passed before correction.

**021-D Executive validation is not begun. Nothing is merged, tagged, published
or closed. M2-F is not begun.** All architectural and resource restrictions
remain binding.
