# Assignment 008-B — handoff

The twenty-one items §20 asks for, in its order. Figures are measured unless
labelled otherwise; `M1D0B_REPORT.md` carries the derivations.

**Scope delivered:** Lever 1 only — selective OAM parking.
**Not implemented, as required:** Lever 2, Lever 3, entity update staggering,
production NPC activation, production visibility management, NPC collision or
interactions, sprite rotation, map transitions, M1-D.1.

---

## 1. Pre-implementation OAM lifecycle investigation

`M1D0B_REPORT.md` §1, committed as **`c5dcc93`** before any runtime file
changed. Four findings decided the design:

| | |
|---|---|
| `ms_begin` parked the **64 Y bytes only**, not whole entries | so tile, attribute and X bytes of unoccupied entries were already stale in the baseline. Selective parking changes only how many Y bytes are written — which is why full 256-byte OAM equivalence survives it |
| **`oam_dirty` publishes nothing; `nmi_ready` does** | the handler DMAs only inside `lda nmi_ready / beq no_updates`, and `nmi_ready` is 0 throughout the main-loop body. You were right that `ms_end` ran before `ent_draw_all`; the consequence is milder than it looks — parking must finish before `wait_frame`, not before `oam_dirty` |
| `ms_count` already counts **hardware entries**, and occupied entries form a **strictly contiguous prefix** | a clipped quadrant branches away before the stores and the increment. So one byte of previous occupancy describes the occupancy exactly; no per-sprite metadata |
| Full occupancy is 64 entries, **byte offset 256 ≡ 0** | a loop bounded on `entry * 4` parks nothing at exactly the moment the most sprites need hiding |

Also established: both initialization paths write `$FF`, not zero, and **no
production path clears OAM after boot** — `ppu_clear_oam`'s only production
caller is reset.

## 2. Exact implementation changes

`M1D0B_REPORT.md` §2. Three source files plus one byte of state.

* **`ms_init`** (new) — parks all 64 entries, zeroes `ms_prev`. Called once
  from `world_main`.
* **`ms_begin`** — resets `ms_count` and nothing else.
* **`ms_end`** — parks entries `ms_count … ms_prev-1`, then sets
  `ms_prev = ms_count`, then sets `oam_dirty`. Bounded on the **entry index**
  with the multiply hoisted out of the loop.
* **`draw_player`** — a pure producer; `jsr ms_begin` and the `jmp ms_end`
  tail call removed.
* **`world_main`** — owns both ends: `ms_begin` → `player_draw` →
  `ent_draw_all` → `ms_end`.

## 3. Occupancy-state and initialization contract

| Term | Meaning |
|---|---|
| **previous occupancy** | `ms_prev` — entries `0 … ms_prev-1` may hold live sprites; **entries `ms_prev … 63` are guaranteed hidden** |
| **current occupancy** | `ms_count` — hardware entries placed by the composition being built |
| **completed composition** | both producers returned, `ms_end` parked the vacated entries, `ms_prev` set to `ms_count` |

**The invariant is established, not inherited:** `ms_init` parks the whole
buffer at startup. It would hold anyway from `reset_handler`'s `$FF` fill, but
not for a reason that survives someone reordering the boot path.

## 4. Composition finalization and publication contract

| Requirement | How |
|---|---|
| Cleanup before hand-off | `ms_end` is the last call of the main-loop body; `wait_frame` publishes at the start of the next |
| Occupancy describes the completed composition | written after the park loop, by its only writer, at the end of a finished composition |
| NMI cannot consume a partially cleaned buffer | `nmi_ready` is 0 throughout the body; an NMI during the park counts a miss and transfers nothing |
| A missed deadline cannot authorize incorrect cleanup | a miss means no DMA; the composition finishes and publishes one frame late. `ms_prev` only ever describes a completed composition |
| DMA sequence intact | unchanged |
| **DMA cost not falsely reported as reduced** | the NES still transfers a full 256-byte page every dirty frame. **Lever 1 reduces main-thread composition work only** |

## 5. Shrinking-population evidence

All ten §8 shapes pass, each inspected on the **first completed and presented
frame** after the decrease, on real OAM after DMA, requiring the live entries
to be exactly the prefix `0 … ms_prev-1` — so a stale tail **and** a hole
inside the prefix both fail. No buffer reset between the two compositions.

12→0 (40→4 entries) · 8→2 (36→12) · 4→0 (20→4) · five consecutive decreases
(40→36→28→20→12→4) · decrease-then-increase · constant active with decreasing
visible · constant visible with fewer quadrants · an NPC leaving the viewport
entirely · NPCs returning · a scene change after a crowded composition.

