# M2-F specification addendum — authoritative

**Assignment 022-B.1.** This document **supersedes** the conflicting provisions
of `M2F_ARCHITECTURAL_ASSESSMENT.md` and `M2F_ASSESSMENT_RECONCILIATION.md`
named in §7's supersession register.

> **WHERE THIS DOCUMENT AND AN EARLIER ASSESSMENT DISAGREE, THIS DOCUMENT IS
> THE SPECIFICATION.** The assessments remain the record of how the design was
> reached and of what was measured; they are not corrected in place, because
> rewriting them would destroy the reasoning trail. §7 says exactly which
> sections they no longer govern.

**Nothing here is implemented.** 022-B authorises the execution architecture
only: no combatant initialization, initiative, damage, costs, statuses, enemy
AI, Resonance or outcomes. **All numerical constants remain provisional.**

| mark | meaning |
|---|---|
| **[MEASURED]** | observed from a built artifact or the reference emulator |
| **[PROPOSED]** | requires Headquarters approval |
| **[BINDING]** | fixed by 022-B's interim direction; not open for redesign |

---

## 1. The action execution contract

### 1.1 One entry, one completion — the unit of execution

An action resolves as an ordered walk over **`act_tseq`**, the resolved target
sequence: one entry per hit, in execution order, each holding a combatant
index, `$FF` for a consumed or dropped entry.

> **AN ENTRY IS THE UNIT OF EXECUTION COMPLETION, NOT A TARGET AND NOT A HIT
> COUNT.** Three hits on one combatant are three entries holding the same
> index. A random-target ability that draws the same target twice produces two
> entries, and **both are dealt** — the authored hit count is preserved.

`act_hit_idx` is the cursor into `act_tseq`; the action is complete when
`act_hit_idx >= act_hits`.

### 1.2 Repeated hits against the same combatant

Permitted and preserved. What is bounded is not the number of hits but the
number of **Resonance evaluations**, and those are bounded per *combatant*
rather than per entry (§1.4).

### 1.3 Per-hit transient state versus action-wide accumulated state

The distinction is load-bearing, because a replayed presentation must be able
to re-read transient state and must never re-apply accumulated state.

| | lifetime | examples | may a replay re-derive it? |
|---|---|---|---|
| **per-entry transient** | one entry of `act_tseq` | the magnitude, the hit outcome, the element multiplier, `act_dmg_lo/hi` | **yes** — recomputing is idempotent |
| **action-wide accumulated** | the whole action | `act_cost_paid`, `act_committed`, `act_res_done`, and `act_flags` bits 5–6 | **NO** — each is a one-way latch |
| **per-entry guard** | one entry | `act_entry_done`, `act_sec_done`, `act_flags` bits 0–4 | **cleared when `act_hit_idx` advances** |

**FIVE BITS OF `act_flags` ARE PER-ENTRY IN MEANING AND ACTION-WIDE IN
STORAGE**, which is a hazard: **all five are cleared at the top of each
entry**, not at the top of the action.

| `act_flags` bit | per-entry? | why |
|--:|---|---|
| 0 `missed` | **yes — cleared per entry** | a missed first entry must not suppress the second's Resonance evaluation |
| 1 `critical` | **yes — cleared per entry** | a critical on entry 0 must not multiply entry 1's magnitude |
| 2 `fully_negated` | **yes — cleared per entry** | a target immune on entry 0 is not the target of entry 1 |
| 3 `reaction` | **yes — cleared per entry** | a reaction on entry 0 must not scale entry 1, and must not re-apply entry 0's secondary effects |
| 4 `applied` | **yes — cleared per entry** | reporting only |
| 5 `all_target` | no — action-wide | set once at COMMIT |
| 6 `healing` | no — action-wide | a property of the ability |

**022-A.1's text named only bits 0 and 2.** Bits 1, 3 and 4 are equally
per-entry, and bit 3 is the dangerous one: a stale `reaction` bit would both
scale a later entry's magnitude and re-run the reaction's secondary effects.

### 1.4 Exactly-once cost deduction

`act_cost_paid` is set **in the same code path as the deduction**, at stage 1,
and stage 1 tests it first. **Cost is deducted once per action regardless of
entry count** — a four-target group spell pays once.

`act_committed` is a separate latch, tested by the input handler: while it is
set no controller input can begin another action. **Two latches because the
two failures are different**: a replayed presentation must not re-resolve, and
a re-entered resolution must not re-deduct.

### 1.5 Exactly-once primary and secondary effect mutation

> **THE PRIMARY GUARD IS PER SEQUENCE ENTRY, NOT PER COMBATANT, AND THE
> EARLIER TEXT WAS WRONG.** 022-A.1 said HP application was guarded by "the
> `act_done` bit for that combatant". **That would suppress hits 2 and 3 of a
> three-hit attack on one target** — the whole point of `act_tseq` is that
> repeated entries against one combatant each deal their damage.

