# 023-A.2 — Final Core Action Resolution Architecture Reconciliation

**Assignment:** 023-A.2 · **Parent:** 023-A · **Stage:** M2-F.3
**Authorization:** focused supplementary read-only assessment · **Production implementation:** NOT AUTHORIZED
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

Supplements `023A_CORE_ACTION_RESOLUTION_ASSESSMENT.md` and
`023A1_RECONCILIATION_SUPPLEMENT.md`. Evidence: `023a2-evidence/` (14 files,
SHA256SUMS included), which **supersedes and contains** the 023-A.1 package.

---

## 1. Disposition of all remaining review findings

**All five F01 findings are confirmed defects in the 023-A.1 proposal.** Each
was checked against my own pseudocode, not re-argued.

| finding | verdict | where it was wrong |
|---|---|---|
| **ARC-001-R** dispatcher may select ordinary scheduling after SELECT is published, bypassing retirement | **CONFIRMED** | 023-A.1 §3.2 published `cb_turn := SELECT` from bank 4, after which `cb_turn < ACTIVE` routed to `cb_schedule` → `do_select` → `complete_turn`, consuming the turn **with `act_committed` still set** and the latches never cleared. The next action would be blocked permanently |
| **ARC-002-R** `try_retire` clears latches before the complete acceptance predicate succeeds | **CONFIRMED** | my `try_retire` tested `act_actor == anm_subject` and **omitted the `CB_F_ACTED` test**, then cleared the latches *before* calling `complete_turn`. With ACTED already set the latches were cleared and the turn was not consumed |
| **ARC-011** request publication starts animation before validation and resolution | **CONFIRMED** | 023-A.1 §3.2's `bt_request_action` ended `jmp bt_begin_anim`. Properties 3 and 11 forbid it |
| **ARC-012** the miss branch reaches the damage pipeline with no no-application guard | **CONFIRMED** | my `jmp calculated` on a miss entered `damage_pipeline` and then `apply_hp` |
| **(F01 fifth)** healing and defending lack action-kind resolution branches | **CONFIRMED** | 023-A.1 §3.2 contained **no `act_kind` dispatch at all** |

**Also corrected in this report:** NC-15 (§10), the 1,437 inventory — now
independently collected rather than carried as historical evidence (§9), and
the round-parity docstring (§9.3).

**Method change.** 023-A and 023-A.1 each proposed a flow that contradicted
itself, and prose review found it both times only after submission. 023-A.2
therefore **models the lifecycle as an executable state machine** and runs the
seventeen scenarios against the twenty properties
(`023a2-evidence/lifecycle_model.py`, `walkthroughs.py`). **17 of 17 clean —
and 8 of 8 negative controls discriminating**, five of which reintroduce the
defects above. A model that cannot fail is not a model, which is why the
controls exist and are reported first.

---

## 2. Final proposed executable lifecycle

```
                        ┌──────────────────────────────┐
                        │  act_stage, cbv_base+191     │
                        │  one existing byte, 9 values │
                        └──────────────────────────────┘

 IDLE ──bank 4 confirm──► REQ ──bank 5 validate──┬──reject──► IDLE
   ▲   (only if IDLE and                         │           (no cost,
   │    ownership valid;                         │            no turn,
   │    act_actor NOT written;                   │            no latch)
   │    NO PLAYBACK)                             │
   │                                             ▼ commit, pay cost once
   │                            ┌────────────────┴─────────────────┐
   │                            │        ACTION-KIND DISPATCH      │
   │                            ├─ DEFEND ──► set CB_F_DEFEND ─────┤ no RNG
   │                            ├─ DIAG-HEAL ► cb_heal_hp ─────────┤ no RNG
   │                            ├─ MAGIC/SKILL/ITEM/FLEE ──────────┤ no RNG,
   │                            │   (inherited demonstration)      │ no HP
   │                            └─ ATTACK ──► build act_tseq ──┐   │
   │                                                           ▼   ▼
   │                                        ENTRY ◄───────────────┘
   │                                          │ clear act_flags b0-4,
   │                                          │ act_entry_done, act_sec_done
   │                                          │ post-commit target check
   │                                          ▼
   │                                         ACC ──suspend──► ACC (position
   │                                          │                    retained)
   │                                   miss ──┼──► APPLY  (AF_MISSED set;
   │                                          │             NO critical draw,
   │                                          │             NO damage pipeline)
   │                                          ▼ hit
   │                                        CRIT ──suspend──► CRIT (accuracy
   │                                          │                NOT redrawn)
   │                                          ▼
   │                                        APPLY ── guard: AF_MISSED or
   │                                          │       AF_NEGATED ⇒ NO HP WRITE
   │                                          │       act_entry_done ⇒ skip
   │                                          │       else write HP, KO check
   │                                          ▼ act_hit_idx++
   │                                     ┌────┴────┐
   │                            more ◄───┤ idx<hits├───► READY
   │                            ENTRY    └─────────┘       │
   │                                                       ▼ bank 4 observes
   │                                                     PLAY
   │                                                       │ playback runs,
   │                                                       │ writes NO latch
   │                                                       ▼ timer 0:
   │                                              anm_subject := act_actor
   │                                              cb_turn nibble := SELECT
   │                                                       │
   └──────────── bank 5 RETIRE ◄───────────────────────────┘
                 full predicate: act_actor != EMPTY
                            AND act_actor == anm_subject
                            AND CB_F_ACTED clear
                 then: complete_turn, clear all five latches,
                       act_hit_idx := 0, act_flags := 0, act_stage := IDLE
```

