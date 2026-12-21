# Abilities, resource costs and status effects

The living description of M2-F.5's combat content layer: what an ability is,
where each field is read, what a cost may do, how a status is stored and
ticked, and how an enemy chooses. It describes what the code does. Anything
proposed, measured once, or deferred lives in `M2F5_FEASIBILITY.md` and
`M2F5_ARCHITECTURE.md`.

Read `BATTLE_SCENE.md` first for the scene, and `BANKED_EXECUTION.md` for why
any of this is reachable at all.

---

## 1. Where it lives

| Part | Where | Why there |
|---|---|---|
| the pipeline | `src/world/combat_abil.s`, **bank 5** | combat execution; reached by the per-frame far call, never from the NMI or the streamer |
| the call sites | `combat_resolve.s`, `combat_sched.s`, **bank 5** | the resolver's stage machine and the round machine both consult it |
| the ownership guard | `combat_adapt.s`, **bank 4** | §4 below; it reads RAM rather than calling across a bank boundary |
| the submenu | `battle.s`, **bank 4** | the presentation |
| the content | `assets/world/battle/battle.json` → `BTRES`, **bank 6, window B** | authored, compiled, read through the window the whole battle |
| the enumerations | generated into `world_battle.inc` | §2 |
| the state | the combat overlay at `$04A2`, `PRODUCTION_MEMORY_MAP.md` §3b | **zero new permanent RAM** |

`combat_abil.s` was 025-B's gated feasibility prototype. 025-C adopted it into
`WORLD_OWN` and removed the gate, so **`make abil-feasibility` is retired** —
it would now link the module twice. The target survives as a recipe that says
so, for the reason the retired dispatch controls do: a target that quietly
vanishes is indistinguishable from one nobody noticed was stale.

---

## 2. One table per field, indexed by ability, Y carrying the index

`lda bt_abil_power, y` is one instruction. The assessment's 16-byte record
would need a shift or a pointer on every field, and the total bytes are
identical either way — the *code* is not. The same convention the enemy
definitions already use.

**Y is the ability and X is the combatant, throughout.** Every routine's
header says which it takes. `act_ability` holds the committed index, and a
routine that needs it loads Y itself rather than trusting a caller's register.

The fields: `kind`, `power`, `flat`, `acc`, `elem`, `ckind`, `camt`, `cslot`,
`tmode`, `hits`, `sid`, `schance`, `sdur`, `name`.

**The enumerations are generated from the validator's own tuples.** `AK_*`,
`CK_*`, `TM_*` and `SS_*` come out of `AB_KINDS`, `AB_COSTS`, `AB_TARGETS` and
`AB_STATUSES` in `tools/gen_world_assets.py`, so the index the asset compiler
writes and the constant the runtime compares against cannot drift. Only
`BLIND_PENALTY` and `POISON_STEP` are hand-written engine constants, and
`world.inc` says why each has to be: the paths that read them have no ability
record in hand.

**They are emitted to the CONSTANTS include, not the data include.** Bank 5
includes only `world_battle.inc`; `world_battle_data.inc` is included by
`battle.s` alone, because a label in it would be emitted into every object
that saw it. A constant placed in the wrong one fails to assemble with
"Symbol is undefined", which says nothing about which file it should be in.

**The labels are fixed-stride and NUL-terminated.** Six characters padded plus
a terminator, seven bytes, so the submenu reaches entry *i* at `i * 7` —
computed as `(i << 3) - i`, with a link-time assertion pinning the stride
because those three instructions encode it.

### 2.1 `AB_EMPTY` is `$FF`

Zero is ability 0 and ability 0 is a real spell. The fourth time this project
has needed the rule, after `bt_mark`, `bt_ehit` and `anm_shake`.

---

## 3. Costs

Four kinds — free, MP, HP, limited-use — and three rules that are not
negotiable.

**Affordability is checked before commitment and again at it.** The pool can
change between selection and commitment, so an affordability answer may never
be cached.

**A cost is deducted exactly once per ACTION, not per entry.** `act_cost_paid`
is the latch and it lives in the same code path as the deduction, so a
three-hit FLURRY or an all-target BLAZE pays what one hit does. The only
workload that distinguishes once-per-action from once-per-entry is one with
more than one entry, which is why the test uses the authored multi-hit
ability and asserts its hit count really exceeds one.

