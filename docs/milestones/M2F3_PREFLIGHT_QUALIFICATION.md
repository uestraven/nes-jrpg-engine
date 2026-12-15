# 023-C.1-R1 — Final Mandatory Preflight Completion Report

**Assignment:** 023-C.1-R1 · **Parent:** 023-C.1 · **Stage:** M2-F.3
**Authorization:** narrow offline preflight continuation
**Assembled feasibility:** NOT COMMENCED · **Production implementation:** NOT AUTHORIZED
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

Evidence: `023-c1-final-preflight-review.zip` and `023c-evidence/` (37 files).
Supersedes the gate summary in `023C1_PREFLIGHT_STOPPING_REPORT.md`, which is
retained unaltered.

---

## 1. Executive summary

**Fourteen of fourteen mandatory offline preflight gates PASS.** The
recommendation is to **clear the preflight gate** — an engineering
recommendation, not a clearance, which §14 reserves to the Manager.

D21 resolved the ARC-013 blockage. Modelling it exposed one structural choice
worth recording: **the amendment routes into the inherited `do_init`
NO_ELIGIBLE_HOLD rather than inventing a second hold.** `do_init` already
refuses to initialise a round when `both_sides_live` is clear and consumes
nothing while refusing, so the hold contract's seven prohibitions — repeated
round initialization, round-counter progression, initiative RNG, duplicate
retirement, stale acceptance, obsolete ownership, further publication — are
satisfied by an existing mechanism rather than a new one.

D22 is incorporated with **zero new bytes**: `bt_party_back: .byte 0,1,0,1` is
already compiled into bank 6 of the accepted ROM, and the four-byte roster
allocation is withdrawn as directed.

**Results:** 22 of 22 lifecycle scenarios; **EX01–EX10, 10 of 10**; **12 of 12
negative controls discriminating** under the mandated A/B/C/D/E separation.

**Five harness errors were found and corrected in this assignment, none of
them model defects.** They are reported in §7 because the pattern is the one
this project keeps paying for: a control that reports NOT PROVEN is more often
a patch that missed its site than a weak oracle.

**The branch `m2f3-core-action-resolution` does not exist.** The repository is
unmodified at `3d5b6bac…`, 0 changed paths.

---

## 2. D21 disposition — APPROVED and modelled

**The amendment, as modelled** (`lifecycle_model.py`, `do_select`):

```
do_select:
    complete_turn()                      ; legitimate retirement first
    if not both_sides_live():             ; D21: viability BEFORE publication
        cb_turn := ST_INIT
        act_actor := CB_EMPTY
        anm_subject := CB_EMPTY
        return                            ; no actor published
    ... the inherited order walk, unchanged ...
```

**Placement is load-bearing and the first attempt got it wrong.** The guard was
initially gated on *this* invocation having retired. But `try_retire` calls
`complete_turn` itself, so by the time `do_select` runs `act_actor` is already
`CB_EMPTY` and the local `complete_turn` returns false — the guard never fired
and 60 of 60 frames still published a turn. D21 says "**before another
actionable actor is published**", so the guard belongs on the **publication**,
unconditionally. With both sides living `both_sides_live` is true and ordinary
scheduling is untouched, which is what keeps the amendment bounded.

**It cannot interrupt the original committed action**: it sits in `do_select`,
which runs only after `try_retire` has accepted and retired. EX05 asserts
playback completes after the knockout; EX03 asserts the full ordered
transition.

**The ten required lifecycle steps, all asserted:** lethal damage applied once
(EX03 step 1), knockout immediate (step 2), the committed action preserved
(step 3), playback completed (step 4), completion published (step 5), accepted
and retired exactly once (steps 6–7), viability established and safe hold
entered (steps 8–9), no subsequent publication (step 10).

**ARC-013 classification, unchanged:** a **newly reachable architectural
deficiency introduced by functional combat**, not a retroactive R4 production
defect. Nothing in M2-F.2 could reduce an enemy's HP, so no round could lose
its last enemy.

