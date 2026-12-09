# Entity collision

Who may stand where, and who may not. This is the living description of the
M1-D.3 implementation; the pre-implementation proposal and the architect's
approval of it are in `docs/milestones/M1D3_INVESTIGATION.md`, and the
measurements are in `M1D3_REPORT.md`.

Read with `MOVEMENT_AND_COLLISION.md` for terrain collision, which is a
separate question answered separately, `ENTITY_SYSTEM.md` for the slot
arrays, and `NPC_MANAGEMENT.md` for how authored NPCs reach those slots.

---

## 1. Two questions, never merged

| | asks | answered by | cost |
|---|---|---|---|
| **Terrain** | is this metatile's collision class `COLL_OPEN`? | `player_terrain_at` + the `mt_collision` macro | a map lookup |
| **Occupancy** | is a solid entity standing on, or moving into, this metatile? | `tile_occupied`, `src/world/occupancy.s` | a scan of eight slots |

They stay separate because they fail for different reasons — terrain is a
property of the map, occupancy a property of the frame — and because they cost
different amounts. **Both call sites ask terrain first**, so a step into a
wall never pays for the entity scan.

---

## 2. The movement model this rests on

**Nothing was added to express it; the engine already worked this way.**

Both the player (`advance_step`) and every NPC (`step_advance`) commit their
metatile coordinate **at step completion**, not at step start. For the sixteen
frames of a step a mover therefore still reads as standing on the tile it
left, with a pixel offset, and the tile it is heading for is derivable:

```
    destination = metatile + delta(facing)        while step != 0
```

**The facing is stable for the whole step**, which is what makes this sound
rather than merely convenient:

* `ent_dir` is written in exactly three places — `ent_set_state` at spawn,
  `npc_activate` at activation, and `behaviour`'s `set_dir`. `behaviour` runs
  only on `ent_update_all`'s `idle` branch, reached only when `ent_step` is
  zero. `anim_advance` writes `ent_pose` and nothing else.
* The player's equivalent is **`player_move_dir`**, latched once by
  `player_try_step` when the step starts. `player_dir` is what the player is
  *facing* and may change under their thumb mid-step; `player_move_dir` is
  what the step is *doing* and may not. Reading `player_dir` here would be a
  defect.

**So occupancy costs zero additional per-entity RAM.** Position, offset,
facing, step progress and the flags all existed already.

---

## 3. `tile_occupied`

```
    Entry:  tmp4 = metatile X under test
            tmp5 = metatile Y under test
            A    = the asking slot index, or ENT_SELF_PLAYER for the player
    Exit:   carry SET   -> claimed
            carry CLEAR -> free
```

**The caller is excluded**, which is what lets one routine serve both askers:
an NPC must not be blocked by the tile it is standing on itself. The player
has no slot — it is deliberately not in the entity table — so it passes
`ENT_SELF_PLAYER` (`$FE`) and the player test is skipped instead.
**`$FE`, not `$FF`:** `ENT_FREE` is reserved exclusively for an empty slot, and
reusing it would conflate "no slot is excluded" with "the player is excluded".

### What claims a tile

* a solid active entity, or the player, **standing** on it;
* a solid active entity, or the player, with a step in progress whose
  destination is it — a **reservation**, held until the step completes.

### What does not

* **An inactive slot. Never, under any condition.**
* **A non-solid entity**, symmetrically: it obstructs nothing, and nothing
  obstructs it, because a non-solid asker's refusals come only from terrain.

**Solidity is read from `ENT_F_SOLID` and from nothing else** — never inferred
from appearance, behaviour class, visibility or OAM composition.

### Two consequences that fall out for free

**A position exchange is refused in both directions.** Each entity still
occupies its source until its step completes, so neither destination is free.
No pass-through, no swap, and no special case in the code.

**Same-frame contention resolves to whoever decided first**, because the
winner's `ent_step` is set inside its own decision and its reservation is
therefore already visible to the loser in the same frame.

---

## 4. Ordering, and why none was added

`main_loop` already ran **`player_update` → `npc_tick` → `ent_update_all`**,
and that is the whole contention policy:

1. **The player decides first** and so wins a contested tile. Losing one to an
   NPC that had not moved yet would be the opposite of responsive.
2. **NPCs decide in ascending slot order** inside `ent_update_all`, so an
   earlier slot wins. Deterministic, reproducible, and dependent on slot order
   rather than on history.

**A tile released during NPC processing becomes available to the player on the
following frame.** That is accepted behaviour and does not justify reordering.

**The scan inside `tile_occupied` runs descending** (`dex`/`bpl`, which is
cheaper than an ascending compare). That is not a contention policy: the query
is a pure predicate and its answer does not depend on the order slots are
examined.

---

## 5. The two hooks

### `player_try_step`

```
        sta player_dir              ; faces the attempt, before any check
        jsr target_metatile         ; tmp0/tmp1 = target, or C set
        bcs refuse
        jsr player_can_enter        ; terrain
        bcs refuse
        jsr player_tile_free        ; occupancy
        bcs refuse (counting occ_player_blk)
```

The refusal joins the one that already existed, and that is the point:

* **`player_dir` is assigned before any check**, so the player turns to face
  a direction it cannot walk in — the acknowledgement that the press was seen.
* **No partial step is created.** `player_step` and both offsets stay zero.
* **Held input resumes automatically.** `start_step_if_idle` re-enters
  `player_try_step` on *every* idle frame while a direction is held, so
  movement restarts on the frame the tile is released with no need to release
  and re-press. It also means a blocked player **re-queries every frame**
  rather than once per sixteen — see §7.

### `can_step`

The NPC analogue, asked after the same terrain test. A refusal reuses the
existing `blocked` exit, which is what keeps the entity coherent: `behaviour`
has already committed the reversed facing and reset the timer by then, so the
NPC stands still and tries the other way at the next expiry — exactly what a
terrain refusal has always done.

**No step already in progress is ever cancelled.** `can_step` is reached only
from the `idle` branch.

---

## 6. Blocked NPCs, and an honest limit on the pacing envelope

**The facing reversal before `can_step` is pre-existing, intentional
behaviour**, and the code says so: "blocked: the timer has been reset, so it
will try the other way next time". Every pacer in the shipped maps relies on
it to turn at a wall. Collision does not introduce the alternation; it makes
it happen more often, at the existing 64-frame retry interval.

**But alternation does not bound displacement once steps can be refused, and
this is stated here because it is easy to assume otherwise.** The attempted
direction alternates whether or not the step succeeds. A refused attempt
leaves the position unchanged while the direction still flips, so the pair of
attempts that would have cancelled out instead nets one metatile: **a refusal
shifts the oscillation window rather than pausing it.**

`PACE_ENVELOPE_METATILES` (3) is the measured excursion of a pacer left to
itself. It is **not** a proof of displacement under blocking: measured, a
pacer's excursion grew from 1 to 2 with the player oscillating across its
range, and it stayed inside 3 only because it ran out of map and was
**pinned** against column 0 — no legal step either way until the player
moved.

**So the compiler bounds a pacer by TERRAIN instead.** `can_step` tests
terrain before anything else, so a pacer can never cross a metatile whose
collision class is not open: its reachable set along its axis is the maximal
contiguous open run containing its authored tile. That is static and sound.
`_npc_envelope` derives it and **requires the map and tileset** — it raises
rather than guess, because a silent fallback to a radius is how the unsound
bound would come back. §8.

---

## 7. What it costs

Queries are paid **per movement decision, not per frame**:

* the player queries when `player_step` is 0, so **walking continuously costs
  one query per sixteen frames** — but **a blocked player holding the
  direction queries every frame**, because the step never starts;
* each NPC queries only when its behaviour timer expires, and the timers are
  phased `slot * 8 + 8`, so decisions spread across 64 frames.

| measured | cycles |
|---|--:|
| one call, minimum (early-out on the player) | 71 |
| one call, mean | 292 |
| **one call, worst** | **387** |
| worst total in any one frame (2 calls) | 693 |

