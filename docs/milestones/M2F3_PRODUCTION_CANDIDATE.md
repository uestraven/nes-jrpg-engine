# M2-F.3 — Core Action Resolution: Production Candidate

**Assignment:** 023-D — Production Adoption and Qualification · **Stage:** M2-F.3
**Branch:** `m2f3-production-adoption` · **Branch point:** `d1ec466`
**Candidate ROM:** `874344946df8b461fb298d1696e3b838444fd9cbf2b7172bc43b12c286efb7d6`
**Source revision:** `b03b90c` on `m2f3-production-adoption`
**Accepted historical reference:** R4 `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` — **preserved, no longer reproduced, and must not be**
**For:** Executive validation · **Prepared:** 2026-12-15

---

## 1. Recommendation

**Accept, with two presentation limitations stated in §7 that the Executive
should see on screen before deciding.** The resolver is in the default engine
configuration, every ratified resource ceiling is respected, every mandatory
qualification in §8 of the assignment has been executed against the candidate
itself, and both architectural exceptions are complied with rather than merely
claimed.

The two limitations are not defects in the resolver and neither blocks
acceptance of *core action resolution*. They are visible, they are consequences
of functionality 023-D §7 excludes, and they will be the first things a player
notices:

* **A defeated enemy is still drawn.** In the exhaustion hold, with all four
  grubs dead, the screen is indistinguishable from the start of the battle.
* **The target cursor does not skip defeated enemies**, so the player must
  move it past a corpse; the refusal is correct, costs no turn, and says
  `NO TARGET`.

---

## 2. Repository reconciliation (§2)

Verified rather than assumed, **and the claim is about the LOCAL refs in this
clone, not about any remote.** `main` here is `b5398d1`; whether the remote
`main` has since advanced is not something this report asserts or needs to --
the adoption branch is based on `d1ec466` and nothing in 023-D merges, pushes
or tags. If the remote has moved, the ancestry below must be re-derived against
it before any integration, and that is an integration-time check rather than a
qualification one.

`main` (`b5398d1`) and
`m2f3-core-action-resolution` (`c275c6f`) are **both ancestors** of the
qualification revision `d1ec466`, so the adoption branch contains all three
lineages with **no merge commit and no history rewritten**. The approved
fixture-currency corrections, the strengthened ownership oracle, the
qualification drivers and the closure evidence are all carried forward in
place.

| branch | revision | relation |
|---|---|---|
| `main` | `b5398d1` | ancestor |
| `m2f3-core-action-resolution` | `c275c6f` | ancestor |
| `gate-fixture-currency` | `d1ec466` | branch point |
| **`m2f3-production-adoption`** | this work | — |

---

## 3. What was adopted (§3)

`src/world/combat_resolve.s` is in `WORLD_OWN`, and **all twelve
`.ifdef ::RESOLVER_FEASIBILITY` gates are removed** from `battle.s`,
`combat_sched.s` and `battle_entry.s`. The resolver is reached by the ordinary
build, not by a fixture flag:

request publication and validation · actor and target eligibility · ordinary
ATTACK resolution · accuracy, criticality and damage · exactly-once
application · row and DEFEND modifiers · KO recognition and the final-side
exhaustion hold · outcome presentation · playback, completion acceptance and
retirement · DEFEND without combat RNG · formation replacement and
stale-action protection.

All ratified D1–D22 decisions are preserved. **One conditional remains**, and
it is test-only: `commit` reads an injected HP cost from `cmb_prod+3` under
`RESOLVER_TEST_HOOKS`, which only `make resolver-fixture` defines. **The
production build charges zero**, the ratified cost of every authorized action.
Without that hook, dropping the `act_cost_paid` latch changes no HP and the
control for it cannot discriminate.

The fixture is retained, as §3 permits: it is what keeps the twelve
isolated-build controls able to break a copy of the source without touching the
production ROM, and it is the only configuration with the cost hook.

---

## 4. Resource ledger (§5)

Every figure measured from the candidate's own map file.