| mutation | guarded by | granularity |
|---|---|---|
| **HP applied by a primary hit** | **`act_entry_done`**, a single flag for the CURRENT entry, cleared when `act_hit_idx` advances | **per entry** |
| status applied | the same `act_entry_done` — it is set **before** the roll | per entry |
| **Resonance evaluation** (reaction *and* application) | **`act_res_done`**, a bitmask, one bit per combatant | **per combatant, once per action** (§1.5a) |
| **secondary reaction effects** | **`act_sec_done`**, a bitmask, one bit per recipient, **cleared at the top of each entry** | per recipient **per entry** |

**Why three different guards rather than one.** They answer three different
questions, and the earlier single `act_done` conflated them:

* `act_entry_done` makes a **replayed presentation** idempotent for the entry
  currently being resolved. It is a flag, not a mask, because only one entry is
  ever in flight.
* `act_res_done` is **per combatant for the whole action**, because Resonance is
  evaluated once per target per action (§1.5a).
* `act_sec_done` is **per recipient per ENTRY**, cleared between entries —
  so a bystander splashed by entry 0 can be splashed again by entry 1 and can
  still receive a primary hit of its own.

> **SECONDARY-EFFECT COMPLETION MUST NOT SUPPRESS A LATER LEGITIMATE PRIMARY
> HIT.** This is why `act_sec_done` is a separate mask from the primary guard.
> Under the earlier single-`act_done` design, a bystander splashed on entry 0
> would have had its bit set and a primary hit against it on entry 2 would have
> been silently skipped. **[PROPOSED]**

### 1.5a The per-target Resonance evaluation guard

> **ONE GUARD, CONSUMED ON THE FIRST SUCCESSFUL QUALIFYING HIT — INCLUDING
> WHEN NEITHER A REACTION NOR AN APPLICATION OCCURS.** **[PROPOSED]**

`act_res_done` replaces 022-A.1's separate `act_react_done` and
`act_apply_done`. It is set **when the first entry against that combatant
reaches the evaluation point** — hit landed, not fully negated — **whatever the
outcome**:

| outcome of the first qualifying hit | `act_res_done` set? |
|---|---|
| a reaction fired | **yes** |
| a mark was applied | **yes** |
| the application roll **failed** | **yes** |
| the target bore **no mark** and the ability carries none | **yes** |
| the ability's mark was **already present** and refreshed | **yes** |
| the entry **missed** | no — the evaluation was never reached |
| the entry was **fully negated** | no — likewise |

> **THE GUARD PREVENTS A LATER EVALUATION. IT DOES NOT SUPPRESS THE STEPS OF
> THE EVALUATION THAT SET IT.** **[BINDING clarification, 022-B.1R supplement
> §2.]** `act_res_done` is set **on entry to** the evaluation, and the
> reaction and application steps **of that same evaluation then run
> normally** — the bit is read only by a *subsequent* entry deciding whether to
> evaluate at all.
>
> Written out, so there is no ambiguity about which test sees what:
>
> ```
> ; stage 12, for combatant T
> if bit(T) in act_res_done:  goto show      ; a LATER entry: no evaluation
> act_res_done |= bit(T)                     ; claim the evaluation
> ; --- everything below belongs to THIS evaluation and is NOT gated on
> ; --- act_res_done, which has just been set
> if reaction_qualifies(T):
>      consume the mark; scale the magnitude      ; rule 1
> else:
>      roll the application                       ; may set or refresh a mark
> ```
>
> **A reading in which the newly-set bit suppressed the application step would
> make an unmarked target unmarkable** — the first qualifying hit would claim
> the evaluation and then refuse to use it. That is the opposite of the intent.

**Rule 2 is a consequence of the `if`/`else`, not of the guard.** Reaction and
application are the two branches of **one** evaluation, so an action that
consumes a mark takes the first branch and never reaches the application
step — and there is no second evaluation to reach it from. Rule 2 stops being a
separate check that could be forgotten.

**It also closes a hole in the earlier design**: with two masks set only by
their own steps, an entry that qualified but did nothing left both clear, so a
later entry could evaluate again. One guard, one evaluation.

### 1.6 Revival targets a present KO'd combatant — the one eligibility exception

Stage 4 rejects a target that is not alive. **A revival ability must be
exempt**, or it can never be used.

```
eligible(T, ability) =
    present(T)
    and ( alive(T) or ability.targets_ko )
```

`targets_ko` is a flag on the ability record. **`present` is never waived**: a
slot that holds no combatant is not a target under any ability. **[PROPOSED]**

