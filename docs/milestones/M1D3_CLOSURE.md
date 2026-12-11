# M1-D.3 closure — entity collision and NPC movement

**Architecturally accepted and owner-accepted.** Assignment 012 §1.

| | |
|---|---|
| Accepted revision | `f8d7ad11c2f115648ced570696940012893c8f2f` |
| **Production ROM** | `2f49343374c01fce77b4fbcbc09d55f6acc4049871ec552d02d91dfae83d6816` |
| Gate | 705 / 705 passed, 0 failed, 0 errored, 0 skipped |
| Authentic Mesen | 35 items, 1,651 checks, 0 failed |
| Determinism | both ROMs byte-identical on a complete second build |

The report is `M1D3_REPORT.md`, the handoff `M1D3_HANDOFF.md`, the approved
proposal `M1D3_INVESTIGATION.md`, and the living description
`docs/architecture/ENTITY_COLLISION.md`.

---

## 1. Owner validation

Every item passed by hands-on play.

| | |
|---|---|
| Stationary NPC collision | **PASS** |
| Moving NPC collision | **PASS** |
| Blocked movement recovery | **PASS** |
| Non-solid NPC passage | **PASS** |
| Horizontal and vertical pacing | **PASS** |
| Essential route accessibility | **PASS** |
| Map transitions | **PASS** |
| Visual stability and performance | **PASS** |

---

## 2. A KNOWN PRESENTATION LIMITATION: stationary NPCs that animate

The owner observed:

> "I noticed a few NPCs standing still but with a walking animation. These
> NPCs were not mentioned during the test. I don't know if this is
> intentional."

**It is intentional, and the architect confirmed it independently.**
`ENT_BEH_ANIM` deliberately animates a stationary NPC, and it does so using
the **existing walking frames** because no dedicated idle frames exist. In
`anim_advance`, an entity with `ent_step == 0` is forced to `POSE_STAND`
**unless** its behaviour is `ENT_BEH_ANIM`, which is allowed to keep cycling
the walk poses in place.

So the NPCs in question are the authored `anim` ones: the village child, the
village cat (non-solid), the interior patron, and two on the overworld.

**This is recorded as a known presentation limitation, not a defect.** The
behaviour is correct against its own contract, and the engine has an
`EmulatedBlockedNpcAnimation` test that deliberately asserts it — an `anim`
NPC *must* keep cycling poses while standing, which is what separates it from
`still`.

**What it costs:** a figure that reads as walking on the spot. The cause is
the absence of idle artwork, not the animation logic.

**Dedicated idle animation may be considered during later artwork and
presentation work.** It is explicitly excluded from Assignment 012 (§15), and
animation behaviour was not changed during that assignment.

---

## 3. Corrections made to the M1-D.3 handoff at closure

Three statements in `M1D3_HANDOFF.md` were true when written and had been
superseded by the final architectural review. They are corrected in place,
each marked as superseded rather than silently rewritten:

1. **Pacing safety.** The handoff said the compiler's checks "turn on
   permanence, not on a radius", and that only `still`/`anim` NPCs are
   permanent obstacles. The review rejected that: a pacer is **not** assumed
   to vacate, and its bound is its **terrain-reachable segment**.
2. **The synthetic reservation failure.** The handoff listed it as
   outstanding and awaiting a decision, and said the stability test "must not
   be fixed". The decision was taken — the reservation is **3,750**, measured
   margin **+331**, zero violations. The handoff's claim that "collision
   costs ~490 there" is **withdrawn** as cumulative across three subsystems.
3. **The release directory.** The playtest instructions named
   `release-demo/`, which holds the preserved **M1-D.1** artifact
   (`56bb22b5…`) with **no collision at all** — so every check would have
   appeared to fail. The ROM to play is `build/jrpg-engine-demo.nes`.

---

## 4. Preserved artifacts

Untouched and not to be regenerated:

| | |
|---|---|
| M1-D.1 production ROM | `97597124…` |
| M1-D.2 production ROM | `3785232d…`, reproduced exactly from `e2d5acb` during M1-D.3's baseline comparison |
| `release-demo/jrpg-engine-demo.nes` | `56bb22b5…` |
| `release/m0-diagnostics.nes` | `9f095733…` |
| `evidence/owner-validation/` | owner-validated ROMs |
| `evidence/` | committed qualification evidence |

---

## 5. What M1-D.3 did not settle

Carried forward, from `M1D3_REPORT.md` §9:

* **M1-D.2's published 4,717 / +217 overworld figure is not reproduced** by
  the same unchanged tool on the same baseline ROM, which gives 5,347 twice.
  Unexplained.
* **The tightest measured frame leaves +23**, not +331 — frame 31225 at four
  rendered, beyond the qualified population on both axes.
* **The 490-cycle difference from 008-C.2's 4,571 is cumulative** across
  transition detection, NPC management and collision, and is not apportioned.
* **Two NPC movement decisions in one frame remain unobserved**, not proven
  impossible.
* **A pacer can be pinned** and its displacement is not clamped at run time.
