# M1-D.2 — engineering handoff

Assignment 010. **Stop at the architectural review gate.** M1-D.3 is not begun
and is not authorised.

`M1D2_REPORT.md` is how this was built and what went wrong on the way;
`docs/architecture/NPC_MANAGEMENT.md` is the living description.
`M1D2_INVESTIGATION.md` is the approved pre-implementation proposal and its
addendum. This document is the inventory.

**Read §3 first.** One deliverable was measured and withdrawn, and that is the
decision the review needs to make.

---

## 1. Architectural investigation and selected capacity

**`ENT_MAX = 8`**, and RAM decided it rather than preference. Twelve parallel
entity arrays mean a slot costs twelve bytes; the build had 522 bytes free
against the 512-byte reservation, so one new per-slot byte would have breached
it. Eight frees the 48 bytes §12 projected — confirmed exactly by the linker —
and costs nothing in capability, because eight *active* slots already exceed
the three NPC metasprite bands a scanline can carry.

Most of the entity system was already the production system and is unchanged:
the twelve arrays, the behaviour cache and its one-initialization-point
contract, all four behaviour classifications, the flag bits, movement,
collision, the metasprite renderer, the camera, streaming, transitions and
the fade.

---

## 2. NPC data format and compiler validation

Map format **4**: 23-byte header, NPC list pointer at offset 20, count at 22.
A record is **7 bytes** — absolute X, absolute Y, facing, appearance,
behaviour, flags, reserved interaction — and is deliberately a **separate
record type** from the benchmark's 6-byte spawn-relative `ENT_DEF_*`.

`world.inc` asserts at build time that the runtime's `NPC_BYTES`, `ENT_MAX`
and both activation margins match the compiler's emitted values.

**Eleven rejection classes**, each a build failure, each tested: duplicate
identity, unknown appearance, unsupported behaviour, invalid facing,
out-of-bounds position, unwalkable terrain, two NPCs on one metatile,
unsupported flag, malformed field or encoding, too many records, and the two
production authoring constraints below.

**The authoring constraints**, which §6 requires be validated:

* **Capacity** — for every camera position, the definitions whose movement
  envelope intersects the **retention** window must not exceed `ENT_MAX`. The
  retention margin is used, not the activation one, because a retained NPC
  lingers to the wider boundary.
* **Scanline coverage** — no more than **three** NPC bands may cover one
  scanline. A 16×16 metasprite puts two sprites on each of its sixteen lines,
  so four metasprites reach the hardware's eight and the player is one of
  them.

**The pacing envelope is measured**: 2 metatiles over 24,000 frames, stable
against a 6,000-frame sample; the constant is 3. My investigation's claim of
four metatiles each way was wrong — the timer is an idle wait between single
steps, not travel time — and the behaviour routine was not changed to match
the wrong reading.

---

## 3. Activation policy — and what was deferred

**Bounded NPC activation is DEFERRED from the current NES project scope** by
the architect's final review. The coordinate hoist is **not authorised** and
no further activation optimization is to be investigated. The supported
production policy is **instantiate-all with at most eight authored NPCs per
map**, and the asset compiler **refuses** a map that exceeds it.

The experimental implementation, its measurements and its negative controls
are preserved for potential future use.

### The authoring safeguard

A map authoring more than `NPC_MAX_ACTIVE` NPCs fails the build with an
author-facing error naming the limit, explaining that the supported policy
instantiates every NPC for the life of the scene, stating that a larger
population needs the unqualified bounded tier, pointing at
`M1D2_REPORT.md` §6, and saying how many to remove. **A refusal, not a
truncation.**

It uses `NPC_MAX_ACTIVE`, which `world.inc` asserts equals the runtime's
`ENT_MAX` — the authoritative existing constant. The **format's**
representational capacity stays at 32 records, deliberately distinct, so
qualifying bounded activation later needs no format change.
`validate_npcs(..., allow_bounded=True)` is the isolated development path
that still exercises the retention-window validation; nothing in the build
uses it. No second build configuration and no toggle framework.

