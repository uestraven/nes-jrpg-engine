# M1-D.3 — entity collision and NPC movement: report

Assignment 011, implemented against the architect's approval at `38b9eea`.
**What was built:** one shared occupancy query serving the player and every
NPC, derived entirely from state that already existed; symmetric non-solid
semantics; authoring protection for essential tiles and routes; and six
counters so the result is readable on a ROM with no text renderer.

The living description is `docs/architecture/ENTITY_COLLISION.md`. The
approved proposal is `M1D3_INVESTIGATION.md`.

---

## 1. Zero new per-entity RAM, and why that was possible

The engine already committed a metatile **at step completion**, so a mover
occupies its source for all sixteen frames of a step and its destination is
`metatile + delta(facing)`. Nothing had to be added to express the model the
assignment specified.

| | |
|---|--:|
| new per-entity bytes | **0** |
| new persistent bytes | **12** — six 16-bit counters, none per-slot |
| internal RAM free | **553** (was 565) |
| reservation margin | **41 bytes** (was 53) — **held** |

**The twelve bytes are instrumentation, not mechanism**, and the approval
authorises additional RAM only on "a concrete implementation requirement".
The requirement is that the production ROM has **no text renderer**: a figure
a test must read has to be a named variable `gen_lua_symbols.py` exports, or a
Mesen script raises on it. Removing the counters would remove the evidence,
not the feature.

They went into **BSS, not zero page.** The first version landed in zero page
because the NPC block in `ram_world.s` sits inside the `ZEROPAGE` segment —
twelve bytes of the scarcest memory in the machine for counters incremented a
few times a frame. Caught by reading the resource report rather than by a
test.

---

## 2. What it costs — measured, not estimated

The approval says plainly that "the estimated 250–350-cycle query cost is not
a measured result". It is now measured, on the **shipped six-NPC overworld**,
before any authored population was touched, by stack-depth timing in
`tools/measure_collision.py`.

| `tile_occupied`, one call | cycles |
|---|--:|
| minimum | **71** |
| mean | **292** |
| **worst single call** | **387** |

| | cycles |
|---|--:|
| **worst frame total** (2 queries) | **693** |
| most queries observed in one frame | **2** |

**The estimate was low at the top end: 387 against an estimated ceiling of
350.** The minimum of 71 is the early-out when the player itself is the
blocker, which is the common case for a blocked player.

### Query frequency, and §3's sustained case

| condition | queries per frame |
|---|--:|
| walking a route | **0.41** |
| **blocked and holding the direction** | **1.02** |

**The blocked case is the expensive one and the approval was right to single
it out.** While blocked, `player_step` stays zero, so `start_step_if_idle`
re-enters `player_try_step` on *every* idle frame instead of once per sixteen
— a 16× increase in query rate, sustained for as long as the player leans on
the pad. Measured directly: 180 held frames against the solid NPC at `(2,2)`
produced 184 queries and 180 occupancy refusals, mean 324 cycles, worst 387.

### Which frame classes the sampling actually produced

§4 names eight things to measure. Seven were observed; the eighth was not,
and saying so is the point of listing them.

| class | observed | worst query in it |
|---|---|--:|
| plain | yes | 387 |
| `npc-decision` | yes | 366 |
| `row-stream` + `npc-decision` | yes | 336 |
| `column-stream` + `npc-decision` | yes | 339 |
| `player-step-complete` | yes | 350 |
| `player-step-complete` + `npc-decision` | yes | 307 |
| `row-stream` / `column-stream` alone | yes | 349 |
| **`multi-npc-decision`** (two or more NPCs deciding in one frame) | **NOT OBSERVED** | — |
| **`transition-detect`** coinciding with a query | **NOT OBSERVED** | — |

**`multi-npc-decision` was not produced, and that is expected rather than
reassuring.** `ent_timer = slot * 8 + 8` phases the decisions deliberately,
which is M1-D.0's second acceptance condition — eight synchronised decisions
during row streaming overran the frame by 567 cycles. The phasing is intact,
so the class is rare by construction. **It is not proven impossible**, and a
frame carrying two queries already measured 693 cycles.

---

## 3. Complete-frame accounting, against a like-for-like baseline

