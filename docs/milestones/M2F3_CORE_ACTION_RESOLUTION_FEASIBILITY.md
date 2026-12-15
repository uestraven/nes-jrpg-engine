# 023-C — Final Core Action Resolution Feasibility Report

**Assignment:** 023-C, Final Feasibility Completion · **Stage:** M2-F.3
**Branch:** `m2f3-core-action-resolution` · **Branch point:** `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`
**Production implementation:** NOT AUTHORIZED · **This is not a production candidate**
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

This supersedes the interim `023C_FEASIBILITY_REPORT.md`. Where the two differ,
this one is correct and §12 says why.

---

## 1. Executive summary

**A functional core action resolver is assembled, runs on the artifact, and is
reachable by authentic controller input.** A (ATTACK) then A (confirm) commits
an action, samples accuracy and criticality, computes damage through the
ratified pipeline, applies it exactly once, reports the outcome on the existing
message line, plays back, and retires. DEFEND sets its flag and consumes **no**
combat RNG. A request the predicate refuses consumes no turn and now says so.

**Every outstanding obligation in the interim report's §13 is closed**, and
three are closed as *negative* results with the reason measured rather than as
passes. **The gate reports zero failures on run 5** — 1,437 of 1,437, zero skips —
after a **pre-existing** stale oracle and the missing fixture-currency
dependency behind it were corrected under Headquarters approval on a separate
branch. Runs 1–4 did not pass, and §6 records why each one failed rather than
citing only the run that worked.

| obligation | state |
|---|---|
| F04 — the five unrun EX cases | **closed: 10 of 10 assembled EX cases PASS** |
| F06 — the complete emulated regression | **closed: PASS 1,437/1,437 on run 5**, §6 |
| F07 — the nine unproven control families | **closed: 11 of 12 DISCRIMINATING, 1 masked with the cause measured** |
| F08 — execution, mapper, deadlines, NMI | **closed: §8** |
| F01 — the stale rejection message | **closed: fixed, and the rendered-pixel oracle was vacuous and is corrected** |
| bank-5 message-line ownership | **not reconciled; exception request APPROVED 2026-12-15**, §10 |

**Resource ceilings, measured from the built map files:**

| resource | production | fixture | growth | authorised |
|---|--:|--:|--:|---|
| Bank 4 (`BANK04`) | 2,750 | **2,841** | **+91** | ceiling 2,908 — 67 free |
| Bank 5 (`BANK05`) | 1,562 | **2,809** | **+1,247** | of 1,850 — 603 free |
| Bank 6 (`BTRES`) | 3,417 | 3,417 | **+0** | 0 authorised, 0 taken |
| Bank 63 (`CODE`+`WORLD2`+`WORLDRO2`) | 4,241 | 4,246 | **+5** | exactly D18 |
| CHR | `c14cf5ea…` | `c14cf5ea…` | **identical** | 0 growth |
| permanent RAM | — | — | **0 new bytes** | the model is 235 bytes of `=` aliases over the M2-E overlay |

The interim report recorded bank 4 at +81; the measured figure is **+91**. The
earlier number predated the F01 commit, which added the READY→playback trigger.

**The ordinary production configuration still reproduces the accepted R4 ROM
`7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` byte for
byte.** Every change in this work is behind `.ifdef ::RESOLVER_FEASIBILITY`.

**Water-vblank margin: 109 cycles**, 1,308 rendering-enabled writes, **0 outside
vblank**. Above the mandatory 100, so no stopping condition — but **eroded from
112**, and §9 still treats that as this report's most consequential finding.

---

## 2. What is qualified, by evidence

| item | result | evidence |
|---|---|---|
| F01 presentation | outcome on the message line at **zero bank-4 cost**; rejection says `NO TARGET` | `F01_visual.txt` |
| F02 target translation | all four formation indices map to slots 4–7; committed identity holds; **0 failures** | `F02_target_driver.txt` |
| F03 smoke | `DEFEATED`, retires, restores `CHOOSE A COMMAND`; DEFEND shows `DEFENDING` | `F03_smoke_driver.txt` |
| F04 EX cases | **10 of 10 PASS** on the assembled artifact | `F04_ex_assembled.txt` |
| F05 arithmetic | **14 of 14 PASS** against independent references, re-verified on the current build | `F05_arithmetic.txt` |
| F06 regression | **PASS — 1,437/1,437, zero skips** (run 5, after the approved fixture-currency correction) | `F06_gate.txt`, `F14_overlay_ownership_stale.txt` |
| F07 controls | **12 controls, 11 DISCRIMINATING, 1 masked** | `F07_sweep.txt`, `F07_sweep_a08.txt`, `F11_invalidate_mask.txt` |
| F08 resources, stack, queue, far-call, water | all within contract | `F08_*.txt` |
| F13 control anchors | **12 of 12 patches still apply, 0 stale** | `F13_control_anchors.txt` |
| F15 mapper writes (EX12) | **694 writes, every one from `mmc3_set_bank`, 0 bypassing** | `F15_mapper_writes.txt` |
| F16 scene calls (EX11) | **37 of 240 iterations make TWO far calls** — EX11 not met | `F16_scene_calls.txt` |
| F10 ownership | bank-5 writes **row 20 only**; 0 attribute, 0 palette, 0 OAM; 0 refusals | `F10_ownership.txt` |
| F12 execution | **0 missed deadlines**; worst resolver invocation 1,491 cycles | `F12_execution.txt` |
| F09 identity | production ROM byte-identical; determinism re-validated | `F09_artifact_identity.txt` |