| resource | before | candidate | constraint | state |
|---|--:|--:|---|---|
| Bank 4 `BANK04` | 2,750 | **2,841** | ≤ 2,908 | 67 free |
| Bank 5 `BANK05` | 1,562 | **2,866** | ≤ 3,412 | 546 free |
| Bank 6 `BTRES` | 3,417 | **3,408** | 0 growth | **shrank 9** |
| Bank 63 | 4,305 | **4,310** | D18 ≤ 5 bytes | **draw 83 of 83, ZERO spare** |
| CHR | `c14cf5ea…` | `c14cf5ea…` | 0 growth | identical |
| Permanent RAM | — | — | 0 new | **0 new**; ZP 166, BSS 694 |
| Combat overlay | 235 | **235** | ≤ 235 of 288 | 53 spare |
| VRAM queue peak | 48 | **48** | ≤ 84 | 0 refusals |
| Water-vblank | 109 | **109** | ≥ 100 | 0 writes outside vblank |
| Missed deadlines | 0 | **0** | 0 | — |

All four protected reservations remain protected; `resource_report.py` reports
**HELD**, reservation draw 105 of 124 authorised, unreserved surplus **13,
untouched**.

> **BANK 63's AUTHORISATION IS FULLY CONSUMED — RATIFIED BY HEADQUARTERS FOR
> 023-D: 83/83 consumed, ZERO authorised capacity remaining, the former
> five-byte remainder NOT available for engineering use, and ANY FURTHER NET
> GROWTH REQUIRING EXPLICIT HEADQUARTERS AUTHORISATION.** Additional
> functionality must otherwise fit inside the existing allocation by
> optimisation or authorised relocation. The five bytes §5 authorised were
> spent as authorised, so the present build is compliant at exactly the
> ceiling and it is FURTHER growth that is gated, not the current state.
>
> The original observation follows. §5 authorises D18 growth of exactly 5 bytes; the
> resolution-priority dispatch in `battle_entry.s` spends exactly those five.
> 022-E.2's formerly unratified remainder is therefore **ratified and gone**.
> The draw is 83 of 83 with no spare at all, and
> `HostCombatBankDiscipline` keeps that as an **equality** rather than relaxing
> it to a bound — there is no longer a remainder for a `<=` to spend quietly.
> **Any further fixed-bank byte needs a new authorisation, not a disposition.**

---

## 5. Architectural exception compliance (§4)

### 5.1 EX11 — two scene-level far calls, approved

Measured per **logical iteration** by bracketing `wait_frame`'s return, not per
PPU frame:

| | |
|---|---|
| iterations observed | 240 |
| one far call | 203 |
| **two far calls** | **37** — `bt_update` (bank 4 `$836D`) then `cb_entry` (bank 5 `$8212`) |
| three or more | **0** |
| deepest nesting | **1** |
| unauthorized mapper writes | **0** of 694 — every one from `mmc3_set_bank` |
| missed deadlines | **0** |

All four mandatory limits hold. The documentation that still recommended one
call per frame — `BANKED_EXECUTION.md` and the measurement tool's own verdict —
is reconciled; the tool measured a compliant build and reported "EX11 IS NOT
MET AS STATED" until it was.

### 5.2 Outcome message ownership — G1–G5 re-established on the candidate

| guarantee | measured on the candidate |
|---|---|
| **G1** one nametable row | bank 5 writes **row 20 only**; 0 attribute, 0 palette, 0 OAM, 0 other nametable |
| **G2** recalculates nothing | every emitted value read from `act_kind`, `act_flags`, `act_target`, `cb_flags`, `act_dmg_lo/hi` |
| **G3** no far call, no nesting, no bank change | `wtext_*` is fixed-bank, reached by `jsr`; `combat_resolve.s` names no far-call symbol |
| **G4** bank 4 keeps its §17 responsibilities | unchanged; the message work added 0 bytes to bank 4 |
| **G5** the budget is respected | peak 48 of 84 streaming, 66 in a battle frame; 0 refusals in ordinary play |

**§4 asked for independent verification that unhandled contention is
impossible, and that is the right demand.** 66 + 25 is **91 against 84**, and
the earlier absence of simultaneous writes is not a structural guarantee. So
what is established here is not absence — it is **handling**:

A refusal was **forced**: the queue was filled to 70 bytes immediately before
bank 5's outcome write, which therefore could not fit.

* the command was refused **whole** — `ppubuf_len` not advanced by it;
* the refusal was **counted** — `wtext_refused` 0 → 2;
* `wtext_bad` **unchanged**, so it was queue pressure, not a caller error;
* the message row **byte-identical** — never partially overwritten.

**The worst case of contention is a line that does not update on that frame.**
`evidence/m2f3-resolver/F18_queue_contention.txt`. The production-specific
disposition is recorded rather than silently inherited: bank-5 ownership now
applies to the shipped configuration, under these guarantees, and **G5 remains
a condition** — re-measure if either side's per-frame write policy changes.