**This is the authoritative figure.** `tools/frame_budget.py` charges every
cycle including the NMI; the per-query figures above are attribution.

The baseline is the accepted M1-D.2 build, rebuilt from `e2d5acb` in its own
detached worktree with `tools/isolated_build.sh`, and it **reproduced the
accepted ROM hash exactly**:

```
3785232d8e5a97f842b1db4d30af2615239ca2c93e64d0284e3ed533c9a0c802
```

Both ROMs were then measured with the same tool, the same conditions and the
same button scripts. **A comparison against a figure quoted from a document
would not have been a comparison.**

### Overworld, 6 authored NPCs — the production map that binds

| condition | baseline idle | with collision | delta |
|---|--:|--:|--:|
| stationary | 22,859 | 22,520 | −339 |
| walk east | 7,353 | 6,977 | −376 |
| walk west | 7,415 | 7,089 | −326 |
| walk south | 22,604 | 22,265 | −339 |
| walk north | 7,294 | 6,907 | −387 |
| reversing | 15,789 | 15,781 | −8 |
| **mixed route (WORST)** | **5,347** | **5,336** | **−11** |

Overruns **0**, unaccounted cycles **0**, missed deadlines **0**, in every
condition on both production maps.

**COLLISION COSTS 11 CYCLES ON THE BINDING FRAME.** That is the result, and
it is not what the per-call cost would lead you to expect.

**Why, and it is structural rather than lucky.** A query runs only on a frame
where a movement *decision* happens. The worst frame is a row-streaming frame
with the player **mid-step** — `player_step` is non-zero, so
`start_step_if_idle` returns without asking anything, and no NPC timer
happens to expire there either. The 320–390 cycles collision really costs
land on frames that have 7,000–22,000 cycles of idle to absorb them.

So the feature's cost and the budget's binding constraint are **largely
disjoint**, and the margin on the worst measured condition moves from +847 to
**+836** against the 4,500-cycle reservation.

**This is a sampled worst case, not an exhaustive one** — M1-D.0's fourth
acceptance condition. A frame that combined a row crossing, a player step
completion and an NPC decision would pay both costs at once; the worst
observed query total in any single frame was **693 cycles**, and
`frame_budget`'s seven conditions did not produce a frame that combined them
with a row crossing.

### The historical 4,717-cycle figure is not reproduced, and I am not going to
### quietly adopt whichever number flatters the result

`M1D2_REPORT.md` and `M1D2_HANDOFF.md` record a worst overworld idle of
**4,717 cycles (15.8%)**, giving the familiar **+217**. Measured here on the
**same ROM** (hash verified) with the **same tool** (`git log` confirms
`frame_budget.py` has not changed since before `e2d5acb`) and the same
arguments, the baseline gives **5,347 (18.0%)** — and it gave 5,347 twice,
byte-for-byte reproducible, so the tool is deterministic and the difference is
not noise.

**I cannot account for the 630-cycle gap.** The most likely explanation is
that the historical figure came from a different invocation — a different
condition set, or a worst-of-several-maps rather than this map alone — but I
did not find a committed evidence file recording it, so that is a hypothesis
and not a finding.

What is defensible, and what this report asks to be relied on:

* **the delta**, because both sides come from one tool run back-to-back on
  two ROMs: **−11 cycles on the binding condition, −326 to −387 on walking
  conditions**;
* **zero missed deadlines**, read from the ROM's own `missed_count`.

What is **not** defensible is subtracting a cost measured here from an
absolute measured elsewhere. Had I done that — 4,717 − 387 — I would have
reported a reservation breach that the controlled comparison does not show.

### Village, 5 authored NPCs

| | baseline | now | delta |
|---|--:|--:|--:|
| worst idle | 21,803 | 20,517 | −1,286 |

**Not attributable to collision alone**: this build adds a fifth authored NPC
*and* collision, so the two are confounded and the figure is reported as what
it is. `M1D2_REPORT.md` recorded 21,691 with four NPCs.

---

## 4. The pacing envelope does not bound displacement — measured

The approval's §6 warned: "Direction alternation alone must not be assumed to
prove a permanent displacement bound when steps can be refused." **That
warning was correct, and the measurement confirms it.**

