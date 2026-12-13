# M2-F.2 — planning reconciliation

> **ARCHITECTURE PLANNING ONLY.** Assignment 022-C/M2-F.2-P1, against reviewed
> revision `496283e`. No production source, artifact or allocation is changed;
> the accepted ROM remains
> `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe`.

Each corrected finding, what it was, what it is, and which decision it moves.

---

## Summary

| # | finding | class | decision affected |
|---|---|---|---|
| 1 | threshold 256 is unrepresentable; the three power-of-two bounds **rejected every draw** | **defect** | D3 |
| 2 | the harness **ignored the returned carry**, which is how finding 1 survived | **defect** | D3 |
| 3 | repeated-subtraction modulo costs O(256/n) — the whole low-agility penalty | correction | D3, D7 |
| 4 | the sort's outer cursor was **never initialised** and lived in clobbered scratch | **defect** | D7 |
| 5 | `before($FF,$FF)` returned true — **not a strict order** | **defect** | D2 |
| 6 | the slot-index tie-break was written incorrectly | **defect** | D2 |
| 7 | the sort sorted sentinels; the empty order cost 4× a full one | **defect** | D7 |
| 8 | `next_actor` read `cb_order` **one past** the accepted entry | **defect** | D4 |
| 9 | no contract prevented a stale completion **migrating** to a later actor | gap | D4 |
| 10 | the tie figure was a **union bound**, not the event's probability | correction | D2 |
| 11 | raw-draw accounting applied rejection to all sixteen samples | correction | D3 |
| 12 | candidate B **raises** the tie rate and loses every free bound | **new finding** | D1 |
| 13 | the dispatch measurement put `far_bank` in **zero page**, understating by 28% | **defect** | D10 |
| 14 | "the cost no longer rises as n falls" is contradicted by its own table | correction | — |

**Nine of the fourteen are defects in my own planning evidence, not
refinements of it.** Three of those nine were found only because the directive
required a check I had not performed: the carry, the order comparison, and
the independent reference.

---

## 1–2. The range sampler rejected every draw for three bounds

For `n` dividing 256 — bounds **8, 16 and 32**, which are spreads 7, 15 and 31
— the acceptance threshold `floor(256/n)·n` is exactly **256**, which stored
in eight bits is **0**. `cmp thr / bcc accept` can never accept, so the retry
budget exhausted on every call and no initiative sample could ever be
produced for those agilities.

**And the planning table reported `P(accept) = 1.00000` for exactly those
three bounds.** It was computed in Python from the mathematical model while
the assembly did the opposite, and nothing compared them. The harness
**ignored the returned carry flag**, so an exhausted budget was
indistinguishable from an accepted sample — which is precisely why the defect
survived its own verification.

**Corrected.** A separate unconditional-acceptance path with mask reduction,
and a harness that checks C. Verified over bounds 5–49 plus the future 86 and
100: every bound produces its complete value range with no gaps and no
out-of-range value, the power-of-two bounds take **0 rejections in 5,000
calls**, and at the worst bound (n = 43) exhaustion measures **0.0595%**
against a predicted 0.0658%.

**Impact on D3:** the generator and mapping recommendation stands; the
*implementation* note that power-of-two bounds need a distinct path is now
part of what is being approved.

## 3. The modulo, not the RNG, was the low-agility penalty

Repeated subtraction costs O(256/n), so the **smallest** bound — the lowest
agility — was the slowest. Replaced with a bounded subtract-shift ladder, at
most eight compare-subtract steps whatever `n` is.

Measured: the agility-1 roll phase fell from **12,555 to 10,098** cycles.

**The residual spread is 25%, not zero** — n = 5 costs 675 cycles against
n = 43's 541, because the ladder's up-phase needs more shifts for a small n.
An earlier draft of the evidence said the cost "no longer rises as n falls",
which the table directly above that sentence contradicts (finding 14). Both
the script and the recorded output now carry the correction.

## 4–7. The sort was broken in four ways and its timings described nothing

* the outer cursor lived in `tmp3`, **never initialised**, and both `init_one`
  and the generator clobber it;
* `before($FF, $FF)` returned **true**, making the relation reflexive on
  sentinels — not a strict order, and an insertion sort over such a comparator
  can shift an element past itself;
* the slot-index tie-break loaded and compared registers in an order that
  produced no defined answer;
* it sorted all eight entries including sentinels and had no early return,
  which is why the **empty** order cost 2,553 cycles against a full order's
  604.