---

## 6. Qualification results (§8)

| requirement | result |
|---|---|
| 1,437 protected regression identities preserved | **preserved and executed** |
| additional tests required by adoption | **11 new** in `test_emulated_resolver.py` — 10 on the production ROM, 1 on the fixture's cost hook. Inventory **1,448** |
| full gate | *(see §6.1)* |
| arithmetic and lifecycle scenarios | 14 of 14 arithmetic; 10 of 10 lifecycle EX cases |
| discriminating negative controls | 12 registered and **anchor-checked from the gate**; 11 with must-fail keys, 1 retired-with-reason (masked) |
| mapper activity | **694 writes, 0 bypassing the mapper module** |
| call depth | **1** |
| stack usage | **23 of 256** — identical to R4 |
| queue ownership | bank 5 row 20 only; contention **handled** |
| water-vblank re-measured | **109 cycles** minimum across four workloads (113/113/115/109), **0 outside vblank** |
| deterministic rebuild | `make validate` **PASS** — complete second build, byte-identical |
| independent Mesen evidence | **19 checks, 0 failed**, on the production candidate |
| authentic captures | ATTACK outcome, retirement, DEFEND, further actions, **exhaustion hold** |

### 6.0 Corrections applied after the first submission

Headquarters' correction directive found four things, and **one of them was a
real defect in the shipped behaviour**.

| item | outcome |
|---|---|
| **Determinism cited the wrong artifact** | `make validate` validates the DIAGNOSTIC ROM; the `4467c683…` I reported is not the candidate. `make world-validate` establishes it properly, and the candidate is **byte-identical across a complete second build** |
| **Queue contention was under-tested** | **A refused outcome message was discarded and lost PERMANENTLY.** Every `wtext` emitter returns carry set on refusal; `cb_outcome_msg` tail-called `wtext_write` and nobody tested it. Fixed with `AF_MSG_PENDING` (`act_flags` bit 7, **zero new RAM** — all eight `bt_flags` bits are taken and the overlay is capped at 235) and a retry in the PLAY arm |
| **The playtest named a superseded hash** | corrected, with a note that a playtest of the wrong ROM proves nothing about the one submitted |
| **The ancestry record over-claimed** | scoped to this clone's LOCAL refs; remote state is neither asserted nor needed, and is flagged as an integration-time check |

F18 now establishes all four things the directive asked for — the **whole
28-column row**, `ppubuf_len` **across** the refused command, the **rendered**
result after the following drain, and **eventual publication** with contention
forced, held eight frames, then released. Measured: 18 refusals, pending set at
the first, `wtext_bad` 0 throughout, row untouched while refused, and after the
drain `HIT 13` published **complete**. `break_resolve_no_message_retry.py` is
the control and is **discriminating**: with the retry removed the row still
reads `ATTACKING` and the outcome never arrives — which **F18's original form
would have passed**.

### 6.1 Gate — PASS

| | |
|---|---|
| tests expected / executed | **1,448 / 1,448** |
| passed | **1,448** |
| failed / errored / skipped | **0 / 0 / 0** |
| ROM SHA-256 | `7287fd6e…` |
| wall clock | 1,744 s |

### 6.2 Final candidate requalification

The retry fix changed the production ROM, so everything was re-run against
`874344946df8b461fb29…`. `evidence/m2f3-resolver/F21_requalification.txt`.

| | |
|---|---|
| gate | **1,448 / 1,448**, 0 failed, 0 errored, **0 skipped** |
| candidate determinism | **byte-identical** across a complete second build (`world-validate`) |
| independent emulator | **19 checks, 0 failed**, five captures |
| water-vblank | **109** minimum (113 / 113 / 115 / 109), **0 outside vblank** |
| stack · queue | 23 of 256 · 48 of 84 |
| mapper | **0 bypassing**, 347/347 paired |
| far calls | max 2 per iteration — within EX11 |
| missed deadlines | **0** |
| contention | **handled, and the outcome published** |

**Two gate runs were spent on one avoidable thing.** Gates 7 and 9 each failed
on the bank-5 occupancy *record* lagging a bank-5 code change — 2,808 vs 2,815,
then 2,815 vs 2,866. `HostM2f1ResourceMetadata` asserts the figure verbatim, so
the record now carries the instruction to update it in the same commit as any
bank-5 change rather than after a 35-minute gate reports it.

