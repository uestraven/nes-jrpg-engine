# M1-D.5 — integrated world demonstration: pre-implementation assessment

Assignment 013 §3. Baseline `22d5e2b`, production ROM `9b64132f…`.

**Headline: the overworld is not a map with two awkward NPCs in it. It is two
maps.** The river at columns 14–17 runs the full height of the map with no
crossing anywhere, so the authored terrain is split into **two components of
343 and 338 walkable metatiles** and the player has only ever been able to
stand in one of them. `o3` and `o5` are not isolated placements; they are
simply on the far side. **Half the overworld has never been reachable, and
nothing in the project said so** — the 338-of-681 figure was recorded in
M1-D.4 as a property of two NPCs rather than of the map.

Everything else assessed here is in good order. The three one-screen
environments are **100% reachable**, every connection is bidirectional, and
after one eight-metatile terrain change **every authored NPC in the
demonstration is approachable and every behaviour class stays represented
without moving a single NPC.**

**Three recommendations, and one of them is a correction to this project's own
records.** §4's recorded explanation of the black-screen window is wrong, and
measurement says so plainly.

Stop condition: this is the §3 checkpoint. No content or runtime change has
been made.

---

## 1. Environment connectivity

Six maps compile; **four are the world** and two are reachable only through
the diagnostic selector.

| map | id | size | role |
|---|--:|---|---|
| village | 0 | 16×15 | hub — three doors |
| overworld | 1 | 32×30 | the only oversized map; four regions |
| interior | 2 | 16×15 | west house |
| storeroom | 5 | 16×15 | east house |
| palette_demo | 3 | 16×15 | **no transitions** — M1-B attribute test pattern |
| expanse | 4 | 64×60 | **no transitions** — M1-C streaming fixture |

Every authored transition, and every one has a return:

| from | trigger | to | arrive | facing |
|---|---|---|---|---|
| overworld | (8,14) | village | (8,9) | up |
| village | (8,13) | overworld | (8,15) | down |
| village | (4,5) | interior | (6,12) | up |
| interior | (6,13) | village | (4,6) | down |
| village | (11,5) | storeroom | (7,12) | up |
| storeroom | (7,13) | village | (11,6) | down |

**The connection graph is a star on the village and it is fully
bidirectional.** Nothing is one-way and nothing is orphaned. `palette_demo`
and `expanse` are deliberately outside it — they are engineering fixtures, not
places, and §6's integrated traversal should not try to include them.

---

## 2. Reachability, measured by flood fill from every entry

Entries are the authored spawn plus every inbound transition arrival, because
both are ways a player legitimately comes to stand somewhere.

| map | walkable | reachable | components | component sizes |
|---|--:|--:|--:|---|
| **overworld** | 681 | **338 (49.6%)** | **2** | **343, 338** |
| village | 172 | **172 (100%)** | 1 | 172 |
| interior | 170 | **170 (100%)** | 1 | 170 |
| storeroom | 182 | **182 (100%)** | 1 | 182 |

### The overworld's two halves

```
13 ..............W~~W..............
14 ##############W~~W##############     <-- the path runs to BOTH banks
15 ##############W~~W##############         and stops at the water
16 ..............W~~W..............
```

The river is `W~~W` on **every one of rows 0–29**. The east–west path on rows
14–15 spans the full width of **each bank** and simply stops at the water on
both sides. **The map is drawn as though a crossing exists.** There is no
bridge metatile in the tileset and none was ever authored here.

Both entries — spawn (8,8) and the village arrival (8,15) — are west of the
river, so the reachable component is the western one and the entire eastern
half has never been visited by anything: not a player, not a test, not a
measurement.

---

## 3. NPC accessibility

"Accessible" means **at least one cardinal adjacent metatile that is both
walkable and in the reachable component** — the condition §5 states, and the
condition interaction actually needs, since the player must stand there and
face the NPC.