### 2.1 How each of the twenty properties is satisfied

| # | property | mechanism |
|--:|---|---|
| 1 | request only when IDLE and ownership valid | `bank4_request` tests `act_stage == IDLE`, `act_committed == 0`, `act_actor != CB_EMPTY`, stage ACTIVE |
| 2 | bank 4 does not modify `act_actor` | it writes `act_kind`, `act_target`, `act_stage` only — asserted in the model, and a host test can pin that `battle.s` contains no `sta act_actor` |
| 3 | request does not begin playback | playback is entered only from `READY`; **W01 and NC-21** |
| 4 | bank 5 validates completely before commitment | actor, target and cost all tested before the first write |
| 5 | rejection restores input presentation, no turn | `act_stage := IDLE`, `bt_phase := MENU`, `bt_msg := CHOOSE`; **W06** |
| 6 | commit and pay exactly once | `act_committed`/`act_cost_paid` set in the same path as the deduction, tested first |
| 7 | suspension keeps sample position | `act_stage` stays ACC or CRIT; **W04, W05** |
| 8 | a miss cannot enter an HP-writing path | APPLY's first test is `AF_MISSED | AF_NEGATED` ⇒ skip; **W02, NC-23** |
| 9 | healing and defending consume no RNG | both resolve inside VALIDATE and go straight to READY; **W16, W17, NC-24** |
| 10 | unsupported kinds keep demonstration behaviour | MAGIC/SKILL/ITEM/FLEE → READY with no RNG and no HP; **W17, NC-27** |
| 11 | playback begins only after READY | `bank4_playback_start` returns unless `act_stage == READY` |
| 12 | playback begins exactly once | it sets `act_stage := PLAY`, so the READY test fails on re-entry; **W09, NC-21** |
| 13 | completion cannot be published prematurely | `anm_subject` is written only when `bt_timer` reaches 0 |
| 14 | pending actions precede scheduler progression | `cb_schedule` tests `act_stage != IDLE` **first**; **NC-20** |
| 15 | full predicate before retirement | three conditions, all tested before any clear; **W10, NC-22** |
| 16 | retirement and progression are one bank-5 transition | `try_retire` calls `complete_turn` itself, then clears |
| 17 | rejected completion retains every latch | the clears are after the predicate, not before; **W10** |
| 18 | invalidation cannot migrate an action | `cb_recompose` clears `act_actor`, `anm_subject`, `act_stage`, all five latches and `act_hit_idx`; **W12, W13, NC-25** |
| 19 | final enemy KO does not prevent completion | KO clears ALIVE but the committed action is already in `act_tseq` and resolves to READY → PLAY → retire; the hold engages at the **next** `do_init`; **W15** |
| 20 | enemy placeholders keep working, no AI | `do_select` claims `anm_subject` for an enemy itself; nothing chooses an action; **unchanged from the inherited code** |

### 2.2 State-transition table

| from | event | guard | to | writes |
|---|---|---|---|---|
| IDLE | A in TARGET | IDLE ∧ ¬committed ∧ owner valid | **REQ** | `act_kind`, `act_target`, `act_stage` |
| IDLE | A in TARGET | any guard fails | **IDLE** | none |
| REQ | bank 5 entry | validation fails | **IDLE** | `act_stage`, `bt_phase`, `bt_msg` |
| REQ | bank 5 entry | valid ∧ kind = ATTACK | **ENTRY** | latches, `act_tseq`, `act_hits`, `act_hit_idx` |
| REQ | bank 5 entry | valid ∧ kind ∈ {DEFEND, HEAL, unsupported} | **READY** | latches, and the kind's own effect |
| ENTRY | bank 5 entry | target invalid | **APPLY** | `AF_NEGATED`, `act_dmg := 0` |
| ENTRY | bank 5 entry | target valid | **ACC** | per-entry bits cleared |
| ACC | sample suspends | C clear | **ACC** | `rng_state` only |
| ACC | sample ≥ chance | — | **APPLY** | `AF_MISSED`, `rng_calls`, `bt_msg` |
| ACC | sample < chance | — | **CRIT** | `rng_calls` |
| CRIT | sample suspends | C clear | **CRIT** | `rng_state` only |
| CRIT | sample resolved | — | **APPLY** | `AF_CRIT`?, `act_dmg`, `rng_calls` |
| APPLY | — | missed ∨ negated | **READY/ENTRY** | `act_hit_idx` only |
| APPLY | — | `act_entry_done` set | **READY/ENTRY** | `act_hit_idx` only |
| APPLY | — | otherwise | **READY/ENTRY** | `cb_hp_*`, `CB_F_ALIVE`?, `act_entry_done`, `bt_msg` |
| READY | bank 4 observes | — | **PLAY** | `bt_phase`, `bt_timer` |
| PLAY | timer 0 | — | **PLAY** | `anm_subject`, `cb_turn` nibble |
| PLAY | bank 5 entry | full predicate succeeds | **IDLE** | ACTED, all five latches, `act_hit_idx`, `act_flags` |
| PLAY | bank 5 entry | predicate fails | **PLAY** | **nothing** |
| *any* | `cb_recompose` | — | **IDLE** | everything listed in property 18 |