A revived combatant is ineligible to act for the remainder of the round
(`cb_flags` bit 7), unchanged.

### 1.7 Secondary-effect KO goes through the common KO lifecycle

> **ONE KO PATH, AND SECONDARY EFFECTS USE IT.** A bystander killed by a
> reaction's splash must have its battle-only statuses cleared, its mark
> cleared, its alive bit cleared and its `cb_flags` updated by **the same
> routine** that handles a primary KO — not by the secondary-effect code
> writing HP and moving on.

Otherwise a splash-killed combatant keeps a mark, which §1.8 of the
reconciliation proved impossible for a primary kill. **[PROPOSED]**

### 1.8 Resonance masks must not suppress a legitimate later hit

**[BINDING]** `act_res_done` is set **when the evaluation point is reached**
— that is, on an entry that **hit** and was **not fully negated** — and it is
set **whatever the evaluation's outcome** (§1.5a).

So an entry that **missed** or was **fully negated** leaves the bit clear and
the next entry against that combatant may evaluate. The eligibility rule is
**the first successful qualifying hit per combatant per action** — never the
first attempted one, and never "the first one that happened to do something".

### 1.9 Repeatable playback versus non-repeatable mutation

> **THE PRESENTATION MAY RE-RUN ANY STAGE. THE MUTATIONS MAY NOT RE-APPLY.**

| the presentation may | the presentation may never |
|---|---|
| re-read `act_*`, `cb_*`, `bt_*` | write any `cb_*` field |
| re-draw from state | write HP, MP or a status |
| advance `anm_*`, `dmg_show`, `mark_draw`, `q_*` | clear `act_cost_paid`, `act_committed`, `act_entry_done`, `act_res_done`, `act_sec_done`, or advance `act_hit_idx` |
| be entered twice for one entry | cause a second roll of any kind |

**The latches are cleared only at TURN COMPLETE**, which is in the turn
machine and not in the presentation. A negative control must break exactly
this. **[PROPOSED]**

---

## 2. Numerical and lifecycle contract

### 2.1 RNG consumption is a protocol, not a count

**[BINDING, carried from the reconciliation]** A fixed draw count is
unachievable: a miss skips the critical roll, immunity skips the application
roll, a multi-hit draws per entry. What is fixed is the **order**:

1. **round initialization** — **exactly TWO draws per present combatant**,
   ascending index: the spread roll then the tie value (§3.5). The only
   fixed-count step. **022-A.1 said one draw; the randomized tie of §3.2 makes
   it two, and both statements are reconciled to two here.**
2. **per entry, in stage order** — accuracy (5) → critical (7, only if the hit
   landed) → **status (12a, only if the target is alive and not immune)** →
   **mark application (12b, only if THIS entry CLAIMED the evaluation and no
   reaction fired)**. **022-A.1 listed mark before status, which contradicts
   §2.2; status is first.**

   > **THE MARK-APPLICATION DRAW CONDITION IS "THIS ENTRY CLAIMED THE
   > EVALUATION", NOT "`act_res_done` IS CLEAR"** — 022-B.1R supplement §2.
   > By the time the application step runs, the claiming entry has **already
   > set** the bit (§1.5a), so a condition phrased as "`act_res_done` is clear"
   > would be false for the very entry entitled to roll, and **no mark would
   > ever be applied**. The draw happens when: the entry claimed the
   > evaluation, **and** no reaction fired (rule 2), **and** the ability
   > carries a mark, **and** the target is still alive.
3. **AI selection** — exactly one draw per enemy turn; **two** for a confused
   actor (ability class, then target).
4. **rejection redraws are part of the draw**, not separate events.

`rng_calls` is the oracle: a test asserts the **total** for a fully specified
scenario.

### 2.2 Status application precedes mark application — and the order is now fixed

> **[PROPOSED, and the assessment left it ambiguous.]** Within stage 12 the
> order is **status first (12a), then mark (12b)**, and §2.1's RNG draw
> protocol is stated in that same order. **022-A.1's §2.1 listed mark before
> status and is superseded.**

The reason is the alive guard: if the mark roll ran first and succeeded, a
status that then **KO'd** the target would have to clear a mark applied
microseconds earlier, and the "a mark cannot outlive its bearer" property would
hold only by a cleanup rather than by construction. Applying the status first
means the KO check that follows it precedes the mark roll's `alive(T)` guard,
and the property holds **by ordering**.

### 2.3 Signed intermediates

**[BINDING]** Three expressions are signed and must use a signed intermediate
with the clamp applied **after all terms**, never term by term:

| expression | range | clamp |
|---|---|---|
| `90 + (agi_a − agi_t)/4 − BLIND_PENALTY` | −13 … +153 | `clamp(5, 99)` |
| `chance − res/4` | −63 … +95 | `clamp(0, 95)` |
| `50 + (agi_a − agi_e)/2 + lck/8` | −77 … +206 | `clamp(5, 90)` |

### 2.4 Saturation and rounding order

**[BINDING]**

* **Clamp to `[0, 9999]` after EACH multiplicative stage** — an **upper**
  bound only. That is what bounds every 16-bit intermediate: the worst input to
  any multiplier is then 9,999.
* **The MINIMUM of 1 is applied exactly ONCE, last** (§2.5), and never as part
  of an intermediate clamp. **022-A.1 said `[1, 9999]` after each stage, which
  contradicts §2.5's "applied last"** — clamping the lower bound repeatedly
  would also turn a legitimately-zero intermediate into 1 before the negation
  branch could be consulted.
* All division **truncates toward zero**.
* The group halving is a single `lsr`, applied **after** the defender's
  reduction and **before** row and element.
* HP and MP add and subtract **saturating**, never wrapping.

### 2.5 Minimum damage

**[BINDING]** Minimum **1** on any entry that hit and was not fully negated.
**Immunity is the only route to zero.** The minimum is applied **exactly once,
last**, after every multiplier including the group halving — and the
intermediate clamps of §2.4 bound only the **upper** end, so the two statements
are consistent:

```
magnitude = base
for each multiplicative stage:
    magnitude = (magnitude * num) / den
    magnitude = min(9999, magnitude)        ; UPPER bound only
if fully_negated: magnitude = 0             ; the only route to zero
else:             magnitude = max(1, magnitude)   ; ONCE, last
```

### 2.6 Status duration semantics

**[BINDING]** Durations are **4-bit nibbles**, maximum 15, and the asset
compiler refuses a larger authored value. Decremented **once per round at round
initialization, for every combatant** — never per turn, because a per-turn tick
makes a status's real length depend on turn order, which is invisible to the
player.

### 2.7 Round-boundary processing, in order

**[PROPOSED]** Round initialization performs, in this order:

1. clear `cb_flags` bit 7 (revived-this-round) for every combatant;
2. **expire marks** whose parity is stale (§3.5);
3. **decrement status durations** and clear those reaching zero;
4. **apply Poison**, which cannot reduce HP below 1;
5. **roll initiative** for every present, alive combatant — one draw each,
   ascending index;
6. **sort** `cb_order`;
7. `cb_turn = 0`.

**Marks expire before statuses tick** so that a mark and a status applied in
the same round expire in the same round. **Poison applies after statuses tick**
so a Poison that expires this round does not also damage.

### 2.8 Superseded lifecycle decisions

| decision | earlier text | **now** |
|---|---|---|
| Defend expiry | the assessment's §8.5 said a skipped turn does not clear it; §7.8 said it clears at the next turn | **cleared when the actor's turn is REACHED in `cb_order`, acted on or not** |
| outcome evaluation | assessment §6.6 checked per target at stage 9 | **once, after the entire action**, DEFEAT then VICTORY |
| Resonance eligibility | `H == 1` | **first successful qualifying hit per combatant** |
| target representation | `act_tmask` | **`act_tseq`** |
| reaction vs negation | reaction checked before immunity | **negation first** |

---

## 3. Initiative — the fixed additive variance is withdrawn

### 3.1 What is withdrawn and why

> **THE FIXED ADDITIVE 0–23 VARIANCE IS WITHDRAWN AS THE FINAL
> RECOMMENDATION.** **[BINDING]**

It had two defects. **A constant window is unfair at both ends**: at AGI 8 a
0–23 spread is ±150% of the statistic and initiative is almost pure noise,
while at AGI 90 it is ±13% and the order is nearly deterministic — so AGI
matters *less* the more of it you have. And **ties broke by combatant index**,
which is deterministic and quietly favours the party.

### 3.2 The replacement — agility-scaled randomness with a randomized tie

**[PROPOSED]**

```
; eff is the speed-modified effective agility, 1..255
eff   = clamp(1, 255, (cb_eagi[i] * speed_num) / speed_den)   ; 16-bit interm.
spread = AGI_SPREAD_NUM * eff / AGI_SPREAD_DEN                 ; 16-bit interm.
spread = clamp(AGI_SPREAD_MIN, AGI_SPREAD_MAX, spread)
roll   = rng_range(spread + 1)                                  ; 0 .. spread
cb_init[i] = clamp(1, 255, eff + roll - spread / 2)             ; BOTH ends
cb_tie[i]  = rng_next()                                         ; a FULL byte
```

