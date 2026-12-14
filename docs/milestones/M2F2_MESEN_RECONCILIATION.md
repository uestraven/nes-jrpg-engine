# M2-F.2 — independent-emulator harness reconciliation

> **STATUS: reconciliation complete. QF03 resolved. Awaiting Headquarters
> technical acceptance of the M2-F.2 qualification.** Assignment 022-E.3-R.
> Nothing is merged, tagged or published; Executive validation has not begun;
> no production source was modified and the designated ROM is unchanged.

| | |
|---|---|
| **production ROM, before and after every run** | **`4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85`** |
| **production-source revision** | **`e5b4bd3319f861949e68dd417e23677306bbab26`** (`git diff e5b4bd3 HEAD -- src/ config/ Makefile` empty) |
| starting evidence revision | `275a771427fd6c2880f5ed6cdfd3ca83469f777e` |
| protected `main` | `e1b17584b4de61463b1fab829e3db07bc40af694`, unmoved |
| regression inventory | **1,430**, byte-identical to the protected list |
| **inherited Mesen items** | **3 of 3 pass — 1,172 checks, 0 failed** (historical: 1,145 checks, 118 failures) |
| negative controls | NC01–NC29 and the eleven supplemental production controls retained; **2 of 3** reconciliation controls discriminating, 1 measured **not applicable** with its reason |
| escalations | **none** — 0 genuine production defects, 0 unclassified failures |

**The separate Headquarters directive referenced by §1 was not supplied to this
session.** This supplement follows 022-E.3-R's own enumeration throughout; the
nine ledger fields follow the shape Headquarters has used for every prior
matrix in this milestone. If the directive names different fields or a
nineteenth deliverable this record does not carry, the data to re-render it is
all in `evidence/m2f2-qualification-reconciliation/`.

---

## 1. What this reconciliation found, in one paragraph

The two inherited Mesen battle items encoded the M2-F.1 contract — cleared
initiative, an identity-permutation order, a zero round, a fixed RNG seed, no
published actor — and pressed buttons as soon as `bt_phase` reached the command
menu. M2-F.2 rolls initiative, sorts an order, advances rounds and decides who
may act, so **93 of the 118 failures were the engine being right and the
oracle being old**, and the remaining 25 were presses the engine correctly
refused. **No production defect was found**, nothing was weakened, and the two
items now assert M2-F.2's contract and pass.

---

## 2. R1 — baseline preservation, and a corrected count

| | |
|---|---|
| designated ROM verified before modification | **matches** |
| original harnesses preserved | `evidence/.../original/*.original` |
| `qualify_world_overlay.lua` | **unchanged** — `git diff` is empty |
| historical raw output and summary preserved | `evidence/.../original/historical_*` |
| inherited assertion inventory | **148 `H.check` call sites** — 79 battle, 52 combat, 17 overlay |

**THE PREVIOUSLY REPORTED 128 FAILURES WAS A DOUBLE COUNT, AND HEADQUARTERS'
118 IS CORRECT.** The qualification runner prints each item's failures as it
runs and then **re-prints the first five of each failing item** in its summary
block, so a grep over the whole output counts ten of them twice:
118 + 10 = 128. Reconciled per item, matching §3's table exactly:

| item | checks | failure occurrences |
|---|---:|---:|
| `world-overlay` | 58 | 0 |
| `world-battle` | 173 | **32** |
| `world-combat` | 914 | **86** |
| total | **1,145** | **118** |

**Occurrences are not assertion identities.** The 118 occurrences map onto
**109 distinct assertion tags**, and **9 of them are cascades**: five tags
(`iface-target-enemy`, `iface-target-ally`, `iface-all-ally`,
`iface-all-enemy`, `iface-single-only-cursor`) each report three times — the
sprite count, then the pixel proof that depends on it, then the state-restore
check that depends on both.

Evidence: `R1_baseline.txt`, `R1_failure_accounting.txt`,
`R1_assertion_inventory.txt`.

---

## 3. R2 — the assertion reconciliation ledger

`tools/build_assertion_ledger.py` derives it from the raw output rather than
from typing, and **fails if the rows do not account for every occurrence**.

| | |
|---|---|
| occurrences mapped | **118 of 118**, unmatched **0** |
| authorized semantic replacement (**SR**) | 6 families, **84** occurrences |
| readiness / observation-boundary correction (**OB**) | 4 families, **33** occurrences |
| cascading (**CA**) | 1 family, **1** occurrence (plus the 9 cascades counted above inside the interface family) |
| genuine production defect (**PD**) | **0** — no escalation |
| unclassified (**UC**) | **0** — no escalation |
| assertions removed or weakened | **0** |

