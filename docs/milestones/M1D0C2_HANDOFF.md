# Assignment 008-C.2 — handoff

The twenty items §21 asks for, in its order, plus the items the sustained
acceptance adds. `M1D0C2_REPORT.md` carries the derivations.

**Scope delivered:** Lever 4 only — behaviour-definition caching.

**Not implemented, as required:** Lever 2, Lever 3, general-purpose ROM
caching, sprite composition redesign, entity update staggering, production NPC
activation, production visibility management, production NPC collision,
dialogue or interaction dispatch, map transitions, M1-D.1, and the parallel
qualification tooling of 008-C.3.

**Unchanged:** the 4,500-cycle reservation, `Q_BUDGET_WORLD = 84`, the
four-pixel seam bound, 1 px/frame movement, native sprite limits, the OAM
publication lifecycle, the NTSC MMC3 hardware contract, every completion tag,
and the owner-accepted M1-C release package. No emulator-specific runtime
extension was added.

---

## 1. Exact runtime changes

Three source files, **12 bytes of RAM**, one routine deleted.

* **`ram_world.s`** — `ent_beh: .res ENT_MAX`, linked at **`$0634`–`$063F`**:
  one page, so `lda ent_beh, x` is 4 cycles for every slot and never pays the
  "oops" cycle.
* **`world.inc`** — `.global ent_beh`.
* **`entity.s`** —
  * `ent_init` clears it in the loop that already clears `ent_flags`;
  * `ent_set_state` initializes it beside the existing `ENT_DEF_FLAGS` read,
    three instructions, **12 cycles per entity once per spawn**;
  * `behaviour` and `anim_advance` read it with `lda ent_beh, x`;
  * **four `ldx cnt1` reloads removed**;
  * **`def_byte_beh` deleted**, 76 lines.

`ent_def` and `ENT_DEF_BEH` are both retained. **Entire ROM definition
records are not cached** — one field is.

## 2. Cache ownership and initialization contract

| | |
|---|---|
| Authoritative source | the ROM definition record |
| Written with a real value | **`ent_set_state`'s spawn loop, and nowhere else** |
| Cleared | `ent_init`, to `ENT_BEH_STILL` (= 0, the value the removed routine returned for a free slot) |
| **Invalidation points** | **none** |
| Read | `behaviour`, `anim_advance` |

**Invariant:** for every active entity, `ent_beh` equals the behaviour field
of its ROM definition record.

Inactive slots are **intentionally irrelevant** — `ent_update_all` cannot
reach them — **and cleared anyway**, so equivalence does not depend on that
staying true.

**THE FUTURE REQUIREMENT, stated as a liability rather than a footnote.** Any
production operation that changes an *instantiated* entity's behaviour
classification must write `ent_beh` at the same time. There is deliberately no
per-frame invalidation and no runtime check — one would cost most of what the
cache saves. The protection is `EmulatedBehaviourCache`.

## 3. Register and flag preservation analysis

Committed **before** any runtime file changed (`9ebcee9`), as 008-A and 008-B
were.

| | Finding |
|---|---|
| X at both call sites | **the slot index, provably** — `ldx cnt1` sets it and nothing between that and the `jsr` writes X. So the 4-cycle replacement needs no reload |
| Flags | the value is consumed by a `cmp` on the next instruction at both sites, and `cmp` sets N, Z and C itself. **The flags `def_byte_beh` returned were dead on arrival** |
| Y, `tmp0`, `tmp1`, `ptr` | destroyed before, **untouched now** — a relaxation, so no caller can break |
| Four reloads removed | `behaviour`'s `pace_v:` and `pace_h:`, both of `anim_advance`'s. All four existed only because the removed routine destroyed X |
| Two reloads **kept** | after `jsr can_step` (it really does destroy X), and at `ent_update_all`'s `animate:` (removing it would make `anim_advance`'s precondition depend on `step_advance`'s internals) |

**The 008-C.1 projection of 1,314 was conservative**: it counted the 86 → 4
change on 16 calls but not the `jsr`/`rts` pairs or the four reloads.

`REFERENCES.md` now carries the NESdev *CPU addressing modes* page with the
date read (**2026-12-08**): `a,x` is **"4+"**, the plus being page wrapping on
reads, and *"Store instructions always have this 'oops' cycle."* That is what
settles the page-crossing question §6 raises.