**An HP cost may not reduce the payer below 1.** The test is strict: a payer
holding exactly the cost is refused, because paying would leave zero and zero
is dead.

A refusal is **pre-commit** and costs nothing — no deduction, no draw, no turn
consumed. The one post-commit case is an action with no legal target: the cost
is paid and the turn is consumed, which is the ratified no-refund policy.

### 3.1 Battle-local MP, and the eight bytes it took

The combatant model had no MP at all before 025-C; MP lived only in the
persistent party state. 025-B's escalation drew eight of the protected overlay
bytes for `cb_mp_lo` / `cb_mp_hi`, and `init_party_mp` copies the persistent
pool in **on the entry path only** — which is what preserves battle-local MP
across an environment recomposition and a diagnostic formation replacement.
Nothing writes `pty_mp_*` during a battle: the one-way copy is what keeps
combat and exploration separate, and the replenishment a diagnostic re-entry
produces is an accepted temporary limitation.

**`cb_mp_lo` is `PTY_MAX` wide, so `cb_mp_lo + 4` IS `cb_mp_hi + 0`** — the
`pty_resolve` adjacent-field hazard. An enemy can never hold an MP-cost
ability (the asset compiler refuses one), so the enemy index is unreachable;
`abil_affordable` and `abil_pay` bound the slot anyway, because an unreachable
index into a packed array produces a plausible wrong answer rather than a
fault.

**`sty abs, x` does not exist.** Only `sta`, `lda`, `ldy` and `dec` index
absolute with X, so `abil_pay`'s MP arm holds the new low byte on the stack
rather than in Y — and in `cmb_a`, which the resolver owns across the cost
step.

---

## 4. Statuses

Eight, in a closed set, packed into four overlay bytes that M2-F.1 had already
declared:

| byte | contents |
|---|---|
| `cb_st_incap` | an exclusive group: `(kind << 4) \| duration`, kind ∈ {Sleep, Paralysis, Confusion} |
| `cb_st_speed` | an exclusive group: kind ∈ {Haste, Slow} |
| `cb_st_pois_sil` | **two independent nibbles**: Silence high, Poison low |
| `cb_st_blind` | Blind in the low nibble; the high nibble is reserved |

Refresh and replacement fall out of writing the packed byte: the same kind
refreshes its duration rather than stacking, and a different kind of the same
exclusive group replaces it. **Clearing an exclusive group clears its KIND
with the duration**, because a kind with no duration is not a representable
state.

**Poison and Silence share a byte, so a cleanse masks rather than zeroes.**
The only test that can catch a whole-byte write is one on a target carrying
both.

### 4.1 The lifecycle runs once per round, in a fixed order

`do_init`, after the round bits are cleared and before initiative is rolled:

1. `status_tick` — every duration, every combatant, exactly once.
2. `status_poison` — the round-boundary damage.
3. the initiative rolls.

**Once per round is binding.** A per-turn tick makes a status's real length
depend on turn order, which the player cannot see. And the order *within* the
round matters twice over: a Poison expiring this round must not also damage,
and a Haste or Slow expiring this round must not scale the initiative rolled
immediately below. That is why Poison is a separate routine rather than a step
inside the tick.

**Poison cannot kill.** `POISON_STEP` floors at 1 HP, so neither call can
change liveness and the `both_sides_live` verdict taken above them still
holds when they return.

### 4.2 Blocking, redirecting and gating are three different things

* **Sleep and Paralysis block the turn**, in `schedulable` — the one
  eligibility predicate, because `do_select`, `cb_enemy_turn` and
  `do_validate` all consult it and a blocked combatant must be skipped by
  every one of them.
* **Confusion does not block; it takes OWNERSHIP.** Blocking it would make a
  confused combatant do nothing at all, which is Sleep. `cb_sync_actor`
  refuses a confused member and `cb_enemy_turn` drives it through the same
  `ai_choose` an enemy uses. **Both halves landed in one revision**, because
  refusing ownership without a producer would hang the round on a turn nobody
  could take.
* **Silence gates magical abilities alone.** A physical skill, an item and
  DEFEND are unaffected, which is why the test reads the ability KIND rather
  than the command.

### 4.3 The confusion predicate is read in two places, and the bank boundary is why

