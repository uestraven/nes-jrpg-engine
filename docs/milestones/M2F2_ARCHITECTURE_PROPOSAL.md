# M2-F.2 — Initiative and Turn Lifecycle: architecture proposal

> **STATUS: ARCHITECTURE PLANNING. PRODUCTION IMPLEMENTATION NOT
> AUTHORIZED.** Prepared against the M2-F Milestone Manager's proposal
> revision 0.1. No production source, artifact or allocation is changed by
> this document; the production ROM remains
> `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`.
> Every §20 decision is **requested, not presumed**.

Supporting calculations are in `evidence/m2f2-planning/`. The candidate
routines there are **planning assembly**: assembled and linked by the pinned
ca65/ld65 into a throwaway flat image and executed on the project's own
verification CPU, so the size and cycle figures below are **measured**. No
Makefile target builds them and no production module includes them.

---

## 1. What the calculations changed about the proposal

Five things the proposal carries forward turned out to be wrong or
understated once computed. They are listed first because they change what
should be approved.

| § | the proposal's position | what the calculation shows |
|---|---|---|
| 3.3 | asks whether odd spreads are centred | **They are not: odd spreads bias the mean by exactly +0.5**, with no saturation involved, for 44 of the 255 agility values |
| 4 | "do not claim the 0.08% figure universally" | Correct to doubt it. The exact figure ranges **0.2231% to 4.7313%** across the agility range — the *best* case is already 2.8× the quoted figure, and the worst is 59× |
| 4 | expects saturation to be the worst case | **Low agility is worse than high**: 4.73% at agi 1 against 2.91% at agi 255 |
| 6.4 | names spread 48 as the worst rejection case by implication | **The worst spread is 42**, at P(accept) 0.840 — spread 48 accepts 0.957 |
| 13.2 | ~900-byte estimate, "cannot be treated as occupancy" | An itemized estimate with 559 bytes **measured** lands at **1,059**; bank 5 has 7,662 free so PRG is not the constraint. **The fixed bank is**, and even the cheapest dispatch arrangement exceeds the five remaining bytes |

---

## 2. Initiative specification

### 2.1 The formula, restated exactly

```
effective_agi = clamp(1, 255, base_effective_agi)
spread        = clamp(4, 48, floor(effective_agi / 2))
roll          = uniform_integer(0, spread)          # INCLUSIVE: spread + 1 values
initiative    = clamp(1, 255, effective_agi + roll - floor(spread / 2))
```

**`uniform_integer(0, spread)` is read as inclusive of both ends.** That
reading is what makes an odd spread asymmetric, and the proposal does not say
which it intends. **D1 must settle it**: an exclusive reading would change
every figure below.

The intermediate spans **−23 … +303** (agi 255 + roll 48 − offset 24 at the
top; agi 1 + roll 0 − offset 24 at the bottom), so a **16-bit signed**
intermediate is the minimum. The measured `init_one` candidate uses
`cmb_a`/`cmb_a+1` for exactly that and saturates from the high byte's sign.

### 2.2 Odd spreads are not centred

`roll` spans `0 … spread` and the offset is `floor(spread/2)`, so the result
spans `agi − floor(s/2) … agi + ceil(s/2)` — **one more value above than
below whenever `s` is odd**.

| agi | spread | min | max | mean − agi |
|--:|--:|--:|--:|--:|
| 8 | 4 | 6 | 10 | 0 |
| 10 | 5 | 8 | 13 | **+1/2** |
| 12 | 6 | 9 | 15 | 0 |
| 94 | 47 | 71 | 118 | **+1/2** |
| 96 | 48 | 72 | 120 | 0 |

44 of 255 agility values have an odd spread, in contiguous pairs (10–11,
14–15, 18–19, …). The bias is small and uniform, and it is **not** what §3.3
asked about at the boundaries — it is present in the interior.

**Two ways to remove it, if Headquarters wants it removed:** force the spread
even (`spread = clamp(4, 48, floor(agi/2)) & ~1`), or round the offset up
(`ceil(spread/2)`), which biases −0.5 instead. **Neither is recommended
here**; the question belongs to D1.

### 2.3 Saturation, at both ends