### 2.3 Fields required, and none is new

| need | field | status |
|---|---|---|
| request rejection | `act_stage`, `act_committed` | existing |
| resolution readiness | `act_stage` = READY | existing |
| playback freshness | `act_stage` = PLAY (set by bank 4 on start) | existing |
| sample position across suspension | `act_stage` = ACC / CRIT | existing |
| accuracy chance across suspension | **`act_dmg_lo/hi`** — free until CALCULATED | existing |
| per-entry outcome | `act_flags` bits 0–4 | existing |
| completion witness | `anm_subject` | existing |

> **Zero new state. Nine values in one existing byte.**

---

## 3. Exact dispatcher proposal

Full working: `023a2-evidence/F01_dispatcher.txt`. The **collapsed form was
evaluated first**, as directed, and is recommended.

| form | bytes | delta |
|---|--:|--:|
| inherited (`battle_entry.s:441-447`) | 13 | — |
| **collapsed** — `lda act_stage` / `beq no_sched`, Y stays #1 | **18** | **+5** |
| service-selector — adds `ldy #2` and a bridging branch | 22 | +9 |

```asm
        lda cb_turn                 ; 3
        cmp #CB_STAGE_ACTIVE        ; 2
        bcc enter5                  ; 2   retargeted, same size
        lda act_stage               ; 3   NEW
        beq no_sched                ; 2   NEW
enter5: ldy #1                      ; 2   UNCHANGED -- one service
        jmp battle_init_combat      ; 3
no_sched:
        rts                         ; 1
```

**The collapsed form costs 4 fewer fixed-bank bytes and puts the whole routing
decision in one bank.** `cb_schedule` tests `act_stage != IDLE` before its
stage ladder, which costs ~8 bytes of bank 5 and delivers properties 14 and 16
**by ordering rather than by a flag** — a pending action cannot be overtaken by
ordinary scheduling because scheduling is not reachable while one is pending.

**Byte-for-byte justification of the +5:** `act_stage` is an `=` alias at
`cbv_base + 191`, an absolute address, so `lda` is 3 bytes; `beq` is 2; the
inherited `bcs` becomes `bcc` with a different target at the same size.

---

## 4. Action-specific resolution paths

| kind | validation | RNG | HP | `act_stage` path | message |
|---|---|--:|---|---|---|
| **ATTACK** | actor alive ∧ owns turn; target present ∧ alive; cost affordable | **1 or 2** samples | enemy `cb_hp_*` | REQ→ENTRY→ACC→(CRIT)→APPLY→READY | `HIT n` / `CRITICAL n` / `MISS` / `DEFEATED` |
| **DEFEND** | actor alive ∧ owns turn | **0** | none | REQ→**READY** | `DEFENDING` |
| **DIAG-HEAL** | recipient present ∧ **alive** (never revives) | **0** | party `cb_hp_*`, saturating | REQ→**READY** | `HEAL n` |
| **MAGIC / SKILL / ITEM / FLEE** | actor alive ∧ owns turn | **0** | **none** | REQ→**READY** | inherited string |

> **The unsupported kinds are the reason the dispatch exists at all.** They
> must keep their authorized demonstration behaviour (property 10) — playback,
> message, completion, turn consumed — while touching no gameplay state.
> Collapsing them onto ATTACK makes them deal damage, which **NC-27** detects
> and nothing else would.

### 4.1 The healing primitive

```
cb_heal_hp(t, mag16):                     ; returns C set on effect, clear on none
    if not (present(t) and alive(t)):     return C clear      ; NEVER revives
    hp_max = (t < 4) ? pty_hpmax[t] : bt_edef_hp[cb_id[t]]
    sum = cb_hp[t] + mag                  ; 16-bit, see below
    cb_hp[t] = min(sum, hp_max)
    return C set if cb_hp[t] != entry value else C clear
```

**Overflow for every supported magnitude.** `cb_hp` ≤ 9,999 and the asset
compiler refuses an authored maximum above 9,999, so `hp + mag` ≤ 9,999 + mag.
With `mag` ≤ 9,999 the sum is ≤ 19,998 — **which exceeds 16 bits only above a
magnitude of 55,537**, so a 16-bit add is safe for every representable
magnitude, *provided the carry out of the low byte is propagated*. The
saturating compare must be done on the **17-bit** result: if the add carries,
the result exceeds any legal `hp_max` and saturates unconditionally. A 16-bit-
only compare that discards the carry would wrap 19,998 to 4,462 and *reduce*
HP on a large heal. **One `bcs` on the high-byte add is the whole guard.**

