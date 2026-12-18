# M2-F.4 — closure

Assignment 024-F. **Local integration and administrative closure only.** No
remote publication and no history rewriting is authorized, and none was
performed.

M2-F.4 spans assignment 024 and its corrective revisions 024-E-R1 and
024-E-R2, together with the presentation work BPI-001 and its R1 and R2
refinements that preceded them on the same branch.

---

## 1. What the milestone delivered

**Enemy AI, authentic party damage, and a combat presentation a player can
read.** Enemy turns execute autonomously through the shared resolver, select a
legal target, resolve damage against independent expectations, and present
themselves: the acting creature animates, the struck creature reacts, the
struck party member flickers, and the command prompt and name highlight follow
the scheduler's ownership rather than elapsed time.

**No mechanic was introduced to satisfy a closure table**, as 024-F directs.
Enemy abilities, healing, resource costs and all-target actions do not exist
and their criteria are recorded NOT APPLICABLE with carry-forward obligations.

---

## 2. Accepted artifacts

| artifact | identity |
|---|---|
| reusable engine | `8555df95e4064524ced2ad13e0d7bab714561b0957cda445c4a34376a1b4bbd1` |
| Celestina combat demo | `a53e4347cd5e3f5710d1c2a1d6481c808b0861a2e59219c6443877c21ae6a74a` |

* **Production-source revision:** `cd72702`, the last commit to change `src/`.
  Everything after it is tests, controls, evidence and documentation.
* **Manifests** carry build id `CD72702A`, which is that commit. The
  production ROM does **not** embed the build identifier — only the diagnostic
  ROM does — so a rebuild at a later commit reproduces the same ROM with a
  different manifest id. That distinction is why the ROM hash, not the
  manifest, is the artifact's identity.
* **Reproducibility:** `world-validate` and `validate` both pass. Each
  performs a complete second build and compares the artifacts byte for byte.
* **Checksums:** `release-m2f4r2/SHA256SUMS.txt`, verified against `build/`.
* **Executive validation:** the R2 candidate package is
  `release-m2f4r2/`, with `REVALIDATION.md` walking all five observations and
  naming the PR10 artwork deferral explicitly.

### Superseded identities, recorded rather than replaced

| when | engine | demo |
|---|---|---|
| 024-E-R1 | `1bfd4c5b…` | `5224d76a…` |
| 024-E-R2, first gate | `9867931e…` | `e8ea62c2…` |
| **024-E-R2, accepted** | **`8555df95…`** | **`a53e4347…`** |

The second pair was superseded by the highlight-ordering correction in
`cd72702` — a one-line reorder of `bt_update`'s draw chain. Earlier release
packages are preserved unchanged.

---

## 3. Qualification

| gate | result |
|---|---|
| regression inventory | **1,503 passed, 1 skipped** in the final full run; cause removed and re-verified — see below |
| independent emulator (Mesen 2.1.1) | **25 items, 2,416 checks, 0 failed** |
| negative controls | **63 active** across six drivers, **7 retired** with recorded reasons |
| determinism | `world-validate` and `validate` both pass |
| water vblank margin | **1,308 rendering-enabled writes, 0 outside vblank, minimum 109 cycles** |
| acceptance criteria | **86 of 86 dispositioned** — `M2F4_ACCEPTANCE_MATRIX.md` |

### The regression figure, stated as measured

**No single gate run has printed 1,504 of 1,504, and this record does not
claim one.** The final full run on the integrated revision
(`evidence/m2f4r2/gate-final-integrated.txt`, ROM `8555df95…`, 2,873 s wall,
four workers) reported:

> 1,503 passing against 1,504 expected, with **one UNEXPECTED SKIP** —
> `EmulatedEnemyArtworkWarden.test_no_other_enemy_changes_while_one_reacts`.

