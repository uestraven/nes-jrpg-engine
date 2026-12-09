# Production NPC management

How NPCs get from authored resource data into entity slots and onto the
screen. This is the living description of the M1-D.2 implementation; the
pre-implementation proposal and the decisions behind it are in
`docs/milestones/M1D2_INVESTIGATION.md`.

Read with `ENTITY_SYSTEM.md` for the slot arrays and the behaviour cache,
`METASPRITE_RENDERER.md` for composition and clipping, and
`MAP_TRANSITIONS.md` for the scene-load lifecycle this hooks into.

---

## 1. What is authored, and what is not

An NPC is **map-authored resource data**. The game author edits a map's JSON
and rebuilds; no assembly is involved.

```json
"npcs": [
  { "name": "elder", "at": [3, 1], "facing": "down",
    "behaviour": "still", "flags": ["solid"], "interact": 1 }
]
```

**Not authored, and deliberately so:** pathfinding, dialogue, interaction
dispatch, quests, scripts or any persistent state. **`interact` is no longer ignored.** M1-D.4 resolves it on a deliberate A
press and publishes it for a future gameplay system; **zero is the reserved
no-interaction value**, and references are deliberately not unique. See
`INTERACTION.md`. What is still absent is anything that *interprets* a
reference — no dialogue, scripts, shops or quests.

**`solid` became load bearing in M1-D.3.** It was carried and unread before
that. It is now the *only* input to whether an NPC obstructs movement —
never appearance, behaviour class, visibility or OAM composition — and the
semantics are symmetric: a non-solid NPC obstructs no entity and is obstructed
by none, while still obeying terrain collision. See `ENTITY_COLLISION.md`.

**`name` is a build-time convenience.** It must be unique within its map and
is resolved away by the compiler: nothing in the ROM knows it.

---

## 2. The data format

Map format **4**. The header is **23 bytes** — format 3's 20 plus a two-byte
NPC list pointer at offset 20 and a count at 22. `MAP_HEADER_BYTES` has one
authoritative definition, in `tools/gen_world_assets.py`, and is emitted into
`world_defs.inc`; `world.inc` deliberately does not declare it.

An NPC record is **7 bytes**, one field each, no bit packing:

| offset | field |
|--:|---|
| 0 | metatile X, **absolute** |
| 1 | metatile Y, **absolute** |
| 2 | initial facing, `DIR_*` |
| 3 | appearance — frame-set index |
| 4 | behaviour, `ENT_BEH_*` |
| 5 | persistent `ENT_F_*` flags |
| 6 | interaction id — reserved, unused |

**Absolute placement is why this is a separate record type from
`ENT_DEF_*`.** The benchmark's six-byte record stores a *signed offset from
the map's spawn*, so one synthetic population can follow the selector onto any
map. Production NPCs belong to one map at one place. A single field meaning
"absolute" to one consumer and "offset from spawn" to another would be worse
than two record types, so both formats exist and each has one definition.
`world.inc` carries build-time assertions that the runtime's `NPC_BYTES` and
`ENT_MAX` match the compiler's.

Limits: **32 records per map** (`MAX_NPCS_PER_MAP`), **8 active slots**
(`ENT_MAX`). A map may define more than it can instantiate; see §4.

---

## 3. Identity

| | |
|---|---|
| **Authored identity** | the record's index in its map's list, `0..count-1` |
| **Runtime slot** | `0..ENT_MAX-1`, temporary, reused freely |
| **The binding** | `ent_def[slot]` = authored identity; `ENT_FREE` ($FF) = empty |

`ent_def` existed before this milestone but was written and never read —
008-C.2's behaviour cache removed the need to re-reach the ROM record. It now
*means* something, at **zero RAM cost**, and that is what makes "is this NPC
already instantiated?" answerable without a second table.

**Stability has a boundary worth stating.** An identity is stable within one
compiled resource revision and across activation, deactivation and slot
reuse. It is **not** stable across re-authoring: inserting an NPC earlier in a
map's list renumbers everything after it. Nothing here persists an identity
across a build, so that is sufficient — but a future feature that remembers an
NPC must not assume the index survives editing.

