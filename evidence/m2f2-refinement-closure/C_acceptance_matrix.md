# M2-F.2 — consolidated acceptance record

**Artifact: `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b`** (production-source revision `57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`). Every disposition below is stated against THAT artifact, and every row says which kind of evidence it rests on.

Evidence classes: **N** newly executed against the corrected artifact · **H** retained historical evidence against its predecessor `4e186eeb…` · **M** independent managerial inspection · **HQ** Headquarters acceptance decision · **EV** Executive validation.

## P01–P11 — implementation acceptance conditions

| ID | requirement | disposition | artifact | evidence | class |
|---|---|---|---|---|---|
| P01 | exit and maintenance precedence | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P02 | accepted and rejected input-edge lifetime (the gate) | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P03 | actual decision-boundary fixture validity | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P04 | empty-population hold and diagnostic exit | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P05 | coherent frame-counter sampling | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — re-executed on the corrected artifact | N |
| P06 | exclusive actor and presentation authority | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P07 | completion-event freshness | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P08 | actual visible presentation and inherited behaviour | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |
| P09 | independent execution invariants | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — re-executed on the corrected artifact | N |
| P10 | production resource and timing measurements | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — re-executed on the corrected artifact | N |
| P11 | historical and production evidence reconciliation | **SATISFIED** | `943ca552…` | `M2F2_PRODUCTION_IMPLEMENTATION.md` §18 — evidence against `4e186eeb…`; unaffected by two bank-5 instructions | H |

**Derived: 11 of 11 conditions found, 11 SATISFIED.**

## I01–I42 — implementation qualification

| | |
|---|---|
| rows found | **42 of 42** |
| missing | **0**  |
| PASS | **42** |
| FAIL | **0** |
| BLOCKED | **0** |
| REPRODUCED | **0** |
| artifact | 943ca552… (pre-correction M2-F.2) |
| source | `M2F2_PRODUCTION_IMPLEMENTATION.md` |
| evidence class | **H** — I09 corrected by 022-E.3-R2 and re-established on the corrected artifact (class N for that row) |

### I01–I42 — implementation qualification — criterion level

| ID | requirement, as recorded | disposition | class |
|---|---|---|---|
| I01 | Accepted starting revision verified | **PASS** | H |
| I02 | Accepted production artifact preserved | **PASS** | H |
| I03 | 022-D and feasibility acceptance recorded | **PASS** | H |
| I04 | Actual production RNG matches reference | **PASS** | H |
| I05 | Coherent seed sampling established | **PASS** | H |
| I06 | Nonzero fallback and qualification override established | **PASS** | H |
| I07 | Actual mapper exhaustive qualification | **PASS** | H |
| I08 | Rejection exhaustion and resumption | **PASS** | H |
| I09 | Logical RNG accounting and wrap | **PASS** | H |
| I10 | Candidate A signed arithmetic and saturation | **PASS** | H |
| I11 | Eligibility and sparse population handling | **PASS** | H |
| I12 | Compact order and strict comparator | **PASS** | H |
| I13 | Invalid-index and partial-order protection | **PASS** | H |
| I14 | Maximum two-combatant invocation bound | **PASS** | H |
| I15 | Correct round and cursor progression | **PASS** | H |
| I16 | At most one permitted turn per round | **PASS** | H |
| I17 | Exclusive scheduler actor authority | **PASS** | H |
| I18 | Deterministic no-effect enemy turns | **PASS** | H |
| I19 | Empty-population hold | **PASS** | H |
| I20 | Completion freshness and lifecycle invalidation | **PASS** | H |
| I21 | Inherited command and targeting integration | **PASS** | H |
| I22 | Accepted and rejected input-edge lifetime | **PASS** | H |
| I23 | Actual decision-boundary fixture coverage | **PASS** | H |
| I24 | Manual actor-cycle retirement | **PASS** | H |
| I25 | Visible highlight and ready displacement | **PASS** | H |
| I26 | Inherited animation behavior | **PASS** | H |
| I27 | Formation replacement | **PASS** | H |
| I28 | Environment-only preservation | **PASS** | H |
| I29 | Exit precedence and exploration restoration | **PASS** | H |
| I30 | Field ownership and scratch lifetime | **PASS** | H |
| I31 | Fixed-bank authorization compliance | **PASS** | H |
| I32 | RAM, CHR and protected reservations preserved | **PASS** | H |
| I33 | Mapper and NMI invariants | **PASS** | H |
| I34 | Independent far-call and phase assertions | **PASS** | H |
| I35 | Complete-frame and invocation measurements | **PASS** | H |
| I36 | Water-vblank qualification | **PASS** | H |
| I37 | Negative-control applicability reconciled | **PASS** | H |
| I38 | Inherited regression inventory preserved | **PASS** | H |
| I39 | Implementation regression gate passed | **PASS** | H |
| I40 | P01–P11 fully dispositioned | **PASS** | H |
| I41 | Evidence identities and documentation reconciled | **PASS** | H |
| I42 | No unauthorized mechanics or repository actions | **PASS** | H |

