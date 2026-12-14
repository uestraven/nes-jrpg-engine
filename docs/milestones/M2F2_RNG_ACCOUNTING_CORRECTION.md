# M2-F.2 — `rng_calls` accounting correction

> **STATUS: correction implemented and qualified. QF05, QF16 and I09
> resolved.** Assignment 022-E.3-R2, Disposition A — Headquarters selected
> maintaining the runtime counter and **rejected retiring it**. Nothing is
> merged, tagged or published; Executive validation has not begun; no previous
> candidate or accepted release package is overwritten.

| | |
|---|---|
| **corrected production-source revision** | **`57c52aa`** — the commit that changes `src/world/combat_sched.s` |
| **corrected production ROM** | **`943ca55273c2785f78c5ef0058c898ccd85bb354d7a8e07bd52256d538a4cd3b`** |
| corrected PRG / CHR | `0f1aec6f…` / `c14cf5ea…` — **CHR byte-identical**, as it has been since M2-F.1 |
| previous candidate, preserved | `4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85` |
| previous production-source revision | `e5b4bd3319f861949e68dd417e23677306bbab26` |
| previous qualification revision | `a42b0d16a444bc30b891c9ec4391437dc9c9c92b` |
| protected `main` | `e1b17584…`, unmoved |
| protected M2-F.1 ROM | `d0f4dab7…`, untouched |
| **incremental consumption** | **6 bytes of bank 5, 12 cycles per completed sample pair. Nothing else moved.** |

**The separate Headquarters directive referenced in §1 was not supplied to this
session**, so this report follows 022-E.3-R2's own enumeration; the twenty
deliverables are mapped onto §10's list. If the directive enumerates them
differently, the data to re-render is in
`evidence/m2f2-rng-accounting-correction/`.

---

## 1. Work package A — the authoritative counter contract

Established from the approved architecture proposal and the shipped
initializer, not invented. **No material ambiguity arose, so nothing was
escalated.**

| aspect | contract | source |
|---|---|---|
| **ownership** | bank 5, inside the existing RNG execution architecture. No other module writes it | `M2F2_ARCHITECTURE_PROPOSAL.md` §4.4; `combat_sched.s` |
| **initialization** | `init_scalars` clears it to 0 | `src/world/combat.s`, the `entry` path |
| **battle-entry reset** | battle entry runs `init_scalars`, so the counter restarts at 0 | `cb_initialize`'s `entry:` branch |
| **formation-replacement lifetime** | a replacement runs `init_enemies` **only** — the party and the scalars are untouched — so the counter is **preserved and continues to advance**. It is not reset | `cb_initialize`'s `BT_F_NEWFORM` branch |
| **environment maintenance** | the environment path `rts`es immediately and writes nothing, so the counter is preserved exactly | `cb_initialize`'s `env_only:` branch |
| **completed logical sample** | per combatant **eligible at round initialization**, in ascending slot order: one initiative range sample, then one full-byte tie sample. Absent and KO combatants consume none | §4.4 |
| **retry and resumption** | a rejection advances the raw state and is **not** a completed sample; an exhausted budget suspends the slice; the resumption counts **once**, when the sample completes | §4.3, §4.4 |
| **wrapping** | modulo 256 — a full eight-combatant round advances it by 16 and it wraps every sixteen rounds | §4.4 |

---

## 2. Work package B — the minimal correction

**Two instructions.**

```asm
        jsr range_reject        ; C set on acceptance, A = roll
        bcc no
        inc rng_calls           ; COMPLETED SAMPLE 1: the range sample
        ldx roll_slot
        jsr init_one
        jsr xorshift32_c
        ldx roll_slot
        sta cb_tie, x
        inc rng_calls           ; COMPLETED SAMPLE 2: the tie sample
        sec
        rts
```

**The placement is the contract.** The first `inc` is **past `bcc no`**, so a
rejected draw, an exhausted retry budget and a suspended slice increment
nothing; `range_reject` advances the raw generator once per retry and can
return with C clear after four of them. The second is after the tie byte is
stored, so the counter never leads the state it describes.

**No parallel counter, no additional state, no new RNG consumer, no scheduler
redesign.** `rng_calls` already existed in the M2-F.1 overlay ledger at
`$0576`; this gives it a producer.