`status_confused_p` is in bank 5. `cb_sync_actor` is in bank 4, and invariant
11 forbids calling across. The state is RAM — `cb_st_incap` is an overlay
alias — so reading it in bank 4 is sound, but it **is** a second reading of
one predicate, the shape that produced the palette-oracle and `tile_path`
defects. Two things keep it honest: both sites compare against the same
generated `SS_CONFUSION`, and a host test asserts neither spells the nibble
test another way.

**If a third reader appears, the answer is to publish the verdict, not to copy
the test again.** A flag published by bank 5 was the alternative and is wrong
*here*: bank 4 runs before bank 5 in `battle_frame`, so the player would own a
confused member for the one frame before the publication.

### 4.4 Effective statistics are derived, never stored

`status_agi_scale` returns the scaled agility and `cb_eagi` is not mutated.
Storing it would compound the scaling every round — and it is the party
model's "nothing derived is stored" applied to the battle model.

### 4.5 Immunity is absent, and the check is absent with it

There is no immunity predicate. An early draft had `status_immune_p` called
before the roll — the right place, because an immune target must consume no
sample — but no enemy definition carries an immunity mask, so it answered "no"
unconditionally. That is BPI-001-R2's rule: **a gate on a condition no
producer writes is a trigger waiting to be re-enabled by accident.** Its seven
bytes went to the revival exception in §5.3 instead.

`status_apply` carries a comment at the exact line the call belongs on, above
the chance read, so adding immunity is two instructions in a known place.

Resistance — a reduced chance rather than a refusal — is also absent, for a
different reason: it is a balance parameter and 025-A D4 defers it.

---

## 5. Magnitude

`abil_magnitude` handles every kind, because the scaling is shared and only
the mitigation differs:

| kind | magnitude |
|---|---|
| magical | `MAG * power / 16` less `RES / 2`, floored at zero |
| heal | `MAG * power / 16` plus the authored `flat`, no mitigation |
| revive | the authored `flat` alone, unscaled |
| cleanse | none |
| physical | the melee pipeline, with ATK scaled by the authored power |

**"RES is to MAG what DEF is to ATK", and the row step is absent rather than
skipped.** A magical ability must not inherit melee row penalties, and the
cheapest guarantee is that the magical path does not contain the step. A
shared pipeline with a conditional around it would be one branch away from a
defect nothing visible would reveal.

**Magical damage rejoins the melee pipeline at step 11** — the critical
multiplier, the DEFEND halving and the minimum of one — because those are
properties of being damaged rather than of being struck with a weapon. **A
heal, a cleanse and a revival take none of them**: a critical heal is not an
authorized mechanic, DEFEND halving a heal would be absurd, and a minimum of
one would turn a zero-magnitude cleanse into a one-point effect.

**A physical skill takes the melee pipeline whole**, row penalties included,
because it *is* a weapon attack. The one place it differs from an ordinary
attack is the authored power: 16 is ×1.0, which is why an ordinary attack
needs no multiply at all.

### 5.1 `cb_heal_hp` is the one healing routine and there is not a second

An early draft of `combat_abil.s` carried its own `abil_heal` and
`abil_hp_max` — saturation at maximum, the never-revive refusal, both maximum
sources — every one of which 023-D had already implemented as `cb_heal_hp` and
`max_hp`. That is the palette-oracle / `tile_path` / `bench_labels` shape for
the sixth time, and the copy would have been the one deciding whether a heal
saturates. The copies were deleted before they shipped.

#### 5.3 The revival exception, and the gate that hid it

**`do_entry`'S POST-COMMIT RE-VALIDATION MADE REVIVAL UNREACHABLE.** The
addendum §1.6 names exactly one eligibility exception — a revival targets a
combatant ordinary eligibility refuses — and every other check in the pipeline
already admitted it: `tseq_build`'s `ko_ally` mode, and `abil_revive`'s own
present-and-not-alive test. `do_entry` re-validates the entry's target as LIVE
*and* ALIVE after commitment, and negated it. `AF_NEGATED` zeroes the
magnitude and `do_apply` returns before any arm runs, so the cost was paid,
the turn consumed, and the ally left dead.

The exception therefore belongs in `do_entry`, not in `abil_revive`: what had
to be prevented was the NEGATION, which happens two stages earlier than the
effect. An absent slot is still negated — nobody is there to revive.

**Only an end-to-end revival test could see it.** Every unit-level piece was
correct in isolation.