**Recipient-validity contract:** `present ∧ alive`. `present` is never waived
(addendum §1.6); `alive` is waived only by a revival ability, and **revival is
excluded**, so `targets_ko` is never set in M2-F.3 and the exemption is not
implemented.

**Return-value contract:** **C set = HP changed, C clear = no effect.** The
caller distinguishes a full-HP recipient (C clear, turn still consumed, message
`HEAL 0`) from an invalid recipient (C clear, **rejected pre-commit**, no turn)
by *where* the C clear came from — validation returns before commitment, the
primitive returns after it.

---

## 5. Completion acceptance and retirement contract

**Acceptance predicate — all three, in this order, before any clear:**

```
    act_actor != CB_EMPTY
AND act_actor == anm_subject        ; "unclaimed or stale: reject, never
                                    ;  migrate" -- combat_sched.s:384
AND (cb_flags[act_actor] & CB_F_ACTED) == 0
```

**Retirement, only after the predicate succeeds:**

1. `complete_turn` — sets ACTED, clears `act_actor` and `anm_subject`
2. clear `act_committed`, `act_cost_paid`, `act_entry_done`, `act_res_done`,
   `act_sec_done`
3. `act_hit_idx := 0`, `act_flags := 0`
4. `act_stage := IDLE`

**Rejected completion retains every latch** (property 17) — **W10** shows
`committed = 1` and `cost_paid = 1` surviving a stale witness, and **NC-22**
fails when the ACTED test is omitted.

**Bank 4 clears nothing**, which is R25 and resolves ARC-002 outright.

---

## 6. Corrected qualification vectors

### 6.1 The supplied critical-suspension vector — **independently verified**

Reproduced exactly by my offline model from `$9555C168`:

| draw | state | byte | verdict |
|--:|---|--:|---|
| 1 | `$5EF4E33C` | 60 | accept → accuracy sample **60** < 90 → **HIT** |
| 2 | `$C3C2D4D3` | 211 | reject |
| 3 | `$69168CD0` | 208 | reject |
| 4 | `$80A591FE` | 254 | reject |
| 5 | `$C1A6F5C9` | 201 | reject → **budget exhausted, SUSPEND** |
| 6 | `$CCE09557` | 87 | accept on continuation → critical **87** ≥ 9 → **ordinary** |

**6 raw advances, 2 completed logical samples, ordinary hit — confirmed.** Its
tail (`$C3C2D4D3` … `$CCE09557`) is the same subsequence my 023-A.1 V-E/V-F
found independently, which cross-validates both derivations.

### 6.2 `rng_calls` ownership — located exactly

**`range_reject` performs no accounting.** The increments are the **caller's**,
at two sites in `roll_one` (`combat_sched.s:269`, `:280`), and the source
states why:

> "**IT IS COUNTED HERE AND NOT INSIDE `range_reject`, AND THAT IS WHAT MAKES A
> REJECTION FREE.** … this instruction is past `bcc no`, so a rejected draw, an
> exhausted budget and a suspended slice increment nothing."

**The proposed resolver must therefore carry its own two increments**, at the
same relative position — immediately past the `bcc` that tests acceptance, one
for the accuracy sample and one for the critical sample. `inc abs` touches N
and Z and **preserves C**, which is what lets it sit inside a carry test.

Note the tie sample calls `xorshift32_c` **directly**, not `range_reject` — an
unrestricted full byte that cannot reject. The resolver has no equivalent.

### 6.3 Seventeen walkthroughs

`023a2-evidence/F02_walkthroughs.txt` — **17 of 17 with no property
violation**, each printing every state transition, every raw draw and every
`rng_calls` delta.

| | scenario | key result |
|---|---|---|
| W01 | ordinary hit | 2 samples, HP −23, retired, `act_stage` IDLE |
| W02 | miss | **1 sample, no critical draw, HP unchanged** |
| W03 | critical | ×3/2 truncating |
| W04 | accuracy suspension | 4 rejections, +0; resumes, +1 |
| W05 | **critical suspension after completed accuracy** | the F02 vector; accuracy **not redrawn** |
| W06 | pre-commit rejection | no cost, no turn, no latch |
| W07 | duplicate confirmation | refused on `act_stage != IDLE` |
| W08 | repeated resolver invocation | each advances one stage |
| W09 | repeated presentation | no mutation, no second roll |
| W10 | rejected completion | **all latches retained** |
| W11 | repeated actor identity, round 2 | resolves correctly |
| W12 | replacement while pending | action retired, nothing migrates |
| W13 | replacement after application | fresh instances at full HP |
| W14 | battle exit while pending | overlay reclaimed |
| W15 | **final enemy KO** | the committed action **completes**, then the hold |
| W16 | **defending on a skipped turn** | DEFEND clears on cursor visit |
| W17 | inherited ITEM | no RNG, no HP, demonstration preserved |

---

## 7. Minimal presentation proposal

### 7.1 The message line — reuse, no new graphics

The existing `bt_message` publishes a message id; `bt_message_write` emits it.
**A magnitude needs a converted number, which the current path cannot carry.**

