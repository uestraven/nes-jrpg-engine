# M2-F assessment reconciliation — assignment 022-A.1

**Response to the Milestone Manager's review of 022-A at `7b5cece`.**

Ten findings. **Three were real defects in the proposed architecture**, four
were arithmetic or call-graph errors, two were documentary, and one
(§10, the PRG estimate) **changes a recommendation**.

> **ASSESSMENT CORRECTIONS ONLY.** No production implementation, RAM
> allocation, overlay expansion, resource relocation or CHR allocation. No
> merge, tag, history rewrite or publication. The accepted production ROM is
> byte-identical at `3a78f482…` and no production source was touched.

| § | finding | severity | outcome |
|---|---|---|---|
| 2 | mark consumed before immunity was evaluated | **real defect** | algorithm restructured; 3 counterexamples added |
| 3 | `act_tmask` cannot represent repeated hits on one target | **real defect** | +10 overlay bytes; eligibility rule changed |
| 4 | initiative can reach 278 against one-byte storage | **real defect** | saturating add; full width audit; RNG cost estimate corrected by ~8× |
| 5 | §5.4's call graph was not the production one | error | traced from source; probe extended to the uncovered paths |
| 6 | palette-quadrant isolation claim is false | **real defect** | **claim withdrawn**; sprite-overlay mechanism recommended |
| 7 | removal cost computed as if VRAM were contiguous | error | row-aware schedules; 140 ≠ 100 bytes |
| 8 | only 7 of 13 CHR tiles were reported as the D8 cost | error | unified ledger; KO artwork dropped to fit |
| 9 | eight lifecycle inconsistencies | error | all eight decided and recorded |
| 10 | §5 and §13.1 estimates differ by ~1,200 bytes | **changes the recommendation** | staged total adopted; **relocation alone is insufficient**; bank 5 proposed |
| 11 | five documentary reconciliations | documentary | all five corrected |

**Verdict unchanged: CONDITIONALLY FEASIBLE** — but **condition C1 is
materially revised** (§10 below) and there are now **six** conditions.

---

## Finding 2 — Resonance resolution precedence

### The defect

