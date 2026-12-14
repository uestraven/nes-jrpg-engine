# M2-F.2 — consolidated acceptance record

**Artifact: `943ca55273c2785f78c5ef0058c898ccd85bb354d7a8e07bd52256d538a4cd3b`** (production-source revision `57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`). Every disposition below is stated against THAT artifact, and every row says which kind of evidence it rests on.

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
| artifact | `943ca552…` |
| source | `M2F2_PRODUCTION_IMPLEMENTATION.md` |
| evidence class | **H** — I09 corrected by 022-E.3-R2 and re-established on the corrected artifact (class N for that row) |

## QF01–QF18 — formal production qualification

| | |
|---|---|
| rows found | **18 of 18** |
| missing | **0**  |
| PASS | **18** |
| FAIL | **0** |
| BLOCKED | **0** |
| artifact | `943ca552…` |
| source | `M2F2_PRODUCTION_QUALIFICATION.md` |
| evidence class | **H** — QF03 resolved by 022-E.3-R, QF05/QF16 by 022-E.3-R2; those three are class N |

## RC01–RC14 — accounting correction qualification

| | |
|---|---|
| rows found | **14 of 14** |
| missing | **0**  |
| PASS | **14** |
| FAIL | **0** |
| BLOCKED | **0** |
| artifact | `943ca552…` |
| source | `M2F2_RNG_ACCOUNTING_CORRECTION.md` |
| evidence class | **N** — executed wholly against the corrected artifact |

## NC01–NC29 — negative-control objectives

| outcome | count |
|---|---:|
| executed and discriminating | **26** |
| prevented by construction (NC12, NC29) | **2** |
| reused from a prior sweep (NC19) | **1** |
| positive-control-only | **0** |
| **unproven** | **0** |
| **total** | **29** |

Evidence class **H** for the objectives whose sweeps ran against `4e186eeb…`, and **N** for the two module-level qualifications (`qualify_production_rng.py` 5/5, `qualify_production_scheduler.py` 12/12) that reconcile them and were re-executed on the corrected artifact. **Their historical sweeps are NOT relabelled as corrected-artifact execution.**

## Supplemental production controls

| control | discrimination | artifact | class |
|---|---|---|---|
| **RC12 counter removal** | **DISCRIMINATING, both halves** — the item fails naming `-rng-accounting`; `qualify_production_rng.py` 5/5 and `qualify_production_scheduler.py` 12/12 pass inside the same mutated worktree | mutated ROM `44239b9def6e1f716b9fb42665f8af22634b0b1b45a6be09cae8c85ca13db578` | **N** |
| `no_invalidation` | DISCRIMINATING, 27 failing checks | `4e186eeb…` | H |
| `enemy_to_party` | DISCRIMINATING, 6 failing checks | `4e186eeb…` | H |
| `index_bounds` | **measured NOT APPLICABLE** — unreachable without injection; discrimination retained at S12 | `4e186eeb…` | H |
| the eight remaining production controls | DISCRIMINATING in their own sweeps | `4e186eeb…` | H |

## Gate, independent emulator and Executive validation

| criterion | result | artifact | class |
|---|---|---|---|
| complete regression gate | **1,432 / 1,432 PASS** — zero failures, errors, skips, expected failures, unexpected successes, missing, duplicated, unexpected identities and nonterminal outcomes; all six artifacts unchanged | `943ca552…` | **N** |
| independent Mesen qualification | **1,181 checks, 0 failures** across `world-overlay` 58, `world-battle` 189, `world-combat` 934, all authentic | `943ca552…` | **N** |
| Executive functional validation | **13 / 13 PASS, no observations** | the file at the delivered path, provenance reconciled in `A_provenance.txt` | **EV** |
| technical production acceptance | granted | `943ca552…` | **HQ** |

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

**Every family reconciles: no missing identifier, no FAIL and no BLOCKED disposition anywhere in the consolidated record.**