| agi | distinct values | P(at the cap) | mean − agi |
|--:|--:|--:|--:|
| 1 | **3** | **0.600** | +0.60 |
| 2 | 4 | 0.400 | +0.20 |
| 3–6 | 5 | 0.200 | 0.00 |
| 231 | 49 | 0.020 | 0.00 |
| 250 | 30 | 0.408 | −3.88 |
| 255 | **25** | **0.510** | **−6.12** |

At agi 255 the formula yields 25 distinct values with **51% of the mass on
255 itself**; at agi 1, three values with **60% on 1**. Saturation therefore
**collapses the distribution**, and that is what drives the tie figures in §3.

**This is a real design consequence, not a rounding detail:** two combatants
at agi 255 are far more likely to tie than two at agi 100, so the fastest
combatants in the game have the *least* reliable ordering.

### 2.4 Order reversal works

§3.3 requires a non-zero chance of reversal for close agilities and a
meaningful advantage for faster combatants. Both hold:

| agi A | agi B | P(A > B) | P(B > A) | P(tie) |
|--:|--:|--:|--:|--:|
| 10 | 11 | 0.2778 | 0.5833 | 0.1389 |
| 20 | 22 | 0.2727 | 0.6591 | 0.0682 |
| 100 | 110 | 0.3086 | 0.6751 | 0.0162 |
| 100 | 124 | 0.1249 | 0.8646 | 0.0104 |
| **100** | **150** | **0.0000** | **1.0000** | 0.0000 |
| 254 | 255 | 0.3549 | 0.3853 | 0.2599 |

A 50-point agility gap is **absolute** — the ranges no longer overlap — which
is a design statement worth making deliberately rather than discovering.

---

## 3. Tie resolution, and the bias the proposal was right to doubt

### 3.1 The recommended rule

1. Higher `cb_init` first.
2. Else higher `cb_tie` first.
3. Else **lower slot index** first.

Deterministic for a fixed seed and state, no rerolls, no unbounded cost.
**Recommended for D2 as stated.**

### 3.2 The residual bias, computed exactly

For eight combatants at identical agility, P(the slot index decides **some**
pair):

| agi | P(slot decides some pair) |
|--:|--:|
| 1 | **4.7313%** |
| 4 | 2.1781% |
| 10 | 1.8167% |
| 20 | 0.9927% |
| 50 | 0.4204% |
| **100–231** | **0.2231%** ← the minimum |
| 240 | 0.6311% |
| 255 | **2.9124%** |

**The 0.08% figure does not survive.** It described a single *pair* drawing
from 256 with distinct initiatives already likely. For a full eight-combatant
round the birthday bound over 256 applies to the whole colliding group, and
the floor across the entire agility range is **0.2231%** — itself 2.8× the
quoted figure. The U-shape is saturation at both ends collapsing the
initiative distribution so that `cb_tie` becomes the only discriminator.

### 3.3 What a player would notice is smaller

Measured end-to-end over 100,000 simulated rounds with the real generator and
the real range mapper:

| agi | slot decided the **lead** position | first-actor spread across 8 slots |
|--:|--:|--:|
| 100 | **0.03%** | 4.13% of the mean |
| 255 | **0.80%** | 2.62% of the mean |

"Some pair was decided by slot" and "the lead was decided by slot" are
different quantities and both are reported, because only the second is
observable in play.

**The residual bias is accepted as reasonable and the quantification is the
deliverable** — §4 forbids claiming it is universally negligible, and it is
not.

---

## 4. RNG architecture

### 4.1 Candidates, measured

| candidate | bytes | cycles/sample | period | verdict |
|---|--:|--:|---|---|
| xorshift32 (13,17,5) | 163 | 450 | **verified 2³²−1** | the canonical triple; most expensive |
| **xorshift32 (8,9,23)** | **133** | **288** | **verified 2³²−1** | **recommended** |
| 32-bit Galois LFSR, taps `$A3000000` | 33 | **432** | verified 2³²−1 | the trap §6.2 names |

**The period is verified, not cited.** A xorshift step is linear over GF(2),
so its period is the multiplicative order of its 32×32 transition matrix;
with 2³²−1 = 3·5·17·257·65537 the check is exact and takes under a second.
`evidence/m2f2-planning/rng_period.txt`.

