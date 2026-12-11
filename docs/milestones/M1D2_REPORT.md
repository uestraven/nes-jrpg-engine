# M1-D.2 — production NPC management: report

Assignment 010. **What was built:** map-authored NPC definitions in a versioned
resource format, compiler validation of every way one can be wrong, an
eight-slot production table, instantiate-all activation, slot-integrity
guarantees, and a populated demonstration across four connected environments.

**What was withdrawn after measurement:** the bounded activation tier. It is
implemented and negative-controlled, and it is not shipped. §6 below is the
account.

---

## 1. The capacity decision, and why RAM made it

There are **twelve parallel entity arrays**, so one slot costs twelve bytes of
internal RAM. The build had 522 bytes free against the 512-byte reservation —
a ten-byte margin — so **a single new per-slot byte would have breached it.**

| configuration | arrays freed | new state | free | reservation |
|---|--:|--:|--:|---|
| 12 slots + one per-slot identity byte | 0 | −15 | 507 | **breached** |
| **8 slots, no per-slot addition** | **+48** | **−4** | **565** | **held, 53 bytes** |

The 48-byte saving §12 projected is confirmed exactly by the linker: 12 arrays
× 4 slots. `ENT_MAX = 8` is the shipped table.

**Identity costs nothing.** `ent_def` existed but was written and never read —
008-C.2's behaviour cache removed the need to re-reach the ROM record. It now
carries the authored identity, which is what makes "is this NPC already
instantiated?" answerable without a second table.

**Benchmark states 5 and 7 declare twelve and instantiate eight.** The twelve
ROM-resident records are retained (they cost no RAM) and the cap is explicit
in `ent_set_state` rather than emergent from a loop bound. The historical
twelve-active measurements stand as M1-D.0 evidence and were not re-measured.

---

## 2. The resource format

Map format **4**: a 23-byte header adding a two-byte NPC list pointer at
offset 20 and a count at 22. A record is **7 bytes** — absolute X, absolute Y,
facing, appearance, behaviour, flags, reserved interaction.

**Absolute, and therefore a separate record type from `ENT_DEF_*`,** whose X
and Y are signed offsets from the map's spawn so one synthetic population can
follow the benchmark selector onto any map. One field meaning "absolute" to
one consumer and "offset" to another would be worse than two record types.
`world.inc` asserts at build time that the runtime's `NPC_BYTES`, `ENT_MAX`
and both activation margins match the compiler's.

Full field tables and the authoring schema are in
`docs/architecture/NPC_MANAGEMENT.md`.

---

## 3. Verification

| Class | Tests |
|---|--:|
| `HostNpcCompilerValidation` | **20** |
| `EmulatedProductionNpcs` | **7** |
| authentic Mesen `world-npcs` | **234 checks**, 0 failed |

Covering §14's list: compiler validation, correct map-specific definitions,
stable identity, duplicate prevention, behaviour-cache initialization,
population replacement during transitions, camera-relative rendering,
partially visible sprites, capacity behaviour and stale-sprite prevention.

### 3a. Negative controls

| control | what it breaks | outcome |
|---|---|---|
| `break_npc_prefix_bound` | both entity loops bound by `ent_count` again | `test_a_freed_slot…` **fails**: live OAM 4 where positions admit 8 |
| `break_npc_duplicate_guard` | `npc_activate` stops checking for an existing instance | **3 tests fail**: `identity duplicated across slots: [0,2,7,0,2,7,0,2]`, `npc_refused` saturates at 255 |
| `break_npc_hysteresis` | retention margin equals activation margin | **fails to assemble** — the build-time assertion fires |

---

## 4. Two engine defects found

**1. A stray fifth shift halved the camera metatile.** `npc_eligible`
computed the camera's metatile with a four-iteration shift loop — correct —
followed by an extra `lsr`, with a comment rationalising it. Both eligibility
windows therefore lagged the camera by half its position: nothing above the
player ever left the retention window and nothing below activated on time, so
the population only ever grew. Found because a test refused to pass without
observing a hole in the slot table, which forced me to dump the occupancy
rather than keep theorising.

**2. `ent_count` as an iteration bound.** Both `ent_update_all` and
`ent_draw_all` looped while `cnt1 < ent_count`, which was correct only while
spawning filled slots contiguously and nothing deactivated. With slots freed,
a population-count bound skips every occupied slot above a hole — the NPC
freezes, then vanishes. The architect flagged this in review before it could
ship. Both loops now iterate the table and skip unoccupied slots with the
`ENT_F_ACTIVE` test they already performed; `ent_count` is a population count
and nothing iterates on it.

### 4a. Four defects that were mine, in the tests

Recorded because the split matters: two engine defects against four
test-side ones.

