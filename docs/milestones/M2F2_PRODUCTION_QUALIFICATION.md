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
| regression gate | see §7 |
| negative controls | **29 of 29 NC objectives reconciled, nothing unproven**; 11 production controls all discriminating |
| acceptance matrix | **QF01–QF18**, see §8; **I01–I42** retained and reconciled |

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
bytes.** §7.4 records that plainly rather than quietly: the Mesen items are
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
