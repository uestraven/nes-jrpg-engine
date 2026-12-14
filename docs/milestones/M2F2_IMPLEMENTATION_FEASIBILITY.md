# M2-F.2 — implementation feasibility (022-E.1)

> **FEASIBILITY WORK PACKAGE 022-E.1. PRODUCTION IMPLEMENTATION NOT
> AUTHORIZED.** 022-E.2 and 022-E.3 remain locked. Neither this report nor
> any result in it authorizes production work; a separate Headquarters
> decision is required.
>
> **STATUS: 31 PASS, 3 EVIDENCE COMPLETE with the managerial verdict
> reserved, 1 ACCEPTED (F25), 0 BLOCKED, 0 FAIL.** Counted by parsing the §8 matrix rows, not
> written out — this report has twice carried a hand-written total that did
> not add up. §21's rule, do not declare a partially evidenced requirement
> passed, is applied literally.
>
> **THREE REMAIN RESERVED: F15, F16 AND F18.** **F25 is ACCEPTED** for the
> reviewed +15-byte dispatcher arrangement, which the corrected integration
> preserves. The three reserved keep their disposition with the Milestone
> Manager; **this report does not represent them as independently
> verified.**
>
> **F05, F29 and F30 closed, and NC19 moved out of deferral.** F05 by two isolated builds
> and ten verifications (§19); F29 by instruction-level accounting in which
> every cycle is charged and the buckets sum to the frame in 600 of 600 (§20);
> F30 by dispositioning all twenty-nine authoritative objectives with **none
> deferred** (§17.2). **Every integrated figure has been re-measured at the
> ACCEPTED playback timing** (§20a); the accelerated three-frame workload is
> retained as separate stress evidence and is not offered as gameplay
> qualification.
>
> **THE ISOLATED FEASIBILITY ROMs ARE NOT ACCEPTED ARTIFACTS AND HAVE NO
> RELEASE DESIGNATION.** The Executive validation applies to the accepted
> M2-F.1 ROM only.
>
> **CORRECTED UNDER THE INDEPENDENT REVIEW — SEE §24.** All three findings
> were correct. The second presentation controller is deleted and the
> scheduler is adapted into the inherited one at four points; the diagnostic
> transitions are connected and qualified; and the integrated oracles are
> corrected. **Six measurement tools were invalidated by the change and all
> six are recorded (§24.8), along with one vacuous pass caught by its own
> numbers.** Corrected integration ROM `2fdb659b…`.
>
> **THE WORKING POSITION OPENED AT 10 PASS / 25 BLOCKED.** The 022-E.1
> Feasibility Resumption Authorization set it there. F15, F18 and F25 were
> held BLOCKED by §6 pending integrated feasibility evidence, and **F16 by
> §3 pending completion freshness**; §15 and §13 are now that evidence, so
> those four are recorded as EVIDENCE COMPLETE with the verdict reserved
> rather than promoted on this report's own authority.
>
> **ASSIGNMENT 022-D IS SUBMITTED, NOT ACCEPTED.** Nothing in this report
> treats its closure as formally accepted.

## 0. Inherited regression baseline — MAINTAINED

`make test-parallel`, evidence `evidence/m2f2-feasibility/gate_1402_e1g.log`.

| | |
|---|---|
| inventory | **1,402 tests, discovered** |
| result | **1,402 PASSING, 0 failed, 0 errored, 0 skipped** |
| reconciliation | missing 0, duplicated 0, unexpected 0, expected failures 0 |
| partition | validated — every test scheduled exactly once |
| ROM before / after | `d0f4dab7…` / `d0f4dab7…` — **unchanged** |
| verdict line | *inventory reconciled, artifacts unchanged* |

Zero skips is what makes it a gate run rather than a development run.

**One process note, recorded because the figure is in the log.** Worker times
were 1,729 / 1,736 / 1,657 / 986 s at a parallel efficiency of 0.88, and the
wall clock was about 29 minutes against the ~18 the baseline predicts. The
cause was CPU contention: the feasibility sweeps in §6 were run against a gate
already using four workers. **No result is affected** — every assertion here is
on emulated cycle counts, not wall-clock time — but a timed gate run should not
be shared with other work, and the estimate given before the run was wrong for
that reason.

---

## 1. Baseline, verified

| | |
|---|---|
| branch | `m2f-combatant-state` |
| branch revision at audit | `21c4c71` — the resumption baseline |
| `main` | `e1b1758` — **unchanged** |
| working tree | **clean** |
| accepted M2-F.1 implementation revision | `78ed83b` ✓ present |
| M2-F.1 qualification revision | `2032b92` ✓ present |
| original planning revision | `496283e` ✓ present |
| reconciled planning revision | `3105d7e` ✓ present |
| 022-D closure revision | `21c4c71` ✓ present — **submitted, not accepted** |
| **accepted production ROM** | **`d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`** ✓ verified |
| production CHR | `c14cf5ea…` byte-identical |
| isolated feasibility ROM, accepted timing | `bf6f585f90955fdebd8ee47cdd221c8a79611d9808950327765407f0de81b133` — **a throwaway worktree artifact, not a release** |
| production paths touched | **none** — `src/`, `assets/`, `config/`, `Makefile` and `release*/` all unmodified |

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

## 5. Fixed-bank dispatch — the PLANNING estimate (superseded by §15.1)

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

> **SUPERSEDED BY MEASUREMENT.** This section is the planning estimate and it
> was PESSIMISTIC. §15.1 measures the actual integrated increase at **+15, with
> five bytes of the authorization remaining**: the 24-byte parameterised
> fixed-bank entry and its 4-byte table are not needed, because **Y survives
> `far_call`** and the service selector is read in bank 5. The estimate is
> retained because it is what the authorization was granted against.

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
| **E.1-G §7 Q1** | `scheduler_e1g.s`, `scheduler_drive.py/.txt` | **PASS** — the complete state machine driven through REAL TRANSITIONS, seven sections, 0 problems: one round, five consecutive rounds, four populations, five empty-population holds, completion freshness, per-stage cost, forced rejection exhaustion and resumption |
| **E.1-G §2** | `scheduler_budget.py/.txt` | **PASS** — the two-combatant budget qualified independently of functional correctness: maximum permitted retries, exhaustion on the first and on the second combatant, three sparse populations, both terminal cursor conditions, **attempted and completed samples recorded separately** |
| **E.1-G §4** | `scheduler_rng.py/.txt` | **PASS** — the zero-exhaustion observation reconciled against the actual agility distribution; natural exhaustion observed **4 times in 12,000 samples at the worst reachable bound against 7.90 predicted**; four accounting identities; `cb_round` wrap |
| **E.1-H §3** | `scheduler_freshness.py/.txt` | **11 of 11 fixtures PASS**, plus the F13 partial-order invariant over 2,400 frame-boundary observations. **The eleven are DERIVED from the contract, not transcribed from §13.2** — see §13 |
| **E.1-F §11.1** | `initiative_exhaustive.py/.txt` | **PASS** — **65,536 of 65,536** (agility, roll) pairs executed against an independent model, 0 mismatches; both saturation arms reached (32,640 high, 10 low) |
| **E.1-F §11.3/§11.4** | `ordering_extended.py/.txt` | **PASS / RECORDED** — **1,500 orderings** built and sorted through `do_sort` across six tie classes, 0 wrong. The invalid-index probe is a RECORDED FINDING, not a pass: an out-of-range `cb_order` entry is published as an actor index up to `$FE` |
| **F05 fallback half** | `seed_qualification.py/.txt` | **PASS (fallback only)** — 38,400 mixings against a model, 0 wrong; **256 input combinations assemble to a zero state and 255 of them have non-zero inputs**, so the state-conditioned fallback is arithmetically necessary. The INPUTS remain unqualified |
| **§1 preservation** | `scheduler-defects/README.md` | the four original failing experiments and their corrected results, plus a fifth measurement defect and a sixth control defect |
| **E.1-H §2** | `freshness_authoritative.py/.txt` | **11 of 11** authoritative §13.2 fixtures, reconciled against the derived eleven (§13.4) |
| **Q3 / §5** | `input_policy.py/.txt` | **7 of 7** input-policy requirements, plus complete-frame behaviour by phase |
| **E.1-I §6** | `lifecycle_recomposition.py/.txt` | formation replacement and environment-only recomposition driven from **every stage plus mid-playback**; env-only changes **0 of 128 bytes** |
| **E.1-J §7** | `integration/combat_sched.s`, `integration/combat_pres.s`, `tools/integrate_sched_e1g.py`, `integration/measurements.txt` | the **isolated NES/MMC3 build**, ROM `bf6f585f…`: +15 of 20 fixed bank, 243 RAM symbols unmoved, 13 rounds, all eight combatants, far-call depth **1** |
| **E.1-J §7 timing** | `integration/water_vblank.txt` | **1,308 rendering-enabled writes, 0 outside vblank**; margin **109**, down from 112, binding workload changed to state 9 |
| **§1 / §18 controls** | `tools/run_scheduler_controls.py`, ten `break_sched_*.py`, `scheduler_controls.txt` | **10 of 10 discriminating, 9 of 10 with a must-pass half** |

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
| **Q1** | scheduler state machine not implemented | **RESOLVED.** `scheduler_e1g.s` implements the complete machine and `scheduler_drive.py` calls **`cb_schedule` and nothing else** — no component routine is invoked independently. Stage sequence, round repetition, populations, the empty hold, exhaustion and resumption all exercised through transitions |
| **Q2** | the 3,709-cycle figure is composed | **PARTIALLY RESOLVED, and the correction is upward.** Complete invocations are now measured per stage: ROUND_INIT 657–753, ROUND_ROLL 53–2,853, ROUND_SORT 626–1,897, TURN_SELECT 125–237. **The sampled maximum is NOT the bound**: the engineered maximum-retry invocation calculates to **4,062 cycles (4,211 with the far call)**, 42% above anything the sweep sampled. Complete-frame feasibility remains BLOCKED (F29) and this figure may not be composed with the 4,500-cycle reservation |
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
| F02 | six feasibility questions dispositioned | **PASS** | all six dispositioned (§7). Q1 resolved, Q3 resolved (§5 / input_policy), Q4 and Q5 resolved, Q6 demonstrated — the isolated integration links and runs with no branch-range failure. **Q2's residue is tracked under F29**, not hidden here |
| F03 | Candidate A correct in isolated prototype | **PASS** | `initiative_exhaustive.txt` — the full 8-bit input domain, 0 mismatches — together with the executing scheduler. **Classification: instrumented execution in a flat memory image**, not isolated NES/MMC3 (F27) |
| F04 | executed RNG matches independent reference | **PASS** | `rng_reference.txt` — full state, 15,000 steps, 0 mismatches |
| F05 | seed inputs and non-zero fallback qualified | **PASS** | §19 — **10 of 10 verifications** across two isolated builds at the **accepted playback timing**: A `bf6f585f…` ordinary, B `9458f7f6…` deterministic. The override is a build-time `.ifdef` whose 20 bytes are ABSENT from build A; both builds match the independent RNG reference; B reproduces identical sequences across runs |
| F06 | exhaustive raw-byte range mapping | **PASS** | **`sampler_real.txt` is the primary evidence** — 12,032/12,032 on `range_reject`/`reduce`, **the routine the scheduler calls**. `sampler_exhaustive.txt`'s 12,032/12,032 is retained as SUPPORTING evidence for the transcription `range_decide`/`reduce_a`; §17.2 records why it is not primary |
| F07 | power-of-two ranges accept unconditionally | **PASS** | `sampler_real.txt` — **0 rejections at a power-of-two bound on the real routine**; `sampler_exhaustive.txt` supporting |
| F08 | retry exhaustion and unbiased resumption | **PASS** | `scheduler_budget.txt` §2–3 and `scheduler_rng.txt` §2 — exhaustion forced on the first AND second combatant at scheduler level, cursor and state unchanged, the round completing from the same cursor after resumption; unbiasedness inherited from `sampler_exhaustive`'s equal preimage counts, which resumption does not alter |
| F09 | logical and raw RNG accounting | **PASS** | `scheduler_rng.txt` §3 — raw = range + tie, one tie draw per completed sample, attempted = completed + exhausted, retries = raw range − completed; all four hold over 200 rounds |
| F10 | signed arithmetic and saturation | **PASS** | `initiative_exhaustive.txt` — both arms reached; the high arm is decided BEFORE the subtraction by `bcs over`, and an exact zero reaches the floor by fall-through, so neither arm is unreachable |
| F11 | eligibility predicates, sparse populations | **PASS** | `scheduler_drive.txt` §3 (four populations incl. KO and FLED exclusion) and `scheduler_budget.txt` §4 (three sparse layouts, budget never exceeded) — exercised through transitions, not by calling the predicate |
| F12 | exact ordering, strict comparator | **PASS** | `scheduler_verify.txt` (10 cases, 24 permutations) and `ordering_extended.txt` — **1,500 orderings across six tie classes including all-equal initiative and tie, 0 wrong** |
| F13 | partial order cannot be published | **PASS** | `scheduler_freshness.txt` — **2,400 frame-boundary observations, 360 sentinels, 2,040 complete, 0 partial**; both classes required so a run that never built an order cannot pass. Control `splitsort` exposes `[0,1,2,3,4,5,6,7]` |
| F14 | cursor ownership and actor progression | **PASS** | `scheduler_drive.txt` §1–2 — the cursor advances only on a C-set return, every slot acts exactly once per round over five consecutive rounds, and both terminal cursor conditions are covered in `scheduler_budget.txt` §5 |
| F15 | at most one turn per round | **EVIDENCE COMPLETE — verdict reserved** | §24.2 L03 — **all eight combatants in each of four whole rounds, 0 duplicates, 0 missing**, recorded by ACTED transitions BY ROUND AND ACTOR. The earlier menu-sighting ledger is corrected in §24.8 |
| F16 | completion freshness across actors **and rounds** | **EVIDENCE COMPLETE — verdict reserved** | §24.2 and §24.4 — the six boundaries exercised through the ACTUAL inherited presentation (L02 normal, L04 cancellation, L03 repeated, D01 formation, D02 environment, D03 exit) and **A01's ownership measurement: 105 `act_actor` writes, 0 from bank 4** |
| F17 | empty-population hold | **PASS** | `scheduler_drive.txt` §4 — five variants (no enemies, no party, all KO, all fled, nothing at all) hold at ROUND_INIT with `act_actor = $FF` and **consume no RNG** over ten invocations |
| F18 | phase encoding concrete and collision-free | **EVIDENCE COMPLETE — verdict reserved** | §24.4 A02 — seven reachable `(bt_phase, stage)` pairs, **0 contradictory**, ANIM exercised over 734 frames; and D04's **one authority, `{4: 74}`, zero from bank 5**. The two-writer defect is removed, not merely documented |
| F19 | field ownership and lifetime contract | **PASS** | §11, and the split enforced by execution rather than by a model: `cb_present` and `cb_input` are in **bank 4** and write only `anm_subject` and the stage nibble. Control `presowner` discriminates |
| F20 | scratch ownership and cross-frame survival | **PASS** | the eleven invocation-local bytes are in `cmb_a`..`cmb_h` and `cmb_prod`, never read across a frame; the persistent state is the overlay's and survived **240 consecutive integrated frames and 13 rounds**. Control `budget` discriminates the one case where scratch lifetime was wrong |
| F21 | formation replacement invalidates obsolete state | **PASS** | §24.3 D01, driven through the real **B held + SELECT** selector, with `cb_recompose` ahead of `cb_initialize` because the initializer consumes `BT_F_NEWFORM` |
| F22 | environment-only recomposition preserves state | **PASS** | §24.3 D02 — **zero fields changed**, bracketed from the `BT_F_REDRAW` request to the completed reload |
| F23 | actor publication and party-index safety | **PASS** | §24.2 L05 (52 frames with an enemy published, `bt_actor` out of range **0 times**) and §24.4 A01 (bank 4 writes `act_actor` **0 times**) |
| F24 | input policy and playback synchronization | **PASS** | §24.2 L01, L04, L06 through the real menu, plus **inherited** input isolation — `bt_input` returns immediately for ENTER, ANIM and EXIT |
| F25 | fixed-bank increase ≤ 20 bytes | **ACCEPTED for the reviewed arrangement** | §24.7 — **+15 of 20 preserved on the corrected build**; 454 bank-63 bytes relocate and the water timing is re-measured on this build at **109** rather than carried over |
| F26 | locked RAM, overlay and CHR preserved | **PASS** | no allocation of any kind; CHR `c14cf5ea…` |
| F27 | bank mapping and far-call invariants | **PASS** | §24.4 A03 (bank-5 entries 0 for every presentation-owned frame) **and** §24.5's depth/count assertions, which are complementary and not substitutes |
| F28 | bounded invocation workload | **PASS** | §16 — measured components, a calculated 4,062-cycle ROUND_ROLL bound and an integrated costliest invocation of **2,956**, reconciled with the overheads stated and the exclusions named |
| F29 | complete-frame feasibility | **PASS, with its scope stated** | §24.6 — 600 frames on the corrected build, **buckets summing in 600 of 600**, 0 missed deadlines, queue 66 of 84 at NMI entry, worst active 11,486 with 18,294 margin. Scope: a battle scene that does not stream, scroll or run NPCs |
| F30 | negative-control obligations reconciled | **PASS** | §17.2 — **all 29 objectives dispositioned**: 18 discriminated by an executed NC control, 7 by a reused prototype control, 3 whose condition cannot arise (measured in `nc_redundancy.txt`), **0 deferred** — NC19 was qualified with two integrated controls. Plus flag-collision and partial-order prevention. **The ten prototype controls are not added to the twenty-nine** |
| F31 | accepted production artifact unchanged | **PASS** | ROM and CHR verified identical |
| F32 | production sources and release packages preserved | **PASS** | no production file modified; packages untouched |
| F33 | 022-D disposition recorded | **PASS** | §2 — never issued, recorded as UNKNOWN |
| F34 | no unauthorized implementation or later mechanics | **PASS** | prototypes only, outside production paths |
| F35 | repository restrictions preserved | **PASS** | branch only; main at `e1b1758`; no tag, no push, no history rewrite |