**The assembled amendment is NOT implemented.** §4 forbids it in this offline
assignment and none was written.

---

## 3. D22 disposition — APPROVED and incorporated

Full record: `023c-evidence/R04_R05_row_and_ledger.txt`.

| party slot | compiled | row | `bt_party_x` |
|--:|--:|---|--:|
| 0 | 0 | FRONT | 176 = `party_front_x` |
| 1 | **1** | **BACK** | **200 = `party_back_x`** |
| 2 | 0 | FRONT | 176 |
| 3 | **1** | **BACK** | **200** |

| element | location |
|---|---|
| authored source | `assets/world/battle/battle.json` → `"party_back_row": [1, 3]` |
| compiler validation | `tools/gen_world_assets.py:3294` — a slot outside 0–3 is a build error today |
| compiler emission | `tools/gen_world_assets.py:3588` |
| generated symbol | `build/generated/world_battle_data.inc`, segment **BTRES** |
| bank placement | **bank 6**, linked at `$A000`, mapped into window B for the whole battle |

**Consistency is by construction, not by check.** Both tables are generated
from one `back` set in one expression pair, so the rendered offset and the row
byte cannot disagree — verified against the P02 artifact. This is stronger
than the build-time agreement check 023-A.2 proposed, which is therefore
withdrawn as unnecessary.

**Mapper accessibility is demonstrated by existing code**, not assumed:
`init_enemies` (`combat.s:400, 416-433`) already reads nine bank-6 symbols
through window B inside the very invocation a row read would join. No bank
change, no far call, no mapper write.

**`CB_F_SPARE` has no inherited consumer requiring it to stay spare** —
exhaustively, one declaration and two name-only mirrors in tests. The
reassignment to `CB_F_ROW_BACK` is safe; both mirrors must be renamed in the
same change or two names denote one bit.

**Initialization contract:** ~11 bytes in `init_party`, placed **after** the
existing wholesale `sta cb_flags, x` so it cannot be clobbered. Enemies default
front row at zero cost. Formation replacement re-establishes from the table;
environment-only maintenance writes nothing and **preserves** the row.

**No escalation required.** The `.export` of `bt_party_back` is the one
remaining piece and is proposed 023-C.2 source work — it is a local label in a
generated include today.

---

## 4. EX01–EX10 qualification

`023c-evidence/R02_EX01_EX10.txt` — **10 of 10 PASS**.

| ID | result | what the oracle established |
|---|---|---|
| EX01 | PASS | nonlethal hit; target alive, stage ACTIVE, next actor published |
| EX02 | PASS | slot 4 KO'd with 5–7 living; ordinary scheduling continues |
| EX03 | PASS | **the complete ordered transition**, ten steps asserted individually |
| EX04 | PASS | final party KO via **instrumented** enemy action; hold engages |
| EX05 | PASS | playback ran to completion **after** the knockout, uninterrupted |
| EX06 | PASS | **300-frame window**: RNG, round counter, actor, witness and both HP vectors all unchanged; `do_init` refused a round 59 times drawing nothing |
| EX07 | PASS | an obsolete completion caused no duplicate retirement and no advance |
| EX08 | PASS | the inherited diagnostic exit remains permitted from the hold |
| EX09 | PASS | replacement from the hold reinitializes all four enemies and invalidates obsolete state |
| EX10 | PASS | removing the viability check is **detected by the unchanged oracle** |

**EX03 and EX04 assert the ordering, not the end state.** EX03 additionally
asserts an intermediate: after retirement the stage is **SELECT**, and only the
*next* bank-5 entry — the one carrying the D21 guard — moves it to **INIT**.
Collapsing those two frames into one assertion is what my first attempt did,
and it reported the correct ordering as a failure.

