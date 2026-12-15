# 023-A.1 — Core Action Resolution Architecture Reconciliation Supplement

**Assignment:** 023-A.1 · **Parent:** 023-A · **Stage:** M2-F.3
**Authorization:** supplementary read-only assessment · **Production implementation:** NOT AUTHORIZED
**Returned to:** M2-F.3 Milestone Manager · **Prepared:** 2026-12-15

Supplements `023A_CORE_ACTION_RESOLUTION_ASSESSMENT.md`. Section references
prefixed **023-A §** refer to that report. Evidence package:
`/local/home/paulcoh/workplace/023a1-evidence/`.

> **Six of the ten findings are errors in 023-A, not clarifications of it.**
> ARC-002 was a self-contradiction inside one report, ARC-003 was a factual
> error about the generator, ARC-004's proposal failed the requirement it was
> written to satisfy, and ARC-001, ARC-008 and ARC-009 each rested on an
> assertion I did not check. Each is withdrawn explicitly below rather than
> quietly restated.

---

## 1. Disposition of ARC-001 … ARC-010

| id | subject | disposition |
|---|---|---|
| ARC-001 | resolver dispatch | **023-A WRONG — WITHDRAWN.** Bank 5 is *not* entered during ACTIVE. Fixed-bank change required; **12–16 bytes requested** (§3) |
| ARC-002 | action ownership | **023-A SELF-CONTRADICTORY — RESOLVED.** Retirement moves to bank 5; bank 4 publishes a completion *witness* only (§4) |
| ARC-003 | RNG continuation | **023-A FACTUALLY WRONG — CORRECTED.** Every rejected draw **advances the generator state**. §14.5's vector **withdrawn and replaced** (§5) |
| ARC-004 | defending lifecycle | **023-A WRONG — CORRECTED.** `found:` is unreachable by a skipped combatant, which is the case R21 exists for (§6) |
| ARC-005 | HP/MP authority | **023-A UNSUPPORTED — CORRECTED.** Queue cost derived at **112 bytes (refused)**, not 48; `party_put` **is** callable (§7) |
| ARC-006 | healing boundary | **023-A OVERSTEPPED — WITHDRAWN.** ITEM is no longer assumed; magnitude-driven primitive proposed (§8) |
| ARC-007 | row state | **INCOMPLETE — COMPLETED.** No authoritative row source exists; decision submitted (§9) |
| ARC-008 | resources / execution | **023-A WRONG on both counts — CORRECTED.** Two safe scratch bytes, not eight; worst case **3,310**, not 3,970 (§10) |
| ARC-009 | regression | **023-A WRONG — WITHDRAWN.** **No permanent party byte changes in authorized scope**; my proposed replacement was unnecessary (§11) |
| ARC-010 | matrices | **CORRECTED.** NC-16's vector was non-discriminating; NC-17 named a free byte (§12) |

---

## 2. Revised authoritative lifecycle

```
 bank 63  battle_frame                     (fixed, battle_entry.s:424)
    │  far call 1 ─────────────────────► bank 4  bt_update
    │                                      ├ cb_sync_actor   (ownership gate)
    │                                      ├ bt_input        (SELECT/TARGET)
    │                                      │    A in TARGET -> PUBLISH REQUEST:
    │                                      │      act_kind, act_target,
    │                                      │      act_stage := REQ_PENDING
    │                                      ├ bt_anim_tick    (playback)
    │                                      │    timer 0 -> anm_subject := act_actor
    │                                      └ bt_compose      (OAM)
    │
    │  ── THE REVISED CONDITION, §3 ──
    │  enter bank 5 when   stage < ACTIVE          (inherited: scheduling)
    │                 OR   act_stage != IDLE       (NEW: resolution pending)
    │
    └─ far call 2 ─────────────────────► bank 5  cb_entry, Y = service
                                           Y=0  initialize   (inherited)
                                           Y=1  cb_schedule  (inherited)
                                           Y=2  cb_resolve   (NEW)
                                                 ├ VALIDATE   (pre-commit)
                                                 ├ COMMIT + COST
                                                 ├ SAMPLE     (resumable)
                                                 ├ CALCULATE
                                                 ├ APPLY + KO
                                                 ├ advance act_hit_idx
                                                 └ RESOLUTION-READY
                                                     act_stage := READY
                                                     (presentation may play)
                                           then, on a later iteration:
                                                 RETIREMENT
                                                   witness matches ->
                                                   clear latches,
                                                   act_stage := IDLE,
                                                   jsr complete_turn
```

**Two far calls per video frame, unchanged.** The frame already pays two when
the scheduler runs (`battle_frame` calls `bt_update` then conditionally
`cb_entry`). The revision changes *when* the second call happens, not how many
there are. **Maximum far calls per frame remains 2** and nesting remains zero.

**One scene call per logical iteration is preserved**: `cb_entry` is entered at
most once per iteration, and `cb_resolve` is one of its services, not a third
call.

---

## 3. ARC-001 — legal resolver dispatch

### 3.1 What 023-A got wrong

023-A §17.2 claimed **"fixed bank 63: 0 B — no new dispatch, `battle_frame`
already far-calls bank 5"**. That is false. `battle_entry.s:433-447`:

```asm
        lda cb_turn
        cmp #CB_STAGE_ACTIVE
        bcs no_sched            ; stage >= $40: BANK 5 IS NOT ENTERED
        ldy #1
        jmp battle_init_combat
no_sched:
        rts
```

**During ACTIVE — which is exactly when a confirmed action resolves — bank 5 is
not entered at all.** A resolver placed there could never run.

**This hazard has already been hit once in this project**, and the source says
so (`combat_sched.s:118-124`):

> "**SERVICE 1 IS THE SCHEDULER ALONE, AND THE FIRST VERSION PUT THE
> PRESENTATION HERE TOO.** That was wrong in a way only the integrated build
> could show: `battle_frame`'s conditional dispatch skips bank 5 entirely when
> `cb_turn >= $40`, which is PRECISELY when the presentation has work to do …
> Measured: 200 battle frames, `cb_turn` reaching $41 and staying there."

The 022-E fix was to move that work to bank 4. **A resolver cannot take that
escape**, because R25 forbids bank 4 writing any `cb_*` field. So the
dispatcher must change.

### 3.2 Source-referenced pseudocode

