# M2-F.2 — implementation feasibility (022-E.1)

> **FEASIBILITY WORK PACKAGE 022-E.1. PRODUCTION IMPLEMENTATION NOT
> AUTHORIZED.** 022-E.2 and 022-E.3 remain locked. Neither this report nor
> any result in it authorizes production work; a separate Headquarters
> decision is required.
>
> **THIS REPORT IS INCOMPLETE AND SAYS SO.** Of the thirty-five acceptance
> criteria, **thirteen are evidenced and twenty-two are BLOCKED** on work
> packages not yet executed. §21's rule — do not declare a partially
> evidenced requirement passed — is applied literally.

## 1. Baseline, verified

| | |
|---|---|
| branch | `m2f-combatant-state` |
| branch revision at audit | `3105d7e` |
| `main` | `e1b1758` — **unchanged** |
| working tree | **clean** |
| accepted M2-F.1 implementation revision | `78ed83b` ✓ present |
| M2-F.1 qualification revision | `2032b92` ✓ present |
| original planning revision | `496283e` ✓ present |
| reconciled planning revision | `3105d7e` ✓ present |
| **accepted production ROM** | **`d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`** ✓ verified |
| production CHR | `c14cf5ea…` byte-identical |

**No production source, artifact, configuration or release package has been
modified.** All feasibility prototypes live under `evidence/m2f2-feasibility/`
and `evidence/m2f2-planning/`; none is in a production source path and none is
built by any ordinary production target.

## 2. Assignment 022-D disposition — §20

> **ASSIGNMENT 022-D HAS NEVER BEEN ISSUED TO THIS ENGINEER AND NO RECORD OF
> IT EXISTS IN THE REPOSITORY.**

Searched: `docs/`, `evidence/`, and every commit message on every branch. No
022-D assignment, report, evidence directory or reference is present.

Accordingly its four dispositions are **all UNKNOWN**: supplemental population
qualification, administrative reconciliation, closure report submission, and
Headquarters acceptance of that closure.

**This is recorded, not assumed away.** Per §20, feasibility planning
continues and **dependent production implementation remains locked**
independently of anything in this report. If 022-D exists and has findings
affecting this baseline, the affected feasibility work must stop and be
re-dispositioned — this report cannot assert that it does not.

## 3. Binding decisions as applied

D1–D10 are taken as binding. Where the earlier planning recommended otherwise
the December 13 disposition governs, and the conflict is recorded rather than
silently reconciled:

| conflict | earlier planning | governing authority | disposition |
|---|---|---|---|
| initiative candidate | proposal 0.2 recommended **A**; the reconciliation direction recommended **B** | **D1** | **A is binding.** The proposal's recommendation happens to coincide; no further candidate work is conducted |
| dispatch via `battle_compose` | proposal 0.1 suggested reusing that call site | §8 of the reconciliation, and D7 | **withdrawn** |
| `bt_flags` phase storage | proposal 0.2 claimed spare bits | §8 of 022-E | **rejected; resolved in §5 below** |

---

## 4. The §8 storage contradiction — CONFIRMED, and resolved

**Both of the proposal's assumptions were false.** Verified against
`src/world/world.inc`:

```
BT_F_TSIDE $01  BT_F_ALL  $02  BT_F_EXIT   $04  BT_F_REDRAW $08
BT_F_CURSOR $10 BT_F_MSG  $20  BT_F_NAMES  $40  BT_F_NEWFORM $80
```

**All eight bits are assigned**, so the prototype's `BT_F_SCHED = $40` **is**
`BT_F_NAMES`, the party-name redraw request — a scheduler keyed on it would
fire whenever the names needed rewriting and be suppressed by consuming them.
And ten phases cannot be encoded in two bits.

### 4.1 The resolution: four stages stored, six phases derived, no new storage

```
cb_turn = (stage << 4) | cursor          cursor 0..8, stage 0..4
```

`cb_turn`'s cursor range needs four bits; the high nibble is unused by that
range. **This is not a new byte** — §5 forbids a new scheduler, mode, RNG or
population byte and this allocates none.

| stage | meaning |
|--:|---|
| 0 | `ROUND_INIT` — a round must be started |
| 1 | `ROUND_ROLL` — cursor is the next slot to sample |
| 2 | `ROUND_SORT` — construction complete, sort pending |
| 3 | `TURN_SELECT` — order ready, no actor published |
| 4 | `ACTIVE` — an actor is published; presentation owns the frame |