| map | NPC | at | behaviour | solid | ref | approach from |
|---|---|---|---|:-:|--:|---|
| overworld | o0 | (2,2) | still | ● | 30 | down, left, right |
| overworld | o1 | (3,27) | pace_h | ● | 31 | up, left, right |
| overworld | o2 | (13,2) | anim | ● | **0** | down, left |
| overworld | **o3** | (29,14) | still | ● | 33 | **nowhere** |
| overworld | o4 | (8,20) | pace_h | ● | 34 | all four |
| overworld | **o5** | (28,3) | anim | ● | 35 | **nowhere** |
| village | elder | (3,1) | still | ● | 1 | up, left, right |
| village | child | (14,5) | anim | ● | 2 | up, down, right |
| village | merchant | (7,2) | pace_h | ● | 3 | all four |
| village | guard | (13,13) | still | ● | 4 | all four |
| village | stray cat | (9,11) | anim | ○ | 5 | all four |
| interior | innkeeper | (2,2) | still | ● | 5 | all four |
| interior | patron | (9,8) | anim | ● | 6 | up, down, left |
| interior | sweeper | (14,3) | pace_v | ● | 6 | down, left |
| storeroom | porter | (3,5) | pace_h | ● | 7 | up, down, right, left |

**Exactly two NPCs are inaccessible and both are east of the river.** Every
adjacent tile of each is *walkable* — the terrain around them is fine. They
are unreachable only because the component they sit in is unreachable.

### Behaviour coverage is complete and would survive untouched

§5 asks for representative examples to be preserved. They all exist today:

| required example | where |
|---|---|
| stationary | o0, o3, elder, guard, innkeeper |
| animated stationary | o2, o5, child, patron, stray cat |
| horizontal pacing | o1, o4, merchant, porter |
| **vertical pacing** | **sweeper only** (interior) |
| solid collision | all but one |
| **non-solid passage** | **stray cat only** (village) |
| shared references | patron & sweeper both 6; stray cat & innkeeper both 5 |
| absent reference | **o2, reference 0** |

**Two of these are single-instance and are therefore load bearing**: the
`pace_v` sweeper and the non-solid stray cat. Neither may be moved or
reclassified without removing the only authored demonstration of its rule.

---

## 4. The diagnostic scene-loading black screen — the recorded cause is wrong

`M1D5_DEFERRED_ITEMS.md` §2 says: *"`load_scene` writes dark palettes and the
real ones have not been applied yet."* **That is not what happens.** The same
explanation appears in `M1D4_HANDOFF.md` §3 and in a comment in
`tools/container/harness/qualify_world_npcs.lua`, and all three need
correcting.

### What measurement shows

A map selection, sampled every frame under the verification emulator, reading
PPU palette RAM directly:

| | |
|---|---|
| background palette RAM through the whole window | **`0f0919270f0111310f0616300f071830`** — constant |
| that value | the **real, full-brightness** palette |
| `fade_level` throughout | **0**, and `fade_colour` at level 0 is the identity |
| frames with the **PPUMASK register** at `$00` | **27** |
| `demo_redraw` during all 27 | **0** |

**The palettes are never dark.** `world_load_palettes` applies `fade_colour`,
but a diagnostic selection never calls `fade_out`, so `fade_level` is zero and
the darkening is a no-op. The screen is black for the ordinary reason: **27
frames of deliberate forced blank**, which is what filling both physical
nametables costs.

### Two real findings, neither of them a palette bug

**`demo_redraw` is cleared at the TOP of `load_scene`, before
`ppu_render_off`.** So `demo_redraw == 0` means "a load has started or
finished" and never distinguishes the two. For all 27 blank frames it reads
zero. Every observer that treated it as a readiness signal was reading a flag
that cannot answer the question — which is why `wait_ready` has to watch the
frame counter and OAM instead, and why the Mesen guard needs a 180-frame
search. **It indicates a REQUESTED redraw, not a completed scene.**