## 6. Clipping-induced shrink evidence

`M1D0B_REPORT.md` §4. 120 frames in each of four directions at 12 NPCs, the
prefix invariant checked on **every frame where the entry count falls**, with
an assertion that at least one fall occurred with the active and rendered
counts unchanged. Both hold.

**This is the case a population-based bound would get wrong**, which is why
`ms_prev` counts hardware entries.

## 7. Maximum-occupancy boundary results

Instrumented fixture, because 12 NPCs plus the player is 52 of 64 entries and
full occupancy is beyond what the benchmark composes:

**64→0 all parked · 64→1 only entry 0 live · 64→64 nothing parked · 4→64
nothing parked · 0→8 · 0→0 · an exhaustive sweep over (previous, current)
pairs.** All pass.

## 8. Negative-control results

`tools/break_park.py` adds one `inx`, bounding the park one entry short; built
isolated by `tools/isolated_build.sh`.

| | |
|---|---|
| Live sprites in the entries to be vacated | 40 before the shrink |
| New composition uses fewer entries | 40 → 4 |
| **Stale live entries left by the broken build** | **18** — entries 18–31 and 36–39 |
| Oracle detects it | **yes**; `compare_streams.py` reports **NOT EQUIVALENT on 1,337 of 1,420 frames** |
| Restoring the fix | **0 stale entries** |

The first build attempt **aborted** — `patch target not found exactly once (0)`
— because the worktree is built from the committed branch and the
implementation was uncommitted. The safeguard working as designed.

## 9. Rendering equivalence results

All 256 OAM bytes plus both nametables, both attribute tables, palette RAM, the
camera, the scroll shadows, PPUCTRL/PPUMASK, the cursors and the player state —
1,420 frames per comparison.

| Comparison | Graphics differ | Result |
|---|--:|---|
| state 0, player only (deadline-clean) | **0** | **EQUIVALENT** |
| state 1, +2 NPCs (deadline-clean) | **0** | **EQUIVALENT** |
| state 5, +12 NPCs (overloaded) | **0** | **EQUIVALENT** — deadlines 80 → 48 |
| state 7, +12 crowded (overloaded) | **0** | **EQUIVALENT** — deadlines 106 → 61 |
| negative control | 1,337 | **NOT EQUIVALENT** |

**Full byte equality, so §12's hidden-entry justification is not needed.**

**State 8 is not applicable** and first reported a false NOT EQUIVALENT: the
008-A baseline has no ninth population, so the tool's SELECT loop left it at
state 0 while the candidate ran eight NPCs — different populations, not
different rendering. `compare_streams.py` now refuses an unreachable
population. `M1D0B_REPORT.md` §6.2.

## 10. Before-and-after composition costs

| Routine | 008-A | **008-B** |
|---|--:|--:|
| `player_draw` (contained the park) | 1,990 | **875** |
| `ms_begin` | *(inside `player_draw`)* | **11** |
| `ms_end` | 11 | **26** steady |
| bookkeeping added | — | **+26** |
| **net saving, steady state** | — | **≈1,089** |

`ms_end` = **26 with no shrink, 34 + 21 × n for a shrink of n**, measured at
every magnitude. (An earlier edition gave a single `26 + 21n`, 8 cycles low on
every shrink; corrected under 008-C §13.) **Best 1,075 · typical 1,075 ·
worst −277.**

**The tradeoff:** the selective park costs more than the unconditional one at
**51 or more entries vacated** (1,105 against 1,101). The largest shrink a reachable workload produces
is 52→4 at **1,042 — still cheaper**. The regression needs a 16-metasprite
composition collapsing in one frame, which the benchmark cannot build.
Recorded because a production game with 16 metasprites could reach it.

## 11. Complete-frame CPU capacity comparison

| Population | 008-A worst idle | **008-B** | Overruns |
|---|--:|--:|---|
| player only | 8,025 | **9,100** | 0 → 0 |
| +2 NPCs | 5,812 | **6,856** | 0 → 0 |
| +4 NPCs | 3,673 | **4,695** | 0 → 0 |
| +6 NPCs | 1,255 | **2,266** | 0 → 0 |
| **+8 NPCs** | — | **57** | **8 → 0** |
| **+8 crowded** | — | **236** | **14 → 0** |
| +12 NPCs / +12 crowded | — | — | 29→21 / 30→28 |
| **8 active / 3 rendered** | not measurable | **3,659** | **0** |

