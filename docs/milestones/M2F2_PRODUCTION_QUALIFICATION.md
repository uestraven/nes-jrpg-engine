# M2-F.2 — Initiative and Individual Turn Progression: formal production qualification

> **STATUS: formal technical qualification COMPLETE. Awaiting Headquarters
> technical acceptance.** Assignment 022-E.3. This document is the
> qualification record and is **not** an acceptance. Nothing is merged,
> tagged or published, Executive validation has **not** begun, and §10's
> candidate package is a **proposal** that may not enter validation before
> Headquarters accepts this qualification.

**NO COMBAT MECHANIC EXISTS.** M2-F.2 decides *who acts, in what order, and
when the round ends*. It implements no damage, no healing, no status
processing, no enemy behaviour, no victory, no defeat, no reward and no drop.
An enemy's turn is a timed placeholder. `bt_ehit` is still written and never
read.

| | |
|---|---|
| **production-source revision** | **`e5b4bd3319f861949e68dd417e23677306bbab26`** — the last revision in which `src/`, `config/` or the `Makefile` changed |
| evidence and documentation revisions | later commits on `m2f-combatant-state`; every one verified not to move the ROM |
| **production ROM** | **`4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85`** |
| production PRG / CHR | `6e9dd529…` / `c14cf5ea…` (CHR **unchanged** from M2-F.1) |
| branch | `m2f-combatant-state` |
| protected `main` | `e1b17584b4de61463b1fab829e3db07bc40af694`, unchanged |
| protected M2-F.1 ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`, unchanged |
| clean-build reproduction | an isolated build of `e5b4bd3` reproduces the ROM, PRG and CHR **byte-identically** |
| regression gate | see §6 |
| negative controls | **29 of 29 NC objectives reconciled, nothing unproven**; 11 production controls all discriminating |
| acceptance matrix | **QF01–QF18**, see §7; **I01–I42** retained and reconciled |

---

## 1. What this qualification covers, and the one thing it does not claim

M2-F.2's production implementation was accepted conditionally by Headquarters
at the close of 022-E.2-R. This assignment resolves what that acceptance left
open: it re-derives every resource figure from the final link rather than
carrying one forward, executes the negative controls that were outstanding,
qualifies the functional behaviour against independently derived expected
state, runs the complete regression gate under the corrected subtest-aware
recorder, and reconciles every identifier.

**What it does not claim is independent-emulator agreement for these exact
bytes.** §6.4 records that plainly rather than quietly: the Mesen items are
inherited coverage, they were last executed against an earlier ROM, and this
document does not quote a figure from that run as though it described this
build.

---

## 2. Work package A — provenance and reproducibility

### 2.1 A1 — source identity

**The production-source revision and the evidence revision are different
commits, and conflating them is how a qualification ends up describing a tree
nobody built.**

| | |
|---|---|
| production sources last changed | **`e5b4bd3319f861949e68dd417e23677306bbab26`** |
| `git diff e5b4bd3 HEAD -- src/ config/ Makefile` | **empty** |
| working tree at qualification time | clean except the evidence this assignment writes |

Evidence: `evidence/m2f2-qualification/A1_provenance.txt`.

### 2.2 A2 — reproduction

A clean isolated build of `e5b4bd3`, in its own detached worktree via
`tools/isolated_build.sh`, reproduces:

| artifact | result |
|---|---|
| `jrpg-engine-demo.nes` | **byte-identical** |
| `jrpg-engine-demo.prg` | **byte-identical** |
| `jrpg-engine-demo.chr` | **byte-identical** |
| `jrpg-engine-demo-manifest.json` | differs **only** in the embedded commit identifier |

The manifest difference is the build identifier, which comes from the git
commit by design (CLAUDE.md §8). **An earlier delivered manifest misdescribed
its own provenance** — `build_id 6571598+`, `working_tree_dirty: true` — and
that is recorded rather than erased; the rebuilt manifest reads
`build_id E5B4BD33` with `working_tree_dirty: false`.

No qualification-only compilation path is present in the shipped build:
`CB_QUALIFY_SEED` occurs **0** times outside its `.ifdef` guard and
`CB_FAST_PLAYBACK` **0** times.

Evidence: `A2_reproduction.txt`.

### 2.3 A3 — accepted artifact protection

| | |
|---|---|
| accepted M2-F.1 ROM | matches `d0f4dab7…` exactly |
| seven release directories plus `evidence/owner-validation/` | **0 files changed** |
| `main` | at `e1b17584…`, unmoved |

Evidence: `A3_artifact_protection.txt`.

---

## 3. Work package B — negative-control qualification

**"29 controls" is not a result; the per-control halves are.** 020-G §4's two
mandatory checks are enforced from the gate itself —
`HostNegativeControlAnchors` and `HostPythonDriverControlAnchors` apply every
control's patch to a copy of the sources and assert every driver key names a
test that exists and selects a non-zero number of tests.

### 3.1 Reconciliation

| | |
|---|---|
| executed and discriminating | **26** |
| prevented by construction (NC12, NC29) | 2 |
| reused from a prior sweep (NC19) | 1 |
| positive-control-only | 0 |
| **unproven** | **0** |
| total | **29 of 29** |
| additional mutation | NC05B, folded into NC05 |
| production (ROM-level) controls | **11, all DISCRIMINATING** |
| retired with a recorded reason | 6 + 7 dispatch objectives from 022-B |

Evidence: `B1_rom_controls.txt`, `B2_nc20_control.txt`, `B4_nc_sweep.txt`,
`B4_nc_sweep_rerun.txt`, `B4_combat_control.txt`, `B4_reconciliation.txt`,
`nc20_presentation_isolation.txt`.

### 3.2 Two bookkeeping errors of mine, preserved

The reconciler was written to disbelieve its own summary line, and it caught
both:

1. **Four renamed `_NCxx_superseded` keys inflated the total to 34 of 29.**
2. **NC26's first full sweep reported `THE PATCH DID NOT APPLY`** because the
   objective had been dropped from the parameterised table while NC25 was
   given its own script.

Both the failed sweep and the corrected rerun are retained. 022-E.3 §11
requires preserved failed evidence and this is it.

### 3.3 Attribution

Two drivers credited an arbitrary non-zero exit as "failed as required", and
the production driver credited a **missing script** (`can't open file`) that
way. Only the oracle's own `"<routine> did not return"` now counts as a
discriminating failure; anything else is reported as unexpected, and a missing
script returns zero selected checks. The three-way spelling of driver check
kinds (`Unit`/`Tool`, lower-case, and the combat driver's `E`/`B`) is parsed
by one anchor test rather than three.

---

## 4. Work package C — functional qualification

Every figure below comes from executing the **shipping** routines, not a
transcription of them. 022-E.1 established why: an exhaustive oracle over a
parallel implementation qualified the transcription and a biased modulo in the
real mapper passed it.

### 4.1 C1 — RNG and initiative (`qualify_production_rng.py`, **5 of 5**)

| check | result |
|---|---|
| R1 xorshift32 **(8, 9, 23)** against a reference | 64 successive states, **0** mismatches, 0 zero states |
| R2 the range mapper, **exhaustive on the real routine** | **12,032** (bound, byte) pairs over 47 bounds; **0** wrong acceptances, **0** wrong reductions, **0** results outside `[0, n)` |
| R3 the deterministic non-zero fallback | every all-zero and zero-assembling input reaches the designated seed `[123, 161, 158, 44]` |
| R4 **P05**, the coherent 16-bit frame-counter read | an NMI injected at **14** instruction boundaries, every injection verified to have fired; assembled pairs that were neither `($20,$FF)` nor `($21,$00)`: **0** |
| R5 counter wrap reaches the seed in both bytes | six driven values, **0** failures |

Initiative itself (S1) is exhaustive: **65,536** `(agility, raw byte)` pairs,
**0** wrong values, **0** outside 1..255, with **5,880** pairs saturating at
255 and **514** floored at 1 — both ends of the saturation contract
exercised.

### 4.2 C2 — round and turn progression (`qualify_production_scheduler.py`, **12 of 12**)

| check | result |
|---|---|
| S3 per-invocation roll budget | `roll_one` entries per invocation `[2, 2, 2, 2, 0]`, worst **2** against a bound of 2, counted at the routine's **entry address** |
| S4 eligibility | **256** flag values driven, **0** wrong `participates` or `schedulable` verdicts |
| S5 the compact order | holes, a FLED slot and a stale ACTED: `cb_order = [7, 4, 0, 2, 5, 255, 255, 255]`, 5 of 5 eligible, comparator order confirmed |
| S7 one turn each per round | **4 complete rounds**, **0** duplicate consumptions, **0** missing eligible combatants |
| S9 exact ties | all eight initiatives 83; order strictly descending on `(tie, −slot)` |
| S10 holes, a KO slot, mid-round ineligibility | published actors `[6, 0, 2]`, expected `[6, 0, 2]` |
| S2 exhausted retry budget | the sample **suspends** (stage ROUND_SORT, cursor 0) and **resumes unbiased** on the next acceptable byte |

### 4.3 C3 — completion freshness

| check | result |
|---|---|
| S11 a forged completion claim | actor 6 owned the turn, `anm_subject` forged to 0: **neither** actor marked ACTED; the legitimate claim still honoured |
| S12 an invalid order index | `$08`, `$5A`, `$FE` and the `$FF` sentinel each filling all eight positions: **0** unsafe publications |
| S6 an invalid order entry | **37** invalid entries across `$08–$FE`: **0** unsafe publications |

**S12 exists because S6 could not see NC25.** Removing both order-index bounds
is required to expose it — each masks the other — and S5 raises first on the
driven path, so S12 is driven directly and placed early. It caught actor `$00`
published while every order entry was `$08`: an *in-range* actor that is not
among the order's own entries, which an "invalid actor" count is blind to.

### 4.4 C4 — input ownership and diagnostic precedence

| harness | result |
|---|---|
| `qualify_input_ownership.py` | **9 of 9** on the candidate; **3 of 9** with the gate bypassed |
| `qualify_diag_authority.py` | **15 of 16** authentic |
| `qualify_diag_sort_instrumented.py` (D03) | **11 of 11** instrumented |
| `qualify_diagnostic_transitions.py` | **4 of 4** |
| `qualify_phase_authority.py` | **3 of 3** — 105 `act_actor` writes, **every one** from bank 5 |

**D03 is the one authentic check that does not pass, and that is the
Headquarters-authorized instrumented qualification, not a defect.** The
ROUND_SORT stage is transient: it does not survive to a frame boundary an
authentic controller edge can be aimed at. Four harness theories were tried
and disproved before that conclusion — acceptance judged one instruction in;
"the edge arrives a frame late", disproved by a single-frame probe reading
`pad1_new = 32` on the press frame; alternation releasing the button on the
one frame that mattered; and `tap()` running two frames outside the observer.
The authentic corroboration is **D04** — TURN_SELECT, equally transient,
qualified with an unmodified controller edge — and the shared
`cb_diag_request` source both stages reach.

**D12 confirms the correction the first implementation gate exposed**: START
is honoured only while `bt_phase == BT_PHASE_MENU`, so it cannot extend into
a phase M2-D never authorised it for.

**D14 measures why the edge is consumed on the common path**: 18 entries over
36 frames accepted 6 requests, with **0** frames accepting more than one —
and one video frame can carry **two** logical battle-loop iterations.

### 4.5 C5 — presentation integration

`qualify_presentation_pipeline.py`: all **seven** stages observed, none
missing. `bt_actor` is written on frame 6 and the highlight is visible on
frame 8 — a **two-frame pipeline**, because the 48-byte name redraw goes
through `stream_queue_bytes` and the NMI drains it in the next vertical
blank. That is a rendering-pipeline boundary, not latency to be removed.

`measure_production_playback.py` keeps **four distinct figures** and shows
they are consistent: the 32-frame timer constant, the 26-frame historical
comparative (**not reproduced and not claimed**), the 31-frame observed phase,
and the 33-frame felt latency. The observed phase never exceeds the constant
and the latency strictly exceeds the phase.

`qualify_scene_calls.py`: **one** scene call per logical iteration — and
*logical iteration* is the unit, not the video frame, because one frame can
carry two.

Evidence: `C_production_rng.txt`, `C_production_scheduler.txt`,
`C_integrated_lifecycle.txt` (**7 of 7**), `C_input_ownership.txt`,
`C_diag_authority.txt`, `C_diag_sort_instrumented.txt`,
`C_diagnostic_transitions.txt`, `C_phase_authority.txt`,
`C_scene_calls.txt`, `C_presentation_pipeline.txt`,
`C_measure_production_playback.txt`.

---

## 5. Work package D — linked resources and execution

### 5.1 D1 — the binding resource contract, re-derived from the final link

Every figure below is read from **this build's** `ld65` map and symbol table.
None is carried forward.

| Resource | Ratified | Measured | |
|---|---:|---:|---|
| Bank 4 | 2,773 B | **2,773 B** | ✓ |
| Bank 5 | 1,556 B | **1,556 B** | ✓ |
| Bank 63 world code | 4,305 B | **4,305 B** | ✓ |
| Incremental fixed-bank consumption | 15 B | **15 B** | ✓ |
| Cumulative fixed-bank consumption | 78 B | **78 B** | ✓ |
| Outer cumulative ceiling | 83 B | 83 B | retained |
| Protected unused fixed-bank bytes | 5 B | **5 B, unspent** | ✓ |
| Zero page | 166 B | **166 B** | ✓ |
| BSS | 694 B | **694 B** | ✓ |
| Committed internal RAM | 1,628 B | **1,628 B** | ✓ |
| Physically unallocated RAM | 420 B | **420 B** | ✓ |
| Permanent reservation draw | 105/124 B | **105/124 B** | ✓ |
| Protected unreserved surplus | 13 B | **13 B, untouched** | ✓ |
| Combat overlay allocation | 235/288 B | **235/288 B** | ✓ |
| Protected overlay surplus | 53 B | **53 B** | ✓ |

`resource_report.py`'s verdict is **HELD**: the draw is inside its
authorisation *and* the surplus is intact. Those are two assertions, not one,
because a flat `free >= 512` would report an authorised allocation as
violated.

**The five unratified bank-63 bytes are protected, not an allowance.** The
host test asserts the draw as an **equality**, not a bound — a `<=` would let
them be taken silently.

**M2-F.2 declared no new permanent state of any kind.** The scheduler's
working memory is **eleven `=` aliases** laid over `cmb_a` (8 bytes) and the
first three of `cmb_prod`, both established by M2-F.1:

| alias | offset | address |
|---|---:|---|
| `sort_n`, `sort_i`, `sort_j`, `sort_key` | 204–207 | `$056E–$0571` |
| `roll_slot`, `roll_left` | 208–209 | `$0572–$0573` |
| `rng_n`, `rng_thr`, `rng_v`, `rng_m`, `rng_nm1` | 210–214 | `$0574–$0578` |

Ownership boundaries reconfirmed: the model base is **`$04A2`** and its size
**235**, matching the ratified extent exactly, inside the M2-E overlay's 288
bytes at `$04A2–$05C1`; 75 symbols lie inside it; `ram_world.s` carries
**63 link-time `.assert` directives** and **65 `=` aliases**; and no `.res`,
`.segment` or label was added to it since the M2-F.1 source revision.

**Zero new CHR**: `c14cf5ea…` is byte-identical to the accepted M2-F.1 CHR.

Evidence: `D1_resources.txt`.

### 5.2 D2 — execution invariants

Measured over **900 battle frames** with complete-frame accounting, every
cycle charged to exactly one bucket by the **stack pointer at entry**, never
by a counter. The buckets sum to the frame in **900 of 900** frames.

| invariant | requirement | measured |
|---|---|---|
| far-call nesting | depth 1; nesting forbidden (022-B §4) | **peak depth 1**; frames above the 2-call bound **0** |
| far calls per frame | 1 scene call + the conditional dispatch = 2 | worst **2** |
| **scene calls per logical iteration** | exactly 1, whatever the class | **1×64 interactive, 1×489 playback, 1×16 enemy placeholder, 1×30 scheduler** over 599 logical iterations |
| phase-sensitive bank-5 entry | only while the turn stage permits it | R6 `0→5` **95**, `5→0` **95** — every entry paired |
| authorized maintenance dispatch | one initializer call inside `battle_compose`'s forced blank | confirmed by C2/C3's recomposition checks |
| mapper restoration | window A returns to the resource bank | R6 `4→0` **899**, `0→4` **898** — every transition paired and accounted |
| mapper access from the NMI | none (invariant 3) | **0** |
| switchable-bank dependency in the NMI | none | **0**; the handler runs entirely from fixed bank 63 |
| stack high-water | within the page | **23 of 256 bytes** |
| complete VRAM queue drainage | no partial drain | **0** partial drains across 1,308 sampled vblanks (§5.3) |
| the 84-byte queue ceiling | `Q_BUDGET_WORLD` = 84 | high-water **66 of 84**, sampled **at NMI entry** |
| missed deadlines | zero | **`missed_count` delta 0** |

**599 logical iterations over 600 frames, and that is the whole reason the
unit is the iteration.** One video frame can carry **two** logical
battle-loop iterations — measured directly, `bt_timer` stepping 32, 31, 29
across consecutive frame boundaries — so "calls per frame" and "calls per
iteration" are different questions and only the second is the convention's.

**247 frames charge a total above 29,781, and none missed a deadline.** That
is the straddling instruction: charging every cycle of an instruction to the
frame it *started* in, largest overshoot **5 cycles**. `missed_count` is the
engine's own oracle and it reports zero.

**The banked-callee bucket is not trampoline overhead.** 994 far-call entries
cost **148,106** cycles of trampoline (994 × the measured 149-cycle ABI); the
remaining **4,069,121** cycles in that bucket are the M2-D battle scene's own
body, which is bank-4 code executing inside a far call. Dividing the bucket by
the entry count would read as a five-fold inflation of the ABI.

Evidence: `D2_frame_accounting.txt`, `C_scene_calls.txt`.

### 5.3 D3 — timing

#### Workload identities, sample counts and extrema

| workload | frames / samples | worst ACTIVE cycles | margin vs 29,780 | mean ACTIVE |
|---|---:|---:|---:|---:|
| presentation playback | 714 | 10,444 | 19,336 | 5,858 |
| noninteractive scheduler work | 90 | **11,551** | **18,229** | 7,817 |
| interactive party input (owned command) | 89 | 10,752 | 19,028 | 9,327 |
| enemy placeholder progression | 7 | 8,915 | 20,865 | 8,902 |
| **all classes** | **900** | **11,551** | **18,229** | 6,421 |

ACTIVE is the frame total minus `wait_frame`, which is the idle spin by
definition — it sets `nmi_ready` and spins on `nmi_count`, so separating it
needs no heuristic. **Folding the spin into the main-loop bucket is what used
to make every frame read as ~29,780 and hide the margin entirely.**

| cost | measured |
|---|---|
| bank-5 scheduler invocations | 95; cheapest **61**, costliest **2,951**, mean **1,029** |
| bank-4 presentation calls | 899; cheapest **19**, costliest **332** |
| initiative construction | inside the costliest bank-5 invocation above |
| diagnostic transitions | §4.4, D16: **0** obsolete bank-5 entries after an invalidating request |
| exploration restoration | §4.4 L-series: the scene returns and the 288-byte overlay is reconstructed 256 + 32 |

**The earlier "240 interactive frames" was a rendering classification, not a
workload one.** Every battle frame has rendering enabled, so a
rendering-based classifier calls them all interactive — true, and silent about
what the frame did.

#### Two limitations stated rather than implied

**The sampled maximum is not a proven upper bound.** The costliest bank-5
invocation measured **2,951** cycles; the *calculated* worst roll invocation
is **4,062**. The 1,111-cycle difference is retries that did not occur — the
calculated figure pays the maximum retries the budget permits on both
combatants by construction, and this run paid whatever the real generator
produced.

**The demonstration's cadence is not a gameplay figure.** The confirmations
are real controller presses through `set_buttons`, polled by the engine's own
`input_poll` in the NMI, and no completion was injected — but A is pressed
every other frame while a party actor waits, which no player sustains, and
`PRES_FRAMES = 3` is an accelerated playback where a real animation is tens of
frames. The round rate in that window must not be read as pacing.

**No historical idle measurement is treated as an allowance.** The
4,644-cycle measured idle is not spare capacity: the 4,500-cycle reservation
sits inside it and the 144 cycles left over are already less than one far
call. These are battle frames, not exploration frames, and **nothing here
measured the two together**.

#### Water vertical-blank timing

`tools/measure_water_vblank.py`, instruction level, **16 authentic phase
offsets per workload**, vblank window cycles 27,394–29,670:

| workload | rendering-enabled R0 writes | outside vblank | minimum remaining vblank | partial drains |
|---|---:|---:|---:|---:|
| production route | 734 | **0** | 113 | 0 |
| synthetic state 0, player only | 184 | **0** | 113 | 0 |
| synthetic state 1, +2 NPCs | 191 | **0** | 115 | 0 |
| **synthetic state 9, 8 active / 3 rendered, moving** | 199 | **0** | **109** | 0 |
| total | **1,308** | **0** | **109** | **0** |

**THE BINDING FIGURE IS 109 CYCLES AND THE BINDING WORKLOAD MOVED BACK TO
STATE 9.** At M2-F.1 it was **112** with the production route and state 0
binding; it is **109** here with state 9 binding, which is where it was at
M2-D. The cause is understood and is the one CLAUDE.md records: M2-F.2 added
15 bytes to bank 63, so bank 62/63 code and tables relocated, and on the 6502
an indexed read costs one extra cycle when the index carries across a page.
**The specific access has not been isolated.**

**109 is above the 100-cycle escalation threshold, so no binding timing
escalation condition arises** — and 109 is a **sampled minimum, not an
allowance** for future vertical-blank work. Every minimum again coincides with
the 48-byte queue drain, in all four workloads.

Evidence: `D3_water_vblank.txt`.

---

## 6. Work package E — the complete regression gate

### 6.1 Identity reconciliation, by set difference

**A count would pass while running one test twice and omitting another**, so
the runner reconciles the inventory as set algebra over test identifiers and
treats missing, duplicated and unexpected as separately fatal.

| | |
|---|---|
| protected baseline (`21c4c711`) | **1,402** identifiers |
| final discovered inventory | **1,430** identifiers |
| **added** | **29** |
| **removed** | **1** |
| duplicated identifiers | **0** |

The one removal is
`test_emulated_battle.EmulatedBattleActiveCharacter.test_the_actor_cycles_only_through_occupied_slots`,
and it is a **Headquarters-approved semantic replacement** (the B1/B2 final
disposition): M2-D's manual actor cycle is retired, so a test asserting that
the player's LEFT/RIGHT walks the occupied slots asserts behaviour the
scheduler now forbids. Its replacement,
`test_the_retired_actor_cycle_cannot_alter_ownership`, is **stricter** — it
requires the gesture to change nothing at all. No inherited test was weakened
or removed without that approval.

Evidence: `E1_baseline_identities.txt`, `E1_final_identities.txt`,
`E1_identity_reconciliation.txt`.

### 6.2 The gate

`make test-parallel`, the complete inventory under the **corrected
subtest-aware outcome recorder**, 4 workers, 1,670.7 s wall clock, parallel
efficiency 0.84.

| required condition | result |
|---|---|
| every discovered test started | **1,430 of 1,430** |
| exactly one terminal outcome each | **1,430 terminal outcomes recorded** |
| failures | **0** |
| errors | **0** |
| skipped | **0** |
| expected failures | **0** (fatal to a full qualification) |
| unexpected successes | **0** |
| missing identities | **0** |
| duplicated identities | **0** |
| unexpected identities | **0** |
| nonterminal outcomes | **0** |
| protected artifact identities | all six **unchanged** |

**The recorder is the correction the implementation gate forced.**
`RecordingResult` had no `addSubTest`, so seven subtest-only failures were
recorded as *nonterminal* — 37 reported failures plus 7 nonterminal summing to
the 44 that actually failed. `HostGateSubTestOutcomes` pins the hook so a
subtest failure can never again be invisible to the inventory.

**The gate recipe begins `unset JRPG_QUICK`**, so the three 36,230-frame
stability runs cannot be skipped silently: a gate run reports zero skips and
this one does.

| artifact | after the gate |
|---|---|
| `jrpg-engine-demo.nes` | unchanged — `4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85` |
| `jrpg-engine-demo.map` / `.dbg` | unchanged |
| `m0-diagnostics.nes` / `.map` / `.dbg` | unchanged |

Evidence: `E2_gate.log`, plus `build/gate-parallel/worker-*.log`.

**Reproduce any parallel failure serially before believing it.** The serial
`make test` is preserved permanently as the reference and does not delegate to
the runner; `HostGateTargets` asserts that. No failure arose on this run, so
nothing needed serial reproduction.

### 6.3 Independent-emulator coverage, and a STOPPING CONDITION

**The inherited Mesen battle items had never been executed against an M2-F.2
ROM, and three of them were run here. Two FAIL, 128 checks of 1,145, and the
failures are preserved rather than repaired.**

| item | checks | result |
|---|---:|---|
| `world-overlay` | 58 | **PASS** |
| `world-battle` | 173 | **FAIL** |
| `world-combat` | 914 | **FAIL** |

#### What the 128 failing checks assert

| failing checks | the assertion |
|---:|---|
| 67 | a combatant's initiative or tie key is **non-zero** — M2-F.1 required them cleared |
| 35 | cursor, target or indicator state after a press the scheduler did not own |
| 6 | `cb_order` is **not** the identity permutation |
| 6 | `cb_round` / `cb_turn` have **advanced** |
| 6 | `rng_state` is **not** the approved fixed seed |
| 5 | `bt_phase` is not what a pre-scheduler driver assumed |
| 1 | an environment change wrote model bytes |
| 1 | an actor singleton is published |
| 1 | the driver never returned to MENU, so its START never applied |

**Every one of these is a statement of the M2-F.1 contract that M2-F.2's
accepted implementation deliberately replaces.** `qualify_world_combat.lua`
asserts, in the source, that `cb_init` and `cb_tie` are zero, that `cb_order`
is the identity permutation, that `cb_turn` and `cb_round` are 0, that
`act_actor` is cleared and that `rng_state` equals a literal approved seed.
M2-F.2 rolls initiative, sorts an order, advances rounds and consumes the
generator. **This is the same shape as "R0 is not a constant any more, and a
test assumed it was"** — correct behaviour failing a stale check.

The remaining 35 follow from a driver, not from a contract:
`qualify_world_battle.lua` presses as soon as `bt_phase == BT_PHASE_MENU`,
and under the scheduler **the MENU phase no longer means the input is
yours** — `cb_sync_actor` must first publish a scheduled *party* actor. The
Python side needed `support.wait_for_a_turn()` for exactly this reason and the
Lua side has no equivalent. `EmulatedBattleCommandCursor`, which awaits
ownership and reads the **nametable**, passes inside the 1,430-test gate.

#### The one check worth separating, because it looks like a contract breach

`env-preserves-model` reports that an environment change wrote **15 model
bytes at offsets {160–167, 185, 187, 204–207, 209}**. Resolved against the
symbol table those are **`cb_order[0..7]`, `cb_turn`, `act_actor` and the
sort/roll scratch** — the scheduler's own state, and **not one combatant
gameplay field**. The M2-F.1 obligation is that an environment change
preserves *every combatant gameplay field*, and no `cb_hp*`, `cb_flags` or
statistic byte moved. The item compares all 235 bytes, so it cannot express
that distinction; `EmulatedCombatEnvironmentPreservation`, which samples at
the initializer's return, passes in the gate and in the control sweep's
must-pass half.

#### Why this stops here

Correcting these items means **replacing inherited independent-emulator
coverage with assertions about new behaviour**. 022-E.3 §7 forbids removing,
weakening or semantically replacing an inherited test without separate
Headquarters approval, and §11 makes that a stopping condition. **No Mesen
harness has been modified.** A disposition request is at §9.

Consequently **QF03 is BLOCKED, not PASS**, and this qualification is
therefore **not unconditional** (§8's instruction). The failing output is
retained verbatim at `E3_mesen_battle_items.txt`.

**And nothing here is evidence of a production defect.** START's menu-only
scope is not new — `6571598`'s `bt_input` already handled START in the menu
arm alone — and every behaviour the items dispute is covered, under the
verification emulator, by tests that await ownership and that passed.