---

## 3. F04 — the assembled EX cases, 10 of 10

| id | established |
|---|---|
| EX01 | nonlethal hit; target alive; the scheduler publishes the next actor |
| EX02 | KO with slots 5–7 living; scheduling continues |
| EX03 | the complete ordered transition — lethal applied, KO, retirement, safe hold — then 120 frames with no actionable actor and no initiative RNG |
| EX04 | final party KO (**instrumented**); the hold engages; 0 RNG in 120 frames |
| EX05 | playback ran to completion **after** the knockout: KO at frame 3, 31 frames of playback, playback ended at 34, retirement at 35 — the ordering, not the end state |
| EX06 | 300 frames of hold with `rng_calls` and `cb_turn` unmoved and no latch set |
| EX07 | an obsolete completion retired nothing and advanced nothing: the cursor stayed at 1 and drew 0 further samples |
| EX08 | the inherited diagnostic exit is still permitted from the hold |
| EX09 | formation replacement reinitializes every live enemy slot and invalidates the action state |
| EX10 | **cross-reference only** — "viability removal is detected by the unchanged oracle" is NC-A09, and restating it as an independent PASS would report the same evidence twice |

**Three of these cases were wrong before they were right, and the corrections
matter more than the passes.** EX01 asserted "nonlethal" without pinning the
target: the authored enemy carries 18 HP and an ordinary hit calculates 18–19,
so lethality turned on the critical roll, which turns on the generator state at
entry, which moves whenever code size shifts boot timing. **It reported a
knockout the moment the resolver grew by 40 bytes, with nothing about the
resolution changed.** EX04 and EX08 injected the opposing side's destruction
while an actor was already published and then counted 120 frames of that same
actor as publications made during the hold — `cb_turn` sat at ACTIVE
throughout, which is the machine correctly finishing a turn it had already
started. **D21's guard lives in `do_select`; the hold engages at the next
selection, not retroactively.**

---

**The smoke test's message changed from `HIT 1` to `DEFEATED`, and nothing
about the resolution did.** The demonstration enemy carries 18 HP and an
ordinary hit calculates 18-19, so whether the smoke attack kills depends on the
critical roll, which depends on the generator state at entry, which moves when
code size shifts boot timing. It is the same sensitivity EX01 was failing on
(§3) and it is a property of the authored statistics, not of the pipeline. The
smoke test asserts the outcome is reported, retired and restored -- not which
outcome it is.

## 4. F05 — arithmetic, 14 of 14

Unchanged from the interim report and still the sharpest result in the package:
the X-reload defect it exposed (`do_acc`, `do_crit` and `damage` all reading
`cb_*[garbage]`) was invisible to the end-to-end smoke test, because a garbage
ATK floored to 0 and the minimum-damage rule produced 1 — a plausible magnitude
against the demonstration roster. Only injected statistics compared against an
independent reference could see it.

---

## 5. F07 — the negative-control sweep

**12 controls. 11 DISCRIMINATING. 1 masked, with the cause measured.**
NC-A01 was run and reported separately in the interim report; the F07
sweep driver covers NC-A02 through NC-A12.

| control | verdict | what the mutation does |
|---|---|---|
| NC-A01 raw target | DISCRIMINATING | publishes `bt_target` untranslated |
| NC-A02 double apply | DISCRIMINATING | applies HP twice per entry |
| NC-A03 miss applies | DISCRIMINATING | a miss no longer short-circuits the pipeline or the HP write |
| NC-A04 no SELECT release | DISCRIMINATING | drops the release condition from the acceptance predicate |
| NC-A05 no eligibility | DISCRIMINATING | lets an ACTED actor commit |
| NC-A06 no presentation invalidation | **MASKED** | removes `cb_invalidate`'s three presentation writes |
| NC-A07 playback early | DISCRIMINATING | starts playback at any stage |
| NC-A08 duplicate request | DISCRIMINATING | lets a pending action be overwritten |
| NC-A09 no viability | DISCRIMINATING | removes the D21 exhausted-side guard |
| NC-A10 DEFEND late expiry | DISCRIMINATING | expires DEFEND after the turn rather than on the visit |
| NC-A11 unsupported as attack | DISCRIMINATING | resolves MAGIC/SKILL/ITEM/FLEE as an attack |
| NC-A12 cost twice | DISCRIMINATING | drops the `act_cost_paid` latch test |

### 5.1 The first sweep said 3; the second said 2; this one says 10