**Register, flag and scratch contracts are preserved at both sites.**
`inc abs` touches **N and Z only** — it leaves A, X, Y and **C** alone, and C
is the acceptance flag `roll_one` is in the middle of acting on. At the first
site the following `ldx` sets N and Z itself; at the second the following
`sec` sets the return flag explicitly. No scratch byte is touched.

**Independently verified not to change RNG values or branch behaviour:**
`qualify_production_rng.py` **5 of 5** and `qualify_production_scheduler.py`
**12 of 12** pass unchanged on the corrected module — including R2's 12,032
exhaustive range-mapper pairs and S1's 65,536 exhaustive initiative pairs.

Diff: `evidence/m2f2-rng-accounting-correction/B_diff.txt` —
**+28 lines in one file, of which 2 are instructions.**

---

## 3. Work package C — controlled-seed behavioural equivalence

`tools/qualify_rng_accounting.py` assembles **both** modules against the same
stub — the corrected one from the working tree and the previous one from
`e5b4bd3` — and drives them from identical seeds and identical initial combat
state.

| | |
|---|---|
| scenarios compared | **12** — four seeds (`$2C9EA17B`, `$00000001`, `$DEADBEEF`, `$13572468`) × three agilities (1, 100, 255) |
| steps compared per scenario | 8 |
| **differences** | **none**, in raw RNG state transitions, accepted range samples, rejected raw draws, tie-byte samples, initiative values, tie keys, eligible populations, published order, actor progression, turn completion or round progression |
| intended difference | `rng_calls`, excluded from the comparison snapshot and asserted separately |

**Timing and relocated code are accounted for explicitly**: the correction adds
6 bytes inside `roll_one` in bank 5, so every later bank-5 address moves by 6.
Bank 4, bank 62, bank 63 and the resource banks are **byte-for-byte unmoved**,
which is why no fixed-bank figure changes and why the water-vblank measurement
(§6) is the place to look for a timing consequence rather than the ledger.

**Naturally timing-derived seeds are not required to match between builds** —
§5 says so, and they cannot: the production seed mixes `frame_count`, so an
identical sequence is only reproducible under a controlled seed, which is what
this comparison uses.

---

## 4. Work package D — the RC01–RC14 matrix

Method key: **module** = production routines under the host CPU model with a
stubbed generator where a chosen byte is required; **ROM** = the verification
emulator on the linked candidate; **independent** = containerised Mesen,
authentic; **host** = the built artifact and its link.

| ID | requirement | method | expected | actual | verdict |
|---|---|---|---|---|---|
| RC01 | an eight-combatant round advances the counter by 16 | module | 2 × 8 = 16, derived from 8 `init_one` entries | `rng_calls` = **16**, `init_one` entries **8** | **PASS** |
| RC02 | smaller and sparse populations advance by twice the participating population | module | 4 / 6 / 4 / 10 for populations `[0,4]`, `[0,1,5]`, `[3,7]`, `[0,1,2,3,4]` | all four exact | **PASS** |
| RC03 | rejected raw draws do not increment | module | the advance is 2 × accepted, not 2 × raw | raw draws **>** accepted; advance = 2 × accepted | **PASS** |
| RC04 | retry-budget exhaustion does not falsely complete a sample | module | counter unchanged, no initiative, no cursor advance | unchanged; `cb_init[0]` = 0; cursor 0 → 0 | **PASS** |
| RC05 | resumed sampling increments exactly once on completion | module | one pair per completed sample | advance = 2 × accepted, `cb_init[0]` = 83 | **PASS** |
| RC06 | correct modulo-256 wrapping | module | (250 + 16) mod 256 = 10 | **10** | **PASS** |
| RC07 | an empty-population hold consumes no samples | module | 0 raw draws, 0 samples, state unchanged | 200 invocations: raw **0**, samples **0**, `rng_state` unchanged | **PASS** |
| RC08 | presentation, navigation and cancellation consume no independent samples | independent + ROM | the counter does not move across cursor movement, a confirmation and a cancellation | `nav-rng-unchanged` passes; bank 4 makes **0** generator entries | **PASS** |
| RC09 | environment maintenance preserves the counter | independent | exactly the value before the change | `env-rng-preserved` passes — strict equality, not "even" and not "inside the autonomous set" | **PASS** |
| RC10 | entry and formation replacement preserve approved lifetime semantics | independent + ROM | entry 2 × eligible; a replacement adds 2 × the new eligible count and does **not** reset | `entry-rng-accounting` and four `form*-rng-accounting` checks pass | **PASS** |
| RC11 | controlled-seed RNG, initiative, tie and ordering equivalence | module | identical in everything but the counter | 12 scenarios, **0** differences | **PASS** |
| RC12 | counter-maintenance removal discriminates the original defect | independent + module | the accounting assertions fail; the unaffected RNG and scheduler assertions execute and pass | the item fails naming **`-rng-accounting`** (entry and all four formations); `qualify_production_rng.py` **5/5** and `qualify_production_scheduler.py` **12/12** pass **inside the same mutated worktree** | **PASS** |
| RC13 | resource and affected execution invariants remain satisfied | host + ROM | every protected figure unmoved; +6 bytes of bank 5 only | see §6 | **PASS** |
| RC14 | the corrected independent-emulator harness verifies runtime accounting | independent | the three items pass and the accounting is asserted from `cb_flags` | 3 of 3, **1,181 checks, 0 failed** | **PASS** |