## 4. Cache-versus-ROM oracle results

`EmulatedBehaviourCache`, **11 tests**. The oracle reads the definition
records through the CPU bus and knows nothing about `ent_set_state`.

| | |
|---|--:|
| Classifications verified against ROM records | **68** |
| Populations | **all 10** |
| Behaviour classes observed | **all 4** |
| Disagreements | **0** |

Includes correctness **at `ent_update_all`'s entry on the first frame after
instantiation** — a cache initialized one frame late fails there and passes a
later check.

## 5. Entity-slot reuse results

The 8 → 9 transition changes the classification of **seven of eight slots**.
Verified in both directions, repeatedly, and through a 12 → 2 → 12 shrink and
growth sequence. **0 disagreements.** The one slot that does not change is
asserted to be in the minority, so the test cannot pass on coincidence.

## 6. Negative-control results

Three real builds from the candidate revision via `tools/isolated_build.sh`,
each checked by `tools/check_cache.py` with **both** detectors.

| Control | Cache vs ROM | Moved | Stepping frames | Animated | ROM SHA-256 |
|---|--:|--:|--:|--:|---|
| missing initialization | **50/68** | 0 | 0 | 0 | `55ded346…` |
| wrong field copied | **67/68** | 1 | 77 | 1 | `c85508c1…` |
| stale on slot reuse | **46/68** | 1 | 72 | 1 | `b4b8894e…` |
| **the candidate** | **0/68** | **7** | **470** | **8** | `d2b6612d…` |

Three genuinely different wrong answers, none leaving effective behaviour
unchanged. The repository build was verified unchanged afterwards.

`EmulatedBehaviourCacheNegativeControls` (4 tests) keeps the capability in the
suite. **One of them caught my own wrong assumption**: the cached class
governs the movement **decision**, not the **advance** of a step already
running, so in-flight steps must drain before the effect is visible.

## 7. Movement and rendering equivalence — reported independently, §3 of the acceptance

**These are two different tools, two different routes and two different
observables. Neither supersedes the other.**

### 7a. `compare_entities.py` — entity state, 14 fields

Fields: `ent_def`, behaviour classification, metatile, signed offsets, derived
world pixel, direction, step counter, behaviour timer, animation timer, pose,
flags, plus movement attempt/accept/refuse counts. The baseline has no cache,
so its classification is derived the way the baseline derives it.

| State | Route | Baseline missed | Candidate missed | Identical | Verdict |
|---|---|--:|--:|---|---|
| 0 player only | mixed | 0 | 0 | 456/456 | **EQUIVALENT** |
| 1 (+2) | mixed | 0 | 0 | 458/458 | **EQUIVALENT** |
| 2 (+4) | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| 4 (+8) | mixed | **1** | 0 | 9/459 | **NOT EQUIVALENT — overloaded** |
| 4 (+8) | horizontal | 0 | 0 | **440/440** | **EQUIVALENT** |
| 5 (+12) | mixed | 31 | 4 | 17/426 | **NOT EQUIVALENT — overloaded** |
| 5 (+12) | horizontal | 4 | 0 | 9/436 | **NOT EQUIVALENT — overloaded** |
| 6 (+8 crowded) | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| 7 (+12 crowded) | horizontal | 0 | 0 | **440/440** | **EQUIVALENT** |
| 8 stationary mixed | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| 9 moving mixed | mixed | 0 | 0 | **460/460** | **EQUIVALENT** |

Every NOT EQUIVALENT is a population where the **baseline** missed a
deadline, which makes it skip a main-loop body and fall one animation frame
behind. **State 5 has no deadline-clean route on the baseline** and is
reported only as overloaded.

### 7b. `compare_streams.py` — presentation, 1,420 frames each

All 256 OAM bytes, both nametables, both attribute tables, palette RAM, the
committed camera, the scroll shadows, PPUCTRL/PPUMASK, the streaming cursors
and the player's state.

| State | Frames | Baseline missed | Graphics differ | Scalars differ | Verdict |
|---|--:|--:|--:|--:|---|
| 0 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |
| 1 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |
| 2 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |
| 4 | 1,420 | **1** | **0** | **0** | **EQUIVALENT** |
| 6 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |
| 8 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |
| 9 | 1,420 | 0 | **0** | **0** | **EQUIVALENT** |

