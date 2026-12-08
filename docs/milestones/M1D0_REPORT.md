# M1-D.0 — entity resource and performance qualification

**Status: QUALIFICATION COMPLETE, AWAITING ARCHITECTURE REVIEW.**
Assignment 008 §15 gates M1-D.1 on the architect's review of entity capacity,
memory budget, processing headroom, sprite-management policy and compatibility
with future gameplay systems. **No production NPC implementation is
authorised, and none has been written.**

**Branch:** `m1d-entity-qualification`, from `m1c-complete` (`9161f6c`).
**Authority:** Assignment 008 §6–§14.
**Architecture:** `docs/architecture/ENTITY_SYSTEM.md`.
**Memory:** `PRODUCTION_MEMORY_MAP.md` §2g.

---

## 1. The headline, first

**The engine has room for two 16×16 NPCs rendered every frame, and no more.**
Four miss frame deadlines. Twelve overrun the frame outright.

That is not a limit of the entity table. It is a consequence of a number M1-C
already recorded in its own terms and Assignment 008 §6 identified as the
reason for this exercise:

| | cycles | % of the 29,781-cycle NTSC frame |
|---|--:|--:|
| Worst main-thread frame, **player only, no entities** | **25,102** | **84.3%** |
| of which `stream_update` on a row crossing | 22,269 | 74.8% |
| What is left for everything else, ever | **4,679** | **15.7%** |

A visible entity costs **1,236 cycles** a frame. Four of them is **4,944** —
more than the 4,679 that exists — before any reservation for music or dialogue,
and before anything else M1-D through M1-F needs. The arithmetic and the
measurement agree: three would fit and four does not.

**So the recommendation in §8 is not "two NPCs". It is that the entity capacity
question cannot be answered acceptably without first reducing the worst
streaming frame, and §9 sets out the three levers, measured.**

---

## 2. Method

Assignment 008 §6 forbids equating spare-loop percentages with frame
utilisation, and §12 requires measured, calculated, estimated and unqualified
claims to be distinguished. So:

* **Every cycle figure is a CPU cycle count**, taken by the verification
  emulator between a routine's entry and its return, reported against the
  29,781-cycle frame. M1-C's "87% of idle slack" is a different quantity —
  a fraction of what was left over, not of the frame. (The two agree where they
  can: 0.87 × 1,835 idle iterations × 14 cycles ≈ 22,350, against the 22,269
  measured here for the same routine.)
* **A sample contaminated by an NMI is discarded, not averaged in.** The
  handler's cycles would otherwise be charged to whichever routine it
  interrupted. The tool counts the discards.
* **Every figure is a worst case, not a mean.** A frame budget is a statement
  about the worst frame.
* **Two independent mechanisms.** `tools/measure_entities.py` and
  `tools/benchmark_entities.py` use the Python verification emulator;
  `tools/container/harness/qualify_world_entities.lua` reads real OAM in
  authentic Mesen 2.1.1 with its sprite limitations intact. They agree on every
  population — see §6.
* **The benchmark drives itself through the controller.** The population is
  selected by pressing SELECT, as a player would. No test writes RAM to set up
  its subject, so these results are not instrumented.

### 2a. One measurement error found and corrected

The first version of `benchmark_entities.py` never reset `missed_count`
between conditions, so every row inherited the previous one's failures and the
table read as though the damage grew smoothly with population. It did not: the
counter had simply never been cleared. The fix is a START press — the same
reset a player has — at the start of each condition. **Every figure below is
from the corrected run.**

### 2b. One real defect in my own code, found by reading it

**The pose toggle produced a pose that is not a pose.** `anim_advance`
exclusive-ors the pose with `POSE_STEP_A ^ POSE_STEP_B`, which is 3. From
`POSE_STAND`, which is 0, that yields **3** — and the frame index is
`dir * SPR_POSE_COUNT + pose`, so pose 3 reads the *next* direction's stand
frame, and for `DIR_RIGHT` it reads **one byte past the end of the twelve-entry
frame table**.

The player never meets it: `advance_animation` only toggles while
`player_step` is non-zero, and a step always begins from a step pose. An entity
meets it every time a standing-and-animating one first animates — which is two
of the six NPCs in the distributed layout and all twelve in the crowded one.

**The guard I first wrote for it did nothing.** It masked with
`POSE_STEP_A | POSE_STEP_B`, which is also 3, so `3 & 3 = 3` and the invalid
pose passed straight through. Corrected to a comparison against 3.

Found by reading the code, not by a test, because none of the position oracles
look at tile indices. `EmulatedEntityAnimation` now does, and it was verified
the way `CLAUDE.md` §5 requires: the defect was deliberately restored, the ROM
rebuilt, and the test observed to fail —

```
AssertionError: 3 not found in {0, 1, 2} : state 2, slot 2 holds pose 3;
the frame index would be dir * 3 + 3, which is not that direction's frame
```

— then the fix restored and the test observed to pass.

### 2c. One wrong test of mine, found only by the FULL suite

`test_oam_never_overflows_and_a_refusal_is_counted` compared the number of
live sprites against `ent_drawn`, sampled at a frame boundary. **It passed when
the class was run on its own and failed in the full suite** with "40 live
sprites for 3 rendered metasprites".

`ent_draw_all` zeroes `ent_drawn` and counts up as it walks the table, so a
sample taken mid-pass reads a partial count against a complete OAM buffer.
Whether the sample lands mid-pass depends on where `run_frames` leaves the main
thread, which depends on what ran before — hence passing alone and failing in
company.

**The fix is the one already written down**: sample immediately after the OAM
DMA, where the buffer and the RAM that composed it provably describe the same
frame. `sync_to_dma` is now a module-level helper and every count-against-OAM
comparison uses it.

**Three of my tests have now made this mistake** — twice in
`EmulatedEntityRendering` during development and once here. It is the same
error 007-F made with `cam_x`, and it is worth stating as a rule: *a test that
reads engine RAM and PPU state together must choose a point where the engine
cannot be between them.*

### 2d. One wrong assertion of mine, found by the independent emulator

The Mesen script asserted that the number of live sprites
is always a multiple of four. It is not: a metasprite straddling a screen edge
correctly places only the quadrants inside the picture. That check failed at
eight NPCs with thirty live sprites, which was the check being wrong rather
than the ROM. Replaced by a bound, with the exact-count oracle left where it
belongs — in the Python suite, which can pair OAM with the state that composed
it.

---

## 3. The resource baseline — §6

### 3a. Memory

| | Bytes | Of | Free |
|---|--:|--:|--:|
| Zero page | 152 | 256 | 104 |
| OAM shadow | 256 | 256 | 0 — the DMA source page |
| PPU update queue | 256 | 256 | 0 |
| Working memory | 569 | 1,024 | 455 |
| Stack page | 256 | 256 | see 3b |
| **Committed** | **1,489** | **2,048** | **559** |