> **THE SECOND FINDING THAT WAS HERE WAS ALSO WRONG, and the architect
> rejected it.** It read: "There is exactly one frame where the `ppu_mask`
> SHADOW says `$1C` and the register still says `$00` … that single frame is
> the captured evidence", and it recommended adding `jsr wait_frame` after
> `ppu_render_on` as the smallest correction.
>
> **`ppu_render_on` tail-calls `frame_begin`, which waits for vblank, writes
> PPUMASK *directly* from the shadow, and only then returns.** So the
> discrepancy cannot outlive `frame_begin` — and `frame_begin` is *inside*
> `load_scene`. A frame-granular probe cannot see that, because
> `run_frames(1)` can return in the middle of the vblank wait and make a
> sub-frame window look like a whole frame. That is the same class of mistake
> the first explanation made, and I made it second.
>
> Measured instruction by instruction, in cycles from `load_scene` entry
> (`tools/measure_scene_visibility.py`):
>
> | | cycles |
> |---|--:|
> | `ppu_render_off` entered | 11 |
> | PPUMASK register → `$00` | 21,149 |
> | `ppu_render_on` entered | 795,773 |
> | `ppu_mask` **shadow** → `$1C` | 795,776 |
> | `frame_begin` entered | 795,839 |
> | **PPUMASK register → `$1C` (publication)** | **825,232** |
> | `load_scene` returned | 825,256 |
>
> The window is **29,456 cycles — one vblank wait, sub-frame, ending 24
> cycles before `load_scene` returns.** At publication the destination is
> already composed: OAM slot 0 is 111, not the parked `$FF`, the palettes are
> the real ones, and both nametables are filled.
>
> **Classification: an observation and readiness-testing defect, not a
> renderer defect** — §2 of the approval names that outcome exactly. **No
> `wait_frame` was added and no `scene_visible` byte was allocated.**
>
> One thing the original wording got right and worth keeping: **the
> `ppu_mask` shadow alone is never proof that a destination frame has
> rendered.** The register is what the PPU obeys.

### What was done instead of a runtime change

§2: "Correct the verification method instead of modifying runtime behavior.
Only propose an additional synchronization operation if a genuine
post-initialization presentation defect remains." None remains, so none was
proposed.

| | |
|---|---|
| `tools/measure_scene_visibility.py` | instruction-level runtime evidence |
| `EmulatedDiagnosticSceneVisibility` | the ordering, the composition, the sub-frame bound, and `demo_redraw`'s request-flag semantics |
| `qualify_world_visibility.lua` | the rendered-frame half, from actual video — which the Python emulator cannot see |
| corrections in place | **four, not three.** The fourth was `M1D4_REPORT.md` §8 |

**Not done, and deliberately: fading the diagnostic selection.** `demo.s`
already records why — the first boot scene would fade up from a black screen
the player never saw go dark — and §7 requires existing controller semantics
and the approved B2 presentation to be preserved. A 27-frame blank on an
engineering selector is not the owner-visible transition.

**Deliberate versus unintended, stated plainly:** all 27 frames are
deliberate, the walked transition's fade is deliberate, and the only
unintended thing in the window is one frame of dishonest state.

---

## 5. Proposed correction: one bridge, eight metatiles, no NPC moved

§4 asks for two approaches to be evaluated.

**Rejected — relocating `o3` and `o5`.** It would move the two NPCs into a
half of the map that already has four, leave 343 walkable metatiles
permanently dead, and discard the only authored content on the east bank. It
also costs interaction-identity churn for no exploration gain, and §4 prefers
the approach that improves exploration.

**Proposed — complete the road.** Replace `W~~W` with `####` at **columns
14–17 on rows 14 and 15**: eight metatiles, on the two rows where the path
already runs to both banks.

**The project already has a convention for this and it is not invented here.**
There is no bridge metatile in the village tileset. `expanse.json`, authored
for M1-C, lays `path` straight across its river at row 44, columns 33–36.
A bridge in this tileset *is* path over water.

### Verified consequences

| | before | after |
|---|--:|--:|
| walkable metatiles | 681 | **689** |
| **reachable** | **338 (49.6%)** | **689 (100%)** |
| components | 2 | **1** |
| newly reachable | — | **351** |
| overworld compiled size | 1,036 B | **1,036 B** |

| NPC | before | after |
|---|---|---|
| o3 (29,14) | **nowhere** | **all four sides** |
| o5 (28,3) | **nowhere** | up, left, right |
| every other NPC | unchanged | unchanged |

**The attribute rule survives exactly.** The overworld's `$palette_rule`
exists because the river is palette 1 and must not share an attribute cell
with palette-0 grass. Rows 14–15 are an aligned pair and `path` is palette 0,
so both affected 2×2 blocks — columns 14–15 and 16–17 — become uniformly
palette 0. Checked: `[0,0,0,0]` and `[0,0,0,0]`.

