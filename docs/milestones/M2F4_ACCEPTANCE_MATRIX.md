# M2-F.4 — the consolidated acceptance matrix, all 86 criteria

Assignment 024-F work package A. **The criterion wording is Headquarters',
supplied verbatim in the 024-F disposition**; the dispositions and evidence
are this record's.

| family | entries | authority |
|---|--:|---|
| AI01–AI32 | 32 | 024 §9 |
| PC01–PC18 | 18 | the 024 resumption delegation |
| CR01–CR18 | 18 | 024-E-R1 |
| PR01–PR18 | 18 | 024-E-R2 §10 |
| **total** | **86** | |

> **M2-F.2's PR01–PR14 IS A DIFFERENT FAMILY AND IS NOT CONFLATED WITH THIS
> ONE.** It lives in `M2F2_REFINEMENT_CLOSURE.md` and
> `evidence/m2f2-refinement-closure/C_acceptance_matrix.md`, and its numbers
> mean different things — its PR04 is "a natural transfer introduces no
> displacement", where 024-E-R2's PR04 is the localized enemy attack
> animation. Every PR reference in this document means **024-E-R2's**.

Dispositions used: **PASS**, **PASS WITH ACCEPTED LIMITATION**,
**NOT APPLICABLE**, **AUTHORIZED DEFERRAL**, **FAIL**, **BLOCKED**.

---

## 1. AI01–AI32 — assignment 024 §9

**Applicability note, as 024-F directs.** The authorized M2-F.4 mechanics are
enemy action selection (`ai_action`: PASSIVE → DEFEND, every other class →
ATTACK), target selection (`ai_target`) and resolution through the existing
shared resolver. **No ability, magic, skill, item, healing or resource-cost
mechanic exists for an enemy**, so criteria that depend exclusively on one are
recorded NOT APPLICABLE with their carry-forward obligation rather than
satisfied by new mechanics.

