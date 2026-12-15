# 023-C.1-R2 — Final Targeted Model and Oracle Corrections

**Assignment:** 023-C.1-R2 · **Parent:** 023-C.1-R1 · **Stage:** M2-F.3
**Authorization:** bounded offline preflight continuation
**023-C.2 clearance:** NOT GRANTED · **Production implementation:** NOT AUTHORIZED
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

Evidence: `023-c1-r2-targeted-corrections.zip`. The R1 archive
(`023-c1-final-preflight-review.zip`, SHA-256 `10907cff…`) is **retained
unchanged** and its baseline evidence is not duplicated here.

---

## 1. Executive summary

**All five findings reproduced exactly as reported, then corrected.** Nothing
was taken on trust: `probes_before.py` reproduces the three model deficiencies
against the R1 model as delivered — including the tick-23 obsolete publication
and the `anm_subject = 255` value that made the old ARC-017 assertion miss it.

| finding | reproduced | corrected |
|---|---|---|
| **ARC-015-R** ineligible actor committed | ACTED, FLED and REVIVED each reached ENTRY with `act_committed = 1` | `schedulable` + ownership; 7 cases pass |
| **ARC-016-R** retirement without SELECT release | the exact `$41` / MENU / timer-23 reproduction **retired and cleared latches** | eight-condition predicate; refused |
| **ARC-017-R** presentation survives replacement | PLAY→IDLE with **ANIM, timer 23**; published at **tick 23** | phase MENU, timer 0, `bt_adv` 0 |
| **control driver** manufactured verdicts credited | a fake violation string would have scored DISCRIMINATING | **disqualifies**, and a **self-check proves it** |
| **control driver** must-pass after restoration | proved only that the unmutated model works | must-pass now runs **with the mutation active** |

**Results after correction:** 22/22 scenarios · EX01–EX10 10/10 · **12/12
controls under the stricter verdict** · 5/5 targeted probes · harness
self-check PASS. **Fourteen of fourteen gates PASS.**

**The oracle and the scenario driver are byte-identical to R1**
(`DIFF_oracle.patch` and `DIFF_driver.patch` are empty). The corrections are
confined to the model and the control driver, so the corrected model is judged
by the *same unchanged assertions* — which is the point of the separation.

**Two corrections of my own reasoning, found by the new strictness:** NC-26's
intended-invariant key named `rng_calls` when the observable consequence is the
wrong enemy taking damage, and NC-15B's must-pass used an ordinary attack,
which a sampling-disabling mutation necessarily breaks. Both were selection
errors the stricter verdict refused to let pass.

---

## 2. ARC-015-R — complete actor eligibility

**Reproduced:** actor 0 with `ACTED`, with `FLED`, and with `REVIVED` each
reached `act_stage = ENTRY` with `act_committed = 1`. The R1 check tested
`alive(a)` and the stage nibble only.

**Corrected** — using the **inherited** contract rather than a parallel one:

```
if (cb_turn & $F0) != ST_ACTIVE:   reject "no current scheduler ownership"
if a != act_actor:                 reject "actor is not the scheduled actor"
if not schedulable(a):             reject with the specific reason
```

`schedulable` (`combat_sched.s:446`) already covers LIVE, ALIVE, FLED, ACTED
and REVIVED, so the resolver and the scheduler **cannot disagree about who may
act** — the same reasoning that put `maplib.attr_quadrant` and `tile_path` in
one place each.

**Seven cases qualified** (T01): ACTED · FLED · REVIVED · absent · knocked out
· invalid index `$FF` · no scheduler ownership. Every rejection preserves enemy
HP, party HP, `rng_calls` and turn consumption, each asserted individually.

**The enemy-placeholder path is preserved and proven so**: T01 runs a
placeholder-first order and confirms slot 4 still gets `ACTED` set. No
functional enemy attack exists; EX04's instrumented fixture is unchanged.

---

## 3. ARC-016-R — complete retirement acceptance predicate

**Reproduced exactly as specified** — stage PLAY, `act_committed` 1, actor 0,
witness 0, `cb_turn` `$41`, phase MENU, timer 23 → **retired, latches cleared,
ACTED set.** The R1 predicate refused only while the phase was ANIM.

**Corrected to eight conditions**, each refusing with its own reason:

| # | condition | why it is not redundant |
|--:|---|---|
| 1 | `act_stage == PLAY` | correct action stage |
| 2 | `act_committed != 0` | authoritative commitment |
| 3 | `0 <= act_actor < CB_MAX` | valid index before any array access |
| 4 | `act_actor != CB_EMPTY` | current action ownership |
| 5 | `bt_phase != "ANIM"` | playback not still running |
| 6 | **`bt_timer == 0`** | **playback actually completed** — the reproduction had 23 |
| 7 | **`(cb_turn & $F0) == ST_SELECT`** | **the legitimate SELECT release** — the condition R1 lacked entirely |
| 8 | `CB_F_ACTED` clear | not already consumed |