*42 of 42 rows; source `M2F2_PRODUCTION_IMPLEMENTATION.md`; I09 corrected by 022-E.3-R2 and re-established on the corrected artifact (class N for that row).*

## QF01–QF18 — formal production qualification

| | |
|---|---|
| rows found | **18 of 18** |
| missing | **0**  |
| PASS | **18** |
| FAIL | **0** |
| BLOCKED | **0** |
| REPRODUCED | **0** |
| artifact | 943ca552… (pre-correction M2-F.2) |
| source | `M2F2_PRODUCTION_QUALIFICATION.md` |
| evidence class | **H** — QF03 resolved by 022-E.3-R, QF05/QF16 by 022-E.3-R2; those three are class N |

### QF01–QF18 — formal production qualification — criterion level

| ID | requirement, as recorded | disposition | class |
|---|---|---|---|
| QF01 | The production source revision is identified and nothing in `src/`, `config/` or the `Makefile` has moved since | **PASS** | H |
| QF02 | A clean build of that revision reproduces the designated candidate | **PASS** | H |
| QF03 | No inherited coverage removed, weakened or semantically replaced without approval, and inherited coverage still executes | **PASS** | H |
| QF04 | The complete production regression gate, all eleven zero-conditions, subtest-aware recorder | **PASS** | H |
| QF05 | The generator is the specified xorshift32 and the range mapper is unbiased, measured on the shipped routine | **PASS** | H |
| QF06 | Initiative is correct for every input and eligibility keeps its meanings | **PASS** | H |
| QF07 | Each eligible combatant takes exactly one turn per round, and the round advances | **PASS** | H |
| QF08 | A completion claim consumes a turn only for the actor that owns it, and no invalid index publishes an actor | **PASS** | H |
| QF09 | Input ownership and diagnostic precedence | **PASS** | H |
| QF10 | An empty opposing population holds safely and is not an outcome | **PASS** | H |
| QF11 | The scheduler's actor reaches the screen through the existing presentation path and writes nothing it should not | **PASS** | H |
| QF12 | Every negative-control objective is reconciled and correctly attributed | **PASS** | H |
| QF13 | Actual linked resource occupancy matches the ratified position, with no additional consumption | **PASS** | H |
| QF14 | Execution, mapper, NMI, queue and stack invariants hold | **PASS** | H |
| QF15 | Complete-frame deadlines and water vertical-blank timing | **PASS** | H |
| QF16 | The implementation's own acceptance conditions remain satisfied | **PASS** | H |
| QF17 | The evidence is complete, raw and attributable | **PASS** | H |
| QF18 | A proposed Executive candidate exists with exact identities and a checklist of the twelve observable behaviours | **PASS** | H |

*18 of 18 rows; source `M2F2_PRODUCTION_QUALIFICATION.md`; QF03 resolved by 022-E.3-R, QF05/QF16 by 022-E.3-R2; those three are class N.*

## RC01–RC14 — accounting correction qualification

| | |
|---|---|
| rows found | **14 of 14** |
| missing | **0**  |
| PASS | **14** |
| FAIL | **0** |
| BLOCKED | **0** |
| REPRODUCED | **0** |
| artifact | 943ca552… (accounting correction) |
| source | `M2F2_RNG_ACCOUNTING_CORRECTION.md` |
| evidence class | **H** — executed against `943ca552…`; retained, and NOT relabelled as R4 execution. Its module-level RNG and scheduler halves were re-executed on R4 (5/5 and 12/12) |

### RC01–RC14 — accounting correction qualification — criterion level

| ID | requirement, as recorded | disposition | class |
|---|---|---|---|
| RC01 | an eight-combatant round advances the counter by 16 | **PASS** | H |
| RC02 | smaller and sparse populations advance by twice the participating population | **PASS** | H |
| RC03 | rejected raw draws do not increment | **PASS** | H |
| RC04 | retry-budget exhaustion does not falsely complete a sample | **PASS** | H |
| RC05 | resumed sampling increments exactly once on completion | **PASS** | H |
| RC06 | correct modulo-256 wrapping | **PASS** | H |
| RC07 | an empty-population hold consumes no samples | **PASS** | H |
| RC08 | presentation, navigation and cancellation consume no independent samples | **PASS** | H |
| RC09 | environment maintenance preserves the counter | **PASS** | H |
| RC10 | entry and formation replacement preserve approved lifetime semantics | **PASS** | H |
| RC11 | controlled-seed RNG, initiative, tie and ordering equivalence | **PASS** | H |
| RC12 | counter-maintenance removal discriminates the original defect | **PASS** | H |
| RC13 | resource and affected execution invariants remain satisfied | **PASS** | H |
| RC14 | the corrected independent-emulator harness verifies runtime accounting | **PASS** | H |

