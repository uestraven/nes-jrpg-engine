# M1-D.3 — NPC behaviour and collision: pre-implementation investigation

Assignment 011 §4. **This is the architectural investigation checkpoint**: the
proposed collision contract, update ordering, scratch ownership, persistent RAM
requirement and expected CPU cost, reported before any substantial runtime
change.

Accepted baseline `e2d5acb`, branch `m1d-npc-collision`.

---

## 0. Starting state — §1

**M1-D.2 is architecturally accepted.** Production NPC management, map format
4, `ENT_MAX = 8`, map-authored definitions, instantiate-all activation. The
bounded activation tier is implemented and **not shipped**, and is now
**deferred from the current NES project scope**.

**Preserved production ROM identity**, not rebuilt or regenerated:

```
3785232d8e5a97f842b1db4d30af2615239ca2c93e64d0284e3ed533c9a0c802
```

### The three test counts are three different things

§1 asks that these be kept apart, and they reconcile exactly:

| | count | what it is |
|---|--:|---|
| **Executed full gate** | **659** | `make test-parallel` at `1644784`, 659 passed, 0 failed, 0 errored, **0 skipped**, 1,109 s. The authoritative qualification run |
| **Subsequently passed targeted tests** | **5** | `HostNpcProductionCapacity`, added by `beb82da` for the final review's authoring safeguard. Each was executed and observed to pass, **individually, not as part of a full gate run** |
| **Current discovered inventory** | **664** | `tools/gate_runner.discover_inventory()` at `e2d5acb`, verified today |

**659 + 5 = 664**, and the five are named so the claim is checkable:

```
test_eight_npcs_remain_authorable
test_nine_spatially_distributed_npcs_are_rejected
test_the_format_capacity_and_the_production_capacity_are_distinct
test_the_retention_window_sweep_alone_would_have_accepted_it
test_the_shipped_maps_are_all_within_the_production_capacity
```

**No full gate run has executed all 664.** The honest statement is that 659
were qualified together and 5 were qualified separately — not that 664 have
passed a gate. M1-D.3's own gate will be the first run of the complete
inventory.

---

## 1. The finding that shapes the whole design

**The engine already implements §6's movement model; nothing needs to be
added to express it.**

Both the player and every NPC commit their metatile coordinate **at step
completion**, not at step start:

| | source of truth while stepping | commits where |
|---|---|---|
| player | `player_mt_x/y` + `player_off_x/y`, direction in `player_move_dir` | `advance_step`, when `player_step` hits 0 |
| NPC *i* | `ent_mt_x/y[i]` + `ent_off_x/y[i]`, direction in `ent_dir[i]` | `step_advance`, when `ent_step[i]` hits 0 |

So a moving entity **occupies its source tile for the whole step** and its
destination is derivable:

```
    destination = mt + delta(direction)        while step != 0
```

**`ent_dir` is stable for the duration of a step**, which is what makes this
sound. It is written in exactly three places — `ent_set_state` at spawn,
`npc_activate` at activation, and `behaviour`'s `set_dir` — and `behaviour`
runs **only** on the `idle` branch of `ent_update_all`, i.e. only when
`ent_step` is 0. `anim_advance` writes `ent_pose` and nothing else.

**Answer to §4's question and §6's: yes, a shared occupancy query can be built
from existing entity state, and no additional per-slot storage is needed.**

---

## 2. Proposed collision contract

### 2a. Two separate questions, deliberately

| | asks | answered by |
|---|---|---|
| **Terrain collision** | is this metatile's collision class `COLL_OPEN`? | existing `player_terrain_at` + `mt_collision` |
| **Entity occupancy** | is any solid entity standing on, or moving into, this metatile? | **new** `tile_occupied` |

They stay separate because they fail for different reasons and at different
costs, and because terrain is a property of the map while occupancy is a
property of the frame.

### 2b. `tile_occupied` — the one query

```
    tile_occupied:  tmp4 = metatile X, tmp5 = metatile Y
                    A    = the slot to ignore (ENT_FREE to ignore none)
                    ->   carry SET if occupied or reserved, CLEAR if free
```

It answers for the **player** and for **every active solid NPC slot**:

* occupied if `mt == (tmp4, tmp5)`;
* reserved if `step != 0` **and** `mt + delta(dir) == (tmp4, tmp5)`.

**The ignore-slot argument is load bearing.** An NPC asking "may I enter this
tile?" must not be blocked by itself, and the only way to express that without
duplicating the routine is to pass the asking slot. The player passes
`ENT_FREE`, because the player is never in the entity table.

