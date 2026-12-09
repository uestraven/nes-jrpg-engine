# M1-D.2 — production NPC management: pre-implementation investigation

Assignment 010 §4. **This is the architectural review checkpoint**: the
proposed resource layout, activation policy, identity model and expected RAM
consumption, reported before any substantial runtime change.

Accepted baseline `0102d85`, branch `m1d-npc-management`.

---

## 1. What already exists, and what can be kept

I inspected every component §4 names. The result is better than I expected:
**most of the entity system is already the production system**, and the parts
that are not are narrowly identifiable.

| Component | State | Verdict |
|---|---|---|
| Runtime parallel arrays (12 of them, `ENT_MAX` each) | `ent_def`, `ent_mt_x/y`, `ent_off_x/y`, `ent_dir`, `ent_step`, `ent_pose`, `ent_walk`, `ent_flags`, `ent_timer`, `ent_beh` | **keep unchanged** |
| Behaviour cache | `ent_beh`, initialized at spawn beside the `ENT_DEF_FLAGS` read | **keep**, and keep its one-initialization-point contract |
| Behaviour classifications | `STILL`, `ANIM`, `PACE` (horizontal), `PACE_V` (vertical) | **keep**, all four are "already-supported" per §13 |
| Entity flags | `ENT_F_ACTIVE/SOLID/VISIBLE/DRAWN` — bits 7..4 | **keep**; bits 3..0 are unused |
| Movement, collision, `can_step` | shared with the player | **keep unchanged** (§16 forbids collision changes) |
| Metasprite renderer, player-first priority, clipping | `ms_begin`/`player_draw`/`ent_draw_all`/`ms_end`, `oam_dirty` | **keep unchanged** (§11) |
| Camera, streaming, transitions, the B2 fade, the forced-blank OAM flush | M1-C / M1-D.1 | **keep unchanged** (§10) |
| Map compiler, format 3, `validate_transitions` | `tools/gen_world_assets.py` | **extend**, same shape |

### What must change

1. **The definition tables are hand-written assembly.** Four layout tables —
   `ent_def_table`, `ent_def_crowd`, `ent_def_sparse`, `ent_def_sparse_move` —
   live in `src/world/entity.s` as `.byte` literals. §2 requires NPCs be
   defined "through resource data rather than map-specific assembly code".
2. **Placement is spawn-relative.** Every record's X and Y are *signed offsets
   from the map's spawn metatile*, clamped at spawn. §5 requires absolute
   map-local placement.
3. **Population is selected by a benchmark state, not by the map.**
   `ent_set_state` reads `ent_state` (0..9) and `ent_bench_counts`
   `{0,2,4,6,8,12,8,12,8,8}`. The same synthetic population follows the player
   onto whatever map the selector is on.
4. **There is no NPC identity.** `ent_def` is written at spawn — "the
   benchmark is the slot index" — and **never read again**, because 008-C.2's
   cache removed the need to re-reach the ROM record. It is currently
   write-only metadata.
5. **The map format has no NPC list.** Format 3's header is 20 bytes and fully
   occupied, ending at `MAP_OFF_TRANS_COUNT = 18`.

---

## 2. The decisive constraint: internal RAM

§12 preserves the 512-byte reservation. The current build leaves **522 bytes
free — a 10-byte margin.** There are **12 parallel arrays**, so each slot
costs 12 bytes of RAM.

| configuration | arrays freed | new state | free | reservation |
|---|--:|--:|--:|---|
| `ENT_MAX = 12`, + one per-slot identity byte | 0 | −15 | **507** | **BREACHED** |
| `ENT_MAX = 12`, no per-slot addition | 0 | −4 | **518** | held, 6-byte margin |
| **`ENT_MAX = 8`, no per-slot addition** | **+48** | **−4** | **566** | **held, 54-byte margin** |