`abil_revive` calls the existing healing routine, and **the order is load
bearing**: `cb_heal_hp` refuses a combatant that is not ALIVE — that is its
never-silently-revive guard — so a revival raises the bit first and heals
second, which is precisely why the guard cannot also live in the revival. HP
is zeroed before both, so the restored amount is exactly the authored `flat`
rather than that plus whatever a KO left in the field.

### 5.2 Accuracy

The base is the ability's authored accuracy; `ACC_BASE` remains the ordinary
attack's. The ratified agility differential, floor and ceiling are unchanged —
only what they start from moved. **The Blind penalty is subtracted before the
floor**, so a blinded combatant still cannot fall below `ACC_FLOOR`: the
penalty reduces the chance, it does not create an impossible action.

---

## 6. Targeting

`tseq_build` writes an ordered sequence of slots into `act_tseq`, one entry
per hit, and `act_hits` is its length.

**Each eligible combatant appears exactly once for a group action**, so an
entry invalidated after commitment is *skipped* at resolution rather than
redirected — which is what forbids an invalid entry striking another
combatant twice. **Repeated hits repeat the entry, not the cost.**

The authored `target` field decides everything, including presentation:
`bt_sub_publish` derives the cursor's side and whether the single/all toggle is
offered from it. M2-D decided both **positionally** —
`BT_SUB_FIRST_ALLY` said rows 2 and 3 target allies, `BT_SUB_SINGLE_ONLY`
named one row — which was a true statement about four fixed labels and is not
a statement anyone can make about an authored per-character list. Both
constants are **removed**, not deprecated: a constant nothing reads is a
constant someone will read again.

**A random-target ability cannot sit in a character's menu.** The player
chooses nothing, so the submenu would enter target selection with a cursor the
resolution ignores. The asset compiler refuses it; bank 4 carries no guard,
because a guard on an unrepresentable state is dead code pretending to be a
safeguard.

---

## 7. Enemy behaviour

A behaviour is a weighted rule list — at most eight rules, each a
`(weight, ability)` pair — selected by `cb_ai`, which the asset compiler
already validated and `init_enemies` already copied. **Enemy variety costs
zero RAM.**

### 7.1 One logical sample for both decisions

Weighted ability selection plus target selection naively needs two samples;
the ratified contract is one per enemy turn. `ai_choose` draws one value over
the **product**:

```
n       = total_eligible_weight * eligible_targets
sample  = range_reject(n)                       ; ONE logical sample
ability = the weight bucket (sample / targets) falls in
target  = the (sample mod targets)-th eligible combatant
```

Unbiased, because a uniform value over *W × T* partitions into independent
uniforms over *W* and *T*. One `inc rng_calls`. Raw rejection draws stay
separately observable, because the partition happens after acceptance and
touches no counter.

The 8-bit bound is the asset compiler's: it refuses a behaviour whose
`sum(weights) * AB_MAX_TARGETS` exceeds 255, and says the **distribution** is
what matters rather than the scale. The overflow is tested in the runtime
anyway, because an unreachable state that silently wraps is how a biased
modulus got into this project once already.

### 7.2 Eligibility precedes weight

`ai_weigh` admits a rule only if its ability is affordable, not silenced away
and has a legal target — so an enemy never selects an action merely because
its definition exists. `ai_rule_for_weight` walks the **same filter in the
same order**, because two different filters would bias the distribution
silently; that is why `ai_rule_ok` is one routine called twice rather than two
tests written twice.

**`ai_rule_ok` holds the ability id on the stack**, because
`ai_eligible_count` calls `tseq_side_base`, which lays its two slot ranges
down in `cmb_a+3`, `+5`, `+6` and `+7` — and `+7` is where the ability id
sits. Without the push, `ai_rule_for_weight` would read a *slot number* back
out as the chosen ability. The walk in `ai_weigh` would have survived it,
because that one rewrites the field on the next iteration; only the routine
that returns the id would have been wrong, which is the half a
weight-distribution test would not see.

### 7.3 The fallback is the inherited one

When no rule is executable, `ai_fallback` calls `ai_action` — M2-F.4's bounded
ATTACK-or-DEFEND — so a behaviour list that admits nothing degrades to what
already shipped rather than to a second policy.

### 7.4 `ai_target` is deleted

It counted the living party, drew over the count and walked to the ordinal,
which is exactly `ai_eligible_count` and `ai_nth_eligible` — except that those
take their range from the **actor's** side and so serve a confused party
member as well as an enemy. Keeping both would have been the fifth
same-shape defect here, and the copy deciding an enemy's target would have
been the one nothing compared against the other. Three of M2-F.4's negative
controls moved with the logic.