### 2c. The seven cases §5 names

| case | outcome | why |
|---|---|---|
| player → solid NPC's tile | **refused** | the NPC occupies it |
| solid NPC → player's tile | **refused** | the player occupies it |
| solid NPC → solid NPC's tile | **refused** | the other occupies it |
| two entities → same destination | **the first to decide wins** | the winner's `step != 0` makes its reservation visible to the loser in the same frame |
| two entities exchange positions | **both refused** | each still occupies its source, so neither destination is free. No pass-through, no swap |
| movement toward an entity mid-step | **refused until it completes** | the mover still occupies its source. **Documented consequence:** you cannot follow immediately behind a moving entity; you wait up to 16 frames |
| non-solid NPC | **see §2d** | |

### 2d. Non-solid semantics, defined exactly

A non-solid NPC (`ENT_F_SOLID` clear):

* **does not obstruct** anything — the player and other NPCs walk through it;
* **is not obstructed by** any other *entity* — it walks through them;
* **still obeys terrain collision** in full.

So solidity is a single symmetric property of the entity, read **only** from
`ENT_F_SOLID`. Never inferred from appearance, behaviour class, visibility or
OAM composition, as §5 requires. **Inactive slots never obstruct**: the query
tests `ent_def != ENT_FREE` and `ENT_F_ACTIVE` before anything else, which
also respects noncontiguous occupancy (§9).

---

## 3. Update ordering and same-frame contention

`main_loop` already runs **`player_update` → `npc_tick` → `ent_update_all`**.

That gives a deterministic contention policy for free, and the right one:

1. **The player decides first** and therefore wins any tie for a destination.
   §7 asks that natural player responsiveness be preserved; losing a tile to
   an NPC that had not moved yet would be the opposite.
2. **NPCs decide in ascending slot order** within `ent_update_all`, so an
   earlier slot wins a contested tile. Deterministic and reproducible, and it
   depends on slot order rather than on history.

**No new ordering is introduced.** §6 asks for deterministic same-frame
contention "using the existing update order where practical" — it is
practical, and this is it.

**A reservation is established before any other entity can claim the same
destination**, because the winner's `step` is set inside its own decision,
before control returns to the loop that will ask the next entity.

---

## 4. Where the two hooks go

Both insertion points already have the target metatile in `tmp0`/`tmp1` and an
existing refusal path that does not create a partial step.

### Player — `player_try_step`

```
        sta player_dir              ; already faces the attempt, before any check
        jsr target_metatile         ; tmp0/tmp1 = target
        bcs refuse
        jsr player_can_enter        ; terrain
        bcs refuse
        jsr player_tile_free        ; NEW: entity occupancy          <-- hook
        bcs refuse
        ... commit the step ...
```

§7 is satisfied without touching the surrounding code: `player_dir` is
assigned *before* the checks, so the player already faces a blocked direction;
the `refuse` path already counts `player_blocked` and sets `POSE_STAND`
without starting a step; and `start_step_if_idle` re-attempts **every frame**
while a direction is held, so **continuous held input resumes ordinary
movement the frame the obstruction clears** — no release and re-press.

### NPC — `can_step`

```
    test:   ... existing terrain test on tmp0/tmp1 ...
            jsr npc_tile_free       ; NEW: entity occupancy, ignoring self
            bcs blocked
            clc
            rts
```

`can_step` already computes the target from `ent_dir`, already returns carry
set for "blocked", and `behaviour` already resets the timer and leaves the
entity idle on refusal. So §8's requirements are met by the existing
structure: position and movement state stay coherent, the timer reset is the
**predictable wait policy** (a blocked NPC waits a full `MOVE_STEP_FRAMES * 4`
before retrying rather than retrying every frame), and the phasing is
untouched.

**One §8 point, and it is not a new one.** `behaviour` commits the reversed
facing with `sta ent_dir, x` *before* `jsr can_step`, so a blocked NPC has
already turned and will turn again at the next expiry. **This is existing,
intentional behaviour for terrain blocking** — the code's own comment reads
"blocked: the timer has been reset, so it will try the other way next time",
and every pacer in the shipped maps already relies on it to turn at a wall.