## 12. Capacity retaining the reservation

| # | Capacity | 008-A | **008-B** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 6 | **7** |
| 2 | raw measured clean | 6 | **8** |
| 3 | **retaining the 4,500 reservation** | **2** | **4** |
| 5 | native OAM | 15 | 15 |
| 6 | **native scanline** | **4 metasprites total, player included** | 4 |
| 7 | entity table | 8 | 8 |

**Capacity 3 is 4, with only 195 cycles of margin.** Three NPCs clears the
reservation by ~2,400, and 195 is inside the route-to-route variation already
seen in this project. **Build on 3; record 4 as the measured ceiling.**

Capacities 1 and 2 are raw CPU and are **not** production rendering capacity.

## 13. Eight-active/three-rendered feasibility

**Now measured, not calculated** — benchmark state 8, confirmed by both Python
and authentic Mesen at 8 active / 3 visible / 3 rendered, 16 of 64 OAM entries,
peak 4 sprites per scanline with 0 lines over the limit and 0 dropped.

| | Cycles |
|---|--:|
| Worst complete-frame idle | **3,659** |
| Reservation | 4,500 |
| **Deficit** | **−841** |

**Lever 1 closed 1,720 of the 2,561-cycle deficit** — twice its 850 projection,
because the 008-A figure was calculated against a model and this is measured
against the configuration. The workload is **deadline-clean**; it is the
reservation it fails, not the frame.

**The reservation was not reduced, and Lever 2 was not implemented.**

## 14. Actual RAM impact

**Linked and measured:**

| | 008-A | **008-B** | Δ |
|---|--:|--:|--:|
| Zero page | 157 | **158** | **+1** |
| Working memory | 569 | **569** | 0 |
| Committed | 1,494 | **1,495** of 2,048 | +1 |
| **Free** | 554 | **553** | −1 |

One byte, `ms_prev`. The contiguous-prefix property means a single count
describes the occupancy exactly — 64 bytes of per-sprite metadata would be
waste.

**Computed, not linked:** the eight-slot production proposal with Levers 0
and 1 — zero page 157, working 525, committed 1,450, **598 free**. No
eight-slot build has been linked.

**Stack:** deepest `$01F3`, 12 bytes of 256, **margin 244** — one level
shallower than 008-A, because `ms_begin`/`ms_end` are now called from
`world_main` rather than nested in `draw_player`.

## 15. Regression results

```
Ran 480 tests in 2332.310s

OK
```

**480 tests, 0 failures, 0 errors, 0 skipped, exit 0** — the qualification
gate, including both 36,230-frame stability runs. `HostRunTiers` (3 tests)
was added after that run and verified on both paths, giving **483** in total.

**Run tiers.** Two tests of 480 are 25 of the gate's 39 minutes, and the gate
was run five times across 008-A and 008-B where one was required.
`make test-quick` now runs everything except the two stability runs in
**17 minutes** and reports its skips so it cannot be mistaken for the gate;
`HostRunTiers` checks the guard is inert on the gate path, that exactly two
tests sit behind it, and that the gate target does not set `JRPG_QUICK`.
`M1D0B_REPORT.md` §10.3.

**The first run failed with two failures, and neither was a ROM defect:**

1. **The pinned boundary moved for the second time.** It pinned four entities
   at M1-D.0; Lever 0 made four clean so it moved to eight; **Lever 1 has made
   eight clean too**, so it failed again and moves to **twelve**. Twice now it
   has been the only check that objected to a capacity claim going stale.
2. **A hardcoded copy of a ROM constant went stale.** Adding the 8/3 fixture
   made the ROM nine populations, so a test that pressed SELECT eight times
   landed on state 8 instead of wrapping to 0. The test was right and my
   constant was wrong; it now **parses** `ENT_BENCH_STATES` and
   `ent_bench_counts` from the sources and asserts they agree.

New tests: `EmulatedSelectiveParking` (8), `EmulatedSelectiveParkingClipping`
(2), `EmulatedSelectiveParkingBoundary` (7), `EmulatedSelectiveParkingNegativeControls`
(2), plus one added positive boundary case.

## 16. Authentic Mesen results

| Item | Checks | Failed |
|---|--:|--:|
| `world` | 103 | 0 |
| `world-player` | 72 | 0 |
| `world-scroll` | 13 | 0 |
| `world-seam` | 25 | 0 |
| `world-entities` | **112** | 0 |
| `world-timing` | 13 | 0 |
| `world-stress` | 22 | 0 |
| **total** | **360** | **0** |