> **A matching witness and a non-ANIM phase are not legitimate completion.**
> The SELECT release is what bank 4 publishes when playback actually ends;
> without it the scheduler never asked for the turn to be consumed.

**No new persistent state.** All eight read fields that already exist.

---

## 4. ARC-017-R — presentation invalidation

**Reproduced:** before replacement PLAY / ANIM / timer 24; after replacement
**IDLE / ANIM / timer 24**; at **tick 23** the obsolete playback published
`anm_subject := 255` and moved the stage nibble to SELECT.

**And the R1 assertion missed it for the reason given**: it tested
`anm_subject != CB_EMPTY`, and because `act_actor` had already been cleared to
`CB_EMPTY`, the obsolete publication wrote **exactly the value the check
treated as clean**. A check that cannot distinguish "nothing happened" from
"the wrong thing happened, writing the same byte" is not an oracle.

**Corrected:** `cb_recompose` now also sets `bt_phase := MENU`,
`bt_timer := 0`, `bt_adv := 0`.

**Qualified for both paths and beyond the original duration** — T03 (formation
replacement) and T04 (battle exit) each observe **60 ticks**, well past the
24-frame playback, asserting: inactive animation · reset timer · no obsolete
completion · no unauthorized stage transition · no stale gameplay mutation ·
valid reinitialized ownership. **NC-25 is the isolated mutation** that removes
invalidation, and the unchanged oracle detects it.

---

## 5. Negative-control driver corrections

**Deficiency 1 — manufactured verdicts were credited.** R1 *appended*
`"mutation manufactured its own verdict"` to `fails`, and the verdict accepted
any non-empty list. A mutation that introduced no defect and only wrote a
violation string would have scored **DISCRIMINATING**.

Corrected two ways. A manufactured verdict now **disqualifies** the control,
and discrimination additionally requires the **intended** invariant to be the
one that failed — `intended_key` is a substring the failure text must carry,
so an unrelated oracle failure cannot be credited.

**The harness self-check proves it.** `SELF-CHECK MANUFACTURED VERDICT`
mutates `validate` to append a string and change nothing else:

```
  6. INTENDED ASSERTION FAILURE  NONE -- NOT DISCRIMINATING
  *** DISQUALIFIED: the mutation manufactured a verdict:
      ['P-FAKE: I declare myself discriminating']
  => *** NOT PROVEN
  SELF-CHECK RESULT: PASS -- the harness refused to credit it
```

It is excluded from the tally and is **expected** to report NOT PROVEN.

**Deficiency 2 — must-pass ran after restoration**, proving only that the
unmutated model works, which step 9 already establishes. It now runs **with the
mutation active**, in the mandated order: 0 ordinary scenario verified → 1
mutation activated → 2 oracle executed → 3 intended invariant required → 4
must-pass with the mutation active → 5 restore → 6 verify restoration.

**Genuinely unaffected must-pass cases, selected per mutation.** `MP_NO_RNG` is
new: DEFEND resolves inside VALIDATE and consumes **no** combat RNG, so a
sampling-disabling mutation cannot touch it. NC-15B used an ordinary attack and
the ordinary attack correctly failed — **a must-pass selection error, not a
control defect.**

**12 of 12 discriminating** under the stricter verdict
(`R2_controls.txt`), each recording all nine required fields.

---

## 6. Targeted probes

`R2_probes.txt` — **5 of 5 PASS**.

| id | subject | result |
|---|---|---|
| T01 | ineligible actor commitment, 7 cases + placeholder preservation | PASS |
| T02 | matching stale witness without SELECT release | PASS — refused, latches retained, no turn consumed |
| T03 | obsolete presentation after formation replacement, 60 ticks | PASS |
| T04 | obsolete presentation after battle exit, 60 ticks | PASS |
| T05 | **strengthened EX07** | PASS — see below |

**T05 found something and answered it by reachability rather than assumption.**
An *injected* stranded state — stage PLAY, `act_committed` 1, no armed playback
— **does not recover**: measured, 120 frames later it is still PLAY/1. The
question §6 actually asks is whether a stale completion can *produce* it, so
the probe establishes reachability:

> **Every legitimate PLAY entry observed: `[('ANIM', 24)]`.** PLAY is entered
> only by `bank4_playback_start`, which requires READY and arms the phase and
> timer; playback then always ends with the SELECT release the corrected
> predicate requires. **The stranded shape is injection-only.** Being refused
> for ever is the safe behaviour, and no legitimate action can land there.