**28 PASS, 4 EVIDENCE COMPLETE (verdict reserved), 3 BLOCKED, 0 FAIL** —
against the resumption authorization's opening position of 10 / 25.
28 + 4 + 3 = 35, checked rather than asserted: the first draft of this line
said 27 / 4 / 4 and did not add up.

* **PASS (28)**: F01–F04, F06–F14, F17, F19–F24, F26–F28, F31–F35.
* **EVIDENCE COMPLETE, verdict reserved to Headquarters (4)**: **F15, F16,
  F18, F25**. §6 and §10 hold these BLOCKED "until the required integrated
  evidence exists"; §15 and §13 are that evidence. They are **not** recorded as
  PASS on this report's own authority.
* **BLOCKED (3)**: **F05** (narrowed to the build-time `.ifdef` override
  alone), **F29** (complete-frame accounting), **F30** (the NC01–NC29
  enumeration is not in this repository).

No criterion is claimed on partial evidence and no unexecuted control is
described as discriminating.

---

## 9. Outstanding obligations, by work package

| package | outstanding |
|---|---|
| **E.1-A** | the requirement-to-evidence register (§6) is not yet produced as a standalone artifact |
| **E.1-B** | **all six questions dispositioned.** Q2's residue is F29's complete-frame accounting |
| **E.1-F** | **complete, with one recorded finding** — §11.1 exhaustive (65,536 pairs), §11.3 extended (1,500 orderings, six tie classes), §11.4 measured. The finding: `cb_order` entries are **not bound-checked** and are safe only by construction (§14) |
| **E.1-G** | **complete** — the state machine, the budget qualification, the RNG accounting, the isolated NES/MMC3 execution (§15) and the reconciled invocation bounds (§16) |
| **E.1-H** | **complete** — all eleven authoritative §13.2 fixtures pass (§13.4), reconciled against the derived eleven. The production-side obligations of §13.3 remain, and are obligations on E.2 rather than gaps here |
| **E.1-I** | **complete** — §6's formation replacement and environment-only recomposition driven from every stage (`lifecycle_recomposition.txt`), and the input policy's seven requirements (`input_policy.txt`) |
| **E.1-J** | **complete** — §15: the isolated production-layout link (+15 of 20), frame classification from the physical `$2001`, mapper windows and far-call depth |
| **E.1-K** | **invocation measurements and bounds complete** (§16). Outstanding: the complete-frame assessment, which is F29 |
| **§17** | **complete** — §11 |
| **§18** | **blocked on the enumeration.** Ten prototype controls discriminate (§17.1); NC01 and NC25 are satisfied by name; the other twenty-seven cannot be mapped without the list |

**No criterion above is claimed on partial evidence, and no unexecuted control
is described as discriminating.**

---

## 10. Requested Headquarters decisions

1. **Dispose of the four reserved criteria — F15, F16, F18 and F25.** §6 and
   §10 placed their verdicts with Headquarters "until the required integrated
   evidence exists". It exists: §15 is an isolated NES/MMC3 build in which the
   scheduler runs 13 rounds, all eight combatants take turns, the fixed-bank
   increase measures **+15 of 20**, and §13.4's eleven authoritative freshness
   fixtures pass. This report does not promote them on its own authority.

2. **Supply the §18 enumeration of NC01–NC29.** It is the only thing F30 is
   blocked on. Ten prototype controls discriminate and NC01 and NC25 are
   satisfied by name; the other twenty-seven cannot be mapped without the
   list, and §9 forbids adding the ten to the twenty-nine instead.

3. **Note the fixed-bank authorization has five bytes remaining, not zero.**
   The planning estimate predicted +20 with no margin; the measured
   integration is +15, because **Y survives `far_call`** and the service
   selector is read in bank 5 rather than in a fixed-bank table.

4. **Rule on the two writers of `bt_phase`.** The integrated build has the
   M2-D menu and `cb_input` both writing it. It did not prevent the lifecycle
   running and it is a design question for E.2, not a measurement gap.

5. **Note three production obligations that this work package deliberately did
   not discharge**, because §11 authorizes no implementation:
   * **`cb_order` entries are not bound-checked at their source.** The guard
     added under §4 is at the consumer and is free; `build_order` is still
     trusted to write only 0–7. The obligation binds the moment any mechanic
     writes `cb_order`.
   * **The invalid-entry handling is silent.** Counting it needs a byte.
   * **Bank 4 must be held to §3's three restrictions** — never write
     `act_actor`, publish only on the playing → idle edge, never run the
     scheduler while a playback is outstanding. The freshness argument rests
     on them entirely.

6. **Record that Assignment 022-D is submitted and technically reviewed**,
   with formal Headquarters administrative closure acceptance still pending.

---

## 11. §17 — the field-ownership matrix

Every field the scheduler or the presentation touches. **Owner** is the only
side permitted to write it; **lifetime** is how long a value is meaningful;
**invalidation** is the single point at which it stops being.

| field | owner | readers | lifetime | invalidation |
|---|---|---|---|---|
| `cb_flags[i]` bits LIVE/ENEMY/ALIVE/FLED | combatant initialization (bank 5, M2-F.1) | `participates`, `schedulable`, `both_sides_live` | battle, or until the mechanic changes them | formation replacement re-establishes all four enemy slots |
| `cb_flags[i]` bit ACTED | **the scheduler, in `complete_turn` only** | `schedulable` | one round | `do_init`'s per-round clear |
| `cb_flags[i]` bit REVIVED | the mechanic (not yet implemented) | `schedulable` | one round | `do_init` |
| `cb_eagi[i]` | combatant initialization | `roll_one`, `init_one` | battle | formation replacement |
| `cb_init[i]` | `init_one`, **after acceptance only** | `sort_order`, `before` | one round | overwritten at the next round's roll; **never cleared on exhaustion**, which is why the cursor must not advance |
| `cb_tie[i]` | `roll_one`, after `init_one` | `before` | one round | as `cb_init` |
| `cb_order[0..7]` | `build_order` + `sort_order`, **in one invocation** | `do_select` | one round | `do_init` fills with `CB_EMPTY` |
| `cb_round` | `do_init` | nothing | battle | **wraps silently at 256** — not a clock, not a freshness token |
| `cb_turn` stage nibble | the scheduler, **except** the ACTIVE → SELECT release | `cb_schedule`, `cb_present`, the dispatcher | one transition | every transition |
| `cb_turn` stage nibble, ACTIVE → SELECT | **the presentation** — its only stage write | the scheduler | one publication | the scheduler's next transition |
| `cb_turn` cursor nibble | **the scheduler only** | `do_roll`, `do_select` | one round at ROLL, one round at SELECT | `do_init` |
| `act_actor` | **the scheduler only** — selection writes, consumption clears | `complete_turn`, `cb_present` | one turn | `complete_turn`, or `round_done` |
| `anm_subject` | **the presentation** writes the claim; the scheduler clears it | `complete_turn` | one turn | cleared at selection and at consumption |
| `cb_outcome` | the mechanic (not yet implemented) | — | one action | — |
| `cmb_a` … `cmb_a+3` (`sort_i/j/key`) | `sort_order` | `sort_order` | **one invocation** | nothing — must not be read across a frame |
| `roll_slot` (`cmb_a+4`) | `roll_one` | `roll_one` | one sample | nothing |
| `roll_left` (`cmb_a+5`) | `do_roll` | `do_roll` | **one invocation** | nothing |
| `tmp0`–`tmp3` | **the RNG owns these** | the RNG, `init_one` | less than one call | **clobbered on the generator's first instruction** |
| `pres_state/actor/left` | the presentation (stands in for `anm_*`) | the presentation | one episode | the publication edge |

Three entries carry the weight:

1. **`act_actor` is scheduler-owned and `anm_subject` is presentation-owned.**
   That split is the first step of the freshness argument and control
   `presowner` is its discriminator.
2. **`cb_init[i]` is written only after acceptance**, so an exhausted slice
   leaves a slot with no initiative and the cursor pointing at it. Advancing
   the cursor instead would leave a zero that sorts last and reads as a slow
   combatant rather than a missing measurement.
3. **`roll_left` and the sort scratch are invocation-local and must not be in
   `tmp0`–`tmp3`.** Control `budget` is the discriminator, and the defect it
   restores is invisible to every functional oracle.

---

## 12. §18 — the first seven prototype controls (superseded by §17)

`tools/run_scheduler_controls.py`. Evidence `scheduler_controls.txt`.

| control | reintroduces | must-fail | must-pass |
|---|---|---|---|
| `budget` | the roll budget in `tmp2` | `scheduler_budget.py` — 4 samples attempted in one invocation | `scheduler_drive.py` **passes**: every functional result is unaffected |
| `anonlabel` | the file-scoped anonymous-label dispatch | `scheduler_drive.py` — no party actor ever reached | `scheduler_budget.py` passes: it never reaches stage 3 |
| `overlap` | state stand-ins on the code image | `scheduler_drive.py` — `undocumented opcode $07 at $0604` | **none declared** — this defect stops execution, so no half can survive it |
| `presowner` | the presentation writing `act_actor` | `scheduler_freshness.py` F07 — a presentation granted itself a turn it was never selected for | `scheduler_drive.py` passes |
| `splitsort` | construction and sorting split across invocations | `scheduler_freshness.py` F13 — 59 partial orders, `[0,1,2,3,4,5,6,7]` | `scheduler_drive.py` passes: it samples only at stage transitions |
| `seedinputs` | the non-zero fallback testing the inputs | `seed_qualification.py` — the fallback not installed for two non-zero cancellations | `scheduler_drive.py` passes |
| `enemyfixture` | the unclaimed-completion fixture on a self-claimed enemy | `scheduler_drive.py` — a false report of an unclaimed consumption | `scheduler_budget.py` passes |

