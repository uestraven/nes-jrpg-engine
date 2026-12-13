# M2-F.1 — administrative closure (022-D)

> **SUBMITTED FOR HEADQUARTERS ACCEPTANCE. ADMINISTRATIVE CLOSURE IS NOT
> ACCEPTED UNTIL HEADQUARTERS ISSUES ITS DECISION**, and nothing in this
> document asserts otherwise. 022-E.2 and 022-E.3 remain locked; no
> production source is modified and the accepted artifact is byte-identical.

## 1. Headquarters acceptance, as recorded

| | |
|---|---|
| M2-F.1 production implementation | **formally accepted** |
| Executive validation | **10 / 10 PASS**, no observations |
| accepted production ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` |
| behavioural implementation revision | `78ed83b` |
| qualification documentation revision | `2032b92` |
| packaged source revision | `662a273` |
| reviewed branch revision at issue | `d4b2f5b` |
| `main` | `e1b1758` — **unchanged** |

## 2. Supplemental population qualification — §2

**Existing coverage was audited before anything was added**, as §2 directs.
One of the five families was already established and is cited rather than
duplicated; four were genuine gaps.

| family | disposition | evidence |
|---|---|---|
| **S01** sparse and non-contiguous enemy slots | **partly existing, extended** | trailing holes: `test_emulated_combat.EmulatedCombatSparseAndIncapacitated.test_an_enemy_slot_beyond_the_formation_is_empty`. **Holes BETWEEN live instances were not reachable at all** — new |
| **S02** entirely empty party roster | **new** | `EmulatedClosureEmptyParty` |
| **S03** entirely KO occupied party | **new** | `EmulatedClosureKoParty.test_an_entirely_ko_party_is_live_and_not_alive` |
| **S04** mixed living, KO and absent | **new** | `…test_a_mixed_roster_classifies_each_slot_independently` |
| **S05** independent presence and availability | **ALREADY ESTABLISHED — cited, not duplicated** | `EmulatedCombatSparseAndIncapacitated.test_a_member_at_zero_hp_enters_incapacitated` asserts `CB_F_LIVE` set and `CB_F_ALIVE` clear on the same slot, with `test_a_member_above_zero_hp_enters_alive` as the discriminating other side |

### 2.1 Why these were missing rather than overlooked

**None is reachable from authored data.** Every authored formation fills its
enemy slots from slot 4 upward with no holes; the shipped roster occupies all
four party slots; and nobody in it is at zero HP. §2 authorises isolated
resource injection for exactly this case.

**S01 patches the emulator's in-memory copy of the PRG image**, computed from
the build's own `bt_form_edef` symbol — bank 6 is linked at `$A000`, so the
offset is `6 × 8192 + (addr − $A000)`. **The ROM file on disk is never
written**, no production resource definition or compiler is touched, and §6
verifies the accepted artifact byte-identical afterwards.

### 2.2 The fixtures are self-discriminating

Formation 0 is FOUR GRUBS — `[0, 0, 0, 0]`. Without the patch every enemy slot
is live, so each sparse test would **fail** rather than pass vacuously:

| fixture | patched roster | what it proves |
|---|---|---|
| hole between live enemies | `[0, $FF, 0, $FF]` | slots 4 and 6 live, 5 and 7 cleared |
| only the LAST slot live | `[$FF, $FF, $FF, 0]` | **a prefix bound would stop at the first hole and leave slot 7 holding attribute data** |
| no enemies at all | `[$FF, $FF, $FF, $FF]` | the initializer still completes the party half |

### 2.3 What each fixture verifies

* **higher occupied slots after a hole** — the last-slot-only fixture is the
  `ent_count` lesson for the enemy half: the initializer walks a constant four
  slots, so a hole cannot hide the slots above it;
* **absent members** — identity `CB_EMPTY`, presence and alive both clear, and
  **every one of the twenty fields written**: the slot's model bytes are
  poisoned with `$5A` first, so "written" is distinguishable from "already
  zero";
* **occupied KO members** — identity **preserved**, `CB_F_LIVE` set,
  `CB_F_ALIVE` clear, statistics still established;
* **initial effective statistics** — compared against `pty_*` read from the
  same RAM on the same frame;
* **independent enemy-instance state** — each slot written from its own
  definition index;
* **persistent party-state preservation** — every party byte compared before
  and after, with injected values so the comparison cannot be satisfied by
  both sides holding defaults;
* **normal termination** — the party half is established even when no enemy
  is, and the enemy half even when no party member is;
* **memory ownership** — all writes inside the authorised model extent.

### 2.4 Evidence classification — §3

**Instrumented execution of the actual production initializer**, in every
case. `cb_initialize` in bank 5 of the accepted ROM is the routine that runs;
the injection sets up its inputs and does not replace it. The overlay is
poisoned before initialization where "was it written" is the question.

**No host-side calculation is reported as executed 6502 qualification**, and
nothing here is authentic execution: every fixture injects state, so none of
it may be cited as describing unmodified gameplay.

### 2.5 Reused negative controls

Three existing controls already establish the relevant properties and are
cited rather than rewritten:

| control | property it establishes for these fixtures |
|---|---|
| `break_combat_empty_slot_skipped` | an unoccupied slot filled rather than cleared — S02's exact defect |
| `break_combat_alive_unconditional` | `CB_F_ALIVE` set regardless of HP — S03's exact defect |
| `break_combat_party_writeback` | persistent party state overwritten — S06's exact defect |

All three were measured DISCRIMINATING in `evidence/m2f1-combatant-state/
control_sweep_new_three.txt`.

## 3. Administrative reconciliation — §4

### 3.1 Regression arithmetic

| | tests |
|---|--:|
| M2-E-C qualification (`33c1f17`) | 1,287 |
| first tranche added by M2-F.1 and 022-C.2 | +100 |
| renamed — **not lost coverage** | −2 |
| added for A13/A15/A16 after the first gate launch | +9 |
| **M2-F.1 accepted inventory** | **1,394** |
| **added by 022-D** | **+8** |
| **closure inventory** | **1,402** |

**`1,287 + 100 − 2 + 9 = 1,394` verifies.** The qualification report
previously wrote `1,287 + 100 − 2 = 1,394`, which is arithmetically wrong —
that expression is 1,385 — and omitted the nine A13/A15/A16 tests. The total
was right and the arithmetic was not; both are corrected in place.

**The two renames are not lost coverage.** Both tests still exist and still
run; each carried a byte count in its name that the eight authorised RES/LCK
bytes invalidated. A set-difference shows a rename as one removal plus one
addition, which is why they are listed separately rather than netted away.

### 3.2 Mesen reporting

| figure | value | source |
|---|--:|---|
| qualification items | **48** | `item_count` |
| authentic-mode items | **40** | per-item `mode` |
| host-side items | **6** | per-item `mode` |
| instrumented items | **2** | per-item `mode` |
| failed items | **0** | `failed_items` empty |
| aggregate checks | **3,325** | the sum of the per-item figures |
| `world-combat`, summary | **915** | `run.py` counts PASS/FAIL report lines |
| `world-combat`, harness meta | **925** | the Lua counter also counts `H.screenshot` |

40 + 6 + 2 = 48, and the per-item checks sum to 3,325 exactly.

**THE TEN-CHECK DIFFERENCE IS TEN SCREENSHOTS.** `run.py` counts report lines
beginning PASS or FAIL — the number of **assertions**, 915. The harness's own
`meta.checks` counter also counts the ten `INFO screenshot` lines — the number
of **recorded events**, 925. 915 + 10 = 925, verified by tokenising the item's
`report_lines`. **Cite 915 for assertions.** No historical result is modified.

### 3.3 Revision references

Five kinds, distinguished:

| kind | revision |
|---|---|
| behavioural implementation | `78ed83b` |
| last production-source change (comment only) | `6571598` |
| packaged source | `662a273` |
| qualification documentation | `2032b92` |
| administrative closure | reported in the closure submission |

**A document cannot name the commit that contains it.** The qualification
report previously gave a "final documentation revision" of `81c7c2a` — the
commit then being written, an identity false the instant anything else is
committed. Corrected.

### 3.4 Candidate package status

| | |
|---|---|
| technical qualification | **complete** |
| Executive validation | **PASS, 10/10** |
| production implementation | **formally accepted** |
| administrative closure | **PENDING Headquarters acceptance** |

**The accepted ROM, manifest, captures and checksum set are NOT regenerated.**
All 40 entries of `release-m2f1-candidate/SHA256SUMS.txt` verify. The only
administrative change enumerated is this document and the corrections in §3;
**no README or PACKAGE.json field was altered by 022-D.**

### 3.5 Persistent party state

`docs/architecture/PARTY_STATE.md` §2 corrected: **89 bytes including the
`pty_bad` refusal counter**, the **six** base statistics with RES and LCK
named, the eight authorised bytes **at the end of BSS** with the reason
(declaring them beside the others relocated twenty-four `bt_*` addresses),
inherited addresses preserved, the **17-field** accessor interface, persistent
HP/MP authority, and battle-local snapshots with their separate lifetime —
including that **no `cb_mp_*` exists** and that a test asserts its absence.

## 3a. Final closure qualification — §6

### Regression gate

| | |
|---|--:|
| tests expected / executed | **1,402 / 1,402** |
| passed | **1,402** |
| failed / errored | **0 / 0** |
| **skipped** | **0** |
| expected failures / unexpected successes | 0 / 0 |
| wall clock, 4 workers | 1,644.8 s |
| parallel efficiency | 0.85 |
| ROM SHA-256 before and after | `d0f4dab7…`, **unchanged** |
| verdict | **PASS** |

`evidence/m2f1-closure/gate_1402.log`. Inventory reconciled as set algebra
with duplicates fatal; **zero skips is what makes this a gate run** rather
than the `test-quick` tier.

### Reproducible build

A clean isolated worktree of `24f998f` reproduces every artifact
byte-identically:

| artifact | SHA-256 | match |
|---|---|---|
| ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` | **IDENTICAL** |
| PRG | `ab86c9fb79ab04726dc63a72ad055c497f847127a3fe2e6af57127826e81db1d` | **IDENTICAL** |
| CHR | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` | **IDENTICAL** |

`evidence/m2f1-closure/reproducibility.txt`. The repository's own `build/`
was not touched by the verification, and **the accepted artifact was not
replaced**.

### Production sources and configuration

Since the accepted implementation revision `78ed83b`, exactly **one**
production file differs — `src/world/battle_entry.s` — and **every changed
line in it is a comment or blank**, verified by filtering the diff. No
configuration, resource definition, generator, Makefile or linker script
differs at all.

### Package preservation

| | |
|---|---|
| candidate package checksum set | **40 of 40 verify** |
| `release/` | 127 verify |
| `release-demo/` | 8 verify |
| `release-m2d/` | 32 verify |
| `release-m2e/` | 7 verify |
| `release-m2f-candidates/` | 5 verify |
| git status of every accepted record | **empty — unmodified** |

### Mesen

**No Mesen rerun was performed and none was required.** §6 is explicit that a
complete rerun is unnecessary for documentation or test changes, and 022-D
changed nothing else: the ROM is byte-identical, so the 48-item / 3,325-check
result of the M2-F.1 qualification stands unchanged and is cited rather than
repeated.

### Serialisation

022-D and 022-E.1 runs were serialised: no feasibility build, measurement or
prototype execution ran while the closure gate or the reproducibility build
was reading or writing shared build outputs.

---

## 3b. Supplemental acceptance matrix — §7

| ID | criterion | verdict | evidence |
|---|---|---|---|
| **S01** | sparse and non-contiguous enemies | **PASS** | `EmulatedClosureSparseEnemies`, 3 fixtures — holes between live instances, last-slot-only, and all-empty; each self-discriminating against the authored `[0,0,0,0]` |
| **S02** | entirely empty party | **PASS** | `EmulatedClosureEmptyParty`, 2 fixtures — every field written, poisoned `$5A` first; the enemy half still established |
| **S03** | entirely KO occupied party | **PASS** | `EmulatedClosureKoParty.test_an_entirely_ko_party_is_live_and_not_alive` — LIVE set, ALIVE clear, identity and statistics preserved |
| **S04** | mixed living, KO and absent | **PASS** | `…test_a_mixed_roster_classifies_each_slot_independently` — all three states distinguishable from the flags alone |
| **S05** | independent presence and availability | **PASS** | **cited, not duplicated**: `EmulatedCombatSparseAndIncapacitated.test_a_member_at_zero_hp_enters_incapacitated` with `test_a_member_above_zero_hp_enters_alive` |
| **S06** | persistent party preservation | **PASS** | `EmulatedCombatPartyPersistence` (4) and `…test_persistent_party_state_survives_every_mixed_case` |
| **S07** | production initializer execution | **PASS** | every fixture drives `cb_initialize` in bank 5 of the accepted ROM; the injection sets up its inputs and does not replace it |
| **S08** | accurate evidence classification | **PASS** | §2.4 — all instrumented execution of production routines; no host calculation presented as 6502 qualification; nothing cited as authentic |
| **S09** | final regression qualification | **PASS** | 1,402 / 1,402, zero skips, artifacts unchanged |
| **S10** | accepted production ROM unchanged | **PASS** | `d0f4dab7…` before, after and from a clean isolated rebuild |
| **S11** | earlier release packages unchanged | **PASS** | all five verify; git reports no modification |
| **S12** | administrative reconciliation complete | **PASS** | §3.1–§3.5 — arithmetic, Mesen reporting, revisions, package status, `PARTY_STATE.md` |
| **S13** | production sources unchanged | **PASS** | one comment-only file; nothing else differs |
| **S14** | repository and authorization restrictions | **PASS** | branch only; `main` at `e1b1758`; no tag, no push, no history rewrite, no E.2/E.3 work |

**14 PASS, 0 FAIL, 0 BLOCKED.**

---

## 4. Preserved limitations — §5

All twelve limitations of the accepted qualification report are retained
unchanged. Eight further items are recorded:

1. **`init_party`'s closing relative branch is at exactly −128 displacement.**
   A five-byte insertion produces `Range error (-133 not in [-128..127])`. Not
   fixed: that is a production change and no scope authorises one.
2. **No production RNG algorithm is implemented.** `rng_state` is seeded and
   never drawn from; `rng_calls` stays 0.
3. **Initiative and turn progression are not implemented.**
4. **`cb_order` remains an identity placeholder**, because nothing sorts it.
5. **Enemy statistics remain provisional, unbalanced placeholders.**
6. **Sampled timing margins are not transferable execution allowances** — the
   19,873-cycle idle and the 112-cycle water margin are observations.
7. **Nested far calls remain unqualified**; the measured peak is 1.
8. **Inherited maintenance obligations remain recorded**, including that
   SELECT in exploration still cycles the diagnostic benchmark populations and
   must be separated from gameplay controls before a demo release.

**No production code was modified to eliminate any limitation.**

## 5. Outstanding Headquarters decisions

1. **Accept or reject this administrative closure.**
2. Note that the eight 022-D tests take the inventory to **1,402**, which is
   the figure any later qualification must reconcile against.
3. The 022-E.1 interim disposition's requirements are acknowledged and are
   **not** addressed here; F15, F18 and F25 remain BLOCKED pending integrated
   feasibility evidence.

## 6. Final state

| | |
|---|---|
| branch | `m2f-combatant-state` |
| closure revision | reported in the submission; this file cannot name its own commit |
| `main` | `e1b1758` — **unchanged** |
| working tree | clean at submission |
| accepted ROM | `d0f4dab7…` — **byte-identical throughout** |
| M2-F.2 planning and feasibility evidence | **preserved**: `evidence/m2f2-planning/`, `evidence/m2f2-feasibility/`, `M2F2_ARCHITECTURE_PROPOSAL.md`, `M2F2_PLANNING_RECONCILIATION.md`, `M2F2_IMPLEMENTATION_FEASIBILITY.md` |

**No genuine production defect was discovered.** Every correction in §3 is to
a document; the implementation is untouched.