`behaviour` commits the reversed facing *before* calling `can_step`, so the
attempted direction alternates whether or not the step succeeds. A refused
attempt leaves the position unchanged while the direction still flips, so the
pair of attempts that would have cancelled out instead nets one metatile: **a
refusal shifts the oscillation window rather than pausing it.**

`tools/measure_pace_envelope.py` measures it with a control: the same NPC, the
same number of frames, once with the player far away and once with the player
oscillating across its range. **A blocked figure without its control proves
nothing**, so both are reported.

### Village pacer, authored at (2,9), 3,000 frames per condition

| | axis range | span | excursion from home |
|---|---|--:|--:|
| **CONTROL** — player at (8,7), far away | (1, 2) | 1 | **1** |
| **BLOCKED** — player oscillating across its range | (0, 1) | 1 | **2** |

NPC steps refused by occupancy: **7**. Player steps refused by occupancy:
**847**. Verdict against `PACE_ENVELOPE_METATILES = 3`: **within**.

**So the drift mechanism is real and measurable — the excursion doubles, from
1 to 2 — and on this sample it stayed inside the envelope.** That is the
honest result: the envelope was not exceeded, *and* the reason it was not
exceeded is not that alternation bounds it. It is that this pacer ran out of
map. It was pushed to column 0 and **pinned** there: blocked by the map edge
on one side and the player on the other, with no legal step in either
direction until the player moved.

**No bound is claimed.** The alternation argument gives none, the sample is
one pacer on one map with one blocking pattern, and a player who chases a
pacer across open ground is not covered by it.

**Two tool defects had to be fixed before the measurement said anything**, and
both are worth recording because each produced a confident wrong answer:

1. **Parking beside the pacer blocks nothing.** A pacer authored at *x* facing
   right reverses before its first step, so it oscillates over *x−1 … x* and
   **never attempts *x+1***. The first version parked the player on *x+1* and
   reported "NOTHING WAS REFUSED, so this says nothing about blocked
   behaviour" — which was at least honest about being vacuous.
2. **The counter baseline was sampled after the approach walk.** The route to
   the approach tile runs along the pacer's own row, so the player shoved it
   three metatiles *before* the baseline was read. The displacement was
   measured correctly and then reported alongside "0 refusals", because every
   refusal had already happened. The condition now begins before the walk.

### 4a. What the compiler relies on instead

**The authoring checks turn on permanence, not on a radius**, and that was a
deliberate consequence of the above:

* only `still` and `anim` NPCs can obstruct a tile *forever*, so only those
  are treated as permanent obstacles for route connectivity;
* a pacer is refused near a protected tile using the envelope as a
  **conservative authored-intent radius**, and the document says that is what
  it is;
* no compiler check depends on a pacer's displacement being bounded.

---

## 5. Authoring protection

`_validate_npc_placement` refuses four things, with four different messages,
because an author told "move this NPC" needs to know which hazard they hit.

| hazard | refused because |
|---|---|
| solid `still`/`anim` on a spawn, trigger or entry tile | it blocks that tile for the life of the scene |
| solid pacer whose envelope covers one | it vacates, so passage is never *denied* — but a door that works only sometimes is still bad authoring |
| solid stationary NPCs cutting the only route between protected tiles | an unreachable door makes the map unfinishable |
| **non-solid** NPC exactly on a protected tile | **presentation, explicitly not obstruction** — the player walks through it, but a figure standing in a doorway is wrong |

**Entry tiles are gathered across all maps**, because an entry tile belongs to
one map but is authored in whichever map points at it. Reading them off the
map itself would have missed every one.

**No runtime arrival check was added and none is wanted.** The compiler
guarantees the entry tile is clear, so there is nothing for the loader to
resolve, and resolving an overlap at runtime would mean moving an entity,
which the contract forbids. The transition service, the approved twelve-frame
B2 fade and the forced-blank OAM flush are untouched.

**The shipped maps all pass**, and that is asserted as a control — without it
every rejection test would be satisfied by a validator that refuses
everything.

---

## 5a. No authored population was reduced

The approval's §4 requires collision to be implemented and measured **with
the existing six-NPC overworld before changing authored population**, and
authorises a modest reduction only if the measurement demands it.

