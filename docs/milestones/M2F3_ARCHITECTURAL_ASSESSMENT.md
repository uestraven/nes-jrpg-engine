# 023-A — Core Action Resolution Baseline and Architecture Assessment

**Assignment:** 023-A — Core Action Resolution, Baseline and Architecture Assessment
**Parent milestone:** M2-F — Functional Combat · **Stage:** M2-F.3 — Core Action Resolution
**Authorization:** read-only engineering assessment · **Production implementation:** NOT AUTHORIZED
**Returned to:** M2-F.3 Milestone Manager
**Prepared:** 2026-12-15

> **This file is written OUTSIDE the repository**, at
> `/local/home/paulcoh/workplace/`, because §25 directs that the repository
> must not be modified to record the assessment. Nothing in
> `/local/home/paulcoh/workplace/jrpg-engine` was created, edited or deleted.

---

## 1. Executive summary

**The resolver's entire state model already exists, is initialized, is link-asserted, and is read by nothing.** Nineteen action-state fields — `act_stage`, `act_kind`, `act_ability`, `act_target`, `act_hits`, `act_hit_idx`, `act_dmg_lo/hi`, `act_flags`, `act_cost_paid`, `act_committed`, `act_entry_done`, `act_res_done`, `act_sec_done`, `act_tseq`, `cb_outcome`, `cb_limit`, `cb_st_*`, `cb_mark_meta` — are each referenced in exactly **one** place outside `ram_world.s`: `cb_initialize` in `src/world/combat.s`, which writes them. **M2-F.1 allocated and established the resolver's state and M2-F.2 never consumed it.**

The consequence for scope is large and favourable: **core action resolution requires no new RAM, no new overlay field, no new permanent allocation and no change to the combatant representation**, with two exceptions reported below (row state; arithmetic workspace lifetime).

**Four findings bind the architecture.**

1. **The 12-byte arithmetic workspace `cmb_a`–`cmb_h` + `cmb_prod` is not free — 11 of its 12 bytes are already aliased by the scheduler** (`src/world/combat_sched.s:62-76`), and three of them (`rng_n`, `rng_thr`, `rng_nm1`) are live *inside* `range_reject`. Damage arithmetic that straddles an RNG draw would collide. Only `cmb_prod + 3` is unclaimed.
2. **`HostBattleSceneContract.test_no_command_writes_party_state` forbids `src/world/battle.s` from naming `party_put`** (`tests/test_host_world.py:5194`). A resolver in bank 4 would require that assertion's semantic replacement; a resolver in **bank 5** leaves it untouched and still true. This independently selects the placement A13 asks about.
3. **No row state exists.** The assessment's proposed `cb_flags` layout (§5, line 514: "bit5 back row") was **superseded in implementation**: `world.inc:489-496` has bit 5 = `CB_F_FLED` and no row bit. The back-row melee modifier is currently unimplementable. `CB_F_SPARE` ($40) is the one free bit and has no consumer.
4. **No ability data representation exists at all.** `world.inc:599` records the ability list as "a representative submenu layout rather than an authored ability set". `power`, `ability_accuracy`, `cost_mp`, `cost_hp`, `cost_slot`, hit count, element and `targets_ko` have no storage anywhere. An ordinary physical attack can be fully specified from hard-coded constants; **anything ability-driven needs a new compiled bank-6 table.**

**No mandatory stopping condition under §26 is met**, but §26's third bullet is closely approached: **every numerical balance parameter remains unratified.** `BATTLE_SYSTEM_DESIGN.md` §2 marks the whole combat-rules section **[RESERVED]** and scaled subtraction **[PROVISIONAL]**; §5 lists "every numerical balance parameter" as an open decision. The formulas are recoverable and precise; the constants in them are **engineering provisionals, not approved requirements**, and §24's ledger lists all of them.

**Recommended scope:** a bank-5 resolver implementing physical attack, HP restoration, defending, MP/HP cost and knockout against the existing state model, reached by the existing far-call convention, with the single presentation integration point at `bt_anim_tick`'s completion branch. Estimated **1,400–2,000 bytes of bank 5** (6,630 free), **zero RAM**, **zero fixed-bank**. Three decisions block implementation: the damage constants, the row representation, and the arithmetic-workspace disposition.

---

## 2. Repository and artifact provenance

### 2.1 Independently calculated artifact identities — all four confirmed

| property | §2 stated | independently calculated | verdict |
|---|---|---|---|
| ROM SHA-256 | `7294e369…65b` | `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` | **match** |
| PRG SHA-256 | `c1568ff1…c3c` | `c1568ff1ab372e77f38b80362ffc30ef4c914721985db01560e3d3dcaa68ac3c` | **match** |
| CHR SHA-256 | `c14cf5ea…ed1` | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` | **match** |
| ROM size | 786,448 | 786,448 bytes | **match** |
| release ROM | — | `7294e369…65b`, identical to the build | **match** |

`release-m2f2-r1/` holds 98 files (97 manifest-listed plus `SHA256SUMS.txt`).

### 2.2 Repository provenance table

| identity | revision | note |
|---|---|---|
| **production source** | `72438934c95220f87a0f22f3bea8cc2ce11dbcf0` | ancestor of HEAD; the R4 artifact's source |
| **administrative closure** | `5110db30ed9dc3b7b241a03bbe87c7784037b38d` | J/K/L evidence |
| **integration / tag target** | `b5398d16d2601986c420912385e1d48043dfce70` | local `main`; `m2f2-r1-complete^{}` |
| **local branch tip** | `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7` | `m2f-combatant-state` |
| **remote branch** | `3d5b6bac…` | identical to local |
| **remote `main`** | `0abfeaa1397c95f1573fe5242f6eef1f681f0508` | **a merge commit** — see §2.4 |
| working tree | clean, 0 paths | |

**Annotated tag objects and peeled targets — the five are not interchangeable:**

| tag | tag object | peels to |
|---|---|---|
| `m2f1-complete` | `4d726790969f6bbabcb6d44a2007efcdb1fe5830` | `21c4c7113719a65245d8d98846958edfb3e443f3` |
| `m2f2-complete` | `5751ce7523330320042f995f94c8f2dfb465bfae` | `0be57e5ffad52dc88ae0befd5e9a1c658915fdb5` |
| `m2f2-r1-complete` | `7f8b66cbebf28c01c7ecb06b6f17705bf0e5ee4b` | `b5398d16d2601986c420912385e1d48043dfce70` |

All three are present on the remote with identical object ids. **Unaltered by this assignment.**

### 2.3 Ancestry

```
  72438934  production source  ──┐  ROM 7294e369…
      │                           │  (config/engine-demo.json differs below;
      ▼                           │   metadata only — see §2.5)
  … administrative commits …      │
      │                           │
  5110db30  closure evidence      │
      │                           │
  b5398d16 ◄── m2f2-r1-complete ──┘   = local main
      │
      ├── f17e39e6  authorization record
      ├── 755e1d4   gate substring fix
      ▼
  3d5b6bac ◄── m2f-combatant-state (local = remote)
      │
      └──────────► 0abfeaa1  MERGE  ◄── remote main
                   parents: b5398d16, 3d5b6bac
```

**Tree equality verified:** `0abfeaa1^{tree}` and `3d5b6bac^{tree}` are both `3cf601ce…`. The merge introduced **no content**.

### 2.4 Discrepancies — documented, not repaired (§3)

| # | discrepancy | affects baseline selection? |
|---|---|---|
| **D-A** | §3 names `github.com/uestraven/nes-jrpg-engine`; the configured remote is **`github.com/uestraven/jrpg-engine.git`**. No such remote as the one named is configured. | **No** — inspection was performed against the configured remote. |
| **D-B** | **Published `main` is a merge commit.** `0abfeaa1` came from "Merge pull request #4", created on the hosting service. The closure record (`M2F2_REFINEMENT_CLOSURE.md` §8, `J_post_integration.txt`) asserts **zero merge commits** — true of the *local* integration and **no longer true of published history**. | **No** — trees are identical; `b5398d16` remains reachable and tagged. |
| **D-C** | `0abfeaa1` was never named in `docs/PUBLICATION_AUTHORIZATION.md`. The hosting service created it; the gate is no longer enforced. Recorded as fact, not as nonconformance. | **No** |
| **D-D** | `config/engine-demo.json` differs between `72438934` and HEAD. | **No** — see §2.5 |

### 2.5 Production changes after the accepted R4 revision

**Exactly one path**, and it is metadata:

```
config/engine-demo.json — prg_bank_roles["4"] and ["5"] prose only
  "2740 of 8192 bytes …"  →  "2750 of 8192 bytes …"
