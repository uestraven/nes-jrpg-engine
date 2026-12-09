# M1-D.3 handoff — entity collision and NPC movement

For whoever picks this up next, human or agent. The report is
`M1D3_REPORT.md`; the living description is
`docs/architecture/ENTITY_COLLISION.md`; the approved proposal is
`M1D3_INVESTIGATION.md`.

---

## 1. What changed, in one table

| file | what |
|---|---|
| `src/world/occupancy.s` | **new.** `tile_occupied` and the two call-site wrappers |
| `src/world/player.s` | one hook in `player_try_step`, after the terrain test |
| `src/world/entity.s` | one hook in `can_step`, after the terrain test |
| `src/world/world.inc` | `ENT_SELF_PLAYER`, the `OCC_COUNT` macro, six globals |
| `src/world/ram_world.s` | six 16-bit counters, in **BSS** |
| `tools/gen_world_assets.py` | `_validate_npc_placement` and its helpers |
| `tools/gen_npc_itinerary.py` | solidity, authored tiles and collision routes in the Mesen plan |
| `tools/world_routes.py` | `tile_path` and `parked_tiles` — the ONE router |
| `tools/container/harness/qualify_world_collision.lua` | **new.** Authentic Mesen item |
| `assets/world/maps/village.json` | one non-solid NPC, so the contract is testable |
| `Makefile` | `occupancy.s` in `WORLD_OWN` |

---

## 2. The three things most likely to bite you

### 2a. `player_dir` is not `player_move_dir`

The occupancy query derives the player's destination reservation from
**`player_move_dir`**, latched by `player_try_step` when the step starts.
`player_dir` is what the player is *facing* and **may change mid-step** under
their thumb. Reading `player_dir` in the query would reserve a tile the player
is not travelling to. This was already true for animation; it is now a
correctness requirement.

### 2b. Commit-at-step-completion is the whole basis of the design

Both `advance_step` and `step_advance` move the metatile only when the step
finishes. That is why a mover occupies its source for all sixteen frames and
why its destination is derivable with no stored state. **If you change when a
metatile is committed, you break collision**, not just animation.

Likewise `ent_dir` must stay stable across a step. It is written in exactly
three places and `behaviour` runs only when `ent_step` is zero. A fourth
writer that could fire mid-step would silently move a live reservation.

### 2c. Alternation does not bound a pacer's displacement

`behaviour` commits the reversed facing *before* `can_step`, so the attempted
direction alternates whether or not the step succeeds. A refusal therefore
**shifts the oscillation window by one metatile instead of cancelling out.**
`PACE_ENVELOPE_METATILES` is the measured excursion of an *unobstructed*
pacer; it is not a displacement proof.

**SUPERSEDED, AND CORRECTED HERE.** An earlier version of this section said
the compiler's checks "turn on permanence, not on a radius", and that only
`still` and `anim` NPCs count as permanent obstacles. **The final
architectural review rejected that reasoning** — "Moving NPCs cannot be
assumed to vacate a tile merely because their behavior classification is PACE
or PACE_V."

**What the compiler actually does now:**

* a pacer's bound is its **terrain-reachable segment** — the maximal
  contiguous run of open metatiles along its movement axis, since `can_step`
  tests terrain first and a pacer can never cross a non-open tile;
* **every tile of a solid pacer's segment counts as possibly occupied**, for
  essential-tile protection and route connectivity alike, because a pacer
  pinned between the player and a wall has no legal step either way;
* route connectivity removes the **union** of all solid NPCs' segments;
* `_npc_envelope` **raises** if asked without the map and tileset rather than
  falling back to a radius.

**Do not reintroduce a radius-based check of either kind.**

---

## 3. The resource contract, and which figure to quote

### Two contracts, kept apart

| | reservation | measured | status |
|---|--:|--:|---|
| **Production qualification** | **4,500**, unchanged | overworld worst idle 5,336 | **+836**, 0 overruns, 0 missed deadlines |
| **Synthetic stress**, 8 active / 3 rendered moving | **3,750**, REVISED | 4,081 (frame 32427 of 36,232) | **+331**, 0 missed deadlines |
| Synthetic stress, 2-NPC workload | **4,500**, unchanged | — | still passes; **not** revised |

**The synthetic reservation was revised from 4,500 to 3,750 by the architect**
(final review §1), allocating a provisional **750 cycles per frame** to
collision out of the original 4,500-cycle future-system allocation. **It was a
budget revision, not a pass:** the former 4,500 was missed by **419** cycles.
`EmulatedMovingEntityStability` holds `RESERVATION = 3750` and
`SUPERSEDED_RESERVATION = 4500`, with a test pinning both.

### Linked, cumulative allocation out of the original 4,500

