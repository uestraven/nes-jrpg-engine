# M2-F.4 — 024-D: production qualification

Enemy AI, authentic party damage and playable combat progression.
Baseline: `M2F4_BASELINE.md`. Architecture: `M2F4_ARCHITECTURE.md`.
Candidates and routes: `release-m2f4/`.

| | |
|---|---:|
| Engine regression gate | **1,471 / 1,471, zero skips**, inventory reconciled |
| Independent Mesen qualification | **52 items / 3,555 checks / 0 items failed** |
| Negative controls | **6 / 6 discriminating** |
| Water-vblank margin | **109**, zero rendering-enabled writes outside vblank |
| Candidate A — reusable engine | `014462c84a7bf644e18a9ea84b3de2f230c566ca024b030f8d4e520afc0a7814` |
| Candidate B — playable combat | `9637197fa910b74f11a574c16bc8e9b6f235bf1662ecf56fe3467e671617ed15` |
| Source revision / build id | `1a9e423` / `ADB4DB99`, both clean |

---

## 1. The acceptance criteria

| ID | Requirement | Result | Class |
|---|---|---|---|
| PC01 | Authentic enemy action through the production resolver | **PASS** | authentic |
| PC02 | Correct party HP change against independent expectations | **PASS** | authentic |
| PC03 | Enemy miss produces neither damage nor hurt | **PASS** | authentic |
| PC04 | Actual damage produces a legitimate transient hurt reaction | **PASS** | authentic |
| PC05 | Hurt expires into the correct persistent pose | **PASS** | authentic |
| PC06 | Weak pose reached naturally through combat | **PASS** | **authentic** |
| PC07 | KO pose reached naturally through combat | **PASS** | **authentic** |
| PC08 | KO combatant excluded from further ordinary turns | **PASS** | authentic |
| PC09 | No repeated reaction from stale outcome state | **PASS** | authentic |
| PC10 | Multiple independent party health states render correctly | **PASS** | authentic |
| PC11 | Knockouts do not break target-selection traversal | **PASS** | authentic + instrumented |
| PC12 | Accepted 48-frame action pacing remains intact | **PASS** | authentic |
| PC13 | Accepted 48-frame reading hold remains intact | **PASS** | authentic |
| PC14 | Final-side exhaustion occurs after legitimate retirement | **PASS** | authentic (enemy side) |
| PC15 | Enemy exhaustion does not falsely activate victory | **PASS** | authentic |
| PC16 | Approved Celestina assets remain unchanged | **PASS** | host |
| PC17 | Reusable-engine and game-content builds both qualify | **PASS** | both |
| PC18 | Authentic successive rounds require no memory injection | **PASS** | authentic |

### PC06 and PC07, which may not be established by injection

024-D is explicit that a diagnostic write establishing a weak or
knocked-out character does not establish these. It did not need to.

**274 controller presses, 51 rounds, zero memory injection**
(`evidence/m2f4-combat/progression_magic.txt`):

| | |
|---|---|
| weak | member 0 at HP **12**, member 1 at **7**, member 2 at **12** — each at or below its own quarter of 48, 34 and 60 |
| KO | members 0, 1 and 2 driven to **HP 0** |
| PC10 | end poses `[8, 8, 8, 1]` — three independent persistent KOs beside a living member |
| scale | 200 enemy actions, 91 party actions |

**Three routes were needed and two failed silently.** Both failures looked
like passes, which is why they are recorded rather than discarded:

| Route | What happened |
|---|---|
| defend, blind presses | the taps were lost, the cursor never left ATTACK, and the party killed every enemy while the census reported "party 0 actions committed" |
| item | **39,994 presses across 40,000 frames with the round never leaving 1** — ITEM does not commit, so the actor never retired and no enemy ever acted |
| magic | reaches `k_inert`: commits, completes, retires, **no effect and no defensive halving**, so the party consumes its turns at full incoming damage |

The census now reads the cursor rather than counting presses, and samples
the stage edge inside the press burst — the first version could not see an
action that completed between samples.

## 2. Evidence classifications, kept apart

| Class | Where |
|---|---|
| **authentic controller-driven gameplay** | `evidence/m2f4-combat/progression_magic.txt`, `progression_defend.txt`, `enemy_turn_feasibility.txt`; `tests/test_emulated_enemy_ai.py` except where a docstring says otherwise; every Mesen item |
| **instrumented production execution** | `party_exhaustion_INSTRUMENTED.txt` (filename and first line both say so); `EmulatedEnemyTargetEligibility`; `EmulatedEnemyBehaviourClasses`' formation selection |
| **host-side independent models** | the resource and discipline tests in `test_host_world.py` |
| **negative-control execution** | `tools/run_m2f4_controls.py` |