**The asset compiler accepts it unmodified.** Run against the bridged map, all
of `_validate_npc_placement`, `_npc_envelope`, `_protected_tiles`,
`_validate_npc_capacity`, the conservative scanline check and
`validate_transitions` pass, and every map's byte count is identical.

**No pacer is affected.** No pacing NPC stands on row 14 or 15, so no
terrain-derived envelope changes. `o1` keeps (0,27)–(13,27) and `o4` keeps
(0,20)–(13,20) — both still bounded by the west bank, because the bridge is
ten rows away from either.

**Visual identity is preserved, and arguably repaired.** The river remains a
full-height barrier on 28 of 30 rows. The one crossing is where the road
already pointed on both banks.

**Not percentage-chasing.** §4 warns against opening every disconnected region
to maximise a number. There are only two regions, and this opens the one the
authored road already addresses. Nothing else in the map is disconnected.

**Six NPCs retained, identities untouched**, including `o2`'s approved
zero reference. No NPC is moved, reclassified or renumbered.

---

## 6. The outstanding row-streaming coincidence is solved by the same change

§8 wants a **successful dispatch coinciding with vertical camera movement and
row streaming**. M1-D.4-A could not sample it for a content reason: every
reachable overworld NPC sat where the vertical camera is clamped, stepped
aside, or was unreachable.

**`o3` becomes the fixture, with no instrumented fixture required.**

| | |
|---|---|
| `o3` at | **(29,14)** |
| behaviour | **`still`** — it never steps aside, unlike `o1` and `o4` |
| solid | yes, so a held approach also exercises §8's blocked case |
| reference | **33**, non-zero, so the dispatch RESOLVES |
| approach | south down column 29, rows 11 → 13, then face **down** |

`cam_max_y` is `30·16 − 240 = 240`, and the camera target approaching row 13
is about `208 + 8 − 112 ≈ 104` — **well inside the clamp in both
directions**, so walking down column 29 moves the camera vertically and
crosses metatile row boundaries. Pressing A part-way through the
(29,12) → (29,13) step resolves it **at the arrival boundary with the
direction still held**, which is the frame that also carries camera movement
and row streaming.

**This is ordinary gameplay, not instrumentation** — §8 prefers exactly that,
and §6 requires the integrated traversal not to be a diagnostic substitute.

---

## 7. Proposed integrated qualification route

Every leg below was route-found against the bridged map with
`world_routes.tile_path()`, excluding parked tiles where arrival is the point.
Step counts are shortest-path.

| # | map | from → to | steps | what it exercises |
|--:|---|---|--:|---|
| 1 | overworld | (8,8) → (8,14) | 69 | both axes, column + row streaming |
| 2 | village | (8,9) → (9,11) | 32 | **walk INTO the non-solid cat** |
| 3 | village | (9,11) → (4,5) | 86 | west door |
| 4 | interior | (6,12) → (13,3) | 84 | **`pace_v` sweeper**, shared reference 6 |
| 5 | interior | (6,12) → (6,13) | 13 | return |
| 6 | village | (4,6) → (11,5) | 56 | east door |
| 7 | storeroom | (7,12) → (3,6) | 75 | `pace_h` porter |
| 8 | storeroom | (7,12) → (7,13) | 13 | return |
| 9 | village | (11,6) → (8,13) | 88 | back to the overworld |
| 10 | overworld | (8,15) → (29,13) | **310** | **the bridge**; ends beside `o3` |
| 11 | overworld | (29,13) → (29,3) | 94 | north through the east half, to `o5` |
| 12 | overworld | (29,3) → (8,14) | 369 | back across, re-entering the village |

**Legs 10–12 are 773 steps through terrain nothing has ever walked.** That is
the integration value of the bridge quite apart from the two NPCs.

**Repeated traversal** comes from legs 1/9/12 using the overworld↔village
connection three times and legs 3/5 and 6/8 using each door both ways.

**One correction I made to my own route while deriving it:** I first proposed
approaching `o5` from (28,4), which is a **tree**. The project's own rule
applies — do not assume a neighbour is walkable, choose one that is in the
walkable grid. `o5`'s real approach tiles are (28,2), (27,3) and (29,3).

---

## 8. Expected resource implications