```
;; ---- bank 4, battle.s: INPUT REQUEST PUBLICATION -------------------------
;; replaces bt_demo_dispatch (battle.s:1949); publishes, resolves nothing
bt_request_action:
        lda act_committed              ; cbv_base+200
        bne ignore                     ; an action is already in flight
        ldx bt_actor
        stx_implied act_actor          ; (already published by do_select)
        lda bt_cmd      -> act_kind    ; cbv_base+190
        lda bt_target   -> act_target  ; cbv_base+189
        lda #ACT_STAGE_REQ
        sta act_stage                  ; cbv_base+191  <- THE REQUEST
        jmp bt_begin_anim              ; playback starts immediately
ignore: rts

;; ---- bank 63, battle_entry.s: DISPATCHER SELECTION ----------------------
;; battle_frame, replacing lines 441-447
        lda cb_turn
        cmp #CB_STAGE_ACTIVE
        bcc enter5                     ; inherited: a scheduling stage
        lda act_stage                  ; NEW: resolution pending?
        beq no_sched                   ;   ACT_STAGE_IDLE = 0 -> nothing
enter5: ldy #2                         ; NEW: service 2 when ACTIVE,
        lda cb_turn                    ;      service 1 otherwise
        cmp #CB_STAGE_ACTIVE
        bcs :+
        ldy #1
:       jmp battle_init_combat         ; THE SAME trampoline, tail-called
no_sched:
        rts

;; ---- bank 5, a new combat_resolve.s: VALIDATION AND COMMITMENT ----------
cb_resolve:
        lda act_stage
        cmp #ACT_STAGE_REQ
        bne not_request
        ;; -- PRE-COMMIT VALIDATION: nothing has been written yet --
        jsr validate_actor             ; present, alive, == act_actor
        bcc reject
        jsr validate_target            ; present (+alive unless targets_ko)
        bcc reject
        jsr validate_cost              ; affordability, HP floor 1
        bcc reject
        ;; -- COMMITMENT, one code path, no interruption --
        lda #1
        sta act_committed
        jsr build_tseq                 ; act_tseq, act_hits
        jsr pay_cost                   ; and sta act_cost_paid IN THE SAME PATH
        lda #0
        sta act_hit_idx
        lda #ACT_STAGE_ENTRY
        sta act_stage
        rts                            ; <- the iteration ends here
reject: lda #ACT_STAGE_IDLE
        sta act_stage                  ; refuse; nothing written; no turn used
        rts

not_request:
        cmp #ACT_STAGE_ENTRY
        beq do_entry
        cmp #ACT_STAGE_ACC             ; a SUSPENDED accuracy sample
        beq resume_acc
        cmp #ACT_STAGE_CRIT            ; a SUSPENDED critical sample
        beq resume_crit
        cmp #ACT_STAGE_READY
        beq try_retire
        rts

;; ---- SUSPENDED RNG CONTINUATION ----------------------------------------
do_entry:
        lda act_flags
        and #<~AF_PER_ENTRY_MASK       ; clear bits 0-4 (addendum 1.3)
        sta act_flags
        lda #0
        sta act_entry_done
        sta act_sec_done
        lda #ACT_STAGE_ACC
        sta act_stage
        ;; fall through
resume_acc:
        jsr accuracy_chance            ; -> A, clamped AFTER all terms
        sta_implied chance_in_act_dmg_lo   ; survives suspension; see 10.3
        lda #100
        jsr range_reject               ; combat_sched.s:671
        bcc suspend                    ; C clear: BUDGET EXHAUSTED, resume
        cmp_implied chance
        bcc landed
        lda act_flags
        ora #AF_MISSED                 ; bit 0
        sta act_flags
        jmp calculated                 ; NO CRITICAL DRAW (addendum 2.1)
landed: lda #ACT_STAGE_CRIT
        sta act_stage
resume_crit:
        jsr critical_chance
        lda #100
        jsr range_reject
        bcc suspend
        ;; ... sets AF_CRITICAL (bit 1) when below the chance
calculated:
        jsr damage_pipeline            ; -> act_dmg_lo/hi
        ;; ---- GAMEPLAY APPLICATION, guarded ----
        lda act_entry_done
        bne applied
        jsr apply_hp                   ; cb_hp_lo/hi, saturating
        jsr ko_check                   ; clears CB_F_ALIVE in the SAME path
        lda #1
        sta act_entry_done
applied:
        inc act_hit_idx
        lda act_hit_idx
        cmp act_hits
        bcc next_entry_later           ; one entry per logical iteration
        ;; ---- RESOLUTION-READY PUBLICATION ----
        lda #ACT_STAGE_READY
        sta act_stage
        rts
next_entry_later:
        lda #ACT_STAGE_ENTRY
        sta act_stage
suspend:
        rts                            ; act_stage holds the position

;; ---- bank 4, battle.s: PRESENTATION PLAYBACK and COMPLETION ------------
;; bt_anim_tick's done branch (battle.s:2059-2096), UNCHANGED except that it
;; no longer clears any latch.  It publishes the witness and releases:
        lda act_actor
        sta anm_subject                ; THE CLAIM -- bank 4's whole authority
        lda cb_turn
        and #CB_CURSOR_MASK
        ora #CB_STAGE_SELECT
        sta cb_turn

;; ---- bank 5: COMPLETION ACCEPTANCE and ACTION-STATE RETIREMENT ---------
try_retire:
        lda act_actor
        cmp #CB_EMPTY
        beq no_retire
        cmp anm_subject                ; THE WITNESS -- stale is rejected
        bne no_retire                  ;   "never migrate" (combat_sched.s:384)
        ;; the presentation has finished THIS action for THIS actor
        lda #0
        sta act_committed              ; <- RETIREMENT IS BANK 5's
        sta act_cost_paid
        sta act_entry_done
        sta act_res_done
        sta act_sec_done
        sta act_hit_idx
        lda #ACT_STAGE_IDLE
        sta act_stage
        jmp complete_turn              ; inherited, combat_sched.s:379
no_retire:
        rts
```

### 3.3 Fixed-bank request — **the minimum is 12–16 bytes**

Zero fixed-bank growth **cannot** be supported, and 023-A's assertion that it
could is withdrawn.

| change | bytes |
|---|--:|
| `lda act_stage` / `beq no_sched` — the pending-resolution condition | 5 |
| `ldy #2` / re-test / `ldy #1` — the service selector | **7–11** |
| **total requested** | **12–16** |

**Fixed-bank position:** 78 of 83 authorised, **5 protected bytes unspent**.
A 12–16 byte request therefore **exceeds the remaining authorisation by 7–11
bytes** and requires a new allocation, not a draw on the protected five.

**One cheaper variant exists and is offered for disposition.** `cb_entry`
already dispatches on Y and the stage is readable *inside* bank 5, so the
service selector can be collapsed: always pass `ldy #1`, and let `cb_schedule`
itself branch to `cb_resolve` when the stage is ACTIVE. That removes the 7–11
selector bytes, leaving **5 fixed-bank bytes — exactly the protected
remainder**. It costs ~8 bytes of bank 5 and makes `cb_schedule` the single
combat entry. **Recommended**, subject to Headquarters deciding whether to
spend the protected five.

> **The 023-A statement that an existing far call is sufficient is withdrawn.**
> It was an unsupported assertion of precisely the kind §3 of this assignment
> forbids, and the dispatcher's own source comment records the measured failure
> it would have reproduced.

---

## 4. ARC-002 — authoritative action ownership

### 4.1 The contradiction, stated plainly

023-A §7 placed latch clearing in **COMPLETED (bank 4)**; 023-A §7.3 then
asserted "**R25 forbids the presentation touching any latch**". Both are in one
report. R25 (addendum §1.9) is explicit — the presentation may never "clear
`act_cost_paid`, `act_committed`, `act_entry_done`, `act_res_done`,
`act_sec_done`, or advance `act_hit_idx`" — and "**the latches are cleared only
at TURN COMPLETE, which is in the turn machine and not in the presentation**".

**Resolution: the Milestone Manager's model is adopted.** Bank 5 owns
commitment, application **and retirement**. Bank 4 owns input collection and
**publishes a completion witness** — it writes `anm_subject` and the stage
nibble, which is exactly the authority it already has (`battle.s:2081-2085`:
"Bank 4's entire authority here is the claim and the stage nibble").

### 4.2 Reader / writer reconciliation

| field | readers | writers | owner under the revised model |
|---|---|---|---|
| `act_stage` | bank 63 dispatcher (test only), bank 5 | bank 4 (**request only**: IDLE → REQ), bank 5 (all other transitions) | **shared, one direction each** |
| `act_committed` | bank 4 (**read only**, to refuse new input), bank 5 | **bank 5 only** | **bank 5** |
| `act_cost_paid` | bank 5 | **bank 5 only** | **bank 5** |
| `act_entry_done` | bank 5 | **bank 5 only** | **bank 5** |
| `act_res_done` | bank 5 | **bank 5 only** | **bank 5** (inert in scope) |
| `act_sec_done` | bank 5 | **bank 5 only** | **bank 5** (inert in scope) |
| `act_actor` | bank 4 (`cb_sync_actor`, `bt_anim_tick`), bank 5 | **bank 5 only** (`do_select`, `complete_turn`, `cb_recompose`) | **bank 5** |
| `anm_subject` | bank 5 (`complete_turn`) | **bank 4** (`battle.s:2087`), bank 5 (`do_select` enemy placeholder, `cb_recompose`) | **bank 4 publishes, bank 5 consumes** |
| `cb_turn` | bank 63, bank 4, bank 5 | bank 4 **stage nibble only**; bank 5 cursor and stage | **bank 5 owns the cursor** |

**`act_stage` is the only field both banks write, and the directions are
disjoint:** bank 4 may write exactly one value (`ACT_STAGE_REQ`) and only from
`ACT_STAGE_IDLE`; every other transition is bank 5's. A host assertion can pin
that `battle.s` contains exactly one `sta act_stage`.

### 4.3 The eleven boundaries

| boundary | owner | contract |
|---|---|---|
| **request freshness** | bank 4 | a request is fresh iff `act_committed == 0` **and** `act_stage == IDLE` **and** `cb_sync_actor` returned C set |
| **duplicate request rejection** | bank 4 | `act_committed != 0` ⇒ ignore. Also the inherited P03 edge-consume: one logical iteration consumes at most one edge |
| **validation failure** | bank 5 | `act_stage := IDLE`, **nothing written, no cost, no turn consumed** — pre-commit |
| **commitment** | bank 5 | `act_committed := 1`, `act_tseq` built, `act_hits` set, `act_flags` b5/b6 set. Not interruptible |
| **cost** | bank 5 | deducted in the same code path as `act_cost_paid := 1`, tested first. Once per action |
| **gameplay application** | bank 5 | `cb_hp_*` written iff `act_entry_done == 0`, then set. Per entry |
| **resolution-ready** | bank 5 | `act_stage := READY` after `act_hit_idx >= act_hits` |
| **completion publication** | **bank 4** | `anm_subject := act_actor` at the real animation boundary; **no latch touched** |
| **completion acceptance** | bank 5 | `act_actor == anm_subject` **and** `CB_F_ACTED` clear |
| **retirement** | bank 5 | clear all five latches + `act_hit_idx`, `act_stage := IDLE`, then `complete_turn` |
| **exceptional invalidation** | bank 5 | `cb_recompose` clears the latches, `act_stage`, `act_hit_idx` and `anm_subject` |

### 4.4 State-reset matrix

