# M2-F.2 — Initiative and Turn Lifecycle: architecture proposal

> **STATUS: ARCHITECTURE PLANNING, REVISION 0.2. PRODUCTION IMPLEMENTATION
> NOT AUTHORIZED.** Prepared against the M2-F Milestone Manager's proposal
> revision 0.1 and revised against the M2-F.2-P1 planning reconciliation
> direction. **Fourteen findings were corrected, nine of them defects in this
> document's own planning evidence** —
> `docs/milestones/M2F2_PLANNING_RECONCILIATION.md` records each one and its
> impact on D1–D10. Figures below are the corrected ones. No production source, artifact or allocation is changed by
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
| 3.3 | asks whether odd spreads are centred | **They are not: odd spreads bias the mean by exactly +0.5**, with no saturation involved, for 44 of the 255 agility values — and in the interior, not at the boundaries |
| 4 | "do not claim the 0.08% figure universally" | Correct to doubt it. The **exact** figure ranges **0.2230% to 4.7120%** across the agility range — the *best* case is already 2.8× the quoted figure |
| 4 | expects saturation to be the worst case | **Low agility is worse than high**: 4.7120% at agi 1 against 2.9108% at agi 255 |
| 6.4 | names spread 48 as the worst rejection case by implication | **The worst bound is n = 43**, at P(accept) 0.83984; n = 49 accepts 0.95703 |
| 6.4 | — | **Three bounds need no rejection at all** (n = 8, 16, 32) and the first implementation of the mapper **rejected every draw for exactly those three** |
| 13.2 | ~900-byte estimate, "cannot be treated as occupancy" | An itemized estimate with **632 bytes measured** lands at **1,132**; bank 5 has 7,662 free, so PRG is not the constraint |
| 13.3 | five bytes beneath the ceiling, "not automatically authorized" | **The best arrangement needs 20.** A quantified request for **+15** is made at §7.2 |
| 4 (MM) | recommends candidate B | **B is not strictly better**: it removes the +0.5 bias and *raises* the tie rate while losing all three free bounds |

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

| agi | exact | the earlier union bound |
|--:|--:|--:|
| 1 | **4.7120%** | 4.7313% |
| 4 | 2.1679% | 2.1781% |
| 10 | 1.8093% | 1.8167% |
| 20 | 0.9903% | 0.9927% |
| 50 | 0.4199% | 0.4204% |
| **100–231** | **0.2230%** ← the minimum | 0.2231% |
| 240 | 0.6306% | 0.6311% |
| 255 | **2.9108%** | 2.9124% |

**The earlier figures were a union bound, not the event's probability** —
a sum of per-score-group collision probabilities, which double-counts rounds
where two groups collide at once. Computed exactly by an
exponential-generating-function product; the bound overstated by at most
0.019 percentage points, so the conclusion is unchanged and the numbers are
now the probability.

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

| bound n | P(accept) | E[draws] | cycles, measured |
|--:|--:|--:|--:|
| 5 | 0.99609 | 1.004 | 675 |
| **8, 16, 32** | **1.00000** | 1.000 | **320** (mask path) |
| **43** | **0.83984** | **1.191** | 541 |
| 49 | 0.95703 | 1.045 | 541 |
| 86 *(future)* | 0.67188 | 1.488 | 466 |
| 100 *(future)* | 0.78125 | 1.280 | 466 |

**The worst bound is 43, not 48.**

**AND THRESHOLD 256 IS NOT REPRESENTABLE IN A BYTE.** For the three bounds
that need no rejection at all, `floor(256/n)·n` is exactly 256, which stored
in eight bits is 0 — so the first implementation's `cmp thr / bcc accept`
could never accept and **the retry budget exhausted on every call for bounds
8, 16 and 32**. The table above claimed `P(accept) = 1.00000` for exactly
those three because it was computed from the model while the assembly did the
opposite, and the harness **ignored the returned carry**, so an exhausted
budget looked like an accepted sample. A separate unconditional-acceptance
path with mask reduction is required, and is the cheapest path at 320 cycles.

