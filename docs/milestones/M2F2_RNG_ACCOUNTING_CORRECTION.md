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