| constant | provisional | effect |
|---|--:|---|
| `AGI_SPREAD_NUM / DEN` | **1 / 2** | the window is **half the combatant's own agility**, so it scales |
| `AGI_SPREAD_MIN` | **4** | a very slow combatant still has *some* variance |
| `AGI_SPREAD_MAX` | **48** | a very fast one does not become pure noise |

**The window is centred**, `± spread/2`, so the expected initiative **is** the
effective agility — the statistic is the signal and the roll is the noise
around it, which the additive-only form did not give.

**THE CLAMP IS EXPLICIT AT BOTH ENDS.** 022-A.1's formula showed only
`min(255, …)` while the prose mentioned a floor of 1; the subtraction reaches
−1 at `eff = 1, spread = 4, roll = 0`, so the lower clamp is not decorative.

**Ties break on `cb_tie`, a FULL-BYTE random draw per combatant per round**,
and only then by index. **[PROPOSED]** It costs **8 bytes of the overlay's
spare region**, one per combatant, and **no permanent RAM**.

**Residual index bias, quantified** [CALCULATED]. The index decides only when
two combatants tie on initiative **and** tie on `cb_tie`:

| AGI pair | P(initiative equal) | index-decided with a **3-bit** tie | with a **full-byte** tie |
|---|--:|--:|--:|
| 8 vs 8 | 20.00% | **2.500%** | **0.078%** |
| 20 vs 20 | 9.09% | 1.136% | 0.036% |
| 28 vs 28 | 6.67% | 0.833% | 0.026% |
| 28 vs 30 | 5.42% | 0.677% | 0.021% |
| 40 vs 40 | 4.76% | 0.595% | 0.019% |
| 40 vs 44 | 3.73% | 0.466% | 0.015% |

> **RECOMMENDED RESOLUTION: a full-byte draw, `rng_next()`, not
> `rng_range(8)`.** It reduces the index-decided fraction from **up to 2.5% of
> rounds to under 0.08%**, and it **costs nothing**: `cb_tie` is already a
> whole byte, and a full-byte draw needs **no rejection sampling** at all,
> where `rng_range(8)` does. An unbounded re-roll on a tie was considered and
> rejected — it has no worst-case frame cost.
>
> **The index is retained as the final tiebreak** rather than removed, because
> a comparison must be total; what changes is that reaching it is now a
> 1-in-256 event rather than 1-in-8.

### 3.3 Bounded integer arithmetic

| quantity | width | worst case |
|---|---|---|
| `eff` | 8-bit | 255 after the speed clamp |
| `eff * speed_num` | **16-bit** | 255 × 3 = 765 |
| `spread` | 8-bit | 48 by clamp |
| `eff + roll − spread/2` | **signed 16-bit intermediate** | −24 … +303 |
| `cb_init` | 8-bit | **saturating at 255**; floor 1 |
| `cb_tie` | 3 bits of a byte | 0–7 |

**The subtraction can go negative** at low agility (eff 1, spread 4, roll 0 →
−1), so the intermediate is signed and the result is floored at 1 as well as
capped at 255.

### 3.4 Representative distributions [CALCULATED]

| AGI | spread | window | P(beats AGI 20) | P(beats AGI 40) |
|--:|--:|---|--:|--:|
| **8** | 4 (min) | 6 … 10 | **0.0%** | **0.0%** |
| **20** | 10 | 15 … 25 | 50.0% | **0.0%** |
| **28** | 14 | 21 … 35 | **92.4%** | **5.7%** |
| **40** | 20 | 30 … 50 | 100.0% | 50.0% |
| **44** | 22 | 33 … 55 | 100.0% | **66.5%** |
| **60** | 30 | 45 … 75 | 100.0% | **97.2%** |
| **90** | 45 | 68 … 113 | 100.0% | 100.0% |

Computed by enumerating both uniform windows and summing the cases where the
first exceeds the second, with ties resolved by `cb_tie` at 50%. **These
figures are computed, not estimated** — an earlier draft of this table carried
four values written from intuition (87.1, 0.0, 71.2 and 99.5 where the
computation gives 92.4, 5.7, 66.5 and 97.2) and they are corrected here rather
than quietly adjusted.

**What the table shows, and it is the design goal:**

* **A faster combatant retains a meaningful advantage.** AGI 44 against AGI 40
  — a 10% edge — wins **66.5%** of rounds, not 50% and not 100%.
* **A slower combatant has a reasonable opportunity to act earlier.** AGI 28
  against AGI 40 overlaps (35 vs 30) and wins **5.7%** of rounds — rare but
  real, so a slower character is not locked out.
* **A large gap is decisive.** AGI 20 never outruns AGI 40, which is what makes
  investing in agility legible.