```

No generated source consumes `prg_bank_roles`; the field is descriptive. **No `src/`, `assets/`, `Makefile` or linker path differs.** The accepted artifact is reproducible from HEAD.

### 2.6 Recommended M2-F.3 branch point

> **Branch `m2f3-core-action-resolution` from `3d5b6bac4dcc15d0325be6352f7f3d70e0a064e7`.**

Not `b5398d16` (the tag target): it lacks the publication-gate correction and the authorization record, which are real repository state a successor inherits. Not `0abfeaa1`: its tree is identical, and branching from a merge commit created outside this workspace adds no content and one unexplained parent. `3d5b6bac` is the newest revision whose tree equals published `main`'s. **Not created during 023-A.**

---

## 3. Authoritative requirements traceability

Classification per §4. Source column gives document and section.

| # | requirement | source | id | status | M2-F.3 applicability |
|---|---|---|---|---|---|
| R01 | Physical damage uses **scaled subtraction** | `BATTLE_SYSTEM_DESIGN.md` §2 | — | **Provisional** ([PROVISIONAL] in the design) | **core** |
| R02 | `raw = eatk·power/16; red = edef/2; dmg = raw−red`, then row, element, critical, defend, clamp | `M2F_ARCHITECTURAL_ASSESSMENT.md` §7.4 | — | **Proposed, unapproved** | **core** |
| R03 | Traditional **accuracy and evasion** | `BATTLE_SYSTEM_DESIGN.md` §2 | — | **Provisional** (section [RESERVED]) | **core** |
| R04 | `hit = acc + (agi_a−agi_t)/4 − BLIND; clamp(5,99)` | assessment §7.6; addendum §2.3 | — | **Ratified as a signed-clamp contract** (addendum §2.3 **[BINDING]**); **constants provisional** | **core** |
| R05 | **Nothing is a guaranteed hit or miss** (floor 5, ceiling 99) | assessment §7.6 | — | **Proposed** | **core** |
| R06 | `crit = CRIT_BASE + lck/4; clamp(0, CRIT_CAP)`; multiplier **×3/2** | assessment §7.6 | — | **Proposed, unapproved** | **core** |
| R07 | **Luck influences criticals** | `BATTLE_SYSTEM_DESIGN.md` §2 (LCK attribute) | — | **Provisional** | **core** |
| R08 | Back row **deals and receives half melee**; ranged/magic/healing unaffected | design §2; assessment §7.8 | — | **Ratified in the design** ("the design is explicit") | **core, BLOCKED** — §5 |
| R09 | Clamp `[0,9999]` **upper only** after each multiplicative stage | addendum §2.4 | — | **[BINDING]** | **core** |
| R10 | **Minimum 1 applied exactly once, last**; immunity the only route to zero | addendum §2.5 | — | **[BINDING]** | **core** |
| R11 | All division **truncates toward zero** | addendum §2.4 | — | **[BINDING]** | **core** |
| R12 | HP and MP add/subtract **saturating, never wrapping** | addendum §2.4 | — | **[BINDING]** | **core** |
| R13 | Three signed expressions, clamp **after all terms**, never term by term | addendum §2.3 | — | **[BINDING]** | **core** |
| R14 | `heal = emag·power/16 + flat`; `hp = min(hp+heal, hp_max)` | assessment §7.7 | — | **Proposed** | **core** |
| R15 | **Healing never criticals and never misses** | assessment §7.6 | — | **Proposed** | **core** |
| R16 | Four cost kinds: free, MP, HP, limited-use | design §2; assessment §7.7 | — | **Ratified in the design** | **core** (MP/HP only) |
| R17 | **HP cost may not reduce the payer below 1** | assessment §7.7 | — | **Proposed** | **core** |
| R18 | Cost checked at MENU; **deducted once at stage 1**, guarded by `act_cost_paid` | assessment §7.7; addendum §1.4 | — | **[BINDING]** (addendum §1.4) | **core** |
| R19 | **Enemies pay no MP** | assessment §7.7 | — | **Proposed** | **core** |
| R20 | **DEFEND ×1/2 all incoming damage** | assessment §7.8 | — | **Proposed** | **core** |
| R21 | **DEFEND cleared when the actor's turn is REACHED in `cb_order`, acted on or not** | addendum §2.8 | — | **Ratified — supersedes assessment §7.8/§8.5** | **core** |
| R22 | An entry is the unit of completion; walk `act_tseq`; complete at `act_hit_idx ≥ act_hits` | addendum §1.1 | — | **[BINDING]** | **core** |
| R23 | Three distinct exactly-once guards: `act_entry_done` / `act_res_done` / `act_sec_done` | addendum §1.5 | — | **[BINDING]** for the primary guard; `act_sec_done` **[PROPOSED]** | **core** (primary only) |
| R24 | `act_committed` blocks new input while set; **two latches, two failures** | addendum §1.4 | — | **[BINDING]** | **core** |
| R25 | Presentation may re-run any stage; **may never write a `cb_*` field or clear a latch**; latches cleared at TURN COMPLETE only | addendum §1.9 | — | **[PROPOSED]**, strongly stated | **core** |
| R26 | RNG order: round-init **2 draws/combatant** → per entry accuracy → critical (hit only) → status → mark | addendum §2.1 | — | **[BINDING]** | **core** (accuracy, critical) |
| R27 | **Rejection redraws are part of the draw**, not separate events | addendum §2.1 | — | **[BINDING]** | **core** |
| R28 | `rng_calls` counts **completed logical samples**, mod 256 | `M2F2_RNG_ACCOUNTING_CORRECTION.md`; `combat_sched.s:250` | RC01–RC14 | **Ratified and implemented** | **core** |
| R29 | Outcome evaluated **once, after the entire action**, DEFEAT then VICTORY | addendum §2.8 | — | **Ratified** | **deferred** (victory/defeat excluded, §22) |
| R30 | Status durations are 4-bit, ticked once per round at init | addendum §2.6 | — | **[BINDING]** | **deferred** (no status effects, §22) |
| R31 | Revival is the **one eligibility exception**; `present` never waived | addendum §1.6 | — | **[PROPOSED]** | **deferred** (revival excluded, §22) |
| R32 | Secondary-effect KO uses the **common KO lifecycle** | addendum §1.7 | — | **[PROPOSED]** | **applicable in principle**; no secondary effects in scope |
| R33 | ATK/DEF/AGI/MAG/RES/LCK are **8-bit, 1–255, demo range 1–99** | assessment §7.3 (line 1207) | — | **Ratified and implemented** | **core** |
| R34 | Initiative: spread, bound, saturating add, floored subtract; randomized tie | addendum §3.2 | — | **Ratified and implemented** | **preserve unchanged** |
| R35 | **Every numerical balance parameter is an open decision** | design §5 item 1 | — | **Unresolved** | **blocks ratification of R02/R04/R06/R14** |
| R36 | **Effective statistic = base + equipment is undefined** | design §5 item 2; `PARTY_STATE.md` | — | **Unresolved** | see §5 |
| R37 | RES and LCK, 8 bytes | design §5 item 3 | 022-C §8 | **Ratified and drawn** — design §5 is stale here | resolved |
| R38 | Resonance rules 1–12 | design §3 | — | **Ratified, reserved** | **excluded** (§22) |
| R39 | Resonance amendments: rule 2 algorithm, probability order, transition table | addendum §4.1–4.4 | — | **[BINDING]** | **excluded**, but §1.5a shapes `act_res_done` |
| R40 | **Row assignment interface is an open decision**; nothing lets a player change a row | design §5 item 6 | — | **Unresolved** | **changing row excluded**; reading it required by R08 |

### 3.1 Gameplay decisions requiring Headquarters disposition

Every one, consolidated in §24's ledger: **D1** damage constants (`power` baseline, DEF divisor 2, critical ×3/2); **D2** accuracy constants (90, AGI÷4, BLIND 40, floor/ceiling 5/99); **D3** critical constants (`CRIT_BASE` 2, LCK÷4, `CRIT_CAP` 25); **D4** healing constants (`power`, `ability_flat`); **D5** the row representation; **D6** damage variation yes/no; **D7** the RNG consumption policy for a miss; **D8** the effective-statistic derivation; **D9** the arithmetic-workspace disposition; **D10** ability-record storage.

---

## 4. Combatant-state inventory

**Source:** `src/world/ram_world.s:749-871`, constants `src/world/world.inc:470-556`. All are `=` aliases over the M2-E overlay — **no `.res`**, so adjacency is held by ~30 link-time assertions (`ram_world.s:932-954`), not by a segment.

Overlay base `cbv_base`; `CB_MAX = 8`; slots 0–3 party (`CB_PARTY_BASE`), 4–7 enemy (`CB_ENEMY_BASE`). `cb_party_slot(i) = i` is an identity, not a lookup.

### 4.1 The twenty per-combatant arrays — 160 bytes

| symbol | offset | width | signed | range | initialized from | authorized writer | lifetime | invariant | coverage |
|---|--:|---|---|---|---|---|---|---|---|
| `cb_id` | +0 | 1×8 | u | 0–254, `$FF` empty | `pty_id` / `bt_form_edef` | `cb_initialize` | battle | `$FF` = empty, chosen so a `$FF` RAM fill reads as empty | `HostCombatOverlayLedger` |
| `cb_flags` | +8 | 1×8 | bits | see §4.4 | computed | `cb_initialize`, `complete_turn` | battle | `LIVE` ⇒ slot occupied | `EmulatedCombat*` |
| `cb_hp_lo` | +16 | 1×8 | u16 lo | 0–9999 | `pty_hp_lo` / `bt_edef_hp_lo` | `cb_initialize` | battle | **hi must be adjacent and higher** (asserted) | ledger |
| `cb_hp_hi` | +24 | 1×8 | u16 hi | | `pty_hp_hi` / `bt_edef_hp_hi` | `cb_initialize` | battle | 16-bit accessor reaches hi at `base + CB_MAX` | ledger |
| `cb_eatk` | +32 | 1×8 | u | 1–255, demo 1–99 | `pty_atk` / `bt_edef_att` | `cb_initialize` | battle | — | ledger |
| `cb_edef` | +40 | 1×8 | u | " | `pty_def` / `bt_edef_def` | " | " | — | ledger |
| `cb_eagi` | +48 | 1×8 | u | " | `pty_agi` / `bt_edef_agi` | " | " | — | ledger |
| `cb_emag` | +56 | 1×8 | u | " | `pty_mag` / `bt_edef_mag` | " | " | — | ledger |
| `cb_eres` | +64 | 1×8 | u | " | `pty_res` / `bt_edef_res` | " | " | — | ledger |
| `cb_elck` | +72 | 1×8 | u | " | `pty_lck` / `bt_edef_luc` | " | " | — | ledger |
| `cb_init` | +80 | 1×8 | u | `CB_INIT_MIN` 1 – `CB_INIT_MAX` 255 | `clear_volatile` → 0 | `roll_one` | round | clamped at **both** ends | `EmulatedSchedulerSeed.test_the_initiative_values_are_inside_the_documented_clamp` |
| `cb_tie` | +88 | 1×8 | u | 0–255 | `clear_volatile` → 0 | `roll_one` | round | **a full byte, not 3 bits** | " |
| `cb_st_incap` | +96 | 1×8 | nibbles | 0–15 each | `clear_volatile` → 0 | `cb_initialize` only | battle | **write-only today** | ledger |
| `cb_st_speed` | +104 | 1×8 | nibbles | " | " | " | " | **write-only today** | ledger |
| `cb_st_pois_sil` | +112 | 1×8 | nibbles | " | " | " | " | **write-only today** | ledger |
| `cb_st_blind` | +120 | 1×8 | nibbles | " | " | " | " | **write-only today** | ledger |
| `cb_mark` | +128 | 1×8 | u | id, `$FF` = `CB_NO_MARK` | `clear_volatile` → `$FF` | `cb_initialize` only | battle | **`$FF`, not 0 — 0 is enemy 0** | ledger |
| `cb_mark_meta` | +136 | 1×8 | u | round of application | `clear_volatile` → 0 | " | " | expiry is `(cb_round−p)&3` | ledger |
| `cb_ai` | +144 | 1×8 | u | class | `bt_edef_ai`; party = 0 | `cb_initialize` only | battle | **stored, nothing dispatches on it** | ledger |
| `cb_limit` | +152 | 1×8 | 2 nibbles | 0–15 charges | `clear_volatile` → 0 | " | battle | restored at battle **start** | ledger |

### 4.2 Order, presentation and sequence — 24 bytes

| symbol | offset | purpose | writer | lifetime |
|---|--:|---|---|---|
| `cb_order` | +160 | slot indices in initiative order | `build_order`, `sort_order` | round |
| `cb_vis_pose` | +168 | pose each combatant is **displayed** in | `cb_initialize` only — **write-only** | battle |
| `act_tseq` | +176 | resolved target **sequence**, one per hit; `$FF` consumed | `cb_initialize` only — **write-only** | action |

### 4.3 Round, turn and action singletons — 17 bytes

`cb_round` +184, `cb_turn` +185 (`(stage<<4)|cursor`), `cb_outcome` +186; `act_actor` +187 … `act_committed` +200; `act_entry_done` +201, `act_res_done` +202, `act_sec_done` +203.

### 4.4 `cb_flags` — **the proposed layout was superseded and there is no row bit**

| bit | mask | implemented (`world.inc:489-496`) | assessment §5 line 514 proposed |
|--:|--:|---|---|
| 0 | `$01` | `CB_F_LIVE` — slot holds a combatant | side |
| 1 | `$02` | `CB_F_ENEMY` — 0 party, 1 enemy | present |
| 2 | `$04` | `CB_F_ALIVE` — not incapacitated | alive |
| 3 | `$08` | `CB_F_DEFEND` | eligible |
| 4 | `$10` | `CB_F_ACTED` | defending |
| 5 | `$20` | `CB_F_FLED` | **back row** |
| 6 | `$40` | **`CB_F_SPARE` — no consumer anywhere** | acted-this-round |
| 7 | `$80` | `CB_F_REVIVED` | spare |

The implemented layout dropped "eligible" and "back row" and added FLED and REVIVED. **No implementation defect — the proposal was never ratified.** But R08's row modifier has no state to read.

### 4.5 Reusable / unavailable / needing clarification

**Reusable without modification (19 fields):** every `act_*`, every `cb_st_*`, `cb_mark`, `cb_mark_meta`, `cb_limit`, `cb_ai`, `cb_vis_pose`, `act_tseq`, `cb_outcome`. Each has exactly one reference outside `ram_world.s` — the initializer. They are **established, asserted and inert.**

**Unavailable:** `cb_id`, `cb_flags` bits 0–5 and 7, `cb_hp_*`, `cb_e*`, `cb_init`, `cb_tie`, `cb_order`, `cb_round`, `cb_turn`, `act_actor` — all have live owners.

**Needing ownership clarification (3):**

- **`cmb_a`–`cmb_h`, `cmb_prod`** — §16.3.
- **`CB_F_SPARE`** — free bit, candidate for back row (D5).
- **`anm_subject`** (+223) — the completion witness; §5.1.

**Absent and required:**

| needed | present? | source available |
|---|---|---|
| current HP | **yes**, `cb_hp_lo/hi` | — |
| **maximum HP** | **no** | party: `pty_hpmax_lo/hi` (permanent BSS, readable during battle). Enemy: `bt_edef_hp_lo/hi` in **bank 6, window B, mapped for the whole battle** |
| current MP | **no `cb_mp`** | party only: `pty_mp_lo/hi`. **Enemies pay no MP** (R19) — consistent |
| maximum MP | **no** | `pty_mpmax_lo/hi` |
| accuracy / evasion | **no fields** | **derived** from `cb_eagi` per R04 — correctly not stored |
| **row assignment** | **no** | **nothing** — D5 |

> **The combatant representation supports the proposed resolver without modification, except for row.** Max HP needs no overlay field: both sources are readable in place.

---

## 5. Action-state inventory

| field | offset | meaning | lifetime | readers today | writers today |
|---|--:|---|---|---|---|
| `act_actor` | +187 | acting slot | turn | `cb_sync_actor`, `complete_turn`, `bt_anim_tick` | `do_select`, `complete_turn`, `cb_recompose` |
| `act_ability` | +188 | chosen ability | action | **none** | `cb_initialize` |
| `act_target` | +189 | primary target slot | action | **none** | `cb_initialize` |
| `act_kind` | +190 | ATTACK/MAGIC/SKILL/DEFEND/ITEM/FLEE | action | **none** | `cb_initialize` |
| `act_stage` | +191 | **the resolution state machine's position** | action | **none** | `cb_initialize` |
| `act_hit_idx` | +192 | cursor into `act_tseq` | action | **none** | `cb_initialize` |
| `act_hits` | +193 | authored hit count | action | **none** | `cb_initialize` |
| `act_dmg_lo/hi` | +194/5 | resolved magnitude | **entry** | **none** | `cb_initialize` |
| `act_flags` | +196 | bits 0–4 per entry, 5–6 action-wide | mixed | **none** | `cb_initialize` |
| `act_mark_roll` | +197 | mark roll | entry | **none** | `cb_initialize` |
| `act_react_src` | +198 | whose mark a reaction consumed | entry | **none** | `cb_initialize` |
| `act_cost_paid` | +199 | **cost-deduction latch** | action | **none** | `cb_initialize` |
| `act_committed` | +200 | **double-execution latch** | action | **none** | `cb_initialize` |
| `act_entry_done` | +201 | HP applied by the current entry | **entry** | **none** | `cb_initialize` |
| `act_res_done` | +202 | Resonance evaluation claimed, bitmask | action | **none** | `cb_initialize` |
| `act_sec_done` | +203 | secondary effects, per recipient per entry | entry | **none** | `cb_initialize` |

**`act_flags` bit semantics (addendum §1.3) — the hazard is explicit:** bits 0 `missed`, 1 `critical`, 2 `fully_negated`, 3 `reaction`, 4 `applied` are **per-entry in meaning and action-wide in storage**, and **all five must be cleared at the top of each entry**. Bits 5 `all_target` and 6 `healing` are action-wide, set at COMMIT.

### 5.1 Action freshness — actor identity is **not** sufficient, and the mechanism already exists

`complete_turn` (`combat_sched.s:379-399`) requires **three** conditions:

```asm
lda act_actor        ; 1. an actor is published
cmp #CB_EMPTY
beq none
cmp anm_subject      ; 2. the PRESENTATION CLAIMED THIS ACTOR
bne none             ;    "unclaimed or stale: reject, never migrate"
tax
lda cb_flags, x      ; 3. not already consumed
and #CB_F_ACTED
bne none
```

**`anm_subject` is the completion witness**, written by bank 4 at the real animation boundary (`battle.s:2086-2087`) and cleared by `cb_recompose` (`combat_sched.s:898`, "no claim can survive the boundary"). This answers §6's question directly: **a committed action across repeated turns is already distinguished by the `act_actor`/`anm_subject` pairing plus `CB_F_ACTED`**, and M2-F.3 adds `act_committed` for the input side.

---

## 6. Current action lifecycle

```
 ┌─ bank 63 battle_entry.s: battle_frame, one far call per frame ─┐
 │                                                                │
 │  cb_turn stage ≠ ACTIVE ──► far_call bank 5: cb_entry           │
 │                               └► cb_schedule                    │
 │                                    INIT  do_init    clear ACTED, cb_round++
 │                                    ROLL  do_roll ──► roll_one ×N  (2 draws each)
 │                                    SORT  do_sort ──► build_order, sort_order
 │                                    SELECT do_select ─┬► complete_turn (witness)
 │                                                      └► stx act_actor
 │                                                         stage := ACTIVE
 │                                                         enemy? anm_subject := X
 │  cb_turn stage = ACTIVE ──► far_call bank 4: bt_update / bt_input
 │                               └► cb_sync_actor   bt_actor := act_actor
 │                                                  + bt_names_dirty
 └────────────────────────────────────────────────────────────────┘

   MENU ──A──► bt_command_chosen
      ├ ATTACK ─────────► PHASE_TARGET ──A──► bt_demo_dispatch ─┐
      ├ MAGIC/SKILL ───► PHASE_SUBMENU ──A──► PHASE_TARGET ─────┤
      ├ DEFEND ────────► pose, message ─────────────────────────┤
      ├ ITEM ──────────► message ───────────────────────────────┤
      └ FLEE ──────────► message ───────────────────────────────┤
                                                                ▼
                                                        bt_begin_anim
                                                   PHASE_ANIM, bt_timer := N
                                                                │
                                      bt_anim_tick, triangle bt_adv offset
                                                                │ timer → 0
                                                                ▼
                        ── THE COMPLETION BOUNDARY, battle.s:2059-2096 ──
                           poses → IDLE_A; bt_adv := 0
                           bt_ehit := bt_mark := BT_NO_MARK
                           bt_phase := MENU
                           anm_subject := act_actor      ◄── THE CLAIM
                           cb_turn stage := SELECT        ◄── RELEASE
                           bt_message(CHOOSE); bt_menu_dirty
