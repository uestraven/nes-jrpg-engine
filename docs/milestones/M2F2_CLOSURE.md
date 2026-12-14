# M2-F.2 — Initiative and Individual Turn Progression: administrative closure

> **STATUS: administrative closure record PREPARED and submitted for
> Headquarters acceptance.** Assignment 022-E.5. **M2-F.2 is not
> unconditionally closed** — §11 reserves that to Headquarters' acceptance of
> this record. Nothing is merged, tagged or published, no milestone tag
> exists, and M2-F.3 has not begun.

| | |
|---|---|
| **accepted production ROM** | **`943ca55273c2785f78c5ef0058c898ccd85bb354d7a8e07bd52256d538a4cd3b`** |
| accepted PRG / CHR | `0f1aec6fed8ab179e54ef90e9b49018af7f9f0ec1b5174b1b24c9aa6971f0636` / `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` |
| **production-source revision** | **`57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`** |
| final qualification revision | `d48a30c3b0866503ebf3f29e03ddf2cda05b9248` |
| administrative revision | recorded in the submission — a document cannot name the commit that contains it |
| **technical production acceptance** | **granted** (Headquarters) |
| **Executive functional validation** | **PASS, 13 of 13, no observations** |
| regression gate | **1,432 / 1,432 PASS** |
| independent emulator | **1,181 checks, 0 failures**, authentic |
| final release package | `release-m2f2/`, pending this closure |
| protected | `main` `e1b17584…`; M2-F.1 ROM `d0f4dab7…`; previous candidate `4e186eeb…` — all unchanged |

**The separate Headquarters directive referenced in §1 and §10 — its eighteen
closure deliverables and the detailed L01–L06 wording — was not supplied to
this session.** This record follows 022-E.5's own enumeration; every
deliverable it names is present in `evidence/m2f2-closure/`, and if the
directive enumerates them differently the data to re-render is all there.

---

## 1. Provenance reconciliation (work package A)

**Every identity check passes. No stopping condition arose.**

| check | result |
|---|---|
| full production-source revision | `57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`, 2026-12-14 20:31:19 +0000 |
| packaged ROM, hashed directly | `943ca552…` — **matches**; 786,448 bytes |
| PRG / CHR, hashed directly | both **match** |
| packaged ROM vs `build/jrpg-engine-demo.nes` | byte-identical |
| source → artifact | a clean isolated build of the current revision reproduces ROM, PRG **and** CHR byte-identically |
| unauthorized production changes | **none** — `src/`, `Makefile` and `assets/` are untouched since `57c52aa` |
| protected artifacts | `main`, the M2-F.1 ROM and the previous candidate all unchanged |

**One disclosure, repeated here because it belongs in the closure record.**
One `config/` change exists after `57c52aa`: the human-readable bank-5 role
string, 1,556 → 1,562 bytes. It reaches no generated source and no manifest
field, and the ROM rebuilds byte-identically after it — verified twice. It is
disclosed rather than reported as "no changes", because `config/` is a
production directory.

### 1.1 The Executive-playtested file

**There is no direct observation of the file the Executive loaded, and that is
stated rather than papered over.** What is established is an unbroken
provenance for the file at the delivered path:

| | |
|---|---|
| 21:15:09 | `make world` writes the ROM = `943ca552…` |
| 21:52 | commit `0bf9ea3` creates `release-m2f2-candidate-r2/`; **the committed ROM blob hashes to `943ca552…`** |
| 22:00 | commit `5445242` records the 022-E.4 identity verification — path, 786,448 bytes, hash — and the 022-E.4 submission reports all three |
| 22:09 | the README, `PACKAGE.json` and `SHA256SUMS.txt` are regenerated for the enemy-placeholder correction. **The ROM file is not rewritten** — its mtime is still 21:15:09 |
| now | the file at that path hashes to `943ca552…` |

The ROM blob appears in **exactly one commit**, with the accepted hash, and
git records no later change to it.

**Residual assumption, named:** that the Executive loaded the path given in the
022-E.4 submission. Nothing in this repository can confirm which file an
external emulator opened. If Headquarters wants that confirmed rather than
inferred, the Executive can hash the file they loaded and compare it with
`943ca552…`.

### 1.2 Did the mandatory pre-validation verification occur?

**It occurred *and* it was reported** — so the answer is neither of §2's two
hypotheses. 022-E.4 §2 required it; it was executed before delivery, recorded
in `evidence/m2f2-rng-accounting-correction/I_executive_identity.txt` at commit
`5445242`, and its results form the first half of the 022-E.4 submission, on
the same artifact this closure accepts.

---

## 2. Executive acceptance record (work package B)

**13 of 13 PASS. No observations.** Recorded from the Executive's submission;
**not executed, reproduced or inferred here.**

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