*14 of 14 rows; source `M2F2_RNG_ACCOUNTING_CORRECTION.md`; executed against `943ca552…`; retained, and NOT relabelled as R4 execution. Its module-level RNG and scheduler halves were re-executed on R4 (5/5 and 12/12).*

## PR01–PR14 — presentation refinement qualification

| | |
|---|---|
| rows found | **14 of 14** |
| missing | **0**  |
| PASS | **14** |
| FAIL | **0** |
| BLOCKED | **0** |
| REPRODUCED | **0** |
| artifact | a2bb55d3… (R3) |
| source | `M2F2_PRESENTATION_REFINEMENT.md` |
| evidence class | **H** — executed against `a2bb55d3…` (R3); retained. `bt_compose` is untouched by the highlight correction, so the resting-position and playback findings carry to R4 |

### PR01–PR14 — presentation refinement qualification — criterion level

| ID | requirement, as recorded | disposition | class |
|---|---|---|---|
| PR01 | the active actor rests at its authored position during command selection | **PASS** | H |
| PR02 | inactive members retain their authored positions | **PASS** | H |
| PR03 | the name highlight is unchanged | **PASS** | H |
| PR04 | a natural transfer introduces no displacement | **PASS** | H |
| PR05 | ability and target selection remain visually correct | **PASS** | H |
| PR06 | cancellation preserves ownership and position | **PASS** | H |
| PR07 | playback animation is unchanged | **PASS** | H |
| PR08 | resting positions restored after playback | **PASS** | H |
| PR09 | successive rounds and repeated actors behave correctly | **PASS** | H |
| PR10 | environment and formation diagnostics remain correct | **PASS** | H |
| PR11 | initiative, RNG accounting and scheduler behaviour unchanged | **PASS** | H |
| PR12 | the complete protected regression inventory passes | **PASS** | H |
| PR13 | resource limits and affected execution invariants satisfied | **PASS** | H |
| PR14 | the revised ROM is reproducible and separately identified | **PASS** | H |

*14 of 14 rows; source `M2F2_PRESENTATION_REFINEMENT.md`; executed against `a2bb55d3…` (R3); retained. `bt_compose` is untouched by the highlight correction, so the resting-position and playback findings carry to R4.*

## HL01–HL19 — highlight ownership qualification

| | |
|---|---|
| rows found | **19 of 19** |
| missing | **0**  |
| PASS | **18** |
| FAIL | **0** |
| BLOCKED | **0** |
| REPRODUCED | **1** |
| artifact | 7294e369… (R4); HL01 against a2bb55d3… |
| source | `M2F2_HIGHLIGHT_CORRECTION.md` |
| evidence class | **N** — executed against R4 `7294e369…`, except HL01 which is the REPRODUCTION against R3 and is labelled as such |

### HL01–HL19 — highlight ownership qualification — criterion level

| ID | requirement, as recorded | disposition | class |
|---|---|---|---|
| HL01 | reproduce the premature highlight against R3 | **REPRODUCED** | N |
| HL02 | the initial visible composition contains no highlighted member before ownership | **PASS** | N |
| HL03 | slot zero winning initiative produces the correct highlight | **PASS** | N |
| HL04 | a nonzero slot wins with no initial slot-0 flash | **PASS** | N |
| HL05 | enemy-first initiative introduces no false party highlight | **PASS** | N |
| HL06 | sparse party populations retain correct ownership | **PASS** | N |
| HL07 | empty-population holds remain unhighlighted | **PASS** | N |
| HL08 | natural transfers highlight the correct member | **PASS** | N |
| HL09 | successive rounds and repeated actors retain correct highlighting | **PASS** | N |
| HL10 | command, ability and target selection remain correct | **PASS** | N |
| HL11 | cancellation preserves ownership and presentation | **PASS** | N |
| HL12 | playback and resting positions remain correct | **PASS** | N |
| HL13 | environment-only maintenance preserves valid presentation | **PASS** | N |
| HL14 | formation replacement invalidates obsolete highlighting and establishes fresh valid presentation | **PASS** | N |
| HL15 | battle exit and exploration restoration remain correct | **PASS** | N |
| HL16 | a negative control restoring premature highlighting is discriminating | **PASS** | N |
| HL17 | the complete protected regression inventory passes | **PASS** | N |
| HL18 | resource, execution and timing requirements remain satisfied | **PASS** | N |
| HL19 | the revised artifact is separately identified and reproducible | **PASS** | N |