| ID | objective | disposition | evidence / authority |
|---|---|---|---|
| AI01 | Enemy turns execute autonomously | **PASS** | `EmulatedEnemyAction.test_an_enemy_publishes_a_request_through_the_shared_lifecycle`; `tools/measure_enemy_turn.py` nine §5.5 steps |
| AI02 | Basic attacks resolve through the shared resolver | **PASS** | same lifecycle fields a player command publishes; `M2F4_QUALIFICATION.md` §1 PC01 |
| AI03 | Configured alternative actions are selectable | **PASS WITH ACCEPTED LIMITATION** | DEFEND is selected for the PASSIVE class and resolves — measured, 8 DEFEND events on the COLOSSUS. **The configurable set is {ATTACK, DEFEND} only**; no ability or item action exists to select. Carry-forward: M2-F.5+ |
| AI04 | Different enemy behavior definitions are respected | **PASS WITH ACCEPTED LIMITATION** | `cb_ai` is read per definition and PASSIVE is distinguishable in effect (`EmulatedEnemyBehaviourClasses`). **AGGRESSIVE and CASTER both select ATTACK**, so the four authored classes produce two distinct behaviours; the definition is respected, the repertoire is not yet distinct. Carry-forward recorded |
| AI05 | Invalid action definitions are safely handled | **PASS** | `ai_action`'s bounded fallback: anything not PASSIVE selects ATTACK, so no definition value can select an unimplemented action. `break_ai_illegal_target.py` covers the target side |
| AI06 | Resource-ineligible actions are rejected | **NOT APPLICABLE** | no enemy action consumes MP or any resource, so no action can be resource-ineligible. Carry-forward: must be qualified when enemy abilities with costs exist |
| AI07 | Fallback execution remains bounded | **PASS** | the fallback is a single unconditional ATTACK selection, not a retry loop; `ai_target` draws **once** and walks to the n-th eligible slot rather than rejection-sampling — 024 §5.4's prohibition |
| AI08 | Single-target selection is legal | **PASS** | `EmulatedEnemyTargetEligibility`; `break_ai_illegal_target.py` and `break_ai_ko_target.py` both discriminate |
| AI09 | Applicable all-target actions resolve correctly | **NOT APPLICABLE** | no enemy action is all-target; `BT_F_ALL` is the party's targeting mode and no AI class raises it. Carry-forward recorded |
| AI10 | Absent and knocked-out combatants are excluded where required | **PASS** | `schedulable` tests LIVE, ALIVE and ACTED; `break_ai_ko_target.py` discriminates on the target side |
| AI11 | Sparse combatant populations are handled | **PASS** | formation 1 MIXED carries an absent slot (`[1,0,0,255]`) and formations 2 and 3 a single enemy; measured on all four |
| AI12 | Target availability is revalidated | **PASS** | `ai_target` counts eligible slots at selection time and the resolver re-checks; `EmulatedEnemyTargetEligibility` |
| AI13 | Enemy action damage matches independent expectations | **PASS** | `tools/measure_combat_progression.py` census; `EmulatedPanelHpRendering`; CR03 |
| AI14 | Applicable healing and resource changes match independent expectations | **NOT APPLICABLE** | no enemy healing or resource mechanic exists. Carry-forward recorded |
| AI15 | RNG sequences remain reproducible | **PASS** | fixed non-zero seed, no entropy source; the gate's determinism and `world-combat`'s byte-exact model snapshot |
| AI16 | Logical RNG accounting remains correct | **PASS** | `break_ai_rng_accounting.py` discriminates; `tools/measure_critical_hits.py` confirms the draw count follows eligibility — **2 samples on a landed hit, 1 on a miss** |
| AI17 | Each enemy acts at most once per round | **PASS** | **the oracle limitation is resolved in 024-F**: `EmulatedEnemyDuplicateTurn.test_no_action_is_ever_published_for_an_already_acted_combatant` watches the publication rather than counting ACTED transitions, and `aidupeturn` is **restored from retirement** and discriminates against `schedulable`'s ACTED test |
| AI18 | Consecutive enemy turns progress correctly | **PASS** | `EmulatedEnemyTurnDiscipline`; 51 consecutive rounds on production |
| AI19 | Mixed party and enemy turns progress correctly | **PASS** | every measurement in this milestone drives party turns with presses and takes enemy turns as the scheduler produces them |
| AI20 | Completion events cannot migrate between actions | **PASS** | the completion publication is anchored on the mark expiry, not on the phase restore — `M2F3_PRODUCTION_CANDIDATE.md`; `break_ai_stale_actor_pose.py` discriminates the related stale-actor class |
| AI21 | Final party knockout engages safe hold after retirement | **PASS WITH ACCEPTED LIMITATION** | measured: with every party member incapacitated the scheduler holds at stage `$00` in the command phase and takes no further turns. **There is no defeat presentation** — victory and defeat are deferred — so "safe hold" is satisfied and "resolution" is not. Recorded limitation 2 |
| AI22 | Final enemy knockout preserves accepted exhaustion behavior | **PASS WITH ACCEPTED LIMITATION** | same hold, measured at 2,048 of 4,000 frames with all four enemies dead; PC15 confirms no false victory activation |
| AI23 | Environment maintenance preserves required state | **PASS** | `world-combat` compares all **238** model bytes across an environment change byte for byte |
| AI24 | Formation replacement invalidates obsolete scheduling state | **PASS** | `BT_F_NEWFORM` re-establishes all four enemy slots unconditionally; `break_combat_identity_comparison.py` reintroduces the rejected comparison and only the injected-state tests see it |
| AI25 | Diagnostic exit restores exploration | **PASS** | `world-combat`'s exploration-restored checks; START from the command phase exits cleanly and re-entry restores a full formation and party HP 48/34/60/999 |
| AI26 | Enemy action presentation is understandable | **PASS** | 024-E-R2 §B and §C2 — the acting enemy pulses three times, the struck enemy leaves once for twelve frames, DEFEND does not animate; Mesen `world-battle-anim`, 17 checks |
| AI27 | Party command responsiveness remains intact | **PASS** | `EmulatedBattleInterface`; `cb_sync_actor`'s ownership gate; the prompt and highlight now follow ownership (PR01–PR03) |
| AI28 | All protected resource constraints are satisfied | **PASS** | §3 below — zero new permanent RAM, reservation draw 105 of 124, protected surplus 13 untouched, 50 overlay spare bytes preserved |
| AI29 | Timing, NMI, mapper and execution invariants are preserved | **PASS** | water vblank **1,308 writes, 0 outside vblank, minimum 109 cycles**; `world-stress` mapper-shadow checks; one far call per logical iteration, nesting depth 1 |
| AI30 | Complete inherited regression coverage is retained | **PASS** | gate **1,495 of 1,495** with the 024-F additions, zero skips, inventory reconciled as set algebra |
| AI31 | Independent emulator qualification passes | **PASS** | Mesen **25 items / 2,416 checks / 0 failed**, including the new `world-battle-anim` |
| AI32 | The production artifact is reproducible | **PASS** | `world-validate` and `validate` both pass — each performs a complete second build and compares byte for byte; identities in §2 below |

