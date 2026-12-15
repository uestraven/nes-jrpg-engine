# 023-C — Core Action Resolution Feasibility Report

**Assignments:** 023-C.2 and 023-C.2-R1 · **Stage:** M2-F.3
**Branch:** `m2f3-core-action-resolution` · **Branch point:** `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`
**Production implementation:** NOT AUTHORIZED · **Not a production candidate**
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

---

## 1. Executive summary

**A functional core action resolver is assembled, runs on the artifact, and is
reachable by authentic controller input.** Pressing A (ATTACK) then A
(confirm) commits an action, samples accuracy and critical, computes damage
through the ratified pipeline, applies it exactly once, reports the outcome on
the existing message line, plays back, and retires — measured frame by frame.
DEFEND sets its flag and consumes **no** combat RNG.

**Every resource ceiling is respected and no protected capacity was consumed.**

| resource | ceiling | production | fixture | growth |
|---|--:|--:|--:|--:|
| Bank 4 | 2,908 | 2,750 | 2,831 | +81 |
| Bank 5 | 3,412 | 1,562 | **2,769** | **+1,207** of 1,850 authorised |
| bank 63 | 4,310 | 4,305 | 4,310 | **+5**, exactly D18 |
| Bank 6 | — | 3,417 | 3,417 | **+0** |
| CHR | 0 growth | `c14cf5ea…` | `c14cf5ea…` | **identical** |

**The ordinary production configuration reproduces the accepted R4 ROM
`7294e369…` byte for byte after every increment.**

**820 of the protected 1,437 regression identities were executed and all
pass** — including the 128 battle and combat identities most exposed to this
change — against the byte-identical production configuration. The remaining
617 were not run.

**Water-vblank: minimum 109 cycles**, 1,308 rendering-enabled writes, **0
outside vblank** — above the mandatory 100, so no stopping condition. But the
margin **eroded from 112 to 109** and §11 below treats that as the report's
most consequential finding.

**What is complete:** Increments A–E, F01, F02, F03, F04 (five EX cases), F07
(one assembled control), F08 (water-vblank and resources), F09 (identity).
**What is not:** the remaining EX cases, F05's full arithmetic matrix, F06's
complete emulated regression, and the remaining F07 control families. §13
lists them individually; none is claimed as passed.

**Eight defects were found during this work and every one by a measurement
rather than by reading the code.** They are listed in §12 because the pattern
matters more than the individual fixes.

---

## 2. Branch and isolation

`m2f3-core-action-resolution` created at the authorized point after verifying
the repository matched the preflight record exactly: HEAD `3d5b6bac`, working
tree clean, `main` at `b5398d16`, all three stage tags intact, ROM
`7294e369…`. **Not published** — no remote-tracking ref exists for it.

**Isolation follows the accepted plan and the `overlay-fixture` precedent.**
`make resolver-fixture` links one extra module and defines
`RESOLVER_FEASIBILITY`, which guards every conditional block inside production
files. All four overrides are present — `WORLD_EXTRA`, `WORLD_NAME`, `GEN`,
`OBJ` — so the fixture cannot overwrite a production artifact, and
`tools/isolated_build.sh` carries the matching allowlist entry.

**The guards are proven by the artifact, not by the reasoning:** `make world`
produces `7294e369…` with the conditional source present in the tree.

---

## 3. Increment A — the dispatcher

```asm
        lda cb_turn
        cmp #CB_STAGE_ACTIVE
        bcc enter5
        lda act_stage           ; NEW: is a resolution pending?
        beq no_sched            ; ACT_STAGE_IDLE = 0
enter5: ldy #1                  ; Y STAYS #1 -- no service selector
        jmp battle_init_combat
```

**Measured: +5 fixed-bank bytes, exactly the D18 authorization and exactly
what the preflight predicted.** Bank 63 is now 4,310 of 4,310. Bank 5 grew +1
at that increment (the placeholder `rts`), so the five bytes are attributable
to the dispatcher alone.

The hazard is not theoretical: `combat_sched.s:118-124` records 022-E
measuring **200 battle frames stuck at stage `$41`** because a service placed
behind the inherited condition could never run while the stage was ACTIVE. A
resolver cannot take 022-E's escape of moving to bank 4, because the addendum
forbids the presentation writing any `cb_*` field.

---

## 4. The assembled lifecycle

Nine positions in the **existing** `act_stage` byte — no new state:

```
 IDLE ─A,A─► REQ ─validate─┬─reject─► IDLE   (no cost, no RNG, no turn)
                            │
                            ├─DEFEND/inert─► READY
                            └─ATTACK─► ENTRY ─► ACC ─miss─► APPLY
                                         ▲        │
                                         │     landed
                                         │        ▼
                                    (next entry)  CRIT ─► APPLY ─► READY
                                                                     │
                                            bank 4 sees READY ───────┘
                                                     ▼
                                                   PLAY ─timer 0─► SELECT release
                                                     │
                                            bank 5 retire ◄─────────┘
```

