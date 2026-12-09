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

**The compiler's checks turn on permanence, not on a radius**, for exactly
this reason: only `still` and `anim` NPCs can obstruct forever, so only those
are permanent obstacles for route connectivity. **Do not reintroduce a
radius-based connectivity check.**

---

## 3. Measured figures, and which to quote

| | |
|---|--:|
| `tile_occupied`, worst single call | **387 cycles** |
| mean | 292 |
| minimum (early-out on the player) | 71 |
| worst frame query total | **693 cycles** |
| most queries in one frame | 2 |
| queries per frame, walking | 0.41 |
| **queries per frame, blocked and holding** | **1.02** |

**Collision costs 11 cycles on the binding frame** — overworld mixed route,
baseline 5,347 idle against 5,336 with collision, measured back-to-back on
two ROMs with one tool. It costs 326–387 on walking frames, which have
7,000+ cycles of idle.

**Quote the delta, not an absolute.** `M1D2_REPORT.md`'s 4,717-cycle /
+217 figure **is not reproduced** by `frame_budget.py` on the baseline build,
which gives 5,347 twice over; the gap is unexplained and
`M1D3_REPORT.md` §3 records it rather than resolving it by preference.
Subtracting a cost measured here from an absolute measured elsewhere would
have reported a reservation breach the controlled comparison does not show.

| | |
|---|--:|
| internal RAM free | **553** (was 565) |
| reservation margin | **41 bytes** — held |
| new per-entity bytes | **0** |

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

0. **THE SYNTHETIC EIGHT-ACTIVE / THREE-RENDERED ENVELOPE NO LONGER HOLDS
   THE 4,500-CYCLE RESERVATION**, and this is awaiting an architectural
   decision. One frame of 36,232 — frame 32427, 4,081 idle, **margin −419**,
   3 rendered, row crossing, 2 moving. 008-C.2's accepted figure for the same
   frame class was 4,571 (+71); collision costs ~490 there, so it consumed
   the margin and went past it.
   **`EmulatedMovingEntityStability.test_the_moving_eight_active_workload_sustains_the_full_run`
   fails, and must not be "fixed"**: adjusting it would present a breached
   contract as met, and reducing the fixture is forbidden by the approval's
   §5. Production is unaffected (+836, zero overruns, zero missed
   deadlines). `M1D3_REPORT.md` §6a.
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