### The AI carry-forward obligations, collected

AI06, AI09 and AI14 are NOT APPLICABLE because the mechanics they test do not
exist, and AI03 and AI04 carry limitations for the same reason. **No mechanic
was introduced to satisfy this table**, as 024-F directs. What a future
assignment inherits:

1. enemy abilities with resource costs → AI06 becomes testable;
2. an enemy all-target action → AI09;
3. enemy healing or resource restoration → AI14;
4. a third and fourth distinct behaviour repertoire → AI03 and AI04 become
   unqualified PASSes.

---

## 2. PC01–PC18 — the 024 resumption delegation

All eighteen **PASS**, unchanged since `M2F4_QUALIFICATION.md` §1, and
re-verified against the current candidate by the gate and the Mesen sweep. The
table is not restated here; PC06 and PC07 remain **authentic** (reached
through combat, not injection) and PC16's asset identity is re-confirmed by
CHR being byte-identical.

---

## 3. CR01–CR18 — 024-E-R1

All eighteen **PASS**, unchanged since `M2F4R1_CORRECTION.md`. CR16's figure
has moved with the inventory: **1,474 → 1,495**, and CR17's and CR18's
identities are superseded by §2 of the closure record, since 024-E-R2 changed
the artifact.

---

## 4. PR01–PR18 — 024-E-R2 §10

| ID | requirement | disposition | evidence / authority |
|---|---|---|---|
| PR01 | Command prompt appears only during legitimate interactive party ownership | **PASS** | measured **0 frames** showing the prompt without interactive ownership; `test_the_outcome_appears_after_the_animation_and_is_held` now asserts stage ACTIVE, `act_stage` 0, a party `act_actor` and a command-accepting phase at the moment it appears |
| PR02 | No stale party highlighting during enemy turns | **PASS WITH ACCEPTED LIMITATION** | `bt_highlight_on` is the scheduler's verdict; `EmulatedSchedulerActorAuthority` requires at least one enemy-owned frame to show no highlight. **Headquarters accepts the measured one-frame background-update latency** — and 024-F records that the residual was **two** frames until the names/cursor service order was corrected, one frame of which was service ordering rather than the queue |
| PR03 | No transient false command prompt between actions | **PASS** | the reading hold's expiry clears the line instead of publishing; the prompt is published at the ownership edge in `cb_sync_actor` |
| PR04 | Attacking enemy displays a localized animation | **PASS** | three pulses on the acting enemy, all four formations; Mesen `world-battle-anim` derived the region from pixels alone as **4×4 at (6,6)**, GRUB 0's authored footprint; R2 Executive validation |
| PR05 | Non-acting enemies remain unaffected | **PASS** | **0 neighbour changes** across all four formations; `test_nothing_outside_the_enemies_own_cells_is_ever_written`; `enemypaintall` discriminates |
| PR06 | Damaged enemy displays an identifiable impact reaction | **PASS** | one absence of twelve frames, distinct from the attack's three pulses; `bt_ehit` has a reader for the first time since M2-D |
| PR07 | Damaged party member displays an identifiable impact reaction | **PASS** | six sprites, two frames on and two off, five times across the unchanged 20-frame reaction |
| PR08 | Misses do not falsely trigger damage reactions | **PASS** | the producer is AF_APPLIED set and AF_MISSED clear, which a miss cannot satisfy; `test_a_missed_attack_leaves_the_rendered_figure_alone` |
| PR09 | Consecutive enemy actions remain visually distinct | **PASS** | the cadences are read off `bt_timer` and `anm_timer`, so they restart per action; `anm_shake` returns to the no-mark sentinel at every action end (Mesen `anim-nothing-hidden-after`) |
| PR10 | Weak pose is visibly distinguishable from idle | **AUTHORIZED DEFERRAL** | **Headquarters disposition: runtime qualification accepted, artistic readability transferred to CH002-D.** Runtime **6 of 6**; the artwork is the idle frame translated down three rows — 57 differing pixels once shifted against the breathing change's 42. Not an unconditional PASS |
| PR11 | Accepted KO presentation remains correct | **PASS** | KO precedence holds at the weak threshold (measured); `bt_pose_rest`'s ladder is KO > WEAK > idle and `break_pose_priority.py` discriminates |
| PR12 | Actual critical hits produce correct damage and visible feedback | **PASS** | **11 criticals in 355 landed hits, 3.10%** against the authored 2–4%; `CRITICAL` read out of the nametable on 432 frames; damage values 1, 4, 6, 10, 10, 13, 13, 28, 28, 28, 28 |
| PR13 | Visible HP remains synchronized with authoritative HP | **PASS** | the panel reads `cb_hp_*` and refreshes when damage applies; `panelstalehp` discriminates on the rendered digits |
| PR14 | Accepted animation pacing remains unchanged | **PASS** | 48 / 32 / 16 / 20 / 48 / 0 pinned as literals and mirrored into `support` and the Mesen harnesses by `HostBattleTimingMirror` |
| PR15 | Mapper, VRAM, timing and resource constraints remain satisfied | **PASS** | water vblank 109 cycles with 0 writes outside it; queue peaks 66 and 84 with `wtext_refused` 0; **the ratified resource amendments of 024-F §C and the painter restoration-boundary disposition are both included** — see §5 |
| PR16 | Protected regression inventory passes | **PASS** | **1,495 of 1,495**, zero skips |
| PR17 | Corrected candidates reproduce exactly | **PASS** | `8555df95…` and `a53e4347…`, each reproduced by a complete second build |
| PR18 | Controller-driven gameplay demonstrates all corrected behaviors | **PASS WITH ACCEPTED LIMITATION** | every measurement is controller-driven; `release-m2f4r2/REVALIDATION.md` walks all five observations. **The PR10 artwork deferral is explicitly identified there and here**: a playtester will still find the weak pose hard to read, and that is CH002-D's |