| requirement | answer |
|---|---|
| **message buffer** | `bt_msg` holds an **id**, not text. A magnitude needs the id **plus** a value. **`act_dmg_lo/hi` is the value** — already written, already correct at publication time, and read-only to the presentation. **No new buffer.** |
| **conversion** | `wtext_digits` (the factored converter behind `wtext_dec`) with `BT_PANEL_DIGITS` = 4, right-aligned with leading-zero blanking — the inherited contract |
| **queue cost** | message line **30 bytes** (recorded). A 4-digit magnitude appended inside the existing 30-byte span costs **nothing extra** if the line is drawn whole, which it already is |
| **timing** | published at APPLY, drawn by `bt_message_write` on the next frame that has queue room |
| **ownership** | bank 4 reads `bt_msg`, `act_flags` and `act_dmg_lo/hi`; **writes no `cb_*` and no latch** |
| **visibility duration** | the message must survive playback and be replaced by `CHOOSE` at retirement. **`BT_ANIM_FRAMES` (24) is exactly that window** — `bt_anim_tick` already restores `CHOOSE` at the completion boundary, so **no timer and no new state are needed** |

**Five messages, all ≤ 16 characters (`WTEXT_MAX`):**

| event | provisional wording | chars |
|---|---|--:|
| hit | `HIT 1234` | ≤ 8 |
| critical | `CRITICAL 1234` | ≤ 13 |
| miss | `MISS` | 4 |
| defending | `DEFENDING` | 9 |
| knockout | `DEFEATED` | 8 |

**Wording is provisional and player-facing (D14).**

### 7.2 What this does and does not need

**Not required for M2-F.3:** the full write-back mechanism and the
status-panel refresh. F04 is right that they must not be pulled in merely
because future enemy attacks will use them. **In authorized scope no enemy
attacks, so no party HP falls**, and the message line alone makes an attack
visible. The panel refresh is a **deferred integration dependency**, needed the
moment enemy attacks or healing persist.

**Minimum coherent boundary:** combatant HP is authoritative in `cb_hp_*` for
the duration of the battle; **nothing is written back**; the message line
reports each result. Party HP, party MP and the panel are untouched, so all
four `EmulatedCombatPartyPersistence` assertions stay true unchanged (§9).

### 7.3 Smallest controller-driven demonstration

> **Enter a battle, press A (ATTACK), press A (confirm). The message line
> reads `HIT 23`, or `MISS`, or `CRITICAL 34`.**

Two button presses, no new graphics, no panel change, no enemy HP bar. It
establishes that an action resolves, that the magnitude is computed, and that
outcomes differ — and it is **authentic**, not instrumented.

### 7.4 The diagnostic heal — recommended, specified

Still recommended, because it is the only path that visibly changes **party**
state and therefore exercises the panel the Executive already reads.

| aspect | specification |
|---|---|
| **gesture** | **`B held + START`** while `bt_phase == BT_PHASE_MENU` |
| conflict checks | START alone is the diagnostic **exit** and is tested **first** (the inherited precedence, `combat_adapt.s:147`); `B + SELECT` is formation replacement; `SELECT` is environment. **`B + START` is unused in every phase** |
| **magnitude** | **40**, a literal |
| **target** | `act_actor` — already validated as a party slot by `cb_sync_actor` |
| **initial HP deficit** | the shipped roster starts at full HP, so **a heal would be a no-op and the test would be vacuous**. The deficit must be established by **instrumented injection** (`party_put` of a reduced HP before entry) — and the authentic half then observes the panel figure *rise* |
| availability | **production build, diagnostic gesture** — the same status as the three existing diagnostic transitions, routed through `cb_diag_request`, which is already the one definition of that authority |
| **not** | ITEM is **not** repurposed |

> **The vacuity hazard is the point.** A heal on a full-HP party changes
> nothing, and a test asserting "HP did not decrease" would pass on a build
> where healing does nothing at all. The deficit must be injected and
> **asserted non-zero before the heal**.

---

## 8. Explicit resource requests

| resource | request | basis |
|---|--:|---|
| **fixed bank 63** | **+5 bytes authorised (ceiling 83 → 88), drawing 83 of 88** | §3; the protected five-byte reserve **stays intact** |
| **bank 5 code** | **1,280–1,850 bytes** (1,562 → ~2,840–3,410 of 8,192) | resolver, kind dispatch, heal primitive, +8 defend expiry, +8 schedule routing |
| bank 5 data | **0** | |
| **bank 4 code** | **60–110 bytes** | request publication, READY→playback trigger, message magnitude emission |
| bank 4 data | **≤ 48 bytes** | up to five message strings |
| **bank 6 / roster** | **+4 bytes** if the row field is adopted | one byte per character, compiled |
| permanent RAM / ZP / overlay / CHR | **0** | |
| **row flag** | `CB_F_SPARE` → `CB_F_ROW_BACK`, **1 bit** | no consumer today |
| **presentation flag** | **3 spare bits of `bt_flags`** for the message-pending state | the mechanism `BT_F_REDRAW`/`BT_F_NEWFORM` already use |
| action-field activation | **19 fields, 0 bytes** | written today, read by nothing |
| **stack** | **+2 to +4** over the measured 23 | one extra `jsr` level in bank 5 |
| **NMI interaction** | **none** | the resolver uses no `nmi_tmp*`, writes no PPU register, runs on the main thread |