The cause was mine and is removed: the WARDEN class inherits the neighbour
test, which skips when a formation has no neighbour — correct for the base
class and an unexpected skip in a gate that requires zero. THE WARDEN is a
single-enemy formation, so the subclass now **asserts that premise** instead
of skipping, and its other skip path (a formation gesture that never arrives)
now **fails** rather than silently leaving the thin-margin oracles unrun.
`EmulatedEnemyArtworkWarden` re-verified standalone: **8 of 8, zero skips**.
Host tier re-verified: **711 of 711**. Canonical inventory: **1,504**.

**The full gate was not re-run for that one-test change**, which 024-F's "no
unnecessary broad qualification rerun is requested" sanctions, and the
remaining 1,503 results in that run describe this exact ROM — a test-file edit
does not touch the artifact. A reader who wants the single-line verdict should
know it would cost about fifty minutes and has not been paid.

### The 86 criteria, by disposition

| disposition | count | which |
|---|--:|---|
| PASS | 76 | the AI, PC, CR and PR criteria the mechanics support — including **AI17**, whose oracle limitation 024-F resolved |
| PASS WITH ACCEPTED LIMITATION | 6 | AI03, AI04, AI21, AI22, PR02, PR18 — and PR15's painter boundary |
| NOT APPLICABLE | 3 | AI06, AI09, AI14 — the mechanics do not exist |
| AUTHORIZED DEFERRAL | 1 | **PR10**, transferred to CH002-D by Headquarters |
| FAIL | 0 | |
| BLOCKED | 0 | |

---

## 4. Resource ledger, as ratified by 024-F §C

| resource | occupancy | ceiling | state |
|---|--:|--:|---|
| bank 4 (battle presentation) | **3,567** | **3,567** | **at the ceiling — no growth authorized** |
| bank 5 (combat execution) | 3,069 | 3,412 | 343 free |
| bank 6 (battle resources, window B) | 3,435 | 3,440 | 5 free |
| bank 63 (fixed) | 4,269 | 4,269 | at the ceiling, ratified 83/83 |
| combat overlay | 238 | 288 capacity | **50 protected spare, preserved** |
| ZEROPAGE | 166 | — | |
| BSS | 694 | — | |
| reservation draw | 105 | 124 | 19 remaining |
| protected surplus | **13** | must stay 13 | **untouched** |
| new permanent RAM | **0** | 0 | |
| CHR | 262,144 | 0 growth | byte-identical |

`HostM2f1ResourceMetadata` asserts bank 4 against its ratified ceiling and
requires the record to say it was ratified; bank 63 has carried the equivalent
assertion since M2-F.3. **No further fixed-bank growth is authorized**, and
bank 4's ceiling equalling its occupancy means any further growth in it fails
the gate rather than being discovered later.

---

## 5. Execution and timing invariants

| invariant | measurement |
|---|---|
| far calls per logical iteration | at most two, sequential, **nesting depth 1** (EX11) |
| mapper writes bypassing the module | **0** |
| missed frame deadlines | **0** |
| water bank write placement | **1,308 of 1,308 inside vertical blank**, minimum margin **109 cycles** of 2,276 |
| queue peak | 66 (menu column) and 84 (status panel), `wtext_refused` **0**, `str_overflow` **0** |
| stack depth | unchanged from M2-F.3's 23 of 256 |
| sprites per scanline | within the hardware's 8; the party's 28-pixel stagger is enforced at compile time |

The water margin's escalation threshold is 100 and it is **inside it by nine
cycles**. It is a **sampled minimum, not an allowance**, and must be
re-measured after any change that moves bank 62 or bank 63 code.

---

## 6. Recorded limitations carried forward

1. **PR10 — the weak pose's artistic readability.** Runtime accepted, artwork
   transferred to **CH002-D** by Headquarters. The frame is the idle frame
   translated down three rows.
2. **Victory and defeat do not exist.** A defeated formation or a wiped party
   holds safely and takes no further turns; there is no resolution
   presentation. START from the command menu leaves.
3. **The painter's restoration boundary.** `bt_enemy_tick` re-reads its own
   subject at pass completion; the WARDEN's margin is one frame. 0 occurrences
   in 184 passes, bounded and self-correcting, oracle in place, and a
   five-byte fix specified for whenever bank 4 growth is authorized.