**Resolution precedes scheduling by ordering, not by a flag.** `cb_schedule`
tests `act_stage != IDLE` before its stage ladder, so a pending action cannot
be overtaken by ordinary scheduling — ordinary scheduling is not reachable
while one is pending.

**Traced on the artifact**, frame by frame:

| frame | `act_stage` | committed | `act_flags` | `act_dmg` | `rng_calls` | enemy HP |
|--:|---|--:|---|--:|--:|---|
| 0 | ENTRY | 1 | `$00` | 0 | 16 | 18 |
| 1 | ACC | 1 | `$00` | 0 | 16 | 18 |
| 2 | CRIT | 1 | `$00` | 90 | **17** | 18 |
| 3 | APPLY | 1 | `$00` | 1 | **18** | 18 |
| 4 | READY | 1 | `$10` | 1 | 18 | **17** |

**One logical sample per invocation**, the aggregate four-raw-draw bound
holding by construction from the stage split.

---

## 5. The arithmetic, and why bank 5 came in low

**The ordinary attack needs no multiply.** Power is ratified at 16/16 and

```
(ATK * 16) >> 4  ==  ATK        for every ATK in 0..255
```

so step 1 is one `lda cb_eatk, x`. 023-A.2 called the multiply "unavoidable
because power is a sixteenths multiplier" — true in general, **false for the
only power that is ratified**, and D10 authorizes no ability records.

The consequence compounds: `raw ≤ 255` and `red ≤ 127`, so the subtraction is
**8-bit**, and only the critical multiplier can exceed a byte (255 × 3 / 2 =
382). The pipeline is 8-bit until step 11 and 16-bit after it. **That is most
of why bank 5 grew 1,207 bytes against a 1,359–1,974 estimate.**

The `[0, 9999]` clamps are implemented and are **unreachable with ordinary
attack inputs** (382 max). Recorded as implemented-but-unexercised rather than
quietly omitted.

**Truncation toward zero is not an arithmetic shift**, and the accuracy
accumulator takes the sign first, shifts the magnitude, and reapplies it —
because for a difference of −1, −2 or −3 a sign-propagating shift floors to
−1 where the contract requires 0, and those are the commonest differences.

---

## 6. F01 — presentation, at zero bank-4 cost

Bank 4 had **77 bytes** and bank 63 had **zero**, and the inherited message
strings live in **BTRES (bank 6)**, whose growth is not authorized. `wtext_*`
is in the **fixed bank**, so the emission runs from bank 5 — 829 spare — with
strings declared in `BANK05`. **Bank 4 +0, bank 6 +0, bank 63 +0.**

> **ONE OWNERSHIP DEVIATION, FLAGGED NOT HIDDEN.** Bank 5 writes the message
> line. 023-C §17 gives bank 4 selection, target selection, request
> publication, playback and completion publication — **all of which it keeps**
> — and the message line is not in that list. Reporting a calculation is
> closer to the calculation than to playback. **Submitted for disposition.**

Five outcomes: `HIT n`, `CRITICAL n`, `MISS`, `DEFEATED`, `DEFENDING`. **The
presentation recalculates nothing** — every value is read from `act_flags` and
`act_dmg_lo/hi`, which the pipeline already wrote.

**Calculated damage, not HP lost.** `act_dmg_lo/hi` is the authoritative
calculated magnitude; the actual reduction is `min(calculated, previous HP)`
and differs on an overkill. The Manager directed the calculated value; the
distinction is recorded here and in the evidence.

**Observed authentically** (nametable, not a variable): `HIT          1`,
then the action retires and the line returns to `CHOOSE A COMMAND`. DEFEND
shows `DEFENDING` with `rng_calls` **unchanged**.

**Visibility duration:** the outcome stands for the playback, and
`bt_anim_tick`'s existing completion branch restores `CHOOSE` — **no timer and
no new state.** Consecutive turns therefore show each outcome and return to
the prompt between them.

**Queue cost:** two 15-tile clears (5 bytes each, a fill is 5 whatever the
count) plus the label and the four-digit figure — within the inherited 30-byte
message-line budget.

---

## 7. F02 — target translation

**The defect:** `bt_target` is a **formation index**, not a combatant slot.
The inherited cursor counts 0–3 *within* the side `BT_F_TSIDE` selects, so
publishing it raw named **party slot 0** for every enemy attack. **The
resolver's own same-side check refused it** rather than resolving against an
ally — which is how it was found.