The full nine-field table is `R2_assertion_ledger.md`. The six semantic
replacements are initiative and tie keys, the published order, round and turn
state, the RNG seed, the published actor, and the party's field preservation
across a formation change; the four observation-boundary corrections are
interface readiness, phase observation, the exit gesture's phase, and the pose
the playback check reads.

**Two inherited expectations were RETAINED inside replaced assertions**, which
is why "replaced" does not mean "dropped": `cb_outcome == 0` survives
unchanged inside the round-state check, because no outcome mechanic exists and
none is authorised; and `rng_calls == 0` survives unchanged, because **nothing
in `combat_sched.s` writes that byte** — a `> 0` expectation there would have
been invented and would have failed a correct build.

---

## 4. R3 — the battle harness

**Readiness is five conditions and MENU alone is not one of them.** An ACTIVE
scheduler stage; `act_actor` naming a party slot rather than `$FF` or an
enemy; that combatant LIVE, ALIVE and not already ACTED; the command menu as
the interaction phase; and the presentation agreeing — `bt_actor` equal to
`act_actor`, the name-redraw request consumed, and the two-frame highlight
pipeline drained. An unexpected transition to phase OFF is **reported as a
failure**, not waited through; an enemy placeholder turn is expected and
counted.

**The retired manual actor cycle is replaced by scheduled turns.** M2-D's loop
pressed RIGHT to put the next member in the ready position. The reconciled
loop **confirms an action** and waits for the next owned turn, and it verifies
the transfer: the actor must differ from the previous one and no slot may be
granted twice inside a round. Measured: **3 scheduled actor transfers**.

**Every inherited framebuffer proof is intact.** Command text and font
correctness, background cursor placement and both wraps, submenu presentation,
enemy and ally targeting, pointer counts, pointer orientation, single- and
all-target behaviour, visible animation, cursor suppression during playback
and exploration restoration all still read the framebuffer, the nametable and
real OAM. **No framebuffer proof was replaced by a RAM read**, and execution
is authentic throughout — the mode guard replaces the mutating entry points,
so an attempt would fail the run.

---

## 5. R4 — the combat harness

### 5.1 Initialization and scheduler state

The order expectation is **re-derived**, not read back: eligible slots from
`cb_flags`, sorted by `cb_init` descending, then `cb_tie` descending, then slot
ascending — the comparator transcribed from `before` in `combat_sched.s` — and
compared with `cb_order` entry for entry. §6.1 forbids deriving it from
`cb_order` and it is not derived from it.

Initialization-boundary and active-round observations are kept apart by a
`roundActive` parameter: **ACTED is a defect before a round has run and correct
inside one**, while DEFEND, FLED and REVIVED have no producer in M2-F.2 and
stay forbidden either way.

### 5.2 Environment preservation — binding, and not by exemption

The obligation is unchanged. What changed is that the observation now
distinguishes maintenance from progression, in three parts: every combatant
**gameplay** field is required byte-identical across the change; the
whole-model difference is still taken and classified; and an **autonomous
control interval** — a turn consumed through the controller, with no diagnostic
gesture — establishes that the scheduler-owned bytes move anyway. **No field is
exempted by name.**

**The control's first version measured nothing and that failure is retained.**
Forty idle frames changed **zero** model bytes, because with a party actor
waiting the scheduler is parked in ACTIVE with nothing to do. A control that
cannot move the thing it controls for proves nothing, so the interval now
consumes a turn. Measured afterwards: **4 autonomously changing offsets**.

### 5.3 Formation replacement

Party **gameplay** state preserved; obsolete initiative, order and completion
**invalidated**; a fresh order constructed; a legitimate actor published
afterwards — all asserted, at the round boundary rather than across
free-running frames. `cb_flags` is compared with its round bits masked and
**only here**: measured, slot 3 held flags 21 (LIVE|ALIVE|ACTED) before a
replacement and 5 afterwards, which is the invalidation §6.3 requires working
exactly as specified. The environment comparison stays strict.

### 5.4 Playback, restoration and START

Authentic command selection, target confirmation, playback, completion and
exploration restoration are retained, with the animation duration still
**recorded** (27 frames this run) and bounded only widely enough to catch a
hang or a doubling — the comparable 26-frame figure belongs to
`qualify_dispatch_ordering.py`'s sampling and is checked there.