**Verified** over bounds 5–49 plus 86 and 100: every bound produces its
complete value range with no gaps and no out-of-range value; the power-of-two
bounds take 0 rejections in 5,000 calls; exhaustion at n = 43 measures
**0.0595%** against a predicted 0.0658%; and the reduced value is uniform by
chi-square at every bound tested.

**The reduction is a bounded subtract-shift ladder, not repeated
subtraction.** Repeated subtraction costs O(256/n) and was the entire reason a
round at agility 1 cost 12,555 cycles against agility 100's 6,958. The ladder
is at most eight compare-subtract steps. A 25% residual spread remains — 675
cycles at n = 5 against 541 at n = 43, because a small n needs more shifts in
the up-phase — and is reported rather than claimed away.

Lemire multiply-shift without rejection would remove the tail at a relative
bias up to **16.8%** at the worst bound. **Rejection with a bounded per-frame
retry schedule is recommended for D3**, unbiased because an exhausted budget
resumes: the state has advanced and nothing was discarded.

**The exhausted-budget contract**, which §1 of the reconciliation requires and
the harness now enforces: no completed logical sample, no initiative computed
from a rejected byte, no advance of the roll cursor, and no tie byte drawn.
The slice resumes at the same slot.

### 4.4 Consumption contract

Superseding the addendum's contradictions, as §6.5 recommends:

> For each combatant **eligible at round initialization**, in **ascending
> slot-index order**: one initiative-range sample, then one full-byte tie
> sample. Absent and KO combatants consume none. A rejection advances the raw
> state and is **not** a completed logical sample.

`rng_calls` counts **completed logical samples, modulo 256**, so a full
eight-combatant round advances it by 16 and it wraps every 16 rounds. Raw
advances including rejections are observable only in qualification traces.

**Expected raw draws at the worst bound: 8 / 0.83984 + 8 = 17.5256.** Only the
eight range samples can reject; the eight tie bytes are unrestricted. An
earlier figure of 19.051 applied the rejection factor to all sixteen.
**Requested as D3; §6.5 requires Headquarters approval before
implementation.**

No presentation routine may consume a random value — control 20.

### 4.4a Seed mixing — the concrete procedure

§6.3 asks for production variability without new persistent state, and §5 of
the reconciliation direction asks for the procedure rather than the intent.

```
battle entry, in bank 5, before the first draw:

    s = $2C9EA17B                      ; the fixed base, as M2-F.1 seeds it
    s ^= frame_count                   ; 1 byte, free-running, NMI-advanced
    s ^= (pad1_hold  << 8)             ; how long the entry gesture was held
    s ^= (cb_round   << 16)            ; 0 at entry; non-zero on a later seed
    s ^= (demo_map   << 24)            ; which map the battle began from
    if s == 0: s = $2C9EA17B           ; the deterministic non-zero fallback
```

**Every input already exists.** `frame_count` is the runtime's own counter,
`pad1_hold` is the existing hold counter, `cb_round` and `demo_map` are
existing state. **No new persistent byte, no new overlay field, no entropy
source outside the machine, no wall clock and no save data** — §6.3's
prohibitions.

**The non-zero guard is mandatory and deterministic.** Zero is a fixed point
for every candidate generator, so a mix that happened to cancel would produce
a battle in which every random outcome is the same one. The fallback is the
base constant, not an arbitrary value, so the degenerate case is reproducible.

**THE QUALIFICATION OVERRIDE IS A BUILD-TIME SWITCH, NOT A RUNTIME ONE.**
A deterministic run needs the mixing skipped entirely, and a runtime flag
would be a new byte and a path that could be taken in production. The
proposal is a `.ifdef` around the mixing in `combat.s`, so the production
build contains no override at all and the isolated qualification build seeds
the base constant alone — the same mechanism `OVERLAY_PROBE` already uses.

**Variability is modest and is not claimed otherwise.** `frame_count` and the
hold counter together supply perhaps twelve or thirteen bits of practical
entropy at a battle boundary, so two battles entered at the same frame phase
from the same map with the same gesture duration will share a sequence. For a
demonstration battle that is acceptable; it is recorded as a limitation rather
than presented as randomness.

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