4. **The WARDEN and the COLOSSUS show one half-painted frame at each blink
   edge**, because their artwork exceeds the 84-byte queue budget.
5. **The enemy paint's empty-frame gate is defence in depth whose necessity is
   not demonstrated** — removing it changed nothing across 10 events.
6. **AI03 and AI04 are limited by the repertoire**: the selectable set is
   {ATTACK, DEFEND} and two of the four authored behaviour classes are
   indistinguishable in effect.
7. **AI06, AI09 and AI14 are NOT APPLICABLE** — no enemy resource cost,
   all-target action or healing exists.
8. **WREN is deliberately the roster's outlier** (level 9, 999 HP, attack 40)
   so the 16-bit HP field is exercised by authored content; demonstration
   combat therefore ends quickly.
9. **Diagnostic controls are still mixed with gameplay controls** — the
   inherited M2-E obligation to separate them before a demo release stands.

---

## 7. Integration

* Local `main` was **47 commits behind with zero divergence**, so the
  integration is a **fast-forward** and no merge commit was manufactured.
* Annotated tag **`m2f4-complete`**, created at the closing commit. It was
  first created at `f5aa0f0` and **re-created** once the duplicate-turn
  control and its evidence were complete. Nothing was published and no commit
  was altered: `git diff f5aa0f0..HEAD -- src config assets` is **empty**, so
  the artifact at either point is the same, and the tag names the closing
  state rather than a point part-way through it.
* The accepted artifact is verified against the integrated revision by a clean
  rebuild.
* **All historical release packages are preserved unchanged**: `release/`,
  `release-demo/`, `release-m2d/`, `release-m2e/`, `release-m2f3-candidate/`,
  `release-bpi001/`, `release-bpi001-r1/`, `release-bpi001-r2/`,
  `release-m2f4/`, `release-m2f4r1/` and `release-m2f4r2/`.
* **Nothing is published.** No remote operation was performed and no history
  was rewritten.


---

## 8. Final Headquarters technical dispositions

Issued on the 024-F submission and binding on this record.

| subject | disposition |
|---|---|
| **painter restoration** | **ACCEPTED WITH LIMITATION for the current qualified workload.** Any subsequent presentation workload affecting queue contention **must reassess the one-frame margin**. The proposed five-byte corrective solution is **preserved for future authorization** |
| **regression qualification** | **Compositional evidence formally accepted.** A single-run 1,504 of 1,504 result **must not be reported** |
| **duplicate-turn qualification** | **RESOLVED.** The restored discriminating negative control is accepted |
| **weak pose** | **Runtime accepted**; artistic refinement remains assigned to **CH002-D** |
| **remaining combat mechanics** | all authorized deferrals and non-applicable criteria are **carried forward** |

**No further M2-F.4 engineering or Executive playtesting is required.**

### What the painter limitation obliges a successor to do

The margin is **one frame on THE WARDEN**, and it is conditional on the
*current* queue contention — 30 of 42 in-pass frames already carry a busy
queue. **Any presentation work that adds a per-frame VRAM producer to the
battle scene reassesses it**, by re-measuring:

1. the longest a paint pass stays open, per formation, and
2. the shortest interval between screen-state changes,

exactly as `M2F4_ACCEPTANCE_MATRIX.md` §5 tabulates them. A new producer that
makes paint frames scarcer widens the pass and narrows the margin from both
ends at once. The five-byte fix — encoding the pass direction in bit 7 of
`anm_shake`, removing the completion's re-read — is specified in §5 and is
**authorized for implementation only when bank 4 growth is**.

### The reporting prohibition, as a standing constraint

**A single-run 1,504 of 1,504 result may not be reported for this milestone.**
The accepted evidence is compositional: 1,503 passing in the final full run on
ROM `8555df95…`, the one unexpected skip's cause removed, the affected class
re-verified standalone at 8 of 8 with zero skips, the host tier at 711 of 711
and the canonical inventory at 1,504. Any future document that compresses that
into one figure is misreporting it.