**START's MENU-only scope is retained, not widened.** `cb_diag_request`
compares `bt_phase` against the command menu, exactly as `bt_input` did at
`6571598`; the harness delivers the gesture in that phase rather than
asserting an authority the engine has never had.

---

## 6. R5 — discrimination, and one control that cannot fire

| control | mutation | item | result |
|---|---|---|---|
| `no_invalidation` | a formation replacement that does not invalidate the obsolete round | `world-combat` | **DISCRIMINATING** — 27 failing checks, naming `-completion-invalidated`, `-initiative-rolled-<slot>` **and** `-order-derived`: all three of the materially new assertion families |
| `enemy_to_party` | an enemy actor published into a party-owned turn | `world-combat` | **DISCRIMINATING** — 6 failing checks, `act_actor=5` and `act_actor=7` with the stage ACTIVE and the phase MENU |
| `index_bounds` | both order-index bounds removed | `world-combat` | **MEASURED NOT APPLICABLE**, retained with its reason |

**The `enemy_to_party` attribution was mine and wrong, and the oracle was
not.** I expected `-presentation-actor` to name it; that check is guarded on
`actor < PTY_MAX` and an enemy actor is not, so what sees the defect is
readiness condition 2 — "`act_actor` names a party slot" — which is precisely
the obligation that replaced `act_actor == $FF`. The expectation moved to the
assertion that actually fires. The first run's output is preserved.

**`index_bounds` applied, built and the item passed with 0 failing checks**,
and the reason is reachability rather than a weak oracle: removing the
order-index bounds only changes behaviour when `cb_order` **holds** an invalid
entry, and every entry the scheduler writes in ordinary play is a valid slot.
Producing one requires injection, which an authentic item may not do. Its
discrimination is retained at `qualify_production_scheduler.py` **S12**, where
the entries are driven directly and it did discriminate. It is recorded in the
driver's `NOT_APPLICABLE` table — retired with a reason, not deleted.

**Classification of every result, per §7:** all three Mesen items and all
three controls are **authentic independent-emulator execution**; the host
suite and the inventory reconciliation are **host-side verification**; S12's
discrimination is **reused evidence applicable to the unchanged candidate**;
and **no instrumented or injected-state evidence is presented here as
controller-driven execution** — there is none in this supplement.

---

## 7. R6 — the final execution

| item | checks | failures | mode | ROM |
|---|---:|---:|---|---|
| `world-overlay` | 58 | 0 | authentic | `4e186eeb…` |
| `world-battle` | **189** | **0** | authentic | `4e186eeb…` |
| `world-combat` | **925** | **0** | authentic | `4e186eeb…` |
| total | **1,172** | **0** | | |

Production ROM verified **before** and **after** execution: unchanged, and
equal to the designated hash. Bounded completion — every item exited of its
own accord, 0 unattributed terminations, 0 unexplained outcomes.

**Count reconciliation against the ledger:** 1,145 → 1,172, **+27**. The
battle item gains 16 (189 from 173) — the readiness checks, the actor-transfer
and uniqueness checks per turn, the progression total, and the ability-list
ownership check. The combat item gains 11 (925 from 914) — the per-slot
`-initiative-rolled` checks, `-order-derived`, the turn stage and cursor
validity, `-no-outcome`, `-round-begun`, the actor membership and eligibility
checks, `-presentation-actor`, the autonomous-control pair, and
`-completion-invalidated` per replacement, less the five expectations that were
replaced rather than added to.

**Summary provenance corrected.** The runner's top-level record named the
**diagnostic** ROM's path and hash unconditionally, whatever the items had
booted — so a run of three production items reported `cd02c56a…` as the run's
identity. It now records the identity of **every ROM the run actually used**,
keyed by name, and each item already carries its own `rom_sha256`. Measured
afterwards: one entry, `jrpg-engine-demo` → `4e186eeb…`.

**93 framebuffer captures** are attributed to this ROM by the hash their own
run recorded, and **52 are excluded** as another build's frames.

---

## 8. R8 — repository publication nonconformance

**Revision `275a771427fd6c2880f5ed6cdfd3ca83469f777e` is present on
`refs/heads/m2f-combatant-state` at the remote.** Assignment 022-E.3 §12 said
"No repository publication", so the publication was outside the authority in
force.