```

**Cancellation and invalidation, as implemented:**

| event | contract |
|---|---|
| command cancel (B in SUBMENU) | → MENU, `bt_menu_dirty`; **no claim, no ACTED, no turn consumed** |
| target cancel (B in TARGET) | → MENU; same |
| enemy placeholder | `do_select` sets `anm_subject := X` itself; next invocation completes it. **No presentation at all** |
| round transition | `do_select` `round_done`: stage := INIT, `act_actor` := `anm_subject` := `$FF` |
| repeated actor across rounds | safe: `CB_F_ACTED` is cleared by `do_init`, and the witness is re-established per turn |
| environment-only maintenance | `BT_F_REDRAW` set, `BT_F_NEWFORM` clear → **writes nothing** |
| formation replacement | `BT_F_NEWFORM|BT_F_REDRAW` → all four enemy slots re-established **unconditionally**; no identity comparison (022-C interim review §1) |
| battle exit | `BT_PHASE_EXIT`; `battle_restore` leaves the phase set as the scene-return boundary |
| completion invalidation | `cb_recompose` clears `anm_subject` — "no claim can survive the boundary" |

**Three integration points for functional resolution**, and only three:

| point | file:line | what it becomes |
|---|---|---|
| **I-1 commit** | `battle.s:1949` `bt_demo_dispatch`, `battle.s:1906` DEFEND arm | populate `act_*`, validate, pay cost, set `act_committed` |
| **I-2 resolve** | a **new bank-5 service** reached from `battle_frame` while stage = ACTIVE | sample, calculate, apply exactly once |
| **I-3 complete** | `battle.s:2059-2096` | clear latches **here and nowhere else** (R25), then claim and release |

---

## 7. Proposed action-resolution lifecycle

```
 SELECTED    bank 4, bt_command_chosen      no gameplay effect
     │                                       writes: bt_cmd/bt_sub only
     ▼
 TARGETED    bank 4, PHASE_TARGET            act_target not yet written
     │                                       writes: bt_target, BT_F_ALL
     ▼  A pressed
 VALIDATED   bank 4 → far_call bank 5        actor alive+present+owns turn;
     │                                       target present (+alive unless
     │                                       targets_ko); cost affordable
     ▼
 COMMITTED   bank 5                          act_committed := 1
     │                                       act_tseq built; act_hits set
     │                                       act_flags b5/b6 set
     │                                       cost deducted, act_cost_paid := 1
     ▼                                       ── NO RNG YET ──
 ┌─ per entry, act_hit_idx = 0 .. act_hits-1 ───────────────┐
 │ ENTRY_OPEN  clear act_flags b0-b4, act_entry_done,        │
 │             act_sec_done                                  │
 │ SAMPLING    accuracy draw → b0 missed                     │
 │             critical draw (ONLY if hit) → b1              │
 │ CALCULATED  magnitude → act_dmg_lo/hi                     │
 │ APPLIED     HP written iff act_entry_done clear;          │
 │             then act_entry_done := 1                      │
 │             KO check → common KO path                     │
 │ ENTRY_CLOSE act_hit_idx++                                 │
 └───────────────────────────────────────────────────────────┘
     │ act_hit_idx >= act_hits
     ▼
 PRESENTED   bank 4, PHASE_ANIM              re-reads only; writes no cb_*
     │
     ▼
 COMPLETED   bank 4, bt_anim_tick            clear act_committed,
     │                                       act_cost_paid, act_entry_done,
     │                                       act_res_done, act_sec_done;
     │                                       anm_subject := act_actor
     ▼
 ADVANCED    bank 5, complete_turn           ACTED set, cursor advances
```

### 7.1 Transition ownership matrix

| transition | subsystem | preconditions | reads | writes | interruptible | on cancel | on invalidate | on duplicate entry | invariant after |
|---|---|---|---|---|---|---|---|---|---|
| →SELECTED | bank 4 `bt_input` | phase MENU, `cb_sync_actor` C set, `act_committed` clear | `bt_cmd` | `bt_phase`, `bt_sub` | yes | →MENU | n/a | idempotent | no gameplay effect |
| →TARGETED | bank 4 | phase SUBMENU/MENU | `bt_cmd`, `bt_flags` | `bt_target`, `bt_phase` | yes | →MENU, **no turn consumed** | n/a | idempotent | no gameplay effect |
| →VALIDATED | **bank 5** | A edge in TARGET | `cb_flags`, `cb_hp_*`, `pty_mp_*` | none | **no** | refuses, →MENU | refuses | re-validates | nothing written |
| →COMMITTED | **bank 5** | validation passed | ability record | `act_*`, `act_cost_paid`, `act_committed`, HP/MP | **no** | **impossible** — latch blocks input | aborts before any write | **`act_committed` test first** | cost paid exactly once |
| SAMPLING | **bank 5** | `act_committed` set | `cb_e*`, `rng_state` | `rng_state`, `rng_calls`, `act_flags` b0/b1 | **bounded, resumable** | n/a | n/a | **suspension, not repetition** | `rng_calls` += completed only |
| CALCULATED | **bank 5** | sampling complete | `cb_e*`, `cb_flags` | `act_dmg_lo/hi` | yes — **idempotent** | n/a | n/a | recompute | per-entry transient only |
| APPLIED | **bank 5** | `act_entry_done` clear | `cb_hp_*` | `cb_hp_*`, `cb_flags`, `act_entry_done` | **no** | n/a | n/a | **skipped** | HP written exactly once |
| PRESENTED | bank 4 | phase ANIM | all | `bt_*`, `anm_*`, **never `cb_*`** | yes | n/a | `cb_recompose` clears claim | **re-entry permitted** | no mutation |
| COMPLETED | bank 4 | `bt_timer` = 0 | `act_actor` | latches, `anm_subject`, `cb_turn` stage | no | — | — | witness mismatch rejects | latches clear |
| ADVANCED | **bank 5** | witness matches, ACTED clear | `cb_flags` | `cb_flags`, `cb_turn` | no | — | — | **ACTED test rejects** | turn consumed once |

### 7.2 Commitment and application boundary

> **COMMITMENT is where cost is paid and `act_committed` is raised. APPLICATION is where HP moves. They are deliberately different boundaries with different guards.**

**Atomicity rule:** cost application, RNG progression, outcome calculation and state mutation are **not one atomic unit**. The addendum forces the split — RNG sampling is resumable (§2.1 rejection budget) and presentation may re-enter. The correct boundaries are:

- **Atomic within one bank-5 invocation:** `{validate → commit → pay cost}`. Must not be interruptible; a partial cost is unrecoverable.
- **Atomic within one entry:** `{apply HP → KO check → set act_entry_done}`.
- **Not atomic:** sampling. A rejected-draw budget exhaustion suspends with **C clear and no state consumed** (`range_reject`, `combat_sched.s:671`).

### 7.3 Exactly-once argument

| mutation | guard | granularity | why it holds |
|---|---|---|---|
| cost deduction | `act_cost_paid` | action | set **in the same code path as the deduction**, tested first (R18) |
| HP application | `act_entry_done` | **entry** | a flag, not a mask — only one entry is ever in flight (addendum §1.5) |
| turn consumption | `CB_F_ACTED` + witness | turn | `complete_turn` tests both |
| new action start | `act_committed` | action | input handler refuses while set |

**The replay argument:** presentation may re-enter PRESENTED arbitrarily often. Every re-entry re-reads; the four latches are cleared only in `bt_anim_tick`'s completion branch, which runs once because it is gated on `dec bt_timer` reaching zero. **R25 forbids the presentation touching any latch**, and NC-14 breaks exactly this.

### 7.4 Obsolete actions must not resume against a replacement instance

Formation replacement re-establishes all four enemy slots unconditionally. An in-flight action whose `act_target` is 4–7 would resolve against a **new instance with the same slot index**. The required contract:

> **`cb_recompose` must clear `act_committed`, `act_cost_paid` and `act_hit_idx`, and set `act_actor := CB_EMPTY`, when `BT_F_NEWFORM` is consumed.** It already clears `anm_subject`; extending it to the action latches costs no RAM and is the only place the boundary exists.

**The rejected design** — comparing the incoming formation's `(definition id, slot presence)` against the outgoing one's — was rejected at 022-C's interim review and must not return: two instances may share both and differ in every mutable field.

**Scheduler and presentation ownership preserved:** the resolver writes `cb_hp_*`, `cb_flags` ALIVE, `act_*` and status. It **never** writes `cb_turn`, `cb_order`, `act_actor` or `anm_subject`. The initiative cursor advances only in `do_select`/`complete_turn`.

---

## 8. Proposed physical damage specification

### 8.1 Inputs

| input | exact source | note |
|---|---|---|
| attacker slot *a* | `act_actor` | published by `do_select` |
| target slot *t* | `act_tseq[act_hit_idx]` | **not `act_target`** — R22 |
| ATK | `cb_eatk, x` | base statistic; **not equipment-adjusted** (D8) |
| DEF | `cb_edef, x` | " |
| AGI | `cb_eagi, x` | both combatants |
| LCK | `cb_elck, x` | attacker only |
| MAG / RES | `cb_emag`, `cb_eres` | magical pipeline |
| defending | `cb_flags & CB_F_DEFEND` | |
| row | **no source** | **D5 blocks R08** |
| `power`, accuracy, element, hit count | **no source** | **D10**; ordinary attack can hard-code `power = 16`, `acc = 90`, `hits = 1`, element neutral |

**Definition vs instance:** `cb_id` holds an *enemy definition id* — "there is no per-instance authored record" (`combat.s:413-415`). Mutable instance state is the `cb_*` arrays; immutable definition data is `bt_edef_*` in bank 6. **A formation repeating a definition in two slots produces two independent instances.**

### 8.2 Damage calculation — complete specification

```
    ; ---- inputs: a (attacker slot), t (target slot), power (u8, sixteenths)
 1  raw   = (cb_eatk[a] * power) >> 4              ; 16 = ×1.0
 2  raw   = min(9999, raw)                         ; upper clamp, R09
 3  red   = cb_edef[t] >> 1                        ; truncating, R11
 4  dmg   = raw - red                              ; MAY GO NEGATIVE — signed
 5  if dmg < 0: dmg = 0                            ; floor at zero, NOT at 1
 6  if back_row(a) and melee:  dmg = dmg >> 1      ; R08 — BLOCKED, D5
 7  if back_row(t) and melee:  dmg = dmg >> 1      ; R08 — BLOCKED, D5
 8  dmg = (dmg * elem_num) / elem_den              ; neutral ⇒ unchanged
 9  dmg = min(9999, dmg)