**State 4 is presentation-equivalent on this route even though the baseline
missed one deadline on it, while the entity comparison found animation-timer
divergence at the same population on its route.** Both results stand. They
differ because the routes differ and because a one-frame animation phase shift
need not reach the compared frame's OAM. **The stronger result does not
license dropping the weaker one.**

### 7c. Two harness errors, both of which produced false differences

* **Legs measured in main-loop iterations, not frames.** The faster candidate
  reached an iteration count at a different point within a frame; the
  inter-leg pause then left the builds a frame out of phase. Six "differences"
  at state 1, all slot 0's VISIBLE/DRAWN bits as an NPC crossed the viewport
  edge.
* **Samples paired by list position.** One sample landing across a window
  edge shifted the whole tail. Samples are now tagged with the ROM's own
  `frame_count` and paired by it, with non-overlapping counts printed.

Both fixes made the comparison **stricter**. No oracle was weakened.

## 8. Gross and net cycle savings

| | Cycles |
|---|--:|
| `def_byte_beh` per call, measured | **86** |
| Gross removed on the binding frame | **1,378** (16 calls) |
| Replacement, 16 × `lda ent_beh, x` | **64** |
| `jsr`/`rts` pairs removed | 12 per call |
| Four `ldx cnt1` reloads removed | 12 |
| **Added at spawn**, per entity, once | **12** |

`ent_update_all` over 280 frame-aligned pairs: **mean 2,094 → 878 (−1,216)**,
max 2,434 → 1,264 (−1,170). `ent_draw_all` unchanged (mean +5).

## 9. Frame-aligned baseline and candidate comparison — §1 of the acceptance

**Kept apart from the improvement in the workload minimum, as required.**

280 frames, each measured instruction-level on **both** builds, paired by the
ROM's frame counter. 0 overruns and 0 incomplete samples on either side.

| | Cycles |
|---|--:|
| **minimum** net saving | **+909** |
| **median** (typical) | **+1,263** |
| mean | +1,211 |
| **maximum** | **+1,460** |

| Condition | min | median | max | frames |
|---|--:|--:|--:|--:|
| row crossing | +924 | +1,265 | +1,449 | 18 |
| column crossing | +910 | +1,101 | +1,362 | 17 |
| **no entity moving** | **+1,348** | +1,448 | +1,460 | 52 |
| **at least one moving** | **+909** | +1,104 | +1,362 | 228 |

## 10. The actual binding frame and reservation margin

**Both identities retained.**

| | Baseline | Candidate |
|---|---|---|
| `frame_count` | **146** | **116** |
| crossing / rendered / **moving** | row / 3 / **0** | row / 3 / **1** |
| reclaimable idle | **3,517** (−983) | **4,949** (+449) |
| `ent_update_all` | 2,288 | **853** |

**Improvement in the workload minimum: +1,432** — different frames, so a
workload property, not a per-frame saving.

Cross-checked: the baseline's binding frame on the candidate is **4,966**
(+1,449); the candidate's binding frame on the baseline is **3,675** (+1,274).

**Why it moved:** a moving entity skips `anim_advance`'s class read, so it had
one lookup to remove where an idle entity had two. The cache helps idle
entities ~340 cycles more, which is exactly enough to swap the classes.

**THE AUTHORITATIVE MARGIN IS +71**, from the 36,232-frame sustained run's
worst measured three-rendered frame (**4,571**). It supersedes the 440-frame
classified route's 4,846 (+346) and `measure_synchronized`'s 4,846, because it
is worse and all three are measured. The shorter routes cover a small part of
the map.

## 11. Synchronized expensive-workload measurements

**Representative** (read-only, 460 frames, every frame measured): **0
reservation violations**, worst **4,846** (+346). At most **2** movement
decisions in one frame, and **zero** frames with a decision *and* a row
crossing.

**Instrumented bounds** (entity RAM written; upper bounds on cost, not
reachable workloads, no frequency inferable):

