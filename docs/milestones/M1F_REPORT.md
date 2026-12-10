# M1-F completion report

**Assignment 015-A.** All six integration gaps closed. **The production ROM
is byte-identical at
`2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb`** — §16's
condition for retaining the existing owner acceptance is met, and no runtime
change was made or needed.

**This report is written to be checkable.** Every figure names its evidence
and its class, and §9 of CLAUDE.md's honesty rules applies throughout:
documented, host-verified, emulation-verified, instruction-level measured and
physically verified are different claims and none is promoted.

---

## 1. Dispositions

| Gap | Disposition |
|---|---|
| **G1** no map scrolls on one axis only | **closed, test-only.** Two isolated test builds: corridor 32×15 and shaft 16×30 |
| **G2** only the eastern clamp had committed palette coverage | **closed.** All four clamps and all four corners on the production overworld, 0 palette and 0 tile mismatches — and the honest statement of which of them discriminate |
| **G3** no transition arrives at a clamped camera on a scrolling map | **closed, test-only.** One arrival per axis, every item §4 lists checked |
| **G4** the compiler accepted 1×1 with no viewport check | **closed.** Minimum 16×15, with an author-facing error |
| **G5** the supported maximum and the capacity contract | **closed, and it contained a real limit** — §3 below |
| **G6** `str_qpeak` is a peak, not a distribution | **closed.** Host-side instrumentation, no production RAM |

**Two things were found that the assessment had not predicted**, and both are
in §3 and §4.

---

## 2. What was built

### Isolated test builds

§2 is explicit that "merely making a fixture unreachable through ordinary
gameplay is insufficient", so the fixtures are compiled by builds the
production target cannot reach:

```
make axis-fixture       tests/fixtures/axis-world     -> jrpg-axis-fixture.nes
make capacity-fixture   tests/fixtures/capacity-world -> jrpg-capacity-fixture.nes
```

Each is a recursive `$(MAKE) world` with **four** overrides —
`WORLD_ROOT`, `WORLD_NAME`, `GEN`, `OBJ`. All four matter: missing any one
lets the fixture build overwrite the production ROM, the compiled resources,
or the objects the production link consumes. `HostAxisFixtureIsolation`
asserts all four and that no production rule depends on a fixture.

The shared tileset, tile sheet and sprite set are **symlinks** into
`assets/world/`, so a fixture exercises the artwork the engine actually ships
and cannot drift onto a private copy.

| Fixture | Dimensions | `cam_max` | Encoded | Exercises |
|---|---|---|--:|---|
| corridor | 32×15 | (256, **0**) | 539 | `stream_column` crossing with `stream_row` unable to |
| shaft | 16×30 | (**0**, 240) | 569 | `stream_row` crossing with `stream_column` unable to |
| capacity | 60×128 | (704, 1808) | 7,959 | row 127; 960×2048 world pixels |

### Tests and tools added

| | |
|---|---|
| `tests/test_emulated_axis.py` | 34 tests: both single-axis fixtures, the clamped arrivals, the capacity limits, and the isolation of the builds themselves |
| `EmulatedOverworldClampCoverage` | 11 tests: four clamps, four corners, and both halves of the discrimination statement |
| `EmulatedContinuousGameplaySession` | one continuous session with a twelve-item checkpoint ledger |
| `tools/measure_queue_distribution.py` | the per-frame queue distribution, host-side |
| `tools/measure_row_clamp_hazard.py` | whether `stream_row` ever stages an off-map row, and whether it shows |
| `tools/break_row_clamp.py`, `tools/break_row_alias.py` | two new negative controls |
| `tools/run_fixture_controls.sh` | runs all four controls and reports the must-fail AND must-pass halves |
| `tools/make_engine_release.py` | the `release-engine/` package |

---

## 3. G5 contained a real limit: the height cap is 128

**The architect's observation was correct and it was not a formatting
concern.** The compiler advertised 255 rows; the runtime can address 128.

Every map-row lookup computes the row-pointer table offset as `lda <row>` /
`asl a` / `tay` and then `lda (ptr), y`. The shift is on the 8-bit accumulator
**with the carry discarded** and `(ptr),y` reaches 256 bytes, so exactly **128
two-byte entries exist: row 128 would alias row 0.**

**Six sites, all the same shape**, covering §6's rendering, streaming,
collision and NPC paths:

| Site | File | Path |
|---|---|---|
| `world_render_row` | `renderer.s` | rendering |
| `player_terrain_at` | `player.s` | collision — and the NPC paths reach terrain through it |
| `column_metatile` | `stream.s` | streaming, column |
| `row_metatile` | `stream.s` | streaming, row |
| `world_palette_at` | `stream.s` | streaming, attributes |
| `stream_prepare_scene`'s row walk | `stream.s` | scene preparation |

