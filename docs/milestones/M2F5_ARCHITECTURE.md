# M2-F.5 — 025-A: baseline and architecture reconciliation

Assignment 025-A. Establishes the accepted baseline, the ability contract, the
status lifecycle and the resource targets 025-B must measure against.

**Nothing here is an implementation.** No production source is changed by this
work package.

---

## 1. Baseline, verified

| record | accepted identity | verified |
|---|---|---|
| main revision | `379019ce90299d3888697fd860245d5fcae74cf6` | ✔ `m2f4-complete` |
| last production-source revision | `cd72702` | ✔ |
| reusable engine ROM | `8555df95e4064524ced2ad13e0d7bab714561b0957cda445c4a34376a1b4bbd1` | ✔ rebuilt and compared |
| Celestina combat demo ROM | `a53e4347cd5e3f5710d1c2a1d6481c808b0861a2e59219c6443877c21ae6a74a` | ✔ rebuilt and compared |
| protected regression inventory | 1,504 | ✔ `gate_runner --list` |

Development branch `m2f5-functional-abilities-status`, from `m2f4-complete`.

---

## 2. The single most important finding: the model already reserves the state

**The 238-byte combatant overlay already carries every field this milestone
needs, declared and unused.** M2-F.1 §9 deliberately completed the model "so
the ledger can be checked once rather than renegotiated per milestone", and
that decision pays here:

| field | offset | what M2-F.5 needs it for | state today |
|---|--:|---|---|
| `cb_emag` | +56 | effective MAG, magical damage | populated, unread |
| `cb_eres` | +64 | target RES, magical reduction | populated, unread |
| `cb_limit` | +152 | limited-use charges, 2 abilities × 4 bits | declared, unused |
| `cb_st_incap` | +96 | Sleep / Paralysis / Confusion | declared, unused |
| `cb_st_speed` | +104 | Haste / Slow | declared, unused |
| `cb_st_pois_sil` | +112 | Poison and Silence | declared, unused |
| `cb_st_blind` | +120 | Blind | declared, unused |
| `act_tseq` | — | the ordered target sequence | exists, single-entry today |

> **Status effects, resource costs and magical damage therefore need ZERO new
> permanent RAM and ZERO new overlay bytes**, which §14's binding restrictions
> require. 025-B measures code, not storage, for these.

### The status packing, as specified

Four bytes per combatant, nibble-packed, **two exclusive groups and three
independent statuses** — exactly the closed set of eight §8 names:

| byte | bits 4–7 | bits 0–3 | group |
|---|---|---|---|
| `cb_st_incap` | kind: 0 none, 1 **Sleep**, 2 **Paralysis**, 3 **Confusion** | rounds | **exclusive** |
| `cb_st_speed` | kind: 0 none, 1 **Haste**, 2 **Slow** | rounds | **exclusive** |
| `cb_st_pois_sil` | **Silence** rounds | **Poison** rounds | independent |
| `cb_st_blind` | reserved | **Blind** rounds | independent |

The exclusivity §9 requires is **structural**: a kind nibble holds one value,
so Sleep and Paralysis cannot coexist by construction rather than by a runtime
check. Poison, Silence and Blind coexist freely, which is what §9's
"independent coexistence where permitted" means. A duration above 15 is
**unrepresentable**, which is §9's four-bit requirement.

---

## 3. The ability contract

`M2F_ARCHITECTURAL_ASSESSMENT.md` §10.2 specifies a **16-byte ability record**
and it is adopted unchanged. Ability behaviour is resource-defined, as §5.1
requires: nothing is keyed to Celestina, an enemy identity or a demonstration
name.

| off | field | M2-F.5 use |
|--:|---|---|
| 0 | `name` index | the menu column's ≤ 6-character label |
| 1 | `kind` | physical / magical / heal / cleanse / revive |
| 2 | `power` | sixteenths; 16 = ×1.0 |
| 3 | `flat` | healing's flat term |
| 4 | `accuracy` | 5–99 |
| 5 | `element` | 4-bit element, 4 spare |
| 6 | `cost_kind` | free / MP / HP / limited |
| 7 | `cost_amount` | |
| 8 | `cost_slot` | which `cb_limit` nibble |
| 9 | `target_mode` | single / all / random-n / self / ally / toggleable |
| 10 | `hits` | 1–8 |
| 11–13 | `status_id`, `status_chance`, `status_dur` | status application |
| 14–15 | `mark_id`, `mark_base` | **Resonance — see disposition D3** |