**This is the most important methodological result in the package, and it is a
record of being wrong twice.** The first sweep reported 3 discriminating and 8
not proven. I diagnosed one shared cause — "the probes sample after retirement,
which clears `act_flags`" — applied one shared correction, and the result got
**worse**: 2 discriminating, with NC-A09 regressing from DISCRIMINATING to NOT
PROVEN. A single explanation for eight failures was the error.

Read individually, the nine had **six different causes**, and only one of them
was anything like the original diagnosis:

1. **An inert mutation.** NC-A03 dropped `AF_MISSED` from the HP-write guard
   alone — but `do_acc`'s miss branch zeroes the magnitude and jumps to APPLY,
   so what reached the HP path was a write of **zero**. The patch, not the
   oracle, was at fault.
2. **A masking condition.** NC-A04: at PLAY the phase is ANIM, which
   `do_retire` refuses on *before* it reaches the SELECT test, so dropping the
   SELECT requirement changed nothing. The eight conditions are not
   independent.
3. **A sampling window outside the defect's lifetime.** NC-A09's ordinary build
   legitimately publishes an actor while a side is already exhausted — the
   action that *caused* the exhaustion is still in flight. Observing from the
   moment HP reached zero counted 21 violations on a correct build. NC-A06 had
   the opposite version of the same problem: a resolution takes ~5 frames and a
   recomposition ~240, so the action was always over before the formation
   changed.
4. **A harness that stood still.** NC-A10 waited 200 idle frames for DEFEND to
   expire at a **parked SELECT cursor**; the cursor only advances as turns
   complete, and nothing was completing them.
5. **A path with no producer.** NC-A11 chose ITEM, and `bt_command_press` sends
   ITEM and FLEE straight to `bt_begin_anim` — no request is ever published, so
   the resolver's `k_inert` arm is unreachable by them. MAGIC, through the
   submenu, does reach it.
6. **An oracle reading the wrong variable, three times over.** NC-A08 asked
   whether `act_target` moved (a duplicate press republishes the same target,
   so it does not), then whether the stage went *below* where it started (a
   restart re-advances, so 4 against a prior 3 is not a regression), then
   whether `act_stage` ever read REQ (the same main-loop pass advances past
   it). And NC-A12 compared the **target's** HP loss against the calculated
   magnitude, when the cost is paid by the **payer**.

**Two of the twelve could only be made to say anything by changing what is
measured, not how.** NC-A07's invariant — "playback begins only after
`ACT_STAGE_READY`" — is not observable at a frame boundary at all: bank 5
publishes READY and `bt_update` converts it to PLAY in the same main-loop pass,
so a sampler sees 5 → 7 and never 6. It is qualified by **effect**: `do_apply`
raises `AF_APPLIED` immediately before publishing READY, so on a correct build
the flag is always set by the time playback starts. NC-A08 is qualified the
same way: a single-target attack draws **exactly two** samples between
commitment and retirement — accuracy once, criticality once, measured — and a
restarted action drew three.

**And NC-A12 needed a fixture change, because the invariant was unobservable by
construction.** Every authorized action is zero-cost, so dropping the
`act_cost_paid` test changes no HP. The fixture now reads the HP cost from
`cmb_prod+3` — overlay-ledger spare, written by nothing, established at zero by
`cb_initialize` — so a probe can establish a real cost at **zero new RAM and no
new symbol**, and the oracle measures the payer's HP falling by exactly the cost.

### 5.2 NC-A06 is masked, and that is a result about the code

`break_resolve_no_presentation_invalidation.py` removes `cb_invalidate`'s
writes to `bt_timer`, `bt_adv` and `bt_phase` — and nothing else; the action
latches are still cleared. Two measurements settle it:

* **On this build**, sentinels poked into all three bytes are **restored** by a
  formation replacement, so something on that path writes all three
  unconditionally (`F11_invalidate_mask.txt`).
* **On the mutated build**, where `cb_invalidate` writes none of them, the same
  three bytes still read MENU/0/0 after a replacement (`F07_sweep.txt`).

Together those mean the writer is not `cb_invalidate`. `battle_init_state`
writes all three (`battle_entry.s`) and `cb_entry` calls `cb_recompose` before
it (`combat_sched.s:100`) — **named from the source, not from an observed
write**, and the distinction is deliberate. So the presentation half of
`cb_invalidate` is **defence in depth on this path**: correct, cheap, and
unobservable. It is not a missing test and not a weak oracle.

Three attempts at an instruction-level attribution failed, and the third is
worth keeping: **a rewrite of the measurement tool sliced out
`s.enter_battle()` along with the watch it was replacing**, so three runs
measured a session sitting in exploration — where B+SELECT cycles the *map* and
`cb_invalidate` is never called. The tool reported "nothing is established",
which was true; it did not report that it had never looked.

---

## 6. F06 — the complete emulated regression

**RUN 1 — before this assignment's source changes.** `make test-parallel`,
the full protected inventory:

* **1,437 expected / 1,437 executed / 1,437 passed**
* **0 failed, 0 errored, 0 skipped**, inventory reconciled as set algebra
* ROM `7294e369…` unchanged across the run
* wall clock 1,929.8 s, 4 workers, parallel efficiency 0.89

**RUN 2 — after them. FAIL, 1,436 of 1,437.** The single failure was
`HostDiagnosticRomUnchanged.test_only_the_embedded_build_identifier_differs`:
`make validate` had rebuilt the diagnostic ROM from a working tree with
uncommitted changes, so the embedded identifier read `0B118C4+` and the `+`
failed a 7–8 hex-character check. **The fix was to commit, not to change code**
(`c275c6f`), and the test passes on the committed tree. Run 1 had passed this
only because its diagnostic ROM predated the edits and was never rebuilt — so
**run 1 was never a valid qualification run either.**

**RUN 3 — on the committed tree. FAIL, 1,436 of 1,437**, 0 errored, 0 skipped,
inventory reconciled, production ROM `7294e369…` unchanged, wall clock 1,741 s.
The single failure is
`EmulatedOverlayOwnershipWindow.test_no_exploration_write_lands_in_the_overlay_during_a_battle`,
and it is **pre-existing**:

* Reproduced **serially** before being believed, per the parallel-path rule.
* The overlay fixture built at the branch point `3d5b6bac` in an isolated
  worktree is **byte-identical** (`ed8b56bb…`) to the one in `build/`, so **no
  change on this branch caused it** — everything here is behind
  `.ifdef ::RESOLVER_FEASIBILITY`, which that fixture does not define.
* The offending writers are `$8257` writing **`act_actor`** and `$825A`
  writing **`anm_subject`** — the bank-5 scheduler publishing the actor. Both
  are M2-F.1 `=` aliases *inside* the overlay. They are written **by the
  owning side**, and the test's own name and docstring say "no EXPLORATION
  write", so its **intent still holds**; its oracle does not. A ±512-byte
  window around a fixed-bank symbol cannot express "or any code in the battle
  bank", and since every switchable bank is linked at `$8000`, an address
  alone never could.
* **It passed in runs 1 and 2 because the artifact was stale.** `build/
  jrpg-overlay-fixture.nes` had not been rebuilt since before the branch
  point; `make all` — run to clear the dirty-tree identifier — rebuilt it.
  **A stale artifact is not a passing test.**

**The test was not changed on this branch.** The available correction is
*stricter* — attribute each writing PC by the bank mapped in window A, as §7
does — but editing a protected gate test during a feasibility assignment is a
Headquarters disposition, not an ordinary defect to resolve independently.
023-C forbids weakening a regression and this report will not quietly route
around one.

**DISPOSITION: Headquarters approved the correction on 2026-12-15**, and it was
made on a SEPARATE branch, `gate-fixture-currency`, so that it is not a
tail-end edit to a feasibility branch:

* **The root cause was not the oracle.** No gate target depended on
  `test-fixtures` — `test`, `test-quick` and `test-parallel` all depended on
  `build` alone, and the seven test-only fixtures are built only by
  `test-fixtures`, which only `all` invoked. A session raises `SkipTest` when a
  fixture artifact is MISSING and a gate reports zero skips, so the project was
  protected against an absent fixture and **not at all against a stale one**.
  All three tiers now depend on it and `HostRunTiers` asserts the dependency.
* **The oracle now attributes by bank**, and the probe's extent comes from its
  own first and last symbols rather than a window around one of them — a first
  draft of the correction carried the ±512-byte fudge into the fixed-bank arm,
  which would have accepted `battle_init_state` at `$EFB2`.
* **It is stricter, and that is measured.**
  `tools/break_overlay_foreign_writer.py` has a fixed-bank non-owner write the
  overlay during a battle; the writer lands at **`$EEDA`**, *inside* the old
  `$EE25`–`$F025` window, so **the original oracle would have passed it** and
  the corrected one fails. Registered in `run_overlay_controls.py`.

**RUN 4 — on `gate-fixture-currency`. FAIL, 1,434 of 1,437.** The overlay
ownership test **passed**, so the correction and the fixture dependency both
hold under the gate. The three failures were `HostGateTargets` ×2 and
`HostGateOrchestratorEndToEnd` ×1, which pin the Makefile with `^test: build\n`
and `^test-parallel: build\n` — the same literal-recipe shape that had already
broken `HostRunTiers`. **I fixed one and did not sweep the suite for the
others**, so the gate spent 32 minutes reporting what
`grep -rn ': build' tests/` says in a second. Fixed at `2a93462`; all eight
host modules and the overlay suite pass serially in about two minutes.

**RUN 5 — on `2a93462`. PASS.**

* **1,437 expected / 1,437 executed / 1,437 passed**
* **0 failed, 0 errored, 0 skipped**, inventory reconciled as set algebra
* ROM `7294e369…` unchanged
* wall clock 1,631.6 s, 4 workers, parallel efficiency 0.90

**This is the first valid qualification run of the five**, and the first on a
tree whose fixtures are provably current — the `test-fixtures` dependency
rebuilds them as a prerequisite rather than leaving them to whatever `all` last
produced.