**Scratch addresses and live ranges** (`023a2-evidence/R07_R08_ledgers.txt`):

| byte | owner | usable by the resolver? |
|---|---|---|
| `tmp0`–`tmp3` | `xorshift32_c` temporaries | **no — destroyed by every raw draw** |
| `tmp4`, `tmp5` | `party_put`'s value pair | only where no party write follows |
| **`tmp6`, `tmp7`** | none | **yes — the two safe bytes** |
| `cmb_a+6`, `+7`, `cmb_prod+0..2` | `rng_n`, `rng_thr`, `rng_v`, `rng_m`, `rng_nm1` | **no — live inside `range_reject`** |
| **`cmb_prod+3`** | none | **yes** |
| `act_dmg_lo/hi` | the resolver itself | **yes — and it is where the accuracy chance lives across a suspension** |

**Clobber contracts:** `xorshift32_c` → A = raw byte, **X destroyed**, Y
preserved, `tmp0`–`tmp3` destroyed. `range_reject` → A = sample on C set, **X
and Y destroyed**, five `cmb` bytes destroyed. `party_put` → A = field, X =
slot, `tmp4`/`tmp5` = value, C set on refusal. `far_call` → A and X clobbered,
**Y and C preserved**.

**Complete-frame timing** (analytical, ±30%): worst single bank-5 invocation
**≈ 3,310 cycles** (validation + 8 accepted raw draws + damage + apply), against
a measured maximum of 2,975 and 18,241 cycles of sampled active-frame margin.
Suspension and completion are **mutually exclusive** paths and are not summed.
**Two far calls per frame, depth 1, no forced blanking, no NMI work.** The
**109-cycle water margin must be re-measured** — the fixed bank grows by 5
bytes, which relocates code, which is the measured cause of the last shift.

---

## 9. Final regression reconciliation

### 9.1 The exact inventory — now independently established

`023a2-evidence/F06_regression_inventory.txt`. unittest's loader was asked for
the inventory and **no test was executed**:

> **1,437 collected identifiers. 1,437 unique. 0 duplicates. 0 loader errors.**

This **corrects 023-A.1 §15 item 6**, which carried 1,437 as retained
historical evidence because it had not been recounted. Per module: `test_host_world` 500, `test_emulated_world` 265, `test_emulated` 89, `test_emulated_battle` 89, `test_host_npc` 56, `test_host_gate_runner` 53, `test_emulated_party` 46, `test_emulated_text` 45, **`test_emulated_combat` 39**, `test_tool_cpu` 36, `test_emulated_axis` 34, `test_tool_transport` 22, `test_host_rom` 22, `test_host_reference_emulator` 20, `test_emulated_overlay` 19, `test_emulated_overlay_lifecycle` 17, `test_host_assets` 17, `test_emulated_banked` 15, `test_emulated_scheduler` 15, `test_host_memory_map` 15, `test_host_signatures` 9, `test_emulated_closure` 8, `test_tool_model` 6.

### 9.2 Affected assertions

**Of 1,437, exactly two need any disposition, and neither is an assertion
change.**

| test identity | obligation | assertion | conflict | disposition |
|---|---|---|---|---|
| `test_emulated_battle.EmulatedBattleComposition.test_the_panel_draws_name_hp_and_mp_from_party_state` | the panel shows party state | nametable vs `pty_*` | **NONE under §7.2's boundary** — no write-back, no panel change | **NO CHANGE.** The earlier conflict existed only under the withdrawn Alternative C |
| `test_emulated_combat.EmulatedCombatRngAccounting.test_a_completed_round_leaves_a_whole_number_of_sample_pairs` | parity of `rng_calls` | `rng_calls % 2 == 0` | **NONE for the stimulus** — §9.3 | **NO CHANGE to the assertion; DOCSTRING DISPOSITION requested** |

**No test is removed, renamed or weakened, and no approval request for an
identity change is made.** 023-A.1's single identity-disposition request is
**withdrawn** along with Alternative C.

### 9.3 The controller stimuli — F06's specific instruction

Both RNG-accounting tests' stimulus is `s.enter_battle()` then
`s.wait_for_a_turn()`. **They stop at the first published turn and press
nothing.** No action is confirmed, so the resolver consumes nothing, and both
assertions hold unchanged.

> **But the second test's docstring asserts a general claim that stops being
> true:** "a settled round can only ever leave an even count behind". Once a
> **miss** adds +1, a round with one miss leaves **17** — odd. The assertion is
> scoped to a stimulus that resolves no action and remains correct; the
> *reasoning* becomes conditional. **This must be recorded**, because a reader
> would otherwise take parity for an invariant and build a new test on it.
> **D20: amend the docstring, change no assertion.**

### 9.4 The four persistence assertions