**Each site bounds-checks the row against `map_height` BEFORE the lookup**,
which rejects a row past the end of the map and does nothing about aliasing.
On a 200-row map every index 128-199 is inside `map_height`, so the check
passes and the lookup returns row 0-71's address: **the map would have
rendered and collided its bottom 72 rows as its top 72.**

### Disposition

The compiler restriction §6 asked for, and nothing else:

* `max_map_height_metatiles` is **128**, with a note naming all six sites;
* `validate_map` rejects 129 with an error that explains the aliasing;
* `HostSupportedMapDimensions.test_every_row_lookup_still_uses_an_eight_bit_offset`
  **pins the cap to its justification in the source.** Widen the lookups to a
  16-bit offset and it fails, which is the signal the cap can be raised. It
  also counts the `stream.s` sites so a new one in isolation is noticed;
* **row 127 is qualified on a real ROM**, not inferred. The capacity fixture
  is 60×128; row 127 uses offsets 254 and 255 and its terrain is wall at
  palette 2 where row 0 is water at palette 1, so an aliased lookup shows as
  a palette mismatch rather than as nothing.

**Row addressing was not redesigned**, which §6 forbids doing solely to reach
the format maximum. Nothing needs more than 128 rows: the encoded budget binds
at about 7,900 metatiles first.

### Encoded size, reconciled

**Three disagreeing arithmetics existed.** None broke anything — the engine
reaches the row table through the pointer at header offset 12, not by header
size — but a budget check that understates a size can pass a map the bank
cannot hold:

1. the budget check counted no **NPC records**: a map could pass and overflow
   the bank by seven bytes per authored NPC;
2. the console report used a literal **16** for a header that has been 23
   bytes since map format 4;
3. the generated `world_maps.inc` said "a 16-byte header" in its own comment.

`map_encoded_bytes` is now the one definition and the build reports every
part. **The authored set accounts to 6,351 bytes and `ld65` laid out `RESMAP`
at 0x18CF = 6,351 — exact**, and `HostEncodedSizeReconciliation` holds the two
together against the linker map.

**And an aggregate bank check that did not exist.** Maps each inside the
8,000-byte per-map budget can overflow the 8,192-byte bank between them;
`validate_map_bank` names the maps largest-first and says it is the total that
does not fit. The per-map diagnostic says explicitly that it is the per-map
limit and suggests splitting the map.

---

## 4. `stream_row` has no out-of-map guard, and the hazard is reachable

**This is the second unpredicted finding, and I did not change the runtime.**

`M1E_CLOSURE.md` §8.3 recorded `stream_row`'s out-of-map hazard as
"unaddressed by choice — no consequence is reachable today, measured". There
was no vertically-scrolling-only map, so the row case had never been observed
in isolation. On the shaft fixture it is observable, and it happens.

**Measured** (`tools/measure_row_clamp_hazard.py`, evidence in
`evidence/m1f-row-clamp/`):

| | |
|---|--:|
| off-map row requests at the vertical clamp | **16** — one per quadrant column |
| the row requested | **world tile row 60 of a 60-row map** |
| frames on which it happened | **1**, the frame the camera reaches `cam_max_y` |
| physical row it staged into | **0** |
| that row's quadrant fields disagreeing with map row 0 | 28 of 32 |
| **is that row on screen at the clamp?** | **no** — the viewport shows tile rows 30-59 |
| **displayed palette fields wrong at the clamp** | **0** |
| **displayed palette fields wrong at any camera position on the way back** | **0** |

**So: reachable hazard, no observed consequence.** The northward traverse
rewrites physical row 0 before the camera position that displays it is
reached. §3 of 015-A forbids a speculative vertical-streaming correction, and
this is the evidence for obeying it rather than an assumption.

**It is recorded as a known limitation, not as a defect, and the condition
under which it would become one is stated:** a map whose geometry put that
physical row on screen at its own vertical clamp. `M1_COVERAGE.md` §5.2 and
the release package's known limitations both carry it.

---

## 5. G2, and the honest half

All eight camera states on the production overworld, **0 palette and 0 tile
mismatches**, each with the route asserted to have reached the state before
the result was evaluated.

**And the part that matters more.** On this map:

* the **X clamps discriminate** a stale blank palette — the aliased column is
  the river at palette 1;
* the **Y clamps do not** — rows 14 and 15 are the bridge, uniform palette 0
  across the whole width, the same value an out-of-map lookup leaves.