| | effect |
|---|---|
| compiled map bytes | **none** — the overworld stays 1,036 B; RESMAP stays 6,351 B |
| CHR | **none** — no new tile, no new metatile |
| internal RAM | **none proposed**; 547 free, 35-byte margin held |
| `ENT_MAX` | untouched at 8; `map_npc_count` stays 6 on the overworld |
| VRAM queue | untouched; `Q_BUDGET_WORLD` stays 84 |
| new per-entity bytes | **0** |
| the §7 correction | **0 bytes**, one frame |

**One CPU question is genuinely open and must be measured, not assumed.** The
east half has never been streamed. Its terrain is the same classes as the west
half and row 14–15 is now a 32-metatile open run, but §8's measurements must
cover the new area rather than extrapolate from the old one. **If the
production 4,500-cycle contract is breached anywhere on legs 10–12, that stops
for architectural review with the measured evidence** — it will not be
absorbed by optimization.

**Scanline coverage on the east bank.** `o3` (29,14) and `o5` (28,3) are 11
metatile rows apart, so both can be in one 15-row viewport, and both are in
one 16-column viewport. With the player that is **three 16×16 metasprites**,
inside the four-metasprite scanline limit. No other NPC can join them —
`o2` at column 13 is 15 columns away. The compiler's conservative check agrees.

---

## 9. Proposed verification

§11's list, mapped to what each would actually assert. **No test class is
named here**, because naming one that does not exist yet would break the
documentation tripwire.

| § 11 item | proposed assertion | negative control |
|---|---|---|
| corrected NPC accessibility | every authored NPC has a reachable cardinal neighbour, derived from the map, not a literal list | revert the eight bridge metatiles → `o3`/`o5` fail |
| essential environment connectivity | one component per map, from every entry | same control |
| safe NPC movement envelopes | terrain-derived envelopes unchanged by the bridge | widen a segment → protected-tile failure |
| integrated traversal | the fifteen steps walked under emulation, tapping each one | `break_river_barrier.py` |
| interaction after movement and transitions | dispatch resolves on arrival in the east half and after each door | existing `break_act_*` controls |
| diagnostic scene visibility | publication happens inside `frame_begin` inside `load_scene`, with the destination already composed; and at frame granularity the shadow coincides with a flat screen at most once | — (the runtime is unchanged, so there is nothing to break; the control is the measurement itself failing) |
| preserved presentation | the approved fade ramp literal and the forced-blank OAM flush stand | existing controls |
| dispatch + row streaming | complete-frame accounting on the `o3` approach, against 4,500 | — |

**Host-level reachability tests are the cheap ones and should carry the
weight.** The whole §2 and §3 analysis above is pure map arithmetic and runs
in milliseconds; it needs no emulator and it would have caught the split river
at any point in the last four milestones.

---

## 10. What I am NOT proposing

* **No NPC is moved, added, removed or reclassified.** §4 retains six
  overworld NPCs; §5's examples are all already present.
* **No new behaviour classification, no automatic facing, no idle animation.**
* **No change to the transition service, the fade, the loader, streaming,
  movement, the camera or the seam.**
* **No bounded activation, no coordinate hoist, no general optimization.**
* **No animated terrain** — M1-E.
* **`palette_demo` and `expanse` stay outside the world graph.** They are
  engineering fixtures and connecting them would make two test patterns part
  of a demonstration adventure.

---

## 11. Open questions for the architect — ANSWERED

All three were decided in the integration approval at `67b01d7`.

| question | decision |
|---|---|
| Is the eight-metatile bridge approved? | **Yes** — §1, with every NPC position, identity, classification, reference and the palette constraint preserved, reusing the path-over-water convention and adding no bridge-specific artwork, terrain behaviour or runtime functionality. |
| Is the `wait_frame` the accepted correction, or a `scene_visible` byte? | **Neither.** §2: "Do not add `wait_frame` yet. Do not allocate a `scene_visible` byte." Measure relative to `frame_begin`'s completion, and if the scene becomes correctly visible after it, classify as an observation defect and correct the verification method. **It does, and that is what was done.** |
| Should the wrong explanations be corrected in place? | **Yes** — §3, with the measured cause recorded and distinguished from the former hypothesis. There turned out to be **four**, not three. |

**One answer invalidated a finding of mine**, and §4's own measurements then
showed the architect's reading of `frame_begin` was right. That correction is
recorded above rather than quietly folded away.