Derived, needing no storage at all:

| phase | derivation |
|---|---|
| `PARTY_INPUT` | stage 4, `act_actor < 4`, `bt_phase ∈ {MENU, SUBMENU, TARGET}` |
| `PLAYBACK` | `bt_phase == BT_PHASE_ANIM` |
| `ENEMY_PLACEHOLDER` | stage 4, `act_actor >= 4` |
| `ROUND_COMPLETE` | stage 3 and `cb_order[cursor] == $FF` |
| `NO_ELIGIBLE_HOLD` | no eligible participant, by scanning `cb_flags` |
| `TURN_COMPLETE` | transient within one invocation; never observable between them |

### 4.2 Proved unambiguous

`evidence/m2f2-feasibility/phase_encoding.txt`: **11,340 representable tuples
enumerated, 10,998 classified to exactly one phase, 342 structurally
unreachable, all nine observable phases reached.** The dispatch comparison
agrees with "stage < 4" for all 45 (stage, cursor) pairs.

### 4.3 Non-interference, by construction

**A presentation redraw cannot trigger scheduler work**: the dispatch
condition reads `cb_turn` and nothing else, and no redraw flag lives there.
`BT_F_REDRAW`, `BT_F_CURSOR`, `BT_F_MSG` and `BT_F_NAMES` are bits of
`bt_flags` — a different byte, a different region, a different owner.

**Scheduler execution cannot suppress a redraw**: the scheduler writes
`cb_turn`, `cb_*`, `act_actor` and `anm_subject`, and **no bit of
`bt_flags`**. `BT_F_NEWFORM` is consumed by `cb_initialize` under the accepted
M2-F.1 contract and the scheduler does not touch it; `BT_F_REDRAW` keeps its
accepted meaning and its accepted ordering — cleared **after**
`battle_compose` — with no reader or writer added.

**No overlay field, no `bt_flags` bit, no permanent RAM and no spare-region
byte is consumed.**

---

## 5. Fixed-bank dispatch — measured, and exactly at the ceiling

`evidence/m2f2-feasibility/dispatch_e1j.s`, assembled with **actual
addressing modes** (`far_bank`, `far_addr`, `cb_turn` and `act_actor` are BSS
or overlay residents, so every access is three bytes):

| component | bytes | delta |
|---|--:|--:|
| `bt_far5`, the parameterised bank-5 entry | 24 | **+6** over M2-F.1's 18-byte trampoline it replaces |
| the initializer call site, `ldy #0 / jsr` | 5 | **+2** over the existing 3-byte `jsr` |
| the conditional scheduler dispatch | 12 | **+12** |
| **total fixed-bank increase** | | **+20** |
| **D10 authorization** | | **20** |

> **IT FITS EXACTLY, WITH ZERO MARGIN.** Any later addition to fixed-bank
> dispatch escalates under §23. The revised ceilings are consumed in full:
> bank-63 world code would reach **4,310 of 4,310**, cumulative fixed-bank
> consumption **83 of 83**.

The dispatch uses **one comparison** and no `bt_flags` bit, which is what
removed the §8 collision and kept the cost at 12 bytes.

**A planning measurement understated this by 28%** by declaring the same
symbols in zero page, where `sta` is two bytes instead of three — recorded in
the reconciliation as finding 13.

---

## 6. Evidence produced in this work package

| work package | artifact | result |
|---|---|---|
| E.1-C §8 | `phase_encoding.py/.txt` | **PASS** — encoding unambiguous, non-interference by construction |
| E.1-D §9 | `rng_reference.py/.txt` | **PASS** — 10 seeds × 1,500 steps, **full 32-bit state and output byte compared every step, zero mismatches**; zero state confirmed stuck; clobbers `$10`–`$13`, **Y preserved, X clobbered** |
| E.1-E §10.1–10.2 | `sampler_exhaustive.py/.txt` | **PASS** — **12,032 of 12,032** bound/byte combinations correct: zero wrong decisions, zero wrong reductions, zero out-of-range values, equal preimage counts at every bound, **zero rejections for bounds dividing 256** |
| E.1-J §15.1 | `dispatch_e1j.s` | **PASS** — +20, measured with real addressing |
| E.1-A | `evidence/m2f2-planning/*` | reproduced; the corrected sort and progression verified against independent expectations |