10  if critical:  dmg = (dmg * 3) >> 1             ; R06, ×3/2
11  dmg = min(9999, dmg)
12  if defending(t): dmg = dmg >> 1                ; R20
13  if fully_negated: dmg = 0                      ; the ONLY route to zero
14  else:             dmg = max(1, dmg)            ; ONCE, LAST — R10
15  cb_hp[t] = sat_sub(cb_hp[t], dmg)              ; saturating at 0, R12
```

**Ordering is load-bearing and follows the addendum, not the assessment.** Three divergences from assessment §7.4, each justified:

- **Step 5 floors at 0, not 1.** §7.4 ended with `clamp(1, 9999)`; addendum §2.4 **[BINDING]** says intermediate clamps bound **only the upper end**, because a lower clamp "would turn a legitimately-zero intermediate into 1 before the negation branch could be consulted". The minimum of 1 appears once, at step 14.
- **The group halving (not shown — no group abilities in scope) goes after the defender's reduction and before row and element** (addendum §2.4).
- **Negation precedes reaction** (addendum §2.8).

**Magical pipeline** (R02 / §7.5): identical with `cb_emag[a]` for ATK, `cb_eres[t]` for DEF, and **steps 6–7 omitted** — row does not affect magic (R08).

### 8.3 Constants — every one unratified

| constant | proposed | status |
|---|--:|---|
| `power`, ordinary attack | 16 | **D1** |
| DEF divisor | 2 | **D1** |
| critical multiplier | 3/2 | **D1** |
| damage ceiling | 9999 | **[BINDING]** (addendum §2.4) |
| minimum damage | 1 | **[BINDING]** (addendum §2.5) |

---

## 9. Proposed accuracy and critical rules

### 9.1 Accuracy

```
    hit = ability_accuracy                          ; 90 ordinary
        + (cb_eagi[a] - cb_eagi[t]) / 4             ; SIGNED, truncating
        - (BLIND_PENALTY if blind(a))               ; 40
    hit = clamp(5, 99, hit)                         ; AFTER all terms — R13
    miss if rng_range(100) >= hit
```

**R13 is [BINDING] and the clamp must be applied after all three terms**, never term by term. Raw range **−13 … +153** (addendum §2.3), so the intermediate requires a signed 16-bit accumulator or a sign-tracked 8-bit one.

**Floor 5 / ceiling 99: nothing is ever a guaranteed hit or a guaranteed miss.** This is an explicit design property, not a clamp of convenience, and §21's AR family must pin both ends.

### 9.2 Critical

```
    crit = CRIT_BASE + cb_elck[a] / 4               ; 2 + lck/4
    crit = clamp(0, CRIT_CAP)                       ; cap 25
    critical if rng_range(100) < crit
```

Unsigned throughout; max 2 + 63 = 65, capped to 25. **Healing is never critical and never misses** (R15).

### 9.3 Probability representation and RNG policy

`rng_range(100)` maps to `range_reject` with `A = 100`, which is inside its documented bound `2 ≤ n ≤ 128` (`combat_sched.s:646`). Accuracy and critical both use `n = 100`; the threshold is `256 − (256 mod 100) = 200`, so **56 of 256 raw values reject** — a 21.9% per-draw rejection rate against a retry budget of 4 (`RNG_RETRY_BUDGET = 4`, `combat_sched.s:59`). Probability of budget exhaustion ≈ `0.21875⁴ ≈ 0.23%`.

> **D7 — THE MISS POLICY IS SUBMITTED, NOT ASSUMED.** Addendum §2.1 **[BINDING]** states critical is drawn "only if the hit landed". It is **silent on damage variation after a miss** because §2.1 does not include damage variation at all. The engineering recommendation is: **a miss consumes exactly one logical sample (accuracy) and nothing else.**

### 9.4 Damage variation

**Not in the recovered design.** Neither `BATTLE_SYSTEM_DESIGN.md` §2 nor addendum §2.1 mentions it; §2.1's per-entry order is accuracy → critical → status → mark with no variation step. **Recommendation: do not introduce it in M2-F.3** (D6). Adding it later costs one draw per entry and extends §2.1's order, which is a binding document amendment.

---

## 10. Proposed healing semantics

```
    heal = (cb_emag[a] * power) >> 4 + ability_flat
    heal = min(9999, heal)
    heal = heal >> 1          if group toggle active
    hp_max = (t < 4) ? pty_hpmax[t] : bt_edef_hp[cb_id[t]]
    cb_hp[t] = min(cb_hp[t] + heal, hp_max)        ; saturating, R12
```

| assessment | finding |
|---|---|
| magnitude representation | 16-bit, same pipeline as damage |
| recipient eligibility | `present(t) AND alive(t)` — **revival excluded (§22)**, so `targets_ko` is never set in M2-F.3 |
| current / maximum HP | `cb_hp_*`; **max from two different places** — `pty_hpmax_*` for slots 0–3, `bt_edef_hp_*` through window B for 4–7 |
| saturation | at `hp_max`, never above |
| invalid recipient | action **fully negated**, cost already paid, `act_flags` bit 2 set |
| full-HP recipient | heal computes, saturates to zero effect, **turn still consumed, cost still paid** |
| zero-effect healing | legal and distinguishable: `act_dmg` non-zero, HP delta zero |
| completion | identical path; no special case |
| resource costs | identical: paid at COMMIT under `act_cost_paid` |

> **Healing must not silently revive.** `cb_flags & CB_F_ALIVE` gates the recipient; a KO'd combatant is not a legal target of a non-revival ability. **The HP write and the ALIVE bit are separate**, so healing a KO'd target cannot clear-and-set by accident — but only if eligibility is checked **before** the HP write, which is why it belongs in VALIDATED and not in APPLIED.

### 10.1 Boundary comparison

| | Alternative A — fixtures only | Alternative B — wired to an existing action |
|---|---|---|
| scope | `cb_heal` in bank 5, no caller | wired to the existing ITEM command |
| ability-system expansion | none | **none** — ITEM already reaches `bt_begin_anim` (`battle.s:1915-1919`) |
| authentic controller qualification | **impossible** — no input path reaches it | **possible** — A, ITEM, A |
| risk | an unreachable path with no caller **rots unnoticed** — the exact failure 020-E.2 and `BT_F_CURSOR` both produced | ITEM's semantics become "heal", which is a player-facing change |

> **Recommended: Alternative B, wired to ITEM**, with fixtures retained for the boundary cases B cannot reach (full HP, KO'd recipient, invalid target). The decisive argument is this project's own record: **a capability with no caller is indistinguishable from a broken one**, and §21's PS family cannot produce authentic evidence for a path no controller input reaches. ITEM is already a no-op placeholder that plays an animation and publishes a message, so the change replaces a placeholder rather than displacing a mechanic. **Player-facing — Executive disposition required (D11).**

A third boundary exists and is **not** preferable: wiring healing to a MAGIC submenu entry. It requires ability records (D10), which is unauthorized ability-system expansion.

---

## 11. Proposed defending semantics

| aspect | proposal | basis |
|---|---|---|
| activation | `bt_command_chosen` DEFEND arm sets `cb_flags[act_actor] |= CB_F_DEFEND` | `battle.s:1906-1913` already handles DEFEND |
| mitigation | **×1/2 incoming damage**, step 12 | R20 |
| categories | **all** incoming damage, physical and magical | R20 |
| ordering | **after** critical, **before** the minimum of 1 | §8.2 steps 10–14 |
| rounding | `lsr`, truncating | R11 |
| **expiration** | **when the actor's turn is REACHED in `cb_order`, acted on or not** | **R21, ratified**, supersedes assessment §7.8 and §8.5 |
| turn boundary | cleared in `do_select` at the point the cursor reaches the slot | |
| round boundary | no separate action — reaching the turn is the trigger | |
| cancellation | DEFEND cannot be cancelled once confirmed: it commits immediately | |
| knockout | KO clears ALIVE; DEFEND is irrelevant to a KO'd combatant and **need not be cleared** | |
| formation replacement | `cb_initialize` writes `cb_flags` wholesale — **DEFEND cleared by construction** | `combat.s:440` |
| battle exit | overlay reclaimed at `load_scene`; no persistence | |

**Duration is representable in the existing lifecycle with no new state.** `CB_F_DEFEND` already exists ($08) and `do_select` already visits each slot in `cb_order`. Expiry is **two instructions** in `do_select`'s `found:` path: `lda cb_flags,x / and #<~CB_F_DEFEND / sta cb_flags,x`.

**No general status-effect system is introduced.** DEFEND is a flag bit, not a `cb_st_*` nibble; the four status bytes stay write-only.

---

## 12. Proposed HP and MP cost semantics

| aspect | proposal |
|---|---|
| MP cost representation | `cost_mp`, 8-bit, **in the ability record — D10**. Party only (`pty_mp_lo/hi`); **enemies pay no MP** (R19) |
| HP cost representation | `cost_hp`, 8-bit; party `pty_hp_*`/`cb_hp_*`, enemies `cb_hp_*` |
| affordability | checked **at MENU** (an unaffordable ability is not selectable) **and again at VALIDATED** |
| **may HP cost reach zero?** | **No — R17: may not reduce the payer below 1.** An HP cost cannot be suicide |
| commitment timing | **at COMMIT, before the first entry**, in the same code path as `act_cost_paid := 1` |
| underflow prevention | saturating subtract with a floor of 1 for HP, 0 for MP |
| duplicate payment | `act_cost_paid` tested **first** (R18) |

### 12.1 Resource-cost state-transition table

| outcome | cost paid? | turn consumed? | `act_committed` | notes |
|---|---|---|---|---|
| command cancelled in SUBMENU | **no** | **no** | never set | nothing committed |
| target cancelled in TARGET | **no** | **no** | never set | |
| unaffordable at MENU | **no** | **no** | never set | not selectable |
| unaffordable at VALIDATED | **no** | **no** | not set | race only; refuses |
| invalid target at VALIDATED | **no** | **no** | not set | refuses before commit |
| **target invalidated after COMMIT** | **yes** | **yes** | set | fully negated; `act_flags` b2 |
| **action hits** | yes | yes | set | |
| **action misses** | **yes** | **yes** | set | a miss costs the resource |
| **zero-effect** (full-HP heal) | **yes** | **yes** | set | |
| **actor KO'd mid-action** | **yes** | **yes** | set | cost already paid; remaining entries negated |
| formation replacement mid-action | **yes, not refunded** | **no** | **cleared by `cb_recompose`** | §7.4 |
| battle exit mid-action | yes, not refunded | no | overlay reclaimed | |

> **Three rows need ratification: a miss, a zero-effect action, and a post-commit invalidation all pay.** The assessment implies it ("cost already paid", line 1172) but never states it as a rule. **D12.**

**Qualification boundary:** costs should be qualified with **deterministic fixtures** before any spell or skill integration, because only MP-costing abilities exercise `pty_mp_*` and no such ability exists.

---

## 13. Proposed knockout semantics

**Recommendation: no dedicated knockout state.** The existing HP + `CB_F_ALIVE` contract is sufficient, and `init_party` already demonstrates the representation — a member at zero HP **enters the battle incapacitated** (`combat.s:318-331`): `CB_F_LIVE` without `CB_F_ALIVE`.

| aspect | proposal |
|---|---|
| HP saturation | at **0**, never wrapping (R12) |
| representation | `cb_hp == 0` **and** `CB_F_ALIVE` clear. **Both**, because the flag is what `schedulable` reads |
| immediacy | `CB_F_ALIVE` cleared in the same code path as the HP write that reached zero |
| eligibility revalidation | **none needed** — `schedulable` (`combat_sched.s:446`) reads `cb_flags` every `do_select` |
| target invalidation | a later entry's target is re-read from `act_tseq`; a dead target is **fully negated**, not redirected (single-target redirect is assessment §7, **not in scope**) |
| scheduled actor becomes unavailable | `do_select` skips it: `jsr schedulable / bcs found / iny` |
| preventing a KO'd actor acting | `schedulable` + `cb_sync_actor`'s `act_actor != CB_EMPTY` gate |
| round participation | `participates` (`combat_sched.s:430`) unchanged |
| acted-state | unchanged — KO does not set `CB_F_ACTED` |
| presentation sync | **KO'd member keeps its sprite.** No KO pose exists in the ten authored poses |
| formation replacement | `cb_initialize` re-establishes ALIVE from authored HP; **an authored HP of 0 is unrepresentable** (compiler refuses), so an enemy is always alive at init |

### 13.1 The seven required cases

| # | case | behaviour | risk |
|--:|---|---|---|
| 1 | target KO'd before its scheduled turn | `do_select` skips; cursor advances | **none** — already implemented |
| 2 | **last enemy KO'd** | `both_sides_live` returns C clear → **safe hold**, round does not advance | **none** — victory excluded (§22), the hold is the accepted behaviour |
| 3 | **last party member unavailable** | same safe hold | **none** |
| 4 | sparse populations | slot index decides field placement; holes are `CB_F_LIVE` clear | **none** |
| 5 | repeated targeting of an obsolete combatant | each entry re-reads `act_tseq`; dead ⇒ negated | needs the negation branch |
| 6 | formation replacement after resolved damage | all four slots re-established at full authored HP | **§7.4 latch clearing required** |
| 7 | battle exit after resolved damage | **party HP persists** (`pty_hp_*` is permanent BSS); enemy state is discarded | **D13 — is damage written back to `pty_hp_*`?** |