**IT TOOK THREE RUNS AND THE FIRST TWO ARE PART OF THE RECORD.**

* **Gate 6 — FAIL, 1,437 of 1,448.** The headline is a trap worth naming:
  1,437 passed, which *looks* like the protected set passing. It was not —
  the 11 new resolver tests passed and **11 inherited tests failed**. §10
  below says what they were.
* **Gate 7 — FAIL, 1,447 of 1,448.** One failure: the bank-5 occupancy
  *record* said 2,808 where the build measured 2,815, those seven bytes being
  the `cb_row_init` fix itself.
* **Gate 8 — PASS, 1,448 of 1,448.**

A ratification of the bank-63 position landed after gate 8 and is text-only —
`config/engine-demo.json`'s bank-63 role and `HostCombatBankDiscipline`'s
citation. No assertion semantics changed (the equality already pinned 83) and
no code changed; the 14 host tests covering those records were re-run and pass.
The candidate ROM is byte-identical across that change.

---

## 7. Emulator-rendered evidence, and what it shows

Five captures in `evidence/m2f3-resolver/mesen-production/`, from an emulator
that shares no code with the verification one, driven entirely through the
controller in **authentic** mode. Attributed by `rom_sha256`, not by mtime.

| capture | what it shows |
|---|---|
| `resolver-outcome-message` | `DEFEATED` on the message line, magnitude applied |
| `resolver-after-retirement` | the prompt restored after playback |
| `resolver-defend-message` | `DEFENDING`, the defender in its pose, no RNG drawn |
| `resolver-after-further-actions` | three of four enemies down |
| `resolver-exhaustion-hold` | **the hold, reached authentically** — no actor published across 180 frames, no initiative RNG |

**The exhaustion hold reached through the controller alone is new.** 023-C's
evidence for that case was instrumented; four grubs at 18 HP against an 18–19
hit means the controller can exhaust the enemy side, so no injection is needed.

**And the hold capture is where the Executive should look hardest.** All four
grubs are still drawn with all four dead. `bt_ehit` is written in three places
and read in none, so **no damage reaction renders at all** — the deferred
visual reaction that M2-D moved to M2-F. A player in the hold sees the opening
screen of the battle.

---

## 8. Executive playtest procedure

Five minutes, on the candidate ROM
`build/jrpg-engine-demo.nes`. **Check the hash before you play**: the
candidate is the one named at the top of this report, and three earlier
candidates existed during 023-D (`db5a5bdf…`, `7287fd6e…`, and this
one). A playtest of a superseded ROM proves nothing about the one being
submitted, and this instruction named a superseded hash until the
correction directive caught it.

1. **Enter a battle** — `SELECT` + `A` together from the overworld.
2. **Attack.** `A` to choose ATTACK, `A` again to confirm the target. Watch the
   message line under the battlefield: it should read `HIT`, `CRITICAL` or
   `DEFEATED` with a four-digit magnitude, then return to
   `CHOOSE A COMMAND` after the animation.
3. **Attack the same enemy again** once it is defeated. The line should read
   **`NO TARGET`** and **your turn should not be consumed** — the command menu
   comes straight back. This is the refusal working.
4. **Move the target cursor** with `RIGHT` to a living enemy and attack again.
   *This step is the first limitation: you must step past a corpse that is
   still drawn.*
5. **Defend.** `DOWN` three times to DEFEND, then `A`. The line should read
   `DEFENDING` and the character should take the defend pose.
6. **Defeat all four enemies.** *This is the second limitation: the
   battlefield looks unchanged throughout, because a defeated enemy is still
   drawn.* When the last one falls the battle holds — the menu stays up and no
   further turn is published. That hold is correct and is what §8 asked to be
   captured.
7. **Leave** with `START`.

**What you should NOT expect to see**, because 023-D §7 excludes it: an enemy
attacking you, magic or items doing anything, healing, HP persisting after the
battle, a victory sequence, or any visual reaction to damage.

---

## 9. Explicitly deferred functionality

Unchanged by this assignment and still excluded by §7:

| deferred | state |
|---|---|
| Enemy decision-making AI | none exists; no enemy can act |
| New initiative systems | the inherited scheduler is unchanged |
| Functional magic, skills, items | MAGIC and SKILL publish a request and resolve as nothing; ITEM and FLEE publish none at all and still read `NOT YET`, which remains true |
| Healing abilities | `cb_heal_hp` exists and has **zero call sites**; `max_hp` is called only from it, so both are dead code. AR09/AR10 cannot be exercised |
| Persistent HP/MP write-back (D13) | damage is overlay state and does not survive the battle |
| Status effects, resurrection | none |
| Victory and defeat sequences | none — the exhausted side holds |
| Resonance mechanics | none; the mark renders only if injected |
| `act_res_done`, `act_sec_done`, `cb_outcome`, `cb_limit` | written, never read — ratified structure for later mechanics |
| LC10, battle exit mid-action | **unreachable**: the exit gesture is swallowed while an action is in flight |
| NC-A06, presentation invalidation | **masked**: `battle_init_state` writes the same three bytes unconditionally afterwards |

---

## 9a. The eleven inherited failures, and what caused them

Gate 6 failed 11 of 1,448 — **six root causes, two of them real defects**. They
are listed because adoption's whole risk is exactly this: inherited tests
encode pre-adoption behaviour, and distinguishing "the expectation is stale"
from "the engine regressed" is the work.

| cause | kind |
|---|---|
| **`cb_row_init` set `CB_F_ROW_BACK` on UNOCCUPIED slots**, so a vacated party left `cb_flags` = `$40` where the empty-combatant contract requires 0. Now tests `CB_F_LIVE` first | **production defect**, found only because the gate ran |
| **Five copies of one drive loop**, all broken identically: the resolver refuses a confirm on a defeated enemy pre-commit, so no turn completed and the actor never changed. Five tests read "the scheduler never published an actor other than 1". Now one definition, `support.confirm_owned_turn` | harness — and the scheduler module's own docstring already recorded this shape happening once, which is why sharing it rather than patching five sites is the fix |
| **A duplicated `member_cells` with a Y-band-only filter** attributed an indicator sprite (OAM slot 24, tile 240, x=80) to party slot 1. The other copy filters two-dimensionally and warns of exactly this; it cannot be reused, because it bounds x to the column these tests exist to verify. Members are now located by **OAM identity** | pre-existing weak oracle, made reachable by adoption |
| **Playback begins only after the resolution APPLIES**, so the phase is still TARGET on the confirm frame | by design — the invariant the new resolver tests assert |
| **OAM is built one frame behind the phase**, so a fixed 4-frame wait landed exactly on the transition frame and saw the pointer the preceding TARGET frame legitimately drew. Measured: present on the first ANIM frame, gone on the second | **engine behaviour unchanged** — not a defect |
| **A turn change has a third required queue update**, the 29-byte message line. Recorded as a measured value; the assertion stays an exact membership test and was NOT relaxed to `<= 84` | adoption consequence |
| **A combatant eligible at round start can now be DEFEATED before its turn.** Enemy slot 4 was alive and eligible, the party killed it, and it never acted — correctly. Coverage is now "acted OR defeated", with the defeat evidenced | what adopting damage means |

---

## 10. What this assignment got wrong

Three defects in this work were mine, all from editing code with regular
expressions, and each was invisible to the check meant to catch it:

* A path-rewrite pass spliced a driver's prologue **into the middle of its
  docstring**, so `REPO` was assigned inside a string literal. The module
  parsed, a static check that looked for the assignment found it, and only
  *running* the tool revealed the `NameError` — by which point it had
  contributed nothing to a measurement set that appeared to have run.
* The same pass mangled an f-string into `f"{}/.nc-{}"`, which does not parse,
  and substituted `{SCRATCH}` into a **plain** string literal in another
  driver, which then opened a file by that literal name.
* The sweep carried a **second copy of the control inventory** while the
  registry's first draft claimed it imported one. It now cross-checks, and the
  first run of that cross-check immediately found a real asymmetry.

And two traps already recorded in this project were hit again: `do_retire`
zeroes `act_flags`, so an outcome read after retirement is always zero — which
made a miss test skip after twelve forced misses and made an `AF_MISSED`
assertion vacuous; and a press during playback is swallowed, which stalled the
Mesen item's attack loop until it was driven on observed state instead of a
fixed sequence.

---

## 11. Boundary compliance (§10)

No ratified ceiling exceeded. No protected reservation consumed. No
architectural change outside the approved scope — EX11 and the message-line
ownership are both exercised exactly as authorised. No subsequent combat
mechanic introduced. The accepted R4 ROM is preserved as the historical
reference and is deliberately no longer reproduced. **The candidate is not
designated accepted, the adoption is not merged into `main`, and no completion
tag exists.**