Insertion sort over the **valid compact prefix** of `cb_order`: 28
comparisons and 35 movements worst case for eight in reverse order, measured,
matching §8.2's bound.

**THE FIRST PROTOTYPE WAS BROKEN IN FOUR WAYS AND ITS TIMINGS MEASURED
NOTHING.** Its outer cursor lived in `tmp3`, never initialised and clobbered
by both the initiative arithmetic and the generator; `before($FF, $FF)`
returned **true**, so the relation was reflexive on sentinels and not a strict
order; the slot-index tie-break produced no defined answer; and it sorted all
eight entries with no early return. The timings were recorded **without
comparing the resulting order against anything**, so they described a routine
that terminated rather than one that sorted.

Verified now: ten named cases — empty, single, two sorted, two reversed, eight
sorted, eight reversed, equal initiative, equal initiative *and* tie, sparse
identities, four valid with four sentinels — plus all 24 permutations of four
distinct initiatives, each compared against an independently computed
expectation. The comparator is checked directly for irreflexivity, sentinel
handling and the slot tie-break.

| case | cycles | comparisons | movements |
|---|--:|--:|--:|
| empty order | **26** | 0 | 0 |
| single element | 41 | 0 | 0 |
| eight, already sorted | 830 | 7 | 7 |
| **eight, reverse order** | **2,573** | **28** | **35** |
| eight, equal initiative and tie | 998 | 7 | 7 |
| sparse slot identities | 374 | 3 | 4 |

**THE EMPTY-ORDER ANOMALY IS RESOLVED, NOT EXPLAINED AWAY.** The broken
prototype cost 2,553 cycles with nothing eligible against 604 with a full
roster, because it sorted sentinels. With the prefix count and the early
return it costs **26**. The original figures are retained in
`round_cycles.txt` and superseded by `round_cycles_v2.txt`.

### 5.4 Turn completion

`complete_turn` guards against a repeated completion event by testing the
**ACTED bit on the actor itself** rather than a separate latch — a second
completion finds the bit set and does nothing. 32 bytes, measured. This
avoids a new field and satisfies §9.4's "must not be accepted repeatedly"
without §11.2's prohibited borrowing.

---

## 6. The bounded scheduler

§6 of the reconciliation direction is explicit that a three-column timing
breakdown is not a scheduling architecture. This is the architecture.

### 6.1 Phases, and what each may do

| phase | work | bounded by |
|---|---|---|
| `ROUND_INIT` | flag maintenance, clear `cb_init`/`cb_tie`, `cb_turn = 0` | one pass over 8 slots |
| `ROUND_ROLL` | up to **two** combatants' samples per invocation | the retry budget, below |
| `ROUND_SORT` | build the prefix, then sort it to completion | 28 comparisons |
| `TURN_SELECT` | scan forward to the next schedulable entry | 8 entries |
| `PARTY_INPUT` | interactive; the existing command interface | one frame |
| `PLAYBACK` | the existing 26-frame presentation | unchanged |
| `ENEMY_PLACEHOLDER` | publish, do nothing, complete | one frame |
| `TURN_COMPLETE` | consume the turn, clear the actor | one invocation |
| `ROUND_COMPLETE` | nothing eligible remains; go to `ROUND_INIT` | one test |
| `NO_ELIGIBLE_HOLD` | a side has no available living combatant | one test, then idle |

**`ROUND_SORT` is deliberately not split.** It is 2,573 cycles worst case and
splitting an insertion sort requires preserving an outer cursor, an inner
cursor and a key across the boundary — three bytes that would have to come
from somewhere, for a saving the frame does not need.

### 6.2 Maximum work per invocation, and the retry budget

**Two combatants per `ROUND_ROLL` invocation.** Each combatant costs one
range sample (≤ 4 raw draws), one initiative calculation and one tie draw.
Measured worst per combatant at the worst bound:

```
  range_reject, 4 raw draws   4 x 288 + overhead   ~1,300
  init_one                                            ~190
  xorshift32_c for the tie                             288
  ------------------------------------------------------
  per combatant, worst                              ~1,780
  two per invocation                                ~3,560
```

