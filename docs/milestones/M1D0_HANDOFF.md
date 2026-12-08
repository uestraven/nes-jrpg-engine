# M1-D.0 — handoff

**Assignment 008's *Preliminary Architecture Response* adds ten items. Where
each is answered:**

| # | Item | Where |
|--:|---|---|
| 1 | Complete the running regression suite | §13 below |
| 2 | Preserve the benchmark implementation and all measurement evidence | §4, and `build/evidence/authentic/` |
| 3 | Complete the original §16 handoff | this document, §1–§15 |
| 4 | Document all performance levers with benefits | `M1D0_STREAMING_ANALYSIS.md` **§3** — now **four** levers, not three |
| 5 | Absolute cycle measurements for the 21,952-cycle workload | `M1D0_STREAMING_ANALYSIS.md` **§1** |
| 6 | Distinguish active, visible, **updated** and rendered | `M1D0_REPORT.md` **§11b** |
| 7 | Reconcile marginal cost with the populations and the 12-NPC overrun | `M1D0_REPORT.md` **§11c** |
| 8 | Exact memory layout of the eight-slot table | `M1D0_REPORT.md` **§11d** |
| 9 | Scheduling risks of distributing row preparation | `M1D0_STREAMING_ANALYSIS.md` **§4** |
| 10 | Which row processing can safely happen early | `M1D0_STREAMING_ANALYSIS.md` **§5** |

**The decomposition asked for in item 5 changed the recommendation.** Profiling
`stream_row` exclusively found that it calls `cam_tile_col` and `cam_tile_row`
inside its 32-iteration staging loop although neither depends on the loop
variable — **4,723 measured cycles, 15.9% of a whole frame, spent recomputing
two constants 64 times.** Hoisting them is worth 42% of the frame-splitting
lever's benefit with **no scheduling risk whatsoever**, and with the two other
cheap levers it reaches **nine rendered entities without redistributing any
work across frames.**

The preliminary report named frame-splitting as the lever that mattered. On the
measurements it is now the *last* thing to try, not the first.

The fifteen items Assignment 008 §16 asks for, in its order. Each is a pointer
plus the figure, so this page can be read on its own.

**Stop point:** Assignment 008 §15. M1-D.1 and production NPC implementation
are not authorised and have not been started.

---

## 1. M1-C closure confirmation

**Closed and fully accepted.** `docs/milestones/M1C_CLOSURE.md`.

| | |
|---|---|
| Owner acceptance | Assignment 008 §1, four seam items PASS, plus the twelve-item playtest of 007-D §1 (eleven accepted) |
| Release | build `1B94A9E3`, runtime `1b94a9e`, packaging `9161f6c` |
| ROM SHA-256 | `56bb22b5a19616a8ea890ef1e8265e00c5a0b573a1e641a5c3ba3ed2ad60a420` |
| Checksums re-verified locally | **8 of 8 OK** |
| Evidence preserved | all eight items of §3, mapped in `M1C_CLOSURE.md` §4 |
| Accepted limitations documented | six, `M1C_CLOSURE.md` §6 |
| RAM accounting reconciled | the reported "+22 bytes" is **+21**; `PRODUCTION_MEMORY_MAP.md` §2e, superseded figures in §2f |

## 2. Accepted main revision and completion tag

| | |
|---|---|
| `main` | **`9161f6c`**, fast-forwarded from `2a64aa7` after verifying ancestry |
| Tag | **`m1c-complete`**, **annotated**, at `9161f6c` |
| Existing tags | `m0-complete`, `m1a-complete`, `m1b-complete`, `M1-A-release-demo` — **unaltered** |
| Pushed | **no.** §3 withholds push authorization |

## 3. M1-D branch identity

**`m1d-entity-qualification`**, created from the M1-C closure revision
`9161f6c`. Working tree clean; all M1-D.0 work committed locally.

## 4. Benchmark implementation details

| File | Role |
|---|---|
| `src/world/entity.s` | the fixed-capacity table, synthetic behaviour, camera-relative draw, both benchmark layouts in `WORLDRO` |
| `src/world/metasprite.s` | `ms_draw_16x16_at` — signed 16-bit placement; `ms_draw_16x16` is now an 8-bit wrapper over it |
| `src/world/ram_world.s` | eleven per-entity arrays, five scalars, four bytes of signed position |
| `src/world/demo.s` | loop order; SELECT cycles the population; the timing band moved to B held + SELECT |
| `src/world/world.inc` | `ENT_MAX = 12`, the flags, the behaviour types, the ROM record layout |