> **D13 is the most consequential unasked question in the assignment.** `cb_hp_*` is overlay state reclaimed at `load_scene`. If the resolver writes only `cb_hp_*`, **combat damage vanishes when the battle ends** and no exploration consequence exists. If it writes `pty_hp_*`, it must call `party_put` — which `HostBattleSceneContract` forbids **in `battle.s`** but not in bank 5. **Recommendation: the resolver writes `cb_hp_*` during the battle and a single write-back at `BT_PHASE_EXIT` commits party HP through `party_put` from bank 5.** Headquarters disposition required.

---

## 14. Exact proposed RNG draw ordering

### 14.1 Recovered generator facts

| property | value | source |
|---|---|---|
| algorithm | xorshift32, shifts **(8, 9, 23)** | `combat_sched.s:582` `xorshift32_c` |
| state | `rng_state`, 4 bytes, overlay | `ram_world.s` |
| seed | `cb_seed` mixes `frame_count`, map, player metatile over `rng_state`; literal `$2C9EA17B` is the **deterministic fallback** when the mix yields zero (1 in 2⁴⁰) and the `CB_QUALIFY_SEED` override | `world.inc:519-534` |
| bounded sampler | `range_reject`, **`2 ≤ n ≤ 128`**, threshold `256 − (256 mod n)` | `combat_sched.s:646-676` |
| rejection | retry budget **4**; exhaustion returns **C clear, no sample, nothing consumed** | `RNG_RETRY_BUDGET`, `combat_sched.s:59` |
| continuation | the slice is resumable — "the caller must treat this as *no sample yet*" | `combat_sched.s:668` |
| reduction | `reduce`, modulo ladder | `combat_sched.s:718` |
| accounting | `inc rng_calls` **twice** in `roll_one`: past `bcc no` (range sample) and after `sta cb_tie, x` (tie sample) | `combat_sched.s:269, 280` |
| initiative ordering | two draws per present combatant, ascending index | R26 |

### 14.2 Proposed new consumers

| consumer | purpose | range | precondition | sequence position | conditional? | rejection | max work / iteration | continuation | on cancel |
|---|---|--:|---|---|---|---|---|---|---|
| **RC-1 accuracy** | hit or miss | 100 | entry open, target alive | **first** per entry | **unconditional** per entry | budget 4, then suspend | 4 raw draws | resumes at same entry | impossible — post-commit |
| **RC-2 critical** | critical or not | 100 | **RC-1 landed** | **second** per entry | **yes — skipped on a miss** | budget 4, then suspend | 4 raw draws | " | " |

**Two consumers only.** No status draw (no status effects, §22), no mark draw (Resonance excluded), no AI draw (enemy AI excluded), no variation draw (D6 recommends against).

### 14.3 Consumption matrix

| scenario | logical samples | `rng_calls` delta | raw draws (worst) |
|---|--:|--:|--:|
| round initialization, 8 present | 16 | **+16** | 16 × 4 = 64 |
| **hit, no critical** | 2 | **+2** | 8 |
| **hit, critical** | 2 | **+2** | 8 |
| **miss** | **1** | **+1** | 4 |
| invalid action (refused at VALIDATED) | 0 | **0** | 0 |
| cancellation | 0 | **0** | 0 |
| **healing** | **0** | **0** | 0 — never misses, never criticals (R15) |
| **defending** | 0 | **0** | 0 |
| zero-effect action | as its kind | " | " |
| fully negated after commit | **0** | **0** | 0 — evaluation never reached |
| **suspended sampling** | **0** | **0** | up to 4, **none counted** |
| three-hit attack, all land | 6 | **+6** | 24 |
| three-hit attack, middle misses | 5 | **+5** | 20 |

### 14.4 Binding contract preservation

| requirement | how it holds |
|---|---|
| one increment per completed logical sample | the resolver copies `roll_one`'s shape: `inc rng_calls` past the acceptance branch only |
| no increment for a rejected raw draw | `range_reject` loops internally; the caller sees one result |
| no increment for a suspended sample | C clear ⇒ the `inc` is not reached |
| modulo-256 wrapping | `inc` on a byte; natural |
| no unbounded rejection loops | budget 4, enforced in `range_reject` |
| unbiased continuation | the suspended slice consumed **no** state |
| **no presentation-owned combat RNG** | R25 — PRESENTED may not "cause a second roll of any kind"; NC-08 breaks it |
| initiative algorithm unchanged | the resolver adds no draw before or inside `roll_one` |

> **Preserving the initiative algorithm is not preserving absolute future RNG state.** After a legitimate accuracy draw the generator has advanced; round 2's initiative values will differ from a build with no resolver. §21's RG family must assert the **algorithm** against controlled seeds, never a fixed downstream state.

### 14.5 Independently calculated expected-outcome vectors

Computed offline from the documented shifts (8, 9, 23), left-shift form, 32-bit:

| step | `rng_state` (hex) | raw byte | `n` = 100, thr = 200 | verdict | value |
|--:|---|--:|---|---|--:|
| seed | `2C9EA17B` | — | — | — | — |
| 1 | `C3A4F97B`† | `7B` = 123 | 123 < 200 | **accept** | 123 mod 100 = **23** |

† **These vectors are ANALYTICAL and INCOMPLETE.** Reproducing `xorshift32_c`'s exact byte order requires executing it; §25 permits offline calculation but the shift *direction and byte order* are implementation details I inspected rather than ran. **The vectors above must be regenerated by the independent reference implementation `tools/qualify_production_rng.py` already uses** (which measured 5/5 on R4) before any qualification cites them. Recorded as an **incomplete investigation**, per §24 of the assignment.

---

## 15. Numerical range and overflow analysis

| quantity | min | max | width | signed? | risk |
|---|--:|--:|---|---|---|
| `cb_eatk`, `cb_edef`, `cb_eagi`, `cb_elck` | 1 | 255 (demo 99) | u8 | no | — |
| `cb_eatk × power` | 0 | **255 × 255 = 65,025** | **u16** | no | **fits u16 exactly; 65,535 is the ceiling with 510 to spare** |
| `>> 4` | 0 | 4,064 | u16 | no | — |
| `red = edef/2` | 0 | 127 | u8 | no | — |
| `raw − red` | **−127** | 4,064 | **i16** | **YES** | **step 4 is the one subtraction that goes negative** |
| after × 3/2 | 0 | **9,999 × 3 = 29,997** | **u16** | no | **fits u16; the clamp at step 9 bounds the input to 9,999 — this is exactly why R09 clamps after each stage** |
| `cb_hp` | 0 | 9,999 | u16 | no | — |
| `hp − dmg` | — | — | u16 | no | **saturating; never wraps** (R12) |
| `acc + (agi_a−agi_t)/4 − 40` | **−13** | **+153** | **i16** | **YES** | addendum §2.3; **clamp after all terms** |
| `(agi_a − agi_t)` | **−254** | +254 | **i16** | **YES** | `/4` truncates **toward zero**, so −3/4 = 0 not −1 |
| `crit = 2 + lck/4` | 2 | 65 | u8 | no | capped to 25 |

**Signed requirements — exactly two places:** step 4 of the damage pipeline, and the accuracy accumulator. Everything else is unsigned.

**Division requirements:** all by powers of two (`>>1`, `>>4`, `>>2`, `>>3`) **except** `× 3 / 2`, which is `(x·3) >> 1` — a shift, an add and a shift. **No general division is needed.** `elem_num/elem_den` would need one, but a neutral element is 1/1 and no elemental affinities are in scope (§22).

**Integer rounding bias:** truncation toward zero biases every stage **downward**. With four truncating stages the worst-case cumulative loss is ~3 damage points at small magnitudes — which the minimum of 1 (R10) masks at the low end. **Not corrected; recorded.**

### 15.1 Independently calculated example vectors

Hand-computed from §8.2, using the assessment's own §8 figures (ROWAN ATK 28, SABLE ATK 14, GRUB DEF 10, BOSS DEF 26):

| # | case | inputs | working | expected |
|--:|---|---|---|--:|
| V1 | **ordinary** | ROWAN→GRUB, power 16, no crit, no defend | raw = 28·16>>4 = 28; red = 10>>1 = 5; 28−5 = 23; max(1,23) | **23** |
| V2 | **critical** | V1 + critical | 23 → (23·3)>>1 = 69>>1 = **34** (truncating, not 34.5) | **34** |
| V3 | **defending** | V1 + target defending | 23 >> 1 = **11** | **11** |
| V4 | **crit + defend** | V1 + both | (23·3)>>1 = 34; 34>>1 = **17** | **17** |
| V5 | **negative intermediate** | SABLE→BOSS, power 16 | raw = 14·16>>4 = 14; red = 26>>1 = 13; 14−13 = 1; max(1,1) | **1** |
| V6 | **deeply negative** | ATK 1 → DEF 255, power 16 | raw = 1; red = 127; 1−127 = **−126** → floor 0 → max(1,0) | **1** |
| V7 | **maximum, demo range** | ATK 99, power 28, DEF 1, critical | raw = 99·28>>4 = 2772>>4 = 173; red = 0; (173·3)>>1 = 519>>1 = **259** | **259** |
| V8 | **maximum, absolute** | ATK 255, power 255, DEF 1, critical | raw = 65025>>4 = 4064; red = 0; clamp 4064; (4064·3)>>1 = 12192>>1 = 6096 | **6,096** |
| V9 | **ceiling probe** | raw clamped at 9,999, critical | (9999·3)>>1 = 29997>>1 = 14998 → clamp **9,999** | **9,999** |
| V10 | **fully negated** | any, `act_flags` b2 set | step 13 | **0** |
| V11 | **accuracy, equal AGI** | acc 90, agi 22 vs 22, not blind | 90 + 0 − 0 = 90 → clamp(5,99) | **90** |
| V12 | **accuracy, extreme deficit** | acc 90, agi 1 vs 255, blind | 90 + (−254)/4 − 40 = 90 − 63 − 40 = **−13** → clamp | **5** |
| V13 | **accuracy, extreme surplus** | acc 90, agi 255 vs 1, not blind | 90 + 254/4 = 90 + 63 = 153 → clamp | **99** |
| V14 | **critical, max LCK** | CRIT_BASE 2, lck 255 | 2 + 63 = 65 → clamp(0,25) | **25** |
| V15 | **healing saturation** | hp 170/180, heal 40 | min(170+40, 180) | **180**, delta 10 |
| V16 | **healing, full HP** | hp 180/180, heal 40 | min(220, 180) | **180**, delta **0** |
| V17 | **KO** | hp 20, dmg 23 | sat_sub(20, 23) | **0**, ALIVE cleared |
| V18 | **HP cost floor** | hp 15, cost_hp 30 | R17: may not reduce below 1 | **refused at VALIDATED** |

**V12 and V13 are the §2.3 clamp endpoints and V6 is the negative-intermediate case** — the three vectors a term-by-term clamp would get wrong.

---

## 16. RAM and overlay assessment

### 16.1 Current ownership — binding ledger confirmed by measurement

| resource | accepted | measured | verdict |
|---|--:|--:|---|
| zero page | 166 | 166 | **held** |
| BSS | 694 | 694 | **held** |
| committed internal RAM | 1,628 | 1,628 | **held** |
| unallocated RAM | 420 | 420 | **held** |
| reservation draw | 105/124 | 105/124 | **held** |
| protected unreserved surplus | 13 | 13 | **untouched** |
| combat overlay | 235/288 | `CBV_SIZE` = 235 | **held** |
| protected overlay surplus | 53 | `CBV_SPARE` = 53 | **untouched** |

### 16.2 Proposed storage — **zero new allocation**

| need | proposed storage | new bytes |
|---|---|--:|
| action identity, stage, cursor, hit count | `act_ability`, `act_stage`, `act_hit_idx`, `act_hits` | **0** |
| magnitude | `act_dmg_lo/hi` | **0** |
| outcome bits | `act_flags` | **0** |
| exactly-once latches | `act_cost_paid`, `act_committed`, `act_entry_done` | **0** |
| target sequence | `act_tseq` | **0** |
| back row | **`CB_F_SPARE`, bit 6 of an existing byte** | **0** — D5 |
| damage intermediates | **see §16.3** | **0 or 1** |
| **total** | | **0** |

### 16.3 The one contested reuse

| field | 1. symbol/address | 2. current owner | 3. proposed owner | 4. current lifetime | 5. proposed lifetime | 6. simultaneous access? | 7. mapper/IRQ | 8. live-range evidence | 9. disposition |
|---|---|---|---|---|---|---|---|---|---|
| `cmb_a + 0..7` | `cbv_base+204..211` | **scheduler** — `sort_n`, `sort_i`, `sort_j`, `sort_key`, `roll_slot`, `roll_left`, `rng_n`, `rng_thr` | resolver damage intermediates | one `cb_entry` invocation | one resolver invocation | **`rng_n`/`rng_thr` are live INSIDE `range_reject`, which the resolver calls** | none — overlay RAM, bank 5 maps itself | **CONFLICT: not established.** The sort/roll aliases are safe (different stages); **`cmb_a+6`/`+7` are not** | **D9 — Headquarters** |
| `cmb_prod + 0..2` | `+212..214` | `rng_v`, `rng_m`, `rng_nm1` | 16/32-bit product | inside `range_reject` | across the multiply | **same conflict** | none | not established | **D9** |
| `cmb_prod + 3` | `+215` | **nothing** | resolver | — | — | no | none | **free** | engineering |