**The retry budget is four draws per sample per invocation**, and an exhausted
budget **ends the invocation** rather than the sample: the phase stays
`ROUND_ROLL`, the roll cursor does not advance, and the next invocation
retries the same slot. This is what makes the per-invocation cost bounded
while the rejection tail remains unbounded in principle — the tail becomes
*latency in frames*, not cycles in a frame. P(a slot needs more than four
draws) is 6.6e−4 at the worst bound, so the expected added latency is under
one frame per thousand rounds.

### 6.3 What must survive a frame or far-call boundary

| value | lives in | why it survives |
|---|---|---|
| the phase | **a spare `bt_flags` bit pair** | `bt_flags` is permanent BSS |
| the roll cursor | **`cb_turn`** | §11.2 permits the dual use; it becomes the order cursor at `ROUND_SORT` |
| `cb_init`, `cb_tie`, `cb_order` | the overlay | already per-combatant state |
| `rng_state` | the overlay | already allocated |
| `act_actor`, `anm_subject` | the overlay | already allocated |

**Nothing else.** The sort's four working bytes (`sort_n`, `sort_i`,
`sort_j`, `sort_key`) live in `cmb_a..cmb_h` and are **not** required to
survive anything, because `ROUND_SORT` runs to completion inside one
invocation. The range mapper's `rng_n`, `rng_thr`, `rng_v`, `rng_m` are
likewise invocation-local.

**THE SCRATCH CONFLICT IS RESOLVED BY OWNERSHIP, NOT BY CONVENTION.** The
generator clobbers `tmp0`–`tmp3` on its first instruction, so no caller of it
may keep state there. The mapper's four bytes and the sort's four come from
`cmb_a..cmb_h` — eight bytes of existing arithmetic scratch, used by one
phase at a time. §6's instruction not to assume general scratch survives a
frame or a banked call is satisfied by **never requiring it to**.

**No additional allocation is requested.** The phase needs two bits of
`bt_flags`; three of its eight bits are spare after `BT_F_NEWFORM`.

### 6.4 The remaining transitions

* **Roll → tie** is not a transition: both happen for one combatant inside
  one `ROUND_ROLL` step, and the tie draw occurs only after the range sample
  has been accepted.
* **Sort completion** moves to `TURN_SELECT` unconditionally; an empty prefix
  goes to `NO_ELIGIBLE_HOLD`.
* **Actor publication** sets `act_actor` and clears `anm_subject`;
  presentation claims the actor by setting `anm_subject`.
* **Turn completion** requires `anm_subject == act_actor`, consumes the turn
  once, and does **not** advance the cursor.
* **Empty-population hold** terminates the attempt, consumes no RNG, publishes
  no actor, and leaves the diagnostic exit reachable. **It is not victory,
  defeat or any battle outcome.**
* **Formation replacement** invalidates the order — `cb_order` filled with
  sentinels and the phase forced to `ROUND_INIT` — before the enemy slots are
  re-established. An **environment-only** change preserves the model, the
  order and the phase, exactly as M2-F.1 preserves the model today.
* **The diagnostic exit (START)** is honoured in every phase including the
  non-interactive ones, because a scheduler that could trap the Executive in a
  hold would be worse than one that schedules badly.

### 6.5 Input policy during non-interactive phases

Directional and confirm edges arriving during `ROUND_*` or `TURN_SELECT` are
**discarded, not deferred**. Deferring them is what made Candidate A
unacceptable — it dropped a press whenever two different buttons arrived on
consecutive frames — and a queued confirm that fires when the menu appears is
an input the player did not make for the actor they can now see. START is the
single exception.

---

## 6a. Execution cost, re-measured

§7 requires the timings repeated after functional correctness. These are the
figures of record; `round_cycles.txt` holds the superseded ones.

| scenario | roll | build+sort | select+complete | whole round |
|---|--:|--:|--:|--:|
| eight at agi 100 | 8,291 | 2,329 | 1,440 | 12,060 |
| eight at agi 255 | 8,271 | 2,674 | 1,440 | 12,385 |
| **eight at agi 1** | **10,098** | 2,785 | 1,440 | **14,323** |
| eight at agi 84 (worst bound) | 8,954 | 2,392 | 1,440 | 12,786 |
| four live, four empty | 4,063 | 1,101 | 976 | 6,140 |
| one live only | 1,221 | 442 | 622 | 2,285 |
| none eligible | 243 | **418** | 504 | 1,165 |
| four live, four FLED | 4,063 | 1,165 | 976 | 6,204 |