### The damage and healing models, from §7.4–7.6

```
physical:  raw = cb_eatk[a] * power / 16 ;  red = cb_edef[t] / 2
magical:   raw = cb_emag[a] * power / 16 ;  red = cb_eres[t] / 2
dmg = raw - red
dmg = dmg * row_num / row_den        ; PHYSICAL ONLY -- see below
dmg = dmg * elem_num / elem_den
if critical:  dmg = dmg * 3 / 2      ; physical only; no critical healing
if defending: dmg = dmg / 2
dmg = clamp(1, 9999, dmg)
```

**"RES is to MAG what DEF is to ATK."** §5.2's requirement that magical
abilities not inherit melee row penalties is satisfied by omitting the row
step from the magical pipeline, which is what §7.5 already specifies — not by
a special case at the call site.

Healing reuses the same pipeline with `kind = heal`, no row step, **no
critical** (§5.3) and saturation at maximum HP rather than at 9999.

---

## 4. Four architectural dispositions

§4 of the delegation requires that conflicts and unspecified essentials be
resolved by focused disposition rather than silent interpretation. Four
qualify.

### D1 — Round-boundary ordering is promoted from PROPOSED to BINDING

`M2F_SPECIFICATION_ADDENDUM.md` §2.6 is already **[BINDING]** on durations.
§2.7's seven-step round initialization is **[PROPOSED]**, and §9 of this
delegation directs that round-boundary status processing "preserve the
authoritative ordering preceding initiative construction". **Adopted as
binding, unchanged:**

1. clear `cb_flags` bit 7 (revived-this-round) for every combatant;
2. expire stale marks;
3. decrement status durations, clearing those reaching zero;
4. apply Poison, which cannot reduce HP below 1;
5. roll initiative for every present, alive combatant — one draw each;
6. sort `cb_order`;
7. `cb_turn = 0`.

Two orderings inside it are load-bearing and are restated so they cannot be
"tidied": **marks expire before statuses tick**, so a mark and a status applied
in the same round expire in the same round; and **Poison applies after statuses
tick**, so a Poison expiring this round does not also damage. Step 4 satisfies
§9's prohibition on an unapproved lethal round-boundary effect.

Step 1 is also what makes §5.4's "prevent participation until the following
round" work: revival sets bit 7, `schedulable` already rejects it, and round
initialization clears it.

### D2 — One logical RNG sample for weighted ability *and* target selection

**§11 names this as requiring either a compliant solution or a focused
exception. A compliant solution exists and is adopted.**

The ratified contract is **one logical sample per enemy turn**. Weighted
ability selection plus target selection naively needs two. Instead, draw
**one** value over the product and partition it:

```
n      = total_weight * eligible_targets        ; one modulus
sample = range_reject(n)                        ; ONE logical sample
ability = weight_bucket(sample / eligible_targets)
target  = nth_eligible(sample % eligible_targets)
```

* **Unbiased**, because `range_reject` is unbiased over `n` and a uniform
  value over `W × T` partitions into independent uniform values over `W` and
  `T`.
* **One `inc rng_calls`**, so the accounting contract is unchanged and
  `break_ai_rng_accounting.py` keeps its meaning.
* **Raw rejection draws remain separately observable**, because the partition
  happens after acceptance and touches no counter.

**The bound is the asset compiler's, not the runtime's.** `range_reject` takes
an **8-bit** modulus, so the compiler must refuse any behaviour whose
`sum(weights) × CB_ENEMY_MAX` exceeds 255 — naming the behaviour and the sum.
With four combatants per side a total weight of 63 is the ceiling, which is
far above any authored need. **Unrepresentable rather than runtime-checked**,
which is the pattern §6's MP-cost rejection already uses.

If 025-B measures this as infeasible in bank 5's remaining space, the fallback
is a focused exception — but it is not expected to be needed.

### D3 — The Resonance fields stay in the record and stay inert

The 16-byte ability record carries `mark_id` and `mark_base`, and Resonance is
**excluded** from M2-F.5 by §21. Two options: emit the fields inert, or omit
them and reformat in M2-F.6.