**Bound to the artifact** whose provenance §1.1 reconciles: ROM `943ca552…`,
production-source `57c52aa83a7760ae4b841c4df23a2ddd67ea6adf`, at the delivered
path. The validation is retained **without repetition**, as §2 permits, because
the playtested artifact and the technically accepted ROM are the same bytes.

---

## 3. Consolidated acceptance matrix (work package C)

The authoritative artifact-specific record is
`evidence/m2f2-closure/C_acceptance_matrix.md`, built by
`tools/build_closure_matrix.py`, which **reads each family's dispositions back
out of the report that recorded them** and fails if a family does not
reconcile.

| family | derived result | evidence class |
|---|---|---|
| **P01–P11** | **11 of 11 found, 11 SATISFIED** | H, except P05/P09/P10 re-executed (**N**) |
| **I01–I42** | **42 of 42, all PASS** | H; **I09 corrected and re-established (N)** |
| **QF01–QF18** | **18 of 18, all PASS** | H; **QF03, QF05, QF16 resolved later (N)** |
| **RC01–RC14** | **14 of 14, all PASS** | **N** — executed wholly against this artifact |
| **NC01–NC29** | **29 reconciled**: 26 executed discriminating, 2 prevented by construction, 1 reused, **0 unproven** | H, with the two reconciling module qualifications re-executed (**N**) |
| supplemental controls | **RC12 discriminating on both halves**; `no_invalidation` and `enemy_to_party` discriminating; `index_bounds` measured **not applicable** | RC12 **N**, the rest H |
| regression gate | **1,432 / 1,432 PASS**, eleven zero-conditions, artifacts unchanged | **N** |
| independent Mesen | **1,181 checks, 0 failures** — 58 / 189 / 934, all authentic | **N** |
| Executive validation | **13 / 13 PASS**, no observations | **EV** |
| technical acceptance | granted | **HQ** |

**Classes:** **N** newly executed against `943ca552…` · **H** retained
historical evidence against `4e186eeb…` · **M** independent managerial
inspection · **HQ** Headquarters decision · **EV** Executive validation.
**No retained historical evidence is relabelled as corrected-artifact
execution** — the matrix states the class per family and per corrected row.

### 3.1 Preserved history

Kept deliberately, because the corrective engineering is only legible beside
it:

| record | what it was |
|---|---|
| the 022-E.2 implementation gate **FAILURE** | 1,427 discovered, 37 failures, 7 nonterminal |
| the 022-E.3 Mesen run | **118 failures of 1,145 checks**; QF03 was BLOCKED on it |
| the 022-E.3-R2 first gate | **2 host records failed** — neither a production defect; both corrected rather than relaxed |
| the vacuous first enemy-turn measurement | 1,800 frames, 0 rounds, an apparent answer of "an enemy never holds the turn" |
| the vacuous first autonomous control | 40 idle frames changed 0 model bytes |

### 3.2 The protected inventory

**1,432 test identities, confirmed by discovery at this revision** — the 1,430
protected baseline plus the two targeted accounting tests, with **nothing
removed** and the Headquarters-approved B1 replacement preserved.

---

## 4. Documentary reconciliation (work package D)

Full record: `evidence/m2f2-closure/D_documentary.txt`.

| item | disposition |
|---|---|
| **L01** | **CORRECTED.** Verified against the archive: **298 manifest entries, 296 unique files, 2 identical duplicate entries** — `qualify_rng_accounting.py` and `break_prod_rng_accounting.py`, each collected twice (explicit list *and* glob) with one hash. My wording let "298 entries" read as "298 files"; the archive needs no change and is not modified |
| **L02** | **RETAINED as an accepted limitation.** Controlled-seed equivalence extends **through initial actor publication** (8 steps × 12 scenarios), not complete multi-round execution |
| **L03** | **RECOVERED.** Mutated ROM `44239b9def6e1f716b9fb42665f8af22634b0b1b45a6be09cae8c85ca13db578`, driver `tools/run_reconciliation_controls.py`, mutation `tools/break_prod_rng_accounting.py`, raw logs in `evidence/m2f2-closure/rc12/`. **Why it was missing from the run report:** the driver captures the hash with `^sha256\s+(\S+)` and `isolated_build.sh` prints `sha256          : <hash>`, so `\S+` matched the **colon**. The hash was in the build log the whole time; the regex defect is recorded as outstanding rather than fixed here |
| **L04** | **SUPPLIED** — §1 |
| **L05** | **SUPPLIED** — the ROM verified directly; **90 attributable captures** for this exact ROM, 52 excluded as another build's frames |
| **L06** | **SUPPLIED** — §3 |

**No qualification was rerun for a documentary limitation, no historical
archive was modified, and no replacement experimental evidence was generated.**

---

## 5. Final resource and timing ledger (work package E)

Re-derived from the accepted artifact's own link — `E_resource_timing.txt`.