*19 of 19 rows; source `M2F2_HIGHLIGHT_CORRECTION.md`; executed against R4 `7294e369…`, except HL01 which is the REPRODUCTION against R3 and is labelled as such.*

## NC01–NC29 — negative-control objectives

| outcome | count |
|---|---:|
| executed and discriminating | **26** |
| prevented by construction (NC12, NC29) | **2** |
| reused from a prior sweep (NC19) | **1** |
| positive-control-only | **0** |
| **unproven** | **0** |
| **total** | **29** |

### NC01–NC29 — criterion level

Parsed from the accepted reconciliation evidence `B4_reconciliation.txt`; dispositions unchanged.

| objective | how it was reconciled | disposition |
|---|---|---|
| NC05B | > NC05 must-fail S5 | **DISCRIMINATING** |
| NC01 | must-fail R3 | **DISCRIMINATING** |
| NC02 | must-fail R2 | **DISCRIMINATING** |
| NC03 | must-fail S1 | **DISCRIMINATING** |
| NC04 | must-fail S9 | **DISCRIMINATING** |
| NC05 | must-fail BOUNDED | **DISCRIMINATING** |
| NC06 | must-fail S10 | **DISCRIMINATING** |
| NC07 | must-fail S5,S7 | **DISCRIMINATING** |
| NC08 | must-fail S10 | **DISCRIMINATING** |
| NC09 | must-fail S4 | **DISCRIMINATING** |
| NC10 | must-fail S4 | **DISCRIMINATING** |
| NC11 | must-fail S10 | **DISCRIMINATING** |
| NC15 | must-fail S8 | **DISCRIMINATING** |
| NC21 | must-fail R2 | **DISCRIMINATING** |
| NC22 | must-fail S2,S3 | **DISCRIMINATING** |
| NC23 | must-fail S9 | **DISCRIMINATING** |
| NC24 | must-fail S5,S9 | **DISCRIMINATING** |
| NC25 | must-fail S12 | **DISCRIMINATING** |
| NC26 | must-fail S11 | **DISCRIMINATING** |
| NC27 | must-fail S1 | **DISCRIMINATING** |
| NC28 | must-fail R2 | **DISCRIMINATING** |
| NC13 | must-fail ROM-level  via cancel_consumes | **DISCRIMINATING** |
| NC14 | must-fail ROM-level  via enemy_to_party | **DISCRIMINATING** |
| NC16 | must-fail ROM-level  via no_invalidation | **DISCRIMINATING** |
| NC17 | must-fail ROM-level  via newform_always_raised (combat driver) | **DISCRIMINATING** |
| NC18 | must-fail ROM-level  via edge_on_refusal_only | **DISCRIMINATING** |
| NC20 | must-fail ROM-level  via presentation_advances | **DISCRIMINATING** |
| NC12 | CONDITION CANNOT ARISE (reconfirmed) | **CONDITION CANNOT ARISE** |
| NC29 | CONDITION CANNOT ARISE (reconfirmed) | **CONDITION CANNOT ARISE** |
| NC19 | far-call nesting and excess are ROM-level, not module-level. Recon | **RECONCILED** |

*30 rows parsed. **0 unproven.***

Evidence class **H** for the objectives whose sweeps ran against `4e186eeb…`, and **N** for the two module-level qualifications (`qualify_production_rng.py` 5/5, `qualify_production_scheduler.py` 12/12) that reconcile them and were re-executed on the corrected artifact. **Their historical sweeps are NOT relabelled as corrected-artifact execution.**

## Supplemental production controls — criterion level

Each of the 12 supplemental production controls, individually, plus RC12. Dispositions are the accepted ones; nothing is re-run.