All four of `EmulatedCombatPartyPersistence` stay true **unchanged**, because
in authorized scope a party attack damages an enemy, enemies do not attack, all
costs are zero and there is no write-back. The diagnostic heal **does** change
party HP — so if D19 is approved, a **new** test is required and
`test_a_whole_battle_writes_no_persistent_party_byte` keeps its existing
scenario, which performs no heal.

### 9.5 Evidence classes, kept separate

| class | what it covers here |
|---|---|
| **authentic controller stimulus** | entering, ATTACK, confirm, cancel, playback, completion, the message line, the diagnostic heal gesture |
| **instrumented observation** | `rng_calls`, `act_*`, `cb_*`, the overlay ledger |
| **instrumented stimulus** | forced criticals and misses, suspension, KO, injected costs, injected HP deficits, enemy-side attack injection (§6 of 023-A.1), formation replacement mid-action |
| **offline reference calculation** | every vector in the evidence package; the lifecycle walkthroughs |
| **Executive validation** | the two-press demonstration of §7.3 |

---

## 10. Final negative-control inventory

### 10.1 NC-15, corrected

**Setting `RNG_RETRY_BUDGET` to 0 does not return immediately.** The loop is
`ldy #0` / `retry: jsr xorshift32_c / cmp / bcc accept / dey / bne retry` —
`dey` takes 0 to `$FF`, Z is clear, `bne` is taken, and the loop runs **256
iterations**. My 023-A.1 NC-15 is withdrawn and split:

| id | mutation | invariant | oracle | terminates? |
|---|---|---|---|---|
| **NC-15A** | `RNG_RETRY_BUDGET = 64` | **the four-raw-draw per-invocation bound** | count raw generator advances per `range_reject` call; expect ≤ 4, observe up to 64 | **yes** — bounded, just wrongly |
| **NC-15B** | replace `dey / bne retry` with `jmp retry` | **bounded liveness** | the harness terminates on a **frame cap**, not on the loop; the engine's `missed_count` reports the overrun | **no — the frame cap is what ends it** |

**NC-15B must never be run without a frame cap**, and that is stated as part of
the control rather than left to the driver.

### 10.2 The inventory

**Model-validated controls** — 8 of 8 discriminating
(`023a2-evidence/F06_model_controls.txt`):