**7 of 7 discriminating at the time this section was written. §17.1 is the
current table: ten controls, all discriminating.** `overlap` is the
exception and is reported as one: it proves the hazard is real and does **not**
prove the oracle is specific.

**THESE ARE NOT NC01–NC29.** F30 stays BLOCKED. Two further disclosures:

* The driver performs 020-G §4's two mandatory checks itself and refuses to
  sweep if either fails — it is **not** in
  `HostPythonDriverControlAnchors.DRIVERS`, because that class patches
  production sources and requires every key to name a unittest member. **When
  the prototype becomes production code in E.2 these controls must move into a
  gate-anchored driver.** A control driver outside the gate is the condition
  that class exists to end; leaving one outside is acceptable only while what
  it patches is not shipped.
* The driver also runs an **unpatched baseline** first. Without one, the first
  sweep read four `ModuleNotFoundError` exits as four working controls.

---

## 13. §3 — the completion-freshness contract

### 13.1 The contract

| element | mechanism |
|---|---|
| **publication** | the presentation's playing → idle transition, writing `anm_subject = pres_actor` and `cb_turn = $30 \| cursor`. One edge, so exactly one publication per episode |
| **phase ownership** | stage 4 is the presentation's; stages 0–3 are the scheduler's. The dispatcher does not call the scheduler at all while ACTIVE |
| **consumption** | `complete_turn`, at stage 3 only, requiring `act_actor == anm_subject` and ACTED clear; it sets ACTED and clears both fields |
| **invalidation** | selection clears `anm_subject`; consumption clears both. A second claim therefore has nothing to match |

**Zero new storage.** No round number, no sequence counter, no timestamp.

### 13.2 Why a stale completion cannot consume a later turn

1. `act_actor` is written only by selection and cleared only by consumption.
   The presentation cannot write it, so it cannot move the target to make a
   claim match.
2. The presentation's only claim is `anm_subject`, whose only value is the
   actor of the episode it is finishing.
3. A publication **is** the playing → idle edge — one per episode, no second
   edge to fire on.
4. Stage 4 blocks the scheduler entirely, so a round cannot reach its end
   while an episode is unpublished. Measured: **0 of 15 round boundaries with
   a playback outstanding.**
5. Therefore no unconsumed publication exists at the start of a later round,
   and a claim arriving later names an actor that is no longer current.

**And a round number is not available as a token anyway**: `cb_round` is one
byte and wraps at 256, so any design comparing round numbers acquires a
correctness boundary at 255 → 0.

### 13.3 What this does not establish

* It is a property of a **modelled** presentation, given bank 4's authority by
  construction. The production obligation is to hold the shipped scene to
  exactly three restrictions: **never write `act_actor`**, **publish only on
  the playing → idle edge**, and **never run the scheduler while a playback is
  outstanding**. If any fails, every step above fails.
* The scheduler **does not re-check eligibility at consumption, only at
  selection** (F10). An actor incapacitated mid-playback still has its turn
  consumed. This is recorded, not asserted: re-checking would strand stage 4
  with a claim nothing can consume.
### 13.4 The authoritative eleven, reconciled

The 022-E.1 Integrated Feasibility Continuation supplied the authoritative
§13.2 list. `freshness_authoritative.py` implements it exactly;
**11 of 11 PASS**.

| authoritative fixture | derived equivalent | status |
|---|---|---|
| G01 valid completion | F02, F04 | equivalent |
| G02 immediate duplicate completion | F05 | equivalent |
| G03 completion before playback begins | F01 | **extended** |
| G04 completion after cancellation | — | **new** |
| G05 completion after actor replacement | — | **new** |
| G06 stale completion, different actor | F07 | equivalent |
| G07 stale completion, same actor, later round | F09 | **extended** |
| G08 repeated turns, sole eligible party actor | — | **new** |
| G09 completion during formation invalidation | — | **new** |
| G10 completion during environment-only recomposition | — | **new** |
| G11 completion after diagnostic exit begins | — | **new** |

**Three equivalent (G01, G02, G06), two extended (G03, G07), six new (G04,
G05, G08, G09, G10, G11). 3 + 2 + 6 = 11.**

> **AN EARLIER SUMMARY SAID "SIX EQUIVALENT, TWO EXTENDED, FIVE NEW", WHICH
> TOTALS THIRTEEN AGAINST AN ELEVEN-ITEM LIST.** The table above was always
> right; only the prose was wrong, in two places at once — six for three and
> five for six. The script now DERIVES the counts from the table and asserts
> they sum to eleven, so the same drift cannot recur.

**The eleven obligations satisfied are exactly G01–G11**, one per authoritative
fixture, with no obligation satisfied twice and none left over. The derived
**F03, F08, F10 and F13** cover ground the authoritative list does not and are
retained as supplementary rather than renumbered into it — §2 requires
equivalent coverage be identified rather than duplicated, not that extra
coverage be discarded. **They are supplementary, not members of the eleven**,
which is where the overlap in the earlier count came from: F02 and F04 both map
to G01, so counting derived fixtures rather than authoritative obligations
inflates the total.

**Three of the eleven carry a finding rather than a clean pass:**

* **G03** — a host-forged claim arriving before playback **is honoured**. The
  scheduler cannot distinguish it from a real completion and does not try:
  `complete_turn` validates the witness and the ACTED bit, neither of which
  encodes whether playback ran. The first version of this fixture asserted the
  claim was refused and **failed on a correct implementation**. The oracle is
  now executed boundary coverage — PARTY_INPUT held open 40 frames,
  `pres_state` IDLE throughout, 0 publications, 0 consumptions — exactly the
  method §2 prescribes where a stale event is structurally impossible.
* **G04** — **cancellation is not available once playback has started.** B
  pressed during ANIM is a no-op under §5's playback input isolation, so a
  late cancel cannot create a completion with no episode.
* **G11** — **the diagnostic exit is a request, not a halt.** START sets
  `BT_F_EXIT` and the turn in flight still completes; the scene tears down at
  its own boundary.

---

---

## 14. Recorded finding — `cb_order` was not bound-checked (CORRECTED under §4)

`do_select` reads an entry from `cb_order`, transfers it to X and subscripts
`cb_flags, x` through `schedulable`. There is no bound between the two.
Measured — `ordering_extended.txt` §2, with the stray byte made to look
eligible:

| injected entry | byte read | result |
|---|---|---|
| 8 | `$0A08` | published actor `$08` |
| 9 | `$0A09` | published actor `$09` |
| 64 | `$0A40` | published actor `$40` |
| 200 | `$0AC8` | published actor `$C8` |
| 254 | `$0AFE` | published actor `$FE` |

**This is safe only by construction.** `build_order` writes nothing but slot
indices 0–7 and `CB_EMPTY`, so no authorized transition can place anything else
there — the same argument `ent_def` rested on before M1-D.2 had to bound it.
The difference is that `cb_order` is written by one routine from a loop
counter, where `ent_def` carried authored data.

**CORRECTED UNDER 022-E.1 §4, WHICH AUTHORIZED IT.** The three cases §4 names
— `$00`–`$07` valid, `$FF` sentinel, `$08`–`$FE` invalid — are separated by a
**single unsigned bound**, because the last two are both "not a combatant
index". `cmp #CB_MAX / bcs round_done` replaces `cmp #CB_EMPTY / beq
round_done` at **zero additional bytes and zero additional cycles**:
`do_select` is 77 bytes before and after, the prototype 693 before and after,
and the sentinel and invalid paths both cost 97 cycles.

**Bounded handling: an invalid entry ends the order**, exactly as the sentinel
does. `build_order` fills contiguously from slot 0, so an invalid entry means
the structure is already broken and continuing past it would consume turns in
an order nothing can account for.

Measured: **64 probes — 8 invalid values × 8 cursor positions — 0 that
published an invalid actor or reached ACTIVE**, every one ending the round at
ROUND_INIT with `act_actor = $FF`. Control `indexguard` removes the guard and
reproduces the publication of `$C8` and `$FE`.

**Two things are deliberately NOT done.** The handling is **silent** —
counting the event needs a byte and §11 authorizes no allocation — and
`build_order` is still **trusted** to write only slot indices, so the guard is
at the consumer rather than the source. Both are production obligations and
both are in §10.


## 14a. Correction to committed planning evidence — `range_reject` is 46 bytes

`evidence/m2f2-planning/rng_cycles.txt` stated **45 bytes**. Re-running the
unmodified tool against the unmodified `HEAD` source produces **46**, so the
committed output was never regenerated after `3105d7e` rewrote the range mapper
with the unconditional-acceptance path — the reconciliation that added the
byte. The `.txt` is regenerated; **the one-line size figure is the complete
diff**, and `rng_period.txt` and `rng_quality.txt` reproduce byte-identically.

### `range_verify.txt` is the OPPOSITE case and is deliberately NOT regenerated

The same sweep found `range_verify.txt` also differs from its script's current
output — and here the committed file is the **better** evidence. It preserves
the original wrong sentence ("THE COST NO LONGER RISES AS n FALLS") together
with an appended correction block, which is exactly the §1 preservation
pattern; the script was separately corrected to print the right text inline.
Regenerating it would produce a tidier file that **silently deletes the
preserved error**.

So it stays as committed, and the consequence is recorded rather than hidden:
**`range_verify.txt` is not byte-reproducible from `range_verify.py`, by
intent.** Anyone who later runs a reproducibility sweep will see it differ.
The distinction from `rng_cycles.txt` is that the latter had no preserved
correction — only a stale number with nothing explaining it, which is simply
wrong and was regenerated.

**It was found by accident and the accident is worth recording.** Adding
`.export rng_state` to the planning source — so the scheduler prototype could
share one definition of the state address rather than keeping a second copy —
made the figure change, which looked like the export having perturbed a
measurement. It had not: the figure differed with the export *and* without it.
Checking which of the two numbers was the artifact, rather than assuming the
new change caused the difference, is what turned a false alarm into a real
correction. Nothing computed from the figure, so nothing behaved wrongly; the
PRG estimate quotes the itemized total, not this line.

---

---

## 15. §7 — the isolated NES/MMC3 integration (SUPERSEDED BY §24)

> **THIS SECTION DESCRIBES THE SECOND-CONTROLLER INTEGRATION, ROM
> `bf6f585f…`, WHICH THE INDEPENDENT REVIEW REJECTED.** It is retained because
> §1 of the corrective supplement requires completed findings be preserved and
> because its measurements — the +15-byte dispatch, the unmoved RAM, the
> far-call depth — carried forward unchanged. **The current integration is
> `2fdb659b…` and is described in §24.** Where the two disagree, §24 governs.

**A REAL NES ROM, BUILT FROM TEMPORARY PRODUCTION-SOURCE COPIES IN A
THROWAWAY WORKTREE.** `tools/isolated_build.sh HEAD <worktree>
tools/integrate_sched_e1g.py world`. No committed production source is
modified, no ordinary production target builds it, and the accepted ROM
`d0f4dab7…` is untouched — verified by `git status` showing no change under
`src/`, `assets/`, `config/` or the `Makefile`.

The integration is two temporary modules and four small edits:

| file | bank | what |
|---|---|---|
| `src/world/combat_sched.s` | BANK05, switchable | the scheduler, the RNG, the range mapper, `cb_seed`, `cb_recompose` |
| `src/world/combat_pres.s` | BANK04, switchable | `cb_present`, `cb_present_reset`, `cb_input` |
| `src/world/battle_entry.s` | fixed | trampoline re-pointed at `cb_entry`; `ldy #0` at the init site; the conditional per-frame dispatch |
| `src/world/battle.s` | BANK04 | `jsr cb_input` / `jsr cb_present` at the top of `bt_update` |

### 15.1 Fixed-bank increase — **+15 bytes, not the predicted +20**

| segment | baseline | integrated | delta |
|---|--:|--:|--:|
| WORLD, WORLDRO, CODE, RODATA | — | — | **0** |
| WORLD2 (bank 63 world code) | 2,536 | 2,551 | **+15** |
| WORLDRO2 | 197 | 197 | 0 |
| **fixed-bank total** | **11,169** | **11,184** | **+15 of 20 authorized** |
| BANK04 (switchable) | 2,663 | 2,845 | +182 |
| BANK05 (switchable) | 530 | **1,535** | +1,005, **18.7% of 8,192** |

**The saving is structural, not incidental.** `dispatch_e1j.s` costed a 24-byte
parameterised fixed-bank entry plus a 4-byte table; neither is needed, because
**Y survives `far_call`** and the service selector is read in bank 5, where a
byte is abundant. The existing 18-byte trampoline is re-pointed at `cb_entry`
and costs nothing. **5 bytes of the authorization remain**, where the planning
estimate had zero margin.

### 15.2 Inherited RAM — every address unmoved

**243 combat, party, battle and overlay symbols checked: 0 moved, 0 absent**,
with `cbv_base` at the accepted `$04A2`. The integration allocates **no
permanent RAM, no zero page, no overlay field and no CHR**: every address it
uses already exists as an `=` alias over the M2-E overlay. The eleven bytes of
invocation-local scratch sit in `cmb_a`..`cmb_h` (8) and `cmb_prod` (3), both
already part of the 235-byte model.

### 15.3 The turn lifecycle runs

| | |
|---|---|
| `cb_turn` values observed | `$00 $10 $12 $14 $16 $18 $20 $30`–`$38 $41`–`$48` |
| combatants that took a turn | **all eight, 0–7** |
| `cb_round` reached | **13** |
| confirmations pressed | 98 |

### 15.4 Banking, depth, NMI and stack

| | |
|---|---|
| frames classified | 240 — **240 interactive, 0 maintenance, 0 boundary** |
| `far_call` entries | 318 |
| **peak far-call nesting depth** | **1** |
| R6 (window A) at frame boundaries | `{4}` — the battle bank |
| R7 (window B) | `{6}` — the battle resources |
| peak stack depth | **17 bytes of 256** |
| NMIs | 240, **0 inside bank-5 execution** |