**A single new per-slot byte at twelve slots breaks the reservation.** That is
not a preference; it is arithmetic, and it independently confirms §12's
provisional eight-slot configuration rather than merely accepting it.

The 48-byte saving §12 projects is confirmed exactly: 12 arrays × 4 slots.

**Recommendation: `ENT_MAX = 8`.** It also costs nothing in capability,
because eight *active* slots already exceed what can be *rendered* — see §5.

---

## 3. Identity model

**`ent_def` becomes the identity, at zero RAM cost.**

| | |
|---|---|
| **Authored identity** | the NPC's **index within its map's NPC list**, 0..count−1. Stable, map-local, assigned by the compiler in authored order |
| **Runtime slot** | an index 0..`ENT_MAX`−1, temporary, reused freely |
| **The binding** | `ent_def[slot]` = authored identity; `ENT_FREE` ($FF) = empty slot |

This satisfies §9's "ensure `ent_def` refers to the correct authored
definition" by making the field *mean* something for the first time, and §5's
requirement to distinguish an authored NPC from its temporary slot. No new
per-slot byte, and no NPC definition table is duplicated in RAM (§5).

An authored identity is unique within a map and is **not** unique across maps;
nothing in this milestone needs a global identity, and inventing one would
imply the persistence §8 says not to imply.

---

## 4. Proposed resource layout

### 4a. Map format 4

The format-3 header is full, so the NPC list needs three more bytes, versioned
properly with **one authoritative definition** — the generator's own
constants, emitted into `world_defs.inc`, exactly as `MAP_HEADER_BYTES`
already is after the sixth duplicated-constant defect.

| offset | bytes | field |
|--:|--:|---|
| 20 | 2 | `MAP_OFF_NPC_PTR` — pointer to this map's NPC list |
| 22 | 1 | `MAP_OFF_NPC_COUNT` — how many records; 0 = none |

Header grows 20 → **23 bytes**. Format version **3 → 4**.
`HostHarnessFormatVersion` already compares the Mesen harness's literal
against the config, so the version bump cannot go stale silently this time.

### 4b. The NPC record — 7 bytes

| offset | field | notes |
|--:|---|---|
| 0 | `NPC_OFF_MT_X` | **absolute** map-local metatile X |
| 1 | `NPC_OFF_MT_Y` | **absolute** map-local metatile Y |
| 2 | `NPC_OFF_DIR` | initial facing, `DIR_*` |
| 3 | `NPC_OFF_FRAMES` | appearance — index of the frame set |
| 4 | `NPC_OFF_BEH` | behaviour classification, `ENT_BEH_*` |
| 5 | `NPC_OFF_FLAGS` | persistent `ENT_F_*` bits |
| 6 | `NPC_OFF_INTERACT` | reserved interaction reference, unused this milestone |

**A separate record type from `ENT_DEF_*`, deliberately.** Two options were
considered:

* *One 7-byte record for both*, adding facing to the four benchmark tables.
  Rejected: X and Y would mean *absolute* to one consumer and *signed offset
  from spawn* to the other. A single field with two meanings is worse than two
  record types, and this project has already paid for a field whose meaning
  drifted.
* *Pack facing into the free low bits of the flags byte*, keeping 6 bytes.
  Rejected: the transition record explicitly refused the same packing, ROM is
  at 14,638 bytes of 512 KiB, and a 7th byte costs about fifty bytes across
  the whole demonstration. Legibility wins at that price.

So `ENT_DEF_*` (6 bytes, spawn-relative) stays exactly as it is and remains
the **qualification fixture** format; `NPC_OFF_*` (7 bytes, absolute) is the
**production** format. Each has one authoritative definition.

### 4c. Authoring, per map JSON

```json
"npcs": [
  { "at": [6, 9], "facing": "down", "appearance": "villager",
    "behaviour": "still", "flags": ["solid"], "interact": 0 }
]
```

---

## 5. Native sprite limits — and why eight slots costs nothing