The original timings were recorded **without comparing the resulting order
against anything**, so they measured a routine that terminated rather than one
that sorted. §2 now requires that comparison first, and it is done: ten named
cases plus all 24 permutations of four distinct initiatives, every one
matching an independently computed expectation, and the comparator checked for
irreflexivity and sentinel handling directly.

Worst case measured: **28 comparisons and 35 movements** for eight in reverse
order, matching §8.2's stated bound. The empty order now costs **26 cycles**.

**Retained and superseded:** `round_cycles.txt` holds the original anomalous
figures; `round_cycles_v2.txt` holds the figures of record. The anomaly —
"the empty case is four times the full case" — was a real property of the
broken prototype and is resolved by the early return, not explained away.

## 8–9. Actor progression

The out-of-range read is removed. The **cursor contract** is now explicit:
**selection advances `cb_turn`, completion never does**, so a cancelled
command cannot disturb it and no entry is advanced past twice.

A **stale completion cannot migrate** to a subsequently published actor,
because completion is valid only while `anm_subject == act_actor`: selection
clears `anm_subject`, presentation sets it when it claims the actor, and
completion clears both. Verified — a completion raised for slot 0 after slot 1
was published is rejected and slot 1's ACTED bit stays clear.

**`anm_subject` is an existing declared field whose lifetime permits this, so
no new allocation is proposed.**

## 10–11. The mathematics

The tie figure summed per-score-group collision probabilities, which is a
**union bound**. The exact probability is now computed by an
exponential-generating-function product. The bound overstated by at most
**0.019 percentage points**, so the conclusion is unchanged and the figures are
now the event's probability: **0.2230% at best, 4.7120% at worst**, across
eight combatants at identical agility.

Raw-draw accounting corrected to **eight** range samples plus **eight**
unrestricted tie bytes: expected raw draws at the worst bound
**8/0.83984 + 8 = 17.5256**, which matches the directive's figure. The earlier
19.051 applied the rejection factor to all sixteen.

The independent-draw model and the generator simulation are now reported
separately: §3.3 of the proposal gives the model's exact figures and the
end-to-end simulation through the real generator and mapper separately.

## 12. Candidate B is not strictly better

B — even spread, symmetric inclusive range — removes the +0.5 odd-spread bias
**by construction**, which is what the recommendation intends. Two costs it
has not been credited with:

* its range is one value **narrower** wherever A's spread was odd, so initiative
  collisions are **more** likely: the tie figure rises from 1.8093% to 2.1679%
  at agility 10, and from 0.2277% to 0.2325% at agility 94;
* an even spread makes `n = spread + 1` **odd**, so **no bound is ever a power
  of two**. A gets bounds 8, 16 and 32 free — no rejection, mask reduction, the
  cheapest path at 320 cycles. **B makes every initiative draw a rejection
  candidate.**

Both share the worst bound (n = 43, P(accept) 0.83984), so the slice budget is
unaffected.

**Ceiling-offset rounding does not eliminate the asymmetry — it reverses its
sign to −0.5.** The asymmetry is inherent in an inclusive range of even
length, and only forcing the spread even removes it.

**Impact on D1:** the choice is a genuine trade — an exactly centred mean
against three free bounds and a slightly lower tie rate. A recommendation is
offered in the proposal; the decision is not presumed.

## 13. The dispatch measurement understated itself by 28%

`far_bank`, `far_addr` and `bt_flags` live in BSS, so every `sta` against them
is three bytes. Declared in zero page in the first planning file, alternative
1 measured **13 bytes against the 18** that M2-F.1's identical trampoline
actually occupies — an error in the single figure the fixed-bank decision
turns on.

Re-measured with absolute addressing, and the arithmetic corrected twice more
on the way (`d2_enter` is 24 bytes, not 18, because it carries a four-byte
address table):

| arrangement | fixed-bank increase |
|---|--:|
| a second trampoline + conditional block | **+28** |
| **a parameterised entry + conditional block** | **+20** |

**Impact on D10:** five bytes remain beneath the ceiling and the best
arrangement needs twenty, so the request is for **+15 bytes**, quantified
against a concrete design rather than asserted.

---

## What this changes about the proposal's conclusions

**Nothing about the architecture.** xorshift32 (8,9,23) remains the
recommendation, now also verified against an independent reference over six
seeds and 12,000 steps with **zero mismatches** — the GF(2) period proof
concerns a transition and says nothing about whether the assembly implements
it, which the directive was right to separate.

What changed is that the figures are now measurements of **correct** routines.
The worst measured round is **14,323 cycles** against the earlier 14,487, and
the earlier figure described code that did not sort, could not sample three of
its bounds, and read past the end of its own array.
