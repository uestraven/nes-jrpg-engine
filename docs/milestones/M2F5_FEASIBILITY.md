# M2-F.5 — 025-B: consolidated implementation feasibility

Assignment 025-B. **Executable paths and measured resource requirements**, and
**one** consolidated resource escalation as §14 requires.

Every figure below is **assembled and linked**, not estimated, except where it
is explicitly labelled an estimate.

---

## 1. Priority 1 — the painter safeguard: DONE, four bytes of five

§15 authorized up to five bytes of bank 4, ceiling 3,572, for this alone and
required the limitation resolved **before** expanded combat presentation.

> **Measured: four bytes. Bank 4 is 3,571 of 3,572. No overlay byte.**

`anm_shake` now takes the wanted enemy with **bit 7 set** when a blank pass
begins, and the completion reads that instead of re-reading `bt_enemy_want`.
**The hazard is unrepresentable rather than rarer**: if the completion cannot
read mutable state, it cannot read stale mutable state.

Three drafts, each measured: **11 bytes** giving each arm its own
`jsr bt_enemy_cells` / `bcs done`; **6** sharing the call with the index masked
back out so the bound check still sees a plain 0–3; **4** sharing the
completion's store as well. The first would have exceeded the authorization by
six and the second by one.

Qualified: `EmulatedEnemyArtwork` and `EmulatedEnemyArtworkWarden` **16 of
16**; the animation measurement unchanged at 0 neighbour changes, 0 unexpected
cells, 0 residue, `wtext_refused` 0. Q04's oracle is **structural** —
`test_the_painter_reads_its_own_pass_and_not_the_desired_state` — because a
statistical one could not close a hazard never observed in 184 passes, which
is exactly why M2-F.4's acceptance rested on an argument.

**The engine ROM has therefore moved** to
`9464d97fed49ae02c06953337944f743b5e88500d84f7e82971122fe93e78b64`. The
accepted M2-F.4 artifact `8555df95…` is preserved unchanged at
`m2f4-complete` and in `release-m2f4r2/`.

---

## 2. Priorities 2–6 — executable paths, measured

`src/world/combat_abil.s` implements the real routines, gated by
`ABIL_FEASIBILITY` and linked only by `make abil-feasibility` through
`WORLD_EXTRA` — four overrides, so nothing it produces can reach
`build/jrpg-engine-demo.*`. **The production ROM does not contain it.**

### Bank 5 — code, measured from the listing

| priority | item | bytes |
|--:|---|--:|
| 3 | cost check, payment, limited-use charges | 182 |
| 2 | magical damage | 44 |
| 2 | healing and the HP maximum lookup | 113 |
| 2 | revival | 47 |
| 2 | cleansing | 59 |
| 4 | status application, packing, immunity | 170 |
| 4 | status round tick and Poison | 166 |
| 4 | status gameplay effects (turn block, confusion, silence, blind, agility) | 101 |
| 3, 7 | target-sequence construction, all authorized modes | 265 |
| 5 | enemy ability selection, weighted, with D2's partition | 389 |
| — | shared arithmetic: 8×8 multiply, ÷16, bounded multiply, divmod | 95 |
| | **measured subtotal** | **1,631** |
| | **linked delta** (4,700 − 3,069) | **1,631** |

The itemisation **accounts for the linked delta exactly**, so no part of the
figure is unattributed.

### Bank 6 — data, at the specified record widths

| item | bytes |
|---|--:|
| 12 ability records × 16 (assessment §10.2) | 192 |
| 4 behaviours × 8 rules × 6 (§10.6) | 192 |
| element and status property tables (§10.4) | 56 |
| per-character ability availability (§10.3) | 32 |
| behaviour index and status-immunity mask per definition | 8 |
| **linked delta** (3,915 − 3,435) | **480** |

### Not yet written, and estimated as such