So the vertical clamp tests are **coverage of those camera states, not a
discriminating oracle for them.** §7 forbids fixing that by requiring
production maps to use particular palettes, so the discriminating vertical
case is the shaft fixture's instead — and
`EmulatedOverworldClampCoverage` asserts **both halves**, so neither can
quietly stop being true.

**This is the M1-E-A lesson applied before rather than after.** On map 4 the
clamped left-edge column is palette 0, so an eight-pixel permanent artifact
was present and **invisible** there, measured at zero mismatches through
36,230-frame runs.

---

## 6. G6: the queue distribution

**1,830 frames, host-side, no production RAM.** `str_qpeak` is one byte
holding a maximum and says nothing about whether that maximum is an outlier.
Evidence: `evidence/m1f-queue/queue_distribution.txt`.

| | |
|---|--:|
| maximum occupancy | **48 of the 84-byte budget** |
| median | **0** |
| frames that queued nothing (production route) | **720 of 792, 90.9%** |
| frames at ≥ 80% of the budget | **0** |
| refused required operations | **0** |
| partial drains | **0** |
| measured maximum vs the ROM's `str_qpeak` | **48 = 48** |

By streaming class — which a byte count does not reveal, since 48 bytes could
be one row crossing or two column crossings:

| Class | Max | Mean | Frames |
|---|--:|--:|--:|
| **row crossing** | **48** | 48.0 | 38 |
| column crossing | 39 | 39.0 | 31 |
| no crossing | 40 | 0.2 | 723 |

**The binding case is a row crossing, every time, at exactly 48 bytes.** The
"no crossing" class reaching 40 is not a contradiction: a crossing's
attribute work can be queued on the frame after its tile work.

**NMI duration: median 1,275 cycles, maximum 2,049** — the **whole handler**,
which overstates the vertical-blank cost by about 610 cycles (invariant 5).
The report says so where the figure is.

**Sampling is at NMI ENTRY**, because `ram_world.s` says plainly that a frame
boundary always reads zero: the flush has already happened. A frame-boundary
histogram would be a histogram of zeroes.

---

## 7. §9's safeguard

The per-workload nonzero verdict in `measure_water_vblank.py` counted **every**
R0 write, and `water_init` performs one per scene load with the NMI disabled.
So a workload that never animated while the picture was being drawn would have
satisfied the very check that exists to catch it.

* `report` now returns the **rendering-enabled** count;
* classification uses the **actual enable bits**, `PPUMASK & $18`, not
  `mask != 0` — which called a frame with only colour emphasis set
  "rendering", and M1-D.4's interaction feedback writes exactly that;
* `HostWaterTimingVerdict` exercises the tool's own functions with a
  forced-blank-init-only fixture and asserts the count is **zero**, plus the
  rendering control, the mistimed-write case, and that the vblank window test
  is bounded at both ends.

**The 111-cycle sampled margin and `break_water_timing.py` are retained
unchanged**, and no production timing was touched.

---

## 7a. Final qualification

| | |
|---|---|
| **reconciled gate** | **873 expected / 873 executed, 873 passed** |
| failures / errors / **skips** | **0 / 0 / 0** |
| missing / duplicated / unexpected | **0 / 0 / 0** |
| **authentic Mesen** | **41 items, 1,801 checks, 0 items failed** |
| determinism, both targets | **pass** — a complete second build, compared byte for byte |
| **production ROM** | **`2e14dbc3…`, unchanged** |
| sustained stability runs | the three 36,230-frame runs executed, not skipped |

A gate run reports zero skips, and the recipe begins `unset JRPG_QUICK` so an
inherited variable cannot skip the three long runs. The inventory is
reconciled as **set algebra over test identifiers** — a count alone would
pass while running one test twice and omitting another.

**Test-only build results, reported separately**, as §13 requires: 34 tests
across the two fixture ROMs, all passing, plus the 11-state clamp coverage on
the production overworld and the 16-checkpoint continuous session. **No
fixture measurement is combined with the production ledger.**

---

## 8. Negative controls

§7 requires each new oracle's discrimination be demonstrated and the existing
control keep working. `tools/run_fixture_controls.sh` runs all four and
reports both halves of each.

| Control | Target | Must fail | Result | Must still pass | Result |
|---|---|---|---|---|---|
| `break_clamp_guard.py` | axis fixture | `EmulatedSingleAxisHorizontalScroll` | **4 of 10 failed** | `EmulatedSingleAxisVerticalScroll` | **10 of 10 passed** |
| `break_row_clamp.py` | axis fixture | `EmulatedSingleAxisVerticalScroll` | **5 of 10 failed** | `EmulatedSingleAxisHorizontalScroll` | **10 of 10 passed** |
| `break_row_alias.py` | capacity fixture | the row-127 test | **failed** | the row-0 test | **passed** |
| **`break_clamp_guard.py`** | **production ROM** | `EmulatedClampedCameraPalettes` | **5 of 7 failed** | `EmulatedWorldAttributePalettes` | **4 of 4 passed** |

