# M1 qualification coverage matrix

**What is verified, and by what kind of evidence.** Published for assignment
015-A §13 and §14.

The evidence classes are not interchangeable and the project's credibility
rests on not promoting a claim to a stronger one than it has:

| Class | Means | Where |
|---|---|---|
| **documented** | a reference page says the hardware behaves this way | `docs/hardware/REFERENCES.md`, with the date read |
| **host-verified** | the built artifact or the authored data has the property | `tests/test_host_*.py` |
| **tool-verified** | the verification emulator itself is correct | `tests/test_tool_*.py` |
| **emulation-verified** | the ROM behaves correctly under this project's hardware model | `tests/test_emulated*.py` |
| **independently emulated** | the ROM behaves correctly under Mesen 2, an unrelated emulator | `make mesen-qualify` |
| **instruction-level measured** | a cycle or frame position was observed instruction by instruction | `tools/measure_*.py`, `tools/frame_budget.py` |
| **physically verified** | observed on a real console | **nothing in M1. Never automated** |

**No figure in M1 is physically verified.** The diagnostic ROM exists for
that and its procedure is a separate package.

---

## 1. The matrix

| Capability | Evidence | Qualified on |
|---|---|---|
| boot, RAM clear, PPU warm-up | emulation-verified, independently emulated | both ROM targets |
| **reset never writes `$6000-$7FFF`** | emulation-verified | invariant 8, with a test |
| MMC3 banking, mirroring, the eight-register shadow | emulation-verified, independently emulated | `qualify_world_stress.lua`: **R1-R7 never drift; R0 is one of the asset compiler's approved water banks** |
| whole-row rendering, palettes | emulation-verified, independently emulated | six authored maps |
| the 32×60 nametable ring, both wrap moduli | emulation-verified | 64×60 expanse, which reuses every column four times and every row twice |
| column and row streaming | emulation-verified, instruction-level measured | three 36,230-frame stability runs |
| **attribute streaming and quadrant ownership** | emulation-verified | `displayed_palette_mismatches`, which reads the compiled map out of PRG and so cannot agree with the streamer |
| camera tracking and clamping | emulation-verified | **all four clamps and all four corners** of the production overworld — §2 below |
| movement, terrain collision | emulation-verified | authored maps and the synthetic workloads |
| entity collision, `tile_occupied` | emulation-verified | `ENTITY_COLLISION.md`; zero new per-entity RAM |
| authored NPCs, instantiate-all activation | emulation-verified, host-verified | at most eight per map, enforced by the compiler |
| pacing behaviour, and that a pacer can be **pinned** | emulation-verified, instruction-level measured | M1-D.3's excursion measurement |
| map transitions, the approved B2 fade | emulation-verified, host-verified | `HostApprovedFadeRamp` holds the ramp as a literal |
| **transition arriving at a clamped camera** | emulation-verified | **test-only axis fixture, one per axis** — §3 |
| buffered interaction, one-frame publication | emulation-verified | `INTERACTION.md`; **references, not dialogue** |
| animated water, 4 frames, banks 0/8/10/12 | instruction-level measured | **1,308 writes, 0 outside vblank, minimum 111 cycles remaining** |
| **rendered tearing for animated water** | **NOT PASSED** | replaced by instruction-level timing under an explicit architectural exception — §5 |
| per-frame VRAM queue occupancy | instruction-level measured | **1,830 frames, maximum 48 of 84** — §4 |
| per-frame CPU budget | instruction-level measured | complete-frame accounting, `tools/frame_budget.py` |
| determinism | host-verified | a complete second build, compared byte for byte, both targets |
| **the supported map contract** | host-verified, emulation-verified | `MAP_CONTRACT.md` — §3 |

---

## 2. Camera boundaries: all four clamps, all four corners

`EmulatedOverworldClampCoverage`, on the **production overworld** (32×30,
`cam_max` 256 × 240). Every state is reached by walking from the village
through its ordinary exit, and **the route is asserted to have reached the
camera state before the result is evaluated** — a route that stopped short
would pass while never visiting the state under test.