So entity collision does not introduce the alternation; it **increases how
often it happens**, since an NPC can now be blocked by a mover as well as by
terrain. At a 64-frame retry interval that is a slow turn, not the rapid
oscillation §8 asks me to avoid. I propose leaving the order alone — moving
the test before the reversal would change how pacers behave at walls, which is
shipped behaviour — and **measuring the observed turn rate** rather than
assuming it stays slow.

---

## 5. Scratch ownership

No new persistent RAM; the query is computed from existing state and needs
scratch only.

| | owns | why |
|---|---|---|
| `tmp0`, `tmp1` | the **caller's** target metatile | both call sites already hold it here |
| `tmp2`, `tmp3`, `ptr` | `player_terrain_at` | its documented clobber list |
| **`tmp4`, `tmp5`** | **the query's** copy of the tile under test | free at both call sites |
| `tmp6`, `tmp7` | the query's working destination | free at both call sites |
| `cnt1` | the NPC slot index, in `ent_update_all` | existing convention |
| `X` | **clobbered by the query** | callers reload from `cnt1`, which `entity.s` already does throughout |

The query copies `tmp0`/`tmp1` into `tmp4`/`tmp5` so the caller's target
survives. It is a main-thread routine only and touches no `nmi_tmp*`.

---

## 6. Persistent RAM

**Zero new bytes proposed.**

| | |
|---|--:|
| accepted baseline free | **565** |
| reservation margin | **53** |
| proposed additions | **0** |

Everything the contract needs — position, offset, facing, step, flags, the
free-slot marker — already exists. §9's "additional persistent RAM must be
justified by a concrete implementation requirement" is satisfied by not
needing any.

The distinction between stable authored identity (`ent_def`) and runtime slot
index is untouched.

---

## 7. Expected CPU cost — and the risk that needs a decision

### Estimate

One `tile_occupied` call: the player test is a handful of comparisons; each of
the eight slots costs a free-slot test, a flags test, two coordinate
comparisons and, only when `step != 0`, a destination computation. Estimated
**250–350 cycles** per query, dominated by the eight-slot scan.

**Queries happen per movement DECISION, not per frame:**

* the player queries at most once per step — `start_step_if_idle` runs only
  when `player_step` is 0, so walking continuously costs **one query every 16
  frames**, about 20 cycles a frame amortised;
* each NPC queries only when its behaviour timer expires, and the timers are
  phased `slot * 8 + 8`, so decisions are spread across 64 frames.

### The risk, stated plainly

**The accepted production workload measured 4,717 idle cycles — +217 against
the 4,500-cycle reservation — and that is a sampled figure, not a guaranteed
minimum.** A single collision query of ~300 cycles on the wrong frame takes
the worst measured condition **below the reservation**.

The worst realistic frame is one where the player completes a step and
immediately starts another, an NPC's timer expires, and a row crossing lands
on the same frame: **two queries, ~600 cycles**, against +217 of margin.

**So the likely outcome is that collision consumes the remaining
future-system allocation on the busiest map.** §14 directs me to stop for
architectural review with measured evidence if the resource contracts cannot
be met, and I will measure this properly rather than estimate it — but the
architect should know at this checkpoint that the margin is 217 cycles and one
query is of the same order.

**Mitigations available without optimizing anything** (in preference order):

1. **Fewer authored NPCs on the overworld.** It carries 6 of the supported 8
   today and is the only map near the limit; the village measures 21,691 idle.
   This is an authoring change, not an engine one.
2. **Scan only while a decision is pending**, which the design already does.
3. **Early-out on the player test**, which is the common blocker in practice.

I am **not** proposing to optimize the scan itself, and I note that §16
excludes general engine optimization.

---

## 8. Scene initialization and transitions — §10

**The production compiler already prevents most of this**, and the gap is
narrow.

Authored NPCs are already validated for position bounds, walkable terrain and
one-NPC-per-metatile. **What is not yet validated:**

1. an authored NPC on the map's **spawn** tile;
2. an authored NPC on a **transition trigger** or a transition **entry** tile;
3. an authored NPC whose **pacing envelope** can cover an entry tile or a
   trigger, which would intermittently block an essential connection.

(1) and (2) are static and cheap to check. (3) needs the measured pacing
envelope the compiler already uses for its scanline constraint.

**Proposed policy, simple and documented:** the compiler refuses an authored
NPC whose **movement envelope** intersects any spawn tile, transition trigger
or transition entry tile on its map. That prevents both impossible initial
configurations and intermittent obstruction of essential connections, needs no
runtime check, and does not touch the transition service.