**Collision costs 11 cycles on the frame that binds the budget**, and
320–390 on a walking frame. Those are not in tension: the binding frame is a
row-streaming frame with the player **mid-step**, so no decision is made and
no query runs. The cost lands on frames with 7,000+ cycles of idle.

Per-routine attribution comes from `tools/measure_collision.py`; **any
headroom or capacity claim comes from `tools/frame_budget.py`**, which
charges every cycle including the NMI. The baseline comparison, the figures
above and the unexplained disagreement with M1-D.2's published +217 are all
in `M1D3_REPORT.md` §3.

---

## 8. Authoring protection

The asset compiler refuses a population that could obstruct an essential tile
or disconnect an essential route — `_validate_npc_placement` in
`tools/gen_world_assets.py`. **Protected tiles** are the player's spawn, every
transition trigger on the map, and every destination entry tile, which belongs
to this map but is authored in whichever map points here.

| hazard | who causes it | outcome |
|---|---|---|
| **A `still`/`anim` solid NPC on a protected tile** | it never moves, so the tile is dead for the life of the scene | **refused** |
| **A solid pacer whose TERRAIN SEGMENT contains a protected tile** | it could be standing anywhere in that segment, including pinned there | **refused** |
| **Solid NPCs cutting the only route between protected tiles** | segments included | **refused** |
| **A non-solid NPC exactly on a protected tile** | it obstructs nothing, but the player would walk through a figure standing in the doorway | **refused for presentation**, with a different message, explicitly *not* as an obstruction |

**A PACER IS NOT ASSUMED TO VACATE.** Every tile of a solid pacer's terrain
segment counts as possibly occupied, for essential-tile protection and for
route connectivity alike. Connectivity removes the **union** of all solid
NPCs' segments, which is both simpler and sounder than removing one tile at a
time: a single pacer in a one-wide corridor blocks it wherever it sits, and
the union also covers two pacers pinned at once.

**Scanline coverage counts every rendered NPC, non-solid included**, and a
`pace_v` NPC's band is its whole terrain-reachable column run — a long run can
contend for scanlines a radius-based band never reached. A `pace_h` NPC never
changes row, so its band stays 16 scanlines however long its segment.

**No runtime arrival check exists and none is wanted.** The compiler
guarantees the entry tile is clear, so there is nothing for the loader to
resolve — and resolving an overlap at runtime would mean moving an entity,
which the approved contract forbids. The transition service, the twelve-frame
B2 fade and the forced-blank OAM flush are untouched.

---

## 9. Instrumentation

Six 16-bit saturating counters, because the production ROM has **no text
renderer**: a figure a test must read has to be a named variable the Mesen
symbol profile exports.

| | counts |
|---|---|
| `occ_queries` | every call |
| `occ_src_refuse` | refused because an entity stands on the tile |
| `occ_dst_refuse` | refused because a mover reserved it |
| `occ_mover_seen` | queries that **examined** at least one step in progress — not queries in which one exists, since a source refusal exits before reaching later slots |
| `occ_player_blk` | player steps refused by occupancy **alone** |
| `occ_npc_blk` | NPC decisions refused by occupancy **alone** |

**`occ_player_blk` is deliberately not `player_blocked`.** That counter has
always included terrain refusals, and conflating the two would make walking
into a wall indistinguishable from walking into an NPC.

They **saturate at `$FFFF` rather than wrapping**: a wrapped counter reports a
small number and reads like a quiet run, which is the dangerous failure.

---

## 10. What this is not

* **No pathfinding, wandering, pursuit, schedules or scripted behaviour.**
* **No new behaviour classifications** — `STILL`, `ANIM`, `PACE`, `PACE_V`
  are retained unchanged.
* **No occupancy grid.** A bounded linear scan of the eight existing slots; no
  map-sized allocation, which the assignment forbids.
* **No duplicated position state.** Everything is derived from the slot arrays.
* **No pixel-level physics**, no step cancellation, no teleporting.
* **No interaction, dialogue or dispatch.** `interact` is still carried and
  ignored.
* **No change** to the bounded activation tier (still deferred), the approved
  B2 fade, movement speed, the camera architecture, `Q_BUDGET_WORLD` or the
  sprite publication contract.