| | |
|---|--:|
| Historical minimum, 008-C.2 (no transitions, no NPCs, no collision) | 4,571 |
| Current minimum, same workload, all three present | **4,081** |
| Cumulative difference | **490** |

**That 490 is NOT an isolated collision cost** and must not be described as
one — final review §1. It spans **transition detection, production NPC
management and collision processing together**, and nothing here apportions
it between them. An earlier draft of the report did claim it as collision's
own cost; that is withdrawn.

**The remaining 3,750 is a reserve, not spare capacity.** It has already been
reduced once.

### What IS isolated

| | cycles |
|---|--:|
| `tile_occupied`, worst call, 6 authored NPCs | 387 |
| **`tile_occupied`, worst call, 8 active** | **435** |
| mean | 292–303 |
| minimum (early-out on the player) | 71 |
| **worst total in one frame** (2 queries) | **762** |
| queries per frame, walking | 0.41 |
| **queries per frame, blocked and holding** | **1.02** |

**Collision costs 11 cycles on the binding production frame** — 5,347 → 5,336,
measured back-to-back on two ROMs with one tool — and 326–387 on walking
frames, which have 7,000+ idle. Quote **that** delta, not an absolute: it is
the only figure with both sides from the same run.

**M1-D.2's published 4,717 / +217 is NOT reproduced.** `frame_budget.py` on
the baseline rebuilt from `e2d5acb` (hash-verified `3785232d…`, tool unchanged
since before that commit) gives **5,347 twice over**. Unexplained. Do not
subtract a cost measured on one build from an absolute measured on another.

| | |
|---|--:|
| internal RAM free | **553** (was 565) |
| reservation margin | **41 bytes** — held |
| new per-entity bytes | **0** |
| diagnostic instrumentation | **12 bytes**, six 16-bit counters, **not gameplay state** |

The twelve instrumentation bytes are accepted for this milestone and are
reported separately from persistent gameplay state, which gained **nothing**.

## 3a. Qualification record

| | |
|---|--:|
| `make test-parallel` | **705 / 705**, 0 failed, 0 errored, **0 skipped**, 1,114.8 s |
| inventory | 705 discovered; 0 missing, 0 duplicated, 0 unexpected |
| artifacts during the run | ROM hash identical before and after |
| authentic Mesen | **35 items, 1,651 checks, 0 failed** |
| determinism | both ROMs byte-identical |
| **production ROM** | `2f49343374c01fce77b4fbcbc09d55f6acc4049871ec552d02d91dfae83d6816` |

---

## 4. Negative controls

Four, one per rule, each breaking exactly one thing. Apply with
`tools/isolated_build.sh <rev> <worktree> tools/break_occ_*.py`.

| control | breaks | expect to fail |
|---|---|---|
| `break_occ_source.py` | source occupancy | stationary NPCs stop obstructing |
| `break_occ_reservation.py` | destination reservations | two movers claim one tile |
| `break_occ_solidity.py` | the `ENT_F_SOLID` test | the non-solid NPC starts blocking |
| `break_occ_self.py` | self-exclusion | NPCs blocked by their own reservation |

---

## 5. Things that are deliberate and should not be "fixed"

* **The scan runs descending** (`dex`/`bpl`). The query is a pure predicate;
  contention priority lives in the **update order**, which is unchanged.
* **`ENT_SELF_PLAYER` is `$FE`, not `$FF`.** `ENT_FREE` means an empty slot,
  and conflating the two makes "exclude nobody" and "exclude the player" the
  same value.
* **Three trampolines** in `tile_occupied` (`to_entities`, `to_refuse_src`,
  `to_refuse_dst`) exist because relative branches cannot reach past 128
  bytes. They cost three cycles, and only on the player's own paths.
* **The twelve counter bytes are in BSS, not zero page.** The NPC block in
  `ram_world.s` sits inside the `ZEROPAGE` segment, so a counter declared
  there silently consumes the scarcest memory in the machine.
* **Records 8–11 of both sparse benchmark layouts share one tile** at offset
  (30,30). They are beyond `ENT_MAX` and never instantiated. Leave them.
* **One non-solid NPC is authored** (village, (9,11)). Removing it makes the
  entire non-solid contract unexercised by any data the ROM loads.

---

## 6. Loose ends and known limits

0. **RESOLVED, NOT OUTSTANDING.** An earlier version of this list said the
   eight-active / three-rendered envelope "no longer holds the 4,500-cycle
   reservation" and was "awaiting an architectural decision", and told the
   reader the stability test "must not be fixed". **That decision has been
   taken.** The architect revised the synthetic reservation to **3,750**,
   allocating 750 cycles per frame to collision; the test asserts 3,750, and
   the full run measures **+331 with zero violations**. §3 above has the
   figures. It was a budget revision, not a pass: the former 4,500 was missed
   by 419 cycles, and that is recorded rather than smoothed over.
   The same passage also claimed "collision costs ~490 there" — **withdrawn**,
   because that difference is cumulative across transition detection, NPC
   management and collision, and nothing apportions it.