| field | battle entry | formation replacement | environment only | round boundary | turn start | entry start | retirement | battle exit |
|---|---|---|---|---|---|---|---|---|
| `act_stage` | IDLE | **IDLE** | — | — | — | per §3.2 | **IDLE** | overlay reclaimed |
| `act_committed` | 0 | **0** | — | — | — | — | **0** | " |
| `act_cost_paid` | 0 | **0** | — | — | — | — | **0** | " |
| `act_entry_done` | 0 | **0** | — | — | — | **0** | 0 | " |
| `act_sec_done` | 0 | **0** | — | — | — | **0** | 0 | " |
| `act_res_done` | 0 | **0** | — | — | — | — | **0** | " |
| `act_hit_idx` | 0 | **0** | — | — | — | +1 at close | **0** | " |
| `act_flags` b0–4 | 0 | 0 | — | — | — | **0** | — | " |
| `act_flags` b5–6 | 0 | 0 | — | — | — | — | **0** | " |
| `act_actor` | `$FF` | **`$FF`** | — | `$FF` | published | — | `$FF` | " |
| `anm_subject` | `$FF` | **`$FF`** | — | `$FF` | `$FF` | — | `$FF` | " |
| `CB_F_ACTED` | 0 | 0 | — | **0 (all)** | — | — | **set** | " |
| `CB_F_DEFEND` | 0 | 0 | — | *see §6* | *cleared on visit* | — | — | " |

Bold = a write this proposal adds. **Every one is inside `cb_recompose` or
`cb_resolve`, both in bank 5.**

### 4.5 Why duplicates cannot occur

1. **Repeated actor identity.** `complete_turn` requires `act_actor ==
   anm_subject` **and** `CB_F_ACTED` clear. A second retirement for the same
   actor finds ACTED set and returns C clear. Actor identity alone is never
   sufficient and is never used alone.
2. **A stale request.** `cb_recompose` sets `act_actor := $FF` and
   `anm_subject := $FF`; retirement's first test is `act_actor == CB_EMPTY`,
   so a request that survived a recomposition cannot retire. And `act_stage`
   is reset to IDLE in the same routine, so it cannot resume either.
3. **Replayed presentation.** Bank 4 writes no latch. A presentation re-entered
   for the same entry re-reads `act_dmg_lo/hi` (per-entry transient, idempotent
   to recompute) and finds `act_entry_done` set, so `apply_hp` is skipped. The
   *only* code that clears the latches is `try_retire`, which runs once because
   its own first action is to set `act_stage := IDLE`.
4. **Two resolver invocations in one video frame.** The battle loop can
   complete more than one logical iteration per frame (measured; `battle.s`'s
   P03 note). Each invocation advances `act_stage` by one position and the
   guards are tested on entry, so two invocations perform two *different*
   steps, never the same one twice.

---

## 5. ARC-003 — RNG continuation contract, corrected

### 5.1 The factual error, withdrawn

023-A §14.4 stated the suspended slice "consumed **no** state" and §14.3
implied the same. **That is wrong.** `range_reject` (`combat_sched.s:700-712`):

```asm
        ldy #RNG_RETRY_BUDGET
retry:  jsr xorshift32_c        ; <- ADVANCES rng_state ON EVERY ITERATION
        cmp rng_thr
        bcc accept
        dey
        bne retry
        clc                     ; budget exhausted
        rts
```

Every retry calls the generator. The source's own wording is precise and mine
was not: "Resuming later is unbiased because **the generator state advanced and
nothing was discarded**" — the state *advances*; no *sample* is discarded.

### 5.2 The six distinct things, now separated

| concept | definition | counted by |
|---|---|---|
| **raw generator advancement** | one `xorshift32_c` call: `x ^= x<<8; x ^= x>>9; x ^= x<<23`. **Always irreversible** | nothing |
| **rejected raw draw** | a raw byte ≥ threshold. **The state has advanced**; the byte is not reused | nothing |
| **completed logical sample** | an accepted byte reduced into range | **`rng_calls` += 1** |
| **retry-budget exhaustion** | 4 consecutive rejections | nothing; C clear |
| **suspended logical sampling** | the caller observed C clear and must treat it as *no sample yet* | nothing |
| **continuation** | a later invocation re-calls `range_reject` for the same logical sample | the eventual acceptance counts **once** |

**Unbiasedness survives because rejection is memoryless**: each raw byte is
independent, so resuming after any number of rejections draws from the same
distribution. What is *not* preserved is absolute generator state — and a test
must never assert one.

### 5.3 Exact recovered semantics

| property | value | source |
|---|---|---|
| transition | `x ^= x<<8; x ^= x>>9; x ^= x<<23`, 32-bit | `combat_sched.s:582-643`, transcribed instruction by instruction |
| byte order | **little-endian**; `rng_state+0` is the LSB | step 1 XORs `s1^=s0, s2^=s1, s3^=s2` |
| extracted byte | `lda rng_state + 0` — **the LSB after the transition** | `:641` |
| power-of-two bounds | n ∈ {2,4,8,16,32,64,128}: **mask, unconditional accept, no retry possible** | `:679-686` |
| threshold | `256 − (256 mod n)`, computed in 8 bits as `0 − ((0−n) mod n)` | `:688-699` |
| n = 100 | **threshold 200**, P(accept) 0.78125, P(4 rejections) **0.002290** | derived |
| reduction | bounded subtract-shift ladder, ≤ 8 iterations | `reduce`, `:718-744` |
| retry budget | **4** | `RNG_RETRY_BUDGET`, `:59` |
| accounting | `inc rng_calls` past the acceptance branch only | `:269`, `:280` |

**The ladder was cross-checked against modulo over all 32,512 `(v, n)` pairs
the engine can present — 0 disagreements** (`rng_model.py`). That check exists
because this project has already shipped a case where "a model and an
implementation agree only when something checks" (`combat_sched.s:652-662`).

### 5.4 Reference vectors

**023-A §14.5's single vector is WITHDRAWN** — it was unsubstantiated and its
state value was wrong. Replaced by eight complete vectors in
`023a1-evidence/R03_rng_vectors.txt`, each reporting the initial state, every
intermediate state, the extracted byte, the verdict, the accepted sample and
the counter delta. Summary:

| vector | from state | raw draws | outcome | `rng_calls` |
|---|---|--:|---|--:|
| **V-A** ordinary hit | `$2C9EA17B` (the seed) | 1 + 1 | accuracy **50** → hit; critical **63** → ordinary | **+2** |
| **V-B** ordinary miss | `$002C823F` | 1 | accuracy **97** ≥ 90 → **MISS; critical not drawn** | **+1** |
| **V-C** critical hit | `$CB31B8E0` | 1 + 1 | accuracy **76** → hit; critical **0** < 9 → **CRITICAL** | **+2** |
| **V-D** reject then accept | `$8047B039` | **2** | `$FD`=253 rejected, `$BA`=186 accepted → **86** | **+1** |
| **V-E** four rejections | `$5EF4E33C` | **4** | 211, 208, 254, 201 all ≥ 200 → **SUSPENDED** | **+0** |
| **V-F** continuation | `$C1A6F5C9` (what V-E left) | 1 | `$57`=87 accepted → **87** | **+1** |
| **V-G** suspend during critical | — | 1 then 4 then 1 | accuracy completes (**+1**), critical suspends (**+0**), then resumes (**+1**) | **+2** total |
| **V-H** counter wrap | — | — | 254 → 255 → **0** → 1; `inc` wraps with no saturation | — |

**Per-invocation bound vs total across resumptions** — the distinction ARC-003
asks for:

| | bound |
|---|--:|
| raw draws per `range_reject` call | **4** |
| raw draws per logical sample, worst observed across resumptions (V-E + V-F) | **5** |
| raw draws per logical sample, unbounded in principle | each resumption may itself exhaust |
| **`rng_calls` per completed logical sample, however many resumptions** | **exactly 1** |

