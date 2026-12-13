# M2-F execution architecture — technical qualification

**Assignment 022-B**, work packages B.2 / B.3 / B.4, with the interim
direction's four review items.

> **THIS QUALIFIES THE EXECUTION ARCHITECTURE ONLY.** No combatant
> initialization, initiative, damage, costs, statuses, enemy AI, Resonance or
> outcome mechanics exist. **No Executive acceptance is claimed and none has
> been received.** The RES/LCK allocation is deferred and **not implemented**.

| mark | meaning |
|---|---|
| **[MEASURED]** | observed from a built artifact or the reference emulator |
| **[QUOTED]** | taken from an accepted record, not re-measured here |
| **[CALCULATED]** | arithmetic over measured values |

**Evidence class** is stated for every claim: **production-authentic** (an
unmodified ROM driven only through the controller), **fixture-authentic** (an
isolated build) or **instrumented**. The dispatcher candidates are **isolated
qualification builds**, not production.

---

## 1. Baseline verification

| | |
|---|---|
| accepted production main | `e1b17584b4de61463b1fab829e3db07bc40af694` |
| accepted architectural assessment | `7a6532dfe746d3b6ed172f6f239e9787927940b6` |
| accepted production ROM | `3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba` |
| implementation branch | **`m2f-execution`**, from the accepted assessment revision |
| `main` | **not modified** |
| working tree at entry | clean |

**Preserved packages, verified unchanged** [MEASURED]: `release-m2e/` (7 of 7
checksums OK), `release-m2d/`, `release-engine/`, `release-demo/`, `release/`,
`evidence/owner-validation/`. Candidate artifacts occupy a **separate**
location, `release-m2f-candidates/`.

---

## 2. Specification addendum summary

`docs/milestones/M2F_SPECIFICATION_ADDENDUM.md` is work package B.1 and is
**authoritative over the two assessments** for the sections its §7 register
names. What it settles, in brief:

* **An entry of `act_tseq` is the unit of execution completion** — repeated
  hits on one combatant are repeated entries, and a random-target ability that
  draws the same target twice deals both hits.
* **Per-entry transient state may be re-derived by a replayed presentation;
  action-wide accumulated state may not.** `act_flags.missed` and
  `fully_negated` are per-entry in meaning and must be cleared **per entry**,
  or a negated first entry suppresses the second's mark application.
* **Revival needs an explicit eligibility exception** —
  `present AND (alive OR ability.targets_ko)` — and presence is never waived.
* **A secondary effect that KOs a bystander goes through the common KO
  lifecycle** and sets that recipient's `act_done` bit.
* **Status application precedes mark application**, so the KO check lands
  before the mark roll's `alive()` guard and "a mark cannot outlive its bearer"
  holds by ordering.
* **The fixed additive 0–23 initiative variance is WITHDRAWN**, replaced by an
  agility-scaled centred window with randomized ties (+8 overlay bytes, no
  permanent RAM). Distributions computed, not estimated.
* **Resonance rule 2**: an action that triggers a reaction against a target
  **cannot apply a replacement mark to that target in the same action** —
  implemented by setting `act_apply_done` at reaction commit, which makes the
  replacement unrepresentable.
* **The cap precedes the group penalty**:
  `single = clamp(0, 85, base + LCK/2)`, then `group = max(0, single − 20)`.
* Overlay ledger **235 of 288, 53 spare, zero permanent RAM**.

---

## 3. Resource relocation implementation (B.2)

### 3.1 What moved, and the finding

**All 3,365 bytes of bank 4's data moved to bank 6**, which the linker places
at **`$A000`** so it can be mapped into window B.

| | baseline | relocated | Δ |
|---|--:|--:|--:|
| bank 4 used | 6,020 | **2,655** | **−3,365** |
| bank 4 free | 2,172 | **5,537** | +3,365 |
| bank 6 (`BTRES`) | 0 | **3,365** | new |
| bank 63 (fixed) | 4,227 | **4,237** | **+10** |