**AGGREGATE WHOLE-ROUND WORK IS NOT MAXIMUM PER-FRAME WORK, AND §7 IS RIGHT
TO SEPARATE THEM.** The 14,323 is the sum across a whole round, and the turn
selections and completions in it are spread over as many frames as the party
takes to choose commands. The figure that matters for a frame deadline is the
**maximum single invocation**:

| invocation | cycles | note |
|---|--:|---|
| `ROUND_INIT` | 243 | measured |
| **`ROUND_ROLL`, two combatants at the worst bound** | **~3,560** | calculated from measured parts |
| **`ROUND_SORT`, eight in reverse order** | **2,573** | measured |
| `TURN_SELECT` through seven unavailable entries | ~500 | measured |
| `TURN_COMPLETE` | ~180 | measured |
| far-call overhead, per invocation | **149** | measured, M2-A |
| **worst single invocation** | **~3,709** | ROUND_ROLL + far call |

**The 19,873-cycle sampled idle is not an allowance and is not used as one.**
It is a sampled figure from a different workload, and §14.1 of the original
proposal says so. What the numbers above establish is that **no invocation
needs more than about 3,700 cycles**, which is a bound derived from measured
parts rather than a sampled maximum — and that remains to be confirmed against
a real frame once the dispatch exists.

**No claim is made that 3,709 is a proven worst case.** It is the worst
*composition of measured parts*; the scheduler state machine and the input
policy are not yet written, and the rejection tail is bounded only in cycles
per invocation, not in invocations.

## 7. Resource assessment

### 7.1 PRG, itemized

**MEASURED — 632 bytes.** RNG 133, range mapper 46, bounded reduction 43,
eligibility 25 + 21, initiative arithmetic 87, order construction 30,
insertion sort 85, comparator 41, actor selection 51, turn completion 40,
round boundary 30. The figure rose from the earlier 559 because four of those
routines were **corrected rather than optimised** — the sort gained a prefix
count and an early return, the comparator a strict ordering, actor selection
lost its out-of-range read, and turn completion gained the stale-event guard.

**ESTIMATED — 500 bytes.** Roll driver 90, scheduler state machine 180, actor
publication 70, empty-population hold 60, order invalidation 40, bank-4
consumption 60.

**Total 1,132 bytes**, against **7,662 free in bank 5 in one run**. PRG is not
the constraint. The earlier ~900-byte figure is in the same region, which is
reassuring and is **not** confirmation: it was for a different design on a
different baseline.

### 7.2 The fixed bank — a quantified request for 15 bytes

Bank 63 world-code occupancy is **4,290 of the ratified 4,295** — five bytes.

**Bank 4 cannot call bank 5 itself**: that is a nested far call and §12.4
forbids it. A fixed-bank crossing is therefore unavoidable, and the question
is only its shape. Four alternatives were written out and measured
(`evidence/m2f2-planning/dispatch_candidates.s`, `dispatch_cost.txt`):

| arrangement | fixed-bank increase |
|---|--:|
| a second trampoline (18) + conditional block (10) | **+28** |
| **a parameterised entry (24, replacing the existing 18) + conditional block with a mode (12)** | **+20** |

**The recommendation is the parameterised entry.** It replaces
`battle_init_combat`'s 18 bytes with a 24-byte routine that selects the bank-5
target from a two-entry address table, so a third entry point later costs
**two table bytes** instead of another 18-byte trampoline. The 24 bytes buy
extensibility the 18 do not.

| | 1+3 | **2+3** |
|---|---|---|
| fixed-bank increase | +28 | **+20** |
| switchable-bank increase | 0 | 0 |
| phase/mode storage | a spare `bt_flags` bit | a spare `bt_flags` bit |
| interactive frame | one flag test, 7 cycles | one flag test, 7 cycles |
| non-interactive frame | one extra far call, 149 cycles | one extra far call, 149 cycles |
| mapper restoration | `far_call` restores window A | `far_call` restores window A |
| input handling | unchanged | unchanged |
| far-call depth | 1, sequential | 1, sequential |
| transition compatibility | unchanged | unchanged |
| extensibility | 18 bytes per entry | 2 table bytes per entry |