* **The scaling is the point, and it cuts both ways.** Under the withdrawn
  fixed window the same comparisons give AGI 8 vs 20 = **12.5%**, AGI 28 vs 40
  = **12.5%** and AGI 20 vs 40 = **1.4%** [CALCULATED]. So the fixed form let a
  combatant with **a quarter of the agility** win one round in eight on noise
  alone, and gave the 28-vs-40 and 8-vs-20 cases the *same* probability despite
  very different gaps. The scaled form separates them: 5.7% and 0.0%.
* **The one place the scaled form is less generous is deliberate.** AGI 44 vs
  40 moves 65.3% → 66.5%, so the advantage of a small edge is essentially
  preserved; what changes is the behaviour at the extremes.

### 3.5 Haste, Slow, bounds and RNG consumption

* **Haste ×3/2 and Slow ×1/2** are applied to `eff` **before** the spread is
  derived, so a hasted combatant gets both a higher expectation **and** a wider
  window — deliberate: haste should feel volatile and fast.
* Both are applied at **round initialization only**, affecting the **following**
  round's order, never mid-round.
* **Two draws per combatant per round**: `rng_range(spread + 1)` then
  `rng_range(8)`. That is a **fixed count** and belongs to step 1 of §2.1's
  protocol — previously one draw per combatant, now two.

> **DO NOT IMPLEMENT INITIATIVE. The constants are provisional and the formula
> requires Headquarters approval.**

---

## 4. The binding Resonance amendments

**[BINDING]** The ten rules of the interim direction, incorporated in
substance, with the assessment's text superseded where it differs.

| # | rule | where it changes the assessment |
|--:|---|---|
| 1 | **A reaction consumes the existing mark.** | unchanged |
| 2 | **An action that triggers a reaction against a target CANNOT apply a replacement mark to that target during the same action.** | **NEW AND MATERIAL** — see §4.1 |
| 3 | Subsequent independent actions may apply new marks normally. | unchanged |
| 4 | Eligibility is evaluated on the **first successful qualifying hit per target per action**. | supersedes `H == 1` |
| 5 | That evaluation occurs **once**, regardless of subsequent hits. | the masks |
| 6 | **Ordinary unmarked attacks do not automatically create marks.** | an ability with `mark_id == NONE` rolls nothing |
| 7 | The provisional single-target application ceiling is **85%**. | unchanged |
| 8 | The toggled group penalty is **20 percentage points, applied AFTER the cap**. | **supersedes the assessment**, which applied it before |
| 9 | Ordinary offensive reaction bonuses remain provisionally **25–50%**. | unchanged |
| 10 | Mark application, persistent visibility and reaction feedback are **three distinct presentation events**. | unchanged |

### 4.1 Rule 2 changes the algorithm

The assessment allowed an action to consume a mark at stage 9 and then apply
its own at stage 12, guarded only by `act_apply_done`. **That is now
forbidden.** An action that triggers a reaction against a target leaves that
target **unmarked** at the end of the action.

**The single evaluation guard of §1.5a makes rule 2 automatic.** Reaction and
application are both inside **one** evaluation for **one** combatant, set once
on the first successful qualifying hit:

```
; stage 12, the ONE evaluation for combatant T this action
act_res_done |= bit(T)          ; set FIRST, whatever happens below
if reaction_qualifies(T):
     consume the mark; scale the magnitude
     ; and FALL THROUGH -- no application step is reached for T again,
     ; because there is no second evaluation to reach it from
else:
     roll the application
```

**Rule 2 is therefore a property of the structure rather than a check that
could be forgotten at one of several sites.** It also makes §4.4's proof a
one-liner.

**Consequence for play, stated so it is a decision and not a surprise:** a
combo cannot immediately re-arm its own target. Re-arming takes a separate
action, which is what makes a reaction a *payoff* rather than a sustaining
loop — and it independently removes most of the exploit the reconciliation's
§9.10 analysed.

### 4.2 The probability evaluation order is binding

```
single_chance = clamp(0, 85, base_chance + floor(LCK / 2))
group_chance  = max(0, single_chance - 20)
```

**[BINDING]** The cap is applied **first**, the group penalty **second**. The
underlying Luck term remains **[PROPOSED]**.

Worked, as the direction specifies:

| base | LCK | `base + LCK/2` | after the 85 cap | toggled to group |
|--:|--:|--:|--:|--:|
| 50 | 90 | 95 | **85** | **65** |
| 50 | 40 | 70 | 70 | 50 |
| 20 | 99 | 69 | 69 | 49 |
| 20 | 10 | 25 | 25 | 5 |
| 30 | 8 | 34 | 34 | 14 |

**The assessment's order gave a different answer** — it subtracted 20 and then
capped, so a 95% calculation became 75% rather than 65%. Superseded.

### 4.3 Mark-state transition table — revised