**Evidence classification**, per §19: everything above is **host-side
calculation** (the oracles, the enumeration, the period proof) or
**instrumented execution** of assembled routines on the project's verification
CPU in a **flat memory image**. **None of it is isolated NES/MMC3 execution and
none of it is authentic production execution.** No ROM was built from
feasibility sources; the accepted production ROM is untouched.

---

## 7. The six questions — §7 / E.1-B

| Q | question | disposition |
|--:|---|---|
| **Q1** | scheduler state machine not implemented | **OUTSTANDING.** No executable scheduler prototype exists. The component routines are measured individually; §7's requirement that the prototype exercise complete transitions rather than host-driven component calls is **not met** |
| **Q2** | the 3,709-cycle figure is composed | **OUTSTANDING.** Still composed from measured parts; no complete invocation has been measured |
| **Q3** | input-policy cost | **OUTSTANDING.** Not implemented, not measured |
| **Q4** | candidate A vs B | **RESOLVED by D1.** Candidate A binding; no further selection work conducted |
| **Q5** | seed variability | **RESOLVED, WITH TWO MATERIAL CORRECTIONS** — see §7.1 |
| **Q6** | `init_party` branch limit | **PARTIALLY RESOLVED** — the −128 displacement is confirmed by the `Range error (-133 not in [-128..127])` that a five-byte insertion produced. The proposed seed work is placed in bank 5, outside that routine, and the accepted routine is not modified. **An isolated integration build has not yet demonstrated the absence of a branch-range failure** |

### 7.1 Q5 — two of the four proposed seed inputs do not survive inspection

§9.3 requires recording any proposed input that is constant, unavailable or
useless. Two of four are:

| input | status |
|---|---|
| `frame_count` | **exists, but is 16-bit (`.res 2`), not the byte the procedure assumed**, and is **not an exported symbol** — bank-5 code would need a `.global` added to `world.inc`, which is a production-source change for a later stage |
| `pad1_hold` | **DOES NOT EXIST.** There is no hold counter anywhere in the runtime. The procedure invented it |
| `cb_round` | exists, and is **0 at battle entry by definition** — the only moment seeding occurs. **It contributes nothing and must not be counted as entropy** |
| `demo_map` | exists, 1 byte, but takes **six values** and is strongly correlated with where the battle was triggered |

**Revised proposal:** mix `frame_count` (both bytes), `demo_map`,
`player_mt_x` and `player_mt_y`; **drop `pad1_hold`** as nonexistent and
**drop `cb_round`** as constant at entry.

**Revised variability estimate: on the order of 16 bits from `frame_count`
and perhaps 2–3 correlated bits from the map and position** — not the
"twelve or thirteen bits" the proposal claimed, which double-counted a
counter that does not exist. No cryptographic claim and no uniqueness
guarantee between battles.

The deterministic non-zero fallback and the build-time `.ifdef`
qualification override stand as specified; **neither has been exercised yet**.

---

## 8. Acceptance matrix — F01–F35