> **ADDITIONAL FIXED-BANK AUTHORIZATION REQUESTED: 15 BYTES.**
> Five remain beneath the ceiling; the recommended arrangement needs twenty.
> The request is quantified against a concrete instruction sequence, as §8
> requires, and is not a reservation.

**THE EARLIER ESTIMATE OF "ABOUT EIGHT BYTES" WAS WRONG, AND SO WAS ITS FIRST
MEASUREMENT.** The planning file declared `far_bank`, `far_addr` and
`bt_flags` in **zero page**, where every `sta` is two bytes instead of three —
which measured a trampoline identical to M2-F.1's at 13 bytes against the 18
it actually occupies, understating the deciding figure by 28%.

**AND ROUTING PROGRESSION THROUGH `battle_compose` IS WITHDRAWN.** The earlier
proposal suggested it because the call site already existed; §8 excludes it,
and correctly — that routine runs in forced blank to recompose a scene, and an
ordinary interactive scheduler tick has no business there.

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

The §16 matrix and the §17 twenty controls are adopted, extended to **twenty-
nine objectives**. The six the reconciliation direction names are added, plus
three the calculations imply.

**The six from §9 of the direction:**

| # | objective | why no existing control reaches it |
|--:|---|---|
| 21 | **incorrect power-of-two range handling** | the exact defect that shipped in the first prototype: threshold 256 stored as 0, every draw rejected for bounds 8, 16 and 32 |
| 22 | **ignored rejection-budget exhaustion** | a harness that does not check the carry cannot tell an exhausted budget from a sample, which is how 21 survived |
| 23 | **stale sort cursor** | the outer cursor in clobbered scratch; terminates successfully and sorts wrongly |
| 24 | **incorrect sort order despite successful termination** | the order must be compared against an independent expectation, not merely produced |
| 25 | **out-of-range actor access** | reading `cb_order[8]`, which is a byte of the next field |
| 26 | **stale completion event** | a completion migrating to a subsequently published actor |

**Three more the calculations imply:**

| # | objective | why |
|--:|---|---|
| 27 | `uniform_integer` read as **exclusive** | the reading changes every distribution figure and nothing else would catch a silent switch |
| 28 | a **biased modulo shortcut** (`& (n−1)` for non-power-of-two n) | §6.4 forbids it; a bias up to 16.8% must fail a distribution test |
| 29 | the **empty-order early return removed** | it is a 26-vs-2,553-cycle difference that only a cycle measurement sees |

**Reuse where it is genuine**: `break_combat_rng_seed_zero` covers objective 1
as written, and `break_combat_redraw_cleared_early` with
`break_combat_newform_never_raised` cover the formation-replacement half of
objectives 16 and 17.

**Every new control must be size-neutral if it patches `init_party`** — the
closing `bpl` is at exactly −128 — and must not anchor on text shared between
`init_party` and `init_enemies`, which differ only in a trailing comment. Both
are M2-F.1 lessons and both cost a sweep to learn.

**An isolated prototype returning successfully is not evidence of
correctness**, which this planning round demonstrated at its own expense: four
of the prototypes terminated cleanly and were wrong.

## 10. Decision register — recommendations and conditions

Each decision carries a recommendation, the conditions attached to it, and the
evidence it rests on. **No decision is presumed approved.**

### D1 — initiative formula

**Recommend candidate A** (inclusive range, floor offset), **with the
+0.5 odd-spread bias accepted and recorded**, rather than candidate B.

*Condition:* D1 must also settle whether `uniform_integer(0, spread)` is
**inclusive**. Every figure in this document assumes inclusive; an exclusive
reading changes all of them.

*Why not B, which the Milestone Manager recommends:* B removes the bias by
construction and costs two things it has not been credited with — its range is
one value narrower wherever A's spread was odd, so the tie rate **rises**
(1.8093% → 2.1679% at agility 10); and an even spread makes every bound odd,
so **B loses the three power-of-two bounds entirely** and every initiative
draw becomes a rejection candidate where A gets three free at 320 cycles.