States: **NONE**, **MARKED(m, creator c, parity p)**.

| from | event | to |
|---|---|---|
| NONE | application succeeds, mark m, actor a, round r | MARKED(m, a, (r+1)&3) |
| NONE | application fails, or ability has no mark | NONE |
| NONE | compatible follow-up | NONE — nothing to consume |
| MARKED(m,c,p) | application of **m** succeeds by actor a, **no reaction this action** | MARKED(m, **a**, (r+1)&3) — refresh, creator reassigned |
| MARKED(m,c,p) | application of **m′ ≠ m** succeeds, **no reaction this action** | MARKED(m′, a, (r+1)&3) — replace |
| MARKED(m,c,p) | application fails | unchanged |
| MARKED(m,c,p) | **compatible follow-up by a ≠ c that hits and is not negated** | **NONE + reaction, and NO mark may be applied to this target by this action (rule 2)** |
| MARKED(m,c,p) | compatible follow-up by **a = c** | unchanged — the creator cannot consume its own |
| MARKED(m,c,p) | follow-up missed or fully negated | unchanged — and the masks stay clear, so a later entry may qualify |
| MARKED(m,c,p) | round init with `((cb_round − p) & 3) >= 1` | NONE — expired |
| MARKED(m,c,p) | bearer KO'd, **by a primary OR a secondary effect** | NONE (§1.7) |
| MARKED(m,c,p) | battle ends | NONE — marks never persist |

### 4.4 A multi-hit action cannot consume a mark and then replace it

```
C uses a 3-hit FROST skill on T. T bears EMBER, created by E.
act_tseq = [T, T, T]. FROST follows EMBER compatibly.

  entry 0: stage 5   hit
           stage 6   not immune
           stage 12  act_res_done[T] is clear -> THE ONE EVALUATION:
                     act_res_done |= bit(T)
                     mark present, creator E != C, compatible -> REACTION.
                     mark consumed -> NONE. No application step is reached.
                     T ends the entry UNMARKED.
  entry 1: stage 12  act_res_done[T] SET -> no evaluation at all.
                     Damage only.
  entry 2: identical.

T is unmarked when the action ends, and no entry of it applied a mark.
```

**The property holds by construction**: the same step that consumes sets the
bit that forbids applying. It is not a check that could be forgotten at one of
several sites. ∎

### 4.5 Resource implications

| | bytes |
|---|--:|
| `cb_mark`, `cb_mark_meta` | 16 (unchanged) |
| rule 2 | **0** — one `ora` at an existing site |
| `cb_tie` for randomized initiative (§3.2) | **+8** |
| **overlay total** | **235 of 288, 53 spare** |
| **permanent RAM** | **0** |

---

## 5. Execution architecture — what 022-B establishes

**[MEASURED]** Recorded here because the specification depends on it.

| | |
|---|---|
| battle resources | **bank 6**, 3,365 bytes, linked at `$A000`, mapped into window B for the whole battle |
| battle code | **bank 4**, 2,655 bytes, **5,537 free** |
| combat execution | **bank 5**, reached by the single per-frame far call |
| dispatch | **one scene-level far call per frame, no nesting** |
| the resolve window | a **bounded** number of frames at the start of playback |

> **THE FOUR-FRAME WINDOW IS A QUALIFICATION MECHANISM AND IS NOT A COMBAT
> EXECUTION REQUIREMENT.** **[BINDING, interim direction §1.]** Four frames is
> what the synthetic probe uses. A real action's resolution must establish its
> own cost, and the window must be sized from that measurement.

**Resolution latency and presentation animation duration are different
quantities** and the specification keeps them apart:

| | definition | baseline | Candidate B |
|---|---|--:|--:|
| **presentation animation duration** | frames of playback in which the scene is presented | 26 | **26** |
| **resolution latency** | frames of playback spent executing in bank 5 | 0 | **4** |
| total playback | | 26 | 30 |

**[MEASURED]** A future combat implementation may change the second and **must
not** change the first without a presentation decision.

---

## 6. Memory ledger reconciled against this addendum

> **THE EARLIER TABLE DID NOT ADD UP, AND TWO OF ITS ROWS WERE WRONG.** Its
> components summed to **239** against a stated total of 235, its
> "presentation 17" was really 14, and it listed `act_tseq` and the masks as a
> separate 11-byte row while also counting 19 per-combatant arrays. Recomputed
> component by component below, from the named fields; the total **is** 235 and
> now the rows add to it. `evidence/m2f-execution/overlay_ledger.txt` is the
> computation.