| State | Camera | Palettes | Tiles |
|---|---|--:|--:|
| east clamp | (256, 128) | 0 wrong | 0 wrong |
| west clamp | (0, 128) | 0 | 0 |
| north clamp, mid-range X | (216, 0) | 0 | 0 |
| south clamp, mid-range X | (216, 240) | 0 | 0 |
| NE corner | (256, 0) | 0 | 0 |
| SE corner | (256, 240) | 0 | 0 |
| NW corner | (0, 0) | 0 | 0 |
| SW corner | (0, 240) | 0 | 0 |

**A corner is not the conjunction of two edges.** At a corner both streaming
cursors are parked at once, so neither axis can produce a crossing to repair
the other's work. They are listed separately for that reason.

**Nametable wrap at a clamp is covered by the vertical states.** The overworld
is 32×30 metatiles = 32×60 tile rows, exactly the ring, so `cam_y = 0` shows
the first physical nametable and `cam_y = 240` shows the second. The SE and SW
corners therefore exercise a clamped camera in the second nametable; the NE
and NW do so in the first.

### What discriminates, and what does not

**This is stated rather than glossed, because M1-E-A is what happens when it
is not.** On map 4 the clamped left-edge column is palette 0 — the same value
an out-of-map lookup leaves behind — so an eight-pixel permanent artifact was
**present and invisible** there, measured at zero mismatches through
36,230-frame runs.

| Clamp | Discriminates a stale blank palette? | Why |
|---|---|---|
| **east** | **yes** | at `cam_x = 256` the leftmost visible metatile column is 16, the river, palette 1 |
| **west** | **yes** | at `cam_x = 0` the rightmost visible column is 15, also the river |
| **north** | **no** | at `cam_y = 0` the bottom-most visible metatile row is 14 — the bridge, uniform palette 0 across the whole width |
| **south** | **no** | at `cam_y = 240` the topmost visible row is 15, the same |

So the vertical clamp tests are **coverage of those camera states, not a
discriminating oracle for them.** §7 of 015-A forbids papering over that by
requiring production maps to use particular palettes — production artists may
legitimately author palette-0 terrain. **The discriminating vertical case is
the axis fixture's**, whose terrain is water off its walkable spine.

`EmulatedOverworldClampCoverage` asserts **both halves** — that the X clamps
discriminate and that the Y clamps do not — so neither can quietly stop being
true. If the Y-clamp assertion ever fails that is good news: the overworld's
bridge rows have stopped being uniform palette 0 and the vertical clamps have
become discriminating.

---

## 3. Test-only fixture builds

**Reported separately from the production build**, as §13 requires. These are
separate ROMs built from resource trees under `tests/fixtures/` by `make
axis-fixture` and `make capacity-fixture`, each with its own generated-asset
and object directory. **The production ROM is byte-identical across their
entire existence.**

**An observation on a fixture ROM is evidence about the ENGINE in a camera or
addressing state no authored map can reach. It is not evidence about the
shipped game's content, and no figure measured on one may be quoted as a
production measurement.**

| Fixture | Dimensions | `cam_max` | What it qualifies |
|---|---|---|---|
| corridor | 32×15 | (256, **0**) | horizontal scrolling with `stream_row` unable to cross |
| shaft | 16×30 | (**0**, 240) | vertical scrolling with `stream_column` unable to cross |
| capacity | 60×128 | (704, 1808) | the 128-row addressing limit; 16-bit coordinates on both axes |

### Why they exist

**No authored map scrolls on one axis only.** All six are 16×15
non-scrolling or scroll on both axes, so `stream_column`'s boundary guard had
never run with `stream_row` unable to cross, and `stream_row`'s unguarded
equivalent had never run with `stream_column` unable to cross.
`HostProductionMapAxisPremise` fails if an authored map ever becomes
single-axis — which is the signal that the fixtures' coverage has become
production coverage.