| Forced condition | Row | Column |
|---|--:|--:|
| all 8 **decide** | **3,933 (−567)** | 5,154 (+654) |
| all 8 complete a step | 6,579 (+2,079) | 7,406 (+2,906) |
| all 8 mid-step | 4,801 (+301) | 6,167 (+1,667) |

**The shortfall is reported, not buried.** Seven simultaneous movement
decisions in a row-crossing frame exceed the reservation by 567 cycles. The
recommended workload is safe from it because the fixture **phases the
behaviour timers** (`ent_timer = slot * 8 + 8`) — a constraint a production
behaviour system inherits.

## 12. Updated population capacity boundary

| Population | Worst idle | Overruns |
|---|--:|--:|
| +4 | 5,344 | 0 |
| +6 | 3,218 | 0 |
| **+8** | **1,367** | **0** |
| +8 crowded | 1,482 | 0 |
| **+12 crowded** | **306** | **0** |
| **+12 distributed** | 104 | **4** |

The pin moved a **fourth** time, to twelve. Both assertions moved together:
the negative pin holds **state 5**, the positive list is **four, six, eight
and twelve-crowded**. Neither test was deleted.

| # | Capacity | 008-C.1 | **Candidate** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 7 | 7 |
| 2 | **raw measured deadline-clean** | 6 | **8** distributed, 12 crowded |
| 3 | retaining the reservation | 4 (+133) | **4 (+844)** |
| 4 | **sustained-qualified** | *none* | **3 rendered / 8 active, +71** |
| 5 | native OAM | 15 | 15 |
| 6 | native scanline | 4 total, player included | unchanged |
| 7 | entity table | 8 / 12 | unchanged |

Capacities 1 and 2 are raw CPU and **are not production rendering capacity**.

## 13. Sustained mixed-population results — §2 of the acceptance

**Coverage by channel, stated beside every figure:**

| Channel | Frames | What it establishes |
|---|--:|---|
| EXHAUSTIVE | **36,232** | deadlines, refusals, errors, queue peak, population, rendered and moving counts, every metatile change |
| INSTRUCTION-LEVEL | **1,200** (30 bursts × 40) | complete-frame cycle accounting — the only basis for any idle figure |
| SAMPLED ORACLES | **30** | tile oracle, palette oracle, OAM prefix invariant |
| END-OF-RUN | once | aggregates, camera limits |

**Exhaustive:** 0 missed deadlines · 0 refused VRAM · 0 refused metasprites ·
0 engine errors · queue **59 of 84** · 8 active throughout · **3,175 completed
steps** (DOWN 681, LEFT 906, RIGHT 908, UP 680) · 1,745 row and 2,045 column
tile lines · **553** row crossings with 3 rendered, **443 with movement** ·
**864** column crossings with 3 rendered · 0 stale OAM entries · 0 off-seam
palette errors.

**Instruction-level, with exact sample counts — 443 row crossings coincided
with movement and 23 of them were cycle-measured:**

| Class | Worst idle | Margin | **Measured** |
|---|--:|--:|--:|
| any measured frame | 3,986 | −514 | 1,200 |
| **exactly 3 rendered** | **4,571** | **+71** | **343** |
| ROW crossing + 3 rendered | 4,571 | +71 | **24** |
| **ROW + 3 rendered + MOVING** | **4,571** | **+71** | **23** |
| COLUMN crossing + 3 rendered | 6,128 | +1,628 | **26** |
| no entity moving | 4,011 | −489 | 214 |

**Reservation violations within the recommended workload (≤3 rendered): 0.**

**The four violations at four rendered NPCs — §1 of the acceptance, recorded
in full and not reclassified:**

| Frame | Idle | Margin | Rendered | Crossing | Moving |
|--:|--:|--:|--:|---|--:|
| 14,440 | 3,989 | **−511** | 4 | row | 1 |
| 20,424 | 3,986 | **−514** | 4 | row | 1 |
| 26,407 | 4,011 | **−489** | 4 | row | 0 |
| 31,225 | 4,339 | **−161** | 4 | row | 3 |

**These establish that eight-active / three-rendered must not be generalized
to eight-active / four-rendered operation.** Four rendered plus the player is
five metasprites on a scanline, already past the native limit — the CPU
reservation and the sprite limit are crossed by the same frames. **Three
rendered is binding on both axes.** 42.1% of frames rendered more than three,
because the fixture's NPCs pace and nothing manages visibility; production
visibility and activation policy is M1-D.2's subject. **The route was not
adjusted to avoid them.**

