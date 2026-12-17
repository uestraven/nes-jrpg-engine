# BPI-001-R2 — victory trigger scope correction, for targeted verification

**ROM:** `BPI-001-R2-celestina-presentation-demo.nes`
**SHA-256:** `486b59299423d93da3fcbf9587e9d7bf682e9d162ec5c77620568c54fe1437a0`
**Source revision:** `629d98f` on `ch001d-celestina-integration`
**Built by:** `game/celestina-demo/build-bpi001-r2.sh`, clean tree,
manifest `working_tree_dirty: false`, build id `629D98F2`

**R1 is here for comparison:** `BPI-001-R1-for-comparison.nes`,
`3c5638e696af5667a9cd181eb5d9a390d787358677944da657be44c1e2aca2c1` — the
ROM whose pacing you approved. **That approval remains valid: R2 changes no
pacing parameter.**

**NOT ACCEPTED.** Submitted for targeted verification of the victory trigger
correction. Not merged, no tag, nothing published.

---

## The correction

The absence of living enemies no longer triggers a victory presentation.

| | |
|---|---|
| Removed | `bt_enemies_alive`, the enemy-liveness derivation, and the victory arm of `bt_pose_rest`. Its ladder is now **KO > WEAK > idle** |
| Retained | the approved artwork, its six compiled tiles per slot, and the compositor path — **unchanged** |
| Deferred | authentic activation, to an authoritative battle outcome producer |
| Preserved | `cb_outcome` — **one write site**, `cb_initialize`'s zeroing to "none", still asserted zero by `world-combat` |
| Preserved | **R1's pacing in full** — 48 frames, 32-pixel reach — and every other behaviour |

**The trigger is removed, not gated.** A gate on a condition no producer
writes is a trigger waiting to be re-enabled by accident.

**And the pose left the resting-pose refresh set, which is what retains the
renderer support rather than removing it.** That set is exactly the poses
`bt_pose_rest` can produce. Had victory stayed in it, an explicitly written
victory would be overwritten by an idle on the very next frame — making the
approved artwork unreachable even to the outcome producer activation is
deferred to. Out of the set, a written victory is **held**.

## What to verify — about a minute

Enter a battle with `SELECT` + `A` on the **same frame** and defeat the whole
formation; each enemy takes two or three hits, about a dozen turns.

| | |
|---|---|
| **When the last enemy falls** | the party must **not** salute. Each member holds the pose its own condition calls for |
| **The target pointer** | still skips defeated enemies — BPI-001-A, unchanged |
| **The action** | still 48 frames at the same reach — R1, unchanged |
| **`DEFEND`** | still holds formation |
| **The full name** | `CELESTINA`, nine characters — BPI-001-D, unchanged |

**The dead command menu after the last enemy falls is expected**, and is a
documented limitation of the incomplete battle lifecycle rather than a
soft-lock: no further turn is offered, nothing is announced, and
`SELECT` + `A` returns you to exploration normally. Battle conclusion and
return are carried forward to a future combat outcome milestone.

## Resource comparison, against R1

| | |
|---|---|
| Differing bytes | **1,001** of 786,448 |
| Where | PRG bank 4 (**1,000**), bank 63 (**1**) |
| CHR | **byte-identical** — no artwork change |
| Bank 4 | 3,158 → **3,128, thirty bytes RETURNED** |
| Bank 63 | **4,282, unchanged in size.** Its one differing byte is the low byte of `bt_fade_apply`'s address, the callee having moved back by exactly the 30 bytes returned — the same single relocation operand R1 moved the other way |
| Permanent RAM | **none** — `ram_world.s` untouched |
| Pacing, resolution, turn consumption, reading hold | unchanged |

## Qualification

| | |
|---|---:|
| Game-content tests | **57 / 57** (three new) |
| `world-battle` / `world-combat` | 189 / 894, **0 failed** |
| `world-battle-poses` (authentic) | 35, **0 failed** |
| `battle-pose-review` (instrumented) | 23, **0 failed** |

Gate and the full Mesen sweep follow; results land in
`docs/milestones/BPI001_REPORT.md`.

**Two new tests exist because the correction has two halves** and a
"no longer triggers" test can only see one: that an explicitly written
victory is **held** for 120 frames, and that on the sources the trigger is
absent **while the pose is not** — deleting the artwork entirely would
satisfy a removal test on its own.

The instrumented review now labels victory **"NO PRODUCER, BY DECISION"**
against hurt/weak/ko's **"PRODUCER PRESENT, NO LIFECYCLE"**, so the four
blocked poses cannot be read as four of a kind. They are blocked for two
different reasons and only one of them is a missing mechanic.