> **The arithmetic workspace is named for arithmetic and is 11/12 occupied by the scheduler.** `combat_sched.s:70-76` says it plainly: "`cmb_a`..`cmb_h` is eight bytes and the scheduler needs eleven, so the last three sit in `cmb_prod`".

**Three alternatives, with a recommendation:**

| | approach | cost | risk |
|---|---|---|---|
| **W-A** | use `tmp0`–`tmp7` (main-thread scratch, callers own) for damage intermediates and reserve `cmb_*` for the RNG | **0 bytes** | `wtext_cursor` uses `cnt0`/`cnt1` and `tmp0`/`tmp1` are the live text cursor — but **no text is rendered inside a resolver invocation**, and `tmp7` is the one byte `wtext` never touches |
| **W-B** | sequence the resolver so no damage intermediate is live across an RNG call | 0 bytes | forces sampling **before** calculation — which §7 already does (SAMPLING precedes CALCULATED) |
| **W-C** | draw 4–6 bytes from the 53-byte overlay surplus | **4–6 bytes of protected surplus** | **§14 of the assignment forbids treating the surplus as available** |

> **Recommended: W-A combined with W-B.** The lifecycle already orders SAMPLING before CALCULATED, so the conflict is avoidable by construction rather than by allocation, and `tmp0`–`tmp7` are documented main-thread scratch that the caller owns. **W-C is not requested.**

### 16.4 Resource delta table

| resource | before | after | delta |
|---|--:|--:|--:|
| zero page | 166 | 166 | **0** |
| BSS | 694 | 694 | **0** |
| overlay | 235/288 | 235/288 | **0** |
| reservation draw | 105/124 | 105/124 | **0** |
| surplus (13 / 53) | intact | intact | **0** |
| stack high-water | 23 | **24–26 est.** | **+1 to +3** — §18 |

**No allocation or aliasing request is made.** D5 (one existing flag bit) and D9 (a lifetime clarification) are dispositions, not allocations.

---

## 17. PRG banking and code placement

| bank | role | accepted | measured | free |
|--:|---|--:|--:|--:|
| 4 | presentation | 2,750 | **2,750** | 5,442 |
| 5 | combat execution | 1,562 | **1,562** | **6,630** |
| 6 | battle resources (window B, data) | 3,417 | — | 4,775 |
| 63 | world code | 4,305 | 4,305 | ceiling 4,310 |
| fixed-bank cumulative | | 78/83 | 78/83 | **5 protected** |
| recovered bank-4 | | 23 | 23 | **protected** |

### 17.1 Placement evaluation

| criterion | bank 5 | bank 4 |
|---|---|---|
| existing responsibility | **combat execution** — the round machine, generator, range mapper | presentation |
| RNG helpers co-located | **yes** — `range_reject`, `reduce`, `xorshift32_c` are bank-5 local | **no** — would need duplication or a nested far call |
| `cb_*` write authority | already writes `cb_flags`, `cb_init`, `cb_tie` | **R25 forbids it writing any `cb_*`** |
| `HostBattleSceneContract` | **unaffected** — the assertion names `battle.s` | **would require semantic replacement** |
| far-call requirement | **one existing call per frame** via `battle_frame` | one existing call per frame |
| **nesting risk** | **none** — the resolver is reached from the existing stage dispatch | writing to bank 5 from bank 4 would **nest**, which is **unqualified and forbidden** |
| fixed-bank dependency | the existing 18-byte trampoline; **no new dispatch** | same |
| free space | 6,630 | 5,442 |

> **Bank 5, decisively.** Three independent arguments converge: the RNG helpers are already there, R25 forbids the presentation writing `cb_*`, and the inherited host assertion forbids `battle.s` naming `party_put`. A bank-4 resolver would need a nested far call to reach the sampler — **and nesting has never executed in production and is explicitly unqualified.**

### 17.2 Estimated deltas

| component | estimate | basis |
|---|--:|---|
| 8×8→16 multiply | 60–90 B | no general multiplier exists anywhere in `src/` — **measured: zero `.proc` matching mul/div** |
| damage pipeline (§8.2 steps 1–15) | 300–420 B | 15 stages, mostly shifts and clamps |
| accuracy + critical | 180–260 B | two signed accumulators, two clamps, two `range_reject` calls |
| healing | 120–170 B | shares the multiply; dual max-HP source |
| cost resolution | 150–220 B | affordability, saturating deduct, floor-at-1 |
| KO processing | 80–120 B | HP zero test, ALIVE clear |
| validation | 120–180 B | actor, target, eligibility |
| entry walk + guards | 200–300 B | `act_tseq`, five-bit clear, three latches |
| defend expiry in `do_select` | **8 B** | three instructions |
| **total bank 5** | **1,220–1,760 B** | → **2,782–3,322 of 8,192** |
| **bank 4** | **40–80 B** | commit call site, latch clearing at I-3 |
| **bank 6 data** | **0 or 24–60 B** | 0 if the attack is hard-coded; D10 if ability records are authorized |
| **fixed bank 63** | **0 B** | no new dispatch — `battle_frame` already far-calls bank 5 |
| **CHR** | **0 B** | no new graphics |

**No new fixed-bank dispatch is introduced**, and the 23 protected recovered bank-4 bytes and 5 protected fixed-bank bytes are **not consumed**. The linker configuration is **not modified**.

---

## 18. Execution-cost assessment

**All figures are analytical estimates with stated assumptions, not measured implementation results.** Uncertainty ±30% unless noted; 6502 at 1.79 MHz, 29,780 cycles/frame.

| operation | estimate | assumption | uncertainty |
|---|--:|---|---|
| actor validation | 40–60 | 3 loads, 3 compares | ±20% |
| target validation | 50–80 | + `act_tseq` indirection | ±25% |
| cost affordability | 60–110 | 16-bit compare | ±25% |
| **8×8→16 multiply** | **180–260** | shift-and-add, 8 iterations | ±25% |
| `>> 4` on 16 bits | 32 | 4 × (`lsr`/`ror`) | ±10% |
| damage pipeline total | **550–800** | 15 stages, two multiplies worst case | **±35%** |
| **`range_reject`, accepted first draw** | **200–300** | `xorshift32_c` + threshold + `reduce` | ±30% |
| **`range_reject`, 4 rejections then suspend** | **800–1,200** | 4 × generator + compare | ±30% |
| accuracy calculation | 120–180 | signed accumulate + clamp | ±25% |
| critical calculation | 70–110 | unsigned + clamp | ±20% |
| healing arithmetic | 400–600 | multiply + dual max-HP source | ±35% |
| HP application, saturating 16-bit | 80–120 | | ±20% |
| MP application | 80–120 | | ±20% |
| KO processing | 60–100 | | ±25% |
| presentation sync | **0** | the existing `bt_anim_tick` path is unchanged | — |
| completion handling | **+20–40** | five latch clears at I-3 | ±20% |

### 18.1 Worst single resolver invocation

```
  validation            140
  commit + cost         260
  accuracy (worst)    1,200   ← 4 rejections
  critical (worst)    1,200   ← 4 rejections
  damage                800
  apply + KO            220
  entry overhead        150
                     ──────
  worst entry         3,970 cycles   (single hit)
```

Against the accepted **maximum sampled bank-5 invocation of 2,975** and a **worst sampled active frame of 11,539** with **18,241 cycles of remaining sampled margin**, a 3,970-cycle resolver entry is **comfortably inside the margin** — but it **raises the bank-5 maximum by roughly a third**, and that figure is a measurement obligation, not a prediction.

> **A multi-hit action must not resolve every entry in one invocation.** Three entries at 3,970 is 11,910 cycles, which alone approaches the worst *whole* sampled frame. **Recommendation: one entry per logical iteration**, which the `act_hit_idx` cursor already affords at zero cost. Multi-hit is out of scope (§22), so this is a forward constraint rather than a current requirement.

### 18.2 Arithmetic alternatives

| approach | PRG | RAM | precision | cycles | verdict |
|---|--:|--:|---|--:|---|
| **shift-and-add 8×8→16** | 60–90 B | 2–3 B scratch | exact | 180–260 | **recommended** — `power` is a sixteenths multiplier, so the multiply is unavoidable |
| **shift-only (power restricted to 2ⁿ)** | 20 B | 0 | exact but **restricts `power` to 16, 32, 8** | 40 | rejected — forecloses `power = 28` (assessment §7.4) |
| quarter-square table | 40 B + **512 B table** | 0 | exact | 90–130 | rejected — 512 B of bank 5 for ~130 cycles |
| division by constants | n/a | | | | **not needed** — all divisors are powers of two except ×3/2 |
| existing helpers | **none exist** | | | | measured: no `mul`/`div` proc in `src/` |

### 18.3 Preserved constraints

| constraint | how preserved |
|---|---|
| **one scene call per logical iteration** | the resolver is reached from the **existing** `battle_frame` dispatch; no second call |
| bounded execution | retry budget 4, one entry per iteration, no unbounded loop |
| mapper discipline | bank 5 is mapped by `far_call`; the resolver writes no mapper register |
| **NMI safety** | the resolver runs on the main thread, touches no `nmi_tmp*`, writes no PPU register |
| ordinary rendering | **no forced blanking** |
| **water vblank ≥ 100** | the resolver adds **no NMI work**; the margin is unaffected in principle. **But the 109-cycle figure moved on code relocation alone at M2-D** — so it is a **re-measurement obligation**, not a safe assumption |
| stack | estimated **24–26** of 256, from one additional `jsr` level inside bank 5 |
| VRAM queue | unchanged at 66/84 — the resolver queues nothing |
| far-call depth | **1**, unchanged; no nesting |

---

## 19. Presentation integration proposal

### 19.1 The accepted R4 contract — preserved in full

| binding requirement | effect of this proposal |
|---|---|
| authored resting positions during selection | **untouched** — `bt_ready_offset` is gone |
| no automatic active-turn displacement | **untouched** |
| highlight reflects valid ownership | **untouched** — `bt_load`'s guard and `cb_sync_actor` unchanged |
| no premature default highlighting | **untouched** |
| formation replacement invalidates highlighting | **untouched** |
| existing playback movements | **untouched** — the triangle `bt_adv` is unchanged |
| command/ability/target presentation | **untouched** |
| responsive cancellation without turn consumption | **untouched** — cancellation never reaches COMMIT |
| environment-only maintenance | **untouched** |
| exploration restoration | **untouched**, unless D13 adds a party write-back at EXIT |

### 19.2 Minimum integration for the Executive to verify functional combat

| capability | available today? | minimum change |
|---|---|---|
| **current HP display** | **YES** — `bt_status_all`/`bt_status_row` already draw HP from party state (`battle.s:764, 921`) | **it reads `pty_*`, not `cb_hp_*`** — see below |
| HP display synchronization | `bt_names_dirty` exists; a status-dirty equivalent is needed | **~20 B of bank 4** |
| damage feedback | `dmg_show` is **allocated** (`ram_world.s`) and unread | reuse, or rely on the HP figure changing |
| miss feedback | `bt_message` + a new `BT_MSG_MISS` string | **≤16 chars** (`WTEXT_MAX`) |
| healing feedback | the HP figure rising | none |
| defending feedback | `BT_POSE_DEFEND` already set | none |
| knockout presentation | **no KO pose exists** | **none authorized** — new graphics excluded |
| target-pointer eligibility | `bt_target_step` does not skip dead targets | **~30 B** |
| timing of state change vs playback | state changes at APPLIED, display refreshes at COMPLETED | — |