**And the verification earned its keep**: of the byte-aligned variants tried,
**(8,23,9), (16,9,23) and (24,9,23) are NOT full period** while (8,9,23) is.
The triple cannot be guessed from a byte-alignment argument.

**The LFSR is the mistake §6.2 warns against.** Its bit step is by far the
smallest and cheapest routine here — 23 bytes, 42 cycles — and a whole output
byte needs **eight** of them, so per *sample* it is more expensive than the
recommended xorshift. Selecting it because it is small would be exactly the
error.

Zero is a fixed point for every candidate, by construction: a linear map
sends 0 to 0. This is why M2-F.1 seeds a fixed non-zero value and why
`break_combat_rng_seed_zero` exists.

### 4.2 Output byte and quality

Over 2²⁰ consecutive outputs from the M2-F.1 seed, all four byte positions
are uniform (χ² 236–280 against a 255-d.o.f. band of roughly 186–331) and the
low byte's serial correlation is ≤ 0.0016 at lags 1–4. **The low byte is
recommended** — it is free on the 6502, being `rng_state + 0`.

**A 32-bit xorshift is not a cryptographic generator and this does not claim
it is.** What the figures establish is uniformity and the absence of gross
serial structure at the scale a battle uses — a few hundred draws per
encounter. No claim beyond that is made.

### 4.3 Range mapping

Rejection sampling, threshold `floor(256/n) · n`:

| spread | n | P(accept) | E[draws] | P(≥4 rejections) |
|--:|--:|--:|--:|--:|
| 4 | 5 | 0.99609 | 1.004 | 2.3e−10 |
| 7, 15, 31 | 8, 16, 32 | **1.00000** | 1.000 | 0 |
| **42** | **43** | **0.83984** | **1.191** | **6.6e−04** |
| 48 | 49 | 0.95703 | 1.045 | 3.4e−06 |

**The worst spread is 42, not 48.** Over sixteen logical samples at the worst
spread, E[raw draws] = 19.05 and P(any sample needs ≥ 4 retries) ≈ 1.05%.

Lemire multiply-shift without rejection would remove the tail at a relative
bias up to **16.8%** at the worst spread — quantified here so it can be
rejected on evidence rather than on taste. **Rejection with a bounded
per-frame retry schedule is recommended for D3.** It is unbiased because an
exhausted budget simply resumes: the state has advanced and nothing is
discarded.

### 4.4 Consumption contract

Superseding the addendum's contradictions, as §6.5 recommends:

> For each combatant **eligible at round initialization**, in **ascending
> slot-index order**: one initiative-range sample, then one full-byte tie
> sample. Absent and KO combatants consume none. A rejection advances the raw
> state and is **not** a completed logical sample.

`rng_calls` counts **completed logical samples, modulo 256**, so a full
eight-combatant round advances it by 16 and it wraps every 16 rounds. Raw
advances including rejections are observable only in qualification traces.
**Requested as D3; §6.5 requires Headquarters approval before
implementation.**

No presentation routine may consume a random value — control 20.

### 4.5 A scratch conflict the planning found

The range mapper cannot keep its bound or threshold in `tmp0`–`tmp3`: the
generator clobbers all four on its first instruction. The first planning
version did exactly that and the modulo loop spun on rubbish. §6.2 asks for
register and scratch clobbers to be established; establishing them found
this. **An implementation needs two scratch bytes the generator does not
touch**, and `cmb_*` can supply them without new allocation.

---

## 5. Round and turn lifecycle

### 5.1 Eligibility

Two predicates, deliberately separate — measured at 25 and 21 bytes:

| predicate | tests | used for |
|---|---|---|
| **participate** | LIVE ∧ ALIVE ∧ ¬FLED | building the order, once per round |
| **schedulable** | participate ∧ ¬ACTED ∧ ¬REVIVED | revalidating before each selection |

**`CB_F_LIVE` is never read as positive HP** — §5.1 states it and the
candidate tests the two bits separately.

### 5.2 Order representation

`cb_order[8]` holds **slot indices**, ascending-eligible then `$FF`
sentinels, exactly as §8.1 recommends. **No stored population count**: the
sentinel terminates the sequence, so nothing can take a prefix bound on a
count — the `ent_count` and `party_count` lesson for the fourth time.

The comparator treats `$FF` as lowest, so sentinels sort to the end with no
special case.