**Where injection appears, it establishes a PRECONDITION, never a
criterion.** `EmulatedEnemyTargetEligibility` injects a knockout to ask a
target-selection question; it establishes neither PC06 nor PC07, which are
measured above over tens of thousands of authentic frames.

## 3. Final-side exhaustion (PC14, C6), on both sides

| Side | Class | Result |
|---|---|---|
| enemies | **authentic** | frame 5374, enemies wiped, `cb_turn $00`, `act_actor $FF`, stage 0 |
| party | **instrumented** | the same accepted hold, stable with **zero transitions over 600 frames** |

**The party side is not authentically reachable in practical emulation
time**, and the figure is measured rather than estimated: the roster's
fourth member has 999 HP and 200 authentic enemy attacks removed 130, so a
full wipe extrapolates to roughly 200,000 frames.

**It arrives at the ROUND BOUNDARY.** `do_init`'s `both_sides_live` refuses
to begin a new round, so no enemy turn is published and `ai_target`'s
no-legal-target path is **defence in depth rather than the mechanism** — a
reachability finding with its reason measured, not an untested branch.

## 4. Negative controls

Six, covering six of §10's twelve classes. The remaining six target
resolver and presentation paths whose controls belong with those modules.

| Control | Defect | Outcome |
|---|---|---|
| `aitarget` | illegal target selection | **discriminating** |
| `aikotarget` | KO target selection | **discriminating** after the precondition was supplied |
| `aiplaceholder` | premature retirement | **retargeted**, see below |
| `aidupeturn` | duplicate enemy turns | **retargeted**, see below |
| `airngcount` | incorrect RNG accounting | **discriminating** |
| `aistalepose` | stale actor animation | **discriminating** |

### Five reported NOT PROVEN and every reason was measured first

That is the rule this project arrived at the hard way: a control that does
not fire is a result about reachability, **but only once the reason is
measured**.

**Two were my oracles, not the controls.** The patches reached the builds —
distinct ROM hashes, "negative control applied" logged — and the tests
passed in 3.3 seconds, because each examined a **single enemy action**.
`break_ai_illegal_target` makes roughly half of all targets illegal, and a
one-sample test passes that half the time. Three tests are now censuses;
`aistalepose` was already discriminating, and the difference is instructive —
it was the one test that watched a whole action rather than a moment.

**One was unreachable.** `aikotarget` drops ALIVE from the eligibility pair,
and across twenty enemy actions no party member is ever incapacitated. The
defect was unreachable rather than undetected.

**One guarded defence in depth.** Measured across 4,000 frames of real
combat: **zero frames** with an enemy owning an ACTIVE turn, `act_stage`
zero and `act_committed` set. Retargeted at the load-bearing `act_stage`
guard, which is what makes one request per turn true.

**One was masked.** `anm_subject` is `$FF` through every publication frame,
so restoring `do_select`'s claim cannot retire a turn early —
`cb_enemy_turn` publishes on the same ACTIVE frame and `cb_schedule` then
routes to the resolver. Retargeted at **bank 4's stage release**, which is
the change that actually created the one-frame enemy turn.

## 5. Reconciled expectations

§10 permits targeted semantic reconciliation where authorized functionality
supersedes an original assumption, and requires the original obligation,
the reason and the new assertion to be recorded. **It forbids simply
excluding HP, RNG, actor, pose or scheduler fields from comparison, and
nothing here does.**