**Modelled versus inherited, kept apart.** EX08's exploration restoration
(`battle_restore`) and EX09's diagnostic activation matrix
(`cb_diag_request`) are **inherited mechanisms** and are recorded as requiring
assembled verification; the model asserts reachability, not restoration.

**EX04 uses instrumented stimuli and says so.** No enemy decision logic exists
and none was added: the resolver is side-agnostic, reading `cb_e*` through the
slot index, so injecting an enemy actor and target drives the ordinary path.

---

## 5. Independent negative-control results

`023c-evidence/R03_controls.txt` — **12 of 12 DISCRIMINATING**.

**The separation is structural, not a convention.** `controls.py` enforces it:
**A** the model imported unmodified; **B** a `patch` that only changes
behaviour; **C** a scenario returning oracle kwargs; **D** `oracle.check`,
unchanged, as the only judge; **E** this driver reporting. A mutation that
appended a violation string would be caught by `assert_no_manufacture`, which
snapshots the model's own violation list across the run — and the result would
be reported as *manufactured*, not as discrimination.

| id | mutation | invariant | discriminated by |
|---|---|---|---|
| NC-20 | dispatcher drops the `act_stage` test | pending action not bypassed | stalls at REQ, nothing committed |
| NC-21 | playback accepts any pre-READY stage | playback only after READY | HP applied with playback already run |
| NC-22 | `try_retire` drops witness, ACTED and playback-active tests | latches survive until full acceptance | latches cleared mid-playback |
| NC-23 | magnitude applied on the `AF_MISSED` path | a miss never writes HP | enemy HP fell on a miss |
| NC-24 | magnitude applied twice in one entry | exactly-once application | double the expected damage |
| NC-25 | `cb_recompose` rebuilds enemies without retiring the action | no obsolete action on a replacement | a fresh instance took damage |
| NC-26 | `bank4_request` re-enters REQ unconditionally | a pending action cannot be restarted | cost and sample accounting diverge |
| NC-27 | `validate` rewrites an unsupported kind to ATTACK | demonstration commands stay inert | ITEM dealt damage and drew RNG |
| NC-28 | `validate` bypasses the opposing-side and index checks | an attack requires opposing sides | a party member damaged an ally |
| **NC-15A** | budget reset per call **and** the stage-per-invocation return removed | **aggregate ≤ 4 raw draws** | **5 raw draws in one invocation** |
| **NC-15B** | `sample()` never completes | bounded liveness | **watchdog at 200 frames**, not a hang |
| EX10 | `both_sides_live` → always True | D21 exhaustion | a turn published while exhausted |

**NC-15B cannot hang.** The mutation suspends every sample for ever and a
**bounded watchdog** decides, not the model — §6's requirement that no control
hang indefinitely is met by construction rather than by the defective routine
agreeing to return.

Each control records all nine required fields, including **restoration of the
unmutated model** and **ordinary verification after restoration**, which passes
in all twelve.

---

## 6. Historical evidence preservation

| preserved | file |
|---|---|
| the original 023-A.2 model, driver and controls | `model_v1_023a2.py`, `driver_v1_023a2.py`, `controls_v1_023a2.py` |
| the 023-C.1 model, before D21 | `model_v2_023c1.py` |
| the original 17/17 walkthroughs | `V1_F02_walkthroughs_023a2.txt` |
| the corrected 8/8 control run | `V1_controls_corrected_8of8.txt` |
| **the first run, 6 of 8, both NOT PROVEN** | `V1_controls_first_run_6of8.txt` |
| the first-run harness | `controls_first_run_v1.py` |
| the original stopping report | `P11_gate_and_escalation.txt`, `023C1_PREFLIGHT_STOPPING_REPORT.md` |

**Original captures versus reconstruction, stated plainly.** Every `.txt` is an
original capture of the run that produced it **except**
`V1_controls_first_run_6of8.txt`, which is a **reconstruction** — the first
run's output went to a terminal and was overwritten, and
`controls_first_run_v1.py` restores the harness so the result is reproducible
rather than asserted. Its own header says so.