| control | objective | discrimination | artifact | class |
|---|---|---|---|---|
| `incoherent_seed` | a torn 16-bit frame-counter read (P05) | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `edge_on_refusal_only` | an input edge consumed only on refusal | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `manual_cycle` | the retired actor cycle made live again | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `index_bounds` | both order-index bounds removed | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `cancel_consumes` | a cancellation consuming the turn | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `enemy_to_party` | an enemy actor into a party-owned turn | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `no_invalidation` | a formation replacement that does not invalidate | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `presentation_advances` | presentation advancing the scheduler | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `far_nesting` | a nested far call | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `far_excess` | more far calls than the per-frame bound | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `double_scene_call` | two scene calls in one logical iteration | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| `input_gate` | the ownership gate bypassed | DISCRIMINATING in its own sweep | `4e186eeb…` | H |
| **RC12 counter removal** | **DISCRIMINATING, both halves** — the item fails naming `-rng-accounting`; `qualify_production_rng.py` 5/5 and `qualify_production_scheduler.py` 12/12 pass inside the same mutated worktree | mutated ROM `44239b9def6e1f716b9fb42665f8af22634b0b1b45a6be09cae8c85ca13db578` | **N** |
| `no_invalidation` | DISCRIMINATING, 27 failing checks | `4e186eeb…` | H |
| `enemy_to_party` | DISCRIMINATING, 6 failing checks | `4e186eeb…` | H |
| `index_bounds` | **measured NOT APPLICABLE** — unreachable without injection; discrimination retained at S12 | `4e186eeb…` | H |
| the eight remaining production controls | DISCRIMINATING in their own sweeps | `4e186eeb…` | H |

## Gate, independent emulator and Executive validation

| criterion | result | artifact | class |
|---|---|---|---|
| complete regression gate | **1,437 / 1,437 PASS** — zero failures, errors, skips, expected failures, unexpected successes, missing, duplicated, unexpected identities and nonterminal outcomes; all six artifacts unchanged | `7294e369…` | **N** |
| independent Mesen qualification | **1,181 checks, 0 failures** across `world-overlay` 58, `world-battle` 189, `world-combat` 934, all authentic | `7294e369…` | **N** |
| candidate checksum verification | **94 / 94 PASS**, 0 mismatches, 0 unlisted; `PACKAGE.json` and `README.md` both covered | `release-m2f2-candidate-r4/` | **N** |
| Executive functional validation, M2-F.2 | **13 / 13 PASS, no observations** | `943ca552…`, the file at the delivered path | **EV** |
| Executive validation, R3 | **6 / 7 -- EV-R02 FAIL**, retained and not overwritten | `a2bb55d3…` | **EV** |
| **focused Executive revalidation, R4** | **7 / 7 PASS -- Approved** (EV-H01...EV-H07) | `7294e369…` | **EV** |
| defect M2F2-PRES-001 | **CLOSED** | `7294e369…` | **HQ** |
| technical production acceptance | granted | `7294e369…` | **HQ** |

### Executive validation, item by item, as submitted

| # | item | result |
|---:|---|---|
| 1 | Battle entry | **PASS** |
| 2 | Initiative-driven ownership | **PASS** |
| 3 | Active-member presentation | **PASS** |
| 4 | Individual turns | **PASS** |
| 5 | Command responsiveness | **PASS** |
| 6 | Abilities and targeting | **PASS** |
| 7 | Cancellation | **PASS** |
| 8 | Action playback | **PASS** |
| 9 | Enemy placeholder turns | **PASS** |
| 10 | Successive rounds | **PASS** |
| 11 | Manual actor-cycle retirement | **PASS** |
| 12 | Battle diagnostics | **PASS** |
| 13 | Exploration restoration | **PASS** |

**Derived: 13 items, 13 PASS, 0 otherwise.** Recorded from the Executive's submission; **not executed or reproduced here**.

## Preserved history

| record | why it is kept |
|---|---|
| the 022-E.2 implementation gate FAILURE (1,427 discovered, 37 failures, 7 nonterminal) | the corrective engineering that followed is only legible beside it |
| the 022-E.3 Mesen run: **118 failures of 1,145 checks** | it showed inherited coverage encoding a superseded contract; QF03 was BLOCKED on it |
| the 022-E.3-R2 first gate: **2 host records failed** | neither was a production defect; both records were corrected rather than relaxed |
| the vacuous first enemy-turn measurement | 1,800 frames, zero rounds, an apparent answer of 'an enemy never holds the turn' |
| the vacuous first autonomous control | 40 idle frames changed zero model bytes |

## Criterion total

| family | rows |
|---|---:|
| P | **11** |
| I | **42** |
| QF | **18** |
| RC | **14** |
| PR | **14** |
| HL | **19** |
| NC | **29** |
| supplemental controls | **13** |
| **total criterion rows** | **160** |

Counted from the rows this document actually emitted, so the figure cannot outlive a dropped criterion. An earlier draft of the closure report quoted **162** from a run whose HL expansion was short one row; the number is generated here for that reason.

**Every family reconciles: no missing identifier, no FAIL and no BLOCKED disposition anywhere in the consolidated record.**