`HostNpcProductionCapacity` demonstrates that **nine spatially distributed
NPCs are refused even though the retention-window sweep accepts them** — with
a control proving the sweep alone would have let that map through, so the test
cannot pass on the old check — and that eight remain authorable.

### What the deferral cost

### Shipped: instantiate-all

Every shipped map's authored population fits the eight-slot table, so every
NPC is instantiated at `load_scene` and **never deactivated**. `npc_tick`
returns on its first branch: **19 cycles**, no per-frame activation work.

| map | NPCs | worst idle | overruns |
|---|--:|--:|--:|
| village | 4 | **21,691 (72.8%)** | 0 |
| overworld | 6 | **4,717 (15.8%)** | 0 |
| interior | 2 | not individually measured | — |
| storeroom | 1 | not individually measured | — |

**The 4,500-cycle reservation is held at +217 cycles** on the busiest
measured condition of the busiest map.

### Implemented, negative-controlled, and NOT SHIPPED: the bounded tier

A map exceeding the table would keep a window — activate at viewport + 2
metatiles, retain to + 4, release before acquire, ascending authored identity,
no eviction ever. It works: when exercised it produced 1,137
noncontiguous-occupancy frames, 10 activations, 9 deactivations, all eleven
identities, no duplicates, nothing refused.

**It misses frame deadlines.**

| configuration | worst idle | overruns | deadline misses |
|---|--:|--:|--:|
| expanse, 11 NPCs | 107 | **15** | — |
| overworld, 10 NPCs | 124 | 0 | **2**, walking up |

`npc_tick` costs **1,175 mean / 1,414 worst** on a tier-2 map: about eighteen
eligibility tests per frame, each recomputing the camera metatile and reading
two record fields. Landing on a row-crossing frame overruns.

**The tier cannot avoid a scrolling map** — a map inside the viewport has
every NPC permanently eligible, so the capacity check correctly refuses more
definitions than slots. And **a scan cadence is not a fix**: it would cut the
mean and leave the worst frame unchanged.

**Candidate remedy, not implemented and not costed.** Hoisting the camera
metatile out of the scan is the obvious first candidate — the same class as
008-A's loop-invariant hoist, which was separately assigned. I have **not**
isolated how much it would recover; the floor also includes the fixed
eight-slot release pass and two record reads per test. §12 and §16 forbid me
initiating optimization.

**What the withdrawal cost, stated plainly:**

* §13's large-map demonstration is **not delivered**. §13 asks for it "where
  practical"; the measurement establishes it is not, at this cost.
* **Three tests were removed** — `test_identity_is_stable_across_deactivation_and_return`,
  `test_a_freed_slot_is_reused_and_higher_slots_keep_updating`,
  `test_activation_and_retention_boundaries_are_actually_crossed`. They are
  named in the test class and here. A real coverage loss that returns with the
  feature.
* The tier's two negative controls are **retained** and still fail as they
  should, so the mechanism's correctness evidence survives.

---

## 4. Identity and slot lifecycle

| | |
|---|---|
| **Authored identity** | the record's index in its map's list |
| **Runtime slot** | 0..`ENT_MAX`−1, temporary, reused |
| **Binding** | `ent_def[slot]`; `ENT_FREE` ($FF) reserved exclusively for empty |

`ent_def` cost nothing to repurpose: it was written and never read since
008-C.2's cache removed the need.

**Stability boundary:** stable within one compiled revision and across
activation, deactivation and reuse; **not** stable across re-authoring —
inserting an NPC earlier renumbers the rest. Nothing persists an identity
across a build.