| ID | criterion | verdict | evidence |
|---|---|---|---|
| F01 | planning and reconciliation revisions verified | **PASS** | §1 — all five revisions present, tree clean |
| F02 | six feasibility questions dispositioned | **BLOCKED** | Q1–Q3 outstanding; Q6 partial (§7) |
| F03 | Candidate A correct in isolated prototype | **BLOCKED** | `init_one` measured but **not exhaustively qualified** per §11.1 |
| F04 | executed RNG matches independent reference | **PASS** | `rng_reference.txt` — full state, 15,000 steps, 0 mismatches |
| F05 | seed inputs and non-zero fallback qualified | **BLOCKED** | two inputs invalid (§7.1); fallback not exercised |
| F06 | exhaustive raw-byte range mapping | **PASS** | `sampler_exhaustive.txt` — 12,032/12,032 |
| F07 | power-of-two ranges accept unconditionally | **PASS** | same — 0 rejections at n = 8, 16, 32 |
| F08 | retry exhaustion and unbiased resumption | **BLOCKED** | §10.3 requires proof **at scheduler level**; only the routine level exists |
| F09 | logical and raw RNG accounting | **BLOCKED** | requires the scheduler |
| F10 | signed arithmetic and saturation | **BLOCKED** | not exhaustively qualified |
| F11 | eligibility predicates, sparse populations | **BLOCKED** | partially covered by `scheduler_verify`; §11 coverage incomplete |
| F12 | exact ordering, strict comparator | **PASS** | `scheduler_verify.txt` — 10 cases, 24 permutations, strict order checked directly |
| F13 | partial order cannot be published | **BLOCKED** | requires the scheduler |
| F14 | cursor ownership and actor progression | **BLOCKED** | contract defined and routine-level verified; not exercised through transitions |
| F15 | at most one turn per round | **PASS** | `scheduler_verify.txt` — eight slots, each exactly once |
| F16 | completion freshness across actors **and rounds** | **BLOCKED** | different-actor case verified; **same-actor-later-round case not** (§13) |
| F17 | empty-population hold | **BLOCKED** | not implemented |
| F18 | phase encoding concrete and collision-free | **PASS** | `phase_encoding.txt`; §4 |
| F19 | field ownership and lifetime contract | **BLOCKED** | §17 matrix not yet produced |
| F20 | scratch ownership and cross-frame survival | **BLOCKED** | ownership defined; not demonstrated across a boundary |
| F21 | formation replacement invalidates obsolete state | **BLOCKED** | not implemented |
| F22 | environment-only recomposition preserves state | **BLOCKED** | not implemented |
| F23 | actor publication and party-index safety | **BLOCKED** | enemy/party split defined; not exercised against presentation |
| F24 | input policy and playback synchronization | **BLOCKED** | Q3 outstanding |
| F25 | fixed-bank increase ≤ 20 bytes | **PASS** | §5 — exactly 20, measured |
| F26 | locked RAM, overlay and CHR preserved | **PASS** | no allocation of any kind; CHR `c14cf5ea…` |
| F27 | bank mapping and far-call invariants | **BLOCKED** | requires an isolated NES/MMC3 build |
| F28 | bounded invocation workload | **BLOCKED** | Q2 outstanding |
| F29 | complete-frame feasibility | **BLOCKED** | §16.4 — flat-memory execution cannot establish it |
| F30 | negative-control obligations reconciled | **BLOCKED** | **none of NC01–NC29 executed for M2-F.2** |
| F31 | accepted production artifact unchanged | **PASS** | ROM and CHR verified identical |
| F32 | production sources and release packages preserved | **PASS** | no production file modified; packages untouched |
| F33 | 022-D disposition recorded | **PASS** | §2 — never issued, recorded as UNKNOWN |
| F34 | no unauthorized implementation or later mechanics | **PASS** | prototypes only, outside production paths |
| F35 | repository restrictions preserved | **PASS** | branch only; main at `e1b1758`; no tag, no push, no history rewrite |

**13 PASS, 22 BLOCKED, 0 FAIL.**

---

## 9. Outstanding obligations, by work package

| package | outstanding |
|---|---|
| **E.1-A** | the requirement-to-evidence register (§6) is not yet produced as a standalone artifact |
| **E.1-B** | Q1, Q2, Q3; Q6's integration demonstration |
| **E.1-F** | exhaustive initiative arithmetic (§11.1); extended ordering coverage (§11.3); invalid-order protection (§11.4) |
| **E.1-G** | the entire scheduler and lifecycle prototype |
| **E.1-H** | completion freshness across rounds and the eleven §13.2 fixtures |
| **E.1-I** | diagnostic and presentation synchronization |
| **E.1-J** | §15.2's isolated production-layout link; §15.3 execution classification; §15.4 mapper and NMI invariants |
| **E.1-K** | every invocation measurement, the upper bounds, and the complete-frame assessment |
| **§17** | the field-ownership matrix |
| **§18** | all twenty-nine negative controls |

**No criterion above is claimed on partial evidence, and no unexecuted control
is described as discriminating.**

---

## 10. Requested Headquarters decisions

1. **Ratify the §4 phase encoding** — four stages in `cb_turn`'s high nibble
   and six derived phases — or direct an alternative. It consumes no new
   storage and resolves §8 without appropriating a `bt_flags` bit.
2. **Note that the dispatch consumes the D10 authorization exactly**, leaving
   zero margin, and confirm that any further fixed-bank need escalates.
3. **Accept the revised seed procedure** with `pad1_hold` and `cb_round`
   removed, and note that `frame_count` will require a `.global` declaration
   in `world.inc` at production time — a production-source change outside
   022-E.1's authorization.
4. **Disposition Assignment 022-D**, which has never been issued here and
   whose status this report cannot establish.

**Stopping at the feasibility gate with 022-E.1 incomplete**, as recorded
above, rather than presenting partial evidence as satisfaction.