**It did not.** The overworld still authors six NPCs, every one of them
solid, and the measurement shows zero missed deadlines and 11 cycles of cost
on the binding frame. **No NPC was removed from any map**, no moving NPC was
replaced with a stationary one, and no benchmark population was touched.

The only authoring change is an *addition* — §6.

---

## 6. One authored NPC was added, deliberately

**Every authored NPC and every benchmark entity was `ENT_F_SOLID`**, so not
one of the three non-solid rules — obstructs nothing, obstructed by nothing,
still obeys terrain — was exercised by any data the ROM loads. The contract
would have been implemented and unverifiable.

The village now authors a **non-solid `anim` NPC at (9,11)**: not the spawn,
not a trigger, not an entry tile, and its 176–191 scanline band overlaps no
other NPC's. The demonstration is 14 authored NPCs across four maps.

---

## 6a. THE ONE RESOURCE CONTRACT COLLISION DOES NOT MEET

**The synthetic eight-active / three-rendered envelope no longer holds the
4,500-cycle reservation.** This is the finding that needs an architectural
decision, and it is not adjustable by anything I am authorised to change.

`EmulatedMovingEntityStability.test_the_moving_eight_active_workload_sustains_the_full_run`
**fails**, on one frame of 36,232:

```
frame 32427:  4,081 cycles idle,  margin -419
              3 rendered, ROW crossing, 2 entities moving
```

| class, minimum complete-frame idle | cycles | margin |
|---|--:|--:|
| 3 rendered (155 frames measured) | **4,081** | **−419** |
| ROW crossing + 3 rendered (9 measured) | 4,081 | −419 |
| ROW crossing + 3 rendered + moving (9 measured) | 4,081 | −419 |
| COLUMN crossing + 3 rendered (9 measured) | 5,249 | +749 |

**The arithmetic is exactly the risk I raised at the checkpoint.** CLAUDE.md
records 008-C.2's accepted figure as the worst measured three-rendered frame
of this same run: **4,571 cycles, margin +71**. It is now 4,081 — a drop of
**490 cycles**, which is one worst-case query (387) plus its surroundings,
landing on a row-crossing frame. **Collision consumed the +71 margin and went
419 cycles past it.**

At the investigation checkpoint I wrote that the margin was "+217 cycles and
one query is of the same order". For this synthetic envelope the margin was
not +217 but **+71**, and the query is larger than I estimated.

### What is NOT affected

* **Production is not affected.** The overworld, six authored NPCs, measures
  **+836 against the reservation, zero overruns, zero missed deadlines** —
  §3. The village likewise.
* **No frame deadline was missed** in the stability run either. The frame did
  not overrun; it left less than the 4,500 cycles reserved for future
  systems.
* The 8 frames at **more than** three rendered that also violate are
  **pre-existing and not asserted against**: M1-D.0's first acceptance
  condition already records four rendered as able to violate, −511 to −161.
  The envelope was never generalised to four.

### Why I have not "fixed" it

Each available route is forbidden:

* **Adjusting the test's expectation** would be presenting a breached
  contract as met.
* **Reducing the benchmark population** is forbidden by §5 — "Do not
  silently reduce their workload or replace an overloaded moving population
  with stationary entities merely to restore passing performance results."
* **Reducing the authored overworld population**, the approval's preferred
  mitigation, would not touch this: the failing workload is the *synthetic
  fixture*, not authored content.
* **Optimising the query** is unrelated-subsystem optimization, which §16
  excludes, and I have no authorisation to initiate it.

Assignment 011 §14 says: "If the proposed collision system cannot meet the
established resource contracts, stop for architectural review with measured
evidence." **That is this.** The evidence is above; the decision is the
architect's.

---

## 7. Benchmark compatibility — one route moved, no expectation changed

**No benchmark expectation was adjusted.** One test's *navigation* changed,
and §6a above is the one outcome that genuinely differs.

| suite | result |
|---|---|
| `EmulatedEntityMovementCoverage` | **8 / 8 pass**, unchanged |
| `EmulatedSpawnClamp` | **5 / 5 pass**, unchanged |
| `EmulatedEntityTable` | **9 / 9 pass**, unchanged |