### 7.5 The rule lists are emitted in `BT_ENEMY_AI` order

`cb_ai` holds the index `BT_AI_*` names, where **PASSIVE is 0 and AGGRESSIVE
is 1**. An early draft emitted the lists in its own reading order —
(aggressive, passive, caster, support), a perfectly reasonable one — which
silently gave every aggressive enemy the passive list and vice versa. Nothing
would have crashed: GRUBs would simply have stood and guarded, and every
legality oracle would have passed. The order is derived from the one tuple
that defines it, and a test requires at least one enemy to actually use an
ability rather than only to use a legal command.

---

## 8. Presentation

Three changes, every one of them a removal.

* **The submenu labels its rows from `bt_abil_name`.** M2-D spelled four
  labels in bank 4 — FLAME, FROST, MEND, WARD — and WARD is not in the
  authored set at all. A second copy of a label is how a menu comes to say
  FROST while the resolver casts something else.
* **The side and the group mode come from the authored `target` field**, §6
  above.
* **The status panel's MP field reads `cb_mp_*`.** It read
  `party_get(PF_MP)`, with a comment saying "which a battle does not change" —
  true until abilities acquired real MP costs. That is the exact defect
  024-E-R1 found in the HP field, where the panel displayed the pre-battle
  figure through six damaging attacks. **When a battle-local copy of a
  persistent field appears, every display of that field is a candidate
  defect.**

`bt_hp_emit` now **jumps** to `bt_figure_emit` rather than falling through to
it. Inserting `bt_mp_emit` between them made the HP path fall into the MP
path, which overwrote the value pair and emitted MP in the HP column:
ROWAN's 48 rendered as 12, SABLE's 34 as 30, BRIAR's 60 as 4. Every figure
was a real figure belonging to a real field, which is why it read as a
plausible panel rather than as corruption. **A fall-through is a dependency on
textual adjacency and nothing enforces it.**

### 8.1 The resource cost is visible before the player commits — F5-UI-001

The Executive reported that LUNGE reduces the acting character's HP with no
way to tell beforehand. Its authored cost is `hp`, amount 5, and it was
behaving **exactly as authored**: the finding is about presentation, and no
balance parameter moved.

A submenu row is now `cursor + six-character label + three-character cost`:

| authored cost | row renders | source |
|---|---|---|
| `mp`, amount *n* | `nMP` | `bt_abil_camt` |
| `hp`, amount *n* | `nHP` | `bt_abil_camt` |
| `limited` | `x<remaining>` | `cb_limit`'s nibble, **not** the authored allowance |
| `free` | three spaces | — |

Measured on ROWAN's list: `>LUNGE 5HP`, ` FLURRY5MP`, ` GUARD    `,
` MEND  3MP`. A six-character name abuts its cost, which is the consequence
of fitting ten characters into the panel's existing column rather than a
defect.

**The figure is read from the authored tables, never restated.** A second copy
of "FLAME costs 4 MP" in bank 4 is the `bt_sub_1`..`bt_sub_4` mistake again:
the menu would say one figure while `abil_pay` deducted another, and nothing
would fail. `bt_menu_cost` reads the same `bt_abil_ckind` and `bt_abil_camt`
that `abil_affordable` and `abil_pay` consult.

**A limited-use ability shows what is LEFT.** A figure that did not count down
would be worse than none — it would tell the player a spent ability is still
available. The nibble selection repeats `abil_limit_nibble`'s arithmetic
rather than calling it, because that routine is in BANK05 and invariant 11
forbids the call; both sites read the same `bt_abil_cslot`.

**One command per row, and that is what decided the layout.** The column is
`6 * (10 + Q_CMD_HEADER) = 84` queue bytes — *exactly* `Q_BUDGET_WORLD`. A
separate cost column would be a second queued command in the same frame, and
the menu column plus a four-row cost column is 66 + 28 = 94; a command is
refused WHOLE, so one of the two would simply not appear. There is no margin
left for another producer in that frame.

**The suffix is staged before `wtext_cursor` runs.** `tmp0` and `tmp1` are the
live cursor between `wtext_cursor` and `wtext_write`, and `bt_sub_ability`
clobbers `tmp5`; resolving the cost before the cursor exists keeps the two
apart structurally rather than by which scratch each routine happens to touch.