### One control was reworked, and the reason is the finding of §4

`break_row_clamp.py`'s first version forced the blank palette only when
`cam_y == cam_max_y`, reasoning that this reproduced the clamp case. **The
vertical fixture passed all eight tests with it applied.** The condition fired
and the staged value was wrong; nothing displayed it, for exactly the reason
§4 measured.

**A control whose effect is invisible proves nothing about the oracle.** It is
now unconditional on the row-streaming path, where what it establishes is the
axis asymmetry G1 is about: it fails the shaft, and it **cannot** affect the
corridor, which is fifteen metatiles tall and never streams a row.

---

## 8a. The continuous gameplay session

§12 asks for a continuous ordinary-gameplay session and for the route to be
**verified to reach every intended checkpoint**. A successful walk is not
coverage, so the session keeps a ledger and fails naming whatever it did not
reach. **No diagnostic map selection anywhere in it** — the selector is not
ordinary gameplay.

All sixteen reached, in one session:

| Checkpoint | Observed |
|---|---|
| village connections | three transitions used: two doors and the overworld exit |
| both houses | interior and storeroom, **twice each** |
| repeated transitions | each village door used twice in one session |
| solid NPC collision | `'elder'` at (3,1) refused a step down, and the refusal was counted |
| non-solid NPC interaction | reference id 5 on map 0 — the stray cat, the only non-solid NPC |
| **buffered interaction** | A pressed **14 frames into a step**, resolved `'elder'` reference 1 **on arrival** |
| pacing NPC behaviour | `'merchant'` occupied columns 6 and 7 |
| river crossing eastward | reached column 18 on row 15 |
| river crossing westward | reached column 11 |
| eastern boundary entered | `cam_x` 256 = `cam_max_x`, 0 palette mismatches |
| eastern boundary recovered | `cam_x` back to 160, 0 palette mismatches |
| animated water | R0 observed on **all four** approved banks, 0/8/10/12 |

**Interaction published references and flashed the screen. It is not
dialogue**, and §12 is explicit that reference dispatch must not be described
as implemented conversation.

### One thing this cost, and it is worth recording

The buffered checkpoint first pressed A while walking across open ground and
reported nothing published. **That was correct engine behaviour.**
`ACT_NO_REF` means *an NPC whose authored reference is zero*; a press facing
empty terrain publishes **no event at all**. Measured: `act_pending` read 1
for ten consecutive frames and cleared exactly at `player_step == 0` with
`act_result` zero throughout — buffering worked perfectly and there was
nothing to resolve. **A buffered-interaction test needs a real target**, so
the checkpoint now arrives facing a solid NPC, steps away onto the tile the
route came from, and walks back in pressing A mid-step.

---

## 9. Defects in my own work, found before they were believed

Recorded because the project's practice is to record them.

1. **The whole-ring attribute comparison was the wrong oracle.** It reported
   392 corrupt quadrant fields on the shaft — **immediately after the scene
   load, before any clamp** — because `stream_prepare_scene` fills the
   viewport's thirty tile rows and the second nametable's attributes are not
   yet owned by anything. Only *displayed* positions have a correct value. The
   first version of the hazard tool would have reported a defect that does not
   exist.
2. **The hazard tool contradicted itself in the same run**, reporting the
   staged row as ON SCREEN while its own displayed oracle said nothing was
   wrong. `range(31)` counted the row below the screen as displayed; at a
   clamp with fine scroll 0 it is not.
3. **The independent viewport calculation applied the centre correction
   twice.** `player_pixel` is the metasprite's top-left and the eight-pixel
   half-width is already folded into CAM_CENTRE's 120 and 112.
4. **`from test_emulated_world import ...` duplicated every test id.** It
   binds the imported module's `TestCase` classes into the importing module,
   so unittest discovered each twice and the gate runner would have called it
   fatal. 27 tests ran where 22 existed.
5. **`HostPaletteOracleSingleSource` caught my own fourth copy** of the
   ring-to-quadrant arithmetic, in a measurement tool, within an hour of that
   tool being written. The mapping now lives once, in `tools/maplib.py`.
6. **A block replacement deleted three test classes**, restored from the
   commit. `HostDocumentedTestsExist` caught it: the resource ledger named a
   class that had stopped existing.