**Recorded as a limitation, not a defect:** if a future producer can publish
PLAY without arming playback, this becomes reachable and needs a recovery path.

**D21's safe-hold direction is preserved** — EX01–EX10 re-run unchanged, 10/10.

---

## 7. Resource ledger reconciliation

**The R1 summary figure was stale and is withdrawn.** It carried 023-A.2's
1,280–1,790 forward while the R05 breakdown had added the D21 check, row
initialization and DEFEND expiry (31–54 bytes) *and* re-estimated the resolver
core upward. The two came from different component lists at different times and
were never reconciled. **The detailed breakdown is authoritative.**

**The ordinary-attack specialization is material.** With the ratified power of
16/16, step 1 of the pipeline is the identity:

```
(ATK * 16) >> 4  ==  ATK        for every ATK in 0..255
```

**The authorized ordinary physical attack needs no multiply at all** — step 1
is a single `lda cb_eatk, x`. A generalized 8×8→16 multiply is needed only by an
ability whose power is not 16, and D10 authorizes no ability records. 023-A.2
§18.2 called the multiply "unavoidable because power is a sixteenths
multiplier" — true in general, **false for the only power that is ratified.**
The healing primitive takes a magnitude (D4), so it needs no multiply either.

| | with a generalized multiply | **specialized** |
|---|--:|--:|
| Bank-5 growth estimate | 1,509 – 2,184 | **1,359 – 1,974** |
| against the 1,850 ceiling | low fits (341 spare); **high exceeds by 334** | low fits (491 spare); **high exceeds by 124** |

The specialization removes 150–210 bytes and cuts the worst-case overrun from
334 to 124, **but does not by itself bring the high estimate inside the
ceiling.** The remaining pressure is the resolver core and the stage machine —
the two least certain components, and exactly what an assembled measurement
would settle.

**The three corrections cost 28–50 bytes** (ARC-015-R 6–12, ARC-016-R 14–24,
ARC-017-R 8–14), recorded rather than absorbed silently.

**No resource expansion is requested.** All four protected reservations — 53
overlay, 13 permanent RAM, 23 recovered bank-4, 5 fixed-bank — are intact.

---

## 8. Exact differences from R1

| file | diff | change |
|---|--:|---|
| `lifecycle_model.py` | **86 lines** | ARC-015-R, ARC-016-R, ARC-017-R |
| `controls.py` | **265 lines** | the verdict restructure, the self-check, the key and must-pass corrections |
| `oracle.py` | **0 lines** | **unchanged** |
| `driver.py` | **0 lines** | **unchanged** |

Patches: `DIFF_lifecycle_model.patch`, `DIFF_controls.patch`,
`DIFF_oracle.patch`, `DIFF_driver.patch`. The R1 originals are retained as
`model_r1.py`, `controls_r1.py`, `driver_r1.py`.

**The oracle being unchanged matters.** The corrected model is judged by the
same assertions that judged the uncorrected one, so the improvement is in the
model and not in a relaxed expectation.

---

## 9. Updated gate disposition

`R2_gate.txt` — **fourteen of fourteen PASS.** Two gates are re-established on
R2 evidence (architecture-model deficiencies; model negative controls) and one
on the R2 ledger (protected resources). **Every other gate's R1 evidence is
unchanged and was not re-run** — in particular the clean R4 rebuild was not
repeated, as §1 directs.

Assembled obligations E01–E15 are unchanged and remain 023-C.2 work. **No
resource or timing qualification is marked complete.**

---

## 10. Remaining limitations

1. **Every byte figure is analytical**, and the high Bank-5 estimate still
   exceeds its ceiling by 124 bytes even specialized.
2. **Bank 63 is exactly at its ceiling**, 4,305 + 5 = 4,310.
3. **The model is a model** — nothing is assembled.
4. **The injection-only stranded state** (§6) is a recorded limitation.
5. **`battle_restore` and `cb_diag_request`** remain modelled for reachability
   only.
6. **T01's ownership case and EX04** use instrumented stimuli, identified as
   such at their site.
7. **`bt_party_back` still needs an `.export`** — 023-C.2 work.

---

## 11. Boundary compliance

**Not performed:** no branch created, no production source modified, no
assembled feasibility entered, no accepted artifact, regression assertion,
repository reference or tag changed, no publication, no integration, no history
rewriting. **No build and no test execution in this assignment.**

**Repository:** unmodified, 0 changed paths, HEAD
`3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`, branch
`m2f3-core-action-resolution` **does not exist**.

All original and corrected evidence is retained, including the reproductions of
the five findings and every unsuccessful attempt described in §1 and §5.

---

**023-C.1-R2 — TARGETED CORRECTIONS COMPLETE. 14 OF 14 GATES PASS.
023-C.2 AWAITS INDEPENDENT CLEARANCE.**