**No transition arrived at a clamped camera on a scrolling map.** Five of the
six authored arrivals are on non-scrolling maps and the sixth is mid-range at
cam (16, 136). The fixtures' two transitions arrive clamped, **one per axis**:
corridor (1,6) → shaft (8,27) with `cam_y` clamped at 240, and shaft (7,2) →
corridor (28,7) with `cam_x` clamped at 256. Each arrival is checked for
every item §4 lists: position, **facing**, camera, nametable, attributes,
**sprite composition**, **animation bank** and **scroll publication**.

**Each fixture asserts its own discrimination before testing anything.** The
metatile line the clamped boundary case aliases onto must not be uniformly
palette 0, or the fixture would pass vacuously.

### The capacity fixture and the 128-row limit

**The compiler advertised 255 rows and the runtime could address 128.** Every
map-row lookup computes the row-pointer offset with an 8-bit `asl a` whose
carry is discarded, and `(ptr),y` reaches 256 bytes — so exactly 128 two-byte
entries exist and **row 128 would alias row 0.** Six sites, all the same
shape; each bounds-checks against `map_height` first, which rejects rows past
the end of the map and does nothing about aliasing.

The fixture is 60×128. **Row 127 uses offsets 254 and 255, the last that
exist**, and its terrain is wall at palette 2 where row 0 is water at palette
1 — so an aliased lookup shows as a palette mismatch rather than as nothing.
`MAP_CONTRACT.md` §4 is the full record.

---

## 4. The VRAM queue distribution

`tools/measure_queue_distribution.py`, **host-side, no production RAM**.
`str_qpeak` is a peak and M1-F gap G6 was that a peak says nothing about
whether it is an outlier or the common case.

**1,830 frames across the production route and synthetic states 0, 1 and 9.**
Evidence: `evidence/m1f-queue/queue_distribution.txt`.

| | |
|---|--:|
| maximum occupancy | **48 of the 84-byte budget** |
| median | 0 |
| frames that queued nothing, production route | **720 of 792, 90.9%** |
| frames at ≥ 80% of the budget | **0** |
| refused required operations | **0** |
| partial drains | **0** |
| measured maximum vs the ROM's `str_qpeak` | **48 = 48** |

**By streaming class** — which a byte count does not reveal, since 48 bytes
could be one row crossing or two column crossings:

| Class | Max | Mean | Frames |
|---|--:|--:|--:|
| **row crossing** | **48** | 48.0 | 38 |
| column crossing | 39 | 39.0 | 31 |
| no crossing | 40 | 0.2 | 723 |

**The binding case is a row crossing, every time, at exactly 48 bytes.** The
"no crossing" class reaching 40 is not a contradiction: a crossing's attribute
work can be queued on the frame after its tile work.

**NMI duration: median 1,275 cycles, maximum 2,049** — and that is the **whole
handler**, which overstates the vertical-blank cost by about 610 cycles
because `input_poll`, `apu_tick` and the frame counters run after the last PPU
register write (invariant 5).

---

## 5. What is NOT verified

Stated plainly, because a coverage matrix that only lists successes is a
marketing document.

1. **Rendered-frame tearing for animated water has not passed.** It is
   covered by an **explicit architectural exception** (014-C §2) that replaces
   the criterion with instruction-level mapper timing qualification. **This is
   not a passing tear test.** Four rendered-frame methods were tried and all
   four passed on a build whose R0 write is verified at scanline 33-169.
   **The reason Mesen's output is indistinguishable remains unknown and no
   emulator limitation is claimed.** `M1E_QUALIFICATION.md` §6.