**V-G is the one that constrains the design.** Accuracy completes, critical
suspends, and the entry is *half-sampled*. Resuming must not redraw accuracy —
so a resumable entry needs a **sub-entry position**, and `act_stage` is the
already-allocated field that holds it (§3.2's `ACT_STAGE_ACC` / `ACT_STAGE_CRIT`).

---

## 6. ARC-004 — defending lifecycle, corrected

### 6.1 Why 023-A's site is wrong

023-A §11 proposed clearing `CB_F_DEFEND` in `do_select`'s `found:` path.
`do_select` (`combat_sched.s:337-346`):

```asm
loop:   lda cb_order, y
        cmp #CB_MAX
        bcs round_done
        tax
        sty tmp0
        jsr schedulable         ; <- the filter
        ldy tmp0
        bcs found
        iny                     ; skip an unavailable entry
        jmp loop
found:  iny
```

**`found:` is reached only when `schedulable` returns C set.** `schedulable`
(`:446-459`) refuses a combatant that is not LIVE, not ALIVE, FLED, **ACTED**,
or **REVIVED**. So a defending combatant that is knocked out, has fled, has
already acted, or was revived this round is **skipped at `iny` and never
reaches `found:`**.

> **R21 is "cleared when the actor's turn is REACHED in `cb_order`, **acted on
> or not**", and 023-A's site fails in exactly the cases the words "or not"
> exist for.** The proposal satisfied the requirement only for combatants that
> were going to act anyway.

### 6.2 Corrected proposal

Clear at the point the cursor **visits** an order entry — after `tax`, before
`jsr schedulable` — so both the skip path and the found path pass through it:

```asm
        tax
        lda cb_flags, x         ; +3 instructions, 8 bytes of BANK 5
        and #<~CB_F_DEFEND
        sta cb_flags, x
        sty tmp0
        jsr schedulable
```

Safe because `schedulable` reads LIVE/ALIVE/FLED/ACTED/REVIVED and **never
reads DEFEND**, so clearing it first cannot change the scheduling decision.

**Zero RAM. 8 bytes of bank 5. No fixed-bank cost.**

### 6.3 Full semantics

| event | behaviour |
|---|---|
| **activation** | **moved to bank 5** per ARC-004's instruction: the DEFEND command publishes a request (`act_kind = DEFEND`) and `cb_resolve` sets `cb_flags[act_actor] |= CB_F_DEFEND` at COMMIT. Bank 4 no longer writes a `cb_*` field, which is what R25 requires |
| **initialization** | `cb_initialize` writes `cb_flags` wholesale (`combat.s:440`, `:326`), so DEFEND is clear at entry and at every formation replacement **by construction** |
| **expiration** | on cursor visit, §6.2 |
| **knockout** | KO clears ALIVE; a KO'd combatant's DEFEND is never read again and need not be cleared. It *is* cleared anyway on the next visit |
| **invalidation** | formation replacement rewrites `cb_flags`; environment-only maintenance writes nothing and **preserves DEFEND**, which is correct |
| **battle exit** | overlay reclaimed; no persistence |

**One residual case, reported rather than fixed:** if a round ends before a
defending combatant's turn is reached — `both_sides_live` failing at the next
`do_init`, or an invalid order entry ending the order early — DEFEND survives
into the next round, because `do_init` clears ACTED but not DEFEND. It will
then be cleared on the next visit. **A defending combatant can therefore hold
mitigation across a round boundary in the safe-hold case.** Clearing DEFEND in
`do_init` as well would cost 10 more bytes and is offered for disposition
(**D16**).

### 6.4 Qualifying mitigation without enemy AI

Functional enemy attacks are excluded, so **no authorized gameplay path deals
damage to a defending combatant.** The deterministic fixture mechanism:

> **Inject the request, not the attacker.** Set `act_actor` to an enemy slot,
> `act_kind = ATTACK`, `act_target` to a defending party slot, and
> `act_stage = ACT_STAGE_REQ`, then run one logical iteration. `cb_resolve`
> validates and resolves the action exactly as it would for a party actor —
> **the resolver is side-agnostic by construction**, because it reads
> `cb_eatk`/`cb_edef` through the slot index and never tests `CB_F_ENEMY`.

This introduces **no enemy AI** (nothing *chooses* the action), **no new
production behaviour** (the path is the ordinary one), and **no new state**
(all four fields already exist). It is **instrumented** evidence and must be
reported as such; the mitigation arithmetic itself is additionally covered by
offline vectors (§9.2).

---

## 7. ARC-005 — HP and MP authority

### 7.1 The three alternatives

| | **A** battle-local + exit write-back | **B** immediate write-through | **C** battle-local + per-change panel refresh |
|---|---|---|---|
| authoritative HP, party | `cb_hp_*` in battle; `pty_hp_*` after | **`pty_hp_*` always** | `cb_hp_*` in battle; `pty_hp_*` after |
| authoritative HP, enemy | `cb_hp_*` | `cb_hp_*` | `cb_hp_*` |
| authoritative MP | `pty_mp_*` — **no `cb_mp` exists and none may be added** | `pty_mp_*` | `pty_mp_*` |
| max HP, party | `pty_hpmax_lo/hi` | " | " |
| max HP, enemy | `bt_edef_hp_lo/hi`, bank 6 window B | " | " |
| max MP | `pty_mpmax_lo/hi` | " | " |
| authorized writers | bank 5 only | bank 5 only | bank 5 only |
| synchronization | **once, at exit** | every application | every application → `cb_hp_*`; panel refreshed from `cb_hp_*` |
| accessor requirement | `party_put` ×1 per changed member | `party_put` per hit | none for HP |
| formation replacement | enemy slots reset; party untouched | same | same |
| environment maintenance | writes nothing | writes nothing | writes nothing |
| exit / save | one write-back, then the save path sees it | already written | one write-back |
| **in-battle panel** | **DOES NOT UPDATE** — the panel reads `pty_*` | updates | updates |
| regression | `test_a_whole_battle_writes_no_persistent_party_byte` **passes** (no action in that scenario) | **same** — see §11 | same |

### 7.2 `party_put` is callable — ARC-005's direct question

**Yes, with an ordinary `jsr`, no far call and no nesting.** `party.s` is in
segments `WORLD2`/`WORLDRO2` (`party.s:100,509`) = **fixed bank 63**, and the
link map places `party_get` at **`$EE47`**, inside the fixed `$C000-$FFFF`
region. Bank 5 executing in window A reaches `$EE47` directly; the mapper is
not touched and the far-call depth stays 1.

**ABI:** `A` = field id, `X` = slot, **`tmp4`/`tmp5`** = value, C clear on
success, **C set on refusal**, refusals counted in `pty_bad` (saturating).
`PF_HP` = 3, 16-bit, low first.

### 7.3 The derived queue cost — 023-A's figure was substituted and is wrong

023-A §19.2 used **48 bytes, "the measured names-redraw figure"**. ARC-005 is
right that equivalence was never established. Derived from
`world.inc:667-671` (`BT_PANEL_NAME_COL` 15, `NAME_MAX` 8, `HP_COL` 23,
`MP_COL` 27, `DIGITS` 4) with a byte run costing payload + `Q_CMD_HEADER`(4):

| write | queue bytes |
|---|--:|
| name field, 8 characters | 12 |
| HP field, 4 digits | **8** |
| MP field, 4 digits | 8 |
| **one member's whole row** | **28** |
| **all four members** | **112 — EXCEEDS 84, REFUSED WHOLE** |
| names only (`bt_names_draw`) | **48** ← *matches the recorded figure, so the derivation cross-checks* |
| menu column, 6 × (7+4) | **66** ← *matches `world.inc:588`* |
| message line | 30 |

> **A full status-panel refresh is unrepresentable.** `stream_queue_bytes`
> refuses a command whole, so it would simply not appear — the `wtext_clear`
> failure mode again.

**Refresh scheduling contract:**

1. **Refresh one field of one member — the HP field, 8 bytes.** That is the
   smallest write that shows a change and is the only granularity that fits
   alongside existing updates.
2. `bt_update` emits **at most one text update per frame**, inherited. An
   8-byte HP refresh coexists with the names redraw (**56** of 84) or the menu
   column (**74** of 84), but **not with both** (122).
3. A refresh is requested by a dirty flag in **three spare bits of
   `bt_flags`** — the mechanism `BT_F_REDRAW`/`BT_F_NEWFORM` already use — at
   **zero new RAM**, and is serviced after the inherited redraws, so no
   existing visual update is displaced.
4. **The panel is drawn whole per field**, which is what clears a stale digit
   when a value shrinks (the inherited right-alignment contract).

**This forces Alternative C or B, not A.** 023-A recommended A, which cannot
show a change during the battle. **Recommended: C** — battle-local authority
with the panel reading `cb_hp_*` for party slots during a battle, and a single
`party_put` write-back at exit. It gives in-battle visibility *and* persistence,
and keeps exactly one authoritative source at each moment.

### 7.4 What an authentic controller-driven attack can demonstrate

With enemies not attacking, a controller-driven party ATTACK can visibly show:

* the target enemy's HP falling — **only if an enemy HP readout exists, and
  none does.** The panel shows the **party**, not enemies.
* a **miss message** (D14), distinguishable from a hit message.
* the inherited playback, cursor and highlight behaviour, unchanged.
* **a knocked-out enemy**, if the enemy's tiles are cleared on KO — which is
  **new presentation work and is not authorized**.

> **This is the honest answer and it is uncomfortable: an authentic
> controller-driven physical attack is very nearly invisible.** The resolver's
> effect lands on `cb_hp_*` of an enemy, and nothing on screen reads it. The
> options are (i) accept instrumented-only evidence for damage, (ii) authorize a
> minimal enemy HP readout, or (iii) make **healing a party member** the
> controller-demonstrable path, since the party panel *does* show party HP.
> **(iii) requires no new presentation at all** and is why §8 matters more than
> it appears. Submitted as **D17**.

---

## 8. ARC-006 — healing and action-cost boundary

### 8.1 The ITEM assumption is withdrawn

023-A §10.1 recommended wiring healing to ITEM. **ARC-006 forbids assuming it
and the assumption is withdrawn.** ITEM is an inherited placeholder whose
production meaning is undecided; repurposing it is an Executive content
decision, not an engineering one.

### 8.2 The minimum core contract — a magnitude-driven primitive

> **Recommended: `cb_heal_hp(slot, magnitude16)` — the caller determines the
> magnitude.** The resolver provides saturation, eligibility and the
> KO-exclusion rule; it does **not** provide a formula.

```
cb_heal_hp(t, mag):
    require present(t)                     ; CB_F_LIVE
    require alive(t)                       ; CB_F_ALIVE -- never revives
    hp_max = (t < CB_ENEMY_BASE) ? pty_hpmax[t] : bt_edef_hp[cb_id[t]]
    hp     = min16(cb_hp[t] + mag, hp_max) ; saturating, R12
    cb_hp[t] = hp
```

**Why magnitude-driven rather than formula-driven:** the formula
`emag·power/16 + flat` needs `power` and `ability_flat`, which live in an
ability record that does not exist (D10) and whose constants are unratified
(D4). A primitive that takes a magnitude is **complete, qualifiable and
ratification-free**; the formula can be added above it later without changing
it. 023-A specified the formula and therefore could not be implemented without
D4 — the primitive can.

### 8.3 Boundary comparison, re-done

| | deterministic fixtures | **a separately approved diagnostic action** | existing command integration |
|---|---|---|---|
| controller-accessible | **no** | **yes** | yes |
| production meaning | none | **none — explicitly diagnostic** | changes a command |
| Executive disposition | not needed | **needed (scope)** | **needed (content)** |
| rots unnoticed? | **yes — the risk this project has hit repeatedly** | no | no |
| new ability tables | none | none | none |

> **Recommended: a separately approved diagnostic action**, in the same class
> as the three existing diagnostic transitions (`cb_diag_request` — START,
> SELECT, B+SELECT). It is controller-accessible, so authentic evidence is
> possible; it is unambiguously not production content; and the precedent and
> the enforcement point both already exist.

**Complete target-selection behaviour, if adopted:** the gesture is accepted
**only while `bt_phase == BT_PHASE_MENU`** (the matrix `cb_diag_request`
already enforces), targets **the acting party member only** (`act_actor`, which
is already validated to be a party slot by `cb_sync_actor`), applies a **fixed
magnitude**, and publishes a message. **No target cursor, no side toggle, no
submenu** — it is deliberately not an ability. It is distinguished from
production item functionality by having no ITEM command involvement, no
inventory, no consumption and a diagnostic-only gesture.

### 8.4 Cost representation without an ability catalog

| question | answer |
|---|---|
| how do cost values reach the resolver? | **as immediates in the resolver's own code, per `act_kind`.** ATTACK = 0/0; DEFEND = 0/0; the diagnostic heal = 0/0 |
| where would a catalog go? | bank 6 data, **D10, not requested** |
| is an affordability path still needed? | **yes** — it must exist and be qualified before any costing ability does. With all in-scope costs zero, it is qualified by **deterministic fixtures that inject a non-zero cost** |

> **All authorized M2-F.3 actions have zero cost.** The cost machinery is
> therefore implemented and **qualified by injection only**, which must be
> reported as instrumented evidence, not as gameplay behaviour.

### 8.5 Pre-commit rejection versus post-commit invalidation

| | pre-commit rejection | post-commit invalidation |
|---|---|---|
| when | VALIDATED, before any write | after `act_committed := 1` |
| causes | actor not alive/not the scheduled actor; target absent; target not alive (non-revival); cost unaffordable | target KO'd by an earlier entry; formation replacement; battle exit |
| cost | **not paid** | **paid, not refunded** |
| turn | **not consumed** | **consumed** |
| `act_flags` b2 | not set | **set** (fully negated) |
| state written | **none** | the entry resolves to magnitude 0 |
| `act_stage` | → IDLE | continues to READY |
| misses | n/a — a miss is post-commit | cost paid, turn consumed, no HP change |
| full-HP healing | n/a | cost paid, turn consumed, HP delta 0 |

---

## 9. ARC-007 — row-state contract

### 9.1 There is no authoritative row source

| needed | exists? |
|---|---|
| party row | **NO.** No `pty_row`, no `CB_F_ROW`. `PF_COUNT` = 17 and no field id is a row |
| enemy row | **NO.** `bt_edef_*` carries hp/att/def/agi/mag/res/luc/ai — no row |
| authored positions | The battle asset's **vertical stagger and horizontal offset** render the rows (`BATTLE_SCENE.md:325`), but they are **composition data, not a per-combatant field**, and nothing maps a position back to a row |
| default | undefined |

**`CB_F_SPARE` ($40, bit 6) is free** — declared at `world.inc:495`, with **no
consumer in `src/` or `tests/`** beyond the two places that merely list its
name (`test_host_world.py:7888`, `support.py:965`).

### 9.2 Proposed contract — and the decision it needs

| aspect | proposal |
|---|---|
| flag | `CB_F_ROW_BACK = CB_F_SPARE = $40`, renamed in place; the mask list in `world.inc` and the two mirrors in `tests/` change name only |
| **party row source** | **UNDECIDED — this is the decision.** Three candidates: (a) a new `PF_ROW` field id over an existing spare party byte; (b) derivation from the party slot index by a fixed convention; (c) a compiled per-character constant in the character roster |
| **enemy row source** | enemies have no row in the design — the melee modifier is a party-row rule. **Proposal: enemies are always front row** (flag clear), which `cb_initialize` already produces |
| default | flag **clear** = front row; a `$FF` power-on fill is corrected by `cb_initialize` writing `cb_flags` wholesale |
| relationship to authored positions | **advisory only.** The flag must agree with the artwork or the screen contradicts the arithmetic — a **build-time** check in `validate_battle`, not a runtime one |
| formation replacement | `cb_flags` rewritten wholesale ⇒ rows re-established from the source |
| environment maintenance | writes nothing ⇒ rows preserved |
| flag-mask changes | one constant renamed; **`CB_F_SPARE` must disappear from the mask list** or two names will denote one bit |
| existing consumers | **none** — the bit has no reader, so no compatibility risk |

> **An authoritative row source does not exist, so per ARC-007 the
> initialization decision is submitted to Headquarters as D5a.** Candidate (c),
> a compiled per-character row in the roster, is recommended: it costs **zero
> RAM** (ROM table), it is authored beside the artwork that renders it, and it
> makes the build-time agreement check natural. Candidate (b) is cheapest and
> is **not** recommended — a slot-index convention silently breaks when the
> party composition changes.

### 9.3 Independent row damage vectors

Full working in `023a1-evidence/R07_R08_ledgers.txt`. ATK 28, DEF 10, power 16:

| case | raw | −red | row | crit | defend | **final** |
|---|--:|--:|--:|--:|--:|--:|
| neither in the back row | 28 | 23 | 23 | — | — | **23** |
| **attacker** only back | 28 | 23 | **11** | — | — | **11** |
| **defender** only back | 28 | 23 | **11** | — | — | **11** |
| **both** back | 28 | 23 | **5** | — | — | **5** |
| both back + critical | 28 | 23 | 5 | **7** | — | **7** |
| both back + critical + defend | 28 | 23 | 5 | 7 | **3** | **3** |
| both back, **magic** (row ignored) | 28 | 23 | **23** | — | — | **23** |
| **minimum floor**: both back, ATK 14 vs DEF 26 | 14 | **1** | **0** | — | — | **1** |

**The last row is the minimum-damage case:** two halvings take a legitimate 1
to 0, and the minimum of 1 — applied **once, last** — restores it. A
per-stage *lower* clamp would also return 1 here, so this vector proves the
minimum works but **does not discriminate the clamp order**; §12 supplies a
vector that does.

---

## 10. ARC-008 — revised resource and execution ledger

### 10.1 Allocation and reuse requests

| resource | request | note |
|---|---|---|
| **bank 5 code** | **1,230–1,780 bytes** (1,562 → ~2,800–3,350 of 8,192) | includes the +8 defend-expiry and +8 dispatch-collapse variants |
| **bank 5 data** | **0** | no tables |
| **bank 4 code** | **30–50 bytes** | the request publication replacing `bt_demo_dispatch`'s body, and the panel dirty-bit service |
| **bank 4 data** | **0 or ≤16 bytes** | a miss message string, D14 |
| **bank 6** | **0** | no ability records (D10 not requested) |
| **fixed bank 63** | **5 bytes** (collapsed variant) or **12–16** (selector variant) | §3.3 — **exceeds the 5-byte protected remainder in the selector variant** |
| **scratch ownership** | **disposition, not allocation** — §10.2 | |
| **flag-bit reassignment** | `CB_F_SPARE` → `CB_F_ROW_BACK`, **1 bit, 0 bytes** | D5a |
| **existing action-field activation** | 19 fields, **0 bytes** | they are written today and read by nothing |
| **stack** | **+2 to +4 bytes** over the measured 23 | one extra `jsr` level in bank 5, plus `party_put`'s own frame at exit |
| **permanent RAM / ZP / overlay** | **0** | |

**Why the 23 recovered bank-4 bytes stay protected:** the bank-4 work is
30–50 bytes and bank 4 has **5,442 bytes free**. The recovered 23 are an
*authorisation* figure, not a capacity figure — bank 4's free space is 236×
larger than the request, so nothing in this proposal has any reason to reach
for them. A request that consumed them would be asking for authorisation it
does not need.

### 10.2 Scratch ownership — 023-A's recommendation was wrong

023-A §16.3 recommended "`tmp0`–`tmp7`". Measured from the sources:

| byte | owner | status |
|---|---|---|
| `tmp0`–`tmp3` | `xorshift32_c` shift temporaries (`:585-629`) | **DESTROYED BY EVERY RAW DRAW, including every rejected one** |
| `tmp4`, `tmp5` | `party_put`'s **value** pair (`party.s` ABI) | **DESTROYED BY A PARTY WRITE** |
| `tmp6`, `tmp7` | no combat consumer; `wtext` never touches `tmp7` | **SAFE across both** |
| `cmb_a+0…+5` | `sort_n/i/j/key`, `roll_slot/left` | scheduler, different stages — safe |
| `cmb_a+6`, `+7` | **`rng_n`, `rng_thr`** | **LIVE INSIDE `range_reject`** |
| `cmb_prod+0…+2` | **`rng_v`, `rng_m`, `rng_nm1`** | **LIVE INSIDE `reduce`** |
| `cmb_prod+3` | none found | **FREE** |

> **There are two safe scratch bytes, not eight.** `tmp6`, `tmp7` and
> `cmb_prod+3` — three in total, of which two survive a party write as well.

**Register clobber:** `xorshift32_c` destroys **X** (`ldx #7`) and returns the
raw byte in A; `range_reject` destroys **Y** (the retry counter) and X;
`party_put` takes A/X/`tmp4`/`tmp5` and returns C; `far_call` clobbers A and X
and **preserves Y and C**.

**Per-phase scratch accounting:**

| phase | needs | source |
|---|---|---|
| validation | 1 byte (slot) | X, no memory |
| accuracy chance | signed 16-bit accumulator | **`act_dmg_lo/hi`** — free at that point |
| **suspended sampling** | the chance must survive | **`act_dmg_lo/hi`**, overlay, persists |
| critical chance | 1 byte | `tmp6` |
| damage calculation | 16-bit product + 16-bit accumulator | `tmp6`/`tmp7` + **`act_dmg_lo/hi`** |
| HP/MP access | 16-bit operand | `tmp4`/`tmp5` (and they *are* `party_put`'s pair, which is why the write is last) |
| healing | magnitude 16-bit | `act_dmg_lo/hi` |
| party synchronization | `party_put`'s pair | `tmp4`/`tmp5` |
| **interrupt handling** | **none** — the NMI uses `nmi_tmp0`–`nmi_tmp3` exclusively (invariant 3) | no interaction |

> **No temporary survives a logical iteration.** Everything above is
> invocation-local. Any value that must cross a suspension lives in an `act_*`
> overlay field — which is why `act_dmg_lo/hi` carries the accuracy chance
> rather than a scratch byte, and why **023-A's W-A recommendation, taken
> literally, would have lost the chance on the first rejected draw.**

### 10.3 Corrected execution estimates

023-A §18.1 summed a 4-rejection suspension **and** a completion in one
invocation. **Those are mutually exclusive**: if `range_reject` returns C
clear, the invocation returns immediately. The figure of 3,970 is withdrawn.

| path | components | estimate |
|---|---|--:|
| **suspension** (accuracy exhausts) | validation 140 + 4 raw draws ~1,000 | **~1,140** |
| **worst completion** (both samples accept on the 4th draw) | validation 140 + **8 raw draws ~2,000** + damage 800 + apply 220 + overhead 150 | **~3,310** |
| ordinary completion (both accept first draw) | 140 + 500 + 800 + 220 + 150 | **~1,810** |
| retirement | witness test + 6 stores + `complete_turn` | **~120** |
| defend expiry (per visited entry) | 3 instructions | **~11** |
| panel HP refresh (bank 4) | 8 queue bytes + cursor + digits | **~330** |

**The worst single bank-5 invocation is ~3,310 cycles**, against a measured
maximum of 2,975 and 18,241 cycles of sampled active-frame margin. It raises
the bank-5 maximum by about 11%. **All analytical, ±30%, and a measurement
obligation.**

**Preserved:** two far calls per frame, depth 1, no mapper write outside the
trampoline, no NMI work added, no forced blanking, one scene call per logical
iteration. **The 109-cycle water margin must be re-measured** — bank 63 grows
by 5–16 bytes, which relocates fixed-bank code, which is the exact cause of the
last two-cycle shift.

---

## 11. ARC-009 — complete regression reconciliation

### 11.1 The premise 023-A got wrong

ARC-009 instructs: *"Do not assume a normal party attack changes permanent
party HP."* Following that through the authorized scope:

* a party ATTACK damages an **enemy** → `cb_hp_*`, overlay only;
* **functional enemy attacks are excluded** → no party member is ever damaged;
* all in-scope action costs are **zero** (§8.4) → no MP or HP is spent;
* the only in-scope mutation of party HP is **healing**, and only if §8.3's
  diagnostic action is approved.

> **Therefore, in authorized M2-F.3 scope, no permanent party byte changes
> unless healing is approved AND a write-back is adopted.** 023-A §20's
> proposed replacement for `test_a_dispatch_changes_no_party_state` is
> **withdrawn**: it assumed a party attack writes party HP, which is false.

### 11.2 Register — all 39 combat tests reviewed individually

Full enumeration with line numbers: `023a1-evidence/R09_test_inventory.txt`.
**35 of 39 are unaffected.** The four that need anything:

| # | test identity | original obligation | original assertion | authorized conflict | proposed replacement | preserved obligation | discriminating evidence |
|--:|---|---|---|---|---|---|---|
| 1 | `EmulatedCombatPartyPersistence.test_a_whole_battle_writes_no_persistent_party_byte` (`:1087`) | entry + formation change + environment change + exit write no persistent party byte | `diff == []` over the party snapshot | **NONE for the scenario as written** — it resolves no action. Conflicts **only** if healing + write-back are both approved | **NO CHANGE.** Add a *new* test `test_a_resolved_heal_writes_back_exactly_one_member` asserting the write-back touches **only** that member's `PF_HP` pair | the existing scenario still proves a non-resolving battle writes nothing | a write-back on a battle with no action fails the existing test |
| 2 | `EmulatedCombatPartyPersistence.test_mp_is_untouched_and_the_model_has_no_mp_field` (`:1102`) | no `cb_mp*` symbol exists; persistent MP unchanged | `assertNotIn` on four symbols + MP equality | **NONE** — the resolver adds no `cb_mp*` and spends no MP in scope | **NO CHANGE** | the model declares HP and no MP | a mirrored MP field fails on the symbol half |
| 3 | `EmulatedCombatInitialization.test_no_action_is_in_flight_and_the_slot_fields_are_the_sentinel` (`:468`) | at entry, no action is in flight | the `act_*` fields hold their sentinels | **NONE** — asserted at entry, where the resolver is idle | **NO CHANGE.** Add `test_the_action_fields_return_to_the_sentinel_after_retirement` | the entry contract | a resolver that leaves a latch set after retirement fails the new test |
| 4 | `EmulatedCombatRngAccounting` (`:1309`, `:1323`) | `rng_calls` counts completed logical samples | entry samples each eligible combatant twice; a completed round leaves a whole number of pairs | **EXTENDS** — an action adds 1 or 2 | **NO CHANGE to either.** Add the exact cases of §11.3 rather than replacing the class | two draws per combatant at round init; whole pairs per round | a rejected-draw increment fails the pair-parity test |

**`EmulatedCombatSparseAndIncapacitated.test_a_member_at_zero_hp_enters_incapacitated` (`:1203`)** is unaffected and becomes **load-bearing**: it already establishes the KO representation (`CB_F_LIVE` without `CB_F_ALIVE`) the resolver must produce.

### 11.3 Exact RNG-accounting cases to ADD (not replace)

| new case | expected `rng_calls` delta |
|---|--:|
| one attack that hits, no critical | **+2** |
| one attack that hits and criticals | **+2** |
| one attack that misses | **+1** |
| the diagnostic heal | **+0** |
| DEFEND | **+0** |
| an action refused pre-commit | **+0** |
| an action fully negated post-commit | **+0** |
| an accuracy sample suspended and resumed | **+1 total**, 0 on the suspending iteration |
| a full round of 8 plus one attack | **+18** |
| counter wrap across 16 rounds | modulo 256 |

### 11.4 Battle tests

| test | disposition |
|---|---|
| `EmulatedBattleInterface.test_a_dispatch_changes_no_party_state` (`:1019`) | **NO CHANGE** — §11.1. A party attack writes no party byte |
| `EmulatedBattleInterface.test_a_dispatch_plays_an_animation_and_returns_to_the_menu` (`:1045`) | **NO CHANGE** — playback unchanged |
| `EmulatedBattleInterface.test_the_actor_advances_and_returns` (`:1070`) | **NO CHANGE** |
| `EmulatedBattleComposition.test_the_panel_draws_name_hp_and_mp_from_party_state` (`:615`) | **CONFLICT if Alternative C is adopted** — the panel would read `cb_hp_*` for party slots during a battle. Proposed replacement: assert the panel matches **party state outside a battle** and **`cb_hp_*` inside one**, with both halves asserted so neither can quietly stop being true. **Identity-disposition request: the name no longer describes the test** |
| `EmulatedBattleVramBudget.test_the_queue_never_exceeds_the_production_budget` (`:2317`) | **NO CHANGE** — the 8-byte refresh is inside the budget; this test must keep passing and is the must-pass half of the refresh control |
| `EmulatedBattleTargetMode.test_no_cursor_marks_an_unoccupied_party_slot` (`:2057`) | **NO CHANGE** unless dead-target filtering is adopted; then extend to dead slots |
| `EmulatedBattleHighlightOwnership` (3) | **NO CHANGE** |
| `EmulatedBattleResonanceMark` (3) | **NO CHANGE** — nothing in scope sets a mark |

### 11.5 Host assertions

| assertion | disposition |
|---|---|
| `HostBattleSceneContract.test_no_command_writes_party_state` (`test_host_world.py:5194`) | **NO CHANGE** — the resolver is in bank 5; `battle.s` still never names `party_put`. **Add** a companion asserting the resolver module *does* |
| `HostCombatOverlayLedger` | **NO CHANGE** — no field added |
| `HostNegativeControlAnchors`, `HostPythonDriverControlAnchors` | **NO CHANGE** — new controls must register in a driver |

**One identity disposition is requested** (`test_the_panel_draws_name_hp_and_mp_from_party_state`) and **no other test is renamed, removed or weakened.**

### 11.6 Eligibility and safe-hold

`schedulable` and `both_sides_live` are **unchanged**. KO clears `CB_F_ALIVE`,
which both already read, so the safe hold engages when a side is exhausted
exactly as it does today — and `cb_outcome` stays 0 because victory and defeat
remain excluded.

**Authentic versus instrumented**, kept separate: authentic controller coverage
can reach command selection, targeting, confirmation, playback, completion,
cancellation and the diagnostic heal. **Damage magnitude, criticals, misses,
suspension, KO, cost and mitigation are instrumented only** — and §7.4 records
that an authentic attack is very nearly invisible, which is a finding rather
than a test-design preference.

---

## 12. ARC-010 — corrected matrices

### 12.1 NC-16 — 023-A's vector did not discriminate

| vector | unclamped | correct (clamp last) | term-by-term | discriminating? |
|---|--:|--:|--:|---|
| 023-A's V12: agi 1 vs 255, **blind** | −13 | **5** | **5** | **NO** |
| **corrected: agi 255 vs 1, blind** | 113 | **99** | **59** | **YES — 40 apart** |
| control: agi 255 vs 1, sighted | 153 | 99 | 99 | no |

**Use agi_a 255, agi_t 1, blind.** A term-by-term clamp caps at 99 *before*
the blind penalty, so the penalty applies to a reduced value.

### 12.2 NC-17 — 023-A named a free byte

023-A said "reuse `cmb_prod` across an RNG call". **`cmb_prod+3` has no
consumer**, so a mutation using it changes nothing. The genuinely overlapping
bytes are **`cmb_a+6` (`rng_n`), `cmb_a+7` (`rng_thr`), `cmb_prod+0` (`rng_v`),
`cmb_prod+1` (`rng_m`), `cmb_prod+2` (`rng_nm1`)`.

**Corrected NC-17: hold the accuracy chance in `cmb_prod+0` (`rng_v`) across
the `range_reject` call.** `reduce` overwrites it on the first accepted draw,
so the comparison runs against a reduced raw byte instead of the chance.

### 12.3 Added boundary cases

| case | expected |
|---|---|
| accuracy sample **equal** to the chance (90) | **MISS** |
| accuracy sample **one below** (89) | **HIT** |
| critical sample **equal** to the chance (9) | **ordinary** |
| critical sample **one below** (8) | **CRITICAL** |
| agility difference −3 … −1 | **0** (truncation toward zero), **not −1** (an arithmetic shift floors) — all three differ |
| agility difference 0 … +3 | 0 |
| HP cost **equal** to current HP | **REFUSED** (floor 1) |
| HP cost **one below** current HP | **accepted**, leaves 1 |
| MP cost **equal** to current MP | **ACCEPTED**, leaves 0 |
| MP cost **greater** than current MP | refused |
| invalid target **before** commitment | refused; no cost, no turn |
| invalidated target **after** commitment | cost paid, turn consumed, magnitude 0 |
| duplicate resolver invocation | advances one stage, never repeats one |
| repeated presentation | no mutation; `act_entry_done` already set |
| completion rejected, committed state retained | witness mismatch ⇒ latches **stay set** |
| replacement instance, same definition **and** slot | all fields re-established; **no identity comparison** |
| defending expiry on a **skipped** scheduled turn | **DEFEND clears** — §6.2 |

> **The agility-difference row is a real hazard.** Truncation toward zero
> requires negating, shifting the magnitude, and re-negating. A two's-complement
> `lsr`/`ror` chain floors, giving −1 where 0 is required, for every difference
> of −1, −2 and −3 — the commonest values in play.

### 12.4 Corrected negative-control matrix

| id | mutation | invariant | discriminating case | expected failure | must-pass |
|---|---|---|---|---|---|
| NC-01 | apply damage twice | exactly-once application | GS01 | HP −2× | AR01, LC05 |
| NC-02 | omit application | damage applies | AR01 | HP unchanged | RG05, LC03 |
| NC-03 | wrapping HP subtract | saturation at 0 | AR08 | HP = 65,533 | AR01 |
| NC-04 | heal above max | saturation at max | AR09 | HP > max | AR01 |
| NC-05 | pay cost twice | exactly-once cost | GS03 | double deduction | LC05 |
| NC-06 | accept unaffordable | affordability | **HP cost == HP boundary** | underflow to 0 | AR01 |
| NC-07 | consume a turn on cancellation | cancellation is free | LC03 | ACTED set | RG11 |
| NC-08 | consume RNG in the presentation | R25 | RG05 | `rng_calls` advances during ANIM | PS02 |
| NC-09 | count rejected draws | accounting | **RG03** | over-count on V-D | LC06 |
| NC-10 | ignore accuracy failure | accuracy governs | **V-B** | a forced miss deals damage | AR02 |
| NC-11 | critical ×2 | ×3/2 | AR02 | 46 vs 34 | RG06 |
| NC-12 | KO'd actors may act | eligibility | GS08 | a dead slot published | PS01 |
| NC-13 | drop the witness compare | freshness | LC06 | a turn consumed twice | PS03 |
| **NC-14** | **clear a latch in bank 4** | **R25 / ARC-002** | GS02, LC11 | a replay re-applies | AR01, PS02 |
| **NC-15** | **raise `RNG_RETRY_BUDGET` to 0** (an unbounded loop cannot be written safely) | boundedness | **RG08** | the sampler never accepts; the engine's own `missed_count` oracle reports the overrun **and the harness terminates on a frame cap** | AR01 | 
| **NC-16** | **clamp accuracy term by term** | R13 | **agi 255 vs 1, blind** | 59 where 99 expected | AR11, AR13 |
| **NC-17** | **hold the chance in `cmb_prod+0` across `range_reject`** | §10.2 live ranges | AR01 | chance replaced by a reduced raw byte | RG01 |
| **NC-18** | **restore the rejected identity comparison in `cb_recompose`** | §7.4 of 023-A | GS12 | a wounded instance carried forward | **every composition oracle still passes** |
| **NC-19** | **clear DEFEND at `found:` instead of on visit** | **R21** | **defending expiry on a skipped turn** | mitigation survives a skipped turn | the non-skipped case still passes |
| **NC-20** | **enter bank 5 only when stage < ACTIVE** (023-A's dispatcher) | ARC-001 | any resolution case | **the machine stalls at stage $4x**, reproducing the measured 022-E failure | every scheduling test passes |

> **NC-15 is rewritten because the original could hang.** An unbounded
> rejection loop in a negative control blocks the harness instead of failing
> it. Setting the budget to **0** makes `range_reject` return C clear
> unconditionally — bounded, immediate, and it exercises the suspension path
> the invariant is actually about.

**Every control names an intended invariant failure and unaffected must-pass
cases**, and none introduces multi-target or multi-hit gameplay.

---

## 13. Repository and evidence supplement

### 13.1 Inspection commands

```
git rev-parse HEAD main m2f-combatant-state
git rev-parse --abbrev-ref HEAD
git status --porcelain
git remote -v
git ls-remote origin                     # 023-A only; NOT re-run here
git log --oneline b5398d16..HEAD
git merge-base --is-ancestor 72438934… HEAD
git diff --name-only 72438934…..HEAD -- src/ assets/ config/ Makefile linker/
git diff 72438934…..HEAD -- config/engine-demo.json
git rev-parse <tag> <tag>^{commit} ; git cat-file -t <tag>
git log -1 --format=%P 0abfeaa1
git rev-parse 0abfeaa1^{tree} 3d5b6bac^{tree} b5398d16^{tree}
sha256sum build/jrpg-engine-demo.{nes,prg,chr}
sha256sum release-m2f2-r1/jrpg-engine-demo.nes
```

### 13.2 Provenance

| item | value |
|---|---|
| configured remote | **`https://github.com/uestraven/jrpg-engine.git`** — not the `nes-jrpg-engine` named in 023-A §3 |
| local HEAD / branch | `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`, `m2f-combatant-state` |
| local `main` | `b5398d16d2601986c420912385e1d48043dfce70` |
| reported remote `main` | `0abfeaa1397c95f1573fe5242f6eef1f681f0508` |
| reported remote branch | `3d5b6bac…` (identical to local) |
| working tree | clean, 0 paths |
| `m2f1-complete` | tag `4d726790969f6bbabcb6d44a2007efcdb1fe5830` → commit `21c4c7113719a65245d8d98846958edfb3e443f3` |
| `m2f2-complete` | tag `5751ce7523330320042f995f94c8f2dfb465bfae` → commit `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5` |
| `m2f2-r1-complete` | tag `7f8b66cbebf28c01c7ecb06b6f17705bf0e5ee4b` → commit `b5398d16d2601986c420912385e1d48043dfce70` |
| `0abfeaa1` parents | `b5398d16…`, `3d5b6bac…` |
| **tree comparison** | `0abfeaa1^{tree}` = `3d5b6bac^{tree}` = **`3cf601cec43a2a4ccba0176d14362276caa0e70f`**; `b5398d16^{tree}` = `64773ac78c43dcd5d0b7d858a4cad59c8d0d9f17` |
| ROM / PRG / CHR | `7294e369…65b` / `c1568ff1…c3c` / `c14cf5ea…ed1`, all recalculated and matching |
| ROM size | 786,448 bytes |
| release package | `release-m2f2-r1/`, 98 files (97 manifest-listed + `SHA256SUMS.txt`); its ROM is byte-identical to the build |

### 13.3 Source differences from the accepted production revision

**One path:** `config/engine-demo.json`, `prg_bank_roles["4"]` and `["5"]`,
descriptive prose only (2740 → 2750, 1556 → 1562 narrative). **No `src/`,
`assets/`, `Makefile` or linker path differs.**

### 13.4 Two corrections to 023-A's provenance claims

1. **"The accepted artifact is reproducible from HEAD" is WITHDRAWN.** No clean
   rebuild was executed — no build is authorised. The supported finding is
   narrower: **every production source path is byte-identical between
   `72438934` and HEAD, and the single differing file reaches no generated
   source.** Reproducibility is *expected* on that evidence and **has not been
   demonstrated**.
2. **The hosting-service merge is characterised as neither authorized nor
   unauthorized.** 023-A §2.4 D-C called it "recorded as fact, not as
   nonconformance", which is already a disposition. The supported statement is:
   `0abfeaa1` exists on the remote, it is a merge commit whose tree equals
   `3d5b6bac`'s, and it is not named in `docs/PUBLICATION_AUTHORIZATION.md`.
   **Its authorization status is Headquarters' to determine.**

### 13.5 The fetch

023-A ran `git fetch origin refs/heads/main:refs/remotes/origin/main --no-tags`
to characterise discrepancy D-B. It wrote one remote-tracking ref in `.git`,
modified no working-tree file and no production source. **No fetch, push or ref
modification was performed during 023-A.1.**

---

## 14. Updated architecture decision ledger

| id | subject | recommendation | authority | change since 023-A |
|---|---|---|---|---|
| D1–D4 | damage / accuracy / critical / healing constants | as proposed | Headquarters | **D4 narrowed** — §8.2's primitive needs no constant |
| **D5a** | **row initialization source** | **compiled per-character roster field (c)** | **Headquarters** | **NEW** — 023-A assumed a source existed |
| D5b | `CB_F_SPARE` → `CB_F_ROW_BACK` | adopt | Headquarters | unchanged |
| D6 | damage variation | omit | Headquarters | unchanged |
| D7 | RNG policy on a miss | 1 sample | Headquarters | **substantiated** by V-B |
| D8 | effective-statistic derivation | defer | Headquarters | unchanged |
| **D9** | **scratch disposition** | **`tmp6`/`tmp7` + `act_dmg_lo/hi` across suspensions** | **Headquarters** | **CORRECTED** — two bytes, not eight |
| D10 | ability records | not requested | Headquarters | unchanged |
| **D11** | ~~ITEM becomes a heal~~ | **WITHDRAWN** | — | **withdrawn** |
| D12 | miss / zero-effect / post-commit all pay | pay | Headquarters | unchanged |
| **D13** | damage persistence | **narrowed**: only healing can change party HP in scope | Headquarters | **narrowed** |
| D14 | miss message | show | Executive | unchanged |
| D15 | KO presentation | defer | Executive | unchanged |
| **D16** | **clear DEFEND in `do_init` as well** | optional, 10 bytes | Headquarters | **NEW** — §6.3's residual case |
| **D17** | **what an authentic attack demonstrates** | make the **diagnostic heal** the controller-demonstrable path | **Executive** | **NEW** — §7.4 |
| **D18** | **fixed-bank allocation for the dispatcher** | **5 bytes (collapsed) or 12–16 (selector)** | **Headquarters** | **NEW** — 023-A requested zero |
| **D19** | **diagnostic heal action** | approve as a diagnostic, not production content | **Headquarters + Executive** | **NEW** — §8.3 |

---

## 15. Remaining blockers

1. **D18 — fixed-bank allocation.** 78 of 83 drawn; the collapsed variant needs
   exactly the 5 protected bytes and the selector variant needs 7–11 more than
   exist. **No implementation can begin without this.**
2. **D1–D3 — the damage, accuracy and critical constants.** Formulas cannot be
   qualified against unratified expected values.
3. **D5a — the row source.** R08 is a ratified design requirement with no data
   behind it.
4. **D17/D19 — the demonstrability question.** An authentic controller-driven
   attack is very nearly invisible (§7.4). Without a decision, M2-F.3 would
   deliver functional combat that the Executive cannot see.
5. **D9 — scratch disposition**, now that only two safe bytes are established.
6. **The 1,437 inventory was not independently recounted** — no test execution
   is authorised here, so it is carried as retained historical evidence.
7. **The water-vblank margin must be re-measured** after any fixed-bank growth.

---

## 16. Final engineering recommendation

> **The architecture of 023-A survives; four of its load-bearing claims do
> not.** The resolver still belongs in bank 5, still operates on nineteen
> already-allocated and inert action fields, and still needs no new RAM. What
> was wrong was the cheap parts: the dispatch is not free, the latches cannot
> be cleared where I put them, rejected draws do advance the generator, and
> there are two safe scratch bytes rather than eight.

The corrected proposal costs **5 fixed-bank bytes** (collapsed dispatch),
**1,230–1,780 bytes of bank 5**, **30–50 of bank 4**, **zero RAM**, **zero
overlay**, **zero CHR**, and **one flag-bit rename**. Retirement moves to bank
5, which resolves ARC-002 and leaves bank 4 with exactly the authority it
already exercises — the claim and the stage nibble.

Two findings deserve Headquarters' attention beyond the ledger. **The
dispatcher hazard has been hit before in this project and the source records
it** — 022-E put presentation work in a service that `battle_frame` skips
during ACTIVE, and measured 200 frames stuck at stage `$41`. 023-A proposed
walking into the same wall. **And an authentic controller-driven attack is
very nearly invisible**, because the resolver's effect lands on an enemy's
`cb_hp_*` and no on-screen element reads it; the party panel shows party HP,
which only healing changes. That is not a test-design inconvenience — it
determines whether M2-F.3 can be validated by playing it at all, and it is why
the diagnostic heal matters more than its size suggests.

**No recommendation here is ratified architecture.** Stopping as §16 directs.

---

**023-A.1 — SUPPLEMENTARY READ-ONLY ASSESSMENT. NO PRODUCTION CHANGE, NO
ALLOCATION TAKEN, NO REPOSITORY MODIFICATION, NO REFERENCE TOUCHED.**