1. **A design error, not a slip:** `npc_load` added authored NPCs *on top of*
   the benchmark population, so the "two-NPC" stability run actually ran two
   benchmark plus four authored NPCs. It violated the 4,500-cycle reservation
   on 44 frames and failed sixteen tests, all correctly. §2 says the
   production population *replaces* the synthetic ones; the two are now
   mutually exclusive, selected by benchmark state 0.
2. **A flags bug.** I inserted `cmp #ENT_MAX` between
   `lda ent_bench_counts, x` and its `bne`. `sta` does not touch the flags, so
   the branch silently began testing my comparison: at state 0 it compared 0
   against 8, found them unequal, and spawned the benchmark population over
   the production NPCs.
3. **A stale oracle.** `test_the_control_state…` asserted live OAM equalled
   `4 × (1 + drawn)`, which is wrong the moment a metasprite straddles a
   screen edge and legitimately places fewer than four sprites. It passed only
   because nothing was clipped in the sampled frames. It now counts the
   quadrants each position admits.
4. **A map-local identity compared across maps.** The identity-stability test
   captured one map's authored list and walked; the walk crossed a door into
   the village, where identity 1 is a different NPC, and the test reported a
   14-tile discrepancy as though the engine had misplaced someone. The engine
   was right.

**And a hole in my own suite.** The prefix-bound negative control **passed all
ten tests** on the first attempt: holes were observed in one test while OAM
was checked in another whose walk left the map after ninety frames and never
saw one. The hole test now asserts that NPCs above a hole are still drawn,
which is what makes the control fail.

---

## 4b. Qualification

| | |
|---|--:|
| `make test-parallel` | **659 / 659 passed**, 0 failed, 0 errored, 0 skipped, 1,109 s |
| authentic Mesen, all items | **34 items, 1,549 checks, 0 items failed** |
| determinism | both ROMs rebuilt and byte-identical |
| production ROM | `3785232d8e5a97f842b1db4d30af2615239ca2c93e64d0284e3ed533c9a0c802` |

The first gate run failed 12 of 659, all stale expectations -- the
declared-versus-instantiated conflation and tests that assumed the player was
alone in OAM. `M1D2_HANDOFF.md` §11 itemises them.

## 5. Resources

| | |
|---|--:|
| `ZEROPAGE` | 166 |
| `BSS` | 549 |
| `OAM` | 256 |
| `PPUQUEUE` | 256 |
| stack page | 256 |
| **committed** | **1,483 of 2,048** |
| **unallocated** | **565 (27.6%)** |

**The reservation is held with a 53-byte margin**, against the ten bytes
M1-D.1 left. Recorded as the final review §5 asks: **565 bytes of internal
RAM remain unallocated and the reservation margin is 53 bytes**, both read
from the build's own `ld65` map rather than summed by hand.

**The +217-cycle CPU figure is a SAMPLED production result, not an
exhaustive guarantee** — seven routed conditions on the busiest map. M1-D.0's
fourth acceptance condition applies, and this milestone demonstrated it
again: the Mesen traversal found a missed deadline that `frame_budget`'s
seven conditions did not. The milestone that adds a feature also repays headroom, because
dropping four slots returned 48 bytes.

New RAM: `map_npc_ptr` (2, zero page), `map_npc_count` (1), `npc_refused` (1),
`npc_tier2` (1) — **five bytes**, none per-slot.

---

## 6. The bounded activation tier: measured, withdrawn, and now DEFERRED

**The architect has deferred bounded NPC activation from the current NES
project scope.** The coordinate hoist is explicitly not authorised and no
further activation optimization is to be investigated. The supported
production policy is **instantiate-all, at most eight authored NPCs per map**,
and the asset compiler now **refuses** a map that exceeds it rather than
letting an author reach the unqualified tier by accident.

The experimental implementation, the measurements below and the negative
controls are preserved for potential future use.

### The measurements that produced that decision

This is the substantive negative result of the milestone and the part most
worth reading.

**What it is.** A map whose authored population exceeds the eight slots keeps
a bounded window: activate within the viewport + 2 metatiles, retain until
outside the viewport + 4. Implemented, unit-tested, negative-controlled, and
when exercised it behaved correctly — 1,137 noncontiguous-occupancy frames, 10
activations and 9 deactivations, all eleven authored identities instantiated,
no duplicates, nothing refused.

**Why it is not shipped.** It misses frame deadlines.

| map | NPCs | tier | worst idle | overruns | deadline misses |
|---|--:|---|--:|--:|--:|
| expanse (streaming stress fixture) | 11 | 2 | **107** | **15** | — |
| overworld | 10 | 2 | **124** | 0 | **2**, walking up |
| overworld | 8 | 1 | 4,140 | 0 | 0 |
| **overworld (shipped)** | **6** | **1** | **4,717** | **0** | **0** |
| **village (shipped)** | **4** | **1** | **21,691** | **0** | **0** |