`ENT_FREE` is reserved exclusively for an unoccupied slot and is never a valid
identity.

---

## 3a. Five capacities, which are five different numbers

The final architectural review asks that these be kept apart, because they
constrain different things and the smallest of them is not the interesting
one.

| | value | what it limits | enforced by |
|---|--:|---|---|
| **Supported production capacity** | **8 per map** | how many NPCs a map may author at all. The supported policy instantiates every one for the life of the scene | the asset compiler, **refuses the build** |
| **Runtime slot table** | **8** | how many NPCs can be active at once. Equal to the above by construction, which is what makes instantiate-all total | `ENT_MAX`; `world.inc` asserts it equals the compiler's |
| **Format representational capacity** | **32 per map** | how many records the resource can express and the runtime can bound a scan over | `MAX_NPCS_PER_MAP`; the runtime clamps a corrupt count to it |
| **Hardware scanline capacity** | **3 NPC bands** | how many NPC metasprites may *overlap one scanline*. Not a cap on the rendered population — the hardware draws more when their bands do not overlap | the asset compiler |
| **Sampled CPU qualification** | **+217 cycles** | what remains of the 4,500-cycle future-system reservation on the busiest measured condition | measurement, **not a guarantee** |

**The first two are equal on purpose and the third is deliberately larger.**
Capping the format at eight would force a format change to qualify bounded
activation later; letting the production safeguard drift up to the format's
limit would let an author reach the unqualified tier by accident.

**The +217 figure is a sampled result, not an exhaustive worst case.** Seven
routed conditions on the busiest map; M1-D.0's fourth acceptance condition
applies, and the Mesen traversal has already found a frame that
`frame_budget`'s conditions did not.

---

## 4. Activation

Two tiers, chosen per map by its authored count. The cheap one is the common
one.

### Tier 1 — the population fits the table

Every NPC is instantiated during `load_scene` and **never deactivated**.
`npc_tick` returns on its first branch, so there is **no per-frame activation
work at all**. This covers the village, both interiors and the overworld.

### Tier 2 — EXPERIMENTAL AND NOT PRODUCTION QUALIFIED

**This tier cannot be reached by authored content.** The asset compiler
refuses any map authoring more than `NPC_MAX_ACTIVE` NPCs, with an error
explaining why. What follows describes an implementation that is preserved
for potential future use, not a supported feature.

**Why it is deferred** (assignment 010's final review §1, and
`M1D2_REPORT.md` §6): it misses frame deadlines during row streaming — 124
cycles of idle and two missed deadlines measured on the only kind of map that
can need it. `npc_tick` costs 1,175 mean and 1,414 worst there. It cannot
avoid a scrolling map, because a map inside the viewport has every NPC
permanently eligible and the capacity check correctly refuses more
definitions than slots. A scan cadence is not a fix: it cuts the mean and
leaves the worst frame unchanged.

**Bounded activation is deferred from the current NES project scope.** The
coordinate hoist is explicitly **not** authorised, and no further activation
optimization is to be investigated.

The experimental implementation, its measurements and its negative controls
are retained deliberately. `validate_npcs(..., allow_bounded=True)` is the
isolated development path that still exercises the retention-window
validation; nothing in the build uses it.

#### How it worked, for the record

`npc_tick` maintains a bounded window each frame:

| | boundary |
|---|---|
| **Activate** | the NPC's metatile is within the viewport **+ 2 metatiles** |
| **Retain** | until it is outside the viewport **+ 4 metatiles** |

**The two margins differ deliberately.** With one boundary a camera resting on
it would activate and deactivate the same NPC on alternate frames; two
metatiles of hysteresis is 32 pixels, which at one pixel per frame is 32
frames of camera travel. `world.inc` asserts at build time that the retention
margin is the wider of the two.

`npc_tick` **releases before it acquires**, so a camera moving steadily does
not refuse an NPC merely because the slot it needs has not been freed yet.

### Overflow is deterministic, and should never happen

Eligible definitions are considered in **ascending authored identity** and
take only **free** slots. **Nothing is ever evicted** — an already-active NPC
keeps its slot, in particular a visible one — because there is no eviction
path in the code at all. An eligible NPC that finds no free slot is not
activated and increments the saturating `npc_refused`.