---

## 5. The painter restoration-boundary disposition — PR15

**Carried from 024-E-R2 §12a, and 024-F required it be completed.**

`bt_enemy_tick` re-reads `bt_enemy_want` when a paint pass completes instead
of capturing it at the start, so a pass that stayed open across a cadence flip
would record the wrong creature as blanked.

**R2 called this "a case nothing reaches". That was wrong, and the measurement
is now on the record:**

| formation | passes observed | longest pass open | shortest interval between screen-state changes |
|---|--:|--:|--:|
| 0 FOUR GRUBS | 42 | 1 frame | 3 frames |
| 1 MIXED | 42 | 1 frame | 3 frames |
| **2 THE WARDEN** | **64** | **2 frames** | **3 frames** |
| 3 COLOSSUS | 36 | 2 frames | 12 frames |

Deferral is **routine, not rare** — 30 of 42 in-pass frames on formation 0 had
a busy queue — and the WARDEN's margin is **one frame**, not a comfortable gap.

**Disposition: PASS WITH ACCEPTED LIMITATION.**

* **Occurrences: 0 in 184 observed passes** across all four formations, plus
  0 residue in more than forty animation events and the Mesen item's own
  end-of-action check that `anm_shake` is back to the no-mark sentinel.
* **The consequence is bounded and self-correcting.** A wrong record leaves
  one creature blanked; the next cadence flip starts a blank pass on an
  already-blank enemy, which is idempotent, completes, records it correctly,
  and the following flip restores it — so the transient is one cadence cycle,
  under 150 ms, and cannot persist.
* **A definitive fix costs about five bytes of bank 4** — encoding the pass
  direction in bit 7 of `anm_shake` so the completion needs no re-read — and
  **024-F §C authorizes no further growth**, bank 4's ceiling now equalling
  its occupancy. The fix is specified here so a future assignment can take it
  if Headquarters authorizes the bytes.
* **The oracle gap is closed rather than the code changed.**
  `EmulatedEnemyArtworkWarden` runs the residue and stranger-cell checks on
  the thin-margin formation, so a first occurrence fails the gate.

No production source was changed for this disposition, so the
Executive-accepted R2 artifact is preserved and no focused requalification is
required.
