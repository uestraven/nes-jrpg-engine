# M1-D.0 — closure

**Accepted by the Project Architect under Outcome B — target achieved with a
narrow margin.**

| | |
|---|---|
| Final accepted revision | **`012b318`** |
| Accepted ROM SHA-256 | **`d2b6612da0758edb70d7ca420a713289e80aa291daffc1ccdf5221b3f2aac958`** |
| Branch | **`m1d-behaviour-cache`** — local, not pushed, not merged |
| M1-C completion tag | **`m1c-complete`** at `9161f6c` — unaltered |
| Owner-accepted M1-C release ROM | `56bb22b5…` in `release-demo/` — not overwritten |

**M1-D.0 runtime engineering is complete.** No further entity optimization is
authorised. Lever 2 (world-pixel positioning) and Lever 3 (distributed row
preparation) were investigated and deliberately not implemented.

---

## 1. What M1-D.0 delivered

| Assignment | Lever | Delivered |
|---|---|---|
| **M1-D.0** | — | the entity table, the benchmark harness, the resource qualification and the streaming analysis |
| **008-A** | 0 | the loop-invariant camera-coordinate hoist, both staging loops — **−5,106 cycles** on a row crossing |
| **008-B** | 1 | selective OAM parking — **−1,075 cycles** per frame in steady state |
| **008-C / C.1** | — | the coordinate investigation, **two benchmark defects found and fixed**, and the corrected moving baseline |
| **008-C.2** | 4 | behaviour-definition caching — **+1,432** on the workload minimum, which closed the deficit |

### 1.1 The accepted resource envelope

**Eight active entities with three rendered, moving**, sustained over 36,232
frames:

| | |
|---|--:|
| Missed deadlines | **0** |
| Refused VRAM operations | **0** |
| Refused metasprites | **0** |
| VRAM queue high-water | **59 of 84** |
| Completed movement steps | **3,175** |
| Minimum sampled reclaimable idle, ≤3 rendered | **4,571** |
| **Reservation margin** | **+71** |
| Free internal RAM | **541 of 2,048** |

**This is a qualified synthetic resource envelope, not an unconditional
production capacity guarantee.**

---

## 2. Production constraints — binding on any future entity system

These are the architect's §2 conditions. A future production entity system
must respect them or independently qualify its alternative.

1. **Four rendered NPCs can violate the CPU reservation.** Four measured
   violations at four rendered — −511, −514, −489 and −161 cycles, every one a
   row-crossing frame. Four rendered plus the player is also five 16×16
   metasprites on a scanline, past the native four-metasprite limit. **Three
   rendered is binding on both axes.**
2. **Eight synchronized movement decisions during row streaming violate the
   reservation**, by **−567** cycles. The benchmark is safe from it only
   because it phases the behaviour timers (`ent_timer = slot * 8 + 8`). **A
   production behaviour system inherits that constraint.**
3. **A behaviour classification change must explicitly update `ent_beh`.**
   The cache has one initialization point, **no invalidation point and no
   runtime check** — by design, because a check would cost most of what the
   cache saves. Any production operation that changes an instantiated
   entity's class must write the byte itself.
4. **Sampled cycle measurements do not establish an exhaustive worst case.**
   The sustained run measured 1,200 of 36,232 frames instruction-level; the
   binding class was measured 23 times. The authoritative worst case comes
   from routes where *every* frame is measured, and the lowest of three such
   routes is the figure to plan against.

### 2.1 Carried forward unchanged

* `Q_BUDGET_WORLD = 84` and the queue-refusal contract.
* The 4,500-cycle future-system reservation. Today the figure it reserves for
  is **zero**.
* The **four-pixel** maximum residual palette seam.
* **1 px/frame** scrolling is the only qualified speed.
* **Four 16×16 metasprites per scanline, the player included.**
* The OAM publication lifecycle and the single DMA path.
* The NTSC MMC3 hardware contract.

---

## 3. What is NOT qualified, said plainly

1. **No production NPC behaviour exists.** The four classifications — stand,
   animate, pace horizontally, pace vertically — are a resource fixture.
2. **No visibility or activation management exists.** Over the sustained run
   **42.1%** of frames rendered more than three NPCs, because the fixture's
   NPCs pace and nothing stops them coming into view. Production visibility
   and activation policy is M1-D.2's subject.
3. **Entities do not collide with each other**; two may occupy one metatile.
4. **No physical hardware qualification.** Optional M9.
5. **The margin is +71 cycles**, inside this project's route-to-route
   variation. Three representative routes give +346, +346 and +71.

---

## 4. Evidence

| | |
|---|---|
| Reports | `M1D0_REPORT.md`, `M1D0A_REPORT.md`, `M1D0B_REPORT.md`, `M1D0C_REPORT.md`, `M1D0C2_REPORT.md` |
| Handoffs | `M1D0_HANDOFF.md`, `M1D0A_HANDOFF.md`, `M1D0B_HANDOFF.md`, `M1D0C_HANDOFF.md`, `M1D0C2_HANDOFF.md` |
| Analysis | `M1D0_STREAMING_ANALYSIS.md` |
| Measurements | `evidence/measurements/` — including the superseded figures, because a report that cannot be checked against its own inputs is not evidence |
| Authentic Mesen | `evidence/authentic/` — 382 checks, 0 failed |
| Final gate | `evidence/measurements/regression-gate-008c2.txt` — 529 tests, 0 failures, 0 errors, **0 skips** |

### 4.1 Defects this milestone found in its own evidence

Recorded because the credibility of the rest rests on them having been found
and reported rather than discovered later.

| | |
|---|---|
| **No benchmark NPC ever moved** through M1-D.0, 008-A and 008-B | `can_step` compared the raw `mt_flags` byte against `COLL_OPEN`; only 1 of 84 metatiles has a raw byte of 0. **Every CPU figure from that period describes stationary entities.** The root cause was a comment claiming `player_terrain_at` returns a decoded class |
| **The spawn clamp was unsigned** | seven placements across four populations sat at the far map edge instead of the near one |
| **Three measurement tools and the Mesen entity script each kept their own copy of the population count** | `frame_budget.py` died on state 9, `measure_entities.py` was two populations short, and the authentic script never visited the moving fixture while reporting 360 passing checks |
| **The qualification gate inherited `JRPG_QUICK`** | `JRPG_QUICK=1 make test` ran the gate with both stability runs skipped and reported `OK (skipped=3)` |
| **A per-entity cost was computed by division rather than slope** | 274/790/1,064 reported where the marginal costs are 288/948/1,236 |

---

## 5. Revised project direction — the architect's §3

The owner has approved a revised scope for the NES project:

* the NES project delivers a **complete reusable native JRPG engine** and a
  **polished 30–60 minute demonstration game**;
* the original 15–25 hour JRPG moves to a **separate future SNES engine**;
* all essential NES engine functionality and **every verification standard**
  are retained;
* **no speculative optimization** and no late-generation graphical ambition
  beyond demonstrated requirements;
* the remaining milestone specifications will be reassessed after M1 closes.

**M1-D.1 is not yet authorised.**