The entity table is 141 of those bytes — 132 of per-entity arrays at
`ENT_MAX = 12` plus 9 of scalars. `PRODUCTION_MEMORY_MAP.md` §2g gives the
scaling: even at 24 slots, 427 bytes remain unallocated. **RAM is not the
binding constraint. Do not read the low capacity recommendation as a memory
problem.**

### 3b. The stack — §6 asks for usage and safety margin

| | |
|---|---|
| Deepest stack pointer observed | **$01F1** |
| Deepest use | **14 bytes** of 256 |
| Margin | **242 bytes** |

Measured across the whole program: from reset through the boot scene load (8
bytes deep, in forced blank with no NMI), and through walking at every
population with the NMI firing inside nested calls (14 bytes). The 6502 wraps
the stack silently on overflow, so this is observed rather than reasoned about.
`EmulatedEntityFrameBudget.test_the_stack_margin_is_ample_at_every_population`
pins it.

The engine's call depth is shallow by construction — `world_main` → a loop
routine → a helper → a leaf, plus 5 bytes for an NMI (3 registers and a return
address). Entities did not change it: the table is indexed, not walked
recursively.

### 3c. Where the frame goes, with no entities at all

Worst case per routine across stationary and all four directions:

| Routine | Worst cycles | % of frame |
|---|--:|--:|
| `handle_input` | 38 | 0.13% |
| `player_update` | 434 | 1.46% |
| `camera_update` | 282 | 0.95% |
| **`stream_update`** | **22,269** | **74.78%** |
| `camera_commit` | 79 | 0.27% |
| `player_draw` | 1,905 | 6.40% |
| **sum of worsts** | **25,007** | **83.97%** |

**That 25,007 is a sum of per-routine worsts, which may come from different
frames; §1 and §5 quote 25,102, the worst ACTUAL single frame.** The two agree
to within 0.3% because one routine dominates, but they are different quantities
and the frame budget is about the second. Where they differ, cite the frame.

And inside the two that matter:

| | Worst cycles | Class |
|---|--:|---|
| `stream_row` — a metatile row crossing | 21,950 | the engine's most expensive frame |
| `stream_column` — a column crossing | 15,444 | |
| `stream_attr_quadrants` | 5,902 | inside the above |
| `ms_begin` — parks all 64 OAM entries | **1,101** | **fixed per frame, whatever the population** |
| `player_screen_pos` | 243 | per entity |
| `ms_draw_16x16` (the player's path) | 495 | per entity |

---

## 4. Per-entity cost — §6 asks that fixed and marginal be separated

Measured at twelve active, nine visible, walking east:

| | Mean cycles | Worst | Calls/frame | Scales with |
|---|--:|--:|--:|---|
| `ms_begin` | 1,101 | 1,101 | 1 | **nothing — fixed** |
| `ent_screen_pos` | 221 | 276 | ACTIVE | ACTIVE |
| `ms_draw_16x16_at` | 538 | 559 | RENDERED | RENDERED |
| `behaviour` (incl. terrain lookup) | 95 | 269 | ACTIVE | ACTIVE |
| `anim_advance` | 108 | 134 | ACTIVE | ACTIVE |
| `player_terrain_at` | 69 | 69 | on a step decision | — |

### 4a. The marginal cost, derived from the population series

**Not by dividing a total by a count.** A total includes the fixed part and
mixes visible with invisible entities, so dividing it gives a figure that is
wrong in both directions. The marginal cost is the *slope* of the series, and
the series is almost perfectly linear:

| Population | `ent_draw_all` | step | `ent_update_all` | step |
|---|--:|--:|--:|--:|
| +2 (2 visible) | 1,919 | — | 504 | — |
| +4 (4 visible) | 3,815 | **+1,896** | 1,046 | +542 |
| +6 (6 visible) | 5,711 | **+1,896** | 1,730 | +684 |
| +8 (8 visible) | 7,607 | **+1,896** | 2,232 | +502 |
| +12 (9 visible, 3 not) | 9,104 | +1,497 | 3,284 | +1,052 |

Three consecutive steps of exactly 1,896 for two more visible entities is
**948 cycles per visible entity**, and the intercept confirms it: 1,919 − 2 ×
948 = **23 cycles** of fixed cost inside `ent_draw_all` itself. The last row
adds one visible and three invisible entities: 1,497 − 948 = 549 over three,
so an **active but invisible entity costs 183 cycles** in the draw pass — the
visibility test and the loop, and nothing else.

| | Cycles | Derivation |
|---|--:|---|
| **Fixed per frame** | **1,101** | `ms_begin`, measured directly |
| | 23 | `ent_draw_all`'s own loop, from the intercept |
| **Per ACTIVE entity, update** | **288** | the slope, 2 → 8 entities |
| **Per VISIBLE entity, draw** | **948** | the slope, three consecutive equal steps |
| **Per visible entity, total** | **1,236** | the sum |
| **Per ACTIVE but invisible entity** | **471** | 288 update + 183 draw-pass |

**An earlier draft of this section divided the totals** and reported 274, 790
and 1,064. Those figures are wrong — low by 13% on the quantity the capacity
recommendation rests on — and the wrongness was in the method, not the data.
They are recorded here because the project's rule is that a corrected number
says what it replaced.

**The visibility test earns its place.** An off-screen entity costs 471 cycles
where a visible one costs 1,236 — the cheap test first, as `ent_draw_all`'s
header sets out. It is not free, because an active entity's behaviour runs
whether or not it can be seen, which is the deliberate choice §1 of
`ENTITY_SYSTEM.md` records.

---

## 5. The comparative table — §13

Worst case per population, across stationary, all four directions, a reversing
route and a mixed four-direction route. Cycle figures are the worst single
frame's total across the eight routines of the steady loop.

| Population | Active | Visible | Rendered | RAM | OAM | Peak spr/line | Worst frame | Headroom | Worst column frame | Worst row frame | Vblank | Queue peak | Missed | Refused |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| player only | 0 | 0 | 0 | 1,348 | 4 | 2 | **25,102** | 4,679 | 18,471 | 25,102 | 1,454 | 49 | **0** | 0 |
| +2 NPCs | 2 | 2 | 2 | 1,489 | 12 | 4 | **27,468** | **2,313** | 20,861 | 27,468 | 1,454 | 49 | **0** | 0 |
| +4 NPCs | 4 | 4 | 4 | 1,489 | 20 | 4 | **28,404** | 1,377 | 23,255 | 28,404 | 1,454 | 49 | **10** | 0 |
| +6 NPCs | 6 | 6 | 6 | 1,489 | 28 | 4 | 25,665 † | — | 25,665 | † | 1,454 | 49 | **19** | 0 |
| +8 NPCs | 8 | 8 | 8 | 1,489 | 36 | 4 | 28,063 † | — | 28,063 | † | 1,455 | 49 | **19** | 0 |
| +12 NPCs | 12 | 9 | 9 | 1,489 | 40 | 4 | **33,411** | **−3,630** | 28,220 | † | 1,455 | 49 | **19** | 0 |
| +8 crowded | 8 | 8 | 8 | 1,489 | 32 | **16** | 28,329 | 1,452 | 27,261 | 28,329 | 1,455 | 49 | **18** | 0 |
| +12 crowded | 12 | 8 | 8 | 1,489 | 32 | **16** | 28,387 | 1,394 | 28,387 | † | 1,455 | 49 | **19** | 0 |

**† Once a deadline is missed the frame accounting desynchronises** — the main
loop and the NMI are no longer in step, so a "worst frame" measured after the
first miss understates the cost. Those cells are marked rather than quoted. The
figure that matters in those rows is the missed-deadline count, which is
unambiguous.

Reading it:

* **Zero missed deadlines at 0 and 2 entities, in all seven conditions.**
* **Four entities miss deadlines**, and only on the vertical conditions and the
  mixed route — the ones that cross a metatile *row*. They are clean walking
  east and west and clean standing still, which is exactly the trap §10 warns
  against: a population qualified on a stationary camera would have passed.
* **Twelve entities on the mixed route reach 33,411 cycles — 3,630 past the
  end of the frame.**
* **The VRAM queue peak is 49 of 84 at every population, and `str_overflow` is
  0 everywhere.** Entity work writes OAM and never the queue, so M1-C's
  84-byte budget is untouched. `EmulatedEntityFrameBudget.test_the_vram_budget_is_untouched_by_entity_work`
  pins that.
* **The vertical-blank cost is unchanged** at 1,454–1,455 cycles (64.0%). Entity
  work is all main-thread; OAM DMA is one page whether four sprites are live or
  forty.
* **No metasprite was ever refused for want of OAM.** Twelve 16×16 entities plus
  the player is 52 of 64 entries. OAM is not the constraint either.

---

## 6. The two mechanisms agree — authentic Mesen, §12 and §13

`make mesen-qualify --only world-entities`: **100 checks, 0 failed**, authentic
mode, 16 screenshots. Mesen's sprite limitations were not disabled and no
enhanced sprite capability was used, as §9 requires.

| Population | Mesen: missed deadlines walking | Python: missed deadlines walking |
|---|--:|--:|
| 2 NPCs | **0** | **0** |
| 4 NPCs | 5 | 10 |
| 6 NPCs | 8 | 19 |
| 8 NPCs | 8 | 19 |
| 12 NPCs | 15 | 19 |
| 8 crowded | 8 | 18 |
| 12 crowded | 12 | 19 |

The counts differ because the routes differ in length; **the boundary does
not.** Both mechanisms put it in the same place: clean at two, failing at four.

The qualified workload, driven on the independent emulator — two NPCs, 540
frames of walking in every direction:

| | |
|---|---|
| Missed frame deadlines | **0** |
| Metasprites refused | **0** |
| VRAM updates refused | **0** |
| Engine errors counted | **0** |
| VRAM queue peak | 49 of 84 |
| Horizontal mirroring still selected | yes |
| The approved 8-pixel background mask still in force | yes |
| Sprites still shown in the leftmost 8 pixels | yes |

---

## 7. Native sprite limits — §9

The PPU has eight sprite output units, so at most eight sprites are drawn on any
scanline. A 16×16 metasprite is **two** sprites on each of the sixteen
scanlines it covers.

Measured from real OAM, walking:

| Layout | OAM entries | Peak sprites on one scanline | Scanlines over the limit | Sprite-slots dropped |
|---|--:|--:|--:|--:|
| 2–12 distributed | 12–40 of 64 | **4** | 0 | 0 |
| 8 concentrated | 32 of 64 | **14** | 16 | 96 |
| 12 concentrated | 32 of 64 | **16** | 16 | 126 |

### 7a. Acceptable native flicker versus a rendering defect — §13

These are different things and the distinction is not a matter of degree:

| | Native sprite flicker | A rendering defect |
|---|---|---|
| Cause | more than eight sprites on a scanline; the PPU draws the eight of highest priority | the engine computed or wrote the wrong thing |
| Who decides what disappears | the hardware, by OAM slot order | nobody — it is a mistake |
| Reproducible | yes, deterministically, from the OAM contents | yes, but the contents are already wrong |
| Correct response | arrange priority so the important sprite survives | fix the code |
| Present here | **yes, in the concentrated layouts, on purpose** | **none observed** |

Concretely: on the crowded layouts the PPU drops 96–126 sprite-slots per frame
and the lower-priority NPCs' halves wink in and out. That is the hardware doing
exactly what it specifies. It is **not** a defect, and the tests say so
positively —
`EmulatedEntityNativeSpriteLimits.test_the_crowded_population_exceeds_the_limit_on_purpose`
requires the peak to exceed eight, so a change that quietly stopped crowding
would fail rather than look like an improvement.

The defects that *would* be real, and the checks for each:

| Would-be defect | Check |
|---|---|
| a metasprite drawn at the wrong place | `test_every_rendered_entity_is_where_the_camera_says_it_should_be` |
| a sprite drawn from the wrong animation frame, or past the end of the frame table | `EmulatedEntityAnimation`, and §2b is the defect it caught |
| a quadrant that should have been clipped appearing at the opposite edge | `test_an_entity_crossing_an_edge_places_only_its_visible_quadrants` |
| a sprite outside the visible picture | `test_no_sprite_ever_lands_outside_the_visible_picture` |
| half a metasprite placed | the bound in `test_oam_never_overflows_and_a_refusal_is_counted` |
| an entity silently missing | `ent_refused`, asserted zero |
| an oracle that cannot see any of the above | `EmulatedEntityOracleNegativeControls`, four controls |

### 7b. Crowded environments without obscuring the player — §9's recommendation

**Composition order already solves the part that matters, and it needs no
rotation.** `player_draw` runs before `ent_draw_all`, so the player holds OAM
slots 0–3 and is the last thing the PPU drops. `test_the_player_always_holds_the_four_highest_priority_slots`
asserts it across all four directions in the crowded layout.

For the NPCs themselves, three policies were considered:

| Policy | Effect | Cost | Recommendation |
|---|---|---|---|
| **Table order** (implemented) | the same NPCs always win; the losers are permanently invisible rather than flickering | 0 | **not** for production crowds |
| **Round-robin start offset** — begin composition at slot `frame mod n` | every NPC is drawn some frames; the crowd flickers evenly instead of some vanishing | ~10 cycles | **recommended** for M1-D.2 |
| **Sort by screen Y** | fewer sprites per line in some arrangements | 100s of cycles for a 12-element sort, every frame | **no** — the budget cannot afford it |

Round-robin is the recommendation: it is bounded, deterministic (a function of
the frame counter, not of anything stateful), costs almost nothing, and turns
"three NPCs are invisible" into "twelve NPCs flicker", which is what players of
the era saw and read as normal. **It is not implemented here** — §9 asks for
evaluation, and implementing a rendering policy before the architecture review
would be the speculative work §15 gates.

---

## 8. Recommended production entity contract — §14

### 8a. What the measurements support, plainly

| | Value | Basis |
|---|--:|---|
| **Maximum ACTIVE entities (table capacity)** | **8** | RAM, not CPU: 88 bytes, 603 free. Behaviour for 8 costs 2,232 cycles, which fits a non-streaming frame comfortably |
| **Maximum RENDERED entities per frame, as the engine stands today** | **2** | measured: zero missed deadlines at 2, deadlines missed at 4 |
| **Maximum RENDERED entities per frame, with levers 0–2 (no scheduling change)** | **9** | **calculated** from measured components — §8c |
| **Maximum RENDERED entities per frame, with lever 3 as well** | **~18** | **calculated**; lever 3 carries real risk — §8c |
| Entity record format | 11 bytes RAM + 6 bytes ROM | `ENTITY_SYSTEM.md` §2 |
| Activation | at scene load, from the map's ROM definitions | §8b |
| Update scheduling | every ACTIVE entity, every frame | §8b |
| Rendering order | player first, then round-robin among entities | §7b |
| Collision ownership | the terrain grid, via `player_terrain_at`; entity-entity collision is M1-D.3 | §8b |
| Future interaction | `ENT_DEF_INTERACT`, one ROM byte, reserved and unused | — |

**Two rendered entities is not a usable NPC system.** A village with two
inhabitants is not what M1-D describes. So the recommendation is explicitly
**conditional**: adopt the table and the 8-slot capacity, and treat the
rendered-per-frame figure as blocked on §9 rather than as the answer.

§14 says not to present provisional benchmark configurations as approved
production limits, and `ENT_MAX = 12` is a benchmark capacity. The production
recommendation is 8, chosen because it is comfortable in RAM, covers a village
room or a small patrol, and is **not** the highest number that barely passes —
nothing above 2 passes today at all.

### 8b. The rules the contract needs

* **Activation at scene load, deactivation at scene change.** `ent_init` empties
  the table and `ent_set_state` repopulates it from the map's definitions. An
  entity's position is a position on *this* map; a slot that survived a map
  change would place a village NPC in the middle of the overworld and the
  terrain lookup would read another map's rows.
  `test_a_map_change_empties_the_table_rather_than_relocating_npcs` pins it.
* **Update every ACTIVE entity every frame.** Staggering behaviour is possible
  and would save cycles, but an entity that stopped moving off screen arrives
  in the wrong place when the player turns round. If cycles force a stagger
  later, stagger the *decision* work and keep `step_advance` per-frame — a step
  in progress must advance every frame or motion visibly stutters.
* **Visibility is recomputed, never stored.** §2c of `ENTITY_SYSTEM.md`.
* **Refuse a metasprite whole, and count the refusal.** Half a character is
  harder to diagnose than none, and a silent omission is what a benchmark must
  never do.
* **Entity-entity collision is M1-D.3 and is not designed here.** `ENT_F_SOLID`
  exists and is set, and nothing reads it. Said plainly so that nobody mistakes
  a reserved flag for an implemented rule.

### 8c. The three levers, measured — §9's necessary tradeoffs

Each figure below is **calculated from measured components**, and none is
implemented or qualified. They are here because a recommendation of "2" without
them would be a dead end rather than a plan.

> **SUPERSEDED TWICE OVER — read `M1D0A_REPORT.md` §3 instead.**
>
> 1. **The arithmetic was wrong.** 288 + 948 = **1,236**, not 1,222. Every
>    capacity derived by dividing a headroom figure by 1,222 is about 1% high.
> 2. **The headroom figure itself was wrong, and by much more.** It came from
>    summing selected main-thread routines and subtracting from the nominal
>    frame, which excluded the NMI handler, interrupt entry and return, OAM
>    DMA, queue consumption, input polling, the audio tick and the main loop's
>    own control flow. Complete-frame accounting measures the baseline's worst
>    headroom as **2,921 cycles, not 4,679** — the NMI side alone is
>    1,275-1,909 cycles every frame.
>
> The tables below are kept because they are what was submitted and because
> the correction is the point. **Do not cite a capacity from them.**

Starting point: 4,679 cycles of headroom, 1,222 per visible entity, so
**three** entities fit arithmetically today (and two are measured clean).

> **THIS SECTION WAS WRITTEN BEFORE THE ROW CROSSING WAS DECOMPOSED, AND THE
> DECOMPOSITION CHANGED THE ANSWER.** It then listed three levers and named the
> frame-splitting one as the only one that mattered. Profiling `stream_row`
> exclusively — `M1D0_STREAMING_ANALYSIS.md` §1 — found a **fourth** lever
> worth a third of the frame-splitting benefit with **no scheduling risk at
> all**, and with it **nine rendered entities are reachable without
> redistributing any work across frames.** The authoritative lever table is
> `M1D0_STREAMING_ANALYSIS.md` §3; what follows is kept because it is what was
> submitted and because the revision is the point.

| Lever | What it changes | Saving | Capacity after | Risk |
|---|---|--:|--:|---|
| **0. Hoist the loop-invariant camera lookups** out of `stream_row`'s 32-iteration staging loop — 64 redundant calls become 2 | the worst frame itself | **~4,575 cycles/frame** | 3 → **7** | **none.** The two values do not depend on the loop variable |
| **1. Selective OAM parking** — `ms_begin` parks all 64 entries; park only the delta against last frame's count | fixed cost per frame | **~850 cycles/frame** | 7 → **8** | low; it touches a path M1-C qualified, so it needs its own regression |
| **2. Store entity world-pixel position** instead of metatile + offset | removes two 16-bit shift loops per entity from `ent_screen_pos` | **~120 cycles/entity** | 8 → **9** | low; 2 bytes/entity more RAM |
| **3. Distribute row preparation across frames** | moves ~10,900 cycles off the crossing frame | **~10,900 cycles** | 9 → **~18** | **substantial** — five invalidation conditions, and M1-C's four scheduling defects were all of this shape. `M1D0_STREAMING_ANALYSIS.md` §4 |

**Lever 0 is the one to take first.** It is 42% as valuable as lever 3, carries
no scheduling risk, adds no state, changes nothing about what reaches VRAM or
when, and its correctness argument is one sentence: `cam_tile_col` and
`cam_tile_row` do not depend on the loop variable, so computing them 64 times
per crossing instead of twice is 4,723 measured cycles spent on nothing. The
column path already spends only 304 cycles on the same kind of arithmetic,
which is what made the row path's figure stand out.

**Lever 3 remains the largest and is the only one with real risk.** A row
crossing has eight frames of slack before the next one at 1 px/frame, so
spreading the preparation is arithmetically available; whether it preserves the
tile and attribute correctness M1-C qualified is **not known and not claimed**,
and `M1D0_STREAMING_ANALYSIS.md` §4 sets out five invalidation conditions and
the four M1-C defects that were all of exactly this shape.

**Neither is implemented.** The architecture response forbids modifying the
accepted streaming implementation during this qualification.

---

## 9. Future-system headroom — §11

§11 requires a realistic allowance for systems that do not exist, and is
explicit that these are **architectural reservations, not qualification claims
for unimplemented systems.** Nothing below has been written or measured; the
figures are estimates from the platform's conventions, labelled as such.

| System | Reserved cycles/frame | Reserved RAM | Basis |
|---|--:|--:|---|
| Music and sound playback | **2,500** | 48 | a conventional NES driver with pattern streaming; the single largest future cost |
| Environmental animation | 600 | 16 | a handful of cycling tiles through the existing queue |
| Dialogue state | 300 | 64 | a window, a text cursor and a string pointer; the text itself is in ROM |
| Interaction dispatch | 200 | 8 | a facing test against the entity table and a jump |
| Event processing | 400 | 32 | flags and a small pending queue |
| Gameplay bookkeeping | 500 | 96 | party, inventory and progression state, touched rarely |
| **Total reserved** | **4,500** | **264** | |

Set against what exists: **4,500 cycles is 96% of the 4,679 the worst frame
leaves today.** That is the finding, stated as bluntly as it deserves — the
reservations alone consume the entire current headroom, before the first NPC.

RAM is the opposite story: 264 bytes reserved against 559 free leaves 295 spare
even with the 8-slot entity table in place.

**Why the reservations are not simply reduced to make the numbers work.** They
could be, and the capacity would rise, and the first real music driver would
break every figure in this report. §11 asks for a realistic allowance; a
convenient one would be worse than none.

---

## 10. What was built, and what was deliberately not

### Built

| File | What |
|---|---|
| `src/world/entity.s` | the table, synthetic behaviour, camera-relative draw, the benchmark layouts in ROM |
| `src/world/metasprite.s` | `ms_draw_16x16_at`, signed 16-bit placement; `ms_draw_16x16` is now a wrapper |
| `src/world/ram_world.s` | eleven arrays, five scalars, four bytes of signed position |
| `src/world/demo.s` | the loop order, SELECT cycling the population, the band moved to B+SELECT |
| `tools/measure_entities.py` | the resource baseline: per-routine cycles, stack, OAM |
| `tools/benchmark_entities.py` | the §13 comparative table |
| `tools/container/harness/qualify_world_entities.lua` | authentic Mesen qualification, 100 checks |
| `tools/profile_stream_row.py` | exclusive-time profiler; the row-crossing decomposition in `M1D0_STREAMING_ANALYSIS.md` §1 |
| `tests/test_emulated_world.py` | `EmulatedEntityTable`, `EmulatedEntityRendering`, `EmulatedEntityAnimation`, `EmulatedEntityNativeSpriteLimits`, `EmulatedEntityFrameBudget`, `EmulatedEntityOracleNegativeControls` |
| `tests/test_host_world.py` | four additions to `HostWorldMemoryAllocation` |

### Not built, on purpose

Map transitions, interiors, arrival coordinates, production NPC definitions in
the map format, NPC artwork, entity-entity collision, interaction dispatch,
dialogue, pathfinding, a general-purpose entity-component framework, and the
three levers of §8c. Assignment 008 §4 reserves the first group to M1-D.1–D.5
and §15 gates all of it.

---

## 11. Regression results — §13

| | |
|---|---|
| Host tests | **104 of 104 in `test_host_world.py`**, including the four new entity-RAM checks |
| Emulated entity tests | **25 new tests, 0 failures** — six classes |
| Authentic Mesen, `world-entities` | **100 checks, 0 failed**, 16 screenshots |
| Full suite | **444 tests, 0 failures, 0 errors, 0 skipped** — §11a |

### 11a. The complete suite — the exact result

`make test`, run to completion on the final ROM, 2026-12-07:

```
Ran 444 tests in 1580.247s

OK
```

| | |
|---|--:|
| Tests run | **444** |
| Failures | **0** |
| Errors | **0** |
| **Skipped** | **0** |
| Expected failures / unexpected successes | **0** |
| Wall clock | 26 min 20 s |
| Exit status | **0** |

**444 = 415 + 29.** The M1-C baseline was 415; M1-D.0 adds 25 emulated entity
tests across six classes and 4 host tests in `HostWorldMemoryAllocation`. The
count was independently confirmed by collecting the suite without running it
(444, no load errors) — the check that exists because a test class was once
silently deleted and the suite reported a clean count without it.

**No M1-C test was modified.** Two of my own new tests were corrected during
the work: one assertion that was wrong when written (§2d) and one that sampled
a counter at the wrong point (§2c).

`EmulatedPlayerMetaspriteClipping` is the class that proves `ms_draw_16x16`
still behaves as M1-B and M1-C qualified it after being turned into a wrapper
over `ms_draw_16x16_at`. That it passes unchanged is the evidence that the
refactor preserved the qualified path.

The 36,230-frame stability run, inside that suite, on the entity build:

| | |
|---|--:|
| Frames run | 36,230 (36,230 exhaustive, 30 sampled) |
| **Missed frame deadlines** | **0** |
| **VRAM updates refused** | **0** |
| Queue high-water mark | **69** of 84 |
| Direction changes | 451 |
| Tile columns / rows streamed | 1,693 / 1,526 |
| Attribute bytes queued / skipped | 14,985 / 20,038 |
| Camera, final vs limits | (408, 704) against (768, 720) |
| Palette and tile oracles | clean at all 30 samples |

**Identical to M1-C's figures.** The stability run walks with the benchmark in
its control state — no entities active — so it measures the streaming engine,
and the entity work did not perturb it.

---

## 11b. The four entity counts, kept separate — response item 6

The architect asks for **active, visible, updated and rendered** to be
distinguished. The engine keeps three counters and the fourth is currently a
derived identity, which is worth stating plainly rather than leaving implied.

| Count | Definition | Variable | Today's value |
|---|---|---|---|
| **DEFINED** | listed in the ROM definition table for the current state | none — ROM | 0, 2, 4, 6, 8 or 12 |
| **ACTIVE** | a slot is occupied and its behaviour runs | `ent_count` | as defined |
| **UPDATED** | behaviour actually ran this frame | **no counter** | **identical to ACTIVE, every frame** |
| **VISIBLE** | inside the viewport plus a 16-pixel margin | `ent_visible` | ≤ ACTIVE |
| **RENDERED** | granted OAM slots this frame | `ent_drawn` | ≤ VISIBLE |

### Why UPDATED has no counter, and when it would need one

`ent_update_all` walks every occupied slot every frame, so UPDATED = ACTIVE
identically and a counter would report a number already known. That is a
**property of the current scheduling decision, not of the architecture.** The
moment update scheduling is staggered — which §8c lever 3's analysis and
`M1D0_STREAMING_ANALYSIS.md` §4 both contemplate for the streamer, and which
would be the obvious response if entity behaviour ever needed the same
treatment — UPDATED stops equalling ACTIVE and needs its own counter, because
otherwise there is no way to tell a staggered schedule from a broken one.

**Recorded as a requirement for M1-D.2:** if entity updates are ever staggered,
add `ent_updated` and assert that over any N consecutive frames every active
entity was updated at least once. A stagger with no counter is indistinguishable
from entities silently not being simulated, which is precisely the class of
defect `ent_refused` exists to prevent on the rendering side.

### Measured, on the large map

| State | DEFINED | ACTIVE | UPDATED | VISIBLE | RENDERED |
|---|--:|--:|--:|--:|--:|
| +2 | 2 | 2 | 2 | 2 | 2 |
| +4 | 4 | 4 | 4 | 4 | 4 |
| +6 | 6 | 6 | 6 | 6 | 6 |
| +8 | 8 | 8 | 8 | 8 | 8 |
| **+12 distributed** | 12 | 12 | 12 | **9** | **9** |
| +8 crowded | 8 | 8 | 8 | 8 | 8 |
| **+12 crowded** | 12 | 12 | 12 | **8** | **8** |

RENDERED equals VISIBLE at every population because twelve entities plus the
player is 52 of 64 OAM entries — OAM never ran out, so nothing was refused.
**The two counts are not the same quantity and will diverge above fifteen
rendered metasprites**; `ent_refused` is the counter that will say so.

Cost attaches to the counts differently, which is why they are kept apart:

| Count it scales with | Cost per entity |
|---|--:|
| ACTIVE (= UPDATED) | **288 cycles** — behaviour and animation |
| ACTIVE but not VISIBLE | + **183 cycles** — the visibility test and the loop |
| VISIBLE (= RENDERED today) | + **948 cycles** — position and placement |

---

## 11c. Reconciling the marginal cost with the populations — response item 7

The architect asks that the per-entity marginal cost be reconciled with the
population measurements, including the twelve-NPC overrun. The model is

```
worst frame  =  base(condition)
             +  288 × ACTIVE
             +  23                      (ent_draw_all's own loop)
             +  948 × VISIBLE
             +  183 × (ACTIVE − VISIBLE)
```

where `base` is the state-0 worst frame for that condition less the 33 cycles
the two empty entity routines cost. Measured bases: south **25,069**, east
**18,438**, mixed route **24,838**.

| Case | Predicted | Measured worst frame | Δ | Model says over frame? | Deadlines missed? |
|---|--:|--:|--:|---|---|
| +2, south | **27,564** | **27,468** | −96 (0.3%) | no | **no** ✓ |
| +6, east | 25,877 | 25,665 | −212 (0.8%) | no | **no** ✓ |
| +8, east | 28,349 | 28,063 | −286 (1.0%) | no | **no** ✓ |
| +4, south | 30,036 | 28,404 | −1,632 | **YES** | **yes, 10** ✓ |
| +8 crowded, south | 34,980 | 28,329 | −6,651 | **YES** | **yes, 18** ✓ |
| +12 crowded, east | 30,233 | 28,387 | −1,846 | **YES** | **yes, 8** ✓ |
| **+12, mixed route** | **37,398** | **33,411** | **−3,987** | **YES** | **yes, 17** ✓ |

**The model's over-frame prediction matches the observed deadline outcome in
all seven cases.** That is the reconciliation: the marginal costs of §4a
predict, from the population alone, exactly which workloads keep the deadline
and which do not.

### Why the measured figure is always at or below the prediction

Two reasons, and both matter for reading the table:

1. **Where no deadline was missed, the agreement is within 1%** (−96, −212,
   −286). The model is accurate; the small negative bias is the worst base and
   the worst entity load not always falling on the same frame.
2. **Where deadlines were missed, the measured figure understates badly**
   (−1,632 to −6,651). Once a deadline is missed the main loop and the NMI are
   no longer in step, so the frame boundaries the profiler counts between stop
   corresponding to real frames. **The measured "worst frame" in those rows is
   not trustworthy and the prediction is the better figure.** This is the same
   caveat as §5's † and it is why that column is marked.

### The twelve-NPC overrun, specifically

| | Cycles | % of a 29,781-cycle frame |
|---|--:|--:|
| Measured worst frame | 33,411 | **112%** |
| **Model prediction** (the worst base and nine visible coinciding) | **37,398** | **126%** |
| Headroom | **−7,617** | — |

So twelve NPCs on a row-crossing frame need about **a quarter more time than a
frame contains**. The measured 33,411 is the floor on how bad it is, not the
figure: the desynchronisation of 2a's kind means the true coincident worst case
was not sampled. **Cite 37,398 as the cost and 33,411 as what was observed**,
and note that both are past the end of the frame, so the conclusion does not
depend on which is used.

---

## 11d. Exact memory layout of the proposed eight-slot table — response item 8

The architect has provisionally approved the fixed eight-slot table as a
direction. Below is its exact layout. **The addresses in the right-hand column
are measured from the linker map of the twelve-slot benchmark build; the
eight-slot column is computed** by the same allocation order with `ENT_MAX = 8`,
and would be confirmed by a build.

### Zero page — 9 bytes, scalars only

| Address | Symbol | Bytes | Purpose |
|---|---|--:|---|
| `$0055` | `ms_px` | 1 | metasprite screen X, low — signed 16-bit |
| `$0056` | `ms_px_hi` | 1 | high byte: 0 on screen, `$FF` just off the left |
| `$0057` | `ms_py` | 1 | metasprite true screen Y, low |
| `$0058` | `ms_py_hi` | 1 | high byte |
| `$0059` | `ent_count` | 1 | **ACTIVE** population |
| `$005A` | `ent_visible` | 1 | **VISIBLE**, recomputed every frame |
| `$005B` | `ent_drawn` | 1 | **RENDERED**, recomputed every frame |
| `$005C` | `ent_refused` | 1 | saturating count of metasprites refused for want of OAM |
| `$005D` | `ent_state` | 1 | benchmark population selector — **benchmark only; drop in production** |

**Unchanged by capacity.** These nine bytes are the same at 8 slots as at 12,
and `ent_state` is the only one that is benchmark scaffolding.

### Working memory — 11 arrays, `ENT_MAX` bytes each

Allocated immediately after `attr_stage_part`, which ends at `$05B0`.

| Array | Bytes | At `ENT_MAX = 8` | At `ENT_MAX = 12` (measured) | Content |
|---|--:|---|---|---|
| `ent_def` | `ENT_MAX` | `$05B0-$05B7` | `$05B0-$05BB` | ROM definition index; `$FF` = free slot. **This is the slot's occupancy** |
| `ent_mt_x` | `ENT_MAX` | `$05B8-$05BF` | `$05BC-$05C7` | metatile X, 0..255 |
| `ent_mt_y` | `ENT_MAX` | `$05C0-$05C7` | `$05C8-$05D3` | metatile Y, 0..255 |
| `ent_off_x` | `ENT_MAX` | `$05C8-$05CF` | `$05D4-$05DF` | **signed** subtile offset, −15..15 |
| `ent_off_y` | `ENT_MAX` | `$05D0-$05D7` | `$05E0-$05EB` | signed subtile offset |
| `ent_dir` | `ENT_MAX` | `$05D8-$05DF` | `$05EC-$05F7` | facing, `DIR_DOWN`..`DIR_RIGHT` |
| `ent_step` | `ENT_MAX` | `$05E0-$05E7` | `$05F8-$0603` | frames left in the step in progress; 0 = idle |
| `ent_pose` | `ENT_MAX` | `$05E8-$05EF` | `$0604-$060F` | animation pose, 0..2 — **never 3; see §2b** |
| `ent_walk` | `ENT_MAX` | `$05F0-$05F7` | `$0610-$061B` | frames until the walk cycle advances |
| `ent_flags` | `ENT_MAX` | `$05F8-$05FF` | `$061C-$0627` | `ENT_F_*`; VISIBLE and DRAWN are per-frame |
| `ent_timer` | `ENT_MAX` | `$0600-$0607` | `$0628-$0633` | behaviour timer |
| **total** | **11 × `ENT_MAX`** | **88 bytes, `$05B0-$0607`** | **132 bytes, `$05B0-$0633`** | |

### ROM — 6 bytes per DEFINED entity, in `WORLDRO`, never copied

| Offset | Field | Purpose |
|--:|---|---|
| 0 | `ENT_DEF_MT_X` | spawn metatile X |
| 1 | `ENT_DEF_MT_Y` | spawn metatile Y |
| 2 | `ENT_DEF_BEH` | behaviour type |
| 3 | `ENT_DEF_FRAMES` | frame-table index — appearance, by reference |
| 4 | `ENT_DEF_FLAGS` | persistent `ent_flags` bits, e.g. `ENT_F_SOLID` |
| 5 | `ENT_DEF_INTERACT` | interaction id, **reserved for M1-D.4 and currently unread** |

### Totals at eight slots

| | Bytes |
|---|--:|
| Zero page | 152 → **151** (dropping `ent_state` in production) |
| Working memory | 569 → **525** |
| OAM shadow + PPU queue + stack | 768 |
| **Committed** | **1,444** of 2,048 |
| **Unallocated** | **604** |

Against the future-system reservation of 264 bytes in §9, that leaves **340
bytes genuinely spare**. RAM is not a constraint on this architecture at any
capacity the frame budget could support.

### Alignment and ordering notes

* **No array crosses a page boundary at either capacity**, which matters only
  in that `lda ent_field,x` costs an extra cycle when the index crosses a page;
  at 8 or 12 entries it cannot.
* **The arrays are deliberately not interleaved into records.** `ENTITY_SYSTEM.md`
  §2b gives the reason: `lda arr,x` against a pointer dereference.
* **The order of the arrays is not significant** and nothing indexes across
  them. A future field is appended, not inserted.

---

## 11e. Capacity accounting, seven ways — revised response

The revised architecture response requires that capacity recommendations
distinguish seven things and forbids presenting raw CPU capacity as production
rendering capacity. **The seven are different numbers and they have different
binding constraints**, which is the whole reason the four populations are
counted separately.

> **SUPERSEDED TWICE OVER — read `M1D0A_REPORT.md` §3 instead.**
>
> 1. **The arithmetic was wrong.** 288 + 948 = **1,236**, not 1,222. Every
>    capacity derived by dividing a headroom figure by 1,222 is about 1% high.
> 2. **The headroom figure itself was wrong, and by much more.** It came from
>    summing selected main-thread routines and subtracting from the nominal
>    frame, which excluded the NMI handler, interrupt entry and return, OAM
>    DMA, queue consumption, input polling, the audio tick and the main loop's
>    own control flow. Complete-frame accounting measures the baseline's worst
>    headroom as **2,921 cycles, not 4,679** — the NMI side alone is
>    1,275-1,909 cycles every frame.
>
> The tables below are kept because they are what was submitted and because
> the correction is the point. **Do not cite a capacity from them.**

The cost model, from §4a and §11c:

```
entity cost = 288 × ACTIVE + 23 + 948 × VISIBLE + 183 × (ACTIVE − VISIBLE)
```

Lever 2 removes 120 cycles per **ACTIVE** entity (the shift loops are in
`ent_screen_pos`, which runs for every active entity, visible or not). Levers 0
and 1 reduce the worst frame itself and so raise the headroom the model is
measured against.

### 11e.1 The seven capacities, as the engine stands today

| # | Capacity | Value | Binding constraint |
|--:|---|--:|---|
| 1 | **Before missing a frame deadline** (raw CPU, all entities visible) | **3** calculated, **2 measured clean** | the 25,102-cycle worst row frame |
| 2 | **With the 4,500-cycle future-system reservation retained** | **0** | the same, minus the reservation |
| 3 | **ACTIVE** (occupied slots, behaviour running) | **9** raw / **0** with reservation | 471 cycles each when off screen |
| 4 | **UPDATED** | **identical to ACTIVE** | §11b — no stagger exists |
| 5 | **VISIBLE** | **3** raw / **0** with reservation | 1,222 cycles each |
| 6 | **RENDERED** | **= VISIBLE** below 15 metasprites | OAM is not binding here; CPU is |
| 7 | **Native OAM and scanline limits** | **15** metasprites in OAM; **4** on any one scanline band | 64 OAM entries ÷ 4; 8 sprites per scanline ÷ 2 |

**Capacity 2 is zero, and it is the honest production figure today.** 4,679
cycles of headroom less a 4,500-cycle reservation leaves 179 — not enough for
one entity. The engine as it stands cannot carry a single NPC *and* the systems
M1-D through M1-F are reserved for.

**Capacity 1 is a raw CPU figure and must not be quoted as a production
rendering capacity.** The response says so explicitly; it is recorded here
because it is what the measurements establish, and because the gap between
capacity 1 and capacity 2 is the entire argument for the levers.

### 11e.2 How the seven move as the levers are taken

Each row assumes the reservation is **retained**, because a capacity that only
holds until music is added is not a capacity.

| | Worst frame | Headroom | Available after reservation | VISIBLE (raw) | **VISIBLE (w/ reservation)** | ACTIVE, none visible (w/ reservation) |
|---|--:|--:|--:|--:|--:|--:|
| **today** | 25,102 | 4,679 | 179 | 3 | **0** | 0 |
| **+ lever 0** | 20,527 | 9,254 | 4,754 | 7 | **3** | 10 |
| **+ levers 0, 1** | 19,677 | 10,104 | 5,604 | 8 | **4** | 11 |
| **+ levers 0, 1, 2** | 19,677 | 10,104 | 5,604 | 9 | **5** | 15 |

All four rows are **calculated**; only the first is measured, and within it only
"2" is measured clean rather than derived.

### 11e.3 The eight-slot table, costed properly

The response asks that the eight-slot table be retained as a provisional
direction. **It is the right shape, and the reason is visible here:** ACTIVE
capacity comfortably exceeds RENDERED capacity, so a table sized for 8 with
only a few visible at a time is exactly the configuration the measurements
support.

With levers 0, 1 and 2, the reservation retained, and **8 slots occupied**:

| ACTIVE | VISIBLE | Entity cost | Against 5,604 available |
|--:|--:|--:|---|
| 8 | 0 | 2,831 | fits |
| 8 | 1 | 3,596 | fits |
| 8 | 2 | 4,361 | fits |
| **8** | **3** | **5,126** | **fits — this is the recommendation** |
| 8 | 4 | 5,891 | over by 287 |
| 8 | 5 | 6,656 | over by 1,052 |

**Recommended production entity contract, on these measurements:**

| | Value |
|---|--:|
| Table capacity (maximum ACTIVE) | **8** |
| Maximum UPDATED per frame | **8** (identical to ACTIVE) |
| **Maximum VISIBLE / RENDERED per frame** | **3** |
| Maximum RENDERED the hardware alone would allow | 15 in OAM, 4 per scanline band |
| Prerequisite | **levers 0, 1 and 2 implemented and measured** |
| Reservation retained | **4,500 cycles, in full** |

Three rendered NPCs with eight simulated is a room with a few people in it,
which is a usable village interior — and it is reached without any multi-frame
streaming redesign. If the reservation is later re-estimated downward on
evidence, capacity 5 follows immediately; **it should not be trimmed to make a
number look better**, which is the trap §9 already names.

### 11e.4 What the OAM and scanline limits mean for a crowd

Capacity 7 is not the one that binds, but it shapes what a scene may look like:

* **15 × 16×16 metasprites fit in OAM** at once (60 of 64 entries, plus the
  player's 4). At a recommended 3 rendered, OAM is three-quarters empty.
* **Only 4 metasprites may share a scanline band** before the PPU starts
  dropping sprites — 8 sprite output units ÷ 2 sprites per 16×16. Measured: the
  distributed layouts peak at 4 per scanline and never drop; the concentrated
  layouts reach 16 and drop 96–126 sprite-slots per frame.
* So **3 rendered NPCs can never exceed the scanline limit**, whatever
  arrangement they take, because 3 + the player is 4 metasprites. The
  recommended capacity is below the flicker threshold by construction, which is
  worth having: no rotation policy is needed at 3, and §7b's round-robin only
  becomes necessary above 4.

---

## 11f. The 559-byte and 604-byte RAM figures — revised response

Both are correct and they describe **different builds**. The difference is
exactly 45 bytes.

| | Zero page | Working memory | + OAM, queue, stack | Committed | **Free** |
|---|--:|--:|--:|--:|--:|
| **The benchmark build**, `ENT_MAX = 12` — measured from its linker map | 152 | 569 | 768 | 1,489 | **559** |
| **The proposed production table**, `ENT_MAX = 8` — computed | 151 | 525 | 768 | 1,444 | **604** |
| difference | −1 | −44 | — | −45 | **+45** |

The 45 bytes are:

| | Bytes |
|---|--:|
| Four fewer slots × 11 arrays | **44** |
| `ent_state`, the benchmark population selector, dropped in production | **1** |
| | **45** |

**Which to cite.** 559 is the figure for the ROM that exists and was measured —
use it for anything about the qualification build.  604 is the figure for the
architecture being proposed — use it for the production budget, and label it
computed, because no eight-slot build has been linked.

`PRODUCTION_MEMORY_MAP.md` §2g carries the per-capacity table these two rows
come from. Neither figure changes the conclusion: against the 264 bytes §9
reserves for future systems, both leave comfortable room, and **RAM is not the
constraint on entity capacity at any capacity the frame budget could support.**

---

## 12. Known limitations

1. **Two rendered entities is the qualified figure, and it is too low to build
   M1-D on.** §8c is the route out and most of it is out of scope here.
2. **Only 1 px/frame scrolling is qualified**, unchanged from M1-C. Every
   measurement above is at that rate.
3. **Behaviour is synthetic.** Nothing here measures the cost of real NPC logic,
   pathfinding or scripted events.
4. **The NPC definitions are a static ROM table, not part of the map format.**
   A real map section may cost more to read.
5. **Entity-entity collision is not implemented and not measured.** `ENT_F_SOLID`
   is set and unread.
6. **The future-system reservations are estimates.** Not one of those systems
   exists.
7. **No physical hardware qualification.** Optional M9. Every result is from the
   Python verification emulator or pinned Mesen 2.1.1.
8. **The frame accounting is unreliable after a missed deadline**, so the worst
   frame figures for populations above 2 understate the cost. Marked † in §5.

---

## 13. Recommendation for M1-D.1 — §16 item 15

**Do not start M1-D.1 as specified until the entity budget question is
settled.** Map transitions themselves are affordable — a transition is a scene
load, which already runs in forced blank — but M1-D.2 needs rendered NPCs, and
the present budget allows two.

The order that follows from the measurements:

**This is the order the revised architecture response sets**, and it matches
the measurements:

1. **Lever 0 alone, measured before anything else is authorised** — hoist the
   loop-invariant camera lookups out of `stream_row`'s staging loop. ~4,575
   calculated cycles, no scheduling risk. Its actual saving, memory cost,
   rendering correctness and concurrent entity capacity are what the next
   assignment establishes.
2. **Then evaluate lever 1**, selective OAM parking, ~850 cycles.
3. **Then evaluate lever 2**, entity world-pixel positioning, ~120 cycles per
   active entity.
4. **Lever 3 is deferred and not authorised.** Consider distributed row
   preparation only if 1–3 prove insufficient.
   `M1D0_STREAMING_ANALYSIS.md` §4 is the record of why it is last.
5. **Then M1-D.1**, map transitions, on the approved capacity.
6. **Round-robin rendering order** (§7b) only above 4 rendered entities —
   at or below 4 the scanline limit cannot be exceeded, so it is unnecessary.

Unchanged throughout, per the revised response: the accepted M1-C presentation
architecture, the four-pixel seam boundary, camera synchronisation, the movement
parameters and the queue integrity contract.

If the architect prefers to proceed with M1-D.1 before any lever is taken, it
can be done honestly on the current budget provided interiors and transitions
are specified with **at most two visible NPCs per screen**, and that constraint
is recorded now rather than discovered in M1-D.2. With lever 0 alone the figure
becomes seven, which is very likely enough for M1-D.1's purposes — so the
cheapest path to an unblocked M1-D.1 is a single loop-invariant hoist, not a
scheduling redesign.
