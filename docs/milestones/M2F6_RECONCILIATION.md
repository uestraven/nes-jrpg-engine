# M2-F.6 / 026-A — baseline and architecture reconciliation

**Assignment:** 026-A, the authorized baseline and architecture reconciliation
work package of the M2-F.6 Resonance delegation.
**Branch:** `m2f6-resonance`, created from `main` at `f054d782`.
**Status:** complete. Nothing in this record changes a byte of the runtime;
it is a survey of what the accepted M2-F.5 architecture actually contains,
against what the delegation and the historical assessments say it contains.

---

## 1. Baseline verification

Every figure the delegation names was re-derived rather than accepted.

| Item | Delegation | Verified | Method |
|---|---|---|---|
| Local `main` | `f054d782` | `f054d782` | `git rev-parse main` |
| Tag | `m2f5-complete` | present, annotated, at `f054d782` | `git cat-file -t` |
| Engine ROM | `e827681b…620b1d` | matches | `sha256sum build/jrpg-engine-demo.nes` |
| Celestina ROM | `4e83f70a…47f0bc` | matches | `sha256sum` on the game artifact |
| Engine inventory | 1,551 tests | 1,551 | unittest discovery, zero loader errors |
| Game inventory | 81 tests | 81 (23 + 35 + 15 + 8 across four modules) | discovery in `game/celestina-demo/tests` |
| Working tree | clean | clean | `git status` |

**Resource baseline, re-derived from `build/jrpg-engine-demo.map`:**

| Bank | Segments | Occupancy | Ratified ceiling | Available |
|---|---|---|---|---|
| 4 | `BANK04` `0x0F3A` | **3,898** | 3,898 | **0** |
| 5 | `BANK05` `0x135F` | **4,959** | 4,959 | **0** |
| 6 | `BTRES` `0x0EDD` | **3,805** | 4,100 | **295** |
| 63 | `CODE 0x05D5` + `RODATA 0x40` + `WORLD2 0x09EF` + `WORLDRO2 0xA9` | **4,269** | 4,269 (baseline 4,227 + ratified draw 42) | **0** |

All four agree with the delegation exactly. The combat overlay is 246 of 288
bytes with **42 protected spare**, confirmed from `ram_world.s` (`CBV_SIZE =
246`, `cbv_last = $0597`, `bov_last = $05C1`).

### 1a. The three ceilings are enforced differently, and it matters

* Banks 4, 5 and 6 are `assertLessEqual` against a ratified ceiling, and the
  ceiling figure **must also appear in `config/engine-demo.json`'s
  `prg_bank_roles` record** — the gate asserts the record states it and says
  "RATIFIED". A resource grant is therefore a two-file change: the test
  constant and the configuration record.
* Bank 63 is an **equality** at a cumulative draw of 42. That is deliberate:
  a `<=` would let a further byte be taken silently.

### 1b. Bank 63 holds 41 bytes of *returned* capacity that is not authorized

The historic authorization is 83 bytes over the 4,227-byte M2-E baseline.
BPI-001-D returned 28 of them and 024-C1 returned 13 more, so the draw is 42
and the physical room below the historic ceiling of 4,310 is **41 bytes**.
**That room is not an allowance.** The ratification is explicit that returned
capacity requires authorization to spend and that the equality exists to make
spending it visible. It is recorded here because, if M2-F.6 needs fixed-bank
bytes, *re-authorizing already-returned capacity is a materially smaller ask
than new growth*, and the distinction belongs in the consolidated request
rather than in an engineering judgement.

---

## 2. The reserved Resonance fields

All six fields the delegation names are present, at their documented offsets,
and **none has been reclaimed, aliased or reassigned**. Every one is an `=`
alias over the M2-E overlay; there is no `.res`, so the only thing between a
mistyped offset and two fields sharing a byte is arithmetic, which is why
`ram_world.s` carries link-time adjacency assertions and
`HostCombatOverlayLedger` re-derives the ledger from the map.

| Field | Address | Offset | Size | Adjacency assertion | Writes | Reads |
|---|---|---|---|---|---|---|
| `cb_mark` | `$0522` | +128 | 8 | `= cb_st_blind + CB_MAX` | 2 | **0** |
| `cb_mark_meta` | `$052A` | +136 | 8 | `= cb_mark + CB_MAX` | 1 | **0** |
| `act_tseq` | `$0552` | +176 | 8 | `= cb_vis_pose + CB_MAX` | 3 | 6 — **LIVE** |
| `act_res_done` | `$056C` | +202 | 1 | within the execution-guard run | 3 | **0** |
| `act_sec_done` | `$056D` | +203 | 1 | within the execution-guard run | 4 | **0** |
| `mark_draw` | `$0587` | +229 | 1 | within the presentation run | 1 | **0** |