**On activation, including reuse:** every field initialized, `ent_beh` written
explicitly from the record (008-C.2's third condition), and
`ent_timer = slot * 8 + 8` re-applied so a batch activating together decides
across 64 frames rather than one (M1-D.0's second condition).

**On deactivation:** everything discarded. A returning NPC is re-instantiated
at its authored tile, so a pacer appears to return home. No off-screen
simulation; §8 accepts a simple documented lifecycle.

**`ent_count` is a population count and nothing iterates on it.** Both
`ent_update_all` and `ent_draw_all` iterate the whole table and skip
unoccupied slots with the `ENT_F_ACTIVE` test they already performed. The
prefix bound they used to carry would skip every occupied slot above a hole —
the NPC freezes, then vanishes. Compaction was rejected.

---

## 5. Map-transition integration

`npc_load` runs inside `load_scene`, after `world_load_map` validates the
destination and before the scene is composed, so **the first visible
destination frame already carries the destination's NPCs**.

Preserved unchanged: the approved twelve-frame B2 fade and its ramp,
destination-specific player placement, camera reconstruction, VRAM queue
integrity, the forced-blank OAM flush, exact palette restoration, and control
resumption. `world-transitions` passes 97 authentic checks.

`test_the_first_visible_destination_frame_has_the_destination_npcs` asserts no
source-map identity survives a crossing.

---

## 6. Production demonstration

```sh
make world            # build/jrpg-engine-demo.nes
```

Four connected environments, **13 authored NPCs**: a populated village (4),
an overworld (6), and two interiors with different populations — interior (2)
and storeroom (1). Walk through any door; the destination's own NPCs are
present on the first visible frame. NPCs use the four already-supported
behaviours (`still`, `anim`, `pace_h`, `pace_v`) and the existing sprite set;
no new art.

`A` cycles maps and `SELECT` cycles the benchmark populations — which
**replace** the authored NPCs while selected, and restore them at state 0.

---

## 7. Resources

| | bytes |
|---|--:|
| `ZEROPAGE` | 166 |
| `BSS` | 549 |
| `OAM` | 256 |
| `PPUQUEUE` | 256 |
| stack page | 256 |
| **committed** | **1,483 of 2,048** |
| **unallocated** | **565 (27.6%)** |

**Reservation held with a 53-byte margin**, up from M1-D.1's ten. New RAM is
**five bytes**, none per-slot: `map_npc_ptr` (2), `map_npc_count`,
`npc_refused`, `npc_tier2`.

PRG and CHR figures are in `tools/resource_report.py` output.

---

## 8. Integrated CPU measurements

Per-routine attribution, all timed in one run of the real ROM with everything
on (`tools/measure_npc_runtime.py`, inclusive cost by stack depth):

| routine | village (tier 1) mean / worst | overworld (tier 2) mean / worst |
|---|--:|--:|
| NPC activation / deactivation | 121 / 1,144 | 1,175 / 1,414 |
| NPC updates | 326 / 691 | 469 / 740 |
| visibility + composition | 2,454 / 3,907 | 2,447 / 4,232 |

Complete-frame accounting is the authority for headroom
(`tools/frame_budget.py`, every cycle charged including the NMI) — §3 above.

**Reservation account:** transition detection 166 cycles on a step-completion
frame (M1-D.1), NPC management 19 cycles when the population is resident. The
4,500-cycle allocation stands at **+217** on the busiest measured condition.

**These are sampled conditions, not an exhaustive worst case** — M1-D.0's
fourth acceptance condition. The Mesen traversal found a deadline miss that
`frame_budget`'s seven routed conditions did not.

---

## 9. Native sprite-limit analysis

| | |
|---|---|
| Software OAM capacity | 16 metasprites; **not** binding at eight slots |
| Hardware, 8 sprites/scanline | **4 metasprites**, player included |

**Three overlapping NPC bands** is the authoring limit, compiler-enforced.
It constrains **scanline coverage, not total rendered population** — the
hardware renders more than three NPCs when their bands do not overlap. The
shipped maps measure a worst coverage of **1–2 bands**.

**No claim is made that eight active NPCs render without flicker.** The
eight-active / three-rendered workload remains a CPU planning reference.

---

## 10. Tests and negative controls

| Class | Tests |
|---|--:|
| `HostNpcCompilerValidation` | 20 |
| `EmulatedProductionNpcs` | 7 |
| `HostMesenEntityConstants` | 2 |

| Negative control | Outcome |
|---|---|
| `break_npc_prefix_bound` | `test_a_freed_slot…` fails: live OAM 4 where positions admit 8 |
| `break_npc_duplicate_guard` | 3 tests fail: `[0,2,7,0,2,7,0,2]`, `npc_refused` 255 |
| `break_npc_hysteresis` | **fails to assemble** — build-time assertion fires |

**A hole in my own suite, found by a control.** `break_npc_prefix_bound`
passed all ten tests on the first attempt: holes were observed in one test
while OAM was checked in another whose walk left the map after ninety frames.
The hole test now asserts NPCs above a hole are still drawn.

---

## 11. Regression results

### Inventory after the authoring safeguard — reported separately

The final review's authoring restriction is **validation only**: it emits
nothing, and the production ROM rebuilt **byte-identical** to
`3785232d8e5a97f842b1db4d30af2615239ca2c93e64d0284e3ed533c9a0c802`. §6
therefore directs that the full emulator qualification and the stability runs
**not** be repeated for it, and they were not.

| | tests | status |
|---|--:|---|
| The authoritative gate, executed earlier | **659** | **PASS**, 0 failed / 0 errored / 0 skipped |
| `HostNpcProductionCapacity`, added after it | **+5** | **PASS**, run on its own |
| All NPC tests re-run after the change | 32 | PASS |
| `world-npcs` authentic Mesen, re-run after the doc/harness correction | 234 checks | 0 failed |
| **Discovered inventory now** | **664** | — |

The 659-test figure is **not** restated as 664-passing: 664 is what the
runner now discovers, and 659 is what the authoritative gate actually
executed. Conflating them would claim a gate run that did not happen.

### The authoritative gate — one run, `make test-parallel`

```
  tests expected / executed  659 / 659
  passed                     659
  failed                       0
  errored                      0
  skipped                      0
  TOTAL WALL CLOCK          1109.2 s
  ROM SHA-256               3785232d...  (identical before and after)

  VERDICT: PASS -- 659 tests, every one with a terminal outcome of pass,
           inventory reconciled, artifacts unchanged
```

**The first gate run failed 12 of 659**, and every one was a stale test
expectation rather than an engine defect. Two causes, both worth recording:

* **Declared versus instantiated.** `ent_bench_counts` still declares twelve
  for states 5 and 7 — correctly, the records are retained — while the spawn
  caps at `ENT_MAX`. `CacheOracle`, the spawn-clamp oracle and the Mesen
  entity harness each expected the declared figure to be populated.
* **The player was no longer alone in OAM.** Four clipping tests and the
  parking test counted the whole 64-slot buffer to ask a question about the
  *player's* metasprite, which was right until every map gained an authored
  population. They now count slots 0-3, which the player-first composition
  guarantees are the player's.

One host test required `ENT_MAX >= 12` "because the benchmark needs capacity
for twelve". It does not: the twelve records are retained and the spawn caps.
It now requires eight and additionally checks the table cannot be sized past
the RAM reservation.

Tests updated for the new capacity, purpose preserved rather than relaxed:

* `test_the_control_state_adds_no_benchmark_entities` — state 0 is production
  now, so it asserts every occupied slot is an authored NPC within its
  measured pacing envelope. Stronger than "the count is zero".
* Two tests depended on state 5's **off-screen** records 9–11, exactly the
  ones the cap removes, so `visible == active` would have passed a broken
  engine. Repointed to state 8, the 8-active/3-rendered fixture.
* The **pinned CPU-overload boundary** is unreachable: the table caps at
  eight, so twelve entities cannot be instantiated. The historical overrun
  stays as M1-D.0 evidence and the live test became a capacity-enforcement
  check. The remaining live overload coverage is the sprite-scanline kind.

---

## 12. Authentic Mesen evidence

**34 items, 1,549 checks, 0 items failed.** `world-npcs` is **234** of them:
every environment's population verified by controller traversal, the busiest
map walked in both axes, no flat-fill frames and a structurally intact OAM
prefix.

**Four kinds of evidence, which must not be conflated** — the final review
§4 asks for this distinction explicitly, and an earlier draft of this document
blurred two of them:

| evidence | what it is | what it establishes |
|---|---|---|
| **Framebuffer** | `emu.getScreenBuffer()`, the pixels the PPU produced | a uniform frame while rendering means the renderer stopped. Only Mesen can answer this; the Python emulator models no video |
| **OAM structural** | sprite memory read, live entries must be a contiguous prefix | an entry the frame did not claim was left live. **It does NOT establish the absence of a stale-content flash** |
| **Synchronized composition** | `EmulatedTransitionSpriteComposition`, sampled at `VBLANK_END` | the OAM the frame is actually drawn from matches what the engine composed |
| **Owner playtesting** | hands on the ROM | everything above missed the M1-D.1 sprite flash; the owner found it |

**Why the second does not imply the third.** A structurally perfect OAM can
still hold the wrong content for one frame — that is precisely the M1-D.1
transition flash, where the prefix was intact and carried the *previous
map's* sprites while every automated check passed. Catching that needs a
sample taken at the instant the frame is drawn from.

`mode-guard` reports two failed checks **by design**: it is the negative
control that violates an execution-mode rule and exits 95.

**Three stale harness literals were found and fixed**, each with a host-side
tripwire added, because the Lua sandbox cannot read the build's constants:
the map format version (stale at **both** bumps now), the entity harness's
slot count (reading 12 slots of an 8-element array walks into the next
parallel array and returns plausible nonsense), and the stress harness's
assumption that OAM holds only the player.

---

## 13. Determinism, ROM identity and revision

| artifact | sha256 |
|---|---|
| **`build/jrpg-engine-demo.nes`** (production) | `3785232d8e5a97f842b1db4d30af2615239ca2c93e64d0284e3ed533c9a0c802` |
| `build/m0-diagnostics.nes` | commit-dependent — it embeds the build identifier; content pinned by `HostDiagnosticRomUnchanged` |

**Both ROMs build deterministically** — `make validate` and
`make world-validate` each performed a complete second build and compared the
ROM, PRG and CHR byte for byte.

The diagnostic ROM differs from its accepted release only in those 8
identifier bytes, which `HostDiagnosticRomUnchanged` asserts.

| | |
|---|---|
| Branch | `m1d-npc-management` |
| Accepted baseline | `0102d85` (M1-D.1) |
| Merged | **no** — `main` is still at `9161f6c` |
| Tags | **none altered** |

Preserved untouched: `release/`, `release-demo/`,
`evidence/owner-validation/` and the committed qualification evidence.

Preserved untouched: `release/`, `release-demo/`,
`evidence/owner-validation/` and the committed qualification evidence.

---

## 14. Remaining limitations

1. **The bounded activation tier is not qualified.** Large populations on
   scrolling maps are unsupported — §3.
2. **No NPC ever deactivates in the demonstration**, since every population
   fits the table.
3. **Nothing persists across deactivation**, where the tier is used.
4. **Identity is not stable across re-authoring.**
5. **No interaction, dialogue, pathfinding, persistence, collision change,
   shop, quest, script or combat.** `interact` is carried and ignored.
6. **13 NPCs, four maps, one sprite set, no production art.**
7. **The reservation margin is +217 cycles** on the busiest measured
   condition — thin. A future system wanting the full 4,500 will need either
   fewer NPCs on the overworld or the hoist.
8. **Nothing is physically verified.** Every claim is host- or
   emulation-verified; `docs/hardware/PHYSICAL_VALIDATION.md` is unchanged.

---

## 15. What must not be reopened

* `ENT_MAX = 8` without redoing the RAM arithmetic.
* `ent_count` as an iteration bound.
* The explicit `ent_beh` write at activation, and the slot-index phasing.
* Map format 4's single authoritative definition in the generator.
* The approved twelve-frame B2 fade, the forced-blank OAM flush,
  `Q_BUDGET_WORLD` = 84, the four-pixel seam, the movement parameters.
* The accepted M1-D.1 artifacts and release packages.