| group | fields | bytes |
|---|--:|--:|
| **per-combatant arrays, 20 × 8** | 20 | **160** |
| `cb_order` | 1 × 8 | 8 |
| `cb_vis_pose` | 1 × 8 | 8 |
| `act_tseq` | 1 × 8 | 8 |
| round / turn singletons | 3 | 3 |
| action singletons | 14 | 14 |
| **the three execution guards** | 3 | **3** |
| arithmetic scratch | `cmb_a`…`cmb_h` 8 + `cmb_prod` 4 | 12 |
| RNG | `rng_state` 4 + `rng_calls` 1 | 5 |
| presentation | 12 | 14 |
| **TOTAL** | | **235** |
| overlay capacity | | 288 |
| **SPARE** | | **53** |
| **permanent RAM** | | **0** |

**The twenty per-combatant arrays**, named so the count is checkable: `cb_id`,
`cb_flags`, `cb_hp_lo`, `cb_hp_hi`, `cb_eatk`, `cb_edef`, `cb_eagi`, `cb_emag`,
`cb_eres`, `cb_elck`, `cb_init`, **`cb_tie`**, `cb_st_incap`, `cb_st_speed`,
`cb_st_pois_sil`, `cb_st_blind`, `cb_mark`, `cb_mark_meta`, `cb_ai`,
`cb_limit`.

**The three guards** are `act_entry_done`, `act_res_done` and `act_sec_done`
(§1.5). They replace 022-A.1's `act_done`, `act_react_done` and
`act_apply_done` — same three bytes, different and now correct semantics.

**The fourteen presentation bytes**: `anm_stage`, `anm_timer`, `anm_subject`,
`anm_kind`, `anm_shake`, `dmg_show` (3), `mark_draw`, `q_pending`, `q_which`,
`q_row`, `q_stage`, `q_cursor`.

**No overlay expansion, no boundary change, no permanent allocation, and the
13-byte protected surplus is untouched.** The RES/LCK authorisation is
**deferred and not implemented**.

---

## 7. Supersession register

| superseded | by | what changed |
|---|---|---|
| `M2F_ARCHITECTURAL_ASSESSMENT.md` §6.4 stage table | §1, §2.2 here | status before mark; per-entry flag clearing; the revival exception; secondary-effect done bits |
| …§7.3 initiative | **§3 here** | **the fixed additive 0–23 variance is withdrawn**; agility-scaled window, centred, with randomized ties |
| …§7.10 group toggle probability | **§4.2 here** | **cap first, then the 20-point group penalty** |
| …§9.3 resolution algorithm | §4.1, §4.3 | **rule 2**: no replacement mark on a target whose mark this action consumed |
| …§9.12 transition table | **§4.3 here** | the reaction row now forbids application |
| …§8.5a lifecycle decisions | §2.7, §2.8 | round-boundary order made explicit |
| …§4.2 memory ledger | **§6 here** | 227 → 235, spare 61 → 53 |
| `M2F_ASSESSMENT_RECONCILIATION.md` finding 2 §"Successful supportive actions" | §1.6 | revival's eligibility exception was not covered |
| **this addendum's own first issue, §1.5** | **§1.5, §1.5a here** | the primary guard was stated **per combatant**, which would suppress hits 2 and 3 of a three-hit attack. It is **per entry**; and secondary-effect completion no longer suppresses a later primary hit |
| **…§1.3** | **§1.3 here** | only `missed` and `fully_negated` were named as per-entry; **`critical`, `reaction` and `applied` are too** |
| **…§1.8, §4.1, §4.4** | **§1.5a here** | `act_react_done` + `act_apply_done` replaced by **one** `act_res_done`, consumed on the first successful qualifying hit **whatever the outcome** |
| **…§2.1** | **§2.1 here** | the draw order listed mark before status, contradicting §2.2; and said one initiative draw where §3.5 says two |
| **…§2.4** | **§2.4, §2.5 here** | intermediate clamps were `[1, 9999]`, which conflicts with "the minimum is applied last"; they are **upper-bound only** |
| **…§3.2** | **§3.2 here** | initiative clamped at one end only; and the 3-bit tie left up to **2.5%** of rounds decided by index — now a **full-byte** draw, under 0.08%, at no cost |
| **…§6** | **§6 here** | the component rows summed to **239** against a stated 235, with two rows wrong. Recomputed; the total is 235 and the rows now add to it |
| …finding 3 §"Which hit governs" | §1.8 | retained and made binding |
| …finding 4c | §2.1 | retained |
| …finding 10 | §5 | superseded by the measured implementation |

**Everything in the two assessments not named here remains in force.**

---

## 8. What this addendum does not authorise

No combatant initialization, initiative, damage, healing, costs, statuses,
enemy AI, Resonance mechanics, outcomes, RES/LCK allocation, new artwork, or
any constant treated as final. **Every `[PROPOSED]` item requires Headquarters
approval before implementation.**