### 5.3 Sorting

Insertion sort over at most eight indices: **60 bytes for the sort plus 49
for the comparator**, measured. §8.2's 28-comparison bound holds.

**MEASURED ANOMALY, AND IT IS A FINDING.** The sort is **most expensive when
nothing is eligible**: 2,553–2,617 cycles for an all-sentinel array against
568–632 for a populated one. An empty array doing four times the work of a
full one is backwards, and it is the shape §10.2 and control 15 warn about.
An implementation should **return early when the order is empty** rather than
sort sentinels.

### 5.4 Turn completion

`complete_turn` guards against a repeated completion event by testing the
**ACTED bit on the actor itself** rather than a separate latch — a second
completion finds the bit set and does nothing. 32 bytes, measured. This
avoids a new field and satisfies §9.4's "must not be accepted repeatedly"
without §11.2's prohibited borrowing.

---

## 6. Worst-case execution and scheduling

### 6.1 Measured round cost

Assembled, linked and executed on the verification CPU:

| scenario | roll | build+sort | select+complete | total |
|---|--:|--:|--:|--:|
| eight at agi 100 | 6,958 | 604 | 1,339 | 8,901 |
| eight at agi 255 | 6,938 | 604 | 1,339 | 8,881 |
| **eight at agi 1** | **12,555** | 593 | 1,339 | **14,487** |
| eight at agi 84 (worst spread) | 7,558 | 582 | 1,339 | 9,479 |
| four live, four empty | 3,426 | 568 | 691 | 4,685 |
| one live only | 1,057 | 505 | 199 | 1,761 |
| none eligible | 250 | **2,553** | 35 | 2,838 |
| all present, all KO | 250 | **2,617** | 35 | 2,902 |

**Worst measured whole round: 14,487 cycles** — 48.6% of an NTSC frame and
72.9% of the worst sampled M2-F.1 battle-frame idle.

### 6.2 Why low agility is the expensive case

Not the RNG: the modulo. Reducing a byte modulo `n` by **repeated
subtraction** costs `O(256/n)` — up to 51 subtractions at `n = 5`, which is
the smallest spread and therefore the *lowest* agility. agi 1 costs 12,555
cycles against agi 100's 6,958 for that reason alone.

**An implementation should not use repeated subtraction.** For the five
power-of-two spreads (8, 16, 32) the reduction is a mask and free; for the
rest, a small reciprocal table indexed by spread, or a subtract-shift ladder,
removes the asymmetry. Costing that is F.2-A work.

### 6.3 Scheduling recommendation

**The worst round fits inside the sampled idle and that is not permission to
put it in one frame.** §14.1 says the sampled figures are not budgets and
§14.3 forbids the inference. Three costs are **not** in the 14,487:

* the scheduler state machine and its dispatch, which do not exist yet;
* **149 cycles of far-call overhead per slice**, paid once per crossing;
* the rejection tail, which has no unconditional bound.

**Recommended: three bounded slices**, matching the three measured columns,
because they are separately schedulable and separately measured —
ROUND_ROLL, ROUND_SORT, TURN_SELECT. Each has a measured bound; the roll
slice additionally needs the retry budget of §4.3 so its own bound holds.

**Requested as D7.**

---

## 7. Resource assessment

### 7.1 PRG, itemized

**MEASURED — 559 bytes.** RNG 133, range mapper 45, eligibility 25 + 21,
initiative arithmetic 87, order construction 30, insertion sort 60,
comparator 49, actor selection 47, turn completion 32, round boundary 30.

**ESTIMATED — 500 bytes.** Roll driver 90, scheduler state machine 180, actor
publication 70, empty-population hold 60, order invalidation 40, bank-4
consumption 60.

**Total 1,059 bytes**, against **7,662 free in bank 5 in one run**. PRG is not
the constraint. The earlier ~900-byte figure is in the same region, which is
reassuring and is **not** confirmation: it was for a different design on a
different baseline.

### 7.2 The fixed bank is the constraint, and five bytes will not do

Bank 63 world-code occupancy is **4,290 of the ratified 4,295** — five bytes,
which §13.3 says are not automatically authorized.