**Depth 1 over 318 calls is the claim that matters.** 022-B §4 forbids a nested
far call; the integration adds a *second* far call per battle frame and the
question was whether the two are sequential. They are. Depth is counted by the
**stack pointer at entry**, as `measure_combat_lifecycle.py` established — the
first version of the pass used a counter that never decremented, reported a
peak of 330, and then printed that this proved the calls were sequential. A
figure and a conclusion that contradicted each other.

**Zero NMIs inside bank-5 execution is an observation, not a safety result.**
It says none occurred in 240 frames, which is what a short invocation inside a
long frame predicts — the same arithmetic that gave 0 of 600 for the 008-C
probe hook. What covers the hazard is the **inherited M2-A evidence**: 99 NMIs
during banked execution, 7 inside the bank-switch sequence, 0 failures, plus
invariant 3 forbidding the handler any mapper write. This run neither
strengthens nor weakens that.

### 15.5 Two integration defects only the real build could show

1. **The presentation was in the wrong bank.** `cb_present` and `cb_input`
   were first placed in bank 5 behind `battle_frame`'s conditional dispatch —
   which skips bank 5 when `cb_turn >= $40`, *precisely* when the publication
   is due. Measured: 200 battle frames with `cb_turn` reaching `$41` and
   staying there. They belong in bank 4, which is also what makes §3's
   **bank-4** ownership requirements testable at all: a presentation living in
   bank 5 could be shown to respect the field split and would say nothing
   about bank 4.
2. **The first split moved `cb_seed` and `cb_recompose` into bank 4 by
   position in the file rather than by what they write.** Both write
   scheduler-owned state — `cb_recompose` clears `cb_order`, `cb_turn` and
   every ACTED bit — so bank 4 owning them would contradict the ownership
   split the build exists to establish. ca65 caught it only incidentally,
   because they referenced a constant bank 4 did not define.

### 15.6 Three corrections to this report's own earlier findings

* **`frame_count` IS an exported symbol.** §7.1 recorded that "bank-5 code
  would need a `.global` added to `world.inc`, which is a production-source
  change". It is declared `.globalzp frame_count` at `world.inc:30`, beside
  `nmi_count` and `missed_count`, so any module including `world.inc` — which
  is every module — reads it with no production change at all. What stands is
  that it is **sixteen bits**, not the byte the original procedure assumed.
* **Eighteen constants the prototype defined already existed in
  `world.inc`** with the same names and values — `CB_ENEMY_BASE`, all six
  `CB_F_*` bits, three `BT_PHASE_*` and all eight `PAD_*` masks. ca65 reported
  every one as "already defined" on the first integration build. The
  integration inherits one definition of each rather than acquiring a second.
* **`CB_RNG_SEED_LO16`/`HI16` are production's names** for the two literals
  the prototype called `CB_RNG_SEED_LO`/`HI`. Values identical.

### 15.7 Applicable exploration timing — the water margin moved to **109**

**Required because bank 63 moved.** CLAUDE.md: re-measure this figure after any
change that relocates bank 62 or 63 code, and §15.1 relocates 15 bytes of
WORLD2. `tools/measure_water_vblank.py` on the integrated ROM, 16 authentic
phase offsets per workload:

| workload | rendering-enabled R0 writes | minimum remaining vblank |
|---|--:|--:|
| PRODUCTION: overworld, held movement, crossing, clamp, pulsed A | 734 | 113 |
| SYNTHETIC state 0, player only | 184 | 113 |
| SYNTHETIC state 1, +2 NPCs | 191 | 115 |
| **SYNTHETIC state 9, 8 active / 3 rendered, moving** | 199 | **109** |
| **total** | **1,308** | — |

* **rendering-enabled writes OUTSIDE vblank: 0.**
* writes after a PARTIAL drain: **0**.
* verdict line: *every rendering-enabled animation bank write landed inside
  vertical blank.*

**THE MARGIN IS 109, DOWN FROM M2-F.1's 112, AND THE BINDING WORKLOAD CHANGED
AGAIN.** At M2-F.1 the binding figure was the production route and state 0 at
112, with state 9 at 113; here state 9 is the binding workload at 109 and
production is 113. This is the third time the binding workload has moved
between milestones, and CLAUDE.md records the trap in as many words: *the
workload that was binding last time is the one you will assume is binding
again.* The whole sweep was read, not its tail.

**109 is above the escalation threshold of 100, so this is a measurement and
not an escalation** — but it is a three-cycle loss bought with fifteen bytes of
bank-63 relocation, and the mechanism is the understood one: an indexed read
costs one extra cycle when the index carries across a page, so moving code
moves which accesses pay it. **The specific access has not been isolated**, as
it was not at M2-D.

**AND THIS FIGURE DESCRIBES THE ISOLATED FEASIBILITY BUILD, NOT THE ACCEPTED
PRODUCTION ROM**, whose margin remains the M2-F.1 figure of 112 because
`d0f4dab7…` is byte-identical and unmodified.

### 15.8 What the integration does **not** establish

* **Complete-frame deadline behaviour.** A frame-boundary sampler cannot see
  it; it needs `frame_budget.py`'s accounting, which charges every cycle
  including the NMI. **F29 remains BLOCKED.**
* **PPU write timing** relative to vblank, and the **real VRAM queue
  high-water** — the latter needs sampling at NMI *entry*, because a
  frame-boundary read of `ppubuf_len` is always zero, which CLAUDE.md records
  twice. Measured here as 0 at every boundary, exactly as predicted, and
  therefore evidence of nothing.
* **`bt_phase` is written by both the M2-D menu and `cb_input`.** The
  integrated build has two owners for one byte. It did not prevent the
  lifecycle running, and it is a real design question for E.2 rather than a
  measurement gap.

---

## 16. §8 — execution bounds, with the overheads stated

**The two-combatant invocation budget is retained.** §2 of the interim
disposition forbids reducing it without an integrated need, and none has
appeared: the costliest integrated invocation is well inside the calculated
bound.

§8 requires three classes be kept apart. They are, and the separation is the
substance:

### 16.1 Measured component costs

| component | cycles | measured on |
|---|--:|---|
| `xorshift32_c`, entry to `rts` | **288** | flat image, real generator |
| the programmable stub that replaces it | 20 | flat image |
| `far_call` trampoline, caller's share | **149** | inherited, M2-A |
| `do_select`, valid entry at cursor 0 | 201 | flat image |
| `do_select`, sentinel or invalid entry | 97 | flat image, **identical on both paths** |

### 16.2 Calculated invocation bounds

| stage | sampled max | calculated bound |
|---|--:|--:|
| ROUND_INIT | 753 | — |
| **ROUND_ROLL** | 2,853 | **4,062** |
| ROUND_SORT | 1,897 | — |
| TURN_SELECT | 237 | — |

**The ROUND_ROLL bound is a composition and is labelled as one.** The
programmable stub and the real generator differ in cost only, and the draw
count is known exactly, so a stubbed invocation converts exactly —
`real = stubbed + draws × (288 − 20)`. It is **not** a measurement of a real
maximum-retry invocation: arranging the ten specific draws that case needs has
probability about 4 × 10⁻⁹ per seed.

**INCLUDED**: the callee from `cb_schedule` to its `rts`, all retries, the
initiative formula and the tie draw. **EXCLUDED**: the 149-cycle trampoline,
the presentation, the NMI, the queue drain, OAM, and everything exploration
does.

### 16.3 Observed complete-frame workloads

| | cycles |
|---|--:|
| worst scheduled work in a flat-image frame (`cb_input` + `cb_present` + `cb_schedule`) | 2,883 |
| the same, plus two far calls | 3,181 |
| **costliest bank-5 invocation on the integrated NES/MMC3 build** | **2,956** |
| cheapest | 61 |
| mean over 79 invocations | 1,029 |

### 16.4 The reconciliation

**2,956 integrated against 4,062 calculated, and the difference is retries
that did not occur.** The integrated run sampled whatever the real generator
produced across 13 rounds; the calculated bound pays the maximum retries the
budget permits on both combatants, by construction. The integrated figure
being *lower* is expected and is not a contradiction — it is the same
relationship as the flat image's sampled 2,853 against the same bound.

**The invalid-index guard contributes nothing to any of these figures**, and
that is measured rather than assumed: `cmp #CB_MAX / bcs` replaces
`cmp #CB_EMPTY / beq` at the same two-plus-two bytes and the same
two-plus-three cycles. `do_select` is 77 bytes before and after; the prototype
is 693 before and after; the sentinel and invalid paths both cost 97 cycles.

### 16.5 What may not be done with these numbers

**No figure here may be combined with a historical sampled idle measurement as
though that measurement were an allowance.** §8 says so and the project has
been bitten by it: the 4,644-cycle measured idle is not unreserved capacity,
the 4,500-cycle reservation sits inside it, and the 144 cycles that remain are
already less than one far call. The integrated battle frames measured here are
**240 interactive frames of a scene that does not stream, does not scroll and
runs no NPCs**; exploration's worst frame is a row crossing and nothing in this
work package measured the two together. **F29 remains BLOCKED.**

---

## 17. §9 — negative-control dispositions

### 17.1 The ten prototype controls, all discriminating

`tools/run_scheduler_controls.py`, evidence `scheduler_controls.txt`.
**10 of 10 discriminating; 9 of 10 also shown to be targeted by a must-pass
half.**

| control | reintroduces | discriminated by |
|---|---|---|
| `budget` | the roll budget in `tmp2` | `scheduler_budget.py` — 4 samples in one invocation |
| `anonlabel` | the file-scoped anonymous-label dispatch | `scheduler_drive.py` — no actor ever published |
| `overlap` | state stand-ins on the code image | `scheduler_drive.py` — `undocumented opcode $07` |
| `presowner` | the presentation writing `act_actor` | `freshness_authoritative`/`scheduler_freshness` F07 |
| `splitsort` | sort split across invocations | F13 — 59 partial orders, `[0,1,2,3,4,5,6,7]` |
| `seedinputs` | the fallback testing inputs not state | `seed_qualification.py` |
| `indexguard` | the invalid-index guard removed | `ordering_extended.py` — invalid entries published |
| `envresets` | environment-only resetting the round | `lifecycle_recomposition.py` |
| `inputreplay` | a discarded edge left unconsumed | `input_policy.py` I03 |
| `enemyfixture` | the unclaimed fixture on a self-claimed enemy | `scheduler_drive.py` — a false failure |

### 17.2 NC01–NC29 — the authoritative inventory, dispositioned

The 022-E.1 Final Feasibility Qualification Direction supplied the complete
§18 inventory. Each objective below carries the nine fields §7.2 requires:
applicable control, defective patch, executed defective path, expected
failure, observed failure, must-pass coverage, evidence, verdict and any
outstanding production obligation.

**The ten earlier prototype controls are NOT added to the twenty-nine.** Seven
of them establish an NC objective and are reused where the defective path and
the discriminating assertion genuinely match; three — `budget`, `anonlabel`
and `overlap` — establish prototype-hygiene defects that correspond to no NC
objective, and are reported as such rather than mapped to one.

The driver is `tools/run_nc_controls.py` with `tools/break_sched_nc.py`;
evidence `nc_controls.txt`. It applies each defect to a copy of the prototype
tree and then runs the feasibility scripts **in order until one fails**, so the
"observed failure" column is the script that actually caught it rather than the
one predicted.

#### The one finding that changes a prior result

**`sampler_exhaustive.py` QUALIFIES A SECOND IMPLEMENTATION, NOT THE ROUTINE
THE SCHEDULER CALLS.** `sampler_e1e.s` defines `range_decide` and `reduce_a` —
a parallel transcription of the acceptance decision and the modulo ladder,
written so the raw byte could be controlled, whose own header says "the same …
logic the scheduler would use". It is not the same code. The scheduler, the
prototype and the isolated integration all call `range_reject` and `reduce` in
`rng_candidates.s`.

So **12,032 of 12,032 qualified a copy**, and that is how the duplication was
found: NC28's biased-modulo defect was applied to the *real* mapper and no
oracle noticed, because the exhaustive test examines a different routine and
the scheduler-level tests check the cursor, the counts and the order's internal
consistency — never the roll VALUE.

`evidence/m2f2-feasibility/sampler_real.py` closes it by removing the reason
the copy existed: `range_reject` calls the generator internally, so its input
is uncontrollable *unless* the generator is replaced by the ten-byte
programmable stub `scheduler_budget.py` already uses. Result on the real
routine: **12,032 (bound, byte) pairs — the complete required inventory — 0
wrong decisions, 0 wrong reductions, 0 values outside the bound, 0 rejections
at a power-of-two bound, 0 bounds with unequal preimage counts.**

> **THE FIRST VERSION COVERED 11,520, NOT 12,032.** It took the bounds
> `roll_one` can produce — 5..49, forty-five of them — and stopped there.
> `sampler_exhaustive.py` also covers the future-use bounds **86 and 100**, so
> qualifying the real routine over a SMALLER set than the transcription would
> have left the copy's extra coverage as the only evidence for those two. The
> inventory is now 47 bounds × 256. The mapper is correct; the gap was in the oracle's
reach. **`sampler_exhaustive.py` is not retired** — its result stands for what
it tested, over a wider bound set.

This is the fourth time this project has been bitten by a second copy of
something an oracle depends on, after the palette oracle, `tile_path` and
`bench_labels`.

#### Three objectives whose condition cannot arise

Measured positively in `nc_redundancy.py` rather than inferred from a control
that did not fire — "the oracles are weak" would have been the wrong reason:

| objective | why no oracle fires | disposition |
|---|---|---|
| **NC09** already-acted actor selected | **the cursor makes it unreachable.** `do_select` scans forward from the stored cursor and advances it before publishing, so an entry is examined exactly once per round, and `do_init` clears every ACTED bit at the boundary. Measured: **200 `schedulable` calls, 0 whose subject had ACTED set** | the check is **defence in depth, four bytes, retained deliberately**. It becomes load-bearing the moment anything re-enters an order — a forced turn, a reordering ability, a restored battle. **Outstanding production obligation** |
| **NC10** revived actor acts twice | **nothing sets the bit, because no revival mechanic exists.** Measured: 0 frames with any REVIVED bit set — and the guard itself is correct, since an **injected** REVIVED combatant is skipped | **DEFERRED** to the authorized production path that introduces revival. What is missing is a producer, not a guard |
| **NC12** completion consumed twice | **masked by `act_actor`.** Consumption clears it and `do_select` immediately writes the next actor, so a duplicate claim fails the witness comparison and never reaches the ACTED test. Reaching it needs a **forged** `act_actor`, which only a host can write | defence in depth; the **prevention** is established by `presowner` and G02's executed duplicate |

#### NC19 — NO LONGER DEFERRED. Qualified with two integrated controls.

**The earlier deferral was wrong, and for a specific reason:** it reasoned
about the FLAT prototype, which contains no far call at all, and did not
consider that the isolated NES/MMC3 build contains the real banked execution
path. Evidence `integration/nc19_far_calls.txt`.

Two assertions were added to `measure_sched_frames.py` — peak nesting depth
must be 1, and at most **2** far calls per frame (one scene-level plus the
conditional scheduler dispatch) — and two disposable control builds violate one
each:

| build | verdict | depth | worst/frame | frames over bound | ROM |
|---|---|--:|--:|--:|---|
| accepted timing, clean | **PASS** | 1 | 2 | 0 | `bf6f585f…` |
| **NC19-A** prohibited nesting | **FAIL** | **2** | 3 | 14 | `a0fe0bd4…` |
| **NC19-B** excessive calls | **FAIL** | 1 | **6** | **238** | `38a0d018…` |

Observed must-fail assertions:

```
NC19-A: !! a far call reached nesting depth 2: 022-B §4 forbids nesting
NC19-A: !! 14 frames made more than 2 far calls, worst 3
NC19-B: !! 238 frames made more than 2 far calls, worst 6
```

**THE TWO ASSERTIONS ARE INDEPENDENT AND CONTROL B PROVES IT.** The
excessive-call build has nesting depth **1** — its four scene calls are
sequential — so a depth check alone passes it completely; only the per-frame
bound catches it. Conversely the nesting build exceeds the bound only
incidentally, on 14 frames, and what *names* it is the depth of 2.

**Must-pass coverage retained:** the clean build passes both assertions and
every other check in the same tool — buckets summing in 240 of 240, zero missed
deadlines, peak stack 17 of 256.

**A deliberately introduced defect in a disposable control authorizes nothing
in production.** Neither control touches a committed source and both worktrees
are discarded. **Outstanding production obligation, unchanged and narrower:**
`src/world/combat.s` must continue to name neither `far_call`, `far_bank` nor
`far_addr`, which a committed host test already asserts.

#### The full disposition matrix