**No historical evidence is rewritten to imply stronger qualification than was
performed.** The 6/8 run stands as a 6/8 run; the 11-of-12 gate stands as an
11-of-12 gate.

---

## 7. The five harness errors corrected in this assignment

Recorded because each would otherwise read as a model defect, and because four
of five are the shape this project pays for repeatedly — a patch or an
expectation that never reaches the thing it names.

1. **The D21 guard was gated on `retired`** and never fired, because
   `try_retire` had already cleared `act_actor`. Moved to the publication.
2. **`drive_to_retirement` stopped one frame early**, observing a
   mid-transition state — stage SELECT with no actor. Four EX cases reported
   the correct model as failing.
3. **EX04's enemy injection was undone by `cb_sync_actor`'s enemy arm**, which
   releases the stage nibble every frame; the attack silently never resolved
   and party HP stayed at 1. The oracle was right to say so.
4. **NC-26's first mutation did not reach the defect.** It overwrote
   `act_target` but left `act_stage` alone, and `act_tseq` — built at COMMIT —
   still named the original target. *That is an architectural finding:* the
   `act_tseq` indirection already protects against a late `act_target`
   overwrite, so the IDLE guard is defence in depth for that path.
5. **NC-15A could not breach the bound by resetting the budget alone.**
   `resolve()` returns after the accuracy stage, so critical sampling lands in
   the next invocation whatever the reset does — **the bound holds by
   construction from the stage split.** Breaching it needed the return removed
   *and* a seed where accuracy completes in one draw so critical samples in the
   same invocation; the Headquarters seed `$9555C168` is exactly that, giving 5.

Two further harness errors from P02 are recorded in that file: the pinned
toolchain is not on `PATH`, so `sha256sum $(command -v ca65)` received no
argument and read stdin (the hang was `sha256sum`, not the version flag — my
first diagnosis was wrong); and `pkill -f 'ca65 --version'` matched the
replacement shell's own command line and killed it.

---

## 8. Positive baseline evidence

| item | result |
|---|---|
| configured remote | `github.com/uestraven/jrpg-engine.git`; the `nes-` prefix in the assignments names no configured remote |
| local HEAD / branch | `3d5b6bac…` on `m2f-combatant-state`, 0 changed paths |
| local `main` | `b5398d16…` |
| remote `main` (not refreshed here) | `0abfeaa1…`, a merge commit whose tree equals `3d5b6bac`'s; **preserved, not reversed** |
| accepted ancestry | `72438934…` **is** an ancestor of `3d5b6bac…`, 24 commits |
| production-input delta since R4 | **one path**: `config/engine-demo.json`, descriptive prose only — confirmed inert by the rebuild |
| **clean rebuild** | **ROM `7294e369…`, PRG `c1568ff1…`, CHR `c14cf5ea…`, 786,448 bytes — all exact** |
| pinned toolchain | ca65/ld65 **V2.18** from `$HOME/.local/cc65-2.19`, binaries hashed |
| isolation | detached throwaway worktree; the repository's `build/` and `release-m2f2-r1/` untouched |
| **inventory** | **1,437 identities**, 1,437 unique, 0 duplicates, 0 loader errors, 0 malformed, 243 classes |
| inventory SHA-256 | `c8c82a712401cfd3bb3d3f2eba4c11ba7a02a7cb28f0e606745c7377643eeacf` |

The rebuild was **not repeated** in this continuation; its artifacts, log and
hashes are carried forward and the rebuilt ROM, PRG, CHR, map and manifest are
included in `023c-evidence/r4-rebuilt/`.

**This retires a claim 023-A.1 withdrew.** 023-A §2.5 asserted the accepted
artifact was reproducible; 023-A.1 §13.4 withdrew it for want of a build. The
rebuild supplies the evidence, at `3d5b6bac` rather than at HEAD.