**Completed logical samples and raw generator activity are observed
independently of each other and of the counter**: `init_one` entries are the
accepted range samples, `xorshift32_c` entries are every raw draw including
rejections, and both are counted by instruction address. RC03 is the boundary
case that distinguishes them — the generator serves `$F5, $F5, $07` against
bound 49's threshold of 245, so two draws reject and one is accepted.

**RC02's first fixture was wrong and the engine was not.** Populations
`[0,1,2]` and `[3]` are party-only; `both_sides_live` holds the round, nothing
is sampled and the counter correctly stays 0 — which is RC07's behaviour, not a
counting defect. A fixture that cannot build a round cannot qualify how a
round counts. The corrected populations keep both sides live.

**RC12's patch is size-neutral**: each `inc rng_calls` becomes three `nop`s, so
every other instruction keeps its address and the only difference in the
mutated ROM is the counter maintenance itself.

---

## 5. Work package E — the independent-emulator correction

**Two dormant-counter assertions existed, and both are corrected.** The second
was found by running: the first run of the corrected harness failed
`after-anim-rng-unused` with `rng_calls = 66`.

| original assertion | corrected requirement | replacement | preserved obligation |
|---|---|---|---|
| `<tag>-rng-calls-unmaintained`: `rng_calls == 0` wherever the scalars are judged | a settled round leaves a whole number of completed **pairs** | `<tag>-rng-calls-paired`: `rng_calls % 2 == 0` | that the counter cannot be advanced by a half-sample — `roll_one` cannot store a tie without having accepted a range sample |
| `after-anim-rng-unused`: `rng_calls == 0` after a dispatch | **the dispatch itself draws nothing** | `after-anim-rng-accounting`: the advance across the playback is 0 if `cb_round` did not move, and otherwise exactly `rounds × 2 × eligible` | precisely the obligation the original protected, now stated in terms that survive a live counter |

**Added, not replaced** — nine checks, reconciled exactly:

| checks | what they assert |
|---:|---|
| 2 | `entry-rng-accounting` and `entry-rng-population` — the first round after a battle entry is 2 × eligible, and the population is non-zero so the expectation is not vacuous |
| 1 | `env-rng-preserved` — strict equality across an environment change |
| 4 | `form<N>-rng-accounting` — previous + 2 × new eligible, modulo 256, per replacement: distinguishes "preserved and advanced" from both "reset" and "untouched" |
| 2 | `nav-rng-unchanged` and `nav-turn-retained` — cursor movement, a confirmation and a cancellation consume no sample and do not pass the turn |

**1,172 → 1,181 checks, +9**, which is exactly the table above; the two
corrected assertions are 1:1 replacements and change no count. **Every
unrelated assertion established during 022-E.3-R is retained**, authentic
controller-driven execution is unchanged, every framebuffer proof is intact,
and the per-item ROM identity is recorded per item.

| item | checks | failures | mode | ROM |
|---|---:|---:|---|---|
| `world-overlay` | 58 | 0 | authentic | `943ca552…` |
| `world-battle` | 189 | 0 | authentic | `943ca552…` |
| `world-combat` | **934** | 0 | authentic | `943ca552…` |

**No instrumented observation is presented here as controller-driven
execution.** The module-level evidence in §4 is labelled as what it is:
production routines under a host CPU model with a stubbed generator, which is
how a rejection can be forced at all.