Two different ceilings, which §11 requires be distinguished:

| | |
|---|---|
| **Software OAM capacity** | 64 entries ÷ 4 per metasprite = **16 metasprites**. At 8 NPCs + the player that is 36 of 64 entries — OAM is **not** the binding constraint |
| **NES hardware, 8 sprites per scanline** | a 16×16 metasprite contributes **2 sprites to each of its 16 scanlines**, so at most **4 metasprites may overlap any scanline** — and the player is one of them |

**Three rendered NPCs is the binding limit**, unchanged from M1-D.0, and it is
a *rendering* limit rather than an activation one. Eight active slots is
therefore already generous: the extra five exist to let NPCs be instantiated
before they are visible, not to be drawn at once.

**I will not claim eight active NPCs render without flicker.** They do not,
and §11 forbids saying otherwise.

### The authoring constraint this implies — §6's "production authoring constraints"

The compiler should refuse an authored map that can put more than three NPC
metasprites on one scanline. Conservatively, per NPC:

| behaviour | vertical scanline span |
|---|---|
| `STILL`, `ANIM`, `PACE` (horizontal — Y never changes) | `y*16 … y*16+15` (16 lines) |
| `PACE_V` | `y*16−64 … y*16+79` — a pace leg is `MOVE_STEP_FRAMES * 4` = 64 frames at 1 px/frame = **4 metatiles** each way |

Then: **no scanline may be covered by more than 3 NPC spans.** The player adds
the fourth wherever it stands.

This makes a vertical pacer expensive — it reserves a 144-scanline band — and
that is useful authoring guidance rather than a defect. It also directly
serves §7's "do not silently permit authored configurations that cause
ordinary visible NPCs to disappear".

---

## 6. Proposed activation policy

§7 asks for the simplest policy that supports the demonstration, and §7
forbids spatial indexing or generalized streaming without demonstrated need.
**Two tiers, chosen by the authored count:**

### Tier 1 — small maps: instantiate everything at scene load

If a map's authored NPC count ≤ `ENT_MAX`, every NPC is instantiated during
`load_scene` and never deactivated. **No activation logic runs at all**, no
per-frame visibility churn, zero steady-state cost. This covers the village,
both interiors and the storeroom, which is most of the demonstration.

### Tier 2 — large maps: a bounded activation window with hysteresis

For a map whose authored count exceeds `ENT_MAX` (the overworld / expanse case
§13 asks to demonstrate), activation is by metatile distance from the camera,
evaluated against the viewport rather than a radius:

| | boundary | why |
|---|---|---|
| **Activate** | NPC's metatile within the viewport **+ 2 metatiles** | instantiated *before* it becomes visible, per §8 |
| **Retain** | until outside the viewport **+ 4 metatiles** | hysteresis of 2 metatiles = 32 px = 32 frames of travel at 1 px/frame, so the boundary cannot be oscillated by ordinary camera movement |

The two boundaries differing is the whole point: a single boundary would churn
a slot every frame while the camera hovered on it.

### Deterministic overflow

Eligible definitions are considered in **ascending authored identity**, and
the first `ENT_MAX` win. That is deterministic and reproducible rather than
dependent on scan order or slot history. An eligible NPC that finds no free
slot increments a saturating `npc_refused` counter — one byte — so the
condition is observable rather than silent, and a test can require it to be
zero for every authored map.

**And the compiler enforces that it cannot happen in authored content:** §6's
validation will reject a map where more than `ENT_MAX` definitions can be
simultaneously eligible for any camera position. `npc_refused` is then a
runtime backstop, not a normal operating mode.

---

## 7. Activation and deactivation semantics — §8

**A deactivated NPC keeps nothing.** When a slot is freed, its runtime
position, animation pose, walk phase, step progress and behaviour timer are
discarded. When the NPC becomes eligible again it is re-instantiated **from
its authored definition** — back at its authored metatile and facing.