2. **`stream_row` has no out-of-map boundary guard** where `stream_column`
   does. **The hazard is reachable and its consequence is not**: at the
   vertical clamp `stream_row` requests world tile row 60 of a 60-row map,
   once, for all sixteen quadrant columns, and stages the answer into physical
   row 0 — which is not on screen there, and which the northward traverse
   rewrites before it becomes visible. **0 displayed mismatches at the clamp
   and at every camera position on the way back.** Measured, one fixture, one
   route; evidence in `evidence/m1f-row-clamp/`. §3 of 015-A forbids a
   speculative correction and this is the evidence for obeying it rather than
   an assumption. **A map whose geometry put that physical row on screen at
   its own vertical clamp would need this re-measured.**
3. **Nothing is physically verified.**
4. **Sampled cycle measurements are not an exhaustive worst case.** M1-D.0's
   fourth acceptance condition: 1,200 of 36,232 frames were measured
   instruction-level, the binding class 23 times.
5. **The height cap is qualified at 128 and nowhere between 61 and 127.** The
   capacity fixture is the only map above 60 rows that has ever run.
6. **No map between 7,959 and 8,000 encoded bytes has been built.**
7. **Single-axis scrolling is qualified on test fixtures, not on authored
   content.**
8. **The eight-active / three-rendered envelope is a qualified synthetic
   resource envelope, not an unconditional production capacity guarantee.**
   No production NPC behaviour or visibility management exists, and 42.1% of
   sustained frames rendered more than three NPCs because nothing stops the
   fixture's NPCs wandering into view.
9. **Interaction publishes a reference and flashes the screen. There is no
   dialogue**, and nothing here should be read as saying otherwise.

---

## 6. Negative controls

**A test that cannot fail is not a test**, and this project has found six
vacuous tests by disbelieving a passing control. Every control below must keep
failing; `tools/run_fixture_controls.sh` runs the fixture ones and reports
both halves.

| Control | Must fail | Must still pass |
|---|---|---|
| `break_clamp_guard.py` | `EmulatedClampedCameraPalettes` on the production ROM; `EmulatedSingleAxisHorizontalScroll` on the axis fixture | every unclamped oracle; **`EmulatedSingleAxisVerticalScroll`**, because the guard is the column path's |
| `break_row_clamp.py` | `EmulatedSingleAxisVerticalScroll` | **`EmulatedSingleAxisHorizontalScroll` in full** — the corridor is fifteen metatiles tall, so no row is ever streamed there to break |
| `break_row_alias.py` | `EmulatedCapacityLimits`' row-127 test | the same class's row-0 test, and every production test: no authored map has a row above 59 |
| `break_water_timing.py` | `tools/measure_water_vblank.py`, **160 of 160 writes outside vblank, exit 1** | — |
| `break_water_bank.py`, `break_water_unrelated.py` | the water bank assertions | the unrelated ones |
| `break_river_barrier.py` | the overworld accessibility tests | — |
| `break_npc_prefix_bound.py` | the whole-table iteration tests | — |

**One control was reworked during M1-F and the reason is instructive.**
`break_row_clamp.py`'s first version forced the blank palette only at
`cam_y == cam_max_y`, reasoning that this reproduced the clamp case — and the
vertical fixture **passed all eight tests with it applied.** The condition
fired and the staged value was wrong; nothing displayed it, for the reason
§5.2 records. **A control whose effect is invisible proves nothing about the
oracle**, so it is now unconditional on the row-streaming path, where what it
establishes is the axis asymmetry G1 is about.

---

## 7. The gate

| | |
|---|---|
| serial gate | `make test` — **permanently preserved as the reference and fallback** |
| parallel gate | `make test-parallel` — the same complete inventory, suitable as the ordinary path |
| iteration loop | `make test-quick` — skips the three 36,230-frame stability runs **and says so** |
| independent emulator | `make mesen-qualify` |
| determinism | `make validate`, `make world-validate` |

**A gate run reports zero skips, zero failures, zero errors, and zero
missing, duplicated or unexpected tests.** The parallel runner reconciles its
inventory as set algebra over test identifiers, because a count alone would
pass while running one test twice and omitting another.

**Reproduce any parallel failure serially before believing it.** Its
equivalence to the serial gate is established against passing runs only.