---

## 6. Work package G — resources and timing, re-derived from the corrected build

### 6.1 Resources

| resource | protected position | measured | |
|---|---:|---:|---|
| Bank 63 world code | 4,305 B | **4,305 B** | unmoved |
| Cumulative fixed-bank consumption | 78 B | **78 B** | unmoved |
| Protected unused fixed-bank bytes | 5 B | **5 B** | unspent |
| Bank 4 | 2,773 B | **2,773 B** | unmoved |
| Zero page | 166 B | **166 B** | unmoved |
| BSS | 694 B | **694 B** | unmoved |
| Committed internal RAM | 1,628 B | **1,628 B** | unmoved |
| Physically unallocated RAM | 420 B | **420 B** | unmoved |
| Permanent reservation draw | 105/124 B | **105/124 B** | unmoved |
| Protected unreserved RAM surplus | 13 B | **13 B** | untouched |
| Combat overlay | 235/288 B | **235/288 B** | unmoved |
| Protected overlay surplus | 53 B | **53 B** | unmoved |
| CHR | existing allocation | `c14cf5ea…` | **byte-identical** |
| **Bank 5** | **the only authorized consumption** | **1,562 B** | **+6** |

`resource_report.py`'s verdict is **HELD**. **No new RAM, zero page, overlay
field or CHR byte of any kind.**

**The incremental cost, attributed narrowly:**

| | |
|---|---|
| code | **6 bytes** — two `inc rng_calls`, 3 bytes each, absolute addressing |
| execution, derived | 6 cycles each: **12 per completed combatant sample pair**, 96 per full eight-combatant round, at most 24 per roll invocation (its budget is two combatants) |
| execution, **measured** | the costliest bank-5 invocation moved **2,951 → 2,975 = +24**, which is exactly two pairs; the mean moved 1,029 → 1,036 |

Two records the authorized bytes invalidated were corrected rather than
relaxed: `config/engine-demo.json`'s bank-5 role string now states 1,562 **and
keeps 1,556 as the prior figure**, and the production-control anchor test
scans the third driver. `prg_bank_roles` reaches no generated source — verified
by rebuilding: the ROM is byte-identical after the edit.

### 6.2 Execution invariants, requalified

Measured over **900 battle frames**, every cycle charged to one bucket by the
stack pointer at entry; buckets sum to the frame in **900 of 900**.

| invariant | measured | previous candidate |
|---|---|---|
| mapper and bank ownership | R6 transitions paired: `4→0` 899 / `0→4` 898, `0→5` 95 / `5→0` 95 | identical |
| far-call nesting | **peak depth 1** | 1 |
| far calls per frame | worst **2**, frames above the bound **0** | identical |
| scene calls per logical iteration | **1**, every class | identical |
| phase-sensitive dispatch | bank 5 entered only below `CB_STAGE_ACTIVE` | identical |
| NMI isolation | **0** mapper writes, no window read | identical |
| stack high-water | **23 of 256** | 23 |
| queue occupancy at NMI entry | **66 of 84** | 66 |
| complete VRAM queue drainage | **0** partial drains across 1,308 sampled vblanks | 0 |
| complete-frame deadlines | **`missed_count` delta 0** | 0 |
| worst ACTIVE cycles | **11,566**, margin 18,214 against 29,780 | 11,551 (**+15**) |

### 6.3 Water vertical-blank timing

| workload | rendering-enabled R0 writes | outside vblank | minimum remaining | partial drains |
|---|---:|---:|---:|---:|
| production route | 734 | **0** | 113 | 0 |
| synthetic state 0 | 184 | **0** | 113 | 0 |
| synthetic state 1 | 191 | **0** | 115 | 0 |
| **synthetic state 9** | 199 | **0** | **109** | 0 |
| total | **1,308** | **0** | **109** | **0** |

**Identical to the previous candidate, and the reason is structural**: the
correction adds bytes inside bank 5, and bank 62 and bank 63 — where the NMI
handler and `water_tick` live — are byte-for-byte unmoved, so nothing that
decides this margin relocated. **109 is above the 100-cycle escalation
threshold, so no binding timing escalation arises**, and it remains a
**sampled minimum, not a transferable allowance**: the previous candidate's
margins are not treated as carried forward, they are re-measured here.