**Its tree is not the feasibility branch**, and that is stated rather than
glossed: `gate-fixture-currency` was branched off `c275c6f`, so it carries the
whole 023-C change *plus* the two test-infrastructure corrections above. A
separate run on `c275c6f` would only re-demonstrate the pre-existing failure
that run 3 already diagnosed.

**Four of the five runs did not earn their time**, and the record is kept
because the pattern is the point: run 1 was invalid on its face (stale
diagnostic ROM *and* stale overlay fixture), run 2 failed on a dirty-tree build
identifier, run 4 failed on three tests I broke and did not sweep for. Only run
3 found something I could not have found faster another way. The project's own
rule — iterate with `test-quick`, gate once — is the right one, and the
two-minute serial sweep of the eight host modules is what makes it work. I ran
that sweep only after run 4 told me to.

**So the gate does not report zero failures, and nothing here claims it does.**
`F14_overlay_ownership_stale.txt` carries the full diagnosis;
`F06_gate.txt` carries all three runs.

---

## 7. F10 — what the presentation actually touches

Every queued command decoded from `ppu_queue` **at NMI entry** and attributed to
the bank mapped in **window A** at the moment of the call:

| | commands | queue bytes | nametable rows |
|---|--:|--:|---|
| bank 4 (battle scene) | 6 | 66 | 23–28, its own command column |
| bank 5 (resolver) | **4** | **25** | **20 only** |

**0** attribute bytes, **0** palette bytes, **0** writes to any other
nametable, **0** OAM writes. `wtext_refused` 0, `wtext_bad` 0, `str_overflow`
0. Peak `ppubuf_len` asked of the handler: **66 of 84** — bank 4's menu column.
**Frames queueing from both banks: 0.**

That last figure matters beyond capacity: the menu column is 66 bytes and the
outcome line up to 25, which is **91 against an 84-byte budget**, so if the two
ever shared a frame `stream_queue_bytes` would refuse one **whole** and it would
simply not appear. They do not — but that is an observation about this
fixture's frame scheduling, **not a structural guarantee**, and it is the thing
to re-measure if either side's per-frame write policy changes.

Two versions of this measurement were wrong before it was right. The first
**enumerated** the queue without attributing it and reported seven nametable
rows — six of them bank 4's menu. The second hooked only `stream_queue_bytes`
and missed `wtext_clear`'s own `queue_write_fill` path, understating bank 5 at
2 commands and 15 bytes.

---

## 8. F08 / F12 — execution, mapper, deadlines, NMI

Instruction-level on the assembled artifact, across a complete authentic action
and 95 frames:

| measurement | result |
|---|---|
| frame totals | min 26,209 · median 29,781 · max 29,784 |
| totals above 29,781 | 31, **largest overshoot 3 cycles** — the straddling instruction, not a missed deadline |
| **`missed_count`** (the engine's own oracle) | **0 → 0, delta 0** |
| `cb_resolve` per invocation | 36 invocations, min/median **61**, **max 1,491** cycles |
| `cb_outcome_msg` per invocation | 1 invocation, **1,319** cycles |
| window-A bank at frame boundaries | **{0, 4}** — resource bank and battle bank only; bank 5 is entered and left within a frame |
| `far_call` per frame | min 1, median 1, **max 2**; deepest nesting **1** |
| NMI duration (whole handler) | 1,274 – 2,324 cycles |
| battle stack high-water | **23 bytes of 256** over 347,261 instructions |
| queue occupancy | max **48 of 84**, 0 refusals |
| water-vblank margin | **109 cycles**, 1,308 writes, **0 outside vblank** |

**The resolver and presentation figures do not add.** `cb_outcome_msg` is
tail-called from the resolver's READY path, so its 1,319 cycles are *inside* the
worst `cb_resolve` invocation; 1,491 is the figure to charge, and the 172-cycle
difference is the apply stage's own work.

The NMI figure is the **whole handler** and overstates the vblank cost by about
610 cycles — `input_poll`, `apu_tick` and the frame counters run after the last
PPU register write and touch no PPU register.

---

## 9. The timing finding, unchanged and still the headline

The water-vblank margin is **109 cycles**, down from 112 at M2-F.1. It is above
the mandatory escalation threshold of 100, so this is not a stopping condition.
It is reported first among the risks anyway: the margin is a **sampled
minimum, not an allowance**, it has now moved twice, and a future NMI workload —
a sound driver above all — has about 109 cycles before the MMC3 R0 write leaves
vblank. Re-measure after any change that moves bank 62 or 63 code.

---

## 10. The bank-5 ownership deviation — NOT reconciled

023-C §17 assigns the message line to bank 4. 209 bytes of outcome
presentation are in **bank 5**. Reconciliation was attempted and is refused by
arithmetic, not by preference: the block is 209 bytes, bank 4 has **67** free,
bank 6 growth is authorized at **0**, and bank 63 has **5**. The one close
option — reusing bank 4's inherited `bt_message` machinery — needs **59 bytes of
bank 6** for six strings and their pointers, plus roughly **75 bytes of bank 4**
for the selection ladder and the numeric field, against 67 free.

**One focused architectural exception request was submitted and is APPROVED**
(2026-12-15), `023C_OWNERSHIP_EXCEPTION_REQUEST.md`: Headquarters granted
bank-5 ownership under the five measured guarantees, in preference to 59 bytes
of bank-6 growth. The deviation is now **recorded rather than outstanding**.
§17's ownership map stands for every other responsibility, and **G5 is a
condition rather than an observation** — it rests on bank 4 and bank 5 never
queueing in the same frame, measured 0, which is a property of this fixture's
frame scheduling and must be re-measured if either side's per-frame write
policy changes.

---

## 11. Defects found, and what found each

**Every defect in this work was found by a measurement, and not one by reading
the code.** Grouped by kind, because the kinds recur:

| kind | instances |
|---|---|
| **a register not reloaded** | `do_acc`, `do_crit` and `damage` all read `cb_*[garbage]`; damage was always 1, which the smoke test could not distinguish from a plausible result. Found by F05's independent reference |
| **an ABI guessed instead of read** | `wtext_dec` takes its value in `tmp4`/`tmp5`; the line read `HIT 0128` for a magnitude of 1. Found by the nametable oracle |
| **an index that is not a slot** | `bt_target` is a formation index; publishing it raw named party slot 0. Found by the resolver's own same-side check |
| **a gate with no caller on the right side** | `bt_begin_anim` gated on READY, but its only caller ran before validation, so playback never started |
| **a test measuring the wrong thing** | the F01 rendered-pixel oracle iterated a dict's `(x, y)` keys and reported **225 distinct "palette values"** — a palette value is `$00-$3F`, so the figure was arithmetically impossible and the check could not have failed on any build. The F07 probes, six distinct causes, §5.1. EX01's luck-dependent lethality. EX04/EX08 counting an in-flight actor as a hold-time publication |
| **a document naming a test that does not exist** | **FOUR of them in 023-A**, one carrying the bank-5 placement argument, three in the coverage matrix, two with file-and-line citations that were themselves correct — so the line numbers were read and the class names were not. **`HostDocumentedTestsExist` found it the moment the documents entered the repository, and an evidence archive never would have** — which is an argument for committing a report rather than delivering it as a zip |
| **a report describing a limitation the toolkit did not have** | EX12 was reported partial on the grounds that effective addresses are not exposed. `nes.cpu_write` is hookable and was already being used that way elsewhere in the suite. The fix was 40 lines and the gap was never real |
| **a measurement tool measuring itself** | F10 enumerating the queue instead of attributing it, then hooking one of two queue entry points. F11 losing `s.enter_battle()` in a rewrite and measuring exploration three times |
| **a shared diagnosis applied to nine symptoms** | §5.1 — it made the sweep worse, and that is recorded rather than smoothed over |

Three traps this project had already recorded were hit again and cost time
anyway: `ppubuf_len` at a frame boundary is always zero; a sentinel can break
the mechanism it measures (an invalid `bt_phase` blocked the very gesture the
test needed); and a fixed frame or instruction count is not a button press.

---

## 12. Where this report corrects the interim one

| interim claim | corrected |
|---|---|
| bank 4 growth **+81** | **+91** — the earlier figure predated the F01 commit |
| bank 5 growth **+1,207** | **+1,247** |
| "820 of 1,437 identities executed, 617 not run" | **1,437 of 1,437 executed, zero skips; 1,436 passing** |
| F04 "5 of 5 PASS", five cases not run | **10 of 10 PASS** |
| F07 "one assembled control" | **11 controls, 10 discriminating** |
| F01 "225 distinct palette values on the line" | the oracle measured **coordinates**; the line holds **2** distinct palette values |
| F01 "each consecutive turn returns to the prompt between" | true of a **resolved** action only; a rejection runs no playback and `NO TARGET` stands until the next action |
| 023-A cited a `Host`-prefixed `…NoPartyWrites` class at `test_host_world.py:5168` | **that class does not exist.** The real one is **`HostBattleSceneContract.test_no_command_writes_party_state`** at line 5194. The assertion is real and the bank-5 placement argument built on it is unaffected — I named the right line and invented the class around it. Corrected in four places across two documents. *The phantom name is deliberately not written here: `HostDocumentedTestsExist` scans prose for `Host`-prefixed CamelCase tokens, so spelling it out would re-assert it.* |
| 023-A also cited **three more test classes that do not exist** | `Emulated`-prefixed `…BattleDispatch`, `…CombatScheduling` and `…CombatInitiative`. The real ones are **`EmulatedBattleInterface`** (and the `test_emulated_battle.py:1019` line I cited was correct), **`EmulatedCombatInitialization.test_the_turn_order_is_the_identity_permutation`** with `EmulatedSchedulerRound`, and **`EmulatedSchedulerSeed.test_the_initiative_values_are_inside_the_documented_clamp`**. One of them, `test_the_order_is_consistent`, names a **test method that exists nowhere under any class** |

---

## 12a. Disposition matrix

**EX11 AND EX12 WERE REPORTED AS PARTIAL AND BOTH WERE WRONG, IN OPPOSITE
DIRECTIONS.** EX12 was reported partial because "the emulator does not expose an
instruction's effective address" — **it does**: `nes.cpu_write` is hookable, and
that is exactly how `EmulatedOverlayOwnershipWindow` attributes overlay writes.
I used the technique in one test and told this report it did not exist. EX12 is
**MET**. EX11 was reported partial as a measurement limitation; measured
properly it is **NOT MET**, and the second call is named. Underclaiming and
overclaiming are the same failure — neither figure was the measurement's.

**TWO DIFFERENT "EX" NUMBERINGS EXIST IN THIS WORK AND CONFLATING THEM WOULD
CORRUPT THIS MATRIX.** 023-A §21 defines **EX01–EX13, execution correctness**
(overlay size, missed deadlines, stack, queue, water-vblank, far-call depth,
mapper writes, forced blanking). 023-C.1-R1 defines a *different* **EX01–EX10**,
the lifecycle scenarios §3 reports. §3's "10 of 10" is the second set. This
section disposes of the first.

The interim report left **C01–C05 undispositioned**. Their definitions are in
the 023-C.2-R1 assignment text, which is not in the repository, so they are not
restated here by number; what they ask for — a disposition across the assessment's
case families, with the last of them dependent on the F08 remainder — is
delivered below, and the F08 remainder is now measured.

### EX — execution correctness (023-A §21)

| id | requirement | disposition |
|---|---|---|
| EX01 | overlay still 235/288 | **MET** — 235 bytes of `=` aliases, 53 spare; `HostCombatOverlayLedger` re-derives it from the map in the gate |
| EX02 | zero page 166, BSS 694 | **MET** — `resource_report.py`: ZEROPAGE 166, BSS 694, verdict HELD, surplus intact at 13 |
| EX03 | **no missed deadlines** | **MET** — `missed_count` 0 → 0 across 95 frames of a complete action |
| EX04 | complete-frame accounting | **MET** — min 26,209 · median 29,781 · max 29,784; the 31 totals above nominal overshoot by at most **3 cycles**, which is the straddling instruction |
| EX05 | bank 5 ≤ 8,192 | **MET** — 2,809, and ≤ 3,412 against the tighter authorised figure |
| EX06 | fixed-bank draw still 78/83 | **MET as measured, NOT as stated** — bank 63 grew **+5** (4,241 → 4,246), exactly D18. The 78/83 figure is 023-A's accounting over a different contribution set and is not re-derived here |
| EX07 | stack high-water recorded | **MET** — **23 bytes of 256** over 347,261 instructions |
| EX08 | VRAM queue ≤ 84, peak asserted **as arithmetic not as a ceiling** | **MET** — peak **48** of 84 streaming, **66** in a battle frame, 0 refusals; the F10 attribution pins bank 5's own contribution at **25** |
| EX09 | water-vblank ≥ 100, re-measured | **MET** — **109**, 1,308 writes, 0 outside vblank. Above the threshold and **eroded from 112**; §9 |
| EX10 | far-call depth 1 | **MET** — deepest nesting **1**, 1–2 calls per frame |
| EX11 | one scene call per logical iteration | **NOT MET, and it is a real finding rather than a measurement artefact.** Measured per ITERATION by bracketing `wait_frame`'s return, not per frame: **203 of 240 iterations make one far call and 37 make two** — `bt_update` (bank 4, `$836D`, 239 calls) followed by `cb_entry` (bank 5, `$8212`, 38 calls). The scheduler is a SECOND scene-level entry point, not a second composition. Cost **149 cycles** on 15.4% of iterations; `missed_count` is still 0 and the worst frame total is 29,784. **Whether a second scene-level call is acceptable is a scope question for the architect, not a defect to fix here.** `F16_scene_calls.txt` |
| EX12 | no mapper write outside the trampoline | **MET.** 694 mapper writes across a complete action — 347 select, 347 data, **perfectly paired** — and **every one** from `mmc3_set_bank` at `$E580`/`$E586`. **Zero** bypassed the mapper module. `F15_mapper_writes.txt` |
| EX13 | no forced blanking | **MET** — **0** frames with rendering disabled across the action |

### AR, RG, GS, LC, PS, NC

| family | executed on the artifact | not executed |
|---|---|---|
| **AR** arithmetic | **14 of 14** against independent references (F05), including the critical cap qualified **by effect** | healing saturation at max (AR09, AR10) and HP/MP affordability remain **unwired** — ITEM publishes no request, so the paths have no producer |
| **RG** RNG accounting | the per-action draw count is pinned at **exactly 2** (accuracy once, criticality once), measured, and NC-A08 discriminates on it; DEFEND consumes **none** | RG09's continuation-unbiasedness, RG12's round-init 2-per-combatant and RG13's controlled-seed vectors are **not** re-executed here |
| **GS** gameplay state | exactly-once application (NC-A02), miss changes no HP (NC-A03), KO in the same path as the HP write (EX03 scenario), sparse populations (EX02/EX09 scenarios), obsolete target negated (EX07 scenario), formation replacement re-establishes every **live** slot (EX09 scenario) | GS13/GS14 — no party byte outside the resolved member's HP, status bytes untouched — rely on the gate's party-isolation tests rather than a resolver-specific oracle |
| **LC** lifecycle | commitment refuses a second action (NC-A08), cancellation is free and now **says so** (`NO TARGET`), completion freshness (EX07), latches cleared only at COMPLETED (NC-A04), DEFEND expiry on the visit (NC-A10), the resolver writes no scheduler byte (asserted in source and by NC-A04's predicate) | LC10 — battle exit mid-action — is **not** exercised; EX08 exits from the *hold*, not mid-action |
| **PS** presentation | the message line is read from the **nametable**, and F10 proves the writes reach row 20 and nothing else | **PS04 was specified conditionally — 023-A §21 writes it "if adopted" — and it is NOT adopted here: the target pointer does not exclude dead targets.** Calling it a failure would overstate it; the resolver refuses the request pre-commit, consumes no turn and now reports `NO TARGET`. PS08's rendered-pixel oracle was **vacuous** until this assignment (§11) and now reads 2 distinct palette values; **no screenshot or video evidence exists** |
| **NC** negative controls | **12 of 12 patches apply; 11 discriminate; 1 masked with the cause measured** | the 023-A matrix lists 18 mutations; six have no counterpart here because the paths they break have no producer (healing, MP cost, cancellation-consumes-turn, status) |

---

## 13. What is still NOT qualified

* **Nothing here is a production candidate**, and no production implementation
  is authorized.
* **No enemy decision logic exists.** EX04's final party knockout is
  **instrumented** and is evidence about the hold, not about a battle anyone
  could lose.
* **The targeting cursor does not skip defeated enemies**, so a corpse remains
  selectable. The resolver refuses the request pre-commit, consumes no turn and
  now reports `NO TARGET`; filtering the cursor is ~30 bytes of bank 4 against
  67 free and is **not** proposed here, because it changes
  Executive-validated selection behaviour.
* **`bt_m_attack` still reads `ATTACK: NO DMG`**, which was true when nothing
  resolved and is now false. Bank 4 publishes it at dispatch and bank 5
  overwrites the line a few frames later, so the inherited text is briefly
  visible. Correcting it is bank-6 work.
* **NC-A06 is masked**, §5.2 — the invalidation's presentation half is
  unobservable on every path that reaches it.
* **Simultaneous text rendering and world streaming remains unqualified**; the
  battle scene does not stream, so this work does not touch that gap.
* **Far-call nesting remains unqualified** and this configuration never nests:
  depth 1, measured.
* **EX11 IS OPEN AND NEEDS A DECISION, NOT A FIX.** The resolver's scheduler is
  a second scene-level far-call entry point — `cb_entry` in bank 5, after
  `bt_update` in bank 4 — in 37 of 240 iterations. 023-C's design is one far
  call per frame at the scene level, and this is two. No deadline is missed and
  the cost is 149 cycles on 15.4% of iterations, so nothing is broken; what is
  unresolved is whether the second entry point is architecturally acceptable, or
  whether the scheduler should be reached from inside the bank-4 call. **I did
  not change it:** collapsing two entry points into one is a design change to
  the call convention, and 023-C authorizes no such change.
* **THIS CONTROL SET IS NOT ANCHOR-CHECKED BY THE GATE.**
  `HostNegativeControlAnchors` and `HostPythonDriverControlAnchors` parse
  drivers that live in the repository; the 023-C driver is
  `023c2-evidence/F07_sweep.py`, deliberately outside it, because this
  assignment authorizes no production change. All twelve patches were verified
  to apply by hand (`F13_control_anchors.txt`, 12 of 12, 0 stale) — **and the
  first version of that very check crashed on the twelfth control**, because
  one script spells its target with double quotes and the regex matched only
  single ones. A parser that knows one spelling and reports nothing about the
  others is the `HostPythonDriverControlAnchors` failure exactly, reproduced
  within a minute of being written. **Adding the automated anchor check is a
  precondition of adopting any of this work.**

---

## 14. Boundary compliance

No production implementation. No accepted artifact replaced — `7294e369…`
reproduces byte for byte. No main integration, no publication, no push, no tag,
no history rewriting. No regression weakened: the inventory is 1,437, every
identity executed, and the one failing test was **left exactly as it is** —
the correction available for it is stricter, not weaker, and is submitted for
disposition rather than applied. No subsequent combat mechanics — no initiative algorithm
beyond the inherited scheduler, no turn lifecycle beyond the ratified one, no
status processing, no Resonance mechanics. No unauthorized resource expansion
and **zero new permanent RAM**. No protected capacity consumed. 023-D is not
begun.