Complete-frame accounting, `tools/frame_budget.py`, every cycle charged.

**The cost is structural, not a coding slip.** `npc_tick` scans the eight-slot
table and then every definition once per frame — about eighteen eligibility
tests, each recomputing the camera metatile and reading two record fields.
Measured: **19 cycles when inert, 121 mean on a tier-1 map, 1,175 mean and
1,414 worst on tier 2.** On a row-crossing frame that lands on top of
streaming, the frame overruns.

**And the tier cannot avoid a scrolling map.** A map inside the viewport has
every NPC permanently inside the window, so the compiler's capacity check
refuses more definitions than slots — correctly. So tier 2 requires a map that
scrolls, and scrolling is what leaves no room for the scan.

**A scan cadence is not a fix.** Scanning every eighth frame would cut the
mean eightfold and leave the worst frame unchanged, and the frame budget is
decided by the worst frame. Claiming otherwise would be exactly the averaging
`CLAUDE.md` forbids.

**Candidate remedy, not implemented.** `npc_eligible` recomputes the camera
metatile on every call; hoisting it out of the scan is the obvious first
candidate — the same class of change as 008-A's loop-invariant hoist, which
was separately assigned. **I have not isolated how much it would recover**,
and the ~1,200-cycle floor also includes the fixed eight-slot release pass and
two record reads per test, so I am not going to claim a figure. §12 and §16
forbid me initiating optimization; this needs authorization.

### What the withdrawal cost

**§13's large-map demonstration is not delivered.** §13 asks for it "where
practical"; the measurement establishes it is not, at this cost.

**Three tests were removed**, named in the class and here:
`test_identity_is_stable_across_deactivation_and_return`,
`test_a_freed_slot_is_reused_and_higher_slots_keep_updating`,
`test_activation_and_retention_boundaries_are_actually_crossed`. They verified
a tier no shipped map selects. This is a real coverage loss that returns with
the feature, not a tidy-up.

The two negative controls for the tier's hazards are retained and still fail
as they should, so the mechanism's correctness evidence survives even though
the tier is not exercised by shipped data.

---

## 7. Sprite limits

Two different ceilings, which §11 requires be kept apart:

| | |
|---|---|
| **Software OAM capacity** | 64 entries ÷ 4 per metasprite = **16 metasprites**. Not the binding constraint at eight slots |
| **Hardware, 8 sprites per scanline** | a 16×16 metasprite puts **two sprites on each of its sixteen scanlines**, so **four metasprites** reach the limit — **and the player is one of them** |

**Three overlapping NPC bands is the authoring limit**, enforced by the
compiler. It constrains **scanline coverage, not total rendered population**:
the hardware renders more than three NPCs happily when their bands do not
overlap, and the shipped maps measure a worst scanline coverage of 1–2 bands.

**No claim is made that eight active NPCs render without flicker.** Eight is
an activation capacity. The previously qualified eight-active / three-rendered
workload remains a CPU planning reference, not a guarantee.

---

## 8. The pacing envelope was measured, not reasoned

My investigation claimed a pacer travels four metatiles each way, reading the
`MOVE_STEP_FRAMES * 4` = 64-frame timer as 64 frames of travel. **That was
wrong and the architect caught it.** `behaviour` runs only for an *idle*
entity, so the timer is an idle **wait between single steps**: on expiry the
entity reverses and starts **one** step, and the direction strictly
alternates, so a pacer oscillates locally.

Measured excursion: **2 metatiles**, identical across 6,000- and 24,000-frame
samples. `PACE_ENVELOPE_METATILES` is **3**, one above measured. The behaviour
routine was not changed to match the wrong reading. My original proposal
reserved a 144-scanline band for a vertical pacer; the real figure is 80, and
the restriction is withdrawn as unfounded.

---

## 9. Limitations

1. **Bounded activation is deferred from project scope** — §6. Large
   populations on scrolling maps are not supported, and the compiler refuses
   to build one: **at most eight authored NPCs per map.**
2. **Every shipped map's population fits the eight-slot table**, so no NPC
   ever deactivates in the demonstration.
3. **An NPC keeps nothing across deactivation.** Where the tier is used, a
   returning NPC is re-instantiated at its authored tile — a pacer appears to
   return home. No off-screen simulation exists.
4. **Identity is stable within a compiled revision, not across re-authoring.**
   Inserting an NPC earlier in a map's list renumbers the rest.
5. **No interaction, dialogue, pathfinding, persistence or collision change.**
   `interact` is carried and ignored.
6. **13 NPCs across four maps**, one sprite set, no production art.
7. **Nothing is physically verified.** Every claim is host- or
   emulation-verified.
