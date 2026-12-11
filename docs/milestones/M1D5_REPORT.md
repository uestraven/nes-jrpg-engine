# M1-D.5 — integrated world demonstration: report

Assignment 013. Baseline `67b01d7`; the approved assessment is
`M1D5_INVESTIGATION.md`.

**What changed, in total: eight metatiles of map data.** No runtime change, no
new RAM, no new artwork, no NPC moved. Everything else in this milestone is
verification, measurement and the correction of four wrong explanations.

---

## 1. The overworld was two maps, and now it is one

The river ran `W~~W` down columns 14–17 on **all thirty rows with no crossing
anywhere**, so the authored terrain was two connected components of **343 and
338** walkable metatiles with both entries — spawn (8,8) and the village
arrival (8,15) — in the western one. **Half the map had never been reached by
a player, a test or a measurement.** `o3` and `o5` were not awkward
placements; they were on the far side.

The path on rows 14–15 already ran the full width of **both banks** and
stopped at the water. The map was drawn as though a crossing existed.

**Eight metatiles: `W~~W` → `####` at columns 14–17, rows 14 and 15.**

| | before | after |
|---|--:|--:|
| walkable metatiles | 681 | **689** |
| **reachable from every entry** | **338 (49.6%)** | **689 (100%)** |
| connected components | 2 | **1** |
| newly reachable | — | **351** |
| overworld compiled size | 1,036 B | **1,036 B** |
| `RESMAP` total | 6,351 B | **6,351 B** |

**No new artwork, terrain class or runtime functionality**, as §1 requires.
There is no bridge metatile in the village tileset; `expanse.json` established
in M1-C that a bridge here is `path` laid across water, and this reuses that
convention. Collision class `open`, palette 0, existing format, unchanged
dimensions.

**The attribute rule survives exactly.** Rows 14–15 are an aligned pair and
`path` is palette 0, so both affected 2×2 blocks — columns 14–15 and 16–17 —
are uniformly palette 0 and share no attribute cell with a palette-1 river
tile. Pinned by a test, not asserted here.

**Every NPC position, authored identity, behaviour classification and
interaction reference is untouched**, including `o2`'s approved zero
reference. Six overworld NPCs retained. No terrain-derived pacing envelope
changed: no pacer stands on row 14 or 15, and `o1` keeps (0,27)–(13,27) while
`o4` keeps (0,20)–(13,20).

### Accessibility, verified

| NPC | before | after |
|---|---|---|
| **o3** (29,14) | **nowhere** | **all four sides** |
| **o5** (28,3) | **nowhere** | up, left, right |
| the other thirteen | unchanged | unchanged |

**All four environments are now 100% reachable from every entry** — village
172/172, interior 170/170, storeroom 182/182, overworld 689/689.

---

## 2. The diagnostic black screen — two wrong explanations, and the architect caught the second

**§2 was right and my §4 was wrong.** This is the substantive correction of
the milestone.

**The first explanation** (`M1D5_DEFERRED_ITEMS.md` §2, `M1D4_HANDOFF.md` §3,
`M1D4_REPORT.md` §8, and a comment in `qualify_world_npcs.lua`) was
*"`load_scene` writes dark palettes and the real ones have not been applied
yet."* Palette RAM holds `0f0919270f0111310f0616300f071830` — the real,
full-brightness values — for the entire window. A diagnostic selection never
calls `fade_out`, so `fade_level` is zero and `fade_colour` at zero is the
identity.

**The second was mine**: *"one frame where the `ppu_mask` shadow reads `$1C`
while the register reads `$00`"*, with a `wait_frame` proposed to close it.
**`ppu_render_on` tail-calls `frame_begin`, which waits for vblank, writes
PPUMASK directly from the shadow and only then returns** — so the discrepancy
cannot outlive `frame_begin`, and `frame_begin` is *inside* `load_scene`. A
frame-granular probe cannot see that: `run_frames(1)` can return in the middle
of the vblank wait and make a sub-frame window look like a whole frame.

### Measured, instruction by instruction

`tools/measure_scene_visibility.py`, cycles from `load_scene` entry:

| | cycles |
|---|--:|
| `ppu_render_off` entered | 11 |
| PPUMASK register → `$00` | 21,149 |
| `ppu_render_on` entered | 795,773 |
| `ppu_mask` **shadow** → `$1C` | 795,776 |
| `frame_begin` entered | 795,839 |
| **PPUMASK register → `$1C` (publication)** | **825,232** |
| `load_scene` returned | 825,256 |

**`load_scene` takes 825,256 cycles — 27.7 frames — and the screen is black
for 27 of them because rendering is OFF.** That is what filling both physical
nametables costs. Publication lands **24 cycles before `load_scene`
returns**, and at that moment the destination is already composed: **OAM slot
0 is 111, not the parked `$FF`**, the palettes are the authored ones,
`fade_level` is 0 and `demo_redraw` is 0. One frame later the register reads
`$1C` and both nametables are filled (896 and 960 non-zero bytes).

The shadow/register window is **29,456 cycles — one vblank wait, sub-frame**.

### Classification and disposition

**An observation and readiness-testing defect, not a renderer defect** — §2's
own words for this outcome. **No `wait_frame` was added. No `scene_visible`
byte was allocated.** The correction went to the verification method.

Two findings stated as positive claims, per §3:

* **`demo_redraw` indicates a REQUESTED redraw, not a completed scene.** It is
  cleared at the *top* of `load_scene`, before `ppu_render_off`, so it reads
  zero for all 27 blank frames.
* **The `ppu_mask` shadow alone is never proof that a destination frame has
  rendered.** The register is what the PPU obeys. **`frame_begin` writes PPUMASK DIRECTLY, on the main thread.** It is not an NMI publication: `frame_begin` waits for vblank, writes `ppu_mask` to `$2001` itself, then enables the NMI. The NMI publishes `ppu_mask` on every *subsequent* frame, so the initial publication and the steady-state one are different writers. The captured
  258-byte black PNG was taken inside that sub-frame window.

**Four explanations corrected in place, not three.** §3 named three; the
fourth was `M1D4_REPORT.md` §8 and is annotated with its original text intact.
A fifth mention, in `src/world/demo.s`, is **correct** — it describes the
*walked* path, where `fade_out` really does leave `fade_level` at its darkest
— and now says so explicitly.

---

## 3. The integrated exploration route

Fifteen steps, chained from the ROM's actual boot position, with **no
diagnostic map selection anywhere in it**. §4 forbids the selectors
substituting for the traversal and this never touches one.

| # | map | from → to | steps | what it exercises |
|--:|---|---|--:|---|
| 1 | village | (8,7) → (9,11) | 5 | **walk INTO the non-solid cat** |
| 2 | village | (9,11) → (7,1) | 12 | face the `pace_h` merchant |
| 3 | village | → interior | 9 | the west door |
| 4 | interior | (6,12) → (13,3) | 16 | the **only** `pace_v` NPC |
| 5 | interior | → village | 17 | **return journey from the interior NPC** |
| 6 | village | (4,6) → (13,12) | 17 | face the `still` guard |
| 7 | village | → storeroom | 15 | the east door |
| 8 | storeroom | (7,12) → (3,6) | 10 | the `pace_h` porter |
| 9 | storeroom | → village | 11 | **return journey from the storeroom NPC** |
| 10 | village | → overworld | 10 | out |
| 11 | overworld | (8,15) → (29,13) | 23 | **EASTBOUND over the crossing**, beside `o3` |
| 12 | overworld | (29,13) → (29,3) | 12 | north through the eastern half, beside `o5` |
| 13 | overworld | (29,3) → (2,3) | 49 | **WESTBOUND over the crossing** |
| 14 | overworld | → village | 17 | connection used again |
| 15 | village | → overworld | 4 | and again |

### Three counts, kept apart — §4 requires it

| | |
|---|--:|
| **route-search steps** (breadth-first result) | **227** |
| **logical metatile advances** (`player_mt_*` observed) | **220** |
| **controller-input frames** | **239** |
| of which refused by a pacer | **12** |
| crossings fired | **7** |
| environments visited | **4** |