[MEASURED, each build's own linker map]

> **THE RELOCATION NEEDED ZERO POINTER REWRITES.** Because bank 6 is linked
> for window B, an absolute `lda label, x` in bank 4 resolves to an `$A0xx`
> address and **every existing read works unchanged**. The M2-F assessment
> budgeted ~200 bytes of relocation overhead; the measured cost is **0**, and
> the only fixed-bank cost is the **10 bytes** of the two `mmc3_set_prg_b`
> calls.

### 3.2 Where the mapping is armed, and the assessment was one step late

The assessment said "before composition". **`battle_init_state` is the first
thing that reads a relocated byte** — it reads enemy records — so the mapping
is armed **before initialization**, immediately after exploration's fade-out.

It is held through initialization, composition, the fade-in, every interactive
frame, every recomposition and the fade-out. **`battle_restore` restores
`WORLD_BANK_MAPS` explicitly**, rather than relying on `load_scene`'s
`world_configure_banks`, so anything later added between the two cannot read
battlefield tiles as map data.

**That redundancy is load-bearing and it changed a negative control** — §10,
control 2.

### 3.3 Correcting the stale records

| record | said | **measured** |
|---|---|---|
| `prg_bank_roles` in `config/engine-demo.json` | "2-61: unallocated" | bank 4 holds the battle scene, **bank 6 now holds its resources**, bank 5 is reserved for combat execution |
| `chr_unit_roles` (from the M2-F assessment) | understates two background banks; calls units 22–23 unallocated | units 14–15 **122** tiles, 20–21 **109**, **22–23 118 and OCCUPIED** |

**No new CHR allocation was made**: the built CHR image is byte-identical to
the baseline's, `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1`
[MEASURED].

---

## 4. Candidate execution architectures (B.3)

Both are **isolated builds** — `make candidate-a`, `make candidate-b` — each
with its own artifact name, generated directory and object directory, so
neither can overwrite the production ROM. Verified: the production ROM is
byte-identical after both candidate builds [MEASURED].

Both link `src/world/combat_probe.s` into **switchable bank 5**: a bounded
synthetic arithmetic loop and a frame counter. **It is not combat** — no
combatant state, damage, initiative, statuses, AI, Resonance or outcomes — and
its bookkeeping lives in the overlay's **spare** region, so it allocates no
permanent RAM.

### Candidate A — unconditional alternating dispatch

The single per-frame far call alternates between bank 4 (presentation) and
bank 5, driven by **bit 7 of `bt_flags`** — the one free bit of an
already-allocated byte, so the dispatcher state costs **zero new RAM**.

**It needs an input latch.** On a compute frame bank 4 does not run, so
`bt_input` never sees `pad1_new`, which `input_poll` rewrites every frame.
`cp_latch_input` folds the frame's edges into a **one-byte coalescing latch**;
`bt_update` ORs it into `pad1_new` and clears it.

| the latch's contract | |
|---|---|
| ownership | written in bank 5 once per compute frame; consumed and cleared in bank 4 |
| capacity | **one byte**, bounded by construction |
| semantics | **coalescing, not queueing** — `ora`, so two presses of the same button between presentation frames are one edge |
| cost | 1 byte of the overlay's spare region, **zero permanent RAM** |
| **limitation** | **it does not preserve chronological order** — §5.2 measures the consequence |

### Candidate B — state-driven dispatch

The target is derived from `bt_phase` plus a countdown the phase itself arms.
**Presentation runs on every frame of every interactive phase**, so there is no
latch and no input cost at all.

**B's first draft hung, and the reason is architectural.** Dispatching every
playback frame to bank 5 froze `bt_timer` at 31 and the phase never left
playback — because **in M2-D the non-interactive phase is entirely presentation
work**: `bt_anim_tick` is the only thing that advances it and it lives in
bank 4. The baseline leaves playback after ~26 frames; the draft never left.

So bank 5 runs for a **bounded window armed on the edge into playback** —
4 frames — which adds a fixed offset **once** rather than halving the rate
`bt_timer` decrements.

> **FOUR FRAMES IS A QUALIFICATION MECHANISM AND IS NOT ESTABLISHED AS A
> COMBAT EXECUTION REQUIREMENT** — interim direction §1.

### Common constraints, all preserved [MEASURED]

| constraint | how |
|---|---|
| one scene-level far call per interactive frame | exactly one; only the *target* varies |
| **zero nested far calls** | the branches set `far_bank`/`far_addr` and converge on a **single** `jsr far_call` site, so `HostBattleSceneContract.test_no_single_path_makes_two_far_calls` keeps its full strength |
| no mapper writes from NMI | nothing added to the NMI |
| no switchable-bank dependency in NMI | the handler stays in fixed bank 63 |
| 84-byte VRAM queue budget | peak **66**, matching the accepted record |
| overlay ownership and reconstruction | unchanged; the probe writes only spare bytes |
| controller interaction semantics | **not altered to accommodate a dispatcher** — §5 |
| battle composition and presentation | byte-identical across all eight scenes — §6 |

---

## 5. Controller qualification (§7, and interim §2 and §3)

**Production-authentic**: unmodified ROMs, input only, no injected state.
Identical deterministic sequences on all three builds.
`evidence/m2f-execution/controller_edges.txt`,
`dispatch_ordering.txt`.

### 5.1 Edges, and the response oracle

The oracle is **`bt_cmd`**, which advances by exactly one per edge and wraps at
6 — so "moved by 2" is a duplicate and "moved by 0" is a loss, both
unambiguous. Single-frame presses are **exactly one frame**, so `input_poll`
sees one press and one release.

| | baseline | Candidate A | Candidate B |
|---|--:|--:|--:|
| single-frame taps | 24 trials | 24 | 24 |
| **lost** | **0** | **0** | **0** |
| **duplicated** | **0** | **0** | **0** |
| aligned to dispatch bit 0 | 12, 0 lost | 12, 0 lost | 12, 0 lost |
| aligned to dispatch bit 1 | N/A | **12, 0 lost** | N/A |
| 10 rapid taps, net cursor | 4 of 4 | 4 of 4 | 4 of 4 |
| down-then-up net | 0 | 0 | 0 |
| press during playback | **rejected, never fired** | rejected | rejected |
| stale edge across the entry fade | none | none | none |
| `act_pending` after the return | 0 | 0 | 0 |

**"Aligned to dispatch bit 1" is N/A rather than 0 for the two builds that do
not alternate** — the trial has nothing to run there, and reporting it as
"0 lost" would be the selected-no-tests shape.

**Two defects in this tool were found and fixed**: 12 rapid taps mod 6 is 0, so
the test passed identically whether twelve edges arrived or none (now 10, with
an assertion forbidding a multiple of six); and the bit-1 alignment reported
0 lost while running **zero** trials.

### 5.2 Ordered interaction semantics — Candidate A FAILS (interim §2)

The latch preserves which buttons were pressed and **not the order**, and
`bt_input` handles at most one action per pass — so two distinct edges arriving
**merged** lose one. A displacement check cannot see this: A-then-DOWN and
DOWN-then-A both move the cursor once.

**The oracle is the accepted baseline's resulting state** —
`(bt_cmd, bt_sub, bt_target, bt_phase, bt_flags)` — so the correct answer is
not something the tool has to predict. Divergence from the accepted build *is*
the defect.

| sequence, pressed on consecutive frames | baseline | Candidate A, first press on a **compute** frame | Candidate B |
|---|---|---|---|
| direction then confirm | `(1,0,0,3,0)` | **`(1,0,0,2,0)` — the confirm was DROPPED** | match |
| confirm then cancel | `(0,0,0,2,0)` | **`(0,0,0,4,0)` — the cancel was DROPPED** | match |
| opposing directions | `(0,0,0,2,0)` | match | match |
| confirm then direction (spans the phase change) | `(0,0,1,4,0)` | **`(1,0,0,2,0)` — moved the menu cursor instead** | match |
| direction, confirm, direction | `(1,1,0,3,0)` | **`(2,0,0,2,0)` — fails at BOTH parities** | match |

**Candidate A diverges on four of five ordered sequences. Candidate B matches
the baseline on all five.** [MEASURED]

The last row matters most: a three-press sequence on consecutive frames will
always land at least one pair across a compute/presentation boundary, so A's
divergence is **not** confined to an unlucky alignment.

### 5.3 Two latencies, reconciled (interim §3)

The interim direction is right that the first round of evidence contradicted
the playtest guide. **Both statements came from me and both were wrong**: that
tool checked the cursor only *after* advancing a frame, so a response inside
the press frame and one on the next frame both read as 1.

| | internal (`bt_cmd`) | **visible** (the menu region of nametable 0) |
|---|--:|--:|
| baseline | **0** | **1** |
| Candidate B | **0** | **1** |
| Candidate A, press on a presentation frame | 0 | 1 |
| **Candidate A, press on a compute frame** | **1** | **2** |

[MEASURED]

**Visible is always internal + 1**, because the cursor is a background glyph
published through the VRAM queue and drained by the **next** vertical blank.
**So Candidate A costs one extra frame on half of all presses** — the playtest
guide was right for half the cases and the first tool could not see it.

**No buffering mechanism was added to the approved interaction model.**
Candidate A's latch is a dispatcher-side mechanism with the contract in §4;
Candidate B adds none.

---

## 6. Presentation qualification (§8)

**Production-authentic.** The oracle is **equality with the accepted
baseline** across all eight (environment, formation) scenes: the whole of
nametable 0, the attribute table and all 256 OAM bytes, byte for byte. Read
from emulated PPU and RAM state — **a software model, not an emulator's video
output**. `evidence/m2f-execution/presentation.txt`.

| | scenes | nt diff | attr diff | OAM diff | live sprites | per-scanline |
|---|--:|--:|--:|--:|--:|--:|
| baseline | 8 | — | — | — | 24 | **2** |
| Candidate A | 8 | **0** | **0** | **5** | 24 | 2 |
| Candidate B | 8 | **0** | **0** | **0** | 24 | 2 |

**All three visited 8 distinct `bt_sel` values of 8 captured.**

> **TWO FIGURES IN THE FIRST RUN OF THIS TOOL WERE WRONG AND ITS OWN GUARDS
> CAUGHT THEM.** It reported eight scenes equal to the baseline while visiting
> **two** distinct scenes — **SELECT cycles the environment and B held +
> SELECT the formation**, and only SELECT had been pressed, so six of eight
> comparisons were the same scene again. And it reported a queue peak of
> **0**, which cannot be right when the menu column costs 66:
> **`str_qpeak` is the STREAMER's peak and reads 0 in a battle**, so the
> battle needs `ppubuf_len` sampled at NMI entry. Corrected to 8 of 8 and 66.

### 6.1 Candidate A's OAM divergence — characterised, not guessed

Seven bytes, **phase-dependent**, sampling A against the same baseline capture
at three consecutive frame offsets:

```
scene 0   A@t: 0   A@t+1: 0   A@t+2: 7
scene 1   A@t: 0   A@t+1: 0   A@t+2: 0
scene 2   A@t: 0   A@t+1: 0   A@t+2: 7
```

**Candidate A halves the rate of every scene-side timer**, including the
party's sprite animation, so at a given absolute frame the baseline has
advanced its pose cycle twice as far. Nametable and attributes match because
the static layout does not depend on time.

### 6.2 Animation duration and time base (§8's explicit requirement)

| | playback frames | of which bank 5 | **presentation frames** |
|---|--:|--:|--:|
| baseline | 26 | — | **26** |
| **Candidate B** | 30 | 4 | **26 — the approved duration, preserved exactly** |
| **Candidate A** | **58** | 35 | 23 |

[MEASURED]

> **UNDER CANDIDATE A THE ANIMATION MORE THAN DOUBLES** — 26 → 58 frames —
> which is precisely the hazard §8 names. Measured twice independently: the
> playback interval, and the sprite animation phase of §6.1.
>
> **Under Candidate B the presentation duration is unchanged and the +4 frames
> are the bounded resolution window and nothing else.** Resolution latency and
> presentation animation duration are separated and reported separately, as
> the interim direction requires.

### 6.2a Rendered Mesen output — baseline and Candidate B (022-B.1R §3)

**Independent-emulator evidence, pinned Mesen 2.1.1, production-authentic
driving.** `qualify_world_battle.lua` — the **same script** on both ROMs, so
the frames are comparable one for one. It captures command selection, ability
selection, targeting (single, all-target, ally and each enemy), **animation
playback**, every environment and formation, and **battle restoration**.

| | items | checks | failed | frames captured |
|---|--:|--:|--:|--:|
| baseline (relocation build) | 1 | **173** | **0** | 26 |
| **Candidate B** | 1 | **173** | **0** | 26 |

Evidence: `mesen_world_battle_baseline.log`,
`mesen_world_battle_candidate_b.log`, with the PNGs under
`build/evidence/authentic/`.

**15 of 26 frames are crc32-identical; 11 differ — and the split is not
arbitrary.** Every identical frame is captured **before any playback has run**;
every differing frame is captured **after at least one**.

> **THE DIFFERENCE IS THE PARTY'S IDLE-ANIMATION PHASE, AND IT IS MEASURED
> RATHER THAN ASSUMED.** Comparing the two builds' PPU state **after a
> completed playback** [MEASURED, `post_playback_ppu.txt`]:
>
> | | differing bytes |
> |---|--:|
> | nametable 0 | **0 of 960** |
> | attribute table | **0 of 64** |
> | OAM | **24 of 256** |
>
> **All 24 differing OAM bytes are at index `i mod 4 == 1` — the TILE byte.**
> Not one Y, attribute or X byte differs. So the party sprites are at
> **identical positions** with **identical palettes and flips**, showing a
> **different frame of the same walk cycle**: 24 bytes is exactly the four
> 16×24 members at six sprites each.
>
> Candidate B inserts 4 frames before playback begins, so after a playback the
> absolute frame number — and therefore the idle-animation phase — is offset
> by four. **This is the bounded resolution window being visible in a
> screenshot, not a rendering or layout difference.**

**§6's PPU-state comparison is retained as a separate oracle**, as §3 requires.
The two answer different questions: §6 reads nametable, attribute and OAM bytes
from a software model and found **0 OAM differences** across eight settled menu
scenes; this reads the framebuffer **an unrelated emulator actually drew**, and
found the animation phase that §6's settled sampling could not reach. **Neither
substitutes for the other, and the second is what caught the phase offset.**

**A limitation, stated:** "baseline" here is the **relocation-only** build
(`1da1f31d…`), which is the reference every candidate comparison in this report
uses. Rendered Mesen output for the **accepted M2-E ROM** (`3a78f482…`) is not
captured, because its linker map and debug file are not in this tree; the
relocation's equivalence to it rests on §7's banking qualification, the
byte-identical CHR and the 86 passing emulated battle tests.

### 6.3 Publication

| | `oam_dirty` longest run across frame boundaries | queue peak |
|---|--:|--:|
| baseline | **0** | **66** of 84 |
| Candidate A | 0 | 66 |
| Candidate B | 0 | 66 |

**No pending OAM update is ever stranded**, and the queue never exceeds
`Q_BUDGET_WORLD`. **OAM DMA is not assumed to occur every frame**: the NMI DMAs
from the shadow buffer, so a frame that does not rebuild the shadow leaves the
sprites where they were — which is why §6.1's divergence is a *timer* effect
and not a publication failure.

**Publication across a phase change** is sampled separately, in the two frames
immediately after a transition, because settled frames cannot see a stale
publication — the reason control 8 initially proved nothing (§10).

---

## 7. Banking and restoration evidence

**Production-authentic**, `evidence/m2f-execution/window_b_lifecycle.txt`.
**11 checks, 0 failed.**

| point | bank in window B |
|---|--:|
| boot / exploration | **1** |
| battle, composed and faded in | **6** |
| interactive | **6** |
| after recomposition | **6** |
| returned to exploration | **1** |
| exploration, walking | **1** |

And every read in `$A000–$BFFF` is attributed to the bank that was mapped:

| phase | reads | distinct | banks seen |
|---|--:|--:|---|
| exploration before entry (**control**) | 1,155 | 270 | **[1]** |
| entry: fade-out, map, init, compose, fade-in | 1,415 | 930 | **[6]** |
| interactive battle frames | 2,372 | 134 | **[6]** |
| recomposition | 1,050 | 25 | **[6]** |
| exit: fade-out, restore, `load_scene` | 2,864 | 405 | [1, 6] |
| exploration after return | 183 | 6 | **[1]** |

The exit shows both banks correctly: the battle's fade-out still reads bank 6,
and `load_scene` reads bank 1 after the restore. **The control's 1,155 reads
are what prove the probe discriminating** rather than silently broken.

**Resource-pointer lifetimes**: every pointer into the relocated data is built
and consumed within one routine — `bt_load`, `bt_palettes`, `bt_field`,
`bt_formation` — all inside a single far call, so **no pointer into window B
outlives a far call**.

**A probe defect worth recording**: the first version pressed START from the
TARGET phase, where `bt_input` does not handle it, and reported "the battle
never exited". **It did so on the accepted ROM too**, which is how it was
identified as a probe defect rather than a regression — and the loop that
waited for the exit did not verify it, so every later assertion would have
described a battle that never ended.

---

## 8. Complete resource measurements (§9)

`evidence/m2f-execution/resource_ledgers.txt`. Column 1 is **[QUOTED]** from
`M2E_QUALIFICATION.md` §9 — the accepted artifact is preserved, not rebuilt.
Columns 2–4 are **[MEASURED]** from each build's own map.

| | accepted M2-E | relocation only | Candidate A | Candidate B |
|---|--:|--:|--:|--:|
| zero page | 166 | 166 | 166 | 166 |
| OAM | 256 | 256 | 256 | 256 |
| PPU queue | 256 | 256 | 256 | 256 |
| BSS | 686 | 686 | 686 | 686 |
| committed | 1,620 | 1,620 | 1,620 | 1,620 |
| unallocated | 428 | 428 | 428 | 428 |
| **permanent allocation change** | — | **0** | **0** | **0** |
| bank 0 | 135 | 135 | 135 | 135 |
| bank 1 | 6,351 | 6,351 | 6,351 | 6,351 |
| bank 4 | 6,020 | 2,655 | 2,669 | 2,655 |
| bank 5 | 0 | 0 | 51 | 51 |
| bank 6 | 0 | 3,365 | 3,365 | 3,365 |
| **bank 62 FIXED** | 6,879 | 6,879 | 6,879 | 6,879 |
| **bank 63 FIXED** | 4,227 | 4,237 | 4,279 | 4,295 |
| overlay | 288 | 288 | 288 | 288 |
| stack depth | 16 [QUOTED] | **16** | **16** | **16** |

**Dispatcher state and its ownership:**

| | Candidate A | Candidate B |
|---|---|---|
| state | bit 7 of `bt_flags` (**existing byte**) + 1 latch byte | 2 bytes — a countdown and the previous phase |
| where | `bt_flags`; the latch in the overlay's spare region | overlay spare region |
| **permanent RAM** | **0** | **0** |

### 8.1 §4 of the interim direction, answered explicitly

> **The earlier +39 / +34 figures were INCREMENTAL, and they also moved when
> the candidates were restructured onto a single far-call site.**

| fixed bank 63 | incremental to the relocation | cumulative vs accepted M2-E |
|---|--:|--:|
| relocation only | — | **+10** |
| **Candidate A** | **+42** | **+52** |
| **Candidate B** | **+58** | **+68** |

**Bank 62 is unchanged in every column, so bank 63 is the whole of the
fixed-bank cost.** Candidate A additionally adds **14 bytes to bank 4**, which
is *switchable* and not subject to the fixed-bank authorisation.

> **SO CANDIDATE B COSTS 16 MORE FIXED BYTES THAN CANDIDATE A.** That reverses
> what the interim report implied, and it is recorded plainly because §11
> forbids choosing a candidate on resource consumption alone — here the
> cheaper candidate is the one being rejected.

---

## 9. Frame and vblank timing (§9)

### 9.1 The escalation gate: water-vblank margin

| | |
|---|--:|
| accepted M2-E | **109** cycles [QUOTED] |
| **relocation only** | **109** cycles [MEASURED] |
| rendering-enabled writes outside vblank | **0** of 1,308 |

`evidence/m2f-execution/water_vblank_reloc.txt`. **No escalation**: the
threshold is 100 and the margin did not move, despite relocating 3,365 bytes
out of bank 4 and adding 10 bytes to bank 63.

### 9.2 Battle frame, complete NMI-to-NMI accounting

| | worst measured battle-frame idle |
|---|--:|
| M2-F assessment baseline | 19,873 [QUOTED] |
| **relocation only** | **19,878** [MEASURED] |

Zero overruns, zero incomplete frames, every frame reached `wait_frame`.

### 9.3 Determinism

| | |
|---|---|
| relocated production ROM | `1da1f31d5496934516a3115e471945391e458d75a2a13fad75634d3e7b0ce947` |
| second complete build | **byte-identical** — `determinism check passed` |
| CHR | `c14cf5ea…` — **identical to the baseline's** |

---

## 10. Regression and negative-control results (§10)

### 10.1 Regression

| suite | result |
|---|---|
| host tests | **614, OK, zero skips** [MEASURED] |
| emulated battle, production ROM | **86, OK** [MEASURED] |
| gate inventory | **1,287**, unchanged |

Unrelated full combat qualification was **not** required, per §10.

### 10.2 Negative controls — 9 of 9 required objectives

Driver `tools/run_dispatch_controls.py`. Every control must satisfy **all
three** of 020-G §4's requirements: the patch must apply, the must-fail check
must fail **through a named marker** rather than by any non-zero exit, and the
must-pass key must select a **non-zero** number of tests.

**All nine anchors were verified against a copy of the current sources before
any build: 9 of 9 apply exactly once.**

**9 of 9 DISCRIMINATING.**

| # | control | the defect | must FAIL — and through what | must PASS |
|--:|---|---|---|---|
| 1 | `res_bank_wrong` | maps the map bank instead of the battle resource bank | `qualify_battle_res_bank.py`, naming **`is bank 1, want 6`** | `HostBattleSceneContract` — 16 passed |
| 2 | `res_bank_stale` | **both** window-B restores removed | same tool, naming **`is bank 6, want 1`** | 16 passed |
| 3 | `dispatch_every_frame` | B spends the whole playback phase in bank 5 | `qualify_dispatch_ordering.py`, naming **`never left`** | 16 passed |
| 4 | `dispatch_two_far_calls` | two far-call sites in one routine | `HostBattleSceneContract` — 16 selected, failed as required | `HostApprovedFadeRamp` — 5 passed |
| 5 | `latch_absent` | A stops capturing edges on a compute frame | `qualify_dispatch_input.py`, naming **`PROBLEM`** | 16 passed |
| 6 | `latch_not_cleared` | the latch is folded in forever | same tool, naming **`PROBLEM`** | 16 passed |
| 7 | `playback_input_deferred` | a press during playback fires on the menu's return | same tool, naming **`DEFERRED`** | 16 passed |
| 8 | `publication_stale` | the window arms on every phase change | `qualify_dispatch_presentation.py`, naming **`PROBLEMS`** | 16 passed |
| 9 | `animation_cadence` | the window re-arms inside playback | `qualify_dispatch_ordering.py`, naming **`CADENCE FAIL`** | 16 passed |

**Every patch applied. Every must-fail named its intended assertion rather
than merely exiting non-zero. Every must-pass key selected a non-zero number
of tests** — 16, or 5 for `HostApprovedFadeRamp`.

**The authoritative final record is
`evidence/m2f-execution/negative_controls_final.txt`**, which carries both
columns side by side. **The initial NOT PROVEN evidence is retained, not
replaced**: `negative_controls_first_sweep.txt` holds the first sweep verbatim
and `negative_controls_rerun.txt` the four re-runs.

### 10.3 Four controls initially proved nothing, and all four were my oracles

> **READ THE PER-CONTROL HALVES, NOT THE SUMMARY.** The first sweep reported
> 5 of 9. Every one of the four failures printed "the tool exited 0" — and in
> every case **the defect was real and the oracle was watching it happen**.

| control | what the oracle did | the hole |
|---|---|---|
| `dispatch_every_frame` | printed `jrpg-candidate-b never left` and **exited 0** | a playback that never completes was treated as missing data, not a failure |
| `animation_cadence` | the same | the same |
| `publication_stale` | reported **0 differences** | the tool settled 20 frames before capturing; the defect only shows in the frames **immediately after a phase change** |
| `res_bank_stale` | reported no defect, **correctly** | the control removed **one of two independent guards** — `battle_restore` restores the map bank as well, which is deliberate |

All four are corrected: a hang now fails; publication is sampled **across** a
phase change; and the stale-mapping control removes **both** restores, which is
the only way the defect is reachable. Re-verified on the unpatched tree: both
tools still exit 0 with 0 differences.

---

## 11. Candidate comparison (B.4)

All figures **[MEASURED]** unless marked.

| criterion | accepted baseline | Candidate A | **Candidate B** |
|---|---|---|---|
| **input latency, internal** | 0 frames | **0 or 1** — 1 on half of presses | **0 frames** |
| **input latency, visible** | 1 frame | **1 or 2** — 2 on half of presses | **1 frame** |
| **lost eligible input events — ISOLATED single-edge trials** | 0 of 24 | 0 of 24 | 0 of 24 |
| **lost eligible input events — ORDERED sequences** | **0** | **2 PRESSES DROPPED** — a confirm and a cancel | **0** |
| **duplicate input events** | 0 | 0 | 0 |
| **incorrectly deferred input** | 0 | 0 | 0 |
| **ordered interaction semantics** | reference | **FAILS 4 of 5 sequences** | **matches all 5** |

> **THE TWO LOSS ROWS MUST BE READ TOGETHER.** Candidate A loses **zero**
> isolated single-frame edges — that row is a genuine pass and it is also the
> row most likely to be misread. Its latch preserves every *button bit*. What
> it does not preserve is *order*, and two of the five ordered sequences
> therefore **lose a press outright**: `direction then confirm` drops the
> confirm and `confirm then cancel` drops the cancel. **A single-edge loss
> count of 0 is not evidence that input is not lost.**
| presentation cadence | every frame | **every other frame** | **every frame of every interactive phase** |
| **animation timing** | 26 presentation frames | **58 playback frames — more than doubles** | **26 presentation + 4 resolution** |
| nametable / attribute equality, 8 scenes | reference | 0 / 0 | **0 / 0** |
| OAM equality, 8 scenes | reference | **differs on 5 of 8** (timer rate) | **0 of 8** |
| **worst sampled battle-frame idle** | 19,873 [QUOTED]; **19,878** on the relocation build | **20,385** | **19,853** |
| stack depth | 16 [QUOTED] | **16** | **16** |
| **dispatcher RAM** | — | 1 bit + 1 byte, **0 permanent** | 2 bytes, **0 permanent** |
| **additional fixed-bank PRG** | — | **+52 cumulative** | **+68 cumulative** |
| **water-vblank margin** | 109 [QUOTED] | 109 (relocation build) | **109 measured on B itself**, 0 writes outside vblank |
| mapper restoration | reference | correct | correct |
| regression | reference | 614 host OK | 614 host OK |
| far-call contract | one per frame | **one per frame, no nesting** | **one per frame, no nesting** |

---

## 12. Recommended execution architecture

### **RECOMMENDED: Candidate B — state-driven dispatch.**

**On evidence, not on preference and not on cost — B is the more expensive of
the two in fixed PRG.**

| why | measured |
|---|---|
| **A loses ordered interaction semantics** | A diverges from the accepted baseline on **4 of 5** ordered sequences; two of them **drop a button press outright**. B matches on all five |
| **A doubles the animation** | playback 26 → **58** frames, and the sprite animation phase diverges by 7 OAM bytes. §8 explicitly forbids durations that unintentionally double. B preserves 26 exactly |
| **A costs a frame of latency on half of all presses** | internal 0 → 1, visible 1 → 2. B costs nothing |
| **B needs no buffering mechanism at all** | A needs a latch whose documented limitation is that it does not preserve order — which is the defect above |
| **B keeps the approved interface byte-identical** | nametable, attributes and OAM all 0 differences across 8 scenes; A differs in OAM on 5 |

**What B costs, stated plainly:** **+16 fixed bytes more than A** (+68 vs +52
cumulative), **2 bytes of dispatcher state** in the overlay's spare region, and
a **4-frame resolution latency** at the start of playback — bounded, armed on
an edge, and added to a phase that already ignores input.

**Neither candidate is disqualified by a hard constraint.** Both preserve one
far call per frame, zero nesting, the NMI rules, the queue budget, overlay
ownership and mapper restoration. The recommendation rests on **interaction
correctness and presentation fidelity**, where the difference is not marginal.

---

## 13. Additional fixed-bank authorization request

> **REQUESTED, AND REQUIRED EVEN THOUGH EVERY OTHER TEST PASSES** — §3 and §9.

| item | bank | bytes | status |
|---|---|--:|---|
| the relocation's two `mmc3_set_prg_b` calls | **63 (fixed)** | **+10** | **implemented**; authorization requested |
| Candidate B's dispatcher | **63 (fixed)** | **+58** | isolated build only; **authorization requested if B is adopted** |
| **total if B is adopted** | **63** | **+68** | |
| bank 63 after | — | **4,295 of 8,192** | **3,826 unused — see below** |
| bank 5 combat execution | 5 (switchable) | 51 (probe only) | no fixed-bank implication |
| bank 6 battle resources | 6 (switchable) | 3,365 | no fixed-bank implication |

### 13.1 The bank-63 arithmetic, reconciled

**4,295 and 3,826 do not sum to 8,192, and the missing 71 bytes are
allocated.** [MEASURED, Candidate B's own map]

| | range | bytes |
|---|---|--:|
| `CODE` | `$E000–$E5D4` | 1,493 |
| `RODATA` | `$E5D5–$E614` | 64 |
| `WORLD2` | `$E615–$F00F` | 2,555 |
| `WORLDRO2` | `$F010–$F0C6` | 183 |
| **subtotal — what the ledger's "bank 63" row counts** | | **4,295** |
| `DMCSAMPLE` | `$FF00–$FF40` | **65** |
| `VECTORS` | `$FFFA–$FFFF` | **6** |
| **total allocated** | | **4,366** |
| **total unused** | | **3,826** |

**The 71 bytes are `DMCSAMPLE` (65) and `VECTORS` (6)** — both allocated at
fixed addresses near the top of the bank, and both excluded from the ledger's
world-code row because they are not world code.

**Total unused capacity and usable free runs happen to be equal here, and that
is not guaranteed:**

| free run | range | bytes |
|---|---|--:|
| run 1 | `$F0C7–$FEFF` | **3,641** |
| run 2 | `$FF41–$FFF9` | **185** |
| **total in runs** | | **3,826** |

So **nothing is stranded** in Candidate B's layout: every unused byte is in one
of two contiguous runs. But `DMCSAMPLE` and `VECTORS` **fragment** the bank,
and a future allocation larger than 3,641 bytes would not fit despite 3,826
being free. **The usable figure is the largest run, 3,641 — not 3,826.**

**Qualifying a candidate does not approve its fixed-bank cost** — §3 is
explicit, and this request is separate from the qualification result.

---

## 14. Executive comparison instructions

`release-m2f-candidates/`, with a playtest guide. **Four** ROMs, not the three
§12 asks for: `01-relocation-only` isolates the relocation from the dispatcher,
so the Executive can rule it out before judging candidates.

| file | SHA-256 |
|---|---|
| `00-accepted-m2e-baseline.nes` | `3a78f482…` |
| `01-relocation-only.nes` | `1da1f31d…` |
| `02-candidate-a-alternating.nes` | `05ce6324…` |
| `03-candidate-b-state-driven.nes` | `1e8b39d8…` |

`SHA256SUMS.txt` verifies 5 of 5. Reproducible: `make world`,
`make candidate-a`, `make candidate-b`; `make validate` performs a complete
second build and compares byte for byte.

**The two things most worth the Executive's attention**, both now with
measurements behind them: a **single deliberate tap** (A costs a frame on half
of them and drops a press when combined with a second button), and whether the
attack animation *feels* the same duration (A's takes more than twice as long).

**No Executive acceptance is claimed.** The comparison may proceed
independently of this qualification.

---

## 15. Remaining risks and limitations

| # | item |
|--:|---|
| **R1** | **Bank 5 holds a synthetic workload, not combat.** Nothing here qualifies a real action's resolution cost, and the 4-frame window is sized to the probe. A combat implementation must measure its own cost and re-size the window. |
| ~~R2~~ | **CLOSED by measurement.** Worst battle-frame idle: relocation **19,878**, Candidate A **20,385**, Candidate B **19,853** — so B's dispatcher costs about **25 cycles** of a frame with ~19,850 idle, and A's *higher* figure is simply the frames on which it does not present. Zero overruns on all three. |
| **R3** | **Screenshot and frame-sequence evidence for the candidates is the Executive package, not an automated Mesen capture.** The presentation oracle here is a software rasterisation of PPU state — nametable, attributes and OAM — not an emulator's video output. Said plainly, as the project requires. |
| ~~R4~~ | **CLOSED for Candidate B by measurement**: minimum remaining vblank **109 cycles**, **0 of its rendering-enabled writes outside vblank**, across all four workloads (113 / 113 / 115 / 109). Unchanged from the accepted figure despite bank 63 moving 58 bytes. **Not measured on Candidate A**, which is not the recommended candidate. |
| **R5** | **Candidate A's OAM divergence is characterised as a timer-rate effect** from three sampled offsets across three scenes. It is consistent and explained, but it is a sample. |
| **R6** | **`prg_bank_roles` and `chr_unit_roles` remain stale in `config/engine-demo.json`.** §5 asked the CHR records be corrected against measured ROM contents; the measurements are in §3.3 and the **configuration was not modified**, because changing allocation policy is not within this assignment. Recommended as a documentation change. |
| **R7** | **The latch's ordering limitation is inherent to a one-byte coalescing buffer**, not an implementation defect. A queue that preserved order would need capacity, ownership and overflow semantics — and would be a change to the approved interaction model, which §7 forbids. |

**Every M2-E limitation remains in force**, including no functional production
consumer of the overlay and the visibility accessor needing hardening before an
emulator upgrade.

---

## 16. Changed files and repository status

| file | kind |
|---|---|
| `tools/gen_linker_cfg.py` | bank 6 linked at `$A000`; the `BTRES` segment |
| `tools/gen_world_assets.py` | the generated battle data emits into `BTRES` |
| `src/world/world.inc` | `BATTLE_BANK_RES = 6`, `COMBAT_BANK = 5` |
| `src/world/battle.s` | the interface strings moved to `BTRES`; Candidate A's latch consumption under `.ifdef` |
| `src/world/battle_entry.s` | the window-B map and restore; both dispatchers under `.ifdef` |
| **`src/world/combat_probe.s`** | **new** — the qualification-only bank-5 workload |
| `Makefile` | `candidate-a`, `candidate-b` |
| `tools/isolated_build.sh` | both targets added to the allowlist |
| `docs/milestones/M2F_SPECIFICATION_ADDENDUM.md` | **new** — B.1 |
| `docs/milestones/M2F_EXECUTION_ARCHITECTURE_QUALIFICATION.md` | **new** — this report |
| `tools/qualify_battle_res_bank.py`, `qualify_dispatch_input.py`, `qualify_dispatch_ordering.py`, `qualify_dispatch_presentation.py`, `ledger_dispatch.py`, `measure_battle_frame.py`, `probe_window_b*.py` | qualification tools |
| `tools/run_dispatch_controls.py` + nine `break_*.py` | the controls |
| `evidence/m2f-execution/` | all evidence |
| `release-m2f-candidates/` | the Executive comparison package |

**No permanent RAM allocated. No overlay boundary change. No RES/LCK. No
combat mechanics. No new CHR. No merge, tag, history rewrite or publication.**
`main` is untouched at the accepted revision; all work is on
**`m2f-execution`**.

---

## 17. 022-B.1R closeout record

The Milestone Manager accepted `429e822` for review, recommended **Candidate
B**, rejected Candidate A, and set five closeout requirements. All five are
complete. **No ROM changed**, so no qualification result was invalidated:

| | SHA-256 | status |
|---|---|---|
| relocation-only production ROM | `1da1f31d…` | **unchanged** |
| Candidate A | `05ce6324…` | **unchanged** |
| Candidate B | `1e8b39d8…` | **unchanged** |
| accepted M2-E | `3a78f482…` | preserved, untouched |

### §1 — specification consistency: nine corrections, in the addendum

| # | correction |
|--:|---|
| 1 | **§1.5's primary guard was per combatant and is now per ENTRY.** It would have suppressed hits 2 and 3 of a three-hit attack. Three guards now: `act_entry_done` (per entry), `act_res_done` (per combatant per action), `act_sec_done` (**per recipient per entry**, so secondary-effect completion cannot suppress a later primary hit) |
| 2 | **One per-target Resonance evaluation guard**, consumed on the first successful qualifying hit **whatever the outcome** — including when neither a reaction nor an application occurs. It replaces two masks and makes rule 2 automatic |
| 3 | **All five per-entry `act_flags` bits are cleared per entry** — `critical` and `reaction` were missing, and a stale `reaction` bit would both scale a later entry and re-run secondary effects |
| 4 | **Status before mark, throughout** — §2.1's draw protocol listed mark first, contradicting §2.2 |
| 5 | **Initiative is TWO draws per combatant per round**, reconciled in §2.1 and §3.5 |
| 6 | **Initiative clamped `[1, 255]`** at both ends; the formula showed only the upper |
| 7 | **Index bias quantified**: a 3-bit tie left **0.47–2.50%** of rounds index-decided. **Recommended: a full-byte draw**, under **0.08%**, at **zero cost** — `cb_tie` is already a byte and `rng_next()` needs no rejection sampling |
| 8 | **Intermediate clamps are UPPER-bound only, `[0, 9999]`**; the minimum of 1 is applied **once, last**. The earlier `[1, 9999]` contradicted that |
| 9 | **The ledger recomputed component by component.** Its rows summed to **239** against a stated 235, with two rows wrong. The total **is** 235 of 288, 53 spare, and the rows now add to it |

### §2 — qualification record

* The comparative table **splits the loss row**: Candidate A loses **0 of 24
  isolated single-frame edges** *and* **drops 2 presses in ordered sequences**,
  with a note that a single-edge count of 0 is not evidence input is not lost.
* **The bank-63 arithmetic is reconciled** (§13.1): the missing 71 bytes are
  `DMCSAMPLE` (65) and `VECTORS` (6). Total unused **3,826**; the **largest
  usable run is 3,641**, and that is the figure a future allocation must fit.
* **An authoritative final control record** is
  `negative_controls_final.txt`, carrying both columns; the initial NOT PROVEN
  evidence is **retained, not replaced**.
* **The Executive guide's two superseded statements are corrected** — it said
  playback lasts the same time on all four builds (false: A is 26 → 58) and
  that A costs "one extra frame" (it costs one on **half** of presses **and can
  drop a press**).

### §3 — rendered presentation evidence

§6.2a. Both builds, same script, **173 checks and 0 failed each**, 26 frames
each. The 11 differing frames are the party's **idle-animation phase**, proved
by 0 nametable and 0 attribute differences with all 24 OAM differences at the
**tile byte only**. The PPU-state comparison is retained as a separate oracle.

### §4 — resource metadata

`docs/milestones/M2F_RESOURCE_METADATA_CORRECTIONS.md` carries the **exact
proposed JSON** for `prg_bank_roles` and `chr_unit_roles`.
**`config/engine-demo.json` is unmodified** — the corrections are prepared, and
applying them is left for approval. No allocation policy changed and no
resource was allocated.

### §5 — authorization request, retained

| item | bank | bytes |
|---|---|--:|
| resource relocation | 63 (fixed) | **+10** |
| Candidate B dispatcher | 63 (fixed) | **+58** |
| **total cumulative bank-63 increase** | | **+68** |

**The four-frame synthetic workload is not a permanent combat requirement** —
stated in §4, §5 of the addendum and §12 here.

---

## 18. 022-B.1R supplement — the exact accepted-baseline comparison

### 18.1 The isolated reproducible build

`tools/isolated_build.sh e1b17584b4de61463b1fab829e3db07bc40af694` in its own
detached worktree, leaving the repository's `build/` untouched:

| | |
|---|---|
| ROM SHA-256 | **`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`** |
| **matches the accepted value** | **yes, exactly** |
| size | 786,448 bytes |
| recovered | the linker map **and** the debug symbols |

[MEASURED, `evidence/m2f-execution/isolated_build_accepted.log`] So §6.2a's
stated limitation — "rendered Mesen output for the accepted M2-E ROM is not
captured" — **is now closed**.

### 18.2 Three-way rendered comparison

The **same** script, `qualify_world_battle.lua`, pinned Mesen 2.1.1,
production-authentic driving, on all three ROMs. **173 checks and 0 failed on
each; 26 frames captured from each.**

| comparison | frames differing of 26 |
|---|--:|
| **accepted M2-E vs relocation-only** | **2** |
| accepted M2-E vs Candidate B | 9 |
| relocation-only vs Candidate B | 11 |

### 18.3 Did the relocation introduce a rendered difference?

**Two frames differ**, and the question the supplement asks has to be answered
about those two rather than waved past:

| frame | accepted | relocation-only | Candidate B |
|---|---|---|---|
| `battle-cavern-colossus` | `38C6DCE8` | `C2C62841` | **`38C6DCE8`** |
| `iface-command-rowan` | `5461E3AE` | `0732534B` | **`5461E3AE`** |

> **ON BOTH FRAMES THE ACCEPTED ROM MATCHES CANDIDATE B AND THE
> RELOCATION-ONLY BUILD IS THE ODD ONE OUT.** That pattern already argues
> against a *content* difference — a relocation defect would not be repaired by
> adding a dispatcher — but it is not proof, so two further measurements were
> made.

**First: the PPU state at a settled post-playback point** [MEASURED,
`rendered_threeway.txt`]:

| accepted vs relocation-only | differing bytes |
|---|--:|
| nametable 0 | **0 of 960** |
| attribute table | **0 of 64** |
| OAM | **0 of 256** |

**Byte-identical in all three** — so there is no persistent state difference to
find.

**Second: the SET of sprite states each build passes through.** Sampling the
OAM tile bytes over 48 consecutive post-playback frames:

| build | distinct sprite states | states not seen in the accepted ROM |
|---|--:|--:|
| accepted M2-E | **4** | — |
| relocation-only | **4** | **0** |
| Candidate B | **4** | **0** |

> **ALL THREE BUILDS VISIT THE IDENTICAL SET OF FOUR SPRITE STATES.** Every
> rendered-frame difference among the three is therefore **which phase of the
> same four-state idle cycle the screenshot caught** — not what any build is
> capable of drawing.

**So: the relocation introduced NO rendered presentation difference.** What it
introduced is a timing shift of a few cycles per frame — consistent with the
battle-frame idle moving 19,873 → 19,878 and the scene load by one cycle — and
two of twenty-six screenshots landed on a different frame of the party's idle
animation as a result.

### 18.4 The Candidate B explanation is preserved, and refined

The supplement asks that §6.2a's animation-phase explanation be preserved
unless contradicted. **It is not contradicted; it is extended.**

| §6.2a said | the supplement adds |
|---|---|
| the 11 differing frames are the party's idle-animation phase, offset by B's 4 inserted frames | correct — **and the relocation shifts phase slightly too**, which is why the accepted-vs-B difference set (9) is not the same as relocation-vs-B (11); the two frames in the symmetric difference are exactly §18.3's two |

So **§6.2a's conclusion stands and its arithmetic is sharpened**: B's window is
the large phase shift, the relocation's few cycles a small one, and all three
builds draw from the same four states.

### 18.5 Evidence package

| | |
|---|---|
| **`evidence/m2f-execution/rendered/`** | **27 actual PNG captures** — nine frames × three builds, covering command selection, ability selection, targeting, **animation playback**, a battlefield, **battle restoration** and the restored interface, with `SHA256SUMS.txt` |
| `rendered_threeway.txt` | the three-way crc32 comparison, the sprite-state-set measurement and the accepted-vs-relocation PPU comparison |
| `mesen_world_battle_accepted.log` | the accepted ROM's Mesen run |
| `isolated_build_accepted.log` | the reproducible build |

The PNGs are named `<frame>--<build>.png`, so the three builds of a frame sort
adjacently — `battle-cavern-colossus--accepted.png`,
`--relocation.png`, `--candidateB.png` are the pair of frames §18.3 is about.

### 18.6 What was NOT redone

Per §4 of the supplement: the regression suites, the nine negative controls,
the resource ledgers, the timing measurements and the controller qualification
were **not** repeated — none is affected by adding a rendered comparison. **No
candidate ROM was modified**; all three identities are unchanged.

`build/jrpg-accepted-m2e.{nes,map,dbg}` are staged copies from the isolated
build so the harness could address the accepted artifact by name. They are
build-directory artifacts, not a new release package, and
`release-m2e/jrpg-engine-demo.nes` is untouched.

---

**Stopping at the execution architecture qualification gate.**