The M2-F.1 precedent is exact: `battle_init_combat` is an 18-byte trampoline
plus one 3-byte `jsr` = **21 bytes**, and the Y-mode variant with two call
sites cost **28** and would have breached the ceiling. A second far-call
target for the scheduler costs the same shape:

| arrangement | fixed-bank cost |
|---|--:|
| a second trampoline | ~18 + 3 per site |
| **a parameterised entry reusing the existing one** — `far_addr` from a two-entry table indexed by a mode byte | **~8 + 3 per site** |
| dispatching a scheduler tick through `battle_compose`'s existing call with a mode byte the callee reads | **~8** |

**Even the cheapest arrangement exceeds five bytes.** An explicit additional
fixed-bank authorization request is therefore **expected to be necessary**,
and §13.3 requires it be submitted rather than worked around. The third row
is the one worth costing first.

**Requested as D10.** No arrangement is recommended here.

### 7.3 Everything else holds at zero

Zero additional permanent RAM, zero zero-page, zero overlay expansion, no new
overlay fields, no CHR. The fields in §11.1 suffice; `cb_turn` serving as a
roll cursor during construction and an order cursor afterwards is the one
dual use proposed, and §11.2 requires that transition be explicit and
independently qualified — accepted as a condition.

### 7.4 The branch constraint

`init_party`'s closing `bpl slot` is at **exactly −128**. §13.4 forbids
touching it during planning and this proposal does not. Any F.2 change to
seeding that adds a byte to that routine will break the build, and the three
M2-F.1 controls that patch it are size-neutral for the same reason.

---

## 8. Presentation synchronization

* The active-character highlight and ready displacement follow the
  **scheduled** party member. The manual demonstration selector **ceases to
  be an authority**; whether its left/right inputs become inert or are
  reassigned is **D8**.
* **A scheduled enemy slot is 4–7 and is not a valid party index.** §15.2's
  hazard is real and the publication state must distinguish "no party actor"
  from "party actor 0" — the `bt_mark` and `ent_def` lesson. Control 14 covers
  it.
* The presentation animation duration must not change. **The 26-frame figure
  is `qualify_dispatch_ordering.py`'s sampling, not the timer constant**
  (`BT_ANIM_FRAMES` is 32), and M2-F.1's qualification already keeps the two
  apart; F.2 must use comparable measurements and distinguish scheduler
  latency, command selection, animation duration and completion latency.
* No initiative order, enemy HP, level, resistance or Resonance information
  is exposed.

---

## 9. Qualification and control plan

The §16 matrix and the §17 twenty controls are adopted as written, with three
additions the calculations imply:

| addition | why |
|---|---|
| a control that reads `uniform_integer` as **exclusive** | the inclusive/exclusive reading changes every distribution figure, and nothing else would catch a silent switch |
| a control that makes the **modulo** biased (plain `& (n−1)` for non-power-of-two n) | §6.4 forbids an undocumented modulo shortcut; a bias of up to 16.8% must fail a distribution test |
| a control that **sorts an empty order** instead of returning early | §5.3's measured anomaly; without it the early-out could be removed and only a cycle measurement would notice |

Reuse where genuine: `break_combat_rng_seed_zero` already covers control 1,
and `break_combat_redraw_cleared_early` and `break_combat_newform_never_raised`
already cover the formation-replacement half of controls 16 and 17.

**Every new control must be size-neutral if it patches `init_party`**, and
must not anchor on text shared between `init_party` and `init_enemies` — both
M2-F.1 lessons.

---

## 10. Decisions requested

D1 initiative formula **and the inclusive/exclusive reading of
`uniform_integer`, plus whether the +0.5 odd-spread bias is accepted**.
D2 tie resolution as stated, **with the 0.2231%–4.7313% bias accepted**.
D3 xorshift32 (8,9,23), low byte, rejection mapping with a bounded retry
schedule, and the `rng_calls` semantics of §4.4.
D4 eligibility and round lifecycle as §5.
D5 deterministic no-effect enemy turns.
D6 the empty-population safe hold.
D7 three bounded slices and their bank placement.
D8 initiative-driven actor selection and the fate of the manual selector.
D9 formation-replacement order invalidation.
D10 **the additional fixed-bank authorization, which the arithmetic says will
be needed.**

**No decision is presumed approved.** Stopping at the M2-F.2 architecture
approval gate.