They are three different numbers and the differences are explained, not
absorbed. **227 − 220 = 7** is exactly the crossings: route search counts the
step that *fires* a transition, and the walk stops counting advances there
because the player's metatile is then the arrival tile in another map.
**239 − 227 = 12** is the refusals: the village merchant paces (6,2)–(9,2)
straight across the shortest way to the west door, and a pacer **delays** a
route rather than denying it. Both differences are derived from the plan, not
written down — a literal was wrong the first time, because I counted six
crossing steps where the plan has seven.

**Both crossings are asserted to use the new metatiles**, not assumed:
eastbound and westbound each traverse (14,14)–(17,14). A future edit that
opened some other path would make the plan still succeed while never touching
the crossing, and the test would fail.

### `o3` and `o5` interact meaningfully

Reached through ordinary play — the village's overworld door, then walked —
and each publishes its **authored** reference, with the authored JSON as the
oracle:

| NPC | stand | face | result | reference |
|---|---|---|---|--:|
| o3 (29,14) | (29,13) | down | `ACT_RESOLVED` | **33** |
| o5 (28,3) | (29,3) | left | `ACT_RESOLVED` | **35** |

Each published on **exactly one frame**, as the contract requires.

### A routing hazard found by walking it

**The overworld's trigger back to the village sits at (8,14) — ON the path row
the crossing uses.** A route that avoided only stationary solid NPCs stepped
onto it from the arrival tile (8,15) and the player was returned to the
village before reaching the river at all. It cost two test failures.

CLAUDE.md already said this: *"a route that merely needs to arrive somewhere
must exclude parked tiles **and transition triggers**."* I had excluded only
the first. `world_routes.route_obstacles()` is now the one definition of that
set and both the plan generator and the emulated tests use it.

---

## 4. CPU qualification

Complete-frame accounting throughout — `tools/frame_budget.py`'s accounting,
every cycle charged including the NMI. **The production 4,500-cycle contract
applies**: this is authored content on a production map, not a synthetic
workload.

### §5's six conditions, all measured

| condition | worst idle | margin | n |
|---|--:|--:|--:|
| **successful buffered dispatch on arrival** | 21,646 | **+17,146** | 4 |
| **successful dispatch + ROW streaming** | **6,674** | **+2,174** | 1 |
| **successful dispatch + COLUMN streaming** | 7,874 | +3,374 | 1 |
| **held input against a solid NPC** | 22,422 | +17,922 | 240 |
| **NPC decision coinciding with interaction** | 6,736 | +2,236 | 1 |
| **sustained eastern traversal** | **5,644** | **+1,144** | 2,891 frames |
| camera + ROW streaming, **no** dispatch | **4,770** | **+270** | 13 |

### The outstanding coincidence occurred, and `o3` is why

§5 asked for it to be *verified*, not assumed. It is now sampled:
`step-complete+DISPATCH+camera-moved+ROW-stream`, **one frame, 6,674 cycles
idle, +2,174** — and it came from **`o3` at (29,14) approached downward**,
exactly the production workload §5 designated. **No instrumented fixture was
needed**, and the production movement contract is untouched.

M1-D.4-A could not sample this for a content reason: every reachable overworld
NPC sat where the vertical camera is clamped, stepped aside, or was
unreachable. The bridge removed the content reason.

### The figure of record is still 4,770

**The dispatch frame is not the worst frame.** Row streaming costs far more
than a dispatch does, and the worst frame measured anywhere remains
**4,770 cycles, +270**, from the buffered-interaction harness on the *western*
overworld — unchanged by this milestone.

**The eastern half is not worse than the western half**, and that is the
finding rather than an assumption: its worst sustained frame is 5,644
(+1,144) across 2,891 measured frames. **But the two numbers come from
different harnesses with different input patterns and must not be compared as
though they were the same experiment.** What can be said is that the eastern
terrain breached nothing.

| | |
|---|--:|
| frames that overran or could not be measured | **0** |
| missed deadlines reported by the ROM | **0** |
| refused required VRAM operations | **0** |

**Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies: a
sampled worst case is not a guarantee. 2,891 frames of eastern traversal plus
47 constructed coincidence frames is coverage, not proof.

---

## 5. Resources — nothing moved