Eight populations, selected by **controller**: 0, 2, 4, 6, 8, 12 distributed,
then 8 and 12 concentrated on one metatile row. Seven movement conditions each:
stationary, all four directions, a reversing route, a mixed four-direction
route. Synthetic behaviour only — stand, animate, pace — as §8 permits.

**Three things are benchmark-only and must not be read as production:**
`ENT_MAX = 12` is a benchmark capacity; the NPC definitions are a static ROM
table rather than a section of the map format; the NPCs reuse the player's
sprite.

## 5. Current production memory map

`PRODUCTION_MEMORY_MAP.md`, §2g for the entity table.

| | Bytes | Of | Free |
|---|--:|--:|--:|
| Zero page | 152 | 256 | 104 |
| OAM shadow | 256 | 256 | — |
| PPU update queue | 256 | 256 | — |
| Working memory | 569 | 1,024 | 455 |
| Stack page | 256 | 256 | 242 observed free |
| **Committed** | **1,489** | **2,048** | **559** |

The entity table is 141 of those bytes. At 24 slots it would be 273 and 427
bytes would still be free. **RAM is not the binding constraint.**

## 6. Proposed entity-record format

**RAM, 11 bytes per slot, parallel arrays** (not a structure — `lda arr,x` is
one instruction where a pointer dereference is four):

`ent_def` · `ent_mt_x` · `ent_mt_y` · `ent_off_x` · `ent_off_y` · `ent_dir` ·
`ent_step` · `ent_pose` · `ent_walk` · `ent_flags` · `ent_timer`

`ent_def` is the slot's occupancy — `$FF` free, otherwise an index into ROM.

**ROM, 6 bytes per defined NPC, never copied into RAM:** spawn X, spawn Y,
behaviour, frame-table index, persistent flags, interaction id.

No entity stores a screen position, a metasprite address, a palette or an OAM
slot. `ENTITY_SYSTEM.md` §2.

## 7. Per-entity CPU and RAM costs

Derived from the **slope** of the population series, not by dividing a total
by a count — the series is linear to within a few cycles, and three consecutive
steps of exactly 1,896 cycles for two more visible entities fix the marginal
cost precisely. `M1D0_REPORT.md` §4a has the series.

| | Value | Class |
|---|--:|---|
| Fixed per frame — `ms_begin` parks 64 OAM entries | **1,101 cycles** | measured |
| Per ACTIVE entity, behaviour and animation | **288 cycles** | measured, slope |
| Per VISIBLE entity, position and placement | **948 cycles** | measured, slope |
| **Per visible entity, total** | **1,236 cycles** (4.2% of a frame) | measured — 288 + 948; an earlier edition said 1,222, which was an addition error |
| Per ACTIVE but off-screen entity | **471 cycles** | measured, slope |
| RAM per entity | **11 bytes** | linker map |
| OAM per rendered entity | **4 entries**; 2 sprites per occupied scanline | measured |

Four visible entities is 4,888 cycles against the 4,679 the worst frame leaves.
The arithmetic and the measurement agree on where the boundary is.

## 8. Concurrent scrolling benchmark results

The full table is `M1D0_REPORT.md` §5. The decisive rows:

| Population | Worst frame | Headroom | Missed deadlines | Refused VRAM ops | Queue peak |
|---|--:|--:|--:|--:|--:|
| player only | 25,102 | 4,679 | **0** | 0 | 49 / 84 |
| **+2 NPCs** | **27,468** | **2,313** | **0** | **0** | **49 / 84** |
| +4 NPCs | 28,404 | 1,377 | **10** | 0 | 49 / 84 |
| +12 NPCs | **33,411** | **−3,630** | 19 | 0 | 49 / 84 |

Against a 29,781-cycle frame. The failures are on the **vertical** conditions
and the mixed route — the ones that cross a metatile row — and are clean while
standing still, which is the trap §10 warns about.

**The vertical blank and the VRAM queue are untouched** by entity work: 1,455
cycles (64.0%) and 49 of 84 at every population, `str_overflow` zero
throughout. Entities write OAM; OAM DMA is one page whatever is in it.

## 9. Native sprite-limit measurements