**This means a pacing NPC appears to "return home" if you walk away and come
back.** That is a real, visible consequence and it is documented here rather
than hidden: there is **no off-screen simulation** and no persistent NPC
state, which §8 and §16 both exclude. §8 explicitly accepts "a simple
documented lifecycle" for this milestone.

Tier 1 maps never deactivate, so this is invisible there — which is another
reason to prefer instantiate-all wherever the population fits.

---

## 8. Expected RAM consumption

| | bytes |
|---|--:|
| `ENT_MAX` 12 → 8, across 12 parallel arrays | **+48** |
| `npc_ptr` (zero page) | −2 |
| `npc_count` (zero page) | −1 |
| `npc_refused` | −1 |
| per-slot additions | **0** — `ent_def` carries the identity |
| **projected free** | **566** |
| reservation | 512 — **held with a 54-byte margin** |

Against today's 522 free with a 10-byte margin, this is a **net improvement in
headroom**, which is worth stating plainly: the milestone that adds a feature
also repays the reservation.

These are **projections**, not measured results — the same caution §12 applies
to its own 48-byte figure. `tools/resource_report.py` reads the linker map and
will report the actual allocation once linked.

---

## 9. Benchmark coverage — the one real trade

`ENT_MAX = 8` means the two twelve-NPC benchmark states cannot be fully
instantiated. `ent_bench_counts` is `{0,2,4,6,8,12,8,12,8,8}`: **states 5 and
7 declare 12**, and they are used at **16 test call sites** — more than any
state except 9.

What those states established is already recorded and was measured on
M1-D.0: four rendered NPCs violate the reservation and exceed the scanline
limit; twelve on one row put 24 sprites on a scanline against a hardware limit
of 8, and the resulting dropout is correct hardware behaviour.

**Three options, with a recommendation:**

| | approach | cost |
|---|---|---|
| **A (recommended)** | `ENT_MAX = 8`. The four layout tables keep their 12 records (ROM only, no RAM); states 5 and 7 instantiate 8 of their 12 and the cap is explicit and tested. The historical 12-slot findings stand as M1-D.0 history | loses live re-measurement of the 12-active case |
| B | a second build configuration with `ENT_MAX = 12` for qualification only | doubles the ROM and qualification surface, against §17's single authoritative gate |
| C | keep `ENT_MAX = 12` in production | 6-byte reservation margin, and forbids any future per-slot field |

**I recommend A** and will implement it unless the architect prefers
otherwise. §4 says not to assume historical benchmark capacity must become
production capacity, and the 12-active case is a *synthetic overload fixture*
whose findings are already closed — not a production capability.

**This is the one decision in this document I would most like confirmed
before implementing**, because it changes existing test expectations.

---

## 10. What I am not proposing

* No spatial index, no entity streaming, no scheduler (§7).
* No change to collision, pathfinding, behaviour, dialogue, interaction
  dispatch or persistence (§16). `NPC_OFF_INTERACT` is carried and ignored.
* No change to banking, memory mapping or the rendering architecture, so §4's
  stop-for-review condition is **not** triggered by this proposal.
* No change to the approved B2 fade, the movement parameters, the OAM flush,
  `Q_BUDGET_WORLD`, or the four-pixel seam (§10, §12).
* No optimization project (§12, §16).
* No new art (§13).

## 11. Open questions for the architect

1. **§9's benchmark trade — option A, B or C?** My recommendation is A.
2. **The 7-byte NPC record versus packing facing into the flags byte.** I
   propose 7 bytes for legibility; ROM is not scarce.
3. **The authoring scanline constraint of §5** — three NPC spans per scanline
   — is conservative for `PACE_V`, which reserves a 144-line band. I propose
   accepting that restriction rather than loosening the check.

Nothing in §1–§8 of this document requires a decision to proceed; items 2 and
3 are reversible. Only item 1 changes existing expectations, which is why it
is flagged.