**The asset compiler refuses an authored amount over 9.** `cost_digit` adds
the amount to the `'0'` glyph, so 10 would render as the glyph after `'9'` —
wrong rather than clipped, which is what the panel's four-digit cap exists to
prevent. The nibble's own 1–15 bound is kept alongside it: 16 charges cannot
be *stored* and 10 cannot be *displayed*, and relaxing the display bound must
not quietly relax the storage one.

### 8.2 Making the cost visible found a dead mechanic

The first render said `WAKEN X0`. **`clear_volatile` zeroes `cb_limit` and
nothing ever seeded it**, so `abil_affordable`'s CK_LIMITED arm refused every
limited-use cast for the whole battle — WAKEN and SOOTHE could not be used by
any character in any formation.

Nothing failed. The refusal is pre-commit and consumes no turn, so the menu
simply did not respond, and no oracle read a charge count. `init_limits`
loads the authored allowance into the nibble `bt_abil_cslot` selects, once per
battle, resolved through `pty_id` rather than the slot — a party of two may
occupy slots 0 and 3, and indexing the roster by slot would give a member
someone else's charges.

`init_party`'s closing `bpl slot` sat at exactly −128, as CLAUDE.md predicted
the next change inside it would discover; it is `bmi exit` / `jmp slot` now.

### 8.3 MAGIC and SKILL are distinct lists — F6-UI-001

The Executive reported that both commands showed the same abilities. They did:
**`bt_sub_ability` indexed `bt_char_abil` with no reference to `bt_cmd` at
all**, so a character's whole list appeared under both, and a player pressing
SKILL saw spells.

**The classification is the RESOURCE's and the split happens at build time.**
An ability's category is derived from its authored `kind` — `physical` is a
**SKILL**, everything else is **MAGIC** — so no ability record needed editing
and no provisional assignment or balance parameter moved, which the delegation
forbids doing merely to separate the menus. An explicit `category` key
overrides the derivation, so future content can classify freely without the
engine learning a second rule; the validator refuses a value that is not one
of the two and names the ability.

| | authored `kind` | command |
|---|---|---|
| FLAME, BLAZE, FROST, MEND, RALLY, WAKEN, PURGE, SOOTHE, DAZE, DRAIN, SPORE | `magical`, `heal`, `revive`, `cleanse`, `status` | **MAGIC** |
| LUNGE, FLURRY, GUARD | `physical` | **SKILL** |

The asset compiler emits two tables into bank 6:

| table | size | contents |
|---|---|---|
| `bt_char_abil_cat` | 32 B | the split lists, `AB_EMPTY` padded, at `(character * AB_CAT_COUNT + category) * AB_PER_CHARACTER + row` |
| `bt_char_cat_count` | 8 B | how many rows each (character, category) actually has |

`bt_sub_ability` is therefore an **index** again, not a walk: it adds
`bt_cmd - BT_CMD_MAGIC` to the character term and reads the row. **A filtered
walk over the unsplit list was written first and measured 68 bytes against
this 25**, in a bank already at its ratified ceiling — so splitting in the
compiler is what made the correction fit without an allocation request. It
also removes the possibility of the classifying rule living in two places.

**The lists are COMPACT, so the array's width is not the cursor's range.**
`bt_char_cat_count` is what the cursor wraps on; UP from row 0 asks for the
count and DOWN probes the candidate row and wraps to 0 on `AB_EMPTY`. The
count is requested through `bt_sub_ability` itself with a row of **`AB_EMPTY`**
— `BT_SUB_COUNT` was the sentinel first and it **collided**, because
`bt_menu_draw` iterates six rows, so row 4 asked for the count and got it back
as an ability id: measured on the rendered menu as MAGIC's fifth and sixth
rows reading `RALLY 8MP` and `MEND  3MP`. The row bound lives inside
`bt_sub_ability`, after the sentinel test and nowhere else; removing it let
rows 4 and 5 read into the next (character, category) block, which rendered a
character with no skills a SKILL list of `BLAZE 9MP` and `MEND  3MP`.

**A character with no ability of a category sees an empty list**, which is one
cursor row and five blanks. A is refused, B returns to the commands.

Costs, affordability, commitment and every Resonance combination are
unchanged: the row resolves to the same ability id it always did, through a
different index.

