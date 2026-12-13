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
| **action-wide accumulated** | the whole action | `act_cost_paid`, `act_committed`, `act_react_done`, `act_apply_done`, `act_done`, `act_flags` | **NO** — each is a one-way latch |

**`act_flags.missed` and `act_flags.fully_negated` are per-entry in meaning and
action-wide in storage**, which is a hazard: they must be **cleared at the top
of each entry**, not at the top of the action. A negated first entry must not
suppress the second entry's mark application.

### 1.4 Exactly-once cost deduction

`act_cost_paid` is set **in the same code path as the deduction**, at stage 1,
and stage 1 tests it first. **Cost is deducted once per action regardless of
entry count** — a four-target group spell pays once.

`act_committed` is a separate latch, tested by the input handler: while it is
set no controller input can begin another action. **Two latches because the
two failures are different**: a replayed presentation must not re-resolve, and
a re-entered resolution must not re-deduct.

### 1.5 Exactly-once primary and secondary effect mutation

| mutation | guarded by | granularity |
|---|---|---|
| HP applied to a target | `act_done` bit for that combatant | per combatant |
| status applied | the status step runs once per entry; a re-run would re-roll | per entry, and **the entry is marked done before the roll** |
| mark consumed (reaction) | `act_react_done` bit | per combatant |
| mark applied | `act_apply_done` bit | per combatant |
| **secondary reaction effects** | **`act_flags.reaction` plus the `act_done` bit of each recipient** | per recipient |

> **SECONDARY EFFECTS ARE APPLIED AS EFFECTS AND STILL NEED A DONE BIT.** The
> reconciliation established that a secondary effect cannot re-enter the
> reaction steps (no recursion). It did **not** establish that it cannot be
> applied twice if the presentation replays the stage. It must set the
> recipient's `act_done` bit, exactly as a primary effect does. **[PROPOSED]**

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

**[BINDING]** The masks are set **only when their step fires**:

* `act_react_done` is set at reaction **commit**, not at qualification;
* `act_apply_done` is set when the application **roll is made**, not when the
  entry is reached.

So an entry that **missed** or was **fully negated** leaves both bits clear and
the next entry against that combatant may qualify. The eligibility rule is
**the first successful qualifying hit per combatant per action** — never the
first attempted one.

### 1.9 Repeatable playback versus non-repeatable mutation

> **THE PRESENTATION MAY RE-RUN ANY STAGE. THE MUTATIONS MAY NOT RE-APPLY.**

| the presentation may | the presentation may never |
|---|---|
| re-read `act_*`, `cb_*`, `bt_*` | write any `cb_*` field |
| re-draw from state | write HP, MP or a status |
| advance `anm_*`, `dmg_show`, `mark_draw`, `q_*` | clear `act_cost_paid`, `act_committed`, `act_done`, `act_react_done`, `act_apply_done` |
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

1. **round initialization** — exactly one draw per present combatant, ascending
   index. The only fixed-count step.
2. **per entry, in stage order** — accuracy (5) → critical (7, only if the hit
   landed) → mark application (12, only if `act_apply_done` is clear and the
   action qualified) → status (12, only if the target is alive and not immune).
3. **AI selection** — exactly one draw per enemy turn; **two** for a confused
   actor (ability class, then target).
4. **rejection redraws are part of the draw**, not separate events.

`rng_calls` is the oracle: a test asserts the **total** for a fully specified
scenario.

### 2.2 Status application precedes mark application — and the order is now fixed

> **[PROPOSED, and the assessment left it ambiguous.]** Within stage 12 the
> order is **status first, then mark**.

The reason is `act_apply_done`: if the mark roll ran first and succeeded, a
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

* **Clamp to `[1, 9999]` after EACH multiplicative stage**, not once at the
  end. That is what bounds every 16-bit intermediate: the worst input to any
  multiplier is then 9,999.
* All division **truncates toward zero**.
* The group halving is a single `lsr`, applied **after** the defender's
  reduction and **before** row and element.
* HP and MP add and subtract **saturating**, never wrapping.

### 2.5 Minimum damage

**[BINDING]** Minimum **1** on any entry that hit and was not fully negated.
**Immunity is the only route to zero.** The minimum is applied **last**, after
every multiplier including the group halving.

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
cb_init[i] = min(255, eff + roll - spread / 2)                  ; saturating
cb_tie[i]  = rng_range(8)                                       ; the tiebreak
```

| constant | provisional | effect |
|---|--:|---|
| `AGI_SPREAD_NUM / DEN` | **1 / 2** | the window is **half the combatant's own agility**, so it scales |
| `AGI_SPREAD_MIN` | **4** | a very slow combatant still has *some* variance |
| `AGI_SPREAD_MAX` | **48** | a very fast one does not become pure noise |

**The window is centred**, `± spread/2`, so the expected initiative **is** the
effective agility — the statistic is the signal and the roll is the noise
around it, which the additive-only form did not give.

**Ties break on `cb_tie`, a 3-bit random draw per combatant per round**, and
only then by index. **[PROPOSED]** That costs **8 bytes of the overlay's spare
region** (one per combatant) — within the 61 spare after the `act_tseq`
revision, taking the proposed layout to **235 of 288 with 53 spare**
[CALCULATED]. It allocates **no permanent RAM**.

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

The implementation is one bit, and it is the bit that already exists:

```
; stage 9, REACTION COMMIT
act_react_done |= bit(T)
act_apply_done |= bit(T)      ; <-- RULE 2: suppress application for T too
```

**Setting both masks at reaction commit** makes a replacement unrepresentable
rather than checked. It also makes §4.3's proof a one-liner.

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

  entry 0: stage 5  hit
           stage 6  not immune
           stage 8  act_react_done[T] clear, mark present, creator E != C,
                    compatible  -> qualifies
           stage 9  REACTION. mark consumed -> NONE.
                    act_react_done |= bit(T)
                    act_apply_done |= bit(T)     <-- RULE 2
           stage 12 mark application guard tests act_apply_done[T]: SET.
                    NO application. T ends the entry UNMARKED.
  entry 1: stage 8  act_react_done[T] SET -> no reaction.
           stage 12 act_apply_done[T] SET -> no application. Damage only.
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

| group | assessment | **addendum** | why |
|---|--:|--:|---|
| per-combatant arrays (19 × 8) | 152 | 152 | |
| `cb_order`, `cb_vis_pose` | 16 | 16 | |
| round/turn singletons | 3 | 3 | |
| action state | 15 | 15 | |
| `act_tseq` + 3 masks | 11 | 11 | reconciliation finding 3 |
| **`cb_tie`** | — | **+8** | §3.2 randomized ties |
| arithmetic scratch | 12 | 12 | |
| RNG | 5 | 5 | |
| presentation | 17 | 17 | |
| **total** | **227** | **235** | |
| **spare** | 61 | **53** | |
| **permanent RAM** | **0** | **0** | |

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