## 14. Actual linked RAM impact

| | 008-C.1 | **Candidate** | Δ |
|---|--:|--:|--:|
| Zero page | 158 | **158** | **0** |
| Working memory (BSS) | 569 | **581** | **+12** |
| Committed | 1,495 | **1,507** of 2,048 | +12 |
| **Free** | 553 | **541** | **−12** |
| Stack high-water | `$01F3` | **`$01F3`**, margin 244 | 0 |

One byte per entity. Exactly the §16 expectation. **Computed, not linked:**
the eight-slot production proposal gives **590 free**.

## 15. Full regression results

```
Ran 529 tests in 3199.868s

OK
```

**529 tests, 0 failures, 0 errors, 0 skips, exit 0** — the serial
qualification gate, including all three 36,230-frame stability runs. Verbatim
in `evidence/measurements/regression-gate-008c2.txt`.

**THE GATE WAS RUN WITH `JRPG_QUICK=1` DELIBERATELY EXPORTED INTO IT**, so
this single run is also the live proof of the §17 fix: before it, that
environment would have made the gate skip both stability runs and report
`OK (skipped=3)`. It reported a bare `OK`. (The two occurrences of the word
"skipped" in the log are test *output* — `double updates 0, skipped 0` and
`attribute writes skipped 20038` — not unittest skips.)

**The first gate run of this assignment failed with two failures, and both
were in my own new test code rather than the ROM:**

1. **The tile oracle ran mid-VRAM-update.** `sync_to_dma` stops at
   `queue_flush`'s *entry* — after the OAM DMA and **before** that frame's
   VRAM queue is drained. That is the right point to read OAM and the wrong
   point to read the nametable, so the oracle compared a camera that had
   advanced against a nametable still missing that frame's queued tile
   writes: 30 wrong tiles at frame 6,000 and 4 at frame 27,600. The
   background oracles now run first on a settled frame with
   **`ppubuf_len == 0` asserted**, and the OAM prefix check runs afterwards
   at the DMA point. Not a streaming defect, and the assertion means the
   error cannot recur silently.
2. **`test_the_entity_table_is_a_fixed_capacity_allocation` counted eleven
   per-entity arrays and found twelve.** Rather than bump the number it now
   **names** all twelve: a bare count would be satisfied by any twelfth
   array, including one added by accident, and a per-entity array is a
   deliberate RAM decision recorded in three places.