**No evidence is unavailable**, and no independent managerial verification is
claimed on the Manager's behalf.

---

## 9. Revised resource ledger

| resource | ceiling | analytical estimate | status |
|---|--:|---|---|
| Bank 4 | 2,908 | 2,750 + 60…110 | within |
| Bank 5 | 3,412 | 1,562 + **1,481…2,134** | **see below** |
| Bank 6 row data | **0** | **0 — D22 withdrawn** | satisfied |
| Bank 63 world code | 4,310 | 4,305 + 5 | **AT CEILING** |
| zero page / BSS / RAM / overlay / CHR | 166 / 694 / 1,628 / 235 / 0 | all +0 | unchanged |
| fixed bank | 88 authorised, 83 drawn | 78 + 5 | **5 protected, intact** |

**The 1,850-byte Bank-5 envelope is satisfiable but not comfortably.** The low
estimate fits with 369 bytes spare; **the high estimate exceeds it by 284**.
The decisive unknowns are the 8×8→16 multiply and the stage machine. D21's
amendment is **12–20 bytes** inside that envelope — `both_sides_live` already
exists and is already called at ROUND_INIT, so the amendment adds a call site
and a branch, costing ~120–180 cycles **once per turn at selection**, not per
frame.

**These are estimates, not assembled measurements.** All four protected
reservations — 53 overlay, 13 permanent RAM, 23 recovered bank-4, 5 fixed-bank
— are intact and none is drawn.

---

## 10. Explicit gate-by-gate results

`023c-evidence/R07_final_gate.txt`. **Fourteen of fourteen PASS:** repository
identity · accepted ancestry · clean R4 rebuild · regression inventory ·
architecture-model deficiencies · independent scenario assertions · model
negative controls · damage operation order · aggregate RNG bound · row source
(D22) · scratch ownership · feasibility isolation · protected resources · D21
exhaustion contract (EX01–EX10).

**Completed offline preflight is kept separate from assembled obligations.**
Fifteen assembled obligations remain for 023-C.2 (E01–E15), listed in the gate
record. **No resource or timing qualification is marked complete** — §10
forbids it before assembled execution, and none was performed.

**Branch status: `m2f3-core-action-resolution` DOES NOT EXIST.**

---

## 11. Remaining limitations

1. **Every cycle and byte figure is analytical**, and the Bank-5 high estimate
   exceeds its envelope by 284 bytes.
2. **Bank 63 is at its ceiling** — 4,305 + 5 = 4,310 exactly, with no margin
   for a second fixed-bank byte.
3. **The model is a model.** 22 scenarios, EX01–EX10 and 12 controls establish
   internal consistency of the *proposal*; nothing is assembled.
4. **`battle_restore` and `cb_diag_request` are modelled for reachability
   only** and need assembled verification.
5. **EX04 and ARC-017 rest on instrumented stimuli**, classified as such.
6. **No test was executed** — the inventory was collected by the loader.
7. **`bt_party_back` still needs an `.export`**, which is 023-C.2 work.

---

## 12. Recommendation

> **Clear the preflight gate.**

All fourteen mandatory offline requirements pass on evidence reproducible from
the five drivers in the package. No mandatory condition was bypassed; no §13
stopping condition is met. D21 is modelled and D22 is incorporated at zero
cost.

This is an **engineering recommendation**. §14 reserves clearance to the
Milestone Manager's independent inspection, and no claim of independent
managerial verification is made.

**Not performed and not authorized:** branch creation, assembled scheduler or
resolver implementation, entry into 023-C.2, production modification,
regression change, publication, integration, tags, history rewriting.

---

**023-C.1-R1 — OFFLINE PREFLIGHT CONTINUATION COMPLETE. REPOSITORY
UNMODIFIED. NO BRANCH CREATED. 023-C.2 NOT ENTERED.**