### The one fixture route that had to move

`EmulatedPlayerMetaspriteClipping.test_the_whole_metasprite_survives_on_the_bottom_viewport_row`
walked west along row 9 to **column 2** — which is the village pacer's own
tile. `behaviour` reverses the facing before the first step, so that NPC
oscillates over (1,9)–(2,9) (measured range, §4a), and the walk stopped dead
against it about half the time.

**The route now stops at column 3**, which is clear of that range and still
reaches row 14 with no trigger on the way. **The test's claim is unchanged** —
it is about the player's metasprite on the bottom viewport row, and the column
was always incidental. This is a fixture fix of the same class as the three in
§8, not an expectation change.

The two that could most plausibly have moved did not:
`test_the_moving_fixture_completes_steps_in_all_four_directions` still
observes completed steps in all four directions, and
`test_the_mixed_moving_fixture_holds_its_population` still finds eight active
and three rendered. **So collision did not materially reduce the moving
fixture's workload**, and §5's instruction not to present an improved timing
as an equivalent result does not arise — there is no improved timing to
present.

**Why the fixtures are largely unaffected:** the instantiated records 0–7 of
every layout are spatially distinct and none sits on the player's tile
(`ent_def_crowd` deliberately skips offset 0), and the concentrated layout is
entirely `ENT_BEH_ANIM`, which never moves at all.

The approved policy: **the production collision contract applies to benchmark
entities, with no exemption.** Initial overlap is never corrected for anyone;
the compile-time placement safeguard applies only to authored NPCs, because
synthetic fixtures are not authored content.

**Records 8–11 of both sparse layouts sit on one tile at offset (30,30).**
They are beyond `ENT_MAX` and never instantiated, so they cannot overlap at
runtime — and they are not "fixed", because the approval permits a fixture to
hold an arrangement invalid under production authoring.

---

## 8. Verification

| | |
|---|--:|
| `EmulatedEntityCollision` | **10 tests** |
| `HostNpcPlacementProtection` | **12 tests** |
| `HostRouteHelperSingleSource` | **4 tests** |
| `HostNpcItineraryCopies` | **4 tests** |
| `EmulatedBlockedNpcAnimation` | **2 tests** |
| `HostMesenFlagLiteralsAcrossHarnesses` | **2 tests** |
| authentic Mesen `world-collision` | **77 checks, 0 failed** |

### §6's animation requirement

A blocked pacer must not run on the spot. `anim_advance` already writes
`POSE_STAND` whenever `ent_step` is zero and the behaviour is not
`ENT_BEH_ANIM`, and collision makes that path far more reachable than it was.

| | |
|---|---|
| blocked pacer, 900 idle frames | **`POSE_STAND` on every one** |
| authored `anim` NPCs, 240 frames | cycled poses 0, 1, 2 while standing |

The second is the **discriminating case**: `anim` is *supposed* to animate in
place, so a test that only demanded a standing pose while idle would have
been satisfied by an engine that had stopped animating altogether.

**Blocked turn frequency:** 7 occupancy refusals in 3,000 frames of sustained
blocking — one turn roughly every 430 frames, against the unchanged 64-frame
retry interval. A slow turn, not a visible oscillation.

### Negative controls

Four, one per rule the approval named, each breaking exactly one thing:

| control | removes | so that |
|---|---|---|
| `break_occ_source.py` | the source-occupancy test | a stationary NPC stops obstructing, because a stationary entity reserves nothing |
| `break_occ_reservation.py` | the destination reservation | two entities may claim one tile in the same frame |
| `break_occ_solidity.py` | the `ENT_F_SOLID` test | an active non-solid NPC obstructs like a solid one |
| `break_occ_self.py` | the self-exclusion | an entity can be blocked by its own reservation |

### 8b. The authentic Mesen item

`qualify_world_collision.lua`, mode **authentic** — no memory write, no
injected state, no cheat, no save state. Every refusal happens because the
ROM loaded a map and the player walked a **generated** route.

**77 checks, 0 failed.** What only Mesen could answer, from
`emu.getScreenBuffer()` and real OAM:

* **no flat-fill frame** in 120 frames of the player held against a solid NPC
  — a renderer that had stopped would look identical in the counters;