| Layout | OAM used | Peak sprites/scanline | Lines over 8 | Sprite-slots dropped |
|---|--:|--:|--:|--:|
| 2–12 distributed | 12–40 of 64 | **4** | 0 | 0 |
| 8 concentrated | 32 of 64 | **14** | 16 | 96 |
| 12 concentrated | 32 of 64 | **16** | 16 | 126 |

Measured from **real OAM** with Mesen's sprite limitations intact and no
enhanced sprite capability used, as §9 requires. No metasprite was ever refused
for want of a slot: twelve entities plus the player is 52 of 64 entries.

**The player holds OAM slots 0–3 in every frame of every condition**, so it is
the last sprite the hardware drops. §9's "without permanently obscuring the
player" is satisfied by composition order and needs no rotation.

## 10. Authentic Mesen evidence

`make mesen-qualify --only world-entities` — **100 checks, 0 failed**,
authentic mode, **16 screenshots** under `build/evidence/authentic/`:

`entities-00-player-only`, then for each of the seven populations a stationary
and a walking capture, and `entities-qualified-two-npcs`.

The independent emulator **agrees with the Python model on the capacity
boundary**: zero missed deadlines at two entities, deadlines missed at four and
above. The counts differ (shorter routes); the boundary does not.
`M1D0_REPORT.md` §6 has the comparison.

## 11. Recommended entity capacities

**The revised architecture response requires seven capacities to be
distinguished and forbids presenting raw CPU capacity as production rendering
capacity.** `M1D0_REPORT.md` §11e is the full accounting. In summary:

| # | Capacity | Today | With levers 0–2 |
|--:|---|--:|--:|
| 1 | Before missing a deadline (raw CPU) | **3** calc / **2 measured** | 9 |
| 2 | **With the 4,500-cycle reservation retained** | **0** | **5** |
| 3 | ACTIVE | 9 raw / 0 w/reserve | 15 w/reserve |
| 4 | UPDATED | identical to ACTIVE | identical |
| 5 | VISIBLE | 3 raw / 0 w/reserve | 5 w/reserve |
| 6 | RENDERED | = VISIBLE below 15 metasprites | = VISIBLE |
| 7 | Native OAM / scanline | 15 in OAM; **4 per scanline band** | unchanged — hardware |

**Capacity 2 is zero today.** 4,679 cycles of headroom less a 4,500-cycle
reservation leaves 179 — not one entity. That is the honest production figure
for the engine as it stands, and it is the entire argument for lever 0.

**The recommended production contract**, with levers 0–2 implemented and the
reservation retained in full:

| | Recommendation | Why |
|---|--:|---|
| **Table capacity (ACTIVE)** | **8** | RAM-bound, and RAM is ample: 88 bytes, 604 free. Eight active with three visible costs 5,126 of 5,604 available |
| **UPDATED per frame** | **8** | identical to ACTIVE; no stagger exists — `M1D0_REPORT.md` §11b |
| **VISIBLE / RENDERED per frame** | **3** | fits with the full reservation. Four is over by 287 cycles |
| **RENDERED per frame, today, raw CPU** | **2 measured** | **not a production figure** — the reservation is not retained in it |
| **RENDERED per frame, with levers 0–2 and no reservation** | **9** | **calculated**, raw CPU — not a production figure |
| **RENDERED per frame, with levers 0–2 and the reservation** | **5** all-visible, **3** at 8 active | **calculated**; the production figure |

**Two rendered entities is not a usable NPC system**, and the recommendation is
deliberately conditional rather than pretending otherwise. **Lever 0 alone
takes it to seven**, which very likely unblocks M1-D.1 on its own. §14 forbids choosing
the highest count that barely passes; here nothing above two passes at all.

The three levers, with measured savings — `M1D0_REPORT.md` §8c:

0. **Hoist the loop-invariant camera lookups** out of `stream_row`'s staging
   loop — ~4,575 cycles/frame, rendered capacity 3 → **7**, **no scheduling
   risk**. `M1D0_STREAMING_ANALYSIS.md` §2.
1. **Selective OAM parking** — ~850 cycles/frame. 7 → **8**.
2. **Store entity world-pixel position** — ~120 cycles/entity. 8 → **9**.
3. **Distribute row preparation across frames — DEFERRED, NOT AUTHORISED.**
   ~10,900 cycles off the crossing frame, 9 → ~18, but five invalidation
   conditions and all four of M1-C's scheduling defects were of this shape.
   The revised response defers it; consider it only if 0–2 prove insufficient.
   `M1D0_STREAMING_ANALYSIS.md` §4 and §5.