| resource | ratified | measured |
|---|---:|---:|
| Bank 4 | 2,773 B | **2,773 B** |
| Bank 5 | 1,562 B | **1,562 B** |
| Bank 63 world code | 4,305 B | **4,305 B** |
| Cumulative fixed-bank consumption | 78 B | **78 B** |
| Cumulative fixed-bank ceiling | 83 B | 83 B |
| Protected unused fixed-bank authorization | 5 B | **5 B, unspent** |
| Zero page | 166 B | **166 B** |
| BSS | 694 B | **694 B** |
| Committed internal RAM | 1,628 B | **1,628 B** |
| Physically unallocated RAM | 420 B | **420 B** |
| Permanent reservation draw | 105/124 B | **105/124 B** |
| Protected unreserved surplus | 13 B | **13 B, untouched** |
| Combat overlay | 235/288 B | **235/288 B** |
| Protected overlay surplus | 53 B | **53 B** |

Timing, measured on **this** artifact: bank-5 invocation max **2,975**, worst
active frame **11,566**, margin **18,214**, deadline misses **0**, far-call
nesting **1**, stack **23**, queue **66/84**, water-vblank minimum **109**,
rendering-enabled writes outside vblank **0 of 1,308**. The **100-cycle
escalation threshold is retained**.

**These are sampled extrema, not transferable execution allowances.** The
costliest invocation measured 2,975 against a *calculated* worst of 4,062; the
difference is retries that did not occur.

---

## 6. Final release package (work package F)

`release-m2f2/` — the path did not exist before this assignment, so there was
no collision. The ROM is copied byte-for-byte and verified in place.

**Verified two ways, and the manifest check found two real defects.** The
package manifest was written *before* `PACKAGE.json`, so its entry for that
file carried the **previous run's hash**, and the filter covered only
`.nes`/`.png`/`.json` — so **`README.md`, which carries the Executive
validation record, was never checksummed at all**. Both are fixed: the
manifest is written last and covers every file. `release-m2f2/` now verifies
with **94 entries, 0 stale, 0 unlisted**.

**The earlier packages exhibit the same latent defect and are deliberately NOT
regenerated** — §7 forbids overwriting them and §5 forbids editing historical
archives for descriptive discrepancies. Their ROM entries are correct and
verified; what is stale is one metadata file's hash and what is missing is the
prose's. Measured, and recorded in `F_release_package.txt`.

---

## 7. Repository disposition and the integration recommendation

`H_repository.txt` and `H_integration_strategy.md`.

| | |
|---|---|
| branch | `m2f-combatant-state` |
| `main` | `e1b17584…`, **unmoved**, and an **ancestor of HEAD** |
| remote | `origin/m2f-combatant-state` `275a771…`; `origin/main` `e1b17584…` |
| nonconformance | **retained** — `275a771…` published without authorization; Headquarters permitted the remote state to stand and did not retroactively authorize it. **Authorized revisions: none** |
| gate | **retained** — `tools/check_publication_authorization.py`, 6 of 6 self-test cases, installed locally, **procedural not technical** |

**Recommendation: integrate at the M2-F.2 boundary, by fast-forward, with two
annotated tags** (`m2f1-complete` and `m2f2-complete`) — because two stages
were separately accepted and separately Executive-validated, and a single tag
would leave M2-F.1's accepted artifact unnamed in the history containing it.
The rationale, the steps, what would change the recommendation, and the
explicit statement that **publication is a separate decision**, are in
`H_integration_strategy.md`. **Not executed.**

---

## 8. Remaining limitations

1. Controlled-seed equivalence extends **through initial actor publication**,
   not complete multi-round execution (L02).
2. **D03 is qualified instrumented**, not authentically.
3. **`index_bounds` cannot discriminate authentically**; discrimination is
   retained at S12.
4. The **readiness predicate exists in two harness copies**; `harness.lua` was
   outside the authorized file list.
5. **`run_reconciliation_controls.py` is not anchored in the gate**, and its
   mutated-ROM-hash capture regex is defective (L03).
6. The earlier release packages carry the manifest defect of §6.
7. **Sampled timing figures are not bounds**, and the 109-cycle vertical-blank
   margin is not an allowance.
8. **Simultaneous production text rendering and world streaming remains
   unqualified** and unauthorised.
9. **The publication gate is procedural.** `--no-verify`, another clone, or
   anything not routed through the hook bypasses it.
10. **No combat mechanic exists.** No damage, healing, status processing, enemy
    behaviour, victory, defeat, reward or drop; every enemy figure is an
    unbalanced placeholder.

---

## 9. What is NOT claimed

**M2-F.2 is not unconditionally closed.** This is the administrative record
prepared for Headquarters' closure decision, and §11 reserves that decision.
Nothing is merged, tagged or published; no milestone tag exists; M2-F.3
design, feasibility assessment and implementation have not begun.