| Expectation | Original obligation | Why | New assertion |
|---|---|---|---|
| bank 4 / 5 / 63 occupancy | the records state the measured figures | the AI drew 129 in bank 5 and returned 3 and 13 | 3,125 / 3,060 / 4,269, and bank 63's leading figure said 4,310 while its own breakdown summed to 4,282 — the ceiling-versus-occupancy confusion §9 required be reconciled |
| bank-63 draw equality | **exactly** 55, so a byte cannot be taken silently | 024-C1 **returned** 13 | **exactly 42** — still an equality, so growth of one byte still fails |
| the shared stage constant | `battle_entry.s` must read `CB_STAGE_ACTIVE` | the comparison it protected is deleted | **stricter**: the fixed bank must contain **no** stage gate at all; the old form was satisfied by merely mentioning the constant |
| `ST_SELECT = $30` in bank 4 | — | its only use is gone | deleted; a dead literal redefinition of a value two banks read is the shape `HostSchedulerDiscipline` exists to prevent |
| `rng-calls-paired` | parity wherever the scalars are judged | parity was **derived** from initiative's two-per-combatant, and `ai_target` adds a third producer that is **odd by design** | parity asserted where it is still derived (the round boundary); per-action accounting moved to an oracle that sees a single sample, which `break_ai_rng_accounting` is **measured** to discriminate. A parity test would have **passed** on that control's build: removing one increment from an odd total makes it even |
| `after-anim-rng-accounting` | the **dispatch** draws nothing | the window had grown to include `waitForOwnedTurn`, inside which enemy turns now run — measured as an advance of 6 across a window whose round did not move | the **same equality**, evaluated where its subject ends |
| `resolver-cursor-reached-defend` | drive the cursor to DEFEND and assert it arrived | an **enemy owned the turn** and `cb_sync_actor` correctly refuses input then; the placeholder used to release the stage on the next frame | party ownership established first **and asserted** — a silent timeout would restore the vacuity that check was written to fix |
| the pose harness's turn wait | wait until slot 0 owns an unspent turn | it waited on `bt_actor`, the **presentation's mirror**, which `cb_sync_actor` deliberately does not move during an enemy turn | `act_actor`, the field the scheduler publishes. **Measured: slot 0 owned seven turns in 6,000 frames while the harness reported none.** Raising the budget was tried first and made it worse, which ruled the budget out |

## 6. Resources

| Bank | Baseline | Now | Change | Authorisation |
|---|---:|---:|---:|---|
| 4 — presentation | 3,128 | **3,125** | **−3** | preserve occupancy; met |
| 5 — combat execution | 2,931 | **3,060** | **+129** | 481 authorised, **352 remain** |
| 6 — battle resources | 3,408 | **3,408** | 0 | no growth presumed; met |
| 63 — world code | 4,282 | **4,269** | **−13** | zero net growth; met, with 13 returned |

**Permanent RAM: zero added. Zero page: zero added. CHR: zero added.
Sprite palettes: zero added.** The combat overlay's layout and ownership
are unchanged — `cb_ai` is an existing field.

**The 13 returned bank-63 bytes are not an allowance**, by the same
reasoning §9 applies to BPI's 28.

### Execution invariants

| | |
|---|---|
| EX11, two sequential far calls | unchanged; the unconditional bank-5 call adds no third |
| far-call nesting depth 1 | unchanged |
| **water-vblank margin** | **109**, per workload 113 / 113 / 115 / 109, **zero rendering-enabled writes outside vblank**. Identical to M2-F.3 and BPI-001 — **and not a foregone conclusion**, because 024-C1 moved bank 63 code and CLAUDE.md records this figure moving when banks 62 or 63 relocate. Nine cycles above the 100-cycle escalation threshold, and still a **sampled minimum rather than an allowance** |

## 7. Open item for Headquarters — C4's target association

**Submitted as a measured requirement rather than resolved by engineering
judgement**, as §9 directs when presentation resources may not fit.

The outcome line reports `HIT 4`, `CRITICAL 6`, `MISS` or `DEFEATED` but
**does not name who was struck**. What associates an enemy action with its
target today:

* the **20-frame hurt flinch** on the struck member, which arms at the
  start of the 48-frame playback, while the player is watching the
  battlefield;
* that member's **HP figure falling** in the status panel;
* the outcome and its figure after the playback.

**Naming the target would need `bt_member_name`, which is in bank 4 and
unreachable from bank 5** — the AI and the message emitter both live in
bank 5, and nesting a far call is forbidden. Duplicating its stride
arithmetic in bank 5 is the second-copy defect this project has paid for
four times. The message area's rows 19 and 21 are free, and a name line
would cost roughly 18 of the 84 queue bytes plus bank-5 code.

Options, with their blast radii, for Headquarters to choose between:

1. **accept the flinch and the figure** as the association — zero cost;
2. **a name line on message row 19** — bank-5 code, queue budget, and a
   duplicate of the name lookup unless `bt_member_name` is relocated;
3. **relocate `bt_member_name` to the fixed bank** so both banks share one
   definition — bank 63 is authorised **zero net growth**, so this needs
   explicit authorisation or an offsetting reduction.