`bt_mark` (`.res 1`, permanent BSS) is separately **live**: 2 writes, 2 reads.
See §4.

**Five of the six are write-only reservations.** That is the shape this
project has been bitten by four times — `bt_mark`, `bt_ehit`, `mark_draw` and
`anm_shake` — and the governing rule applies to all of them: *a write-only
byte's lifecycle is an assumption until something reads it.* Nothing in
M2-F.5 validates the lifecycle of any of these five, so 026-C must treat
their existing initialization as unproven rather than as working code.

### 2a. `cb_mark` is correctly sentinelled; `cb_mark_meta` is correctly zeroed

`clear_volatile` in `combat.s` sets `cb_mark = CB_NO_MARK` ($FF) per slot and
zeroes `cb_mark_meta`. This is the 020-E.2 lesson already applied: a mark byte
"cleared" to 0 names combatant 0, which was precisely the original Resonance
defect. **Any further byte that names a combatant must leave the zeroed
group** — this will apply to whatever field 026-C adds for a mark's creator
identity, which rules R05 and R19 require and which **does not exist today**.

### 2b. `act_res_done`'s declaration comment is stale against the addendum

`ram_world.s:862` reads `act_res_done ; this entry claimed the evaluation` —
**per entry**. `M2F_SPECIFICATION_ADDENDUM.md` §1.5a makes it a **bitmask,
one bit per combatant**, action-wide, set **on entry to** the evaluation, so
that rule R13 ("evaluate only on the first successful qualifying hit per
target per action") is structural rather than a check. One byte covers
`CB_MAX = 8`, so the **allocation is right and the documented semantics is
wrong**. The addendum governs; the comment must be corrected when 026-C gives
the field a reader.

The same distinction applies to the three separate exactly-once guarantees the
delegation's 026-C ordering requires: primary effect **per entry**
(`act_entry_done`), Resonance evaluation **per combatant per action**
(`act_res_done`, as a mask), secondary **per recipient per entry**
(`act_sec_done`). These are three different scopes over three adjacent bytes
and conflating any two of them is a defect, not a simplification.

---

## 3. FINDING — there are no reserved ability mark fields

The delegation's 026-D package is framed as activating "existing ability mark
fields". **They do not exist.** The asset compiler emits fifteen ability
tables (`bt_abil_kind`, `…_target`, `…_power`, `…_acc`, `…_ckind`,
`…_cslot`, `…_camt`, `…_eff`, `…_emag`, `…_cost`, `…_name` and the rest);
**no `bt_abil_mark*` table is emitted in any form**, inert or otherwise.

What exists instead is a **refusal gate** in `tools/gen_world_assets.py`
(≈ line 3101):

```python
if a.get("mark") or a.get("mark_base"):
    raise AssetError(f"{tag}: Resonance is excluded from M2-F.5 "
                     f"(§21); the record's mark fields are emitted "
                     f"inert and may not be authored")
```

**Its own message is inaccurate.** It says the mark fields "are emitted inert";
nothing is emitted. The gate refuses the authored keys and the compiler then
produces no mark data at all. So 026-D is *"add the fields, the validation and
the emission"*, not *"activate reserved fields"*, and its resource cost is
bank-6 table bytes that no historical estimate covers. Bank 6 is the one bank
with room (295 bytes), which is fortunate rather than planned.

The refusal message will be corrected as part of lifting the gate, so that it
cannot survive into M2-F.6 asserting something untrue about the build.

---

## 4. The existing mark presentation is the rejected indicator

The delegation states that "the previously rejected generic orange mark
indicator must not be reintroduced as the production solution". The artwork
currently in the tree **is that indicator**, and it is the only mark artwork
that exists:

* `assets/world/battle/icons.battlesprites` holds exactly **two** 8×8 icons,
  `ind_cursor` and `ind_mark`. `ind_mark` is a four-point sparkle in icon
  colour 2 — sprite palette 3's `$27`, light orange — over a colour-3 black
  outline. One glyph, one colour, one meaning.
* `BT_TILE_IND_MARK = 241` is its single tile index (`ind_cursor` is 240).
* `bt_draw_indicators` draws it once per frame, as **one hardware sprite** via
  `ms_draw_8x8`, when `bt_mark != BT_NO_MARK`.

Four structural consequences for 026-E, all of which make the historical
"8×8 sigils and a shared reaction burst" proposal a *starting point to be
remeasured* rather than a design to be implemented:

1. **`bt_mark` is a single global byte naming a single enemy.** The rules
   require one active mark **per combatant** on **both sides** — up to eight.
   `bt_mark` cannot express that; `cb_mark` (8 bytes, per combatant) can, and
   is exactly why it was reserved. `bt_mark` is an M2-D presentation relic,
   not the production state.
2. **`bt_mark_pos` resolves only through the enemy cursor table.** It is
   `lda bt_mark / jmp bt_enemy_cursor`. A party-side mark has **no position
   source today**. `bt_cursor_pos` already carries the party arm
   (`bt_party_x/y`, offset −8/+8), so a side-aware position helper is
   derivable cheaply — but it is new code in bank 4, which has zero bytes.
3. **One tile cannot satisfy rule R18.** Marks must be visibly identifiable
   *and* distinguishable by type. That is at minimum one tile per mark type,
   plus the per-scanline occupancy cost of drawing several at once.
4. **Each visible mark is one hardware sprite.** Enemies are background tiles
   and contribute none, but a mark beside a *party* member lands on the same
   scanlines as that member's six sprites. The party's 28-pixel vertical
   stagger against 24-pixel sprites is what keeps the party to 2 sprites per
   line of the hardware's 8; a mark is drawn at the member's y + 8, i.e.
   **inside that member's own scanline span**. Per-scanline occupancy is
   therefore the binding presentation constraint, exactly as the delegation
   requires it be qualified at runtime — and the compile-time placement
   validation it also requires has no existing equivalent for indicators.

`bt_enemy_cursor`'s out-of-range path is worth preserving verbatim: it parks
the sprite at `$F8,$F8` rather than faulting, because a formation change can
leave an index past the new enemy count for one frame. Any per-combatant mark
drawing inherits that hazard across eight slots instead of one.

---

## 5. Round initialization

`do_init` in `combat_sched.s` is the round boundary, and its order is already
load-bearing and documented:

1. `both_sides_live` — **before** any initiative is generated, so an empty
   population never costs an RNG draw. On failure it holds at stage 0 and
   consumes nothing.
2. `inc cb_round`.
3. Per-slot clear: `CB_F_ACTED` and `CB_F_REVIVED` cleared, `cb_init`,
   `cb_tie` zeroed, `cb_order` set to `CB_EMPTY`.
4. `status_tick` — **durations tick before poison damages**.
5. `status_poison` — floors at 1 HP, so neither call can change liveness and
   the `both_sides_live` verdict taken in step 1 still holds.
6. `act_actor` / `anm_subject` to `CB_EMPTY`, `cb_turn` to `ST_ROLL`.

`M2F_SPECIFICATION_ADDENDUM.md` §3.5 requires **mark expiry by round parity,
before statuses tick**. That places the new work between steps 3 and 4 — after
the per-slot flag clear, before `status_tick`. Two observations:

* Rule R02 ("a mark lasts through the end of the following round") combined
  with `cb_mark_meta` holding the round of application makes expiry a parity
  comparison against `cb_round`, which is why the metadata byte is a round
  number rather than a countdown. **Negative control "incorrect expiration /
  round-counter wraparound" bites here:** `cb_round` is one byte and `inc`
  wraps at 256, so a comparison written as a subtraction must be tested at the
  wrap, and a comparison written as a parity test must be shown to be the
  parity test it claims to be.
* The step-3 loop already walks all eight slots with X. Folding expiry into
  that existing walk is the cheapest shape available, and bank 5 has **zero**
  bytes, so it is the shape to measure first in 026-B.

---

## 6. Damage outcome mask and presentation sequencing

Both were rewritten during 025-F and 025-F-R2 and are the most recently
corrected parts of the battle scene. Reconciled as follows.

**`bt_ehit` is a SET, in permanent BSS at `$06AD`** (one bit per enemy slot),
written by bank 5. **`q_which` is an `=` alias over the overlay at `$0589`**
(the hidden set), written by bank 4. Different storage classes, different
lifetimes, **and neither may be inferred from the other** —
`BATTLE_SCENE.md` §10.8 and `PRODUCTION_MEMORY_MAP.md` §4b say so explicitly.

`bt_ehit`'s lifecycle is **three points and all three are load bearing**:
`commit` clears it, `do_apply` accumulates one bit per landed hit, `do_retire`
releases it. The animation completion **must not** clear it. Host tests pin
the counts: exactly one `sta bt_ehit` in `bt_hurt_tick` and exactly three in
`combat_resolve.s`.

**Sequencing:** `bt_hurt_tick` arms a reaction only at `ACT_STAGE_PLAY` — the
stage bank 4 itself sets when it arms playback — which is the F5-PRES-002
correction. Testing any earlier stage armed the reaction eleven frames before
the attack animation. Measured on the accepted candidate: animation 16 /
reaction 65 / completion 112 for a group action, 4 / 53 / 100 single.

Three consequences for 026-E, which must not disturb any of this:

1. **The struck mask precedes its reaction by 48 frames.** A presentation
   oracle written as a fixed window from the mask closes before the artwork
   leaves. Watch until the set is **released**.
2. **The painter's margin is one frame**, accepted for the current workload
   only. `M2F4_ACCEPTANCE_MATRIX.md` §5 is explicit: *any* presentation work
   that adds a per-frame VRAM producer to the battle scene must re-measure the
   longest paint pass per formation and the shortest interval between
   screen-state changes. A Resonance mark that repaints enemy cells is exactly
   such a producer. A mark drawn as a **sprite** is not — it costs OAM, not
   queue bytes — which is a strong argument for keeping marks in OAM.
3. **One queue producer per frame, and the menu row already costs the whole
   budget.** `6 × (10 + Q_CMD_HEADER) = 84` = `Q_BUDGET_WORLD` exactly. There
   is no room for a second queued text producer in a menu frame, so mark
   *application feedback* cannot be a queued message that coexists with the
   menu column.

---

## 7. Differences between the historical assessment and the accepted architecture

Recorded as the delegation requires. None of these is a defect; all of them
change what 026-B must measure.

| # | Historical position | Accepted M2-F.5 reality |
|---|---|---|
| D1 | Ability mark fields are reserved and inert | **No ability mark data is emitted at all.** A compiler refusal gate exists, and its message asserts an inertness that is not true (§3) |
| D2 | `act_res_done` guards an entry | The addendum makes it a **per-combatant bitmask, action-wide**; the declaration comment is stale (§2b) |
| D3 | A mark indicator exists and can be reused | The only mark artwork is the **rejected generic orange sparkle**, one tile, one colour (§4) |
| D4 | `bt_mark` is the mark state | `bt_mark` names **one enemy**; the rules need **eight combatants, both sides**. `cb_mark` is the production state and `bt_mark_pos` has no party arm (§4) |
| D5 | Creator identity is reserved | **No creator-identity storage exists.** `cb_mark_meta` holds the round of application. R05/R19 need an additional per-combatant field |
| D6 | Historical resource estimates | Not measurements and not allocations. The accepted figures are §1's, and **three of the four banks have zero available bytes** |
| D7 | Rule 11 was an M2-D obligation | **Withdrawn by 020-E.2.** The capability is preserved (artwork, state, position helper, draw path) and an injected mark still renders, but nothing in ordinary playback sets a mark |

---

## 8. What 026-B must therefore measure

The gate between this package and implementation is executable feasibility, on
**actual assembled code**, not estimates. The reconciliation above fixes its
agenda:

1. **Per-combatant mark state and creator identity** — `cb_mark` exists;
   creator identity does not. Measure the overlay draw against the 42
   protected spare bytes.
2. **Round-boundary expiry by parity**, folded into `do_init`'s existing
   eight-slot walk. Bank 5, zero bytes available.
3. **The evaluation claim** as a per-combatant bitmask over `act_res_done`,
   and its placement in the resolution order.
4. **Mark application, refresh and replacement**, including R10 (a failed
   application preserves the existing mark) and R09 (a reacting action cannot
   replace a mark on its own target).
5. **Reaction qualification** — compatible follow-up from a *different*
   combatant, no extra accuracy or Resonance roll, mark consumed.
6. **Ability mark authoring**: new compiler validation, new bank-6 tables,
   the refusal gate lifted and its message corrected.
7. **Enemy behaviour** participation, including the `range_reject` scratch
   aliasing hazard — `rng_n`, `rng_thr` and `rng_nm1` alias `cmb_a + 6`,
   `cmb_a + 7` and `cmb_prod + 2`, and any routine that calls it must treat
   those three bytes as destroyed.
8. **Presentation**: per-type mark artwork, a side-aware position helper,
   simultaneous marks, and **per-scanline sprite occupancy** measured rather
   than argued.
9. **Probability**: `single = clamp(0, 85, B + floor(LCK/2))`,
   `group = max(0, single − 20)` — **cap first, group penalty second**.
10. **The water-animation vblank margin**, currently **109** against an
    escalation threshold of 100. It is a sampled minimum, not an allowance,
    and it moves whenever bank 62 or 63 code relocates.

Because banks 4, 5 and 63 have **zero** authorized capacity and bank 6 has
295, a consolidated resource request is the expected outcome of 026-B rather
than a contingency. §1b records that 41 bytes of bank 63 are *returned*
capacity below the historic authorization ceiling, which is the cheapest thing
such a request can ask for.

---

## 9. Preservation

Nothing in this package modified the runtime, the assets, the generators or
any test. The branch holds documentation only at this point, and both ROMs are
byte-identical to the accepted M2-F.5 artifacts.