| | |
|---|---|
| scope | the branch `m2f-combatant-state` up to `275a771`, which is the whole M2-F.2 qualification history. `refs/heads/main` is **unmoved** at `e1b17584…`, so no accepted artifact or protected branch was published |
| circumstances | the revision was published during the 022-E.3 qualification. **No push was executed by the engineering activity recorded in this session**; the qualification work was local throughout, and the engineering record contains no push command |
| disposition | Headquarters has **permitted the existing remote state to stand** and has **not** retroactively authorized the push. **Remote history is not modified.** |

**Corrective procedural measure.**
`tools/check_publication_authorization.py` refuses a push unless the exact
revision is named in `docs/PUBLICATION_AUTHORIZATION.md`, under its
**Authorized revisions** heading, beside the authorizing assignment. It
installs as a local `pre-push` hook (`--install-hook`) and proves its own
discrimination (`--self-test`, **6 of 6**).

**The first version of that gate authorized the nonconforming revision**, and
the case exists because of it: the nonconformance table names the revision
beside the assignment that forbade publishing it, so a whole-file search read
**the record of a violation as a permission**. The check is now scoped to the
authorized section, and a self-test case pins exactly that. A gate that
reports approval is worse than no gate.

**It is procedural, not technical.** `--no-verify` bypasses hooks, `.git/hooks`
is not version controlled, and a push from another clone never sees it.
Authorized revisions: **none**.

---

## 9. R7 — regression and acceptance reconciliation

| | |
|---|---|
| discovered identities | **1,430**, set-difference against the protected list **empty** |
| host suite | **692 tests, OK** |
| control anchors (every patch applied to a copy of the sources) | **15 tests, OK** |
| NC01–NC29 | retained, unchanged |
| eleven supplemental production controls | retained, unchanged |
| designated ROM | unchanged throughout |

**No full gate re-run was performed, deliberately.** §7 forbids repeating
unaffected qualification workloads for administrative completeness: the
reconciliation touched two Lua harnesses, the Mesen runner's summary
provenance and one control script's default argument. None of those is
compiled into the ROM — the artifact is byte-identical — and the Python tests
that read the control scripts and drivers are the host suite and the anchor
tests, both re-executed above. The 1,430-identity gate at
`evidence/m2f2-qualification/E2_gate.log` therefore still describes this
artifact.

### The corrected QF matrix

Only QF03 changes. QF17 and QF18 are re-affirmed with the new evidence.

| ID | category | before | now |
|---|---|---|---|
| QF03 | inherited regression preservation | **BLOCKED** | **PASS** — the inherited items execute against this ROM and agree: 3 of 3, 1,172 checks, 0 failed, with every changed assertion ledgered and 0 removed or weakened |
| QF17 | evidence completeness | PASS | PASS — extended by this supplement's evidence directory and archive |
| QF18 | Executive candidate packaging | PASS | PASS — the candidate now carries **90 attributable captures** where it carried 2, because the items that render the battle scene now pass against its ROM |
| QF01, QF02, QF04–QF16 | — | PASS | **unchanged**, and their evidence still applies: the artifact did not move |

**QF01–QF18: 18 PASS, 0 FAIL, 0 BLOCKED**, derived programmatically by
`count_acceptance_matrix.py`. **I01–I42: 42 PASS**, unchanged. **P01–P11**
retained; the two this reconciliation touches are satisfied rather than
re-interpreted — the diagnostic authority's MENU-only scope (P-series §4.2) is
retained and now exercised in the item, and the inherited presentation
obligations are intact.

**Every mandatory objective is supported by evidence**, so the 18/18 is
reported without a qualifier — which is a different statement from the one made
before this reconciliation, and deliberately so.

---

## 10. Outstanding conditions

1. **The readiness predicate exists in two copies**, one per authorized
   harness, because §4 does not authorize `harness.lua`. Both copies declare
   it; consolidating them into `H` needs authority to touch the shared
   library.
2. **`tools/run_reconciliation_controls.py` is not anchored in the gate.**
   `HostPythonDriverControlAnchors` parses a fixed list of drivers and adding
   this one would change the protected 1,430-test inventory, which 022-E.3-R
   does not authorize.
3. **`index_bounds` cannot discriminate authentically** — the defect is
   unreachable without injection, and its discrimination lives at S12.
4. **The publication gate is procedural.** It cannot stop `--no-verify`, a
   push from another clone, or a push by anything that does not route through
   the hook.
5. Everything recorded in `M2F2_PRODUCTION_QUALIFICATION.md` §10 still
   stands, including the 109-cycle water margin, D03's instrumented
   qualification, and the absence of any combat mechanic.
