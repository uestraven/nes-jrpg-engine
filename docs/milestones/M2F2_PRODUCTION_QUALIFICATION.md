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
| **production ROM** | **`4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85`** — **superseded for qualification purposes by `943ca552…`, the 022-E.3-R2 accounting correction; this artifact is PRESERVED and every retained historical result below describes it** |
| production PRG / CHR | `6e9dd529…` / `c14cf5ea…` (CHR **unchanged** from M2-F.1) |
| branch | `m2f-combatant-state` |
| protected `main` | `e1b17584b4de61463b1fab829e3db07bc40af694`, unchanged |
| protected M2-F.1 ROM | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`, unchanged |
| clean-build reproduction | an isolated build of `e5b4bd3` reproduces the ROM, PRG and CHR **byte-identically** |
| regression gate | see §6 |
| negative controls | **29 of 29 NC objectives reconciled, nothing unproven**; 11 production controls all discriminating; 2 reconciliation controls discriminating, 1 measured not applicable |
| independent emulator | **3 of 3 inherited items, 1,172 checks, 0 failed** — after the 022-E.3-R reconciliation; the first run's 118 failures are preserved |
| acceptance matrix | **QF01–QF18: 18 PASS**, see §7; **I01–I42** retained and reconciled |

---

## 1. What this qualification covers, and the one thing it does not claim

M2-F.2's production implementation was accepted conditionally by Headquarters
at the close of 022-E.2-R. This assignment resolves what that acceptance left
open: it re-derives every resource figure from the final link rather than
carrying one forward, executes the negative controls that were outstanding,
qualifies the functional behaviour against independently derived expected
state, runs the complete regression gate under the corrected subtest-aware
recorder, and reconciles every identifier.

**Independent-emulator agreement was the one thing this qualification could
not claim when it was first submitted, and it is now established.** §6.3
records the first run verbatim — two inherited items failing 118 checks — and
assignment **022-E.3-R** authorized their reconciliation; the result is
3 of 3 items passing 1,172 checks against this exact ROM, recorded in
`M2F2_MESEN_RECONCILIATION.md`. **The failures are preserved rather than
erased**, because what they showed is worth keeping: inherited coverage can
encode a superseded contract and read as a defect report.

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

Consequently **QF03 was BLOCKED at the close of 022-E.3**, and this
qualification was **not unconditional**. The failing output is retained
verbatim at `E3_mesen_battle_items.txt`.

> **RESOLVED BY 022-E.3-R.** Headquarters authorized the reconciliation; the
> two harnesses now assert M2-F.2's contract, all three items pass with 1,172
> checks and 0 failures against this same ROM, and **no assertion was removed
> or weakened** — 118 of 118 occurrences are ledgered, 0 classified as a
> production defect. QF03 is **PASS**. See
> `docs/milestones/M2F2_MESEN_RECONCILIATION.md`.

**And nothing here is evidence of a production defect.** START's menu-only
scope is not new — `6571598`'s `bt_input` already handled START in the menu
arm alone — and every behaviour the items dispute is covered, under the
verification emulator, by tests that await ownership and that passed.

---

## 7. Work package F — the Headquarters qualification matrix

Nine fields per row. Evidence classes follow CLAUDE.md §9 and are never
promoted: *host-verified* is the built artifact and the link; *emulation*
is the in-repo verification emulator; *independent* is containerised Mesen.
Totals are derived programmatically by
`python3 -I tools/count_acceptance_matrix.py docs/milestones/M2F2_PRODUCTION_QUALIFICATION.md QF 18`
— the same tool that derives I01–I42, generalised rather than copied.

| ID | Binding requirement | Method | Artifact | Evidence class | Expected | Actual | Verdict | Limitations / outstanding |
|---|---|---|---|---|---|---|---|---|
| QF01 | The production source revision is identified and nothing in `src/`, `config/` or the `Makefile` has moved since | `git diff` over the three trees; artifact hashing | `4e186eeb…` | host-verified | an empty diff and one named revision | `e5b4bd3`; `git diff e5b4bd3 HEAD -- src/ config/ Makefile` empty | **PASS** | the evidence revision is deliberately later; a document cannot name its own commit |
| QF02 | A clean build of that revision reproduces the designated candidate | isolated detached-worktree build via `tools/isolated_build.sh` | `4e186eeb…` | host-verified | byte-identical ROM, PRG and CHR | all three byte-identical; manifest differs only in the embedded commit identifier | **PASS** | `build_id` tracks the commit by design (CLAUDE.md §8); an earlier delivered manifest misdescribed its provenance and that is recorded, not erased |
| QF03 | No inherited coverage removed, weakened or semantically replaced without approval, and inherited coverage still executes | gate set algebra; re-execution of three inherited Mesen battle items; after 022-E.3-R, their authorized reconciliation | `4e186eeb…` | host-verified + independent | inherited items execute and agree | gate: 29 added / 1 removed, the removal a Headquarters-approved semantic replacement. Mesen, **first run: `world-battle` and `world-combat` FAILED, 118 occurrences of 1,145 checks** — preserved, not erased. **After the 022-E.3-R reconciliation: 3 of 3 items pass, 1,172 checks, 0 failed**, every changed assertion ledgered, **0 removed or weakened** | **PASS** | was **BLOCKED** at the close of 022-E.3 and is resolved by `M2F2_MESEN_RECONCILIATION.md`; the readiness predicate exists in two copies because the shared library was outside that assignment's authorized file list |
| QF04 | The complete production regression gate, all eleven zero-conditions, subtest-aware recorder | `make test-parallel`, 4 workers | `4e186eeb…` | host + emulation | 1,430 discovered, started, terminal, passing; zero of everything else; artifacts unchanged | **1,430 / 1,430 / 1,430 / 1,430**; 0 failures, errors, skips, expected failures, unexpected successes, missing, duplicated, unexpected, nonterminal; all six artifacts unchanged | **PASS** | parallel equivalence is established against passing runs only; the serial `make test` is retained as the reference |
| QF05 | The generator is the specified xorshift32 and the range mapper is unbiased, measured on the shipped routine | exhaustive drive of the real `rng_candidates` path with a stubbed generator | `4e186eeb…` | emulation | zero wrong acceptance decisions and zero out-of-range results | **12,032** (bound, byte) pairs over 47 bounds: 0 wrong acceptances, 0 wrong reductions, 0 outside `[0, n)`; 64 states, 0 mismatches against the (8, 9, 23) reference; the all-zero fallback reaches the designated seed | **PASS** | **the consumption protocol was added by 022-E.3-R2**: `rng_calls` was dormant at this qualification and now counts completed logical samples, re-qualified by RC01-RC07 and RC11 with R2 and S1 re-executed unchanged on the corrected module. Exhaustive over the 47 bounds the engine can request, not all 256; R2 drives the real routine precisely because 022-E.1 qualified a transcription instead |
| QF06 | Initiative is correct for every input and eligibility keeps its meanings | exhaustive over `(agility, raw byte)` and over all flag values | `4e186eeb…` | emulation | zero wrong values, zero outside 1..255 | **65,536** pairs, 0 wrong, 0 out of range, **5,880** saturating and **514** floored; **256** flag values with 0 wrong `participates` or `schedulable` verdicts | **PASS** | an absent slot has LIVE and ALIVE both clear, so those two checks are not independent on real data — which is why all 256 values are driven |
| QF07 | Each eligible combatant takes exactly one turn per round, and the round advances | instruction-level observation of complete rounds; per-invocation roll budget at the routine's entry address | `4e186eeb…` | emulation | zero duplicate consumptions, zero missing eligible combatants | **4 of 4** rounds complete, 0 duplicates, 0 missing; roll entries per invocation `[2,2,2,2,0]`, worst **2** against a bound of 2 | **PASS** | four rounds sampled, under an accelerated three-frame playback; not an exhaustive round census |
| QF08 | A completion claim consumes a turn only for the actor that owns it, and no invalid index publishes an actor | forged `anm_subject`; every invalid order entry and index driven | `4e186eeb…` | emulation | forged claim rejected, legitimate claim honoured, zero unsafe publications | forged: **neither** actor marked ACTED; legitimate: honoured; invalid entries **37** and indices `$08/$5A/$FE/$FF`: **0** unsafe publications | **PASS** | "unsafe" includes an *in-range* actor absent from the order — the case an invalid-actor count is blind to, and the case removing both bounds actually produces |
| QF09 | Input ownership and diagnostic precedence | bypass-controlled ownership harness; authentic diagnostic-authority harness; instruction-level write attribution | `4e186eeb…` | emulation | the gate discriminates and every actor publication comes from bank 5 | ownership **9 of 9** clean against **3 of 9** bypassed; diagnostic authority **15 of 16** authentic; **105** `act_actor` writes, every one from bank 5 | **PASS** | **D03 (ROUND_SORT) is qualified instrumented, 11 of 11, under explicit Headquarters authorization** — the stage does not survive to a frame boundary an authentic edge can reach; D04 is the authentic corroboration |
| QF10 | An empty opposing population holds safely and is not an outcome | 200 invocations with no living enemy | `4e186eeb…` | emulation | a bounded hold, no generator consumption, no outcome | stage ROUND_INIT, published actor `$FF` only, `rng_state` unchanged, `cb_round` never advances | **PASS** | this is explicitly **not victory**; §9.6 forbids victory and defeat and none is implemented |
| QF11 | The scheduler's actor reaches the screen through the existing presentation path and writes nothing it should not | staged pipeline observation; write-path attribution hooking the CPU's writes | `4e186eeb…` | emulation | every stage observed; no bank-4 write to scheduler state | all **seven** stages observed, none missing; bank-4 ledger `{anm_subject: 9, cb_turn: 18}` with **0** generator entries, **0** `rng_*` writes and **0** `act_actor` or `cb_flags` writes | **PASS** | the highlight follows the actor by **two frames** — a rendering-pipeline boundary, since the 48-byte redraw drains in the next vertical blank. NC20's oracle had to compare **writes**, not values |
| QF12 | Every negative-control objective is reconciled and correctly attributed | 29-objective reconciliation; 11 ROM-level production controls; anchors enforced from the gate | `4e186eeb…` | host + emulation | nothing unproven, every patch applies, every key selects tests | **26 executed discriminating, 2 prevented by construction, 1 reused, 0 positive-only, 0 unproven — 29 of 29**; **11 of 11** production controls discriminating | **PASS** | NC12 and NC29 are prevented by construction; NC19 is reused; 7 of 022-B's dispatch objectives are **retired with the candidates they tested**, with a recorded reason, and must be cited with that table |
| QF13 | Actual linked resource occupancy matches the ratified position, with no additional consumption | re-derivation from this build's `ld65` map and symbol table | `4e186eeb…` | host-verified | all fifteen ratified figures | all fifteen match exactly; bank 63 **4,305** of 4,310 with the draw asserted as an **equality**; **5 protected bytes unspent**; RAM draw **105/124**, surplus **13 untouched**, overlay **235/288** with 53 spare; **zero** new RAM, zero page, overlay field or CHR | **PASS** | the five unratified bank-63 bytes are protected, not an allowance; CHR is byte-identical to the accepted M2-F.1 image |
| QF14 | Execution, mapper, NMI, queue and stack invariants hold | complete-frame accounting over 900 battle frames, attribution by the stack pointer at entry | `4e186eeb…` | emulation | depth 1, one scene call per logical iteration, paired mapper transitions, no NMI mapper access, queue inside 84, no partial drain | peak nesting **1**; worst far calls per frame **2**, frames above it **0**; **one** scene call per logical iteration in all four classes over 599 iterations; R6 transitions paired (899/898 and 95/95); NMI mapper writes **0**; stack **23 of 256**; queue high-water **66 of 84** at NMI entry; partial drains **0** | **PASS** | sampled over 900 battle frames under one input cadence; the queue figure must be read at NMI entry, since a frame boundary always reads zero |
| QF15 | Complete-frame deadlines and water vertical-blank timing | `missed_count` as the engine's own oracle; instruction-level R0 write timing over four workloads × 16 phases | `4e186eeb…` | emulation | zero missed deadlines; zero rendering-enabled writes outside vertical blank; minimum above 100 cycles | missed deadlines **0**; **1,308** writes, **0** outside vertical blank, **0** partial drains; minima 113 / 113 / 115 / **109** | **PASS** | **109 is a 3-cycle decrease from M2-F.1's 112 and the binding workload moved back to state 9**; the cause is the 15-byte bank-63 growth relocating bank 62/63 code, and the specific indexed access **is not isolated**. 109 is a sampled minimum, not an allowance. 247 frames charge above 29,781 — the straddling instruction, largest overshoot 5 cycles |
| QF16 | The implementation's own acceptance conditions remain satisfied | retention of P01–P11; reconciliation of I01–I42 with I37 and I41 resolved explicitly | `4e186eeb…` | host + emulation | all retained, all reconciled | P01–P11 retained unchanged; I01–I42 **42 of 42**, totals derived programmatically; **I37 discharged** — its 7 outstanding control obligations are the controls executed in §3, leaving 0 positive-only; **I41 discharged** — §2.2 and §5.1 correct the manifest-provenance and RAM-ledger references this report previously carried wrongly | **PASS** | **I09 was reported PASS on evidence that did not establish it and is corrected by 022-E.3-R2** -- see `M2F2_RNG_ACCOUNTING_CORRECTION.md` §8; the original verdict and its evidence are preserved in the row itself. I37's discharge is the reason the reconciliation moved from "16 executed, 10 positively qualified" to "26 executed, 0 positive-only" |
| QF17 | The evidence is complete, raw and attributable | a dedicated evidence directory; archive verified against the required deliverable inventory **and** its own manifest after clean extraction | `4e186eeb…` | host-verified | every required deliverable present and every manifest entry verified | see §8 — inventory, manifest and archive identity recorded there | **PASS** | failed runs and their corrected reruns are retained deliberately, including two of my own bookkeeping errors and the failing Mesen output |
| QF18 | A proposed Executive candidate exists with exact identities and a checklist of the twelve observable behaviours | an isolated candidate package with ROM, manifest, checksums, checklist and attributable captures | `4e186eeb…` | host-verified | the exact ROM hash, the source revision, twelve checklist items, and no capture from another build | `release-m2f2-candidate/`, ROM `4e186eeb…`, source revision `e5b4bd3`, **12** checklist items, **2** attributable captures, **52 excluded** as another build's frames | **PASS** | the two captures come from `world-overlay`, the one inherited Mesen item that passes; a capture from a failing item may not be cited, so there are no battle-scene frames from this ROM. **Validation may not begin before Headquarters accepts this qualification** |

**Derived totals: 18 identifier rows, 18 classifiable verdicts, 0 missing, 0
duplicated, 0 outside the range — 18 PASS, 0 FAIL, 0 BLOCKED.**
`F_matrix_totals.txt` carries both derivations; I01–I42 remains **42 of 42**.

**The totals were 17 PASS / 1 BLOCKED when this qualification was first
submitted** and that is recorded rather than overwritten: QF03's row carries
both the failing first run and its resolution, and §6.3 keeps the finding in
full. Every mandatory category is now supported by evidence, so the 18/18 is
reported without a qualifier.

---

## 8. Work package G — evidence and the review archive

### 8.1 The evidence directory

`evidence/m2f2-qualification/` holds the raw output of every check quoted
above, by work package:

| file | what it is |
|---|---|
| `A1_provenance.txt`, `A2_reproduction.txt`, `A3_artifact_protection.txt` | source identity, the clean reproduction, accepted-artifact protection |
| `B1_rom_controls.txt`, `B2_nc20_control.txt`, `B4_nc_sweep.txt`, `B4_nc_sweep_rerun.txt`, `B4_combat_control.txt`, `B4_reconciliation.txt`, `nc20_presentation_isolation.txt` | the control sweeps, **including the failed first sweep** |
| `C_production_rng.txt`, `C_production_scheduler.txt`, `C_integrated_lifecycle.txt`, `C_input_ownership.txt`, `C_diag_authority.txt`, `C_diag_sort_instrumented.txt`, `C_diagnostic_transitions.txt`, `C_phase_authority.txt`, `C_scene_calls.txt`, `C_presentation_pipeline.txt`, `C_measure_production_playback.txt` | functional qualification |
| `D1_resources.txt`, `D2_frame_accounting.txt`, `D3_water_vblank.txt` | resources, execution invariants, timing |
| `E1_baseline_identities.txt`, `E1_final_identities.txt`, `E1_identity_reconciliation.txt`, `E2_gate.log` | the inventory and the gate |
| `E3_mesen_battle_items.txt`, `E3_mesen_summary.json` | **the failing independent-emulator output, retained verbatim** |
| `F_matrix_totals.txt` | both matrices' programmatic totals |
| `G_archive_identity.txt` | the review archive's path, byte size and SHA-256 |

### 8.2 The review archive

The archive is assembled by `tools/make_production_bundle.py` and contains the
deliverables §9 enumerates: the modified production sources including
`battle.s` and `battle_entry.s`, `config/engine-demo.json`, the exact
production-source and evidence revisions, this build's linked map, the symbol
and address evidence, the pinned toolchain identities, the reproducible build
instructions, the production artifact identities, every qualification driver,
the independent reference implementations, both identity inventories, the raw
qualification outputs, the negative-control mutations and their raw outputs,
the resource and timing evidence, both acceptance matrices, a complete
manifest, and the outstanding-condition record.

Completeness is checked **twice and differently**: against the required
deliverable inventory, and — after a clean extraction to a scratch directory —
against the archive's own manifest, entry by entry. Verifying only the second
would pass an archive that is internally consistent and missing a deliverable.

**A document cannot contain the hash of the archive that contains it.** The
archive's path, byte size and SHA-256 are therefore recorded in
`G_archive_identity.txt` and in the submission, for the same reason the
revision table does not name its own commit.

### 8.3 Corrected references, with the originals preserved

| corrected | what it said | what is true |
|---|---|---|
| the delivered manifest's provenance | `build_id 6571598+`, commit `83719eb`, `working_tree_dirty: true` | rebuilt clean: `build_id E5B4BD33`, dirty **false**, ROM unmoved |
| the implementation report's RAM ledger | BSS 686, committed 1,620, draw 97 | **BSS 694, committed 1,628, draw 105 of 124**, unallocated 420, surplus 13 |
| the water-vblank minimum | 112 at M2-F.1, production route binding | **109**, state 9 binding, re-measured here |
| the negative-control reconciliation | 16 executed, 10 positively qualified | **26 executed, 0 positive-only** |

None of the originals is erased; each is recorded beside its correction,
because a qualification that quietly repairs its own earlier numbers teaches a
reader to distrust the ones it did not touch.

---

## 9. Work package H — the proposed Executive validation candidate, and a disposition request

### 9.1 Candidate identity

| | |
|---|---|
| package | `release-m2f2-candidate/` |
| ROM | `jrpg-engine-demo.nes` |
| **SHA-256** | **`4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85`** |
| **production-source revision** | **`e5b4bd3319f861949e68dd417e23677306bbab26`** |
| manifest, checksums, checklist | `jrpg-engine-demo-manifest.json`, `SHA256SUMS.txt`, `README.md`, `PACKAGE.json` |
| attributable captures | **2**, both from `world-overlay`, the one inherited Mesen item that passes against this ROM |
| captures excluded | **52**, each rendered from a different ROM |

The package refuses to be written into any accepted release directory, and
refuses outright to package the accepted M2-F.1 ROM under an M2-F.2 label.

### 9.2 The checklist

Twelve items, one per observable behaviour §10 enumerates: battle entry;
individual acting-member progression; initiative-driven party order; command
and target responsiveness; cancellation without turn consumption; the active
member's highlight and ready-position transfer; existing action playback;
enemy placeholder progression; continuous round progression; environment and
formation diagnostics; battle exit and exploration restoration; and repeated
battles with visible stability.

**It states what is absent where a reader would otherwise fill the gap**: no
damage, no healing, no HP change, no functional enemy AI, no victory, no
defeat, no reward, no drop, no status effect doing anything, and no visual
damage reaction. An enemy's turn is a timed placeholder, and every enemy
figure is an unbalanced placeholder with no authorised balance parameter
behind it.

**Executive validation has not begun and may not begin before Headquarters
accepts this qualification.**

### 9.3 DISPOSITION REQUEST — inherited independent-emulator coverage

**Condition:** required semantic replacement of inherited coverage (§11).

Three inherited Mesen items were executed against this candidate.
`world-overlay` passes. `world-battle` and `world-combat` fail, 128 checks of
1,145, and **every failing check asserts a property of the M2-F.1 contract
that the accepted M2-F.2 implementation replaces** — cleared initiative and
tie keys, an identity-permutation order, a zero round and turn, a fixed RNG
seed, no published actor — or follows from a driver that presses as soon as
`bt_phase == BT_PHASE_MENU`, which under the scheduler no longer means the
input is owned.

**What is requested:** authority to update `qualify_world_combat.lua` and
`qualify_world_battle.lua` so that they assert M2-F.2's contract — a rolled
initiative, a sorted order, an advancing round, a consumed generator — and so
that the battle driver **waits for turn ownership** before pressing, the way
`support.wait_for_a_turn()` does on the Python side.

**What is not requested, and not done:** no production change. Nothing in this
finding indicates a production defect; START's menu-only scope predates
M2-F.2, and every disputed behaviour is covered by gate tests that await
ownership and pass.

**Until that authority is given:** no Mesen harness is modified, the failing
output stands as evidence, QF03 is **BLOCKED**, and this qualification is
**conditional**.

---

## 10. Outstanding conditions, assumptions and limitations

1. **QF03 was BLOCKED and is now PASS** — 022-E.3-R authorized the
   reconciliation and all three inherited items pass against this ROM. What
   remains outstanding from it is listed in
   `M2F2_MESEN_RECONCILIATION.md` §10: the readiness predicate exists in two
   copies, the reconciliation control driver is not anchored in the gate, and
   the publication gate is procedural rather than technical.
2. **D03 (ROUND_SORT) is qualified instrumented, not authentically**, under
   explicit Headquarters authorization. The stage does not survive to a frame
   boundary an unmodified controller edge can reach; D04 is the authentic
   corroboration and both reach the same `cb_diag_request` source.
3. **The water vertical-blank minimum is 109 cycles, down 3 from M2-F.1's
   112, with the binding workload back at state 9.** Above the 100-cycle
   escalation threshold, so no escalation condition arises — but it is a
   **sampled minimum, not an allowance**, and the specific indexed access that
   moved is not isolated. Re-measure after any change that moves bank 62 or 63
   code.
4. **Every cycle figure here is a sampled maximum, not a proven bound.** The
   costliest observed bank-5 invocation is 2,951 cycles against a calculated
   worst of 4,062; the difference is retries that did not occur.
5. **The demonstration cadence is not gameplay pacing.** A is pressed every
   other frame while a party actor waits, and playback is accelerated to three
   frames where a real animation is tens.
6. **Battle frames and exploration frames have not been measured together.**
   The 4,644-cycle exploration idle contains the 4,500-cycle reservation and
   is not spare capacity.
7. **Simultaneous production text rendering and world streaming remains
   unqualified** and unauthorised; nothing here changes that.
8. **The five unratified bank-63 bytes are protected, not an allowance**, and
   the host test asserts the draw as an equality so they cannot be taken
   silently.
9. **Parallel-gate equivalence is established against passing runs only.**
   Reproduce any future parallel failure serially before believing it.
10. **No combat mechanic exists.** No damage, healing, status processing,
    enemy behaviour, victory, defeat, reward or drop; `bt_ehit` is still
    written and never read; every enemy figure is an unbalanced placeholder.
11. **Inherited exploration behaviour is carried forward unchanged**, including
    SELECT cycling the diagnostic benchmark populations — a maintenance
    obligation before a demo release, not a defect.

---

## 11. Verdict

**The M2-F.2 production implementation is technically qualified.** It was
submitted conditionally, with QF03 BLOCKED pending a Headquarters disposition;
022-E.3-R authorized the inherited-harness reconciliation and QF03 is now
PASS, with the original finding preserved in full.

| | |
|---|---|
| production ROM | `4e186eeb48cf30de45e38bce5eed9f408387d7cf6cd4fb1c2aa634700acbaa85` |
| production-source revision | `e5b4bd3319f861949e68dd417e23677306bbab26` |
| regression gate | **1,430 / 1,430**, eleven zero-conditions met, artifacts unchanged |
| negative controls | **29 of 29** reconciled, nothing unproven; 11 of 11 production controls discriminating |
| functional qualification | 5/5, 12/12, 7/7, 9/9, 4/4, 3/3, 11/11 instrumented, 15/16 authentic |
| resources | every ratified figure matched; **zero** new RAM, zero page, overlay field or CHR |
| timing | 0 missed deadlines; 1,308 water writes, 0 outside vertical blank, binding minimum **109** |
| acceptance matrix | **QF01–QF18: 18 PASS**; I01–I42: 42 PASS |
| independent emulator | **3 of 3 inherited items, 1,172 checks, 0 failed**, after the 022-E.3-R reconciliation; the first run's 118 failures on stale inherited expectations are preserved in §6.3 |

Nothing is merged, tagged or published. `main` is unmoved at `e1b17584…`, the
accepted M2-F.1 ROM `d0f4dab7…` is untouched, and Executive validation has not
begun.