Pixel seam **max run 4 px** across 33 conditions — the accepted bound holds.
Sprite limitations intact; no enhanced sprite capability used.

## 17. Sustained workload results

36,232 frames at the qualified two-NPC population, concurrent with streaming:

| | 008-A | **008-B** |
|---|--:|--:|
| Missed deadlines / refused VRAM / refused metasprites | 0 / 0 / 0 | **0 / 0 / 0** |
| Queue peak | 59 of 84 | **59 of 84** |
| **Reservation violations** | **0** | **0** |
| Frames with both NPCs rendered | 22,675 (62.6%) | **22,675 (62.6%)** |
| Row / column crossings with both rendered | 1,890 / 280 | **1,890 / 280** |
| **Min idle, ROW crossing + both rendered** | 5,980 (+1,480) | **7,030 (+2,530)** |
| Palette errors away from the accepted seam | 0 | **0** |

**+1,050 cycles on the binding class.** The player-only 36,230-frame run is
retained and unchanged.

## 18. Determinism results

`make world-validate` — both builds byte-identical.
ROM SHA-256 **`28c22def7d3a7d9158c2dbe28337e7e3714e1beea1b9778ffa910289ac6fe64f`**.

## 19. Remaining limitations

1. **The 8/3 target still fails the reservation by 841 cycles.** Deadline-clean,
   but not reservation-clean.
2. **Capacity 3 is 4 with only 195 cycles of margin.** Build on 3.
3. **Four metasprites per scanline, player included.** Three NPCs plus the
   player is *at* the limit, not below it; four NPCs plus the player exceeds
   it. **No population at or below four NPCs is inherently flicker-free.**
4. **The selective park regresses at 51 or more entries vacated** (−277 at
   64→0).
   Unreachable today; reachable if `ENT_MAX` rises past 15.
5. **Only 1 px/frame scrolling is qualified.**
6. **Behaviour is synthetic**, and state 8 implements no production activation
   or visibility management — it is a resource fixture.
7. **The sampled channel cannot establish a run's minimum**; the condition
   sweep is authoritative.
8. **The palette oracle reports the accepted seam as an error at some scroll
   phases**, because it resolves quadrants rather than pixels.
9. **No physical hardware qualification.** Optional M9.

## 20. Recommendation concerning Lever 2

**Proceed to Lever 2, and expect it to close the gap.**

| | Cycles |
|---|--:|
| 8/3 deficit after Lever 1, **measured** | **841** |
| Lever 2's estimate at 8 active (8 × ~120) | **~960** |
| **Projected residual** | **+119 — a surplus** |

That is a projection, not an outcome, and it is the first time the 8/3 target
has looked reachable from measurements rather than hope. Two cautions:

* **The projection is thinner than it looks.** 119 cycles of surplus against a
  960-cycle estimate means Lever 2 must deliver ~88% of its estimate. Lever 1
  delivered 126% of its own, but Lever 0 delivered 111% while its *first*
  implementation delivered only 61% — the restore-routine version. An
  implementation that stores world-pixel positions but still converts them per
  use would land in that range.
* **Lever 2 costs RAM where Levers 0 and 1 cost almost none** — two bytes per
  entity, so 16 at `ENT_MAX = 8` and 24 at 12. Affordable against 598 free,
  but it is the first lever that scales with capacity.

**If Lever 2 lands as estimated, the production recommendation becomes 8
active with 3 rendered**, which is a usable village interior and the target
the architecture was proposed for. If it underdelivers, the fallback is 3
rendered with 8 active simulated — already measured and only 841 short.

## 21. ROM identity and Git commit identifiers

| | |
|---|---|
| M1-C completion tag and revision | **`m1c-complete`** at **`9161f6c`** — unaltered |
| Owner-accepted release ROM | **`56bb22b5…`** in `release-demo/` — not overwritten |
| M1-D.0 qualification revision | **`320e7fd`** |
| 008-A accepted revision | **`522ec8f`** |
| 008-A ROM SHA-256 | `962721a815779d06353ac2a280e80a146eb2def945584a6cbf6e2f90e57dd9d2` — reproduced exactly by the isolated build |
| Branch | **`m1d-oam-optimization`**, from `522ec8f` |
| Investigation commit | **`c5dcc93`** |
| Implementation commit | **`4ac3b28`** |
| Final commit | **`343a9f6`** |
| **008-B ROM SHA-256** | **`28c22def7d3a7d9158c2dbe28337e7e3714e1beea1b9778ffa910289ac6fe64f`** |
| Pushed or merged | **no** |