*If Headquarters prefers an exactly centred mean*, B is implementable at those
costs and nothing else changes. **Ceiling-offset rounding is not an
alternative**: it reverses the bias to −0.5 rather than removing it.

### D2 — tie resolution

**Recommend as stated**: initiative desc, tie byte desc, slot index asc.

*Condition:* the residual bias is **0.2230% to 4.7120%**, not 0.08%, and the
approval should be of those figures. What a player can observe is smaller —
the slot decides the *lead* in 0.03% of rounds at agility 100 and 0.80% at
255.

### D3 — RNG architecture

**Recommend xorshift32 (8,9,23)**, low byte, rejection mapping with a
four-draw per-invocation budget, and `rng_calls` counting completed logical
samples modulo 256.

*Conditions:* the power-of-two bounds **must** take the unconditional
acceptance path; the reduction **must not** be repeated subtraction; and the
seed-mixing procedure of §4.4a with its deterministic non-zero fallback and
build-time qualification override is part of what is approved.

*Evidence:* period verified by GF(2) matrix order; the executed 6502 verified
against an independent reference over six seeds and 12,000 steps with zero
mismatches; output uniform at every bound.

### D4 — eligibility and round lifecycle

**Recommend as §5**, with the cursor contract **selection advances,
completion never does** and completion gated on `anm_subject == act_actor`.

*Condition:* no new allocation. `anm_subject` is an existing declared field
and the dual use of `cb_turn` requires the explicit, separately qualified
transition §11.2 demands.

### D5 — temporary enemy turns

**Recommend as proposed**: publish, no effect, complete through the same
contract. *Condition:* the publication state must distinguish "no party
actor" from "party actor 0" — a scheduled enemy is slot 4–7 and is not a
valid party index.

### D6 — empty-population safety

**Recommend the hold as specified.** *Condition:* it is explicitly **not**
victory, defeat, escape or any battle outcome, and the diagnostic exit must
remain reachable from it.

### D7 — execution architecture

**Recommend the ten phases of §6**, three non-interactive slices, two
combatants per roll invocation, a four-draw retry budget that ends the
invocation rather than the sample, and the sort not split.

*Condition:* the worst single invocation is **~3,709 cycles**, composed from
measured parts. **It is not a proven worst case** and must be confirmed
against a real frame once the dispatch exists.

### D8 — presentation integration

**Recommend** that the scheduled actor be the only authority. *Open question
for Headquarters:* whether the inherited left/right actor-cycle inputs become
**inert** or are **reassigned**. The proposal does not choose; §15.1 reserves
it.

### D9 — diagnostic formation replacement

**Recommend**: invalidate the order and force `ROUND_INIT` before
re-establishing the enemy slots; preserve model, order and phase on an
environment-only change.

### D10 — resource authorization

> **REQUESTED: 15 ADDITIONAL FIXED-BANK BYTES.** Recommended arrangement +20,
> five available. Quantified against the instruction sequences in
> `dispatch_candidates.s`.

Everything else at zero: no permanent RAM, no zero page, no overlay
expansion, no new overlay field, no CHR.

---

## 11. Unresolved feasibility questions

Recorded explicitly, as §9 requires.

1. **The scheduler state machine is not written**, so its own byte and cycle
   cost is an estimate (180 bytes) rather than a measurement.
2. **The worst single invocation is composed, not measured end to end.** No
   frame has executed it.
3. **The input policy's cost is unmeasured.** Discarding edges is cheap, but
   the frame it runs in is not yet defined.
4. **Candidate A versus B is a genuine trade and is not resolved here** —
   centred mean against three free bounds and a lower tie rate.
5. **Seed variability is modest** — roughly twelve or thirteen practical bits
   at a battle boundary — so two battles entered identically share a sequence.
6. **`init_party`'s closing branch is at exactly −128.** Any F.2 change to
   seeding that adds a byte to that routine breaks the build.

**No production implementation is authorized. Stopping at the M2-F.2
architecture approval gate.**