**The contract:** presentation index `i` → combatant slot
`CB_ENEMY_BASE + i` for the enemy side, `i` for the party side → committed
into `act_tseq` → `cb_id[slot]` is the definition identity.

**Qualified on the artifact:**

| case | result |
|---|---|
| every selectable enemy position | indices 0–3 damage slots 4–7 **respectively**; no other slot moves |
| committed identity | `bt_target` 1 → `act_target` 5 → `act_tseq[0]` 5, definition id 0 |
| **late `act_target` overwrite after commitment** | **party HP unchanged** — `act_tseq` holds the committed identity |
| party damage from a translation error | **never observed** |

The late-overwrite case confirms on the artifact what NC-26 established
offline: **the `act_tseq` indirection already protects the committed identity**,
so the IDLE guard is defence in depth for that path.

**NC-A01** restores the raw publication and is **DISCRIMINATING**: the clean
artifact damages the selected enemy (18→17, `rng_calls` 16→18); the mutated one
damages nothing at all.

---

## 8. F04 — assembled EX cases

The offline results are reference evidence only; these are the ROM's. **5 of
5 PASS.**

| id | result | established |
|---|---|---|
| EX01 | PASS | nonlethal hit; target alive; the scheduler publishes the next actor |
| EX02 | PASS | KO with slots 5–7 living; scheduling continues |
| EX03 | PASS | **the complete ordered transition** — lethal applied, KO, retirement, safe hold — then **120 frames with no actionable actor and no initiative RNG** |
| EX06 | PASS | **300 frames of hold** with `rng_calls` and `cb_turn` unmoved and no latch set |
| EX09 | PASS | the inherited B+SELECT gesture reinitializes every live enemy slot and invalidates the action state |

EX04, EX05, EX07, EX08 and EX10 are **not run against the artifact** and are
listed in §13.

---

## 9. D21 and D22 on the artifact

**D21** routes into the **inherited** `do_init` hold rather than inventing a
second one: `do_init` already refuses to initialise a round while a side is
exhausted and consumes nothing while refusing. EX03 and EX06 are its assembled
evidence. The guard sits after `complete_turn` and before publication, so it
cannot interrupt the original committed action.

**D22** uses the authored row at **zero new bytes**. `party_back_row = [1, 3]`
was already compiled to `bt_party_back: .byte 0,1,0,1`; it needed only an
export. **Measured on the artifact: row bits `[False, True, False, True]`** —
exactly the authored assignment. `CB_F_SPARE` → `CB_F_ROW_BACK` with both
test mirrors renamed in the same change.

---

## 10. Resource and ownership ledger

Beyond the table in §1:

| | |
|---|---|
| fixed-bank draw | **83 of 88**; the protected **5** remain |
| zero page / BSS / RAM | 166 / 694 / 1,628 — **unchanged** |
| combat overlay | **235/288 unchanged**; the 53-byte surplus intact |
| 13-byte permanent RAM surplus | intact |
| 23-byte recovered bank-4 capacity | intact |
| new RAM of any kind | **none** |

Nine `act_stage` positions, five `act_flags` bits, the `CB_F_ROW_BACK`
reassignment and `tmp6`/`tmp7` are the whole storage footprint, all inside
bytes that already existed.

---

## 11. The timing finding

**1,308 rendering-enabled R0 writes, 0 outside vblank, minimum remaining 109
cycles** against the mandatory 100.

| workload | writes | inside | minimum |
|---|--:|---|--:|
| PRODUCTION: overworld, movement, crossing, clamp, pulsed A | 734 | 734/734 | 113 |
| SYNTHETIC state 0: player only | 184 | 184/184 | 113 |
| SYNTHETIC state 1: +2 NPCs | 191 | 191/191 | 115 |
| **SYNTHETIC state 9: 8 active / 3 rendered, moving** | 199 | 199/199 | **109** |

> **The margin eroded and that is this report's most consequential finding.**
> At M2-F.1 the four workloads measured **112 / 112 / 113 / 113** with the
> production route binding. They now measure **113 / 113 / 115 / 109** and the
> binding workload has moved back to state 9. **A five-byte fixed-bank change
> consumed about a third of the headroom above the threshold.**

The cause is the documented one: CLAUDE.md records that this figure is not a
constant and moves when bank 62 or 63 code **relocates**, because on the 6502
an indexed read costs one more cycle when the index carries across a page.
Increment A grew bank 63 by exactly five bytes. **The specific access is not
isolated**, exactly as it was not at M2-D.

**The consequence, reported rather than absorbed:** bank 63 is at its ceiling
*and* the margin is 9 cycles above the escalation threshold. **The next
fixed-bank change has no room on either axis**, and an audio driver — the
obvious next claimant on the vertical blank — now has 9 cycles of headroom
rather than 12.