**A runtime arrival check is deliberately NOT proposed.** The destination
entry tile is guaranteed clear by the compiler, so there is nothing for the
loader to resolve, and resolving an overlap at runtime would mean moving an
entity — which §6 forbids (no teleporting). The approved twelve-frame fade,
the forced-blank OAM transfer and the runtime destination validation are all
untouched.

---

## 9. Benchmark compatibility — §11, and one decision requested

I inspected all four synthetic layouts before proposing anything.

| layout | instantiated records | collision exposure |
|---|---|---|
| `ent_def_table` (distributed) | 0–7 | all distinct, none on the player's tile |
| `ent_def_crowd` (concentrated) | 0–7 | one row, 2 metatiles apart, **offset 0 deliberately skipped** so nothing starts on the player. All `ANIM`, so **no movement at all** — collision cannot change this fixture |
| `ent_def_sparse` | 0–7 | distinct; `ANIM`/`STILL` only |
| `ent_def_sparse_move` | 0–7 | distinct; **four `PACE`, three `PACE_V`** — this is the fixture whose movement collision can change |

**Records 8–11 of both sparse layouts sit on one tile, offset (30,30).** They
are beyond `ENT_MAX` and never instantiated, so they cannot overlap at
runtime — but they are exactly the "deliberately invalid under normal
production authoring" arrangement §11 anticipates, and they must not be
"fixed".

**`clamp_x`/`clamp_y` can still collapse two records onto one tile** on a
small map: the layouts use offsets as large as ±40 from the spawn, and
clamping pulls everything outside the map to its edge. On the village (16×15)
several records clamp to the same edge.

### The fixture-only policy I propose

**Collision governs MOVEMENT for every entity, including benchmark fixtures.
Initial overlap is never corrected, for anyone.**

* An entity that *spawns* overlapped stays overlapped until it moves away, and
  the movement rules stop it creating *new* overlap.
* The **placement safeguard is compile-time and applies only to authored
  NPCs**, which is where it belongs: synthetic fixtures are not authored
  content and §11 says they may be invalid.
* **No fixture is changed**: no population reduced, no moving entity replaced
  with a stationary one, and the resource and sprite-overload tests keep their
  workloads and their purpose.

**What this costs, and the decision I am asking for.** The moving fixture's
NPCs will sometimes block each other, so their movement — and therefore the
measured per-entity CPU figures and the 36,230-frame stability runs — may
change. `EmulatedEntityMovementCoverage` asserts completed steps in all four
directions and a minimum number of refusals; those expectations are the ones
most likely to move. **I will identify and report the affected benchmarks with
measurements before changing any expected outcome**, as §11 requires, rather
than adjusting them to restore a pass.

If the architect would prefer the fixtures exempted from entity collision
entirely — preserving the historical figures exactly at the cost of the
fixtures no longer exercising the production movement path — that is the
alternative, and it is the decision §11 invites at this checkpoint. **My
recommendation is the policy above**: a fixture that does not use the
production collision path stops measuring the production engine.

---

## 10. What I am not proposing

* No pathfinding, wandering, pursuit, schedules or scripted behaviour (§8,
  §16).
* No new behaviour classifications — `STILL`, `ANIM`, `PACE`, `PACE_V` retained.
* No map-sized occupancy grid; a bounded linear scan of the eight existing
  slots (§9).
* No duplication of entity position state (§9).
* No pixel-level physics, no step cancellation, no teleporting (§6).
* No change to the bounded activation tier, which stays deferred (§3).
* No change to the transition service, the B2 fade or the OAM flush (§10).
* No general engine optimization (§16).

## 11. Questions for the architect

1. **§9's fixture policy** — collision applies to benchmark fixtures as
   proposed, or are they exempted? My recommendation is that it applies.
2. **§7's CPU risk** — the margin is +217 cycles and one query is ~300. If
   measurement confirms collision takes the production workload below the
   reservation, is the preferred response an authoring change (fewer NPCs on
   the overworld) or accepting the consumption? I will bring measured evidence
   either way.
3. **§4's blocked-NPC facing** — `behaviour` commits the reversed facing
   before testing `can_step`, which is **existing shipped behaviour** that
   pacers rely on to turn at walls. Collision makes it fire more often. I
   propose leaving the order alone and measuring the turn rate; the
   alternative changes how every pacer behaves at a wall.

Nothing in §1–§8 requires a decision to proceed. Items 1 and 2 change what I
measure and report; item 3 is a small behavioural choice.