| | |
|---|--:|
| internal RAM available | **547 bytes** |
| margin above the 512-byte protected reservation | **35 bytes** |
| new persistent RAM | **0** |
| ZEROPAGE / BSS | 166 / 567 |
| overworld compiled size | 1,036 B, **unchanged** |
| `RESMAP` | 6,351 B, **unchanged** |
| `ENT_MAX` | 8 |
| `Q_BUDGET_WORLD` | 84 |
| new per-entity bytes | **0** |

§6's baseline is held exactly. The map format, entity capacity, VRAM queue
budget, movement contract, interaction contract and renderer architecture are
all untouched. Bounded NPC activation remains deferred.

---

## 6. Verification added

| | |
|---|--:|
| `HostWorldAccessibility` | **5 tests** |
| `EmulatedIntegratedTraversal` | **2 tests** |
| `EmulatedEasternOverworldInteraction` | **1 test** |
| `EmulatedDiagnosticSceneVisibility` | **5 tests** |
| `EmulatedDispatchDuringRowStreaming` | **1 test** |
| negative control | **`tools/break_river_barrier.py`** |
| Mesen item | **`world-visibility`**, rendered-frame evidence |
| measurement tools | `measure_scene_visibility.py`, `measure_east_overworld.py` |

**The host tests carry the weight and they are free.** The whole §1 analysis
is map arithmetic: five tests, eight milliseconds, no emulator. **They would
have caught the split river at any point in the last four milestones.** That
is the lesson of this milestone more than the bridge is.

### The negative control, and the vacuous test it caught

`tools/break_river_barrier.py` restores `W~~W` on rows 14–15. Run in an
isolated worktree at `b511eaf`: **8 failing results across 6 of the 7 new test
classes.**

| broken | |
|---|---|
| `test_every_world_map_is_one_connected_component_from_its_entries` | FAIL |
| `test_every_authored_npc_is_approachable_through_the_connected_world` | FAIL |
| `test_the_river_crossing_is_what_connects_the_two_overworld_halves` | FAIL |
| `test_the_integrated_route_is_walkable_end_to_end` | ERROR — the plan stops being routable |
| `test_the_river_crossing_is_traversed_in_both_directions` | ERROR |
| `test_both_eastern_npcs_resolve_their_authored_reference` | FAIL for **both** o3 and o5 |
| `test_a_resolved_dispatch_lands_on_a_streaming_arrival` | FAIL |

| **still passing, and this is the discriminating part** | |
|---|---|
| `test_the_crossing_shares_no_attribute_cell_with_the_river` | river tiles are uniformly palette 1, so the palette rule was never what the crossing was for |
| all five `EmulatedDiagnosticSceneVisibility` tests | independent of the map |
| **the asset compiler itself** | its validators ask whether *essential* tiles stay connected to the spawn, and they always did |

**That last row is also the precise reason this went unnoticed for four
milestones.** The compiler asked a narrower question and got the right answer
to it.

### THE CONTROL CAUGHT A VACUOUS TEST OF MINE

**On its first run the control broke five of the six accessibility tests and
NOT `test_every_authored_npc_is_approachable_through_the_connected_world`.**
"Do not believe a control that passes" is in CLAUDE.md for exactly this.

`fresh()` in `test_host_npc.py` does not call `validate_npcs`, so `m["_npcs"]`
was **absent** and every NPC loop iterated **nothing**. The test had been
passing on the real build while checking nothing at all. `setUpClass` now
validates the populations and the test refuses to run against an empty one.

**Making it non-vacuous then showed my obstacle model was wrong.** It reported
`o1` at (3,27) unapproachable — because `o4` is a `pace_h` NPC at (8,20) whose
terrain segment is the maximal open run on row 20, **the entire width of the
western half**, so treating a pacer's segment as a wall severed everything
below row 20 from both entries.

**A pacer's segment is the right bound for essential-TILE protection and the
wrong bound for CONNECTIVITY** — but the reason is coverage, not safety, and
an earlier version of this paragraph overstated it.