Tests added by this assignment (**494 → 529**, +35 since the 008-C.1
closure's 510):

| Class | Tests | What |
|---|--:|---|
| `EmulatedBehaviourCache` | **11** | §8 — the cache against the ROM records |
| `EmulatedBehaviourCacheNegativeControls` | **4** | §9's detection capability, in-suite |
| `EmulatedMovingEntityStability` | **1** | §15 — the 36,232-frame sustained run |
| `HostRunTiers` | **+2** | the effective gate-integrity check and the named long runs |
| `HostBenchmarkLabels` | 4 | carried from 008-C.1 |

`HostRunTiers` now pins **three** long runs and names each one, so a guard
moving to the wrong test fails as well as a count changing.

## 16. Authentic Mesen results

| Item | Checks | Failed |
|---|--:|--:|
| `world` | 103 | 0 |
| `world-player` | 72 | 0 |
| `world-scroll` | 13 | 0 |
| `world-seam` | 25 | 0 |
| `world-entities` | **134** | 0 |
| `world-timing` | 13 | 0 |
| `world-stress` | 22 | 0 |
| **total** | **382** | **0** |

Pixel seam **max run 4 px** across 33 conditions — the accepted bound holds.
Sprite limitations intact; no enhanced sprite capability used.

Authentic movement, read-only: state 9 — **7 of 8 entities changed metatile,
34 completed steps, 516 frames with a step in progress**; state 8 — **0, 0,
0**, so the stationary fixture remains comparable with the pre-movement
measurements.

## 17. Determinism results

`make world-validate` — both builds **byte-identical**.

| | |
|---|---|
| ROM SHA-256 | **`d2b6612da0758edb70d7ca420a713289e80aa291daffc1ccdf5221b3f2aac958`** |
| PRG SHA-256 | `55e95869f12e71e78467876bb979020ad80f7516f158a080688d4f35235118f0` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |

## 18. Remaining limitations

1. **The margin is +71 cycles** on the authoritative sustained channel —
   below the architect's preferred ~500 and inside this project's
   route-to-route variation. **Build on three rendered NPCs.**
2. **Eight active with FOUR rendered violates the reservation** by up to 514
   cycles, and also exceeds the native four-metasprite scanline limit. Not a
   qualified population.
3. **One instrumented bound falls short**: eight simultaneous movement
   decisions on a row crossing leave 3,933 cycles (−567). Unreachable under
   the fixture's phased timers; **a production behaviour system must preserve
   that phasing.**
4. **The cache has no invalidation point and no runtime check.** A production
   operation that changes an instantiated entity's class must write `ent_beh`
   itself. This is the design's one liability.
5. **The sampled channel measured 1,200 of 36,232 frames.** Its minimum is a
   sample's minimum. The binding class was measured 23 times.
6. **42.1% of sustained frames rendered more than three NPCs**, because
   nothing manages visibility. Production visibility management is out of
   scope.
7. **Behaviour is synthetic** — stand, animate, pace horizontally, pace
   vertically. No production NPC behaviour is qualified.
8. **Only 1 px/frame scrolling is qualified.**
9. **The spare-loop counter is advisory** and asserts nothing.
10. **State 5, twelve distributed entities, has no deadline-clean route on the
    baseline**, so its equivalence is reported only as overloaded.
11. **No physical hardware qualification.** Optional M9.

## 19. Recommended architectural outcome

**Outcome B — target achieved with a narrow margin.**

| | Cycles |
|---|--:|
| Reservation | 4,500 |
| Worst measured three-rendered frame, sustained | **4,571** |
| **Margin** | **+71** |

The moving eight-active / three-rendered workload **retains the reservation
and passes sustained qualification**. The additional margin is **+71**, below
the preferred 500.

Route variation is the honest caveat: three independently measured
representative routes give **+346**, **+346** and **+71**, and the spread is
the coverage of the map rather than noise in the measurement. The lowest is
the one to plan against.

**Per §19B, Lever 2 was not implemented and no further optimization is
recommended.** The decision on whether +71 and the 4,500-cycle future-system
reservation are together sufficient is the architect's.

What this does *not* claim: that four rendered NPCs are affordable (they are
not, on either axis); that any production NPC behaviour is qualified; or that
a production visibility system would reproduce this rendered-count
distribution.

## 20. ROM SHA-256 and Git commit identifiers

| | |
|---|---|
| M1-C completion tag | **`m1c-complete`** at **`9161f6c`** — unaltered |
| Owner-accepted release ROM | **`56bb22b5…`** in `release-demo/` — not overwritten |
| M1-D.0 qualification baseline | `320e7fd` |
| 008-A accepted | `522ec8f` |
| 008-B final | `da81df6` |
| **008-C.1 accepted baseline** | **`285d542`**, ROM `58eb9d9f…` — reproduced exactly by the isolated build |
| Branch | **`m1d-behaviour-cache`**, from `285d542` |
| Pre-implementation analysis | **`9ebcee9`** |
| Implementation and oracle | **`ff155a3`** |
| Qualification evidence | **`239c3f1`** |
| Qualification and handoff | **`39edf4e`** |
| Final | **`__FINAL__`** |
| **Candidate ROM SHA-256** | **`d2b6612da0758edb70d7ca420a713289e80aa291daffc1ccdf5221b3f2aac958`** |
| Negative-control ROMs | `55ded346…`, `c85508c1…`, `b4b8894e…` — detached worktrees |
| Pushed or merged | **no** |

---

## Correction to the 008-C.1 handoff

**The four-NPC margin recorded there is wrong.** `M1D0C_HANDOFF.md` §5b and
`M1D0C_REPORT.md` §3c give capacity 3's margin as **195 cycles**, carried
over from 008-B. The corrected baseline measured **133**. Both documents have
been corrected in place and annotated; the 008-C.2 figure is **+844**.