| item | bank | estimate | basis |
|---|---|--:|---|
| resolver kind dispatch into `do_apply` | 5 | ~80 | the existing stage dispatch's measured size |
| round-boundary integration into `do_init` (D1's steps 3–4) | 5 | ~24 | two `jsr`s and their guards |
| new outcome messages: status, MP, heal, cleanse, revive | 4 | ~128 | M2-D's message machinery, per-id cost |
| message strings | 6 | ~150 | ~10 strings at the 16-char line width |
| confusion ownership guard in `cb_sync_actor` | 4 | ~20 | the existing ownership arms |

---

## 3. The architectural conflict: there is no combatant MP

**This is 025-B's one blocking finding and it is the kind §4 says to escalate
rather than interpret.**

The combatant model has **no MP field at all**. MP exists only as
`pty_mp_lo/hi` — *persistent* party state. So functional MP costs have nowhere
battle-local to be spent, and the three obvious answers are each closed by a
different rule:

| option | why it is closed |
|---|---|
| write `pty_mp_*` during the battle | §21 excludes **persistent HP, MP or status write-back** |
| add permanent RAM for battle MP | §14: **no additional permanent RAM**, no zero page |
| add an overlay field | §14: **no unauthorized overlay fields** — the 50 spare bytes are protected |

Yet §5–6 require functional MP costs, **Q01** requires visibly rendered MP to
agree with authoritative MP, and §20 requires the Executive to demonstrate
**visible MP consumption**. The requirement and the restrictions cannot both
hold as written.

> **Requested: 8 of the 50 protected overlay bytes for `cb_mp_lo`/`cb_mp_hi`,
> party slots only.**

Four slots × 2 bytes. Sixteen bits because the roster's authored maximum is
**999** (WREN, deliberately the 16-bit outlier), so an 8-bit field would
truncate it. **Enemies need none** — they pay free, HP or limited-use costs
only, which the asset compiler enforces (EA05) — so this is 8 bytes and not
16. The overlay would go to **246 of 288 with 42 spare**, and permanent RAM,
zero page and BSS are **untouched**.

The alternative that needs no authorization is to make MP costs
**non-functional for the party**, which fails FA01, CT02, CT06, Q01 and the
playtest requirement, and is not recommended.

---

## 4. The consolidated escalation

§14 asks for one measured submission covering the whole milestone rather than
repeated increments. This is it.

| resource | now | **requested ceiling** | basis |
|---|--:|--:|---|
| bank 4 — presentation | 3,571 | **3,720** | 3,571 measured + ~148 estimated presentation and confusion ownership |
| bank 5 — combat execution | 3,069 | **4,850** | **4,700 measured** + ~104 estimated integration, + margin for the resolver dispatch |
| bank 6 — battle resources | 3,435 | **4,100** | **3,915 measured** + ~150 estimated strings + authored content growth |
| bank 63 — fixed | 4,269 | **4,269** | **no change requested** |
| combat overlay | 238 | **246** | §3's `cb_mp`, 8 bytes, 42 spare retained |
| permanent RAM / zero page / BSS / CHR / sprite palettes | — | **no change** | §14's restrictions respected |

**Physical headroom exists and is not the question.** Bank 5 holds 8,192 and
would reach 4,850 (59%); bank 6 would reach 4,100 (50%); bank 4 would reach
3,720 (45%). The question is authorization, as §14 states.

### Two engine constants requiring authorization

025-A D4 holds that no provisional balance figure is adopted. Two cannot be
authored content, because the paths that read them have no ability record in
hand:

| constant | provisional | why it must be an engine constant |
|---|--:|---|
| `BLIND_PENALTY` | 40 | the accuracy path reads it from the *attacker's* status, not from the ability |
| `POISON_STEP` | 4 | round-boundary Poison runs per combatant, outside any action |

Everything else — ability power, accuracy, status chances and durations,
element multipliers, healing flat terms — is **authored** and therefore game
content, so no further constant authorization is sought.

---

## 5. What the prototype demonstrates about the flagged questions

**§11's RNG question is answered and needs no exception.** `ai_choose`
implements 025-A D2: one `range_reject` over `total_weight × eligible_targets`,
partitioned by `cmb_divmod` into the ability bucket and the target index, with
a single `inc rng_calls`. The product is checked for 8-bit overflow even
though the asset compiler's bound makes it unreachable, because an unreachable
state that silently wraps is how a biased modulus would get in.

**Eligibility precedes weight.** `ai_weigh` adds a rule's weight only if the
ability is affordable, not silenced away and has a legal target — §10's "an
enemy must never select an action merely because its definition exists",
enforced where the weight is computed rather than after the choice.

**Negated paths consume no draw.** `status_apply` returns before sampling when
the target is immune or the chance is 100 or more, which is §11's "ineligible
and fully negated paths do not consume unauthorized draws".

**Exactly-once costs survive multi-hit and group actions** because
`act_cost_paid` is per *action*: `tseq_build` repeats the entry, never the
payment.

**Healing cannot revive and cannot hurt.** `abil_heal` refuses a target
without `CB_F_ALIVE`, so only `AK_REVIVE` restores living state, and the
routine touches neither `bt_ehit` nor any `anm_*` byte, so no damage reaction
can follow it.

---

## 6. Gate position

025-C through 025-E are **conditional on this gate**. The milestone cannot
proceed within the current authorization: bank 5 needs **1,288 bytes more than
authorized**, bank 6 **475 more**, and party MP has nowhere to live.

**No production implementation beyond the authorized painter safeguard has
been performed**, and none will be until the escalation is dispositioned.