**Adopted: emit them, inert.** Reformatting a resource record in a later
milestone invalidates every offset in the reader, the validator and the tests
that pin them — the asset-regeneration hazard this project has already paid
for. Two bytes per ability is a smaller cost than a format migration, and
`validate_battle` will **refuse a non-NONE `mark_id`** so the inertness is
enforced rather than assumed.

### D4 — Every numerical parameter in §7 is provisional and none is adopted here

§4 directs that provisional assessment constants are not final balance
decisions, and CLAUDE.md records that **every numerical balance parameter
needs Headquarters authorisation**. The assessment's provisional figures —
`power` 16 for an ordinary attack, `ability_accuracy` 90, the AGI divisor 4,
`BLIND_PENALTY` 40, the ×3/2 critical, the ÷2 DEFEND — are **structural shapes
with placeholder values**.

025-B will implement the *shapes* and carry the existing ratified values where
M2-F.3 already set them (`ACC_BASE` 90, `CRIT_BASE` 2, `CRIT_CAP` 25,
`DMG_MIN` 1). **New** parameters — `BLIND_PENALTY`, status chances and
durations, per-element multipliers, healing flat terms — are authored in the
resource tree, so they are **game-owned content** rather than engine
constants, and the demonstration's values are demonstration content. Any
figure that must live in `world.inc` as an engine constant will be listed in
the 025-B escalation for explicit authorization.

---

## 5. Resource targets for 025-B to measure

**§14 is explicit that physical free space is not authorization**, and the
starting position leaves almost nothing:

| bank | occupancy | ceiling | authorized remaining |
|---|--:|--:|--:|
| 4 — presentation | 3,567 | 3,567 | **0**, +5 for the painter safeguard only |
| 5 — combat execution | 3,069 | 3,412 | **343** |
| 6 — battle resources | 3,435 | 3,440 | **5** |
| 63 — fixed | 4,269 | 4,269 | **0** |

### What must be budgeted, and where it has to live

| # | item | bank | nature |
|--:|---|---|---|
| 1 | ability definitions, element and status property tables, character availability, behaviour rule lists | **6** | data — certain to exceed 5 bytes |
| 2 | magical damage and healing in the resolver | **5** | code |
| 3 | cost handling: check, deduct, revalidate, saturate | **5** | code |
| 4 | target-sequence expansion: self, ally, all, random-n, toggle, repeated hits | **5** | code |
| 5 | status processing: application, round-boundary tick, restriction checks, cleanse, revive | **5** | code |
| 6 | enemy ability selection with weighted rules and D2's partition | **5** | code |
| 7 | presentation: status and MP feedback, healing and cleanse outcomes | **4** | code — **0 authorized** |
| 8 | the painter restoration safeguard | **4** | code — **5 authorized**, §15 |

**Items 1 and 7 cannot be absorbed at all** and item 1 is the largest single
claim: at the specified 16 bytes an ability record is an ability record, and a
demonstration needs on the order of a dozen.

**025-B will submit ONE consolidated escalation**, as §14 requires, with a
measured budget per item rather than repeated byte-level increments. The
likely shape is a request for a new switchable bank for abilities and status
code, since banks 5 and 6 cannot hold the milestone between them — but that is
for measurement to establish, not for this document to assume.

### The painter safeguard is authorized and is 025-B's first implementation

§15 authorizes **up to five bytes of bank 4, ceiling 3,572**, for the
documented safeguard alone, and requires the limitation be resolved **before**
expanded combat presentation is adopted — precisely because new ability
workloads change queue contention, which is the condition M2-F.4's acceptance
was scoped to. The approach is recorded in `M2F4_ACCEPTANCE_MATRIX.md` §5:
capture the pass direction in bit 7 of `anm_shake` instead of re-reading
`bt_enemy_want` at completion. **The actual cost will be measured, not
assumed**, and no overlay byte is authorized for it.

---

## 6. What 025-A does not decide

* No production source is changed.
* No numerical balance parameter is adopted (D4).
* No resource escalation is requested — that is 025-B's single consolidated
  submission.
* Boss behaviour architecture is **not** addressed; §10 defers it to a
  separate disposition if additional contracts prove necessary.
* Resonance, victory, defeat, rewards, inventory, persistence and equipment
  remain excluded by §21.