`npc_refused` is a **diagnostic backstop, not an operating mode**: the asset
compiler rejects any map where more definitions can be inside the *retention*
window than there are slots, for any camera position. A non-zero counter in
authored content is a defect.

---

## 5. What deactivation discards

**Everything.** Position, animation pose, walk phase, step progress and
behaviour timer are all dropped when a slot is freed. Returning
re-instantiates the NPC **from its authored definition**, at its authored
metatile and facing.

**So a pacing NPC appears to return home if you walk away and come back.**
That is a real, visible consequence, stated here rather than hidden: there is
**no off-screen simulation** and no persistent NPC state. Tier-1 maps never
deactivate, which is another reason to prefer a population that fits.

---

## 6. Slot integrity

* **Every required field is initialized on activation**, including on reuse: a
  slot that kept a previous NPC's pose, walk phase or timer would animate
  wrongly or move on a stale schedule.
* **`ent_beh` is written explicitly from the record.** 008-C.2's third
  acceptance condition: the cache has one initialization point, no
  invalidation point and no runtime check, so a missed write is permanent and
  silent. `npc_activate` is that point for a production NPC.
* **Phased scheduling is preserved.** `ent_timer = slot * 8 + 8`, applied at
  every activation. M1-D.0's second condition is that eight synchronized
  movement decisions during row streaming overrun the frame by 567 cycles;
  phasing by slot index means a batch of NPCs activating together as the
  camera enters a populated region get phases 8, 16, 24 … and decide across 64
  frames instead of on one.
* **Duplicates are impossible**: `npc_activate` asks `npc_slot_of` whether the
  identity is already present and does nothing if it is.
* **No OAM is left behind.** `ms_end` parks every entry the frame did not
  claim, so a slot that stops being drawn is cleaned by the existing
  publication handshake. There is no sprite cleanup in the NPC code.

### `ent_count` is a population count, and nothing iterates on it

This matters enough to state plainly. `ent_update_all` and `ent_draw_all`
**iterate the whole table** and skip unoccupied slots with the `ENT_F_ACTIVE`
test they already performed.

They used to loop while `cnt1 < ent_count`, which was correct only because
spawning filled slots contiguously and nothing ever deactivated — so
`ent_count` was an occupied-prefix extent that happened to equal the
population. Once activation frees slots the two meanings diverge: deactivate
slot 0 of eight and a prefix bound scans 0..6, leaving the NPC in slot 7 never
updated and never drawn. **It would freeze, then vanish.**

Compaction was rejected: moving an NPC between slots would change its runtime
slot, churn OAM assignment and complicate every duplicate-instance and
stale-sprite argument, for no benefit at a table of eight. Noncontiguous
occupancy is normal and is exercised — 255 frames of it in one walk of the
bounded map.

---

## 7. Compiler validation

**The production safeguard comes first.** A map authoring more than
`NPC_MAX_ACTIVE` NPCs is refused with an author-facing error that names the
limit, explains that the supported policy instantiates everything, says that
a larger population would need the unqualified bounded tier, points at
`M1D2_REPORT.md` §6, and states how many NPCs to remove. **It is a refusal,
not a truncation** — a map silently missing NPCs its author wrote down would
be worse than a failed build.


Every one of these is a **build failure**, and §6 of the assignment forbids
silently truncating an authored population:

* a duplicate authored identity within a map;
* an unknown appearance reference;
* a behaviour the runtime does not implement;
* an invalid facing;
* a position outside the map;
* a position on unwalkable terrain — the NPC would be stranded, the same
  failure a bad spawn causes;
* two NPCs on one metatile, which overlap exactly;
* an unsupported flag — `ACTIVE`, `VISIBLE` and `DRAWN` are runtime bits the
  engine owns per frame and are not authorable;
* **a solid stationary NPC on the spawn tile, a transition trigger or a
  destination entry tile** — it would block that tile for the life of the
  scene (M1-D.3);