---

## 9. What is not here

No experience, levelling or progression. No inventory or equipment effects.
No elemental multiplier — `elem` is authored and compiled and nothing reads
it. No Resonance mechanic. No victory or defeat handling, so **a wiped party
idles forever** and leaving and re-entering is the authentic remedy. No
per-status presentation: a slept combatant's turn is skipped silently, with no
message, because bank 4 has 32 bytes left.

### 8.4 The command column is context-sensitive — 026-G-R1

MAGIC is omitted when the acting character has no magic and SKILL when it has
no skills, and the column is **compacted** — the commands below the omission
move up a row, and there is no empty selectable row.

**`bt_cmd` REMAINS THE COMMAND IDENTITY AND IS NEVER A FILTERED ROW.** That is
the ratified architectural choice and it is what keeps the nine routines that
compare `bt_cmd` against `BT_CMD_*` correct without touching one of them —
`bt_command_chosen`, `bt_group_ok`, `bt_sub_ability`'s category term, the
request publication, the pose sequencer and the rest. The row is *derived*
from the identity, in two accessors and nowhere else.

| | |
|---|---|
| `bt_cmd_block` | → `Y` = the acting character's eight-byte block, through `pty_id` |
| `bt_cmd_index` | → `Y` = that block plus `bt_cmd`, the index into every command-keyed table |
| `bt_row_cmd` | a MENU row → the command it shows, `BT_CMD_NONE` past the end |

`bt_cmd_string` blanks `BT_CMD_NONE`, so a short list leaves its tail rows
clear; `bt_menu_selected` marks the row whose **command** is selected rather
than row `bt_cmd`; and `cb_sync_actor` clamps the cursor onto ATTACK when — and
only when — the incoming character cannot choose the command it stands on.

**THE VISIBILITY IS THE RESOURCE'S AND THE NEIGHBOURS ARE TABULATED.** The
asset compiler emits four eight-byte blocks per character into bank 6, all
derived from `bt_char_cat_count` so nothing new is authored:

| table | contents |
|---|---|
| `bt_char_cmds` | row → command, `BT_CMD_NONE` padded; `[6]` is the row count |
| `bt_char_cmd_row` | command → its row, `BT_CMD_NONE` when omitted — also the "is it selectable" test |
| `bt_char_cmd_next` | command → the selectable command below it, wrapping |
| `bt_char_cmd_prev` | command → the selectable command above it, wrapping |

The neighbour tables are what let a cursor arm skip an omitted command in **one
indexed read**. The obvious alternative — step the id, ask whether it is
selectable, repeat — measured nine bytes of bank 4 per arm plus a twenty-byte
predicate, in a bank that had seven. The stride is eight so the index is three
shifts and no multiply, and the row count rides in the padding the stride
already pays for.

**ATTACK IS ALWAYS SELECTABLE AND THE CLAMP DEPENDS ON IT.** It carries no
category, so a list can never be empty; the compiler asserts it rather than
assuming it. A character with **neither** category is offered ATTACK, DEFEND,
ITEM and FLEE — no shipped character reaches that, which is why
`command_blocks` is a callable function and `HostCommandVisibility` drives it
with counts the content does not author.

**A hidden command still has neighbour entries**, because the cursor can be
standing on one when the actor changes and a key is pressed before the clamp is
seen. The answer is the nearest selectable command in that direction, which is
*not* the same as stepping from where the hidden command would have sat — a
first draft did that and DOWN from a hidden SKILL skipped DEFEND entirely.

**A STALE CHARACTER INDEX WAS FOUND HERE.** Both of `bt_cmd_block`'s guards
reach the exit through a `bcs`, which is taken with the carry **set** — so a
shared `sec` / `rts` returned "valid" for exactly the cases it was written to
reject, with `Y` holding whatever the caller left there. The column is redrawn
from the **dirty chain**, a frame or more after `cb_sync_actor` asks, so
`act_actor` really can be `CB_EMPTY` at the draw: character 1's menu rendered
`ATTACK, ITEM, FLEE, blank, FLEE, ATTACK` with the cursor on two rows at once.

Affordability is **not** visibility: a category whose abilities are all
unaffordable is still listed, because hiding it would conceal the reason the
player cannot cast. The resources are bank 4 **4,056** of the ceiling
Headquarters raised to 4,056, and bank 6 **4,049** of the ratified 4,100.