## 12. Future-system resource reservations

Architectural reservations, **not** qualification claims for unimplemented
systems. `M1D0_REPORT.md` §9.

| System | Cycles/frame | RAM |
|---|--:|--:|
| Music and sound | 2,500 | 48 |
| Environmental animation | 600 | 16 |
| Dialogue state | 300 | 64 |
| Interaction dispatch | 200 | 8 |
| Event processing | 400 | 32 |
| Gameplay bookkeeping | 500 | 96 |
| **Total** | **4,500** | **264** |

**4,500 cycles is 96% of the 4,679 the worst frame leaves today.** The
reservations alone consume the current headroom before the first NPC. RAM is
comfortable: 264 of 559 free.

## 13. Regression results

| | |
|---|---|
| Host, `test_host_world.py` | **104 of 104**, including four new entity-RAM checks |
| New emulated entity tests | **25**, six classes, 0 failures |
| Authentic Mesen `world-entities` | **100 checks, 0 failed** |
| **Full suite** | **444 tests, 0 failures, 0 errors, 0 skipped, exit 0** — `Ran 444 tests in 1580.247s / OK`. Report §11a has the breakdown |
| 36,230-frame stability, within that suite | 0 missed deadlines, 0 refused VRAM updates, queue peak 69 of 84 — identical to M1-C's |

`EmulatedPlayerMetaspriteClipping` passes **unchanged** after `ms_draw_16x16`
became a wrapper over `ms_draw_16x16_at`, which is the evidence that the
refactor preserved the path M1-B and M1-C qualified.

Four of the twenty-five new tests are **negative controls**: each breaks the model
in the specific way an oracle is meant to catch, and asserts the oracle
notices. One pins a **negative result** on purpose — four entities missing a
deadline — so that the recommendation cannot drift silently in either
direction.

## 14. Known limitations

1. **Two rendered entities is the qualified figure**, and it is too low to
   build M1-D.2 on. §11's levers are the route out, and the one that matters is
   out of scope here.
2. **Only 1 px/frame scrolling is qualified.** Unchanged from M1-C.
3. **Behaviour is synthetic.** No real NPC logic, pathfinding or scripted event
   has been costed.
4. **The NPC definitions are a static ROM table**, not part of the map format.
   A real map section may cost more to read.
5. **Entity-entity collision is not implemented and not measured.**
   `ENT_F_SOLID` is set and nothing reads it.
6. **The future-system reservations are estimates.** None of those systems
   exists.
7. **No physical hardware qualification.** Optional M9.
8. **Frame accounting is unreliable after a missed deadline**, so the worst-frame
   figures above two entities understate the cost. Marked in `M1D0_REPORT.md` §5.
9. **Three of my own errors and one real defect were found and corrected
   during this work.** A benchmark counter never reset between conditions
   (`M1D0_REPORT.md` §2a); a pose toggle that produced an invalid pose and read
   past the end of the frame table, whose first guard did nothing because it
   masked with the same value it was testing for (§2b); a test that sampled a
   counter mid-update, and so passed in isolation and failed in the full suite
   (§2c); and a multiple-of-four assertion in the Mesen script that a
   correctly clipped metasprite violates (§2d). **The pose defect is the only
   one that was in the ROM**; it is fixed, and `EmulatedEntityAnimation` was
   verified to fail on it before the fix was restored.

## 15. Recommendation for M1-D.1

**Settle the entity budget before starting M1-D.1.** Map transitions are
affordable on their own — a transition is a scene load, which already runs in
forced blank — but M1-D.2 needs rendered NPCs and the present budget allows
two.

In order:

1. **Lever 0**, the loop-invariant hoist. No scheduling risk, ~4,575 cycles,
   capacity 3 → **7**. It should not wait on a decision about anything else.
2. **Then evaluate levers 1 and 2**: raw capacity 7 → 9, production capacity
   3 → 5. Neither touches the streamer's schedule.
3. **Lever 3 stays deferred** unless 0–2 prove insufficient.
3. **Then M1-D.1**, on the approved capacity.
4. **Round-robin rendering order** before any crowded scene ships — bounded,
   deterministic, about 10 cycles, and it turns "three NPCs are invisible" into
   "twelve NPCs flicker".

If M1-D.1 is to proceed regardless, it can be done honestly provided interiors
and transitions are specified with **at most two visible NPCs per screen**, and
that constraint is recorded now rather than discovered in M1-D.2.