* **a solid pacer whose TERRAIN-REACHABLE SEGMENT contains one of those
  tiles** — a pacer is **not** assumed to vacate: a refused step shifts its
  oscillation window, and a pacer pinned between the player and a wall has no
  legal step either way. The segment is the maximal contiguous open run along
  its movement axis, **not** the authored tile widened by
  `PACE_ENVELOPE_METATILES`, which is a measured excursion and bounds nothing
  once steps can be refused;
* **solid NPCs that cut the only route between those tiles**, pacer segments
  included;
* **a non-solid NPC exactly on one of those tiles** — refused as a
  presentation defect, explicitly *not* as an obstruction, because a
  non-solid NPC obstructs nothing;
* a malformed field or encoding, including a misspelled field name;
* more records than the format supports.

### The two production authoring constraints

**Capacity.** For every camera position the map admits, the number of
definitions whose movement envelope intersects the **retention** window must
not exceed `ENT_MAX`. The retention margin is used, not the activation one,
because a retained NPC lingers out to the wider boundary — counting only what
is newly eligible would under-count exactly the case that overflows.

**Scanline coverage.** No more than **three** NPC metasprite bands may cover
one scanline, and **every rendered NPC counts, non-solid ones included** — a
non-solid NPC obstructs nothing but is drawn exactly like a solid one. A
`pace_v` NPC's band is its whole terrain-reachable column run; a `pace_h`
NPC's stays 16 scanlines, because it never changes row. A 16×16 metasprite puts two sprites on each of its sixteen
scanlines, so four metasprites reach the hardware's eight-per-scanline limit —
**and the player is one of them.**

This is a constraint on *scanline coverage*, **not** a cap on the total
rendered population: the hardware renders more than three NPCs happily when
their bands do not overlap.

### The pacing envelope is measured, and it is NOT a displacement bound

**`PACE_ENVELOPE_METATILES` no longer bounds anything in the authoring
checks.** M1-D.3 measured a pacer's excursion growing from 1 to 2 metatiles
under sustained blocking, and the three-metatile figure survived only because
that pacer ran out of map. A pacer's reachable set is now derived from
terrain — see `ENTITY_COLLISION.md` §8 — and `_npc_envelope` raises rather
than fall back to the radius.

The constant is retained for the historical record and for the scanline
comparison in the tests. What follows describes how it was measured and why
the first estimate of it was wrong; it is not a bound.

A pacer's band was its authored row widened by `PACE_ENVELOPE_METATILES` (3).

That constant exists because the first estimate was wrong. The pacing timer is
`MOVE_STEP_FRAMES * 4` = 64 frames, which read as four metatiles of travel at
one pixel per frame. **It is not.** `behaviour` runs only for an *idle*
entity, so the timer is an idle **wait between single steps**: on expiry the
entity reverses and starts **one** step, and the direction strictly alternates,
so a pacer oscillates locally. Measured excursion over 24,000 frames is **2
metatiles**, stable against a 6,000-frame sample; the constant is set one
above it. The behaviour routine was not changed to match the wrong reading.

---

## 8. Cost

`npc_tick` costs nothing on a tier-1 map — one branch. On a tier-2 map it
scans the slot table and the definition list once per frame. Current measured
figures are in `M1D2_REPORT.md`; headroom claims come from
`tools/frame_budget.py`, which charges every cycle including the NMI, never
from per-routine attribution.

---

## 9. What this is not

* **No spatial index, entity streaming or scheduler.** A linear scan of at
  most 32 definitions, once per frame, on one map.
* **No off-screen simulation and no persistence** — §5.
* **No behaviour beyond the four classifications that already existed.**
* **No dialogue, shop, quest, script, pathfinding or combat.** Still
  excluded. **Interaction DISPATCH exists** as of M1-D.4 —
  `INTERACTION.md` — but nothing interprets a reference.
* **Collision is no longer absent** — M1-D.3 added it, and it is described in
  `ENTITY_COLLISION.md` rather than here. What belongs here is that the
  compiler now also refuses a population that could obstruct a spawn tile, a
  transition trigger, a destination entry tile or the only route between
  them; see §7.
* **No claim that eight active NPCs render without flicker.** Eight is an
  *activation* capacity; three overlapping bands is the rendering limit.