> **The single most important presentation finding: the status panel reads PARTY state, not combatant state.** `bt_status_row` draws `pty_hp_*`. If the resolver writes only `cb_hp_*` (§13's D13), **the Executive will see no HP change at all** and functional combat will be indistinguishable from the M2-D demonstration. **This makes D13 a prerequisite for Executive verification, not merely a persistence question.**

**Mandatory functional synchronization:** the status panel must display the value the resolver mutates. **Two ways:** have `bt_status_row` read `cb_hp_*` during a battle (≈30 B of bank 4, no persistence), or write back to `pty_hp_*` (D13, gives persistence). **Recommendation: the latter**, because it answers §13 case 7 at the same time.

**Discretionary and NOT proposed:** damage numerals, a KO pose, shake effects, a new indicator, interface redesign.

**Queue budget:** a status-panel refresh costs **48 of 84** bytes (the measured names-redraw figure). `bt_update` already writes **at most one text update per frame**; adding a status refresh must respect that — **two queued writes in one battle frame exceed 84 and one would simply not appear.**

### 19.3 Player-facing decisions requiring Executive disposition

**D11** ITEM becoming a functional heal; **D14** whether a miss shows a message; **D15** how a knocked-out party member is shown, given that no KO pose exists.

---

## 20. Regression reconciliation ledger

**Inventory: 1,437 exact test identities.** Battle and combat coverage: `tests/test_emulated_battle.py` (16 classes, 89 tests), `tests/test_emulated_combat.py` (10 classes, 39 tests).

### 20.1 Affected assertions — individually identified

| test identity | original obligation | original assertion | conflict | proposed replacement | preserved obligation | discrimination |
|---|---|---|---|---|---|---|
| `HostBattleSceneContract.test_no_command_writes_party_state` (`test_host_world.py:5194`) | §9: no command alters party HP/MP/XP/inventory/progression; `battle.s` must not name `party_put` | `assertNotIn("party_put", code)` over `battle.s` | **Only if the resolver lives in bank 4.** With the resolver in **bank 5**, `battle.s` still never names `party_put` | **NONE REQUIRED** — add a companion asserting `combat_resolve.s` *does*, and that `battle.s` still does not | the presentation may not write party state | a bank-4 write fails it |
| `EmulatedBattleInterface.test_a_dispatch_changes_no_party_state` (`test_emulated_battle.py:1019`) | a demonstration dispatch leaves the whole party block byte-identical | `after == before` over `s.party_addresses()` | **DIRECT** — a functional attack by an enemy, or D13's write-back, changes `pty_hp_*` | `test_a_dispatch_changes_only_the_resolved_combatant_hp`: every party address **except** the resolved target's `pty_hp_lo/hi` is byte-identical, **and** the target's HP changed by **exactly** the independently calculated magnitude | **no unrelated party byte moves** — XP, inventory, equipment, level, MP all still asserted identical | a resolver that wrote two members, or wrote XP, still fails |
| `EmulatedBattleInterface.test_a_dispatch_plays_an_animation_and_returns_to_the_menu` | playback runs and returns to MENU | phase sequence | **none** — playback is unchanged | unchanged | | |
| `EmulatedCombatRngAccounting` (2 tests) | `rng_calls` counts completed logical samples | exact totals per scenario | **extends, does not conflict** — the totals grow by §14.3 | same assertions with resolver-inclusive expected totals, **derived independently** | one increment per completed sample | a rejected-draw increment fails it |
| `EmulatedCombatInitialization.test_the_turn_order_is_the_identity_permutation` and `EmulatedSchedulerRound` | initiative order and cursor | order invariants | **none** — the resolver never writes `cb_turn` or `cb_order` | unchanged | | |
| `EmulatedBattleHighlightOwnership` (3 tests) | presentation ownership | `bt_actor` vs `act_actor` | **none** | unchanged | | |
| `EmulatedBattleTargetMode` | single/all toggle, battlefield pointer | pointer count | **none** unless eligibility filtering is added (§19.2) | if added: pointer count excludes dead targets | | |
| `HostCombatOverlayLedger` | 235 bytes, no overlap, no gap | ledger re-derived from the map | **none** — no field added | unchanged | | |

### 20.2 Comparisons that must remain completely unchanged

Every `Host*` structural test; the overlay ledger; the fade ramp; the water-vblank criterion; `qualify_world_overlay.lua`; the far-call ABI tests; **the initiative algorithm tests**; `EmulatedBankedWorldUnaffected`; every exploration, streaming, NPC, transition and interaction test. **No global relaxation of any state comparison is proposed.**

### 20.3 Mesen obligations

The **1,181 checks across the inherited items** are preserved in full. **Authentic controller-driven coverage** (`H.mode("authentic")`) must cover: entering a battle, selecting ATTACK, targeting, confirming, observing an HP change, and returning to exploration. **Instrumented coverage** is required separately for: forced criticals, forced misses, KO'd recipients, suspended sampling and formation replacement mid-action — **none reachable by a controller**, and instrumented evidence **must never be cited as describing unmodified gameplay**.

---

## 21. Preliminary qualification matrix

Stable identifiers; expected values derived **independently** of any implementation. Abbreviated to the discriminating cases.

### AR — arithmetic correctness

| id | invariant | initial conditions | stimulus | expected | evidence | control |
|---|---|---|---|---|---|---|
| AR01 | ordinary damage is exact | ROWAN ATK 28 vs GRUB DEF 10 | attack, no crit | HP − **23** (V1) | instrumented | NC-02 |
| AR02 | critical scales ×3/2 truncating | V1 + forced crit | attack | **34** | instrumented | NC-11 |
| AR03 | defending halves after critical | V1 + both | attack | **17** (V4) | instrumented | NC-11 |
| AR04 | a negative intermediate floors to 0 then rises to 1 | ATK 1 vs DEF 255 | attack | **1** (V6) | instrumented | NC-03 |
| AR05 | the minimum is applied once, last | DEF ≥ 2·ATK·power/16 | attack | **exactly 1**, never 0 | instrumented | NC-02 |
| AR06 | immunity is the only route to zero | `act_flags` b2 injected | attack | **0** | instrumented | — |
| AR07 | the 9,999 ceiling bounds every stage | raw 9,999 + crit | attack | **9,999** (V9) | instrumented | — |
| AR08 | HP saturates at zero, never wraps | hp 20, dmg 23 | attack | **0**, not 65,533 | instrumented | NC-03 |
| AR09 | healing saturates at max HP | hp 170/180, heal 40 | heal | **180**, delta 10 (V15) | instrumented | NC-04 |
| AR10 | full-HP healing is zero-effect | hp 180/180 | heal | **180**, delta **0** | instrumented | NC-04 |
| AR11 | accuracy clamps at both ends | V12 and V13 | attack ×2 | **5** and **99** | instrumented | — |
| AR12 | the accuracy clamp is after all terms | agi deficit + blind | attack | **5**, not a term-by-term result | instrumented | **NC-16** |
| AR13 | critical caps at 25 | lck 255 | attack | crit = **25** (V14) | instrumented | — |
| AR14 | an HP cost cannot reach zero | hp 15, cost 30 | select | **refused** (V18) | instrumented | NC-06 |
| AR15 | the multiply is exact at the u16 ceiling | ATK 255 × power 255 | attack | 65,025 → 4,064 → **6,096** (V8) | instrumented | — |

### RG — RNG correctness

| id | invariant | expected |
|---|---|---|
| RG01 | the generator transition is unchanged for equivalent inputs | the accepted (8,9,23) sequence, controlled seed |
| RG02 | `range_reject` accepts only below the threshold | `n` = 100 ⇒ threshold 200 |
| RG03 | **a rejected raw draw does not increment `rng_calls`** | +0 |
| RG04 | an accepted sample increments exactly once | +1 |
| RG05 | **a miss consumes exactly one logical sample** | `rng_calls` +1 |
| RG06 | a hit consumes exactly two | +2 |
| RG07 | **healing and defending consume none** | +0 |
| RG08 | budget exhaustion suspends and consumes nothing | +0, C clear |
| RG09 | continuation is unbiased — the suspended slice consumed no state | identical distribution |
| RG10 | `rng_calls` wraps at 256 naturally | 255 → 0 |
| RG11 | **the initiative algorithm is unchanged**, controlled seed | the accepted order |
| RG12 | round-init consumes exactly 2 per present combatant | 8 present ⇒ +16 |
| RG13 | controlled-seed hit/miss outcome vectors match the independent reference | per §14.5 — **vectors to be regenerated** |

### GS — gameplay-state correctness

GS01 damage applied **exactly once** per entry · GS02 a replayed presentation re-applies nothing · GS03 cost deducted exactly once · GS04 a four-target action pays once · GS05 a miss changes no HP · GS06 a zero-effect action consumes the turn · GS07 an invalid target is fully negated with cost paid · GS08 KO clears ALIVE in the same path as the HP write · GS09 sparse populations resolve correctly · GS10 an obsolete target is negated, not redirected · GS11 **environment-only maintenance writes nothing** · GS12 formation replacement re-establishes all four enemy slots · GS13 **no party byte outside the resolved member's HP changes** · GS14 the status bytes stay untouched.

### LC — lifecycle correctness

LC01 selection commits nothing · LC02 targeting commits nothing · LC03 **cancellation consumes no turn and pays no cost** · LC04 `act_committed` refuses a second action · LC05 playback is unchanged · LC06 **completion freshness: a stale `anm_subject` is rejected, never migrated** · LC07 a repeated actor across rounds resolves correctly · LC08 consecutive turns · LC09 round transitions · LC10 battle exit mid-action invalidates · LC11 **latches are cleared only at COMPLETED** · LC12 **the resolver never writes `cb_turn`, `cb_order`, `act_actor` or `anm_subject`** · LC13 DEFEND expires when the turn is reached, acted on or not.

### PS — presentation correctness

PS01 highlighting unchanged · PS02 **authored resting positions preserved** · PS03 playback preserved · PS04 target pointer excludes dead targets (if adopted) · PS05 the status panel shows the mutated value · PS06 KO synchronization · PS07 exploration restoration · PS08 **a rendered-pixel oracle, not a variable read** — the `BT_F_CURSOR` lesson.

### EX — execution correctness

EX01 overlay still 235/288 · EX02 zero page 166, BSS 694 · EX03 **no missed deadlines** · EX04 complete-frame accounting · EX05 bank 5 ≤ 8,192 · EX06 **fixed-bank draw still 78/83** · EX07 stack high-water recorded · EX08 VRAM queue ≤ 84, **peak asserted as arithmetic not as a ceiling** · EX09 **water-vblank ≥ 100, re-measured** · EX10 far-call depth 1 · EX11 **one scene call per logical iteration** · EX12 no mapper write outside the trampoline · EX13 no forced blanking.

---

## 22. Preliminary negative-control matrix

| id | mutation | protected invariant | discriminating case | expected failure | unaffected must-pass |
|---|---|---|---|---|---|
| NC-01 | apply damage **twice** per entry | exactly-once application | GS01 | HP − 46 where − 23 expected | AR01's formula tests, LC05 |
| NC-02 | **omit** damage application | damage is applied | AR01, GS01 | HP unchanged | RG05, LC03 |
| NC-03 | permit **HP underflow** (wrapping subtract) | saturation at zero | AR08 | HP = 65,533 | AR01, RG04 |
| NC-04 | permit healing **above max HP** | saturation at max | AR09, AR10 | HP = 210/180 | AR01, GS05 |
| NC-05 | apply cost **twice** | exactly-once cost | GS03 | MP − 2× | AR01, LC05 |
| NC-06 | accept **unaffordable** actions | affordability | AR14, GS03 | MP underflows | AR01, PS01 |
| NC-07 | **consume a turn on cancellation** | cancellation is free | LC03 | `CB_F_ACTED` set | AR01, RG11 |
| NC-08 | consume combat **RNG during presentation** | R25 | RG05, LC11 | `rng_calls` advances during ANIM | AR01, PS02 |
| NC-09 | count **rejected draws** as completed samples | accounting contract | RG03 | `rng_calls` over-counts | AR01, LC06 |
| NC-10 | **ignore accuracy failure** (always hit) | accuracy governs | RG05, GS05 | a forced miss still deals damage | AR02, LC03 |
| NC-11 | apply **incorrect critical scaling** (×2) | critical is ×3/2 | AR02, AR03 | 46 where 34 expected | AR01, RG06 |
| NC-12 | permit **knocked-out actors to act** | eligibility | GS08, LC07 | a dead slot is published | AR01, PS01 |
| NC-13 | accept a **stale completion** (drop the witness compare) | freshness | LC06 | a turn consumed twice | AR01, PS03 |
| NC-14 | **clear a latch in the presentation** | R25 | GS02, LC11 | a replay re-applies | AR01, PS02 |
| NC-15 | violate **bounded execution** (unbounded rejection loop) | boundedness | EX03, RG08 | missed deadline | AR01, PS01 |
| NC-16 | apply the accuracy clamp **term by term** | R13 | **AR12** | V12 yields a value other than 5 | AR11, AR13 |
| NC-17 | reuse `cmb_prod` **across** an RNG call | §16.3 live ranges | AR01, AR15 | damage corrupted by the sampler | RG01, RG04 |
| NC-18 | **restore the rejected identity comparison** in `cb_recompose` | §7.4 | GS12, LC10 | a wounded instance carried forward | every composition oracle **still passes** — this is the sharpest control |

> **A nonzero exit status alone is not discrimination.** Each control must be run with **both halves reported**: the must-fail cases that fail, and the must-pass cases that pass. Every key must select a non-zero number of tests and every patch must still apply to current sources — `HostNegativeControlAnchors` and `HostPythonDriverControlAnchors` enforce both from the gate, and **three M2-D controls verified nothing until that was added.** **Not implemented during 023-A.**

---

## 23. Architectural alternatives

| # | decision | alternatives | recommendation | rationale |
|--:|---|---|---|---|
| 1 | **resolver placement** | bank 5 / bank 4 / split | **bank 5** | §17.1 — three converging arguments; bank 4 forces a **nested far call**, which is unqualified |
| 2 | **arithmetic workspace** | `cmb_*` / `tmp0`–`tmp7` / overlay surplus | **`tmp0`–`tmp7` + lifecycle ordering** | §16.3 — zero allocation, conflict avoided by construction; the surplus is protected |
| 3 | **multiply** | shift-and-add / shift-only / table | **shift-and-add** | §18.2 — shift-only forecloses `power = 28`; a table costs 512 B for 130 cycles |
| 4 | **row representation** | `CB_F_SPARE` / derive from slot / defer R08 | **`CB_F_SPARE`**, pending **D5** | one free bit in an existing byte; zero allocation. Deferring R08 leaves a ratified design requirement unimplemented |
| 5 | **healing boundary** | A fixtures-only / B wired to ITEM / C via MAGIC | **B** | §10.1 — only B yields authentic controller evidence without ability-system expansion |
| 6 | **damage persistence** | `cb_hp_*` only / write back at EXIT | **write back at EXIT**, pending **D13** | §19.2 — without it the Executive sees no HP change and the status panel reads `pty_*` |
| 7 | **status panel source** | read `cb_hp_*` / write back to `pty_*` | **write back** (same as 6) | one mechanism answers persistence and visibility |
| 8 | **damage variation** | include / omit | **omit** | §9.4 — absent from the recovered design; adding it amends a [BINDING] draw order |
| 9 | **ability records** | hard-code the ordinary attack / compile a bank-6 table | **hard-code for M2-F.3** | D10 is ability-system expansion; a physical attack needs only `power = 16`, `acc = 90`, `hits = 1` |
| 10 | **multi-hit pacing** | all entries per iteration / one per iteration | **one per iteration** | §18.1 — three entries approach a whole frame; the cursor already affords it |

### 23.1 Recommended M2-F.3 scope

| area | recommended | excluded |
|---|---|---|
| **physical attack** | full §8.2 pipeline minus row (pending D5) and element (neutral only) | elemental affinities |
| **healing** | core HP restoration wired to ITEM | spells, items, revival |
| **defending** | `CB_F_DEFEND` set at the turn, ×1/2, cleared when the turn is reached | general status effects |
| **costs** | MP and HP, affordability, exactly-once, floor-at-1 | limited-use charges, spell/skill catalogs |
| **knockout** | HP zero + `CB_F_ALIVE`, no dedicated state | victory, defeat, revival, rewards |
| **lifecycle** | `act_committed`, `act_cost_paid`, `act_entry_done`, `act_tseq` walk, `cb_recompose` latch clearing | Resonance, reactions, secondary effects |
| **presentation** | status-panel synchronization, miss message, dead-target pointer filtering | damage numerals, KO pose, new graphics |
| **RNG** | accuracy and critical, two consumers | AI, status, mark, variation draws |

**Why this is sufficient and not premature:** it makes exactly one thing true that is false today — **a confirmed action modifies mutable combatant state exactly once** — and it does so through state that already exists. Every excluded system consumes the same four latches and the same entry walk, so the foundation generalises without being generalised. Nothing in it implements a mechanic the assignment's §22 excludes.

**Achievable under the inherited resource constraints: yes.** Zero RAM, zero fixed bank, zero CHR, ~1,220–1,760 bytes into bank 5's 6,630 free. **No resource request is submitted.**

---

## 24. Architecture decision ledger

| id | subject | recovered requirement | constraint | alternatives | recommendation | resource | gameplay | regression | authority |
|---|---|---|---|---|---|---|---|---|---|
| **D1** | damage constants | R01/R02 [PROVISIONAL] | none | as proposed / retuned | `power` 16, DEF÷2, crit ×3/2 | none | defines combat feel | AR01–AR03 expected values | **Headquarters** |
| **D2** | accuracy constants | R04; clamp [BINDING] | none | as proposed | acc 90, AGI÷4, BLIND 40, 5/99 | none | hit frequency | AR11, AR12 | **Headquarters** |
| **D3** | critical constants | R06 | none | as proposed | base 2, LCK÷4, cap 25 | none | burst frequency | AR13 | **Headquarters** |
| **D4** | healing constants | R14 | none | as proposed | `power`, flat | none | sustain | AR09 | **Headquarters** |
| **D5** | **row representation** | **R08 ratified in the design**; no state exists | `CB_F_SPARE` is the only free bit | spare bit / derive / **defer R08** | **`CB_F_SPARE`** | **0 bytes** | back row halves melee both ways | new AR case | **Headquarters** |
| **D6** | damage variation | absent from the design | would amend [BINDING] §2.1 | include / omit | **omit** | 0 | predictability | RG draw counts | **Headquarters** |
| **D7** | **RNG policy on a miss** | §2.1 silent beyond critical | — | 1 sample / 2 | **1 (accuracy only)** | 0 | none visible | **RG05** | **Headquarters** |
| **D8** | effective-statistic derivation | **design §5 item 2, unresolved** | `cb_e*` currently = base | define / defer | **defer** — `cb_e*` stays base | 0 | equipment has no combat effect | none | **Headquarters** |
| **D9** | **arithmetic-workspace lifetime** | — | 11/12 bytes scheduler-owned | `tmp*` / `cmb_*` / surplus | **`tmp0`–`tmp7` + ordering** | **0** | none | NC-17 | **Headquarters** |
| **D10** | ability-record storage | no representation exists | bank 6 data growth | hard-code / compile | **hard-code for M2-F.3** | 0 now | limits to one attack | none | **Headquarters** |
| **D11** | **ITEM becomes a functional heal** | — | ITEM is a placeholder | A / B / C | **B** | 0 | a command changes meaning | PS05 | **Executive** |
| **D12** | **a miss, a zero-effect action and a post-commit negation all pay** | implied, never stated | — | pay / refund | **pay** | 0 | resource pressure | §12.1 | **Headquarters** |
| **D13** | **damage persistence past the battle** | **unasked**; `cb_hp_*` is reclaimed | panel reads `pty_*` | `cb_hp` only / write back at EXIT | **write back** | 0 | combat has exploration consequence | **GS13, the `party_put` guard** | **Headquarters** |
| **D14** | miss message | — | `WTEXT_MAX` 16 | show / silent | **show** | ≤16 B bank 6 | legibility | PS05 | **Executive** |
| **D15** | KO presentation | no KO pose exists | new graphics excluded | none / defer | **defer** | 0 | a KO'd member looks alive | PS06 | **Executive** |

**No proposed decision becomes authoritative through inclusion here.**

---

## 25. Explicit resource requests

**None.** No RAM, no zero page, no overlay field, no fixed-bank byte, no CHR, no linker change, no consumption of the 23 protected recovered bank-4 bytes, the 5 protected fixed-bank bytes, the 53-byte overlay surplus or the 13-byte permanent surplus.

Bank 5 grows by an estimated 1,220–1,760 bytes within its existing 6,630 free; bank 4 by 40–80; bank 6 data by 0–16 (D14 only).

---

## 26. Deferred dependencies

| deferred | depends on |
|---|---|
| victory, defeat, escape | R29's outcome evaluation; `cb_outcome` is allocated and required to stay 0 |
| Resonance | `act_res_done`, `cb_mark`, `cb_mark_meta`, `act_mark_roll`, `act_react_src` — all allocated and inert |
| status effects | `cb_st_*` (4 bytes/slot) allocated and inert; R30's round-boundary tick |
| enemy AI | `cb_ai` stored, nothing dispatches on it |
| revival | R31's `targets_ko`; `CB_F_REVIVED` allocated |
| multi-hit, group, random-target | `act_tseq`, `act_hits`, `act_hit_idx` allocated; §18.1's pacing constraint |
| limited-use charges | `cb_limit` allocated and inert |
| equipment effects | **D8** |
| visual damage reaction | `bt_ehit`, written in three places and read in none |
| the row interface | design §5 item 6 — **changing** a row, distinct from **reading** one (D5) |

---

## 27. Unresolved questions and incomplete investigation

1. **The RNG vectors in §14.5 are analytical and incomplete** — the exact byte order of `xorshift32_c` was inspected, not executed. They must be regenerated from the independent reference before any qualification cites them.
2. **Execution estimates are analytical** with ±20–35% bands. The worst bank-5 invocation would rise from a measured 2,975 to an estimated ~3,970; **this is a prediction, not a measurement.**
3. **The 109-cycle water-vblank margin must be re-measured.** It moved by two cycles at M2-D on code relocation alone, and the specific access was never isolated. No resolver work touches the NMI, but bank 4 and bank 6 both change.
4. **The stack high-water estimate (24–26) is derived from one additional `jsr` level**, not measured. The 23-byte figure is itself sampled.
5. **D13's scope is larger than it looks.** It connects combat to exploration persistence, the status panel, the `party_put` guard and NVRAM saving. I have assessed it as a resolver question; it may be a milestone question.
6. **I did not inspect `tests/test_emulated_combat.py`'s 39 tests individually** — only their classes and the assertions grep identified as state-invariance claims. §20's register names the affected assertions I found; it may not be exhaustive.
7. **`dmg_show` and `mark_draw`** are allocated presentation bytes whose exact contract I did not trace.
8. **The `power = 28` figure** appears in assessment §7.4 as a heavy-skill example. Whether any M2-F.3 action uses a non-16 `power` depends on D10.

---

## 28. Recommended implementation sequence

| stage | content | gate |
|--:|---|---|
| **0** | Headquarters disposition of **D1–D4, D5, D7, D9, D12, D13**; Executive disposition of **D11** | **blocking** — no implementation without the constants |
| **1** | the 8×8→16 multiply and the damage pipeline, bank 5, **no caller** | AR01–AR08, AR15; NC-02, NC-03, NC-11, NC-16 |
| **2** | accuracy and critical sampling | AR11–AR13, RG01–RG13; NC-09, NC-10 |
| **3** | validation, commit, cost, the three latches | GS01–GS04, LC01–LC04, LC11; NC-01, NC-05, NC-06, NC-14 |
| **4** | the `act_tseq` entry walk and KO | GS08–GS10, LC07–LC09; NC-12 |
| **5** | wire to ATTACK at I-1/I-2/I-3; `cb_recompose` latch clearing | LC05, LC06, LC10, LC12, GS11, GS12; NC-13, NC-18 |
| **6** | defending expiry in `do_select` | LC13 |
| **7** | healing wired to ITEM | AR09, AR10, GS05–GS07; NC-04 |
| **8** | presentation synchronization and D13 write-back | PS01–PS08, GS13 |
| **9** | execution re-measurement: frame accounting, stack, queue, **water vblank** | EX01–EX13; NC-15, NC-17 |
| **10** | full control sweep with **both halves** reported; gate; Mesen | the complete matrix |

---

## 29. Final engineering recommendation

> **Implement a bank-5 core action resolver against the existing, already-allocated combatant and action state. It requires no new memory of any kind.**

The decisive finding is that **M2-F.1 built the resolver's entire state model and nothing ever read it**. Nineteen fields — the latches, the entry cursor, the target sequence, the stage, the magnitude, the outcome bits — are established by `cb_initialize`, held in place by thirty link-time assertions, covered by the overlay ledger, and referenced by no consumer. M2-F.3 is not an allocation exercise; it is the act of giving that state a reader.

Three things genuinely block it, and none is a resource problem. **Every numerical constant in the damage, accuracy, critical and healing formulas is an engineering provisional** — `BATTLE_SYSTEM_DESIGN.md` §5 names "every numerical balance parameter" as unresolved, and the formulas cannot be qualified against expected values that nobody has ratified. **The back-row melee modifier is a ratified design requirement with no state to read**, because the implemented `cb_flags` layout dropped the row bit the assessment proposed. And **damage written only to `cb_hp_*` would be invisible and impermanent**: the status panel reads party state, and the overlay is reclaimed when the battle ends — so without D13 a functional battle would look exactly like the M2-D demonstration to the person validating it.

The architecture itself is settled by evidence rather than preference. Bank 5 is selected by three independent constraints that happen to agree: the RNG helpers are already there, the addendum forbids the presentation writing combatant state, and the inherited host assertion forbids `battle.s` naming `party_put`. The one real hazard I found is that the 12-byte arithmetic workspace is **not** spare — eleven of its bytes are scheduler aliases and three are live inside the sampler the resolver must call — and it is avoidable by ordering sampling before calculation, which the lifecycle already does.

**No mandatory stopping condition is met.** The baseline is established and every artifact identity independently confirmed; the design requirements are recoverable and internally consistent once the addendum's supersessions are applied; exactly-once application is guaranteed by three guards that already exist; nothing conflicts with scheduler ownership, RNG semantics or the accepted R4 presentation contract.

---

## 30. Assignment-boundary compliance declaration

**Authorized activities performed:** read-only repository inspection; source inspection (19 files); architecture-document inspection (4 documents); artifact inspection and hashing; test-inventory inspection; offline mathematical calculation; non-production architecture analysis.

**Prohibited activities — none performed.** No production-source modification, no prototype, no allocation, no commit, no branch, no tag operation, no integration, no push, no rebase, no history rewriting, no publication. **No file inside the repository was created, edited or deleted**, and this report is written outside it. The working tree is clean at `3d5b6bac`, identical to its state at the start of the assignment.

One deviation worth declaring: I **fetched** `refs/heads/main` into `refs/remotes/origin/main` to characterise discrepancy **D-B**. A fetch writes a remote-tracking ref in `.git`. It modifies no working-tree file and no production source, and §3 required establishing the remote main revision — but it is a write to the repository's ref store and is reported rather than omitted.

**Evidence classification used throughout:** *established fact* (independently inspected source or recalculated hash), *retained historical evidence* (accepted measurements, cited as historical), *analytical estimate* (§18 cycle figures, §14.5 vectors — flagged as such), *engineering proposal* (§7–§13, §23). Uncertainty is recorded in §27.

**Stopped at the end of the assessment.** Not proceeding to 023-B, feasibility implementation, production implementation or subsequent mechanics. Submitted to the M2-F.3 Milestone Manager for independent review.

---

**023-A — ARCHITECTURE ASSESSMENT ONLY. PRODUCTION IMPLEMENTATION NOT AUTHORIZED. NO RESOURCE REQUEST SUBMITTED. NOTHING PUBLISHED.**