---

## 12. The eight defects, and what found each

Every one was found by a measurement; **none** by reading the code.

| # | defect | found by |
|--:|---|---|
| 1 | `jsr` inside `init_party` → `Range error (-131 not in [-128..127])` | **the assembler**, and CLAUDE.md predicted it: that routine's closing `bpl` sits at exactly −128 |
| 2 | `bt_target` published raw named a party slot | **the resolver's own same-side check** |
| 3 | `cb_row_all` imported but never called — my patch targeted the wrong file | an **artifact probe**: row bits all False |
| 4 | `wtext_dec` takes its value in `tmp4/tmp5`, not A/X — the line read `HIT 0128` for a magnitude of 1 | **a nametable oracle**; I guessed the ABI instead of reading the header |
| 5 | playback never started — `bt_begin_anim` gated on READY with its only caller running *before* validation | **40 frames at phase TARGET** with the action resolved and committed |
| 6 | the clean fixture in `build/` was a **patched** build read as the good one | **both arms of a control failing**; the "serialise builds against verification runs" hazard |
| 7 | three assertion errors of mine: `cb_turn` ACTIVE immediately after retirement; `chord` taking two arguments instead of one mask; all four enemy slots assumed alive | **the oracle refusing to pass** |
| 8 | the water margin fell 112 → 109 | **the measurement**, run first as directed |

Defect 7's third case is worth keeping: the authored formations are FOUR
GRUBS (4), MIXED (3), THE WARDEN (1), COLOSSUS (1), so "all four alive" was
never a property of the engine.

---

## 13. What is NOT qualified

Stated individually, none claimed as passed:

| package | status |
|---|---|
| **E02–E09 remainder (F04)** | EX04, EX05, EX07, EX08, EX10 **not run against the artifact** |
| **F05** arithmetic matrix | accuracy/critical boundaries, independent row modifiers, combined modifiers, healing cases, HP/MP affordability, combined-cost atomicity, defending expiry on a skipped turn — **none executed on the ROM** |
| **F06** emulated regression | **820 of 1,437 executed and passing** — 692 host, 89 emulated battle, 39 emulated combat, all against the byte-identical production configuration. **The remaining 617 were not run**, including the three 36,230-frame stability runs |
| **F07** control families | **one** of the mandated families is assembled (NC-A01). The dispatcher, playback, commitment, application, accuracy, critical, arithmetic, healing, cost, RNG, continuation, aggregate-bound, liveness, ownership, freshness, retirement, replacement, defending, safe-hold and placeholder families are **not** |
| **F08** remaining timing | stack high-water, complete-frame execution, bank-5 invocation cycles, presentation invocation cycles, VRAM queue high-water, far-call depth and frequency, scene calls per iteration, missed deadlines — **not measured** |
| **F01** visual evidence | **no screenshots or video**; the message-line evidence is a nametable read |
| **C01–C05** | **not dispositioned.** C05 in particular cannot be satisfied without the F08 remainder |

---

## 14. Known defects and limitations in the artifact

1. **The `[0, 9999]` clamps are unreachable** with ordinary-attack inputs.
2. **Cost primitives are structurally present and exercised only at zero
   cost** — every authorized action is zero-cost, so the affordability path
   needs injected fixtures, which have not been run.
3. **An injection-only stranded action remains possible** (R2's finding) and
   is unreachable legitimately; unchanged here.
4. **The message line is written by bank 5** — §6's deviation.
5. **`act_res_done`, `act_sec_done`, `cb_st_*`, `cb_mark*`, `cb_limit` and
   `cb_outcome` remain written and unread**, as in R4.
6. **Damage does not persist past the battle** — D13 defers the write-back, so
   an enemy's HP is overlay state and party HP never changes.

---

## 15. Boundary compliance

**Performed:** local branch creation at the authorized point; isolated
feasibility implementation; assembled measurement and qualification;
evidence written outside the repository.

**Not performed:** no production implementation, no accepted artifact
replacement, no main integration, no publication, no push, no tag, no history
rewriting, no regression weakening, no subsequent combat mechanics. **No
protected capacity consumed and no resource ceiling exceeded.**

**No §13 stopping condition is met.** The remaining engineering is not itself
a stopping condition, and the incomplete qualification above is reported as
incomplete rather than presented as satisfied.

**The feasibility artifact is NOT a production candidate.**

---

**023-C — INCREMENTS A–E COMPLETE AND MEASURED; INCREMENT F PARTIALLY
QUALIFIED. PRODUCTION ROM BYTE-IDENTICAL. NOT A PRODUCTION CANDIDATE.**