* **the blocked player and the NPC that blocked it are both still composed**,
  at least eight live sprites in the worst frame while they are adjacent;
* **the frame is still rendering with the player standing on top of the
  non-solid NPC.**

Five screenshots retained, including `collision-village-nonsolid-passthrough`
— the player occupying the same metatile as an NPC, legitimately.

### Three test defects of mine, recorded because each produced a wrong verdict

1. **A fixed escape direction.** `test_held_input_resumes_movement` took the
   opposite of the blocked direction, which on the village put the player at
   `(3,0)` pressing *up off the top of the map*. A terrain refusal, reported
   as the input path being stuck.
2. **Parking beside a pacer.** The NPC-refusal test parked where the pacer
   never steps and refused nothing — and its own assertion message said so
   ("did not exercise NPC-side collision at all") rather than passing
   vacuously. It now body-blocks.
3. **A fixed escape direction, again, in Lua.** The Mesen item made the
   *same* mistake the Python test had: the opposite of the blocked direction
   put the village player at `(3,0)` pressing up off the map. Two checks
   failed. The plan now carries a generated walkable `escape` neighbour.
4. **Holding until arrival in the Mesen harness.** A held direction chains
   the next step before the release, so the player overshot every target by
   one tile and reported "stuck at (8,5) heading for (8,5)" — standing on a
   tile it had already passed. Fixed by tapping, which is what
   `qualify_world_npcs.lua` already did.
5. **Routing through a stationary NPC.** Three private copies of `tile_path`
   existed and two routed straight through the tile a solid `still` NPC
   stands on, so the walk could never complete and the goal behind it was
   reported unreachable. One copy turned a 3,669-frame measurement into a
   measurement of a tool defect. There is now **one** router, in
   `world_routes.py`, and `HostRouteHelperSingleSource` forbids a second.

---

## 8c. Qualification

| | |
|---|--:|
| `make test-parallel` | **699 / 699 executed**, 698 passed, **1 failed**, 0 errored, **0 skipped**, 1,112 s |
| inventory reconciliation | 699 discovered, 0 missing, 0 duplicated, 0 unexpected |
| the one failure | `EmulatedMovingEntityStability.test_the_moving_eight_active_workload_sustains_the_full_run` — §6a |
| authentic Mesen `world-collision` | 77 checks, 0 failed |
| determinism, production ROM | byte-identical on a complete second build |
| determinism, diagnostic ROM | byte-identical; unchanged by this work |
| production ROM | `fbacc23a64facc19881b45ff06be117609b9e3e06496f9467a8ff2f2485b4746` |

**The gate verdict is FAIL, and that is the correct outcome to report.** Two
independent full runs produced the identical failing frame — 32427, 4,081
cycles, −419 — so the result is deterministic rather than a sampling artefact.
A passing gate was available only by changing something §5 or §16 forbids.

**The first of those two runs also failed a second test**, the metasprite
clipping route that walked into the village pacer (§7). That one was mine and
is fixed; the second run isolates the resource contract as the only
outstanding item.

---

## 9. Limitations

1. **The historical 4,717-cycle / +217 figure is not reproduced** by this
   tool on the baseline build — §3. The defensible statement is the measured
   delta, not either absolute.
2. **A pacer's displacement is not bounded by the pacing envelope** under
   adversarial blocking — §4. No compiler check depends on it being bounded,
   and nothing in the runtime clamps it.
3. **A pacer can be pinned.** Pushed against the map edge with the player on
   the other side, a pacer has no legal step in either direction and stands
   still until the player moves. Benign, visible, and not a defect — but it
   is a thing a player can do.
4. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies:
   the query cost comes from instrumented frames on routed conditions, not
   from every reachable state.
5. **No interaction, dialogue or dispatch.** `interact` is still carried and
   ignored.
6. **Nothing is physically verified.** Every claim here is host- or
   emulation-verified.
7. **Two pre-existing `ld65` address-size warnings** for `npc_refused` and
   `npc_tier2` — both live in zero page and are declared `.global`. Present
   in the accepted M1-D.2 build; not touched, because fixing them would
   change ROM bytes for no behavioural gain.
