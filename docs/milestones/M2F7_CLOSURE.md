# M2-F.7 — closure

Assignment 027-H. Functional battle outcomes, closed.

## 1. Accepted artifacts

| | |
|---|---|
| **Celestina game ROM** | `310d7e9cf581943dddd5ca438e862860487c5b03438bd141f277a2cd4237e5d9` |
| Engine demonstration ROM | `d4d1c38233d8be948549083037eb079d67f1216134c1f1b22b4f6420e79ef818` |
| Repository revision | `918d5bcb04c6` on `main`, annotated tag **`m2f7-complete`** |
| Package | `release-celestina-027r3-1/` |

**The Executive-approved artifact is byte-identical.** `310d7e9c…` was the ROM
submitted for the 027-R3.1 pacing preview and is the ROM this closure accepts:
every change since was test-only, and the hash was re-read after the gate, not
assumed.

**Integrated by FAST-FORWARD.** `main` was verified an ancestor **at
integration time** — 32 commits ahead, zero behind — so no merge commit was
manufactured. The previous candidates `b03f21da…`, `1eba67a9…`, `5e53fda7…`
and `340c7a20…` and all their packages and evidence are preserved.

## 2. Qualification

| Tier | Result |
|---|---|
| **Engine gate, complete inventory** | **1,679 of 1,679, zero skips, inventory reconciled, artifacts unchanged** |
| Engine host | 787 of 787 |
| Engine tool | 64 of 64 |
| Engine Mesen | 54 items, 3,669 checks, 0 failed |
| Game regression | 91 of 91 |
| Game Mesen | 25 items, 2,489 checks, 0 failed |
| Water vblank margin | **109**, 1,308 rendering-enabled writes, **0 outside vblank** |
| Determinism | both ROMs byte-identical on a complete second build |

## 3. Resource ledger

| Resource | M2-F.6 | M2-F.7 | Ratified ceiling | Remaining |
|---|---|---|---|---|
| Bank 4 — presentation | 4,056 | **4,430** | **4,430** | 0 |
| Bank 5 — execution | 5,363 | **5,931** | 5,950 | 19 |
| Bank 6 — resources | 4,049 | **4,102** | 4,200 | 98 |
| Bank 62 / 63 | 6,879 / 4,269 | **unchanged** | — | — |
| Combat overlay | 246 | **248** | 248 | 0, with 40 protected |
| Permanent RAM | 1,628 | **1,628** | — | draw 105 of 124, surplus 13 |

**Zero new permanent RAM, zero-page, CHR or palette across the whole of 027.**
The two overlay bytes are `cb_reward_lo`/`cb_reward_hi`, named in 027-A's
request. Bank 4's ceiling moved three times, each on a **measured** figure
submitted with working code rather than an estimate: 4,200 → 4,323 → 4,418 →
4,430.

`act_mark_roll` is a **reuse, not an allocation**: 026-H withdrew it with one
writer and zero readers, and VP14 gave it the action-scoped reader it was
shaped for. The 248/42 ledger does not move.

## 4. What shipped

Victory, defeat and escape, with **defeat taking precedence** where both sides
are exhausted. The approved escape formula with signed arithmetic and a single
RNG draw, read after the resource-defined restriction so a forbidden escape
consumes none. Defeated-enemy removal with a **dedicated row-interleaved death
animation**. Resource-defined experience summed exactly once. Persistent
HP/MP/Poison/Blind write-back on victory and escape, **nothing on defeat**.
Rejection feedback that names the resource that ran out. A victory that waits
for the player.

Deferred, unchanged: game-over, checkpoint restoration and defeat penalties;
XP accumulation, levelling and inventory — all M3.

## 5. Findings of record

**Eleven defects, and not one was found by reading the code.** Each is
recorded at its site and in CLAUDE.md. The three that matter most:

* **The bank 5 entry hypothesis was disproven before anything moved.** A
  continuous execution trace showed bank 5 running 35–174 instructions every
  frame throughout — combat execution never stops — so the two round-boundary
  hooks were implemented, measured unreachable and removed.
* **`cb_conclude`'s `beq done` swallowed every victory**, because
  `lda #CB_OUT_VICTORY` fell through into the label inserted before `store:`.
  Every other assertion passed: the outcome published, nothing was written
  back, the reward was zero, the scene returned and the player walked.
* **A lethally struck creature vanished before the attack that killed it**,
  because the removal was derived from `cb_flags`, which loses ALIVE inside
  `do_apply`. The mechanism was recorded in one of this project's own harness
  comments and read as an expired premise rather than as the defect it
  describes.

**And nineteen oracles carried premises that expired with this milestone.**
Every one was inverted or rescoped rather than relaxed, and several became
stricter in the process — the death-sequence claim now requires a partially
dissolved frame, so an instant disappearance fails it.

**Two gate runs failed first and both failures are retained**, not erased:
1,639/1,649 at 027 and 1,674/1,679 at closure. In both cases every targeted
run was green and the complete inventory found them, which is the 026-H lesson
holding.

## 6. Carried forward

* **The diagnostic controls are still not separated from the gameplay
  controls** — `START` leaves a battle and `SELECT` cycles formations. A
  maintenance obligation since M2-E.
* **`BT_DEATH_HOLD` is a provisional presentation parameter**, not a locked
  constant.
* **While a victory waits to be acknowledged the scheduler goes on turning
  rounds** — measured, 238 RNG draws across 240 held frames with nothing
  acting, because `do_roll` draws initiative each round. Harmless today and
  worth knowing before anything else reads that cursor.
* The build-efficiency measurement stands: builds are under fifteen seconds in
  total and the gate is 2,500 s of emulated execution. `BUILD_EFFICIENCY_MEASUREMENT.md`.

## 7. Not done

Nothing is published. BPI-002 and M2-F.8 remain pending and unauthorised.