The 022-A algorithm checked and **consumed** a mark at stage 5 and computed
**elemental immunity** at stage 6. So an action against an immune target
consumed the mark it was never entitled to consume — directly contradicting
rule 6 as broadened by 022-A §10 ("missed **or completely negated** actions
cannot trigger reactions"). The ordering was wrong, not the rule.

### The correction — the complete per-(hit, target) sequence

Eligibility, accuracy and negation are now **all** established before any
reaction is committed.

| step | what | may mutate |
|--:|---|---|
| **1 ELIGIBILITY** | re-validate the target: present, alive. Invalid → redirect (single) or drop the entry (group) | `act_target`, `act_tseq[i]` |
| **2 ACCURACY** | the hit roll. **Miss → record and go to step 12.** No reaction, no application | `act_flags.missed` |
| **3 NEGATION** | element affinity. **IMMUNE → `fully_negated`, go to step 12.** No reaction, no application, **mark retained** | `act_flags.fully_negated` |
| **4 BASE EFFECT** | compute the magnitude — **not yet applied** | `cmb_*`, `act_dmg_*` |
| **5 REACTION QUALIFICATION** | `act_react_done` bit clear **and** mark present **and** creator valid **and** creator ≠ actor **and** compatible. No mutation yet | — |
| **6 REACTION COMMIT** | **only now**: consume the mark, set `act_react_done`, scale the magnitude | `cb_mark`, `cb_mark_meta`, `act_react_done`, `act_flags.reaction`, `act_react_src` |
| **7 HP MUTATION** | apply the magnitude, saturating | HP |
| **8 KO** | HP reached 0 → clear alive, clear battle-only statuses, **clear the mark** | `cb_flags`, `cb_st_*`, `cb_mark*` |
| **9 STATUS APPLICATION** | the status roll. **Skipped if the target was KO'd at step 8** | `cb_st_*` |
| **10 MARK APPLICATION** | `act_apply_done` clear **and** not missed **and** not negated **and** **target still alive**. Roll; set / refresh / replace | `cb_mark`, `cb_mark_meta`, `act_apply_done`, `mark_draw` |
| **11 SECONDARY REACTION EFFECTS** | the reaction's own extra effects — applied **as effects**, never re-entering steps 5–6 | HP, `cb_st_*` of other combatants |
| **12 SHOW** | damage reaction, number, next entry | presentation only |

**Reaction-before-application is preserved** (6 before 10) and **creator
reassignment on refresh is still recommended**.

### Successful supportive actions — now defined

022-A left "a successful qualifying action" undefined for actions that deal no
damage. Decided:

| case | qualifies for Resonance? | why |
|---|---|---|
| healing a target **already at full HP** | **YES** | it hit, it was not negated, and the cost was paid. The alternative makes a protective combination fail exactly when the ally is healthy — which is when a player would pre-apply a ward |
| healing that is **partially** saturated | YES | same |
| **failed status application** (the roll missed) | **YES** | the action connected; the status roll is independent |
| a buff applied to an **already-active** buff | **YES** | it refreshes; a refresh is a successful application |
| a **cleanse** that finds nothing to clear | **YES** | it connected |
| **missed** action | **NO** | step 2 |
| **fully negated** by immunity | **NO** | step 3 |
| target **invalid and not redirectable** | **NO** | step 1 sets `fully_negated` |

**One rule states all of it**: an action qualifies for a given target if it
reached step 4 for that target. Steps 1–3 are the only disqualifiers.

### Three counterexamples added

**CE-1 — an immune target retains its mark.**
```
T bears FROST (creator E). D attacks T with a fire ability; T is fire-IMMUNE.
  step 1  T is present and alive            -> continue
  step 2  accuracy roll hits                -> continue
  step 3  affinity = IMMUNE -> fully_negated -> GO TO STEP 12
  steps 5-6 are NEVER REACHED.
  cb_mark[T] is still FROST, creator still E, parity unchanged.
```
Under the 022-A ordering, step 5 ran before step 3 and the mark was consumed. ∎

**CE-2 — lethal damage cannot leave a surviving mark on a KO'd target.**
```
B attacks T (HP 12) with an EMBER ability for 30.
  step 7  HP 12 -> 0 (saturating)
  step 8  alive cleared; battle-only statuses cleared; cb_mark[T] = BT_NO_MARK
  step 9  SKIPPED -- target KO'd
  step 10 guard "target still alive" is FALSE -> NO application
  Result: T is KO'd and UNMARKED. No mark can outlive its bearer.
```
Step 8 precedes step 10, which is the whole point of the ordering. ∎

**CE-3 — secondary reaction effects cannot recursively trigger reactions.**
```
B triggers A's STATIC on T with a water ability -> CONDUCT:
   damage x3/2 to T, and half damage to all other enemies.
  step 6  reaction committed for T; act_react_done bit for T set
  step 7  T's HP mutated
  step 11 the "all other enemies" effect is applied HERE, as an EFFECT:
          for each other enemy, HP is mutated directly.
          Steps 1-10 are NOT executed for them.
          So no accuracy roll, no reaction qualification, no mark application.
  A marked bystander keeps its mark; an unmarked one gains none.
```
A reaction is not representable as an action: it has no `act_*` record, never
passes COMMIT, and steps 5–6 are reachable only from the per-entry loop of a
committed action. **Rule 9 holds structurally.** ∎

### Reconciled with the corrected algorithm

* **Expiry pseudocode** — unchanged in form, but now explicitly evaluated at
  round initialization **before** initiative, and the KO clear at step 8 is
  named as a second removal path.
* **Creator identity** — written at step 10 only. Step 6 only ever *clears*.
  So a consumed mark cannot leave a creator behind, which is what makes the
  `cb_mark == BT_NO_MARK ⟺ meta.valid clear` invariant hold.
* **Worked examples** — 022-A's claims 1, 2, 4 and 5 were re-derived against
  the corrected step numbers. **Claim 3 changed substantively** (finding 3).

**Resource delta: none.** The reordering is control flow.

---

## Finding 3 — multi-hit and random-target representation

### The defect

`act_tmask` is one bit per combatant. **Three hits on one target are one bit**,
so the mask could not say how many hits remained, and a random-target ability
that selected the same target twice would have collapsed two hits into one —
silently reducing an authored hit count. 022-A even relied on that collapse
("a target selected twice gets one bit, so it cannot be double-marked"), which
solved the marking problem by breaking the ability.

### The correction — an explicit target sequence

`act_tmask` is **removed**. In its place:

| name | size | what |
|---|--:|---|
| `act_tseq` | **8** | the resolved target sequence: one combatant index per hit, in execution order. `$FF` marks a consumed or dropped entry |
| `act_hits` | 1 | authored hit count (existing) |
| `act_hit_idx` | 1 | index into `act_tseq` (existing, re-purposed) |
| `act_target` | 1 | the current entry's target (existing) |
| `act_react_done` | **1** | bitmask: a reaction has been taken against this combatant **this action** |
| `act_apply_done` | **1** | bitmask: a mark application roll has been made against this combatant **this action** |
| `act_done` | **1** | bitmask: resolution completed for this combatant this action — the **playback re-entry** guard |

**`act_tseq` is built once at COMMIT** — for a single target, one entry; for a
group, one entry per living target; for a random-target ability, `act_hits`
entries drawn from the RNG, **which may repeat freely**. Multi-hit against one
target is `act_hits` identical entries.

**Completed resolution** is `act_hit_idx >= act_hits`. **Per-target reaction
and application eligibility** are the two masks. **Accumulated success state**
is `act_flags` plus `act_done`.

### Which hit governs Resonance eligibility

> **DECISION: the first SUCCESSFUL QUALIFYING hit against that target, not the
> first attempted hit.**

022-A guarded reaction and application with `H == 1`. That is wrong for a
multi-hit whose **first** hit misses: the ability would forfeit Resonance
entirely for a reason the player cannot see, and a 3-hit skill would be
strictly worse at Resonance than a 1-hit one. The masks make "at most once per
target per action" an explicit fact rather than a consequence of hit indexing.

So: on each entry, steps 5–6 run if `act_react_done` is clear, and step 10 runs
if `act_apply_done` is clear — and each step **sets its bit when it fires**. A
hit that misses or is negated never reaches them, so the bits stay clear and
the next hit may try.

### Examples

| case | behaviour |
|---|---|
| **3-hit skill, hit 1 misses, hits 2–3 connect** | hit 1: steps 2 → 12, bits stay clear. Hit 2: reaction qualifies, `act_react_done` set; application rolls, `act_apply_done` set. Hit 3: both bits set → damage only |
| **random 4-hit, target sequence `[2, 2, 3, 2]`** | **four hits are dealt**, three against combatant 2. Reaction and application are evaluated on the **first connecting** hit against 2 and on the first against 3. Authored hit count preserved |
| **KO between hits** | sequence `[2, 2, 2]`, combatant 2 dies on hit 2. Hit 3's step 1 finds it not alive → **single-target rule: remaining hits are discarded**, `act_hit_idx` jumps to `act_hits`. No cost refund |
| **group action, 4 targets, one immune** | sequence `[4, 5, 6, 7]`. Entry 6 is negated at step 3; the others resolve normally. The immune target keeps its mark (CE-1) |
| **playback re-entry** | the presentation may re-enter a stage; `act_done` for the current combatant is tested first and a completed entry is skipped. Combined with `act_cost_paid` and `act_committed`, **no entry can resolve twice** |
| **group action where a target dies to an earlier entry** | its entry's step 1 finds it dead and **drops the entry** (writes `$FF`), rather than redirecting — redirecting a group entry would hit someone twice |

### Resource delta

| | bytes |
|---|--:|
| removed `act_tmask` | −1 |
| added `act_tseq` | +8 |
| added `act_react_done`, `act_apply_done`, `act_done` | +3 |
| **net** | **+10** |

**Overlay total 217 → 227 of 288. Spare 71 → 61.** Still no overlay
expansion, still zero permanent RAM. The full revised ledger is in the
assessment's §4.2.

---

## Finding 4 — numerical bounds and RNG

### 4a. The initiative overflow — real

`eff_agi` is clamped to 1–255 and `rng_range(24)` yields 0–23, so
`cb_init` could reach **278** in a one-byte array.

**Correction**: the add is **saturating** —
`cb_init = min(255, eff_agi_with_speed + rng_range(AGI_VARIANCE))`.

**Consequence, stated rather than hidden**: two combatants whose saturated
initiative is 255 tie, and ties break by index. With the demonstration's AGI
range of 8–40 the clamp **never binds**, so this is a correctness guard rather
than a balance decision. **The alternative — 16-bit `cb_init` — costs 8 more
overlay bytes to buy ordering resolution nothing in the demo can reach**, and
is rejected on that basis.

### 4b. Full width audit

| expression | intermediate | risk found | correction |
|---|---|---|---|
| `eff_agi * 3 / 2` (Haste) | 255 × 3 = **765** | **exceeds 8 bits** | 16-bit intermediate, then `/2`, then clamp to 255 |
| `cb_init = agi + rng(24)` | 278 | **exceeds 8 bits** | saturating add (4a) |
| `hit = 90 + (agi_a − agi_t)/4 − 40` | **−13 … +153** | **SIGNED, and 022-A did not say so** | signed 16-bit intermediate; `clamp(5, 99)` **after** all terms |
| `apply = chance − res/4` | −63 … +95 | **SIGNED** | signed intermediate; `clamp(0, 95)` after |
| `flee = 50 + (agi_a − agi_e)/2 + lck/8` | −77 … +206 | **SIGNED** | signed intermediate; `clamp(5, 90)` after |
| `crit = 2 + lck/4` | 2 … 65 | none | unsigned; `clamp(0, 25)` |
| `raw = atk * power / 16` | 255 × 255 = **65,025** | needs 16 bits | 16-bit product; `cmb_prod` is 4 bytes, sufficient |
| `dmg * elem(×2)` | 9,999 × 2 = 19,998 | fits 16 bits | clamp to 9,999 **after each multiplier**, which bounds every later stage |
| `dmg * 3 / 2` (critical) | 9,999 × 3 = 29,997 | fits 16 bits | as above |
| `poison = hp_max / 16` | 0 … 624 | none | `max(1, …)`; **cannot reduce HP below 1** |
| HP add / subtract | 0 … 9,999 | none | saturating both directions |

**Saturation order is now explicit**: clamp to `[1, 9999]` **after each
multiplicative stage**, not once at the end. That is what guarantees no
16-bit intermediate can overflow, and it is observable because truncation
makes order matter.

**Group rounding re-verified**: the halving is a single `lsr` applied **after**
the defender's reduction and **before** row and element; it truncates; the
minimum-1 clamp is applied **last**. Unchanged from 022-A and correct.

### 4c. Rejection sampling — the analysis was wrong

022-A claimed a residual bias of ~10⁻¹⁰ after 8 redraws. **That was wrong by
four orders of magnitude.**

For `rng_range(n)`, the rejected fraction is `(256 mod n) / 256`:

| n | 256 mod n | rejection | expected draws | residual after 8 redraws |
|--:|--:|--:|--:|--:|
| 24 | 16 | 6.3% | 1.07 | 1.5 × 10⁻¹⁰ |
| 100 | 56 | **21.9%** | 1.28 | 5.3 × 10⁻⁶ |
| **86 (worst for n ≤ 100)** | 84 | **32.8%** | **1.49** | **1.3 × 10⁻⁴** |
| 129 (worst for n ≤ 256) | 127 | **49.6%** | 1.98 | 3.7 × 10⁻³ |

**The worst supported range matters and must be bounded.** Correction:

* **`rng_range` is supported for n ≤ 100 only**, whose worst case is **n = 86
  at 32.8% rejection, 1.49 expected draws, and a residual bias below
  1.3 × 10⁻⁴** after the 8-redraw cap.
* **AI weight totals must be normalised to ≤ 100**, enforced by the asset
  compiler, so there is **one** range implementation and no caller reaches the
  n = 129 case.
* The 8-redraw cap is retained — an unbounded loop has no worst-case frame
  cost — and the fallback on exhaustion is `value mod n`, whose bias is
  bounded by the figures above.

### 4d. Instruction-level cost — corrected by about 8×

022-A asserted xorshift32 costs "~40–60 cycles". **That is not achievable on a
6502 for shift amounts of 13, 17 and 5.**

**[CALCULATED, not measured]** — a 32-bit single-bit shift is four
`asl`/`rol` on zero page at 5 cycles each = **20 cycles**; a 32-bit `eor` is
four `lda`/`eor`/`sta` triples ≈ **36 cycles**; a shift by a multiple of 8 is a
**byte displacement**, essentially free if the operand is read at an offset.

| step | decomposition | cycles |
|---|---|--:|
| `x ^= x << 13` | byte-shift 8 (displaced reads) + 5 bit-shifts (100) + eor (36) | ~140 |
| `x ^= x >> 17` | byte-shift 16 + 1 bit-shift (20) + eor (36) | ~60 |
| `x ^= x << 5` | 5 bit-shifts (100) + eor (36) | ~136 |
| loop/entry overhead | | ~20 |
| **total per 8-bit draw** | | **~356, band 300–420** |

**This is affordable**: at ~50 draws per turn that is ~18,000 cycles, spread
across the many frames a turn occupies, against **19,873 idle cycles per
frame**. It is **not** affordable to call it casually inside a per-target loop
without counting.

**A cheaper option exists and is deliberately not chosen here**: a triple whose
shift amounts are multiples of 8 makes two of the three steps byte
displacements, plausibly halving the cost. **This assessment does not propose a
specific alternative triple**, because a xorshift triple must satisfy published
full-period conditions and selecting one from memory is exactly the class of
error this project's CLAUDE.md forbids. **F.2 must choose the generator against
a MEASURED cycle count and a verified period**, and that is now a stage
acceptance criterion.

### 4e. Deterministic consumption versus conditional logic

022-A's fixed consumption order is **unachievable as stated**, because the
number of draws depends on outcomes: a miss skips the critical roll, an immune
target skips the application roll, a multi-hit draws per hit, and AI selection
draws once per enemy turn only.

**Correction — the contract is restated as a deterministic *protocol*, not a
fixed count:**

1. **Draw order is fixed by the step numbering of §2's algorithm.** Within an
   action, draws occur in entry order and within an entry in step order:
   accuracy (2) → critical (4, **only if the hit landed**) → reaction needs no
   draw → mark application (10, **only if `act_apply_done` is clear and the
   action qualified**) → status (9, **only if not KO'd and not immune**).
2. **Round initialization draws exactly one per present combatant**, in
   ascending index order — this one *is* a fixed count.
3. **AI selection draws exactly one per enemy turn**, after that enemy's
   eligibility is established.
4. **Rejection redraws are part of the draw**, not separate events.
5. **`rng_calls` is the oracle**: a test asserts the *total* for a fully
   specified scenario, so any change to which branches draw fails loudly, even
   though the count is not predictable from the ability alone.

**This is testable and the 022-A formulation was not**: a fixed seed plus a
fully specified scenario (statuses, affinities, hit outcomes) reproduces both
the outcome and `rng_calls` exactly.

**No production RNG code was introduced.**

### Resource delta

**None.** All corrections are arithmetic width, order and documentation.
`cmb_prod`'s 4 bytes already cover the 16-bit products.

---

## Finding 5 — the banking sequence

### The defect

022-A §5.4 showed the per-frame model as `main_loop → wait_frame → water_tick
→ handle_input → far_call`. **That is the exploration loop.** The production
battle has **its own loop inside `battle_enter`** (`src/world/battle_entry.s`),
and it **deliberately does not call `water_tick`** — the source says so at the
site, because `water_tick` writes MMC3 R0, which is the battle's background
bank.

### The corrected sequence, traced from source

`battle_enter`, with every mapper transition and resource-pointer lifetime:

| # | step | window A | window B | reads relocated resources? |
|--:|---|---|---|---|
| 1 | `fade_out` — **exploration** palettes from `world_palettes` (RAM) | bank 0 | bank 1 | no |
| 2 | **overlay acquisition** — the battle may write `$04A2–$05C1` from here | bank 0 | bank 1 | no |
| 3 | **`mmc3_set_prg_b` → the battle resource bank** ← **NEW, and it must be HERE** | bank 0 | **battle** | — |
| 4 | `battle_init_state` — all 8 combatant slots | bank 0 | battle | **yes** (enemy records) |
| 5 | `battle_compose` — `ppu_render_off`, `ms_init`, `far_call bt_load` | **bank 4** → restored to 0 | battle | **yes** (env tiles, attrs, scene lists) |
| 6 | `battle_fade_in` — `battle_apply_palettes` + `wait_frame`, per ramp step | bank 4 per call | battle | **yes** (palettes) |
| 7 | **the interactive loop**: `wait_frame` → `far_call battle_frame` → (fixture `ovp_tick`). **No `water_tick`** | bank 4 per call | battle | **yes** |
| 8 | **recomposition** — `battle_compose` again on a SELECT change | bank 4 per call | battle | **yes** |
| 9 | `battle_fade_out` — `battle_apply_palettes` + `wait_frame` | bank 4 per call | battle | **yes** |
| 10 | `battle_restore`, then `main_loop`'s reload branch → **`load_scene` → `world_configure_banks`** restores **bank 0 / bank 1**, then `world_load_map` reads maps | bank 0 | **bank 1** | no |

**Three consequences 022-A missed:**

* **The mapping must precede `battle_init_state`, not just composition** —
  step 4 reads enemy records. 022-A said "before any initialization,
  composition or fade", which the Manager's §5 states and which the trace
  confirms.
* **The mapping must survive until after `battle_fade_out`** — step 9 still
  reads palettes.
* **Restoration is automatic and correctly ordered.** `world_configure_banks`
  runs at `src/world/demo.s:380` and `world_load_map` at :382 — **banks are
  re-asserted before the first map read**, so the battle needs no explicit
  restore. [MEASURED, source order.]

**Resource-pointer lifetimes**: every pointer into the relocated data is
constructed and consumed **within one routine** (`bt_load`, `bt_palettes`,
`bt_field`, `bt_formation`), all inside a single far call. **No pointer into
window B outlives a far call**, so no pointer can be dereferenced while the
window holds something else.

**One scene-level far call per frame and no nesting are preserved**: steps 5,
6, 8 and 9 each make their call from the fixed bank outside the interactive
loop, and step 7 makes exactly one per frame.

### Paths the 022-A probe did not cover — and now does

**022-A's probe armed only after the fade-in completed.** It therefore covered
**step 7 and nothing else** — not entry, not composition, not either fade, not
the exit, not reconstruction.

`tools/probe_window_b_lifecycle.py` arms across the whole lifecycle and
attributes each read to its phase [MEASURED]:

| phase | reads in `$A000–$BFFF` | distinct |
|---|--:|--:|
| 1. exploration steady (**control**) | **1,155** | 270 |
| 2–6. entry: `fade_out`, `init_state`, `compose`, `fade_in` | **0** | 0 |
| 7. interactive battle frames | **0** | 0 |
| 8. recomposition (SELECT) | **0** | 0 |
| 9–10. exit: `fade_out`, `restore`, `load_scene`, reconstruction | **2,206** | 316 |
| 11. exploration after return | 3 | 3 |

**The exit's 2,206 reads are `load_scene`'s map reads, and they are correct** —
window B must be bank 1 by then, and `world_configure_banks` has already made
it so. The measurement does **not** separate `battle_fade_out` and
`battle_restore` from `load_scene`; the argument that neither reads window B is
that `battle_fade_out` calls the **same** `battle_apply_palettes` as
`battle_fade_in`, and the fade-in phase measured **0**. [MEASURED + inferred,
and labelled as such.]

**The control is what makes this evidence rather than an absence**: 1,155 reads
in exploration proves the probe discriminating.

### Resource delta

**None.** One `mmc3_set_prg_b` call (~10 bytes) at step 3, already inside the
F.1 plumbing estimate.

---

## Finding 6 — the enemy damage reaction claim is withdrawn

### The defect — measured

022-A §11.1 recommended flashing the struck enemy's background palette,
arguing that `validate_battle` forces an enemy to occupy whole attribute
quadrants of a single palette, so the flash could not touch its neighbours.

**The premise is false.** From `assets/world/battle/battle.json` [MEASURED]:

| enemy | palette |
|---|--:|
| GRUB | **2** |
| CRAWLER | **2** |
| WARDEN | **2** |
| COLOSSUS | **2** |

and from the same file's code legend:

| palette | what uses it |
|--:|---|
| 0 | `backdrop` — the shared `$3F00` colour |
| 1 | sky, cloud, hill, tree, cave roof/wall, stalactite |
| **2** | **horizon, grass, grass_tuft, cave_horizon, cave_floor, floor_crack — THE ENTIRE GROUND** |
| 3 | the interface panel |

**All four enemies share palette 2 with the whole ground surface.** On MEADOW
the ground is tile rows 6–17, **384 of the battlefield's 576 tiles**. Writing
palette 2 flashes all of it **and every other enemy**.

**And there is no spare palette.** All four background palettes are in
simultaneous use, and palette memory is global — repurposing palette 3 would
recolour the interface panel, which is on screen at the same time.

> **THE CLAIM IS WITHDRAWN.** Quadrant alignment constrains *authoring*; it
> does not isolate a palette write, because the palette is shared by content.

### Feasible target-specific alternatives, compared

| option | CHR | VRAM / queue | OAM | scanline | frame cost | readability | verdict |
|---|--:|--:|--:|--:|--:|---|---|
| **A. sprite impact overlay** — a 16×16 burst over the struck enemy, built from **one 8×8 tile flipped four ways** via OAM's H/V flip bits | **1 tile** (shared with the Resonance burst) | **0** | **+4** | **+2** per line (2 sprites per 8-px band) | ~120 cycles to write 4 OAM entries | **high** — a traditional impact, unmistakably located | **RECOMMENDED** |
| B. per-enemy tile swap to a damaged variant | **doubles enemy CHR** — bank 0 has **6 free tiles** of 128 | 12 B (small) to 172 B (boss) | 0 | 0 | — | high | **infeasible on CHR** |
| C. momentarily erase the enemy (write battlefield tiles, restore) | 0 | **2 × removal cost**, 44–172 B each way | 0 | 0 | 2+ frames | **poor** — reads as death | rejected |
| D. full sprite overlay of the enemy | 0 | 0 | **16–100 sprites** | fatal | — | high | **infeasible on OAM** |
| E. global palette flash / scroll shake | 0 | 4–8 B | 0 | 0 | trivial | high **but global** | **retained for group actions only** |

**Recommended mechanism**: `bt_ehit` holds the struck enemy index and
`anm_shake` the remaining frames; the presentation draws a 4-sprite impact
burst at the enemy's centre, derived from `bt_ehit` every frame so a stale
burst is unrepresentable. **Zero queue bytes, zero new CHR** (the burst tile is
shared with the Resonance reaction burst — §8), **4 OAM entries**, and
`bt_ehit`'s existing lifecycle (cleared when the animation ends) is unchanged.

**E is retained only where the recipient is genuinely everyone**: an
all-target action may flash palette 2 or jitter the scroll, because then the
global effect **is** the truth. A host test must assert that a **single**-target
resolution never writes a palette.

**The damage number is drawn in the background message line, not as sprites** —
the font lives in the **background** pattern table (R1, CHR units 2–3), and
sprite digits would need 10 sprite tiles the table does not have (§8).

### Resource delta

| | |
|---|---|
| CHR | **0 new tiles** (burst shared with Resonance) — down from an implied new allocation |
| OAM | +4 worst case, folded into §8's unified ledger |
| overlay | **0** — `bt_ehit` and `anm_shake` already exist/are budgeted |

---

## Finding 7 — defeated-enemy restoration costs

### The defect

022-A treated an enemy's tiles as a contiguous VRAM region — "48 tiles as one
byte-run command, 52 queue bytes". **A nametable row is 32 tiles**, so a
`w × h` enemy is **`h` separate runs** at addresses `base + 32·row`, each
needing its own 4-byte command header.

### Corrected cost model

Per tile row: **`Q_CMD_HEADER + w` = `4 + w` queue bytes** (`stream_queue_bytes`
charges payload + 4; the terminator is past `ppubuf_len`).

Attributes: the attribute table is **8 bytes per row**, so an enemy spanning
`aw × ah` attribute bytes is **`ah` runs of `aw`** = `ah · (4 + aw)` bytes.
`validate_battle` guarantees even tile positions and sizes (16-px alignment),
**not** 32-px alignment, so an enemy can straddle an attribute column — the
worst case is used below.

### Exact row-aware schedules

**Budget: `Q_BUDGET_WORLD` = 84 bytes per frame**, and
`stream_queue_bytes` **refuses a command whole**, so a row must fit entirely.
A frame carrying a text update reserves **20**.

**One small enemy — 32×32 px = 4×4 tiles**

| | bytes |
|---|--:|
| 4 tile rows × (4 + 4) | 32 |
| attributes, worst case 2 × (4 + 2) | 12 |
| **total** | **44** |

**1 frame**, and it still fits beside a 20-byte text write (64 of 84).

**The 80×80 major enemy — 10×10 tiles**

| | bytes |
|---|--:|
| 10 tile rows × (4 + 10) | **140** |
| attributes, worst case 4 × (4 + 4) | 32 |
| **total** | **172** |

022-A said 100 bytes and "3 frames". The byte figure was wrong by 72;
the frame count happens to survive:

| frame | content | bytes |
|--:|---|--:|
| 1 | tile rows 0–3 (4 × 14) + a 20-byte text write | 76 |
| 2 | tile rows 4–8 (5 × 14) | 70 |
| 3 | tile row 9 (14) + all attribute runs (32) | 46 |

**3 frames.** The attribute runs are deliberately **last**, so no intermediate
frame shows restored battlefield tiles still under the enemy's palette.

**Four small enemies defeated by one action — 4 × 44 = 176 bytes**

| frame | content | bytes |
|--:|---|--:|
| 1 | enemy A: 4 tile rows + attrs | 44 |
| 2 | enemy B | 44 |
| 3 | enemy C | 44 |
| 4 | enemy D | 44 |

**4 frames, one enemy per frame.** Packing two enemies into a frame (88) would
exceed the budget, and sequential removal is also the more readable
presentation — they vanish in turn rather than blinking out together.

**Visible intermediate frames are therefore a design commitment**: 1 frame for
a small enemy, 3 for the boss, 4 for a wipe. The KO animation must be held at
least that long so the clearing is never the thing the eye follows.

### `q_plan` reconciled with simultaneous removals

022-A's `q_plan` was `(first_tile_index, count, env, cursor)` — a **single**
contiguous plan, which cannot express four pending enemies or a row-wise
schedule.

**Corrected representation, same 5 bytes:**

| byte | name | what |
|---|---|---|
| 0 | `q_pending` | bitmask of enemies awaiting removal (4 bits used) |
| 1 | `q_which` | the enemy currently being removed |
| 2 | `q_row` | next tile row within that enemy |
| 3 | `q_stage` | 0 = tiles, 1 = attributes, 2 = done |
| 4 | `q_cursor` | reserved — retained for a future partial-row split |

Each frame, the presentation emits as many whole rows as the remaining budget
allows, advances `q_row`, and on completion clears the enemy's `q_pending` bit
and selects the next. **A pending text update is emitted first and the row
budget is computed from what is left**, so a removal can never cause a refusal.

### Resource delta

**None** — 5 bytes before and after. The ledger is unchanged by this finding.

---

## Finding 8 — the combined CHR and OAM ledger

### The defect

022-A reported "7 CHR tiles of the 14 free" as D8's cost while **also**
proposing a 6-tile shared KO pose. **The real total was 13 of 14**, leaving
one tile, and the assessment never said so in one place.

### Validated existing allocations [MEASURED]

| sprite tile index | status |
|---|---|
| 0–239 | occupied by the four 16×24 character designs (10 poses each) and interface artwork |
| **240** | **`BT_TILE_IND_CURSOR`** — the selection pointer |
| **241** | **`BT_TILE_IND_MARK`** — the **rejected** orange Resonance icon |
| **242–255** | **free, 14 contiguous tiles** |
| 48–49, 108–109, 168–169, 228–229 | blank 2-tile interior gaps, one per character design |

### The unified ledger — corrected to fit

| item | tiles | indices | note |
|---|--:|---|---|
| six Resonance mark sigils | **6** | 242–247 | one distinct 8×8 per mark type |
| one shared burst | **1** | 248 | **used for BOTH** the Resonance reaction and the damage impact (finding 6), drawn 4× with OAM H/V flips to make a 16×16 |
| **party KO artwork** | **0** | — | **DROPPED — see below** |
| **total new** | **7** | 242–248 | **7 of 14 free remain** |

**Party KO presentation is changed to option (c) of 022-A §11.3 — park the
sprite and show KO in the status panel — for a measured reason**: four distinct
KO poses are 24 tiles against 14 free, and even one shared 6-tile pose would
take the combined total to 13 of 14, leaving no margin for the burst, a second
sigil set, or anything M5 wants. **The panel is where a player looks for HP
anyway**, and parking the sprite also frees OAM in exactly the frames where the
party is losing.

**Character identity is carried by the palette and the panel name, not by
slot-based artwork**, which is the distinction 022-A §12 asked for and which
survives the change intact.

**Tile 241's rejected icon** is retained in CHR (changing it would alter the
accepted ROM) and is **not used** by the proposal.

### Worst-case per-scanline occupancy — a comprehensive oracle

022-A considered marks and pointers only. The complete inventory of things
that can occupy a scanline in a battle frame:

| source | sprites | vertical extent |
|---|--:|---|
| four party members, 16×24, **28-px stagger** | 24 | each spans 3 8-px bands; **no two members share a band** (compile-time enforced) |
| **ready displacement** (8 px) | 0 extra | **moves** a member's bands by one — so it can make a member share a band with a neighbour's mark |
| eight mark sigils, 8×8 | 8 | 1 band each |
| targeting pointers — **up to 4**, all-target only | 4 | 1 band each |
| **damage impact burst**, 16×16 | 4 | 2 bands, 2 sprites per band |
| **KO presentation** | **0** | the sprite is parked |
| **total possible** | **40 of 64** | |

**OAM is comfortable at 40 of 64.** The per-scanline worst case is not.

**The hard case, worked:** a formation of four equal-size enemies has four
mark anchors at the same height, and all-target selection shows four pointers.

```
unstaggered worst band:
  4 enemy mark sigils                         4
  4 all-target pointers                       4
  2 sprites of one party member (16 px wide)  2
  2 sprites of a damage impact burst          2
                                            ---
                                             12   against the hardware's 8
```

**022-A reported 10 and the true figure is 12**, because it omitted the impact
burst and the ready displacement's band shift.

### Compile-time placement validation versus exact per-scanline calculation

| | compile-time `validate_battle` check | exact runtime per-scanline oracle |
|---|---|---|
| what it proves | **no formation can be authored** whose mark anchors, pointer positions and party bands collide | what a **particular frame** actually drew |
| when it fails | at build time, naming the formation | during qualification, on a frame that happened to combine effects |
| blind spot | transient effects whose position is not authored — the impact burst follows the **struck** enemy, which depends on play | nothing, but it only sees frames it sampled |
| cost | free | a Mesen item sampling OAM per scanline |

**Both are required, and neither substitutes for the other** — the same
three-oracle rule the project already applies. Specifically:

1. **`validate_battle` gains a static check** over the authored geometry: for
   every formation in every environment, the 8-px bands occupied by mark
   anchors, pointer anchors and the party (**including the ready-displaced
   position**) must leave **at least 4 free sprite slots** in every band, so a
   4-sprite transient burst can always land.
2. **A runtime oracle** computes exact per-scanline occupancy from OAM on
   sampled frames, with the worst case **constructed deliberately**: eight
   marks, all-target selection, a struck enemy and a displaced actor at once.

**The hardware limit is 8 sprites per scanline.** The project's conservative
working limit is **4**, which is what the accepted record measures today, and
the reason for keeping it conservative is that the 9th sprite on a line is
**dropped silently** — there is no fault and no slowdown, only missing
graphics, which is exactly the class of defect that reaches a playtest. The
proposal therefore targets **≤ 6 in the constructed worst case**, keeping 2
slots of genuine margin, and the static check is what makes that reachable.

### Resource delta

| | 022-A | corrected |
|---|--:|--:|
| new sprite CHR tiles | 7 claimed / **13 actual** | **7** |
| free tiles remaining | 7 claimed / **1 actual** | **7** |
| worst-case OAM | 40 | **40** |
| worst-case per-scanline, unstaggered | 10 | **12** |
| worst-case per-scanline, with the static check | 4 | **≤ 6** |

---

## Finding 9 — lifecycle reconciliation

Eight inconsistencies. **All eight decided**, with the reasoning recorded
because several are genuine design choices rather than corrections.

### 9.1 Defend expiration — **next SCHEDULED turn**

022-A §8.5 said a skipped turn does **not** clear Defend, while §7.8 said
Defend is cleared "at the start of that actor's next turn". Contradictory.

> **DECISION: Defend clears when the actor's turn is reached in `cb_order`,
> whether or not the actor acts.**

**Why**: the alternative is exploitable — a Sleeping or Paralysed defender
would keep a halved damage intake for the whole duration of its
incapacitation, so being disabled would become defensively *advantageous*. The
"until your next turn" phrasing describes a schedule, not an action.

### 9.2 Revival before the actor's original initiative slot

> **DECISION: a revived combatant is ineligible for the remainder of the
> current round, even if its `cb_order` slot has not yet been reached.**

Implemented with **`cb_flags` bit 7** — previously spare — set at revival and
cleared at round initialization. **No new bytes.** This makes the approved rule
("revived combatants become eligible in the following round") hold regardless
of where in the order the revival happened, which is what makes it predictable.

### 9.3 Confusion — command selection and autonomous behaviour

022-A said Confusion "redirects targeting" without saying who chooses.

> **DECISION: a confused combatant acts AUTONOMOUSLY. The player does not
> enter MENU for it.**

| | |
|---|---|
| ability chosen | **75%** the basic attack, **25%** uniformly from the character's available, affordable abilities |
| target | uniformly random among **all living combatants on both sides**, including itself and the actor's own allies |
| cost | paid normally; an unaffordable ability is excluded from the draw |
| RNG | **two draws** per confused turn (ability class, then target), at the AI-selection point in the protocol |

**Why autonomous**: letting the player choose the action but randomising the
target makes Confusion feel like a targeting bug rather than a loss of control,
and it also requires a MENU entry whose selection is then discarded.

### 9.4 Poison and Blind — duration, persistence and cleansing

022-A said Poison lasts 6 rounds **and** persists outside combat, which cannot
both be literally true.

> **DECISION: a duration in battle; a flag outside it.**

| | |
|---|---|
| **in battle** | `cb_st_pois_sil` / `cb_st_blind` hold a **duration in rounds** and expire normally at round initialization |
| **at battle exit** | if the duration is still non-zero, the corresponding **`pty_status` bit is set**; otherwise it is cleared |
| **outside battle** | the bit means "afflicted, **no duration**". Nothing ticks |
| **entering a battle** | a set bit **seeds** the status with its authored default duration |
| **cleansing in battle** | clears the duration **and** is reflected at export, so the bit clears too |
| **cleansing outside battle** | **M3's** (items). M2-F provides no out-of-battle cure |
| **KO** | the bit is **retained**, so revival does not launder an affliction |

`pty_status` **bit 0 = Poison, bit 1 = Blind**, bits 2–7 reserved. **Zero new
permanent RAM** — the byte already exists with undefined bit meanings.

### 9.5 Simultaneous defeat after complete committed-action resolution

> **DECISION: the outcome is evaluated ONCE, after the entire committed action
> has resolved — after the last entry of `act_tseq` — in the fixed order
> DEFEAT, then VICTORY.**

022-A placed the check at step 9, per target, which makes the result depend on
target iteration order: a group spell that kills the last enemy and whose
counter-effect kills the last party member would report whichever came first in
the loop. **Evaluating once, after the action, makes the outcome independent of
iteration order**, which the Manager's §9 requires explicitly.

### 9.6 Cancellation without returning to a completed actor

022-A said B in MENU "returns to the previous actor only if that actor has not
committed". **The previous actor has always committed** — that is why the turn
advanced.

> **DECISION: cancellation is confined to the CURRENT actor's selection.**

| input | effect |
|---|---|
| B in TARGET | → SUBMENU if one was used, else MENU |
| B in SUBMENU | → MENU |
| **B in MENU** | **nothing.** There is no previous actor to return to |
| B after COMMIT | **nothing.** `act_committed` blocks input |

### 9.7 Target invalidation before and after commitment

> **DECISION: two different mechanisms, deliberately.**

| | |
|---|---|
| **before commitment** | the targeting interface offers **only living, present** targets, and selection is **re-validated at COMMIT**. If it has become invalid, selection returns to TARGET and **no cost is paid** |
| **after commitment** | §2 step 1: a **single**-target action redirects to the nearest living combatant on the same side, or is **fully negated** if none; a **group** entry is **dropped** (`$FF`) rather than redirected, because redirecting would hit another target twice. **Cost is never refunded** |

### 9.8 Enemy MP omission and ability-cost restrictions

022-A proposed that enemies pay no MP without saying what constrains their
abilities.

> **DECISION: enemy abilities may cost nothing, HP, or a limited-use charge —
> never MP — and the ASSET COMPILER refuses otherwise.**

`validate_battle` gains: *any ability referenced by an enemy behaviour rule
must have `cost_kind` ∈ {free, HP, limited}*. The failure names the behaviour,
the rule index and the ability. **The restriction is unrepresentable in
authored data rather than checked at runtime**, which is this project's
preferred shape — and it is the only thing that makes "enemies have no MP"
safe, since otherwise an authored MP-cost enemy ability would silently be free.

### Resource delta

| | bytes |
|---|--:|
| `cb_flags` bit 7 for revival (9.2) | **0** — bit was spare |
| `pty_status` bits 0–1 (9.4) | **0** — byte already allocated |
| everything else | **0** — control flow and validation |

---

## Finding 10 — PRG feasibility, and a materially revised recommendation

### The discrepancy

| source | total |
|---|--:|
| 022-A §5.1 subsystem table | **3,610–5,150** |
| 022-A §13.1 stage estimates (300 + 900 + 1,400 + 1,000 + 1,000 + 1,200 + 500) | **6,300** |

### Reconciliation

The two counted different things, and **the staged figure is the honest one**:

| | §5.1 | §13.1 | why they differ |
|---|--:|--:|---|
| combat subsystems proper | 3,610–5,150 | 5,500 | §13.1's per-stage figures include the **presentation hooks** for each subsystem (the sigil draw, the impact burst, the removal scheduler), which §5.1 listed as a single 400–600 line item |
| **F.1 plumbing** — the `mmc3_set_prg_b` call, the overlay aliases, `battle_init_state`'s expansion to 8 slots | **omitted** | 300 | §5.1 assumed initialization was free |
| **relocation overhead** — the pointer construction that replaces direct `abs` reads of data now in window B | **omitted** | ~200 (inside F.1) | a `lda table, x` becomes a pointer setup plus `lda (ptr), y` |
| **total** | 3,610–5,150 | **6,300** | |

> **ADOPTED ESTIMATE: 6,300 bytes, with a band of 5,600–7,000.** The §5.1
> figure is superseded; it understated the work by omitting initialization,
> relocation overhead and per-subsystem presentation.

### Cumulative bank-4 forecast under the 022-A recommendation

Relocating **all 3,365 bytes** of bank-4 data (finding 11 reconciles 3,102 vs
3,365) leaves code 2,655 and **free 5,537**.

| after stage | combat code added | bank 4 used | free |
|---|--:|--:|--:|
| baseline (post-relocation) | — | 2,655 | 5,537 |
| F.1 | +300 | 2,955 | 5,237 |
| F.2 | +900 | 3,855 | 4,337 |
| F.3 | +1,400 | 5,255 | 2,937 |
| F.4 | +1,000 | 6,255 | 1,937 |
| F.5 | +1,000 | 7,255 | 937 |
| **F.6** | **+1,200** | **8,455** | **−263 — OVERFLOW** |
| F.7 | +500 | 8,955 | −763 |

**The recommended architecture does NOT accommodate the corrected estimate.**
It overflows during **F.6**, by **763 bytes** at completion.

### Are the relief valves sufficient? No.

| valve | yield | status |
|---|--:|---|
| relocate the 263-byte interface string block as well | already counted — it is part of the 3,365 | **spent** |
| move `bt_fade_apply` (133 B) to bank 63 | 133 | **UNAVAILABLE — the Manager's §10 forbids additional fixed-bank consumption** |
| **remaining shortfall** | **763** | |

### The alternative — requiring Headquarters approval

> **RECOMMENDED: a second switchable bank (bank 5) for combat logic, with the
> single per-frame far call ALTERNATING its target bank.**

```
battle_enter's interactive loop (fixed bank 63):
    jsr wait_frame
    lda bt_tick ; and #1
    bne present
compute:  far_bank = 5 ; far_addr = combat_tick     <-- ONE far call
          jsr far_call
          jmp next
present:  far_bank = 4 ; far_addr = battle_frame    <-- ONE far call
          jsr far_call
next:     inc bt_tick
```

| constraint | preserved? |
|---|---|
| **one scene-level far call per frame** | **yes** — exactly one, every frame. Only the *target* alternates |
| **no nested far calls** | **yes** — neither bank calls the other; both return to bank 63 |
| no mapper writes from NMI | yes — unchanged |
| no switchable-bank dependency in NMI | yes — unchanged |
| mapper restoration | yes — `far_call` already restores window A from `mmc3_banks + 6`, so two target banks need no new restoration logic |
| 84-byte queue budget | yes — only the presentation frame queues |
| **no additional FIXED-bank consumption** | **yes** — bank 5 is switchable; banks 2–61 hold 466,944 unused bytes |

**Forecast under the alternative:**

| | used | of 8,192 |
|---|--:|--:|
| bank 4 — presentation + its new hooks (~400 from F.6) | **3,055** | 37.3% |
| bank 5 — combat logic (F.2–F.7, ~5,900) | **5,900** | 72.0% |
| window-B resource bank — relocated data 3,365 + demo tables 2,668 | **6,033** | 73.6% |

**Every bank has real margin.**

**What it costs**, stated plainly:

* **The battle scene updates on alternate frames** — effectively 30 Hz for the
  interface. For a turn-based battle with no real-time input this is
  acceptable: a cursor move responds in 2 frames instead of 1.
* **OAM is unaffected**: the NMI DMAs from the shadow buffer every frame, so a
  frame that does not rebuild the shadow simply leaves the sprites where they
  were.
* **Shared helpers must live in bank 5**, not bank 63 (which is forbidden) —
  the RNG and the arithmetic helpers are used by combat, and the presentation
  does not need them. Any helper both sides need must be **duplicated**, and
  the estimate above allows ~200 bytes for that.
* **It must be qualified**: two banks alternating in window A, each restoring
  correctly, with a test asserting window A at a frame boundary is **4 or 5 and
  never anything else**, and the resource bank afterwards. The existing lesson
  — that a frame boundary can legitimately fall inside a per-frame far call —
  applies to both banks now.

**Alternatives if Headquarters declines bank 5:** (a) authorize the 133-byte
bank-63 move and cut ~630 bytes of scope — plausibly the status set or the AI
condition kinds; (b) stage F.6's Resonance presentation into a later milestone;
(c) accept a reduced ability/status set. **All three reduce approved
functionality**, which is why bank 5 is recommended.

### Resource delta

| | 022-A | corrected |
|---|---|---|
| combat code estimate | 3,610–5,150 | **6,300 (band 5,600–7,000)** |
| bank 4 after relocation | 5,274 free (3,102 relocated) | **5,537 free (3,365 relocated)** |
| fits? | yes, 124–1,664 margin | **NO — overflows in F.6 by 763** |
| recommendation | relocation alone | **relocation + bank 5, alternating far-call target** |

---

## Finding 11 — qualification and documentation corrections

### 11.1 The changed-file inventory — **seven** files

022-A §16 listed five. The submitted commit `7b5cece` contains seven:

| file | kind |
|---|---|
| `docs/milestones/M2F_ARCHITECTURAL_ASSESSMENT.md` | new, documentation |
| `tools/measure_battle_frame.py` | new, read-only measurement |
| **`tools/probe_window_b.py`** | **new, read-only measurement — omitted from §16** |
| `evidence/m2f-assessment/chr_occupancy.txt` | new, measured |
| `evidence/m2f-assessment/prg_occupancy.txt` | new, measured |
| `evidence/m2f-assessment/battle_frame.txt` | new, measured |
| **`evidence/m2f-assessment/window_b_reads.txt`** | **new, measured — omitted from §16** |

This revision adds two more: `tools/probe_window_b_lifecycle.py`,
`evidence/m2f-assessment/window_b_lifecycle.txt`, plus this report.

### 11.2 3,102 versus 3,365 bytes

022-A recommended relocating **3,102** bytes (the generated battlefield block
at `$8000–$8C1D`) while reporting **3,365** bytes of total data occupancy — the
difference being the 263-byte interface string block at `$95F8–$96FE`.

> **RECONCILED: the recommendation is now to relocate ALL 3,365 bytes**, both
> blocks. Finding 10's forecast depends on it, and the strings are read by the
> same far-called routines that read the rest.

### 11.3 The remote-publication statement

022-A §16 asserted "Nothing was merged, tagged, rewritten or **published**".
The first three describe this assessment's own actions and are accurate; the
fourth makes a claim about **remote state**, which this assessment neither
controls nor established.

> **CORRECTED to scope the claim to this work**: "This assessment performed no
> merge, tag, history rewrite or push. Remote publication is the Executive's,
> and the state of any remote branch is outside this assessment's evidence."

For the record, from **locally cached refs only** (no fetch was performed for
this revision): `origin/main` is at `e1b1758`, the accepted revision. The
assessment branch `m2f-assessment` is local.

### 11.4 Zero regression skips — not weakened

Retained exactly: **final qualification requires zero unexplained skips or
inventory changes**, pinned Mesen 2.1.1, reproducible builds on all targets,
and complete resource remeasurement. The gate is **not** weakened by any
correction here.

**Reconciled against the measured inventory**: `gate_runner.py --list` reports
**1,287**, matching the accepted record exactly, and the host-only collection
is **614 with zero skips** — but only after `make all`, because the fixture
ROMs are artifacts the host suite skips without. That artifact-dependence is
retained as a stated limitation.

### 11.5 The water-vblank remeasurement in F.1

Retained and **strengthened**. It was a stage acceptance criterion; it is now
also an **escalation condition**, because finding 10's bank-5 proposal moves
*more* code than relocation alone:

> **F.1 must re-measure the water-vblank margin and report it. The accepted
> value is a sampled 109 cycles, which moved 111 → 109 at M2-D purely from
> code relocation. Escalate if it falls below ~100.**

### 11.6 Qualification and negative-control additions

Six controls added for this revision's findings, continuing the numbering:

| # | control | the defect | must FAIL | must PASS |
|--:|---|---|---|---|
| 44 | `combat_react_before_negation` | commit the reaction before evaluating immunity | **CE-1** (immune target loses its mark) | the ordinary reaction test |
| 45 | `combat_mark_after_ko` | apply a mark without the still-alive guard | **CE-2** (mark on a KO'd target) | the KO test |
| 46 | `combat_multihit_collapse` | represent targets as a bitmask instead of `act_tseq` | the repeated-random-target hit-count test | the single-target multi-hit test |
| 47 | `combat_init_overflow` | non-saturating initiative add | the initiative width test at AGI 255 | ordinary initiative ordering |
| 48 | `combat_single_target_palette` | flash palette 2 on a **single**-target hit | a **rendered** oracle showing the ground changed | the group-action flash test |
| 49 | `combat_removal_stride` | emit an enemy's tiles as one contiguous run | the restored-background **rendered** oracle **and** a queue-refusal count | the tile-index test |

**Control 48 is the finding-6 control** and must be rendered-pixel based: a
tile-index or palette-register oracle would pass, because the palette write
*is* the intended mechanism for group actions — only looking at the ground's
pixels distinguishes the two cases.

**Control 49 mirrors M2-D's flat-filler control**: with a contiguous run, the
tile indices written are *correct* and the destination addresses are wrong, so
only rendered output and the refusal counter see it.

Additional coverage required by this revision:

* **per-scanline occupancy** under the deliberately constructed worst case
  (eight marks + all-target + a struck enemy + a displaced actor), plus the
  **static** `validate_battle` band check — two oracles, neither substituting;
* **RNG consumption as a protocol**: `rng_calls` asserted for fully specified
  scenarios including a miss, an immune target, a multi-hit and an AI turn;
* **window-B mapping lifecycle**: mapped before `battle_init_state`, held
  through `battle_fade_out`, bank 1 before the first map read on return;
* **outcome independence from target iteration order** (finding 9.5): a group
  action producing simultaneous defeat must report DEFEAT regardless of the
  order `act_tseq` happens to hold.

---

## Revised decision register — deltas only

The 022-A register stands except as follows. **Identifiers remain local to
M2-F and overwrite no historical decision record.**

| decision | change |
|---|---|
| **D1** — combat memory | **217 → 227 of 288 bytes, 61 spare.** `act_tmask` replaced by `act_tseq` + three per-combatant masks (finding 3) |
| **D2** — RES/LCK | **unchanged.** 8 bytes, draw 97 → 105 of 124, surplus 13 untouched |
| **D3** — banking and execution | **MATERIALLY REVISED.** Relocate **3,365** bytes (not 3,102); map window B **before `battle_init_state`**; the battle loop is inside `battle_enter` and calls **no `water_tick`**; and **relocation alone is insufficient — a second switchable bank (bank 5) with an alternating far-call target is now part of the recommendation** (finding 10) |
| **D4** — numerical model and RNG | **REVISED.** Saturating initiative; signed intermediates for accuracy, status and flee; clamp after each multiplicative stage; `rng_range` supported for **n ≤ 100** with the worst case at n = 86; xorshift32 estimated at **~356 cycles, band 300–420** [CALCULATED]; **generator selection deferred to F.2 against a measured cycle count and a verified period**; consumption restated as a **protocol** rather than a fixed count |
| **D5** — turn, action, status lifecycle | **REVISED.** All eight finding-9 decisions: Defend on the next **scheduled** turn; revival ineligible for the current round via `cb_flags` bit 7; Confusion **autonomous**; Poison/Blind duration-in-battle and flag-outside; outcome evaluated **once after the whole action**; cancellation confined to the current actor; invalidation handled differently before and after commitment; **enemy MP-cost abilities refused by the asset compiler** |
| **D6** — Resonance | **REVISED.** Eligibility, accuracy and negation established **before** any reaction commitment; the 12-step ordering of finding 2; **successful supportive actions defined**; eligibility governed by the **first successful qualifying hit per target**, tracked by masks rather than hit index; three counterexamples added |
| **D7** — resource formats | **unchanged**, plus the two new validation rules: enemy abilities may not cost MP (9.8), and AI weight totals normalise to ≤ 100 (4c) |
| **D8** — presentation and CHR | **MATERIALLY REVISED.** The palette-isolation claim is **withdrawn**; a **4-sprite impact burst** replaces it for single-target damage, with a global palette flash retained **for group actions only**; **party KO artwork dropped** so the combined new CHR cost is **7 tiles of 14, not 13**; removal costs recomputed row-aware (172 bytes for the boss, not 100); `q_plan` re-specified for simultaneous removals; per-scanline worst case **12 unstaggered**, target **≤ 6** with a static check |
| **D9** — M3 boundaries | **unchanged** |
| **D10** — sequence and qualification | **REVISED.** Estimate **6,300 (band 5,600–7,000)**; cumulative per-stage bank forecast added; **six new controls (44–49)**; water-vblank remeasurement is now an **escalation** condition |

---

## Revised verdict

### **CONDITIONALLY FEASIBLE** — six conditions

| # | condition | change from 022-A |
|--:|---|---|
| **C1** | **Relocate all 3,365 bytes of bank-4 data to a window-B resource bank** | revised: 3,102 → 3,365 |
| **C2** | **A second switchable bank (bank 5) for combat logic, with the single per-frame far call alternating its target** | **NEW** — relocation alone overflows bank 4 by 763 bytes in F.6 |
| **C3** | Approve the 8-byte persistent RES/LCK allocation | was C2 |
| **C4** | Settle the Resonance precedence decisions — **reaction after negation**, reaction before application, creator reassignment on refresh, and the **first-successful-qualifying-hit** eligibility rule | expanded |
| **C5** | Approve the compile-time per-scanline band check **and** the runtime occupancy oracle | expanded: both, not one |
| **C6** | Approve the explicitly temporary ITEM adapter | was C5 |

**Why still feasible.** The two resources that were comfortable remain
comfortable with margin to spare: the overlay at **227 of 288** and the battle
frame at **19,873 idle cycles** [MEASURED]. The newly identified shortfall is
in **switchable** PRG, of which banks 2–61 hold **466,944 unused bytes**, and
the mechanism to reach them — the far-call ABI — is already qualified at depth
1. **No finding in this review touched a resource that is actually scarce.**

**What would make it NOT feasible**: a refusal of both C1 and C2, which would
leave 2,172 bytes for 6,300 bytes of combat code with no relief valve that
does not consume fixed bank 63.

### Remaining uncertainties

| | |
|---|---|
| **U1** | The 6,300-byte estimate is **calculated from comparable modules**, not measured. If it is 30% low, bank 5 still holds it; if it doubles, it does not |
| **U2** | The battle-frame figure comes from **eight conditions**, and none of them ran combat code. The alternating-bank model halves the presentation's update rate, which **no one has seen** |
| **U3** | The xorshift32 cost is **calculated, not measured**, and the generator choice is deferred to F.2 |
| **U4** | The exit-path window-B measurement does **not separate** `battle_fade_out` and `battle_restore` from `load_scene`; the attribution rests on the fade-in path measuring zero |
| **U5** | The per-scanline worst case is **constructed by reasoning**; whether a real formation can reach 12 depends on authored geometry no one has authored yet |
| **U6** | The **water-vblank margin was not re-measured** and D3 now moves more code than before. Carried as an F.1 escalation condition |

All 022-A measurement limitations are **retained**.

---

## Baseline and working tree

| | |
|---|---|
| accepted main | `e1b17584b4de61463b1fab829e3db07bc40af694` |
| accepted M2-E implementation | `d1ca441ef166f77aa15db3e85d07c6d453e24c21` |
| **production ROM** | **`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`** — byte-identical, unchanged by this revision |
| branch | `m2f-assessment`, local; `main` untouched at the accepted revision |
| production source, config, assets, tests | **unmodified** |

**No production implementation, RAM allocation, overlay expansion, resource
relocation, CHR allocation, merge, tag, history rewrite or publication.**

**Stopping at the architectural review gate** for the Milestone Manager's
review before escalation to Headquarters.