---

## 7. Work package F — regression and negative-control impact

### 7.1 Identity reconciliation

| | |
|---|---|
| protected baseline | **1,430** |
| discovered | **1,432** |
| added | **2** — `EmulatedCombatRngAccounting.test_a_battle_entry_samples_every_eligible_combatant_twice` and `…test_a_completed_round_leaves_a_whole_number_of_sample_pairs` |
| removed | **0** — every one of the protected 1,430 identities is present |
| duplicated | **0** |

§8 permits additional targeted accounting tests with explicit identity
reconciliation; these are them, and the authorized B1 replacement from
022-E.3-R is preserved. Their expectation is derived from `cb_flags`, never
from the counter.

### 7.2 Impact assessment

**What the correction can affect, mechanically:** two instructions inside
`roll_one`, which move every later bank-5 address by 6 and advance one byte of
the combat overlay. Nothing in a fixed bank moved; no RAM declaration moved;
no CHR byte moved.

| area | impact | disposition |
|---|---|---|
| NC01–NC29 | the module-level objectives are reconciled through `qualify_production_rng.py` and `qualify_production_scheduler.py` | **re-executed on the corrected module: 5/5 and 12/12** — newly executed evidence |
| eleven supplemental production controls | their patches target routines the correction does not touch, and none asserts `rng_calls` | three **re-executed** (RC12's new control plus the two below); the remainder **retained with the rationale** that the correction adds no branch and changes no value they assert. **Their evidence is against `4e186eeb…` and is historical, not newly executed** |
| RNG and initiative qualification | directly in scope | **re-executed**: R1–R5 5/5 (12,032 exhaustive mapper pairs), S1 65,536 exhaustive initiative pairs |
| scheduler progression | directly in scope | **re-executed**: S2–S12 12/12 |
| completion freshness | S11/S12 | **re-executed** |
| input ownership | unaffected by a counter | retained; the Mesen battle item's readiness checks re-executed against the corrected ROM |
| diagnostic authority | unaffected | retained with rationale; the MENU-only scope is re-exercised by the corrected combat item |
| environment preservation | **directly in scope** — the counter is now part of what must be preserved | **re-executed and STRENGTHENED**: `env-rng-preserved` asserts strict equality |
| formation replacement | **directly in scope** — lifetime semantics | **re-executed**: four `form*-rng-accounting` checks |
| presentation integration | **directly in scope** — RC08 | **re-executed**: `qualify_presentation_isolation.py` 2/2, bank-4 ledger `{anm_subject: 9, cb_turn: 18}`, **0** `rng_state` writes from bank 4 |

---

## 8. Explicit dispositions: QF05, QF16 and I09

### I09 — "Logical RNG accounting and wrap"

**It was reported PASS on evidence that did not establish it, and that is the
defect.** The implementation matrix cited **R5** and **S8**. R5 is the *frame
counter's* wrap into the seed — `$00FE`, `$00FF`, `$0100`, `$FFFF` producing
the expected seed pairs — and S8 is the empty-population hold consuming no
RNG. Neither says anything about **completed logical samples**, and the
counter the contract names was **dormant**: `cb_initialize` cleared it and
nothing in `combat_sched.s` wrote it. A matrix row can be true of its evidence
and false of its requirement; this one was.

| | |
|---|---|
| **previous verdict** | PASS, on R5 and S8 |
| **what was actually missing** | the runtime producer for `rng_calls` — the accounting contract of `M2F2_ARCHITECTURE_PROPOSAL.md` §4.4 had no implementation |
| **now** | **PASS**, on RC01 (16 per eight-combatant round), RC02 (sparse populations), RC03 (rejections free), RC04/RC05 (suspension and resumption), RC06 (modulo-256 wrap), RC07 (the empty hold), RC09/RC10 (lifetime), RC14 (independent emulator) |
| evidence | `evidence/m2f2-rng-accounting-correction/D_rc01_rc11.txt`, `E_mesen_run2.txt` |

### QF05 — RNG and unbiased sampler correctness

The sampler's correctness was and is established exhaustively — R2's 12,032
(bound, byte) pairs on the real routine and S1's 65,536 initiative pairs, both
**re-executed on the corrected module**. What QF05 lacked was the
**consumption protocol** the architecture made part of the RNG design: a
counter whose value is an oracle for how many logical samples a scenario
consumed. **PASS**, now with that protocol implemented and qualified, and with
the controlled-seed comparison establishing that the correction changed no RNG
value, no acceptance decision and no branch.

### QF16 — remaining implementation acceptance conditions

**PASS.** I01–I42 are reconciled with I09's row corrected and its original
verdict and evidence preserved beside it. P01–P11 are retained; none is
affected by a counter that nothing read, and the two touching the RNG — the
seed procedure and the rejection budget — are re-executed above. **The
previous candidate `4e186eeb…` remains the artifact every piece of retained
historical evidence describes, and it is preserved, not overwritten.**

---

## 9. Evidence-impact ledger

| evidence | status against the corrected candidate |
|---|---|
| `qualify_production_rng.py` R1–R5 | **re-executed**, 5/5 |
| `qualify_production_scheduler.py` S1–S12 | **re-executed**, 12/12 |
| `qualify_rng_accounting.py` RC01–RC07, RC11 | **new**, 8/8 |
| `qualify_presentation_isolation.py` | **re-executed**, 2/2 |
| the three Mesen items | **re-executed**, 3/3, 1,181 checks |
| RC12 counter-removal control | **new**, discriminating, both halves |
| complete regression gate | **re-executed**, see §7 |
| complete-frame accounting | **re-executed**, 900 frames |
| water-vblank sweep | **re-executed**, 1,308 writes |
| resource ledger | **re-derived** from the corrected link |
| 022-E.3 work packages A–D evidence | **retained historical evidence against `4e186eeb…`**, applicable because the correction adds two instructions in bank 5 and moves nothing those checks read. It is **not** newly executed and is not presented as such |
| 022-E.3-R reconciliation evidence | **superseded for the combat item only** (its 1,172-check run is against `4e186eeb…`); the battle and overlay items are re-executed here |
| the eight remaining production controls | **retained historical evidence**, with the rationale in §7.2 |

---

## 10. Remaining defects, limitations and assumptions

1. **`rng_calls` is one byte and wraps every sixteen full rounds.** That is the
   approved contract, not a defect — but a qualification that wants an
   absolute consumption total across a long battle must track the wraps
   itself.
2. **The sampled cycle figures are not proven bounds.** The costliest bank-5
   invocation measured 2,975 against a calculated worst of 4,062; the
   difference is retries that did not occur.
3. **The water margin is 109 cycles, re-measured, and is a sampled minimum.**
   Re-measure after any change that moves bank 62 or 63 code.
4. **The readiness predicate still exists in two harness copies**, and
   `harness.lua` remains outside the authorized file list.
5. **`index_bounds` still cannot discriminate authentically** — its defect
   needs an injected order entry; discrimination is retained at S12.
6. **The publication gate remains procedural**, and no revision is authorized
   for publication.
7. **No combat mechanic exists.** No damage, healing, status processing, enemy
   behaviour, victory, defeat, reward or drop. The counter corrected here
   records how many random samples the *schedule* consumed, and nothing
   consumes a random value for any other purpose.

---

## 11. The regression gate and the reproduction

| | |
|---|---|
| **gate** | **1,432 discovered / 1,432 started / 1,432 terminal outcomes / 1,432 PASSING** |
| failures, errors, skips, expected failures, unexpected successes | **0 each** |
| missing, duplicated, unexpected identities, nonterminal outcomes | **0 each** |
| artifacts after the run | all six **unchanged** |
| **clean isolated reproduction** | a build of the corrected revision in its own detached worktree reproduces **ROM, PRG and CHR byte-identically** |

**The first gate run of this correction FAILED two host records, and both are
preserved rather than smoothed over.** `HostM2f1ResourceMetadata` pinned bank 5
at 1,556 and `HostPythonDriverControlAnchors` required every `break_prod_*`
script to be driven by one of two drivers. Neither was a production defect:
the first is a record the authorized +6 bytes invalidated, and the second is
the new RC12 control living in a third driver. Both were corrected — the
record states 1,562 **and keeps 1,556**, and the anchor scans the third
driver, which also anchors it — rather than relaxed. Raw output: `F_gate_first_run_summary.txt`, which carries the failing
VERDICT and both test identities. **The first run's full log was
overwritten by the re-run and that is stated rather than implied** --
`F_gate.log` is the passing run.