| id | mutation | invariant | discriminating case | failure | must-pass |
|---|---|---|---|---|---|
| **NC-20** | dispatcher ignores `act_stage` (023-A.1's condition) | property 14 | W01 | **stalls at REQ, nothing committed** — reproduces the measured 022-E stall | every scheduling test |
| **NC-21** | playback starts at request | properties 3, 11 | W01 | playback with `act_stage` = REQ | W06, W17 |
| **NC-22** | latches cleared before full acceptance | property 15 | W10 | latches clear with ACTED set | W01 |
| **NC-23** | missed attack reaches HP application | property 8 | W02 | **a MISS writes HP** | W01, W03 |
| **NC-24** | no action-kind dispatch | properties 9, 10 | W16, W17 | DEFEND consumes RNG | W01 |
| **NC-25** | `cb_recompose` without action-state retirement | property 18 | W12, W13 | **a stale action damages a replacement instance of the same definition and slot** | every composition oracle **still passes** |
| **NC-26** | duplicate request overwrites a pending action | property 1 | W07 | `act_target` changes mid-action | W01 |
| **NC-27** | unsupported kind resolves as an attack | property 10 | W17 | ITEM deals damage | W01, W02 |

**Retained, separate control:** formation **re-initialization** discrimination
(all four enemy slots re-established unconditionally) stays its own control —
it tests the initializer, where NC-25 tests the action boundary. **Two
different claims, two controls.**

**Arithmetic and RNG controls, carried forward and corrected:** NC-01 … NC-14
from 023-A.1 §12.4 unchanged; **NC-16** uses the discriminating vector (agi 255
vs 1, **blind** — correct 99, term-by-term 59); **NC-17** names `cmb_prod+0`
(`rng_v`), an actually-overlapping byte, not the free `cmb_prod+3`.

**Every control names its intended invariant failure and its unaffected
must-pass cases. No mutation is implemented.**

---

## 11. Consolidated Headquarters decision ledger

**Managerial recommendations adopted as proposed** (F03): attack power 16/16;
DEF ÷ 2; accuracy 90; agility ÷ 4; clamp 5–99; critical base 2; LCK ÷ 4; cap
25; ×3/2; defending ×1/2; back-row ×1/2 independently; minimum 1; maximum
9,999; no variation; no BLIND/elemental/status; magnitude-driven heal; no
revival; HP floor 1; MP floor 0; zero-cost ATTACK and DEFEND; nonzero costs
qualified by fixtures; no authored ability records. **Recorded as D1–D4, D6,
D7, D10, D12 — all now have a managerial recommendation and need only
ratification.**

| id | subject | recommendation | authority | status |
|---|---|---|---|---|
| D1–D4, D6, D7, D10, D12 | the mechanics above | **as recommended by the Milestone Manager** | Headquarters | **ready to ratify** |
| **D5a** | row initialization source | **compiled roster field**, §11.1 | Headquarters | open |
| D5b | `CB_F_SPARE` → `CB_F_ROW_BACK` | adopt | Headquarters | open |
| D8 | effective-statistic derivation | defer; `cb_e*` stays base | Headquarters | open |
| **D9** | scratch disposition | `tmp6`/`tmp7` + `cmb_prod+3` + `act_dmg_lo/hi` | Headquarters | **narrowed to three bytes** |
| ~~D11~~ | ITEM as a heal | **WITHDRAWN** | — | closed |
| **D13** | damage persistence | **no write-back in M2-F.3**; deferred dependency | Headquarters | **narrowed** |
| D14 | message wording, five strings | show magnitudes | **Executive** | open |
| D15 | KO presentation | defer — no KO pose exists | Executive | open |
| D16 | clear DEFEND in `do_init` too | **NOT recommended** — F03 forbids adding it as a precaution; expiry on cursor visit is retained | Headquarters | **closed as directed** |
| D17 | what an authentic attack demonstrates | **the message line**, §7.3 | Executive | **resolved by F04** |
| **D18** | fixed-bank allocation | **ceiling 83 → 88, draw 83, reserve 5 intact** | Headquarters | **blocking** |
| **D19** | diagnostic heal gesture | **`B held + START`**, magnitude 40, §7.4 | Headquarters + Executive | open |
| **D20** | round-parity docstring | amend the docstring, change no assertion | Headquarters | **NEW** |

### 11.1 D5a — the compiled roster field, assessed

| aspect | finding |
|---|---|
| **authored assignment** | one `row` per character in `assets/world/characters/`, values `front` / `back` |
| **storage** | **4 bytes** in the existing `chardef` table region (`WORLDRO2`, bank 63 tables) — or bank 6 if preferred. **No RAM** |
| **code** | `init_party` gains ~8 bytes: read the roster byte, OR `CB_F_ROW_BACK` into `cb_flags` |
| **compiler** | `validate_characters` gains a row field with a two-value domain, and **`validate_battle` gains the agreement check** — a back-row character must be authored at a back-row battle position, or the arithmetic and the screen disagree |
| **enemies** | always front row; `cb_initialize` already produces a clear flag |
| **risk** | the agreement check is **build-time**; without it the rows render one way and compute another, which is the M2-D enemy-silhouette failure in a new place |

---

## 12. Remaining uncertainties and dependencies

1. **Every cycle figure is analytical**, ±30%. The ~3,310 worst invocation is a
   prediction; the measured bank-5 maximum is 2,975.
2. **The water-vblank margin must be re-measured** after the 5-byte fixed-bank
   growth.
3. **The lifecycle model is a model.** 17 clean walkthroughs and 8
   discriminating controls establish internal consistency of the *proposal*,
   not of any implementation.
4. **The panel-refresh and write-back mechanisms are deferred**, and become
   required the moment enemy attacks or persistent healing are authorized.
5. **No clean build and no test execution was performed.** The inventory was
   *collected*, not run.
6. **`dmg_show` and `mark_draw`** remain untraced allocated presentation bytes.
7. **The diagnostic heal needs an injected HP deficit** to be non-vacuous, so
   its authentic half depends on an instrumented precondition.

---

## 13. Recommended architecture approval conditions

**Approve the architecture subject to all five:**

1. **D18 is granted** — fixed-bank ceiling 83 → 88, draw 83, the five-byte
   reserve retained. Nothing can be implemented without it.
2. **D1–D4, D6, D7, D10, D12 are ratified** as the Milestone Manager
   recommends, so the arithmetic has expected values to be qualified against.
3. **D5a is decided** — a compiled roster row field, with the build-time
   agreement check mandatory, or R08 is explicitly deferred.
4. **D19 is decided** — the diagnostic heal is approved as a diagnostic, or
   party-side HP change is explicitly out of M2-F.3 and the demonstration rests
   on the message line alone.
5. **Implementation proceeds in the order of 023-A §28**, with the dispatcher
   and the lifecycle **first** and the arithmetic second — because NC-20
   through NC-24 are lifecycle controls and all five reproduce defects that two
   prose reviews missed.

---

## 14. Assignment-boundary compliance declaration

**Performed:** read-only source inspection; read-only inventory **collection**
via unittest's loader, with no test executed; offline modelling and
calculation; evidence written outside the repository.

**Not performed:** no production modification, no prototype, no build, no test
execution, no allocation, no branch, no commit, no tag operation, **no fetch or
reference modification**, no integration, no publication. **The repository is
untouched — 0 changed paths, HEAD `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`.**

**Not claimed:** no independent repository inspection beyond the read-only
commands listed in 023-A.1 §13.1 (none re-run here); **no clean-build
reproducibility**; no production qualification. The 1,437 figure is a
*collection* result, not an execution result.

**Stopping**, as §12 directs. Not beginning 023-B, 023-C or production
implementation.

---

**023-A.2 — FOCUSED SUPPLEMENTARY ASSESSMENT. NO PRODUCTION CHANGE, NO
ALLOCATION TAKEN, NO REPOSITORY MODIFICATION.**