| ID | objective | control | executed defective path | observed failure | verdict |
|---|---|---|---|---|---|
| NC01 | Zero RNG state accepted without protection | `seedinputs`, reused | the non-zero fallback tests the inputs instead of the assembled state | `seed_qualification.py` — the fallback not installed for two non-zero cancellations | **DISCRIMINATING (reused)** |
| NC02 | Biased range mapping or incorrect rejection | `break_sched_nc.py NC02` | the rejection threshold is ignored: every byte is accepted | `sampler_real.py` — !! 10198 wrong acceptance decisions | **DISCRIMINATING** |
| NC03 | Initiative arithmetic wraps | `break_sched_nc.py NC03` | the initiative add's carry is ignored, so the sum wraps | `initiative_exhaustive.py` — !! agility 1, roll 255: routine 1, expected 255 | **DISCRIMINATING** |
| NC04 | Incorrect tie comparison | `break_sched_nc.py NC04` | the tie comparison is dropped: equal initiative falls to slot order | `ordering_extended.py` — !! all initiative equal: members [1, 2, 3, 7] init [100, 100, 100, 100, 100, 100, 100, 100] tie [46, 10, 161,  | **DISCRIMINATING** |
| NC05 | Duplicate order insertion | `break_sched_nc.py NC05` | the order-construction cursor does not advance, inserting duplicates | `ordering_extended.py` — raise AssertionError("cb_schedule did not return") | **DISCRIMINATING** |
| NC06 | Sparse slot skipped | `break_sched_nc.py NC06` | a sparse slot is skipped: the roll cursor jumps past a hole | `scheduler_budget.py` — !! alternating holes: completed 1 of 4 | **DISCRIMINATING** |
| NC07 | Absent actor selected | `break_sched_nc.py NC07` | an absent combatant is selected: participation is unconditional | `ordering_extended.py` — !! distinct initiative: members [6] init [165, 203, 50, 153, 215, 15, 66, 63] tie [91, 173, 213, 71, 37, 145,  | **DISCRIMINATING** |
| NC08 | KO actor selected | `break_sched_nc.py NC08` | a KO combatant is selected: the ALIVE bit is not required | `scheduler_drive.py` — !! KO party member excluded: acted [4, 0, 1, 2, 5, 6, 7] | **DISCRIMINATING** |
| NC09 | Already acted actor selected | `break_sched_nc.py NC09`, applied | condition unreachable -- the cursor is monotonic; 200 `schedulable` calls, 0 with ACTED set | no script fails, and the reason is measured in `nc_redundancy.txt` | **CONDITION CANNOT ARISE** |
| NC10 | Revived actor receives prohibited same-round turn | `break_sched_nc.py NC10`, applied | condition unreachable -- no revival mechanic; 0 frames with REVIVED set, injected one skipped | no script fails, and the reason is measured in `nc_redundancy.txt` | **CONDITION CANNOT ARISE** |
| NC11 | Premature round completion | `break_sched_nc.py NC11` | the round completes prematurely, at the first unavailable entry | `scheduler_drive.py` — !! mid-round ineligibility: victim 2 acted=False, 0 of 4 later entries reached | **DISCRIMINATING** |
| NC12 | Turn completion consumed twice | `break_sched_nc.py NC12`, applied | condition prevented -- `act_actor` is cleared and advanced before a duplicate can match | no script fails, and the reason is measured in `nc_redundancy.txt` | **CONDITION CANNOT ARISE** |
| NC13 | Cancelled command consumes turn | `break_sched_nc.py NC13` | a cancelled command consumes a turn: B confirms during playback | `freshness_authoritative.py` — !! G04 completion after cancellation: B pressed during playback: `pres_state` still PLAYING (True), phase stil | **DISCRIMINATING** |
| NC14 | Enemy index reaches party presentation | `break_sched_nc.py NC14` | an enemy index reaches the party presentation path | `freshness_authoritative.py` — raise AssertionError("no party actor reached PARTY_INPUT") | **DISCRIMINATING** |
| NC15 | Empty-roster scheduling loop | `break_sched_nc.py NC15` | an empty roster enters the scheduling loop instead of holding | `scheduler_drive.py` — !! hold no enemies: stage 64, rng (57, 176, 71, 128) | **DISCRIMINATING** |
| NC16 | Formation replacement retains obsolete order | `break_sched_nc.py NC16` | formation replacement retains the obsolete order | `freshness_authoritative.py` — !! G09 completion during formation invalidation: a formation replacement during actor 0's playback: order [4,  | **DISCRIMINATING** |
| NC17 | Environment-only change resets order | `envresets`, reused | environment-only recomposition falls through to the fresh-round arm | `lifecycle_recomposition.py` — state changed on an environment-only recomposition | **DISCRIMINATING (reused)** |
| NC18 | Eligible input lost or incorrectly deferred | `inputreplay`, reused | a discarded edge is left unconsumed and replays | `input_policy.py` — I03: edges accepted on arrival at PARTY_INPUT | **DISCRIMINATING (reused)** |
| NC19 | Excessive or nested far-call execution | `break_integ_far_nesting.py` and `break_integ_far_excess.py`, as disposable integrated builds | bank 5 far-calls into bank 5 (nesting); the scene issues four far calls per frame (excess) | `measure_sched_frames.py` — depth 2 on A; 238 of 240 frames over the 2-call bound on B | **DISCRIMINATING (two controls, two independent assertions)** |
| NC20 | Presentation consumes RNG or advances scheduler | `presowner`, reused | the presentation writes `act_actor` | `freshness_authoritative.py` — F07/G: a presentation granted itself a turn | **DISCRIMINATING (reused)** |
| NC21 | Power-of-two threshold mishandled | `break_sched_nc.py NC21` | a power-of-two bound takes the threshold path instead of the mask | `sampler_real.py` — !! 768 wrong acceptance decisions | **DISCRIMINATING** |
| NC22 | Rejection-budget exhaustion ignored | `break_sched_nc.py NC22` | rejection-budget exhaustion is ignored: the cursor advances anyway | `scheduler_budget.py` — !! first-combatant exhaustion wrong (did=True, att=2, comp=0, draws=8) | **DISCRIMINATING** |
| NC23 | Stale sort cursor | `break_sched_nc.py NC23` | the sort's outer cursor is left uninitialised | `ordering_extended.py` — !! distinct initiative: members [6, 7] init [48, 154, 125, 104, 249, 231, 206, 134] tie [160, 212, 248, 107, 1 | **DISCRIMINATING** |
| NC24 | Incorrect sort accepted because it terminates | `splitsort`, reused | construction and sorting split, so an incorrect order terminates | `scheduler_freshness.py` — F13: 59 partial orders, order [0,1,2,3,4,5,6,7] | **DISCRIMINATING (reused)** |
| NC25 | Out-of-range order access | `indexguard`, reused | the invalid-index guard removed | `ordering_extended.py` — invalid entries 200 and 254 published as $C8 and $FE | **DISCRIMINATING (reused)** |
| NC26 | Stale completion migrates to a later actor | `presowner`, reused | the ownership split collapsed, letting a stale claim match | `freshness_authoritative.py` — G05/G07: a claim for a replaced actor | **DISCRIMINATING (reused)** |
| NC27 | Inclusive initiative range treated as exclusive | `break_sched_nc.py NC27` | the inclusive initiative range is treated as exclusive | `scheduler_rng.py` — !! no exhaustion observed in 12000 samples at the worst bound, where 7.90 were predicted | **DISCRIMINATING** |
| NC28 | Biased modulo shortcut | `break_sched_nc.py NC28` | the range reduction becomes a biased mask over a non-power-of-two n | `sampler_real.py` — !! 9022 wrong reduced values | **DISCRIMINATING** |
| NC29 | Empty-order early return removed | `break_sched_nc.py NC29` | the empty-order early return is removed | `ordering_extended.py` — !! invalid entry 8 was not contained | **DISCRIMINATING** |

<!-- executed 18, reused 7, cannot-arise 3, deferred 1, total 29 -->

**All twenty-nine accounted for: 19 discriminated by an executed NC control, 7
by a reused prototype control, 3 whose condition cannot arise, 0 deferred.
19 + 7 + 3 = 29**, counted from the table rather than asserted. **NC19 moved
out of the deferred column in this supplement** — see below.

**Three prototype controls map to no NC objective and are reported as such**:
`budget` (the roll budget in scratch), `anonlabel` (the file-scoped dispatch)
and `overlap` (state stand-ins on the code image) establish prototype-hygiene
defects. They are retained because §1 requires the original failing experiments
be preserved, and they are **not** offered as satisfying any of the
twenty-nine.

**Two additional objectives the direction names separately:**

| objective | established by |
|---|---|
| scheduler-flag collision prevention | `phase_encoding.txt` — 11,340 tuples enumerated, 10,998 classified to exactly one phase; the dispatch reads `cb_turn` alone and **no `bt_flags` bit**, which is what removed the §8 collision |
| partial-order publication prevention | `splitsort` + F13 — **2,400 frame-boundary observations, 360 sentinels, 2,040 complete, 0 partial**, with both classes required so a run that never built an order cannot pass |


**The authoritative §18 list is not recorded in this repository.** Two members
are anchored by name and both are satisfied:

| id | objective, as named in the directions | disposition |
|---|---|---|
| **NC01** | the zero-state RNG defect | **SATISFIED** — `rng_reference.txt` demonstrates five steps from a zero state leaving it zero, and control `seedinputs` shows an input-conditioned fallback letting 255 of 256 zero-producing combinations through |
| **NC25** | actor-index protection | **SATISFIED** — control `indexguard`, 64 probes across 8 invalid values × 8 cursor positions; without the guard, entries 200 and 254 publish as actors `$C8` and `$FE` |

For the remaining twenty-seven, §9's rule is applied literally: **the ten
prototype controls are not added to the twenty-nine**, and none is offered as
satisfying an objective whose defect, execution path and discriminating
assertion have not been shown equivalent. **F30 remains BLOCKED**, and what it
is blocked on is a list, not a measurement: supply the §18 enumeration and the
mapping can be done in an hour.

### 17.3 Two disclosures about the driver

* It performs 020-G §4's two mandatory checks itself and **refuses to sweep**
  if either fails, and it runs an **unpatched baseline** first — because the
  first sweep read four `ModuleNotFoundError` exits as four working controls.
  It is deliberately not in `HostPythonDriverControlAnchors.DRIVERS`, which
  patches production sources and requires every key to name a unittest member.
  **When the prototype becomes production code in E.2 these controls must move
  into a gate-anchored driver.**
* **No control may be constructed with an empty expectation.** `overlap` was,
  and it reported DISCRIMINATING on an unrelated failure while the three
  controls that had expectations correctly reported FAILED FOR THE WRONG
  REASON. The constructor now asserts it.

---

## 18. Reproducing the isolated integration (see §24.1 for the current set)

The worktree is removed after measurement, so the build is reproduced rather
than preserved:

```
tools/isolated_build.sh HEAD /tmp/<unique-path> \
    tools/integrate_sched_e1g.py world
```

expected ROM `bf6f585f90955fdebd8ee47cdd221c8a79611d9808950327765407f0de81b133`
— the **accepted playback timing** build. The other four:

| patch script | build |
|---|---|
| `integrate_sched_e1g.py` | accepted timing — `bf6f585f…` |
| `integrate_sched_e1g_fast.py` | accelerated stress — `354267b0…` |
| `integrate_sched_e1g_qualify.py` | deterministic seed — `9458f7f6…` |
| `integrate_nc19_nesting.py` | NC19-A control — `a0fe0bd4…` |
| `integrate_nc19_excess.py` | NC19-B control — `38a0d018…` |

Then:

```
tools/measure_sched_integration.py --rom ... --map ... --dbg ...
tools/measure_water_vblank.py      --rom ... --map ... --dbg ...
```

**Use a unique worktree path per run and remove it when done.** CLAUDE.md
records why: an aborted Mesen run leaves a directory without owner write
permission, `git worktree remove --force` then reports "is not a working
tree", and `isolated_build.sh` correctly refuses the survivor with
`FATAL: ... already exists` — a failure that has nothing to do with what is
being measured.

**The integration modules are committed as EVIDENCE, under
`evidence/m2f2-feasibility/integration/`, and are not in a production source
path.** `tools/integrate_sched_e1g.py` copies them into the worktree. Nothing
in `WORLD_OWN` references them in the committed tree, so no ordinary target
can build them.

---

## 19. §5 — F05: the deterministic qualification override (identities superseded by §24.6)

> The ten verifications stand; the **build identities in this section belong
> to the superseded integration**. F05 was re-run on the corrected pair —
> ordinary `2fdb659b…`, qualification `f60e4396…` — and passes **10 of 10**;
> §24.6 records it.

`tools/qualify_seed_builds.py`, evidence `integration/seed_builds.txt`.
**10 of 10 verifications pass.**

| build | purpose | ROM |
|---|---|---|
| **A** | ordinary production-equivalent feasibility, **accepted playback timing** | `bf6f585f90955fdebd8ee47cdd221c8a79611d9808950327765407f0de81b133` |
| **B** | deterministically seeded qualification | `9458f7f69c732298cb770ac3bb658a4058de8975bd712bbb713b84a47a359308` |

Build flags: **no ca65 command-line flag differs.** Build B's patch script
inserts `CB_QUALIFY_SEED = 1` ahead of the module's `.include`, and the
module's `.ifdef` block is assembled only then.

```
tools/isolated_build.sh HEAD <path> tools/integrate_sched_e1g.py         world
tools/isolated_build.sh HEAD <path> tools/integrate_sched_e1g_qualify.py world
```

| # | verification | result |
|--:|---|---|
| S01 | both builds use the qualified RNG transition | 64 steps from one state: both match the independent reference and each other |
| S02 | ordinary seeding uses the approved inputs | the five aliases resolve to `frame_count`, `frame_count + 1`, `demo_map`, `player_mt_x`, `player_mt_y`, and the seed **differs** between two entry conditions |
| S03 | frame-counter coherence across NMI activity | **0 NMIs inside `cb_seed`** |
| S04 | the qualification build uses the designated seed | `rng_state` = `$7B $A1 $9E $2C` after entry |
| S05 | identical seeds and inputs reproduce the sequences | two runs, 240 samples, identical RNG, initiative and order — with the initiative vector changing 7 times, so it is not a constant comparison |
| S06 | the non-zero fallback is exercised | inputs (5, 0, 5, 5, 0) — non-zero, cancelling — install the literal |
| S07 | no runtime override flag exists | the selector is an assembler symbol; no instruction in either build reads a qualification byte |
| S08 | the ordinary build excludes the override | BANK05 **1,535 → 1,555**; the 20 bytes are **absent from A's ROM** |
| S09 | no new storage | 98 RAM symbols, 0 moved in either build |
| S10 | the accepted production ROM untouched | `d0f4dab7…` |

**The frame-counter hazard is real and the answer is structural.** `cb_seed`
reads `frame_count` then `frame_count + 1` as two instructions, so an NMI
between them with the low byte at `$FF` would pair a pre-increment low byte
with a post-increment high byte. It runs inside `battle_compose`'s forced-blank
maintenance frame and no NMI was observed inside it — **and the consequence
would be a different seed, not an invalid one**, since the only requirement on
the mix is that it be non-zero, which the fallback guarantees independently.

**Two corrections this section carries.** S02's first version looked for a
literal substring and the aliases are column-padded, so it reported all five
absent; and its dynamic half pressed the battle gesture twice, which varies
nothing, because SELECT + A enters a battle and the map selector is B + A.
S09's first version compared bank-4 **code** labels as if they were storage and
reported "36 moved" for a change that allocates nothing.

---

## 20. §6 — F29: complete-frame accounting

`tools/measure_sched_frames.py`, evidence `integration/frame_accounting.txt`.
600 frames, instruction by instruction, every cycle charged to exactly one
bucket.

### 20.1 Workload classification — the 240-frame figure reconciled

| class | frames | worst | mean |
|---|--:|--:|--:|
| presentation playback | 297 | 29,783 | 29,780 |
| noninteractive scheduler | 204 | 29,785 | 29,780 |
| interactive party input | 99 | 29,786 | 29,780 |

**The earlier "240 interactive" was a RENDERING classification, not a workload
one.** Every battle frame has rendering enabled, so a rendering-based
classifier calls them all interactive — true, and silent about what the frame
did. Forced-blank maintenance, transition boundaries and exploration
restoration appear only around the scene load, which this window excludes by
construction: it starts after `fade_level` reaches 0.

### 20.2 The buckets — active separated from idle

Measured on the **accepted-timing** build, 600 frames.

| bucket | worst frame | all 600 frames |
|---|--:|--:|
| NMI | 1,300 | 794,319 |
| bank 5 scheduler | 0 | 46,960 |
| bank 4 presentation | 132 | 45,068 |
| banked callee + trampoline | 4,271 | 2,562,427 |
| **`wait_frame` — IDLE** | 24,021 | 14,378,439 |
| **main loop and scene — ACTIVE** | 62 | 41,086 |
| **frame total** | **29,786** | **17,868,299** |

**The buckets sum to the frame in 600 of 600 frames**, which is the cycle-
conservation result §4 asks be retained.

`wait_frame` is the idle **by definition** — it sets `nmi_ready` and spins
incrementing `idle_lo`/`idle_hi` until `nmi_count` changes — so separating it
needs no heuristic.

> **TWO CORRECTIONS TO THIS TABLE'S EARLIER FORM.** The idle spin was folded
> into `main`, which made every frame total read as ~29,780 and hid the margin
> entirely. And **the attribution state was reset every frame**, so an interval
> straddling a frame boundary lost its bucket: `wait_frame` is *waiting for the
> NMI that ends the frame*, so it straddles routinely, and one noninteractive
> frame reported **29,780 cycles active with zero deadline margin** — impossible
> when the costliest scheduler invocation in the run is 2,951. Hoisting the
> state out of the frame loop moved 2.5 million cycles from `main` to the
> banked-callee bucket, where they belong: almost all active work in a battle
> frame is the bank-4 scene running inside its far call.

### 20.2a Active workload and deadline margin, by frame class

| class | worst active | margin | mean active |
|---|--:|--:|--:|
| presentation playback | 6,426 | 23,354 | 5,605 |
| noninteractive scheduler | 10,450 | 19,330 | 8,023 |
| interactive party input | 8,783 | 20,997 | 6,349 |
| enemy placeholder | 8,458 | 21,322 | 8,447 |
| **all classes** | **10,450** | **19,330** | 5,816 |

Margin is against 29,780 cycles, the NTSC frame.

**This is a sampled active maximum, not an exhaustive worst case.** It is the
worst of 600 frames of one battle under one input cadence. It is not a bound
and is not described as one.

### 20.3 Deadline, stack, queue, mapper

| | |
|---|---|
| **missed deadlines (`missed_count` delta)** | **0** |
| frames whose charged total exceeds 29,781 | **the straddling instruction, not a deadline**; largest overshoot **5 cycles** |
| peak stack depth | 17 of 256 |
| **VRAM queue high-water, at NMI ENTRY** | **66 of 84** |
| **peak far-call nesting depth** | **1** |
| worst far calls in one frame | **2**, 0 frames above the bound |
| mapper transitions | R6 4↔0, R6 0↔5; **R7 never moved** |

A frame-boundary read of `ppubuf_len` is always 0 because the flush has
happened. Comparing a charged total against 29,781 reported missed deadlines on
a build that missed none; **`missed_count` is the engine's own oracle**.

### 20.4 What drove the demonstration — §6 asks explicitly

| | |
|---|---|
| rounds completed | 13 |
| combatants that took a turn | all eight |
| confirmations pressed | 100 |
| cadence | A every 2 frames while a party actor waits |

**Ordinary controller input, at an extraordinary cadence, with an accelerated
presentation. All three are disclosed because all three matter:**

* the confirmations are **real controller presses** through `set_buttons`,
  polled by the engine's own `input_poll` in the NMI. **No completion is
  injected and the harness writes no scheduler state in this run**;
* but A is pressed every other frame whenever a party actor waits, which **no
  player sustains**. It compresses the round rate and is not a pacing claim;
* and **`PRES_FRAMES = 3` is an accelerated playback.** A real battle
  animation is tens of frames. **The thirteen-round demonstration is reachable
  at this frame count only because playback is three frames**, so the round
  rate must not be read as a gameplay figure at all.

What the run does establish is that the lifecycle advances correctly under
real input with every cycle accounted for.

### 20.5 Reconciliation, and what may not be done with it

| | cycles |
|---|--:|
| sampled costliest bank-5 invocation, accelerated stress build | **2,951** |
| sampled costliest bank-5 invocation, accepted-timing build | **2,924** |
| **calculated worst roll invocation** | **4,062** |
| difference against the accepted-timing sample | 1,138 |

The two sampled figures are close because the bound on a roll invocation does
not depend on playback length — only on how many combatants it samples and how
many retries they take. The accepted-timing build simply completes fewer rounds
in 600 frames (41 bank-5 invocations against 202), so it samples the
distribution less.

The difference is **retries that did not occur**. The calculated figure pays
the maximum retries the budget permits on both combatants, by construction;
this run paid whatever the real generator produced. **The sampled maximum is
not a proven upper bound and is not described as one.**

**No historical idle measurement is treated as an allowance.** The 4,644-cycle
measured idle is not spare capacity: the 4,500-cycle reservation sits inside it
and the 144 cycles left are already less than one far call. **These are battle
frames, not exploration frames, and nothing in this work package measured the
two together.**

---

## 20a. §3 — the lifecycle at the ACCEPTED playback timing (SUPERSEDED BY §24.2)

> **THIS SECTION MEASURED `cb_present`'s REPLACEMENT TIMER**, which the
> correction deletes, so its subject no longer exists. `qualify_playback_timing.py`
> is retired with the reason recorded in §24.9 and its coverage moved into
> §24.2 — L08 measures the **inherited** `bt_anim_tick`. The three playback
> quantities it distinguishes (32 constant, 26 historical, 30 observed) are
> carried forward.

**No earlier integrated run used the accepted timing.** Every integrated figure
submitted before this supplement ran `PRES_FRAMES = 3`, and the proof is an
artifact identity: the accelerated build now reproduces
**`354267b00bc164288658715b34b8a2d72d6d1aec64ac30219f8808b530807bf9`**, which
is byte-for-byte the ROM previously reported as "build A, ordinary". It was
never ordinary.

`PRES_FRAMES` now defaults to **`::BT_ANIM_FRAMES`**, M2-D's approved animation
length of 32 — **taken from the accepted constant, not transcribed**, so it
cannot drift from the thing it is meant to match. The three-frame variant is
selected by `CB_FAST_PLAYBACK` and is retained as separate stress evidence.

| build | playback | ROM |
|---|---|---|
| **accepted timing** | `BT_ANIM_FRAMES` = 32 | `bf6f585f90955fdebd8ee47cdd221c8a79611d9808950327765407f0de81b133` |
| accelerated **stress** | 3 frames | `354267b00bc164288658715b34b8a2d72d6d1aec64ac30219f8808b530807bf9` |
| deterministic qualification | 32 frames | `9458f7f69c732298cb770ac3bb658a4058de8975bd712bbb713b84a47a359308` |

`tools/qualify_playback_timing.py`, evidence
`integration/playback_accepted.txt`. **7 of 7 verifications pass.**

| # | verification | result |
|--:|---|---|
| P01 | actual party command selection | a party actor waited in PARTY_INPUT with the presentation idle; **one real A edge** started its playback |
| P02 | accepted demonstration playback duration | **31 frames** against `BT_ANIM_FRAMES` = 32 |
| P03 | publication and consumption | the actor's ACTED bit set after its playback published |
| P04 | repeated turns by the same actor | 4 rounds at the accepted timing, actors taking turns in more than one |
| P05 | input isolation during playback | A, B and DOWN tapped mid-playback: phase, actor and every flag byte unchanged |
| P06 | no scheduler progression during unfinished playback | **25 frames of outstanding playback walked instruction by instruction, 0 entries into bank 5** |
| P07 | no stale completion into a later turn | the last claim re-asserted after its turn closed changed at most the one actor legitimately acting |

**P05 is the verification that needed this run.** Three frames barely gives a
player time to press anything; a 32-frame playback is where input isolation
actually matters.

**The accelerated workload is retained as stress evidence and is not offered as
gameplay qualification** — §20.4's disclosure stands and now has a
non-accelerated counterpart to be read against.

---

## 21. §2 — Y-register preservation, qualified

The +15-byte arrangement depends on it: the service selector travels in Y
through `far_call`, so the parameterised entry costs the fixed bank nothing.

**Static.** `BANKED_EXECUTION.md` §11 states A and X are not argument
registers because `mmc3_set_prg_a` clobbers both, **Y survives**, and C is
preserved. `src/world/farcall.s` touches Y nowhere.

**Executed.** The integration *depends* on it in both directions and both work:
`cb_entry` is reached with Y = 0 for the initializer and Y = 1 for the
per-frame service, through the **same** 18-byte trampoline, and the two
dispatch correctly — 202 bank-5 invocations of service 1 and a service-0 call
per battle entry across 600 frames, with 13 rounds completed. Had Y not
survived, the selector would have been whatever `mmc3_set_prg_a` left and the
dispatch would have taken one arm always.

**It is a dependency, not merely a convenience.** If a future change to
`far_call` clobbers Y, this arrangement silently selects the wrong service and
the fixed-bank cost returns to the 24-byte parameterised entry plus its 4-byte
table — which would breach the 20-byte ceiling by itself.

---

## 22. §9 — the final evidence package

### 22.1 Revision and artifact identities

| | |
|---|---|
| branch | `m2f-combatant-state` |
| **branch revision** | **`21c4c7113719a65245d8d98846958edfb3e443f3`** (the 022-D closure commit; this work package's files are uncommitted against it) |
| `main` | `e1b1758` — unchanged |
| **accepted production ROM** | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` |
| accepted PRG | `ab86c9fb79ab04726dc63a72ad055c497f847127a3fe2e6af57127826e81db1d` |
| accepted CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` |
| **isolated ROM — the CORRECTED integration** | **`2fdb659b6ffc64dc9521e129c6b1fe5fc0a18a890f69ef850a2701be167d87a8`** |
| isolated ROM — deterministic **qualification** seed | `f60e43964894402ae8d5178e371715cf30c1bbf8bee9529de96bb09d5b5fe693` |
| isolated ROM — **NC19-A**, prohibited nesting (control) | `cd4140a7f597c58fe63f1e621c60bd0426a5a68423bee4c237e61a84204c6a6b` |
| isolated ROM — **NC19-B**, excessive far calls (control) | `14e9da2a5bc32ead1f19e73635147ba61b08369ace59c424d1becc61efbf161d` |
| superseded identities, recorded not reused | `31bb7447…` (pre-`cb_seed`), `49364248…` and `9458f7f6…` (pre-timing-split qualification), `bf6f585f…` (the SECOND-CONTROLLER integration), `354267b0…` (its accelerated stress variant), `a0fe0bd4…` / `38a0d018…` (NC19 controls against it) |
| production paths touched | **none** — `src/`, `assets/`, `config/`, `Makefile`, `release*/` |

> **NEITHER ISOLATED ROM IS AN ACCEPTED ARTIFACT OR A RELEASE PACKAGE.** They
> are throwaway-worktree build products, reproduced on demand by §18's
> instructions and deliberately given no release designation. **The Executive
> validation applies to the accepted M2-F.1 ROM only; the M2-F.2 feasibility
> ROMs have received no Executive production acceptance.**

### 22.1a §1 — the local review bundle

`tools/make_e1g_bundle.py` collects the final evidence into
**`review-m2f2-feasibility/`** with a SHA-256 manifest of **101 files**, and
refuses to report success if any production path has changed.

**It pushes and publishes nothing.** The remote branch accessible to the
Milestone Manager remains at `21c4c71`; the bundle is a local convenience copy.
It is deliberately **not** named `release-*` — every other `release*/`
directory here is an accepted package, and a bundle named that way would read
as one at a glance. **The isolated feasibility ROMs carry no accepted-artifact
or release-package designation.**

Contents: the final report, the architecture proposal and planning
reconciliation, all of `evidence/m2f2-feasibility/` and
`evidence/m2f2-planning/`, the five integration patch scripts, the two control
drivers, the four measurement tools and every `break_sched_*` and
`break_integ_*` control.

### 22.2 Final criterion totals, parsed

Counted by parsing the §8 matrix rows, not written out — this report has twice
had a hand-written total that did not add up:

| verdict | count |
|---|--:|
| **PASS** | **31** |
| **EVIDENCE COMPLETE, managerial verdict reserved** | **3** — F15, F16, F18 |
| **ACCEPTED for the reviewed arrangement** | **1** — F25, per the corrective supplement §1 |
| BLOCKED | 0 |
| FAIL | 0 |
| **total** | **35** |

**The four reserved criteria are not represented as independently verified.**
§1 of the final direction reserves their PASS disposition to independent
inspection of the exact integrated source and evidence revision, and this
report does not pre-empt it.

### 22.3 Negative-control inventory

**29 of 29 dispositioned, 0 deferred**: **19** discriminated by an executed NC
control, **7** by a reused prototype control, **3** whose condition cannot
arise (measured, not inferred). Plus flag-collision and partial-order
prevention. Three prototype controls map to no NC objective and say so. §17.2.

Counted by parsing the §17.2 table, not written out.

### 22.4 Final resource ledger

| resource | before | after | authorization |
|---|--:|--:|---|
| fixed bank 62 + 63 | 11,169 | **11,184** | **+15 of 20**, five spare |
| bank-63 world code | 4,290 | **4,305** | of 4,310 |
| cumulative fixed-bank draw | 63 | **78** | of 83 |
| switchable bank 4 | 2,663 | 2,845 | not fixed-bank |
| switchable bank 5 | 530 | **1,535** (accepted) / 1,555 (qualification) | of 8,192 |
| permanent RAM | — | **0 new** | 98 RAM symbols, 0 moved |
| zero page | — | **0 new** | — |
| overlay fields | — | **0 new** | 235 of 288, 53 spare, unmoved |
| CHR | — | **0 new** | `c14cf5ea…` |
| water-vblank minimum | 112 | **109** | threshold 100 |

### 22.5 Failed experiments and corrected reruns, retained

`evidence/m2f2-feasibility/scheduler-defects/README.md` plus the corrections
recorded in place: §14 (the invalid-index finding and its zero-cost
correction), §14a (two stale committed planning outputs, one regenerated and
one deliberately not), §15.5 (two integration defects only the real build
showed), §15.6 (three corrections to this report's own findings), §17.2 (the
duplicate range-mapper implementation), §19 (three corrections in the seed
qualification), §20.2–20.3 (three labelling and oracle corrections in the
frame accounting).

### 22.6 Remaining assumptions and limitations

1. **Two playback timings exist and must not be confused.** The ordinary
   build uses the accepted `BT_ANIM_FRAMES` = 32 and every integrated figure
   in §20 and §20a comes from it. The three-frame build is **stress evidence
   only**; its round-rate figures are not gameplay figures. The earlier
   submission's "build A, ordinary" was in fact the accelerated build —
   `354267b0…` — and that is recorded rather than quietly replaced.
2. **No battle frame has been measured against exploration's worst frame.**
   F29's scope is a scene that does not stream, scroll or run NPCs.
3. **`bt_phase` has two writers** in the integrated build — the M2-D menu and
   `cb_input`. It did not prevent the lifecycle running; it is a design
   question for E.2.
4. **Bank 4 must be held to §3's three restrictions.** The freshness argument
   rests on them entirely.
5. **`build_order` is trusted** to write only slot indices; the guard is at
   the consumer. **The invalid-entry handling is silent** — counting it needs
   a byte.
6. **NC09 and NC12 are defence in depth** whose necessity cannot be
   demonstrated while the cursor is monotonic and `act_actor` is cleared on
   consumption. **NC10 alone remains deferred**, to the authorized production
   path that introduces revival; **NC19 is no longer deferred** and is
   qualified by two integrated controls (§17.2).
7. **The water margin of 109 describes the feasibility build**, not the
   accepted ROM, whose figure remains 112.
8. **Y-register preservation is a load-bearing dependency** of the +15-byte
   arrangement (§21).

### 22.7 §8 — regression qualification, confirmed not repeated

**The inherited 1,402-test gate result and the 679-test host suite are
retained**, and the full gate was deliberately **not** re-run: §1 forbids
repeating unaffected successful qualification and §8 forbids repeating the
whole gate to accommodate isolated feasibility experiments.

The confirmation §8 does require:

| | |
|---|---|
| changed paths, by category | `CLAUDE.md` 1, `docs/` 1, `evidence/` 32, `tools/` 18 |
| **`src/`, `tests/`, `assets/`, `config/`, `Makefile`** | **0 — not one file** |
| accepted ROM / CHR | `d0f4dab7…` / `c14cf5ea…`, unchanged |
| host suite re-executed after the final changes | **679 tests, OK, 0 skips** |

**No inherited test path or production build is affected**, so no further
regression qualification applies. The host suite was re-run anyway because it
carries every control-anchor test, and eighteen new files landed in `tools/`.

### 22.8 Administrative event — the stale worktree-registration cleanup

Recorded as §6 of the final direction requires.

**What happened.** `git worktree remove --force` was run over every `/tmp`
worktree registration, which deregistered **about seventy** entries, not only
the two this work package created. They accumulated across earlier assignments'
control sweeps — the farcall, dispatch, overlay, combat and fixture sets — whose
`/tmp` directories had already been removed by their own drivers or by reboot,
leaving registrations pointing at nothing.

**What was confirmed afterwards:**

| | |
|---|---|
| active worktrees remaining | **1** — the repository itself, at `21c4c71` |
| committed evidence removed | **none.** All evidence lives under `evidence/`; the `/tmp` strings in older evidence files are **recorded paths inside captured output**, not live references |
| recoverable engineering work removed | **none.** Every isolated build is reproduced on demand from `tools/isolated_build.sh` plus a patch script (§18), and every artifact identity is recorded in §22.1 |
| working tree | unchanged apart from this work package's files |

**The one thing worth noting for next time:** the cleanup was wider than
intended because the loop took every `/tmp` registration rather than the two
paths this package recorded. Nothing was lost, and the correct habit is the one
§18 already states — a unique worktree path per run, removed by the run that
created it.

### 22.9 Assignment 022-D

**Submitted and technically reviewed. Formal Headquarters administrative
closure acceptance remains a separate dependency and is not claimed here.**

---

## 23. Stopping condition

**Submitted for final Milestone Manager review and Headquarters acceptance.**

022-E.2 and 022-E.3 are not begun. No committed production source is modified;
no RAM, zero page, overlay field or CHR is allocated; fixed-bank consumption is
15 of the approved 20; `main` is untouched and no tag, history rewrite or
publication has occurred.

---

## 24. The independent-review corrective supplement

The review's three findings were correct. This section records what changed,
what it cost, and the six measurement tools the change invalidated.

### 24.1 §2 — the interface, reconciled

**`combat_pres.s` is deleted.** It was a second presentation controller
running beside the inherited one, and the damage was concrete:

* `cb_input` set `bt_phase` from an A edge directly, so **a confirmation in
  the MENU jumped straight to ANIM and skipped the ability submenu and target
  selection entirely**;
* `cb_present` ran a **replacement** 32-frame timer rather than using the
  inherited `bt_anim_tick`, which §5 says is not preservation;
* `bt_phase` had two writers.

The inherited controller already did all of it — including the property I had
re-implemented as a feature: **`bt_input` returns immediately for ENTER, ANIM
and EXIT, so input isolation during playback is inherited, not added.**

The scheduler is now adapted in at four points and nothing else:

| point | what |
|---|---|
| `cb_sync_actor` at the top of `bt_update` | the scheduled actor drives the inherited highlight; an ENEMY actor **releases the stage instead of becoming a party index** |
| `bt_anim_tick`'s completion branch | the publication, at the **real** completion boundary |
| `bt_input`'s LEFT/RIGHT arm | the former manual actor cycle made inert |
| `cb_entry` service 0 | `cb_recompose` ahead of `cb_initialize`, **because the initializer consumes `BT_F_NEWFORM`** |

`combat_adapt.s` is 78 lines in **switchable bank 4**. Corrected integration
ROM **`2fdb659b6ffc64dc9521e129c6b1fe5fc0a18a890f69ef850a2701be167d87a8`**.

### 24.1a Reproducing the corrected set

```
tools/isolated_build.sh HEAD /tmp/<unique-path> <patch> world
```

| patch script | build | ROM |
|---|---|---|
| `integrate_sched_e1g.py` | the corrected integration | `2fdb659b…` |
| `integrate_sched_e1g_qualify.py` | deterministic qualification seed | `f60e4396…` |
| `integrate_nc19_nesting.py` | NC19-A control | `cd4140a7…` |
| `integrate_nc19_excess.py` | NC19-B control | `14e9da2a…` |
| `integrate_sched_e1g_fast.py` | **retired** — see §24.9 | — |

Measurement, in the order the evidence was produced:

```
tools/qualify_integrated_lifecycle.py     --rom ... --map ... --dbg ...
tools/qualify_diagnostic_transitions.py   --rom ... --map ... --dbg ...
tools/qualify_phase_authority.py          --rom ... --map ... --dbg ...
tools/measure_sched_frames.py             --rom ... --map ... --dbg ...
tools/measure_water_vblank.py             --rom ... --map ... --dbg ...
tools/qualify_seed_builds.py              --a <ordinary> --b <qualification>
```

Use a unique worktree path per run and remove it when done.

### 24.2 The reconciled interface, qualified

`tools/qualify_integrated_lifecycle.py`, evidence
`integration/reconciled_lifecycle.txt`. **7 of 7.**

| # | check | result |
|--:|---|---|
| L01 | a confirmation does not bypass its selection stages | ATTACK in the MENU goes to **TARGET**, not ANIM; a second confirmation starts the animation |
| L02 | completion at the real boundary is published and consumed | ACTED set after `bt_anim_tick` returns the phase to MENU |
| L03 | **F15** — every eligible actor takes exactly one turn per round | **all eight combatants in each of four whole rounds, 0 duplicates, 0 missing** |
| L04 | cancellation before commitment consumes no turn | B from TARGET returns to MENU; **not one flag byte changed** |
| L05 | an enemy never becomes a party index | 52 frames with an enemy published; `bt_actor` left the party range **0 times** |
| L06 | the manual actor cycle is inert | LEFT/RIGHT change `bt_actor`, `act_actor` and `cb_turn` not at all |
| L08 | the **inherited** animation runs | **30 observed ANIM frames** |

**Three playback quantities, kept distinct as §5 requires:** `BT_ANIM_FRAMES`
= **32** is the timer constant; M2-D's historical comparative measurement is
**26 observed ANIM frames**; this run observes **30**. The retired
`cb_present` ran its own 32-frame timer that merely resembled the animation.

### 24.3 §3 — diagnostic transitions

`tools/qualify_diagnostic_transitions.py`, evidence
`integration/diagnostic_transitions.txt`. **4 of 4.**

| # | check | result |
|--:|---|---|
| D01 | formation replacement invalidates obsolete state | ACTED cleared and a fresh round established |
| D02 | environment-only recomposition preserves scheduling state | **zero fields changed**, bracketed from the `BT_F_REDRAW` request to the completed reload |
| D03 | the START exit completes through `BT_PHASE_EXIT` | phase → EXIT, fade, **25 frames of forced blank**, return to `BT_PHASE_OFF` with rendering on and the map unchanged |
| D04 | `bt_phase` has exactly one authority | writes by bank: **`{4: 74}`, zero from bank 5** |

> **`BT_F_EXIT` IS READ BY NOTHING.** The inherited fixed-bank loop tests
> `BT_PHASE_EXIT`. The retired `cb_input` set a flag bit with no consumer
> anywhere — so the earlier G11 fixture, which asserted that bit became set,
> **never demonstrated an exit at all**.

### 24.4 §4 — ownership, reachable phases, phase-sensitive dispatch

`tools/qualify_phase_authority.py`, evidence
`integration/phase_authority.txt`. **3 of 3.**

* **A01, F16 ownership.** **105 writes to `act_actor`, all from bank 5, none
  from bank 4**; `anm_subject` split **129 bank 5 / 23 bank 4**. The
  presentation asserts whom it finished, never who is current — **prevention,
  not detection**.
* **A02, F18.** Seven reachable `(bt_phase, stage)` pairs, **0 contradictory**,
  with ANIM genuinely exercised over 734 frames. The check now **fails if ANIM
  never occurs**, because the claim is about ANIM.
* **A03, phase-sensitive dispatch.** Bank-5 entries per frame: **ordinary
  interactive 0 in all 72, outstanding playback 0 in all 711**, scheduler
  frames exactly 1, enemy placeholders 1, with stage-transition frames in
  their own exempt class.

### 24.5 §4 — NC19: two metrics, and I wrongly substituted one

**§4 said ADD a phase-sensitive assertion; I replaced the existing one.**
Re-running the NC19 controls under the new metric alone showed **both defects
passing**:

| build | bank-5 entries by class | far calls per frame | ROM |
|---|---|---|---|
| clean | 0 / 0 / 1 / 1 | 1, 1, 2, 2 | `2fdb659b…` |
| **nesting** | 0 / 0 / 1 / 1 — *also correct* | scheduler `3x18` | `cd4140a7…` |
| **excess** | 0 / 0 / 1 / 1 — *also correct* | 3–6 everywhere | `14e9da2a…` |

The reason is structural: the nesting control far-calls `cb_schedule`
**directly** and never re-enters `cb_entry`, so a `cb_entry` counter cannot
observe it; and excessive *scene* calls add no bank-5 entries by definition.

Under the depth and count assertions the controls discriminate properly:

| build | peak depth | worst/frame | frames over the 2-call bound | verdict |
|---|--:|--:|--:|---|
| clean | 1 | 2 | 0 | **PASS** |
| nesting | **2** | 3 | 28 | **FAIL — depth** |
| excess | 1 | **6** | **238** | **FAIL — count** |

**Disposition: NC19 is established by the depth and count assertions in
`measure_sched_frames.py`. The phase-sensitive bank-5 assertion is an
ADDITION that explicitly does not subsume them.** Both must hold.

### 24.6 §5 — reconfirmations on the corrected build

**F21** → D01. **F22** → D02. **F23** → L05 and A01. **F24** → L01, L04, L06
plus the inherited input isolation. **F27** → A03 and the NC19 controls.

**F29**, `integration/frame_accounting.txt`, 600 frames:

| class | frames | worst active | margin |
|---|--:|--:|--:|
| presentation playback | 478 | 10,424 | 19,356 |
| noninteractive scheduler | 60 | **11,486** | **18,294** |
| interactive party input | 57 | 10,703 | 19,077 |
| enemy placeholder | 5 | 8,944 | 20,836 |

**Buckets sum in 600 of 600 frames. 0 missed deadlines. Queue high-water 66 of
84 at NMI entry. Peak far-call nesting depth 1.** A sampled active maximum, not
a bound, and not composable with any historical idle measurement.

**F05** re-run on the corrected pair, `integration/seed_builds.txt`: **10 of
10**, ordinary `2fdb659b…`, qualification `f60e4396…`, BANK05 **1,538 → 1,558**
— the override's 20 bytes **absent** from the ordinary ROM.

### 24.7 The linked resource ledger, measured per byte

| bank | bytes differing from the accepted ROM | note |
|---|--:|---|
| 62 | **0** | untouched |
| 63 | **454**, `$0B85–$10D0` | the +15-byte insertion **plus the downstream shift it causes** |
| 4 | 1,807 | the adapter and the publication, switchable |
| 5 | 993 | the scheduler, switchable |
| all other 60 | **0** | byte-identical |

**Fixed-bank consumption is +15 of the authorized 20** — WORLD2 2,536 → 2,551,
WORLDRO2/CODE/RODATA unchanged — so **F25's accepted arrangement holds**.
Consumption and placement are different facts: 454 relocated bytes is what
CLAUDE.md's re-measurement rule keys on.

**Water timing, re-measured on this build** rather than carried over:
production **113**, state 0 **113**, state 1 **115**, **state 9 109
(binding)**, **1,308 rendering-enabled writes, 0 outside vblank**. Unchanged
from the previous integration, which shares this bank-63 layout.

**No new permanent RAM, zero page, overlay field or CHR.** 98 RAM symbols, 0
moved in either build.

### 24.8 Six measurement tools the correction invalidated

Retiring the second controller broke every tool that measured it, each
differently, and **none of the six was an engine defect**:

| tool | fault | how it presented |
|---|---|---|
| F15 ledger | credited turns on *menu sightings* | three actors "skipped" turns they had taken |
| D02 bracket | snapshotted before the press settled | correct preservation looked like state movement |
| D03 window | polled after `BT_PHASE_EXIT` had passed | a working exit looked absent |
| frame accounting, names | referenced `cb_input`/`cb_present` | `KeyError` — loud, and the easiest |
| frame accounting, classifier | read `anm_stage`, now written by nothing | **a whole frame class silently vanished from the table** |
| readiness, three tools | `fade_level == 0` is true *during* `battle_fade_in` | a correct engine looked unresponsive |

The classifier is the dangerous shape: it did not error, failed no check, and
reported "no problems" with 600/600 buckets reconciling. **The only symptom was
a missing row.** A tool that reads state the production code no longer writes
reports confidently about nothing — the same defect class as the `BT_F_EXIT`
fixture.

And one vacuous pass caught by its own numbers: the first phase-authority run
reported **3 of 3** while 692 of 700 frames sat in one state, ANIM never
occurred and two of four phase classes were never observed. The cause was a
held button yielding one edge — this project's own recorded trap, in my
harness. A class never observed is now a **FAIL**.

### 24.9 Retired with the reason recorded

**`tools/qualify_playback_timing.py` is SUPERSEDED, not stale.** Its seven
checks tested `cb_present`'s replacement timer — the thing the correction
deletes. Equivalent coverage moved into §24.2: L08 measures the inherited
`bt_anim_tick`, and L01/L04/L05/L06 cover command selection, cancellation,
enemy indices and the inert cycle. It is retained rather than deleted, as
022-C.1's retired dispatcher controls were: **a tool that quietly vanishes is
indistinguishable from one nobody noticed was stale.**

**`tools/integrate_sched_e1g_fast.py`** is likewise retained and no longer
part of the corrected integration: the accelerated playback existed only
because `combat_pres.s` had its own timer. Shortening the inherited
`BT_ANIM_FRAMES` would change the approved animation, which is not authorised.

---

## 25. The input-ownership reconciliation

The finding was correct. `cb_sync_actor` returned normally in every
non-active stage, so the inherited `bt_input` stayed reachable during
ROUND_INIT, ROUND_ROLL, ROUND_SORT, TURN_SELECT, an enemy placeholder, the
no-eligible hold and every entry/exit/maintenance transition — and a
confirmation in any of those could move `bt_cmd`, open a submenu, or reach
`bt_command_chosen` and **start an animation with no authorized actor owning
the turn.**

### 25.1 The correction

Two changes, both inside the existing bank-4 adapter. **No second input
controller, no second animation timer, no new storage.**

1. **`cb_sync_actor` returns a verdict.** C is set only when an eligible
   scheduled PARTY actor owns an interactive presentation phase. `bt_update`
   routes to `bt_input` only then. The unauthorized branch honours the
   **diagnostic exit alone** — one comparison and one store, because the
   approved lifecycle contract requires START from any phase.
2. **A refusal CONSUMES the edge.** `lda #0 / sta pad1_new` on the refusal
   path, after the START test.

> **WHY THE CONSUMPTION IS NEEDED, EVIDENCED DIRECTLY.** An instruction trace
> shows the battle loop completing **two `cb_sync_actor` / `bt_input` pairs
> inside one video frame**. `pad1_new` is recomputed once per NMI, so it stays
> live across both: if iteration one refuses an unowned stage and a
> publication lands before iteration two, the edge carries into an authorized
> iteration. **The earlier conclusion that `pad1_new`'s existence made a
> discard mechanism unnecessary was true per FRAME and false per ITERATION.**
> It adds no storage — `input_poll` rewrites `pad1_new` next NMI, so the clear
> reaches only consumers later in the same frame.

**And §3's visible publication.** The adapter previously wrote `bt_actor`
without requesting a redraw, so the highlight stayed on the previous member
until something else dirtied the names. It now compares before writing and
calls the inherited `bt_names_dirty` **only on an actual change** — 48 of the
84-byte budget, names only, since the menu column's content does not depend on
the actor (020-E §2). An enemy actor still never becomes a party index: it
leaves `bt_actor` untouched and releases the stage.

### 25.2 The boundary, qualified — and its control

`tools/qualify_input_ownership.py`, evidence `integration/input_ownership.txt`
and `integration/input_ownership_control.txt`.

| check | gated `1956e800…` | bypass `8849897585…` |
|---|---|---|
| G01 confirmation during ROUND_INIT | PASS | **FAIL** |
| G02 during ROUND_ROLL | PASS | **FAIL** |
| G03 during ROUND_SORT | PASS | **FAIL** |
| G04 during TURN_SELECT | PASS | **FAIL** |
| G05 during an enemy placeholder | PASS | **FAIL** |
| G06 consecutive confirmations across a boundary | PASS | PASS |
| G07 START during noninteractive work | PASS | PASS |
| G08 a legitimate edge in an authorized phase still acts | PASS | PASS |
| | **8 of 8** | **3 of 8** |

The bypass build's failures name the defect in the invariant's own terms —
*"gate saw `$10`/act `$FF`, phase MENU; bt_input REACHED while unowned"*.
G06–G08 pass on both, correctly: the bypass still honours START and still
acts on legitimate edges, so the control is targeted rather than destructive.
**G08 is the inverse assertion** — without it a build that ignored all input
would score 7 of 8.

**The oracle took three attempts and both earlier ones are preserved** in
`integration/input_gate_oracle_history.md`, per the direction's instruction.
The first was vacuous and passed identically with and without the gate; the
second was mis-sampled and reported a defect that did not exist, which this
report asserted as real before diagnosing it. §25.5 summarises.

### 25.3 §4 — scene calls per LOGICAL loop iteration

`tools/qualify_scene_calls.py`. Iterations delimited by `wait_frame`, the
loop's own top.

| iteration class | clean `1956e800…` | doubled `f6799880…` |
|---|---|---|
| ordinary interactive | **1x44** | **2x44** |
| outstanding playback | 1x322 | 2x297 |
| enemy placeholder | 1x11 | 2x20 |
| scheduler iteration | 1x22 | 2x38 |
| peak nesting depth | 1 | **1 — unchanged** |
| | **PASS** | **FAIL** |

**This is the assertion neither existing metric can express.** A second
bank-4 scene call inside one iteration leaves nesting depth at 1 and adds no
bank-5 entry, so the depth assertion and the phase-sensitive bank-5 assertion
are both satisfied by construction. Only a per-iteration count sees it — and a
per-*frame* count cannot, because the loop crosses frames at a different rate.

**All three execution assertions are retained and none subsumes another:**
depth and per-frame count (NC19), bank-5 entries by phase class, and scene
calls per iteration.

### 25.4 Resource and timing, reconfirmed

| | |
|---|---|
| **fixed-bank delta** | **+15 of 20 — five spare, unchanged** |
| WORLD2 | 2,536 → 2,551 |
| WORLDRO2 / CODE / RODATA / WORLD / WORLDRO | **unchanged** |
| BANK04 (switchable) | 2,663 → 2,767, the gate and the names redraw |
| BANK05 (switchable) | 530 → 1,538 |
| permanent RAM / zero page / overlay / CHR | **none** — 98 RAM symbols, 0 moved |

**F25's accepted arrangement is preserved.** F05 re-run on the gated pair —
ordinary `1956e800…`, qualification `3db8e751…` — **10 of 10**, BANK05
1,538 → 1,558 with the override's 20 bytes absent from the ordinary ROM.

### 25.5 The oracle record for this correction

Three oracles for one invariant, and the engine's gate was correct throughout:

| oracle | verdict it produced | fault |
|---|---|---|
| 1 | 8/8 gated **and** 8/8 bypass | ignored `phase`; tested `started` as ANIM, but ATTACK opens TARGET |
| 2 | bypass 3/8 (right), gated 7/8 | read the stage **between frames**, not at the gate instruction — reported a defect that did not exist |
| 3 | gated 8/8, bypass 3/8 | judges at the `cb_sync_actor` call site; a case never exercised FAILS rather than passes |

**Only the first was caught by a negative control**, and only because the
direction required one. The second was caught by tracing a failure instead of
believing it — after this report had already asserted it as a real gap, which
is recorded rather than quietly amended.