1. **The 4,717 discrepancy is unexplained** — §3 above.
2. **A pacer can be pinned** against the map edge with the player on the other
   side: no legal step either way until the player moves. Benign and visible.
3. **A pacer's displacement under adversarial blocking is not bounded**, and
   nothing clamps it. No compiler check depends on it.
4. **Two pre-existing `ld65` address-size warnings** (`npc_refused`,
   `npc_tier2`) — in the accepted M1-D.2 build too. Fixing them changes ROM
   bytes for no behavioural gain.
5. **No interaction or dialogue.** `interact` is carried and ignored.
6. **Nothing is physically verified.**

---

## 7. Tooling notes

* **`tools/world_routes.py` owns the router.** `HostRouteHelperSingleSource`
  forbids a second `tile_path` or `parked_tiles` anywhere under `tools/` or
  `tests/`. Three private copies existed briefly and two routed straight
  through a stationary NPC, which turned one 3,669-frame measurement into a
  measurement of the tool.
* **Regenerate the Mesen plan with both outputs:**
  ```
  python3 -I tools/gen_npc_itinerary.py \
      --out tools/container/harness/qualify_world_npcs_data.lua \
      --also tools/container/harness/qualify_world_collision_data.lua
  ```
  `HostNpcItineraryCopies` asserts they are byte-identical **and current**.
* **`luac` on this host is Lua 5.1 and is not a valid checker** for the
  harness scripts: they use `&`, which 5.1 lacks and Mesen's Lua has. The
  accepted `qualify_world_npcs.lua` fails `luac -p` for the same reason.
* **A route that must merely arrive somewhere has to avoid parked tiles and
  transition triggers.** Walking down column 8 from the overworld spawn
  crosses the village door at (8,14); the scene reload made one measurement
  average two different NPCs under one slot index.
* **In a Mesen harness, tap a step — do not hold until arrival.** A held
  direction chains the next step before the release, so the player overshoots
  by one tile and every later leg is wrong.

---

## 8. Owner playtesting instructions

**ROM: `build/jrpg-engine-demo.nes`**, SHA-256
`2f49343374c01fce77b4fbcbc09d55f6acc4049871ec552d02d91dfae83d6816`.

**NOT `release-demo/`.** An earlier version of this section named that
directory, which was wrong: it holds the preserved **M1-D.1** artifact
(`56bb22b5…`), a build with **no collision at all** — so every check below
would have appeared to fail. `release-demo/` and `release/` are accepted
historical records and must not be overwritten or regenerated.

NTSC, MMC3, controller 1 only. Nothing here needs a debugger — every behaviour below is
visible on screen.

### What to look for first, in the village

You start in the fence gap at the centre.

1. **Walk into someone.** The elder is north-west, up past the fence gap and
   left along the top. Walk into them and hold the direction. **You stop, you
   face them, and you keep facing them** — the press is acknowledged even
   though you cannot move. Release nothing; just push a different direction
   and you walk off immediately.
2. **Walk through the cat.** South of the path, below the pond's east side at
   (9,11), there is a **non-solid** NPC. You walk straight over it and stand
   on the same tile. That is correct and deliberate: it is the only non-solid
   figure in the demonstration, and it exists so the rule is visible.
3. **Watch the merchant pace** between the two houses on the top row. Stand
   in its way: it stops, turns, and goes the other way at its own pace. It
   will not walk through you and you will not walk through it.

### The other maps

* **Overworld** — south through the village gate. Six NPCs, two of them
  pacing. The widest map, so this is where streaming and collision coincide.
* **Interior** — the west house door. Carries the demonstration's **vertical**
  pacer, in the right-hand aisle; it paces up and down between the wall and
  the stone band.
* **Storeroom** — the east house door. One pacer.

### Two things that are correct, not bugs

* **A pacer can get stuck against a wall** if you corner it: with you on one
  side and a wall on the other it has no legal move and stands still until you
  step away. Measured and expected.
* **You cannot follow immediately behind a moving NPC.** It holds the tile it
  is leaving for the whole sixteen frames of its step, so you wait a moment.
  That is what stops the two of you occupying one tile.

### What is NOT in this build

No talking, no dialogue, no interaction when you press A at an NPC — `interact`
is carried in the map data and deliberately ignored. No combat, no inventory,
no saving your position. NPCs do not follow you, wander, or have schedules.