> **CORRECTED, Assignment 014 §1.** It read "a pacer occupies one tile at a
> time and vacates every tile it enters: it can delay a route and cannot deny
> one". **That universal claim is false and this project already knew it.**
> M1-D.3 measured that `behaviour` commits the reversed facing *before*
> `can_step`, so a refusal shifts the oscillation window instead of
> cancelling out — a pacer's excursion grew from 1 to 2 metatiles under
> sustained blocking — and a pacer can be **PINNED** against a wall with the
> player on the other side, with no legal step either way. A pinned pacer
> holds its tile indefinitely and **can** deny a route. The compiler's own
> rejection message says `CANNOT BE ASSUMED TO VACATE`, and
> `HostNpcPlacementProtection` asserts it never says "vacates every tile".

**Four claims, kept apart** — `world_routes.route_obstacles` is where they are
written down:

| class | what it is | strength |
|---|---|---|
| 1 | **static terrain connectivity** — flood fill, no entities | sound and absolute |
| 2 | **candidate route planning** — `route_obstacles` | *usually* walkable; a step may be refused |
| 3 | **observed successful traversal** — a run that arrived | evidence about that run only |
| 4 | **conservative essential-route guarantee** — `_validate_npc_placement`, whole segment, cannot be assumed to vacate | **the only guarantee, and not weakened** |

This test is **class 2**. The integrated traversal is **class 3**, and it
retains **bounded retries and verified arrival** — which is what its **12
refused steps** against the village merchant are evidence of, counted as the
input frames they are rather than smoothed away.

This is the fifth vacuous test this project has found by disbelieving a
passing control.

### Scene visibility is qualified from two independent kinds of evidence

§7 requires both. `EmulatedDiagnosticSceneVisibility` supplies **runtime**
evidence at cycle granularity — the publication ordering, the composed
destination, the sub-frame bound, and `demo_redraw`'s request-flag semantics
read out of `demo.s` itself. `qualify_world_visibility.lua` supplies
**rendered-frame** evidence from `emu.getScreenBuffer()`, which the Python
emulator cannot produce at all because it models PPU memory and not video.

**No existing test was weakened.** The one assertion that changed —
`EmulatedBlockedNpcAnimation`'s sampling — was corrected before this milestone
began, at `22d5e2b`, and for an unrelated reason.

---

## 7. Limitations

1. **Sampled, not exhaustive** — §4.
2. **The west and east worst-frame figures come from different harnesses** and
   are not a controlled comparison.
3. **Nothing interprets an interaction reference.** `act_id` is published and
   unused.
4. **The demonstration flash is still demonstration-only** and is not a
   presentation API.
5. **Stationary `anim` NPCs still animate with walking frames.** A known
   limitation awaiting idle artwork, explicitly excluded from §12.
6. **The 27-frame diagnostic blank is unchanged**, deliberately: it is a
   consequence of filling both nametables, and §7 forbids loader optimization.
7. **Nothing is physically verified.**

---

## 8. Final qualification

| | |
|---|---|
| **production ROM** | `e21ebecf4df77916d2b2e62ec90501d93eeeef9a3b36e9e20b5abb22e95a39c3` |
| **gate** | `make test-parallel` — **747 / 747 passed** |
| failures / errors / skips | **0 / 0 / 0** |
| inventory | reconciled — 0 missing, 0 duplicated, 0 unexpected |
| expected failures / unexpected successes | 0 / 0 |
| wall clock | 1,286 s, 4 workers, efficiency 0.82 |
| artifacts after the run | **unchanged** |
| **authentic Mesen qualification** | **37 items, 1,740 checks, 0 items failed** |
| of which the new `world-visibility` item | **18 checks, 0 failed** |
| **determinism, production ROM** | `nes`, `prg` and `chr` all **byte-identical** across a complete second build |
| **determinism, diagnostic ROM** | `41ca6a47…`, **byte-identical** |
| negative control | **8 failing results across 6 of 7 new classes** |
| internal RAM available | **547 bytes**, margin **35** |
| worst complete-frame idle | **4,770 cycles, +270** |
| overruns / missed deadlines / refused VRAM ops | **0 / 0 / 0** |

**Historical artifacts are preserved.** `evidence/owner-validation/`,
`release/`, `release-demo/` and the committed `evidence/` tree are untouched;
the M1-D.1 ROM `97597124…` and the M1-D.4 ROM `9b64132f…` remain as accepted
records. No tag was created, moved or deleted.

Owner playtesting instructions are in `M1D5_HANDOFF.md` §7.
