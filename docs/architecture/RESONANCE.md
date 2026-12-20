# Resonance

The living description of the mark-and-reaction mechanic. Adopted into
production by 026-C; measured in isolation first by 026-B
(`M2F6_FEASIBILITY.md`) and reconciled against the reserved architecture by
026-A (`M2F6_RECONCILIATION.md`).

`src/world/combat_reso.s` is the implementation and it is in **bank 5** with
the rest of combat execution. `src/world/battle.s` holds the presentation, in
**bank 4**. `assets/world/battle/resonance.marks` is the authoring.

---

## 1. What a mark is

A **mark** is a transient state on one combatant, placed by another, which a
later compatible action can consume for a bonus. It has a **type**, a
**creator** and a **round of application**.

**A mark's type is the applying ability's authored `element`.** `battle.json`
has carried `elements` — none, fire, ice, bolt, wind, earth, light, dark —
since M2-D, and every ability declares one; `bt_abil_elem` has been emitted
since 025-C. Reusing it rather than inventing a parallel enumeration has four
consequences and all four are load bearing:

* the milestone adds **three** ability tables rather than four;
* element 0 is `none`, so **zero means "no mark" in both new tables without a
  second sentinel**;
* each type gets its own 8×8 sigil, which is what satisfies R18's requirement
  that mark types be distinguishable;
* the authored pair of element names in an `apply` and a `react` record is the
  whole of R20's "combinations are resource-defined" — there is no second
  concept to keep in step.

---

## 2. The state, and why it costs no RAM

Two arrays, both `=` aliases over the M2-E scene overlay, both reserved by
M2-F.1 and **both write-only until 026-C gave them a reader**.

| Field | Address | Offset | Size |
|---|---|---|---|
| `cb_mark` | `$0522` | +128 | `CB_MAX` = 8 |
| `cb_mark_meta` | `$052A` | +136 | `CB_MAX` = 8 |

`cb_mark[s]` holds the active mark's type, or **`CB_NO_MARK` = `$FF`**.
**It is not zero**, because zero is a valid element index and because four
separate defects in this project came from a byte that names something being
"cleared" to zero — `bt_mark`, `bt_ehit`, `mark_draw` and `anm_shake`.

`cb_mark_meta[s]` is **packed**:

```
bits 0-2   the CREATOR's combatant slot, 0..7
bits 3-4   the round of application, modulo 4
bits 5-6   unused
bit  7     MARK APPLICATION PENDING  (transient, within one entry)
```

R05 and R19 need a creator identity that M2-F.5 stored nowhere. Eight more
overlay bytes was the obvious answer, and the overlay's 42 spare bytes are
PROTECTED, so they would have needed the same authorization as any other draw.
`CB_MAX` is 8, which is three bits; the round needs two; so both fit in a byte
that was already allocated and is already cleared per battle.
**`src/world/ram_world.s` is untouched by this milestone: no `.res`, no new
alias, no new zero-page byte.**

### 2.1 Why the round is modulo 4 and not a parity bit

`ram_world.s` has said "mark expiry reads it modulo 4" since the field was
reserved, and two bits are strictly safer than one. With one bit the sweep can
only ask "is this the other parity", which an age of 1 and an age of 3 both
satisfy — so a mark that somehow outlived its boundary would live for ever.
Two bits let the sweep compute an **age** and expire anything two rounds old or
more, which is self-correcting.

`cb_round` is one byte and `inc` wraps at 256. The age is a **masked
difference**, so the wrap is not a special case: modular subtraction is exact
in any modulus that divides 256. That is why the "round-counter wraparound"
negative control has nothing to find.

### 2.2 Bit 7 is a deliberate overload and the resolution order forced it

026 §9 puts the Resonance claim and the reaction **before** the primary HP
mutation — the reaction scales the magnitude, so it must — and puts mark
application **after** the status rider. The verdict reached in `reso_evaluate`
therefore has to survive `apply_hp`, the `bt_ehit` accumulation and
`status_apply`, across which no register survives and during which `cmb_a` is
not the caller's.

`act_res_done` cannot carry it: addendum §1.5a sets that bit **on entry to**
the evaluation, so by the time mark application runs it reads "claimed", which
is equally true of a second entry against the same target.

One more overlay byte would carry it. Bit 7 of a byte belonging to the same
combatant carries it for nothing, and it composes correctly with the two things
that clear the field — `clear_volatile`'s zeroing and R19's KO clear. **A
target killed by the very entry that claimed the evaluation therefore acquires
no mark**, which is what R19 wants and which falls out of the overload rather
than needing a check of its own. It was observed doing exactly that on the
first measurement attempt, where it looked like a broken application path until
the enemy's HP was read.

---

## 3. The rules, and where each one lives

All twenty binding rules, with the code that makes each true. Several are
**structural** — made unrepresentable rather than checked — and those are
marked.

| Rule | Where | Form |
|---|---|---|
| R01 one active mark per combatant | one byte per slot in `cb_mark` | **structural** |
| R02 lasts through the end of the following round | `reso_expire`, age ≥ 2 at the boundary | checked |
| R03 identical application refreshes | `reso_mark`'s two stores | **structural** — a refresh and a replacement are the same store |
| R04 different application replaces | as R03 | **structural** |
| R05 refresh and replacement reassign the creator | `reso_pack`, unconditional | **structural** |
| R06 reaction needs a compatible mark from a DIFFERENT combatant | `reso_evaluate`: type compare, then `reso_creator` vs `act_actor` | checked |
| R07 a miss or full negation cannot trigger | `do_apply` returns at `finish` before the damage arm | **structural** |
| R08 the reaction consumes the mark | `reso_clear_mark` on the reaction arm | checked |
| R09 a reacting action may not replace the mark on that target | the reaction arm does not raise the pending bit | **structural** |
| R10 a failed application preserves the existing mark | nothing writes `cb_mark` before the roll succeeds | **structural** |
| R11 reactions need no extra accuracy or Resonance roll | the reaction arm takes no draw and does not touch `rng_calls` | **structural** |
| R12 as R11 | measured: `+2` draws per reacting action, both the accuracy and critical rolls the action would take anyway | measured |
| R13 evaluate once per combatant per action | `act_res_done` as a bitmask, tested and set before anything is qualified | **structural** |
| R14 evaluated independently per group target | each entry reaches `reso_evaluate` with its own claim; the group flag changes the CHANCE, not the number of evaluations | **structural** |
| R15 secondary effects cannot recurse | `act_sec_done`, per recipient per entry | checked |
| R16 the party and the enemies share one system | every routine is slot-indexed over `CB_MAX` with no side branch; `bt_mark_pos_any` has both arms | **structural** |
| R17 ordinary unmarked attacks create no marks | `reso_evaluate` returns at `abil_current` | **structural** |
| R18 marks are visibly identifiable, and types distinguishable | one sigil per element, `bt_mark_tile` indexed by type | checked |
| R19 KO clears the mark and the creator metadata | `apply_hp`'s KO arm calls `reso_ko_clear`, in the same code path as the write that reached zero | **structural** |
| R20 combinations are resource-defined | `apply` and `react` records in `resonance.marks` | **structural** |

---

## 4. The resolution order

026 §9's semantic precedence, with the two Resonance entry points in place.
`do_apply` in `src/world/combat_resolve.s`:

```
  target eligibility      do_validate / do_entry
  accuracy                do_acc
  negation / immunity     do_entry, AF_NEGATED
  base effect             do_crit -> damage -> act_dmg_lo/hi
  ── hp_path ──
  claim the evaluation    reso_evaluate   (act_res_done, per combatant)
  qualify the reaction    reso_evaluate   (type, then creator != actor)
  apply reaction bonus    reso_bonus      (scales act_dmg_lo/hi)
  primary HP mutation     apply_hp        — and the KO, and reso_ko_clear
  the struck set          bt_ehit accumulation
  status rider            status_apply
  mark application        reso_mark       (only if claimed and no reaction)
  secondary effects       act_sec_done
  publish outcomes        AF_MSG_PENDING
```

**The reaction has to precede the HP mutation** because it scales the
magnitude, and `apply_hp` is what reads it. There is no later point at which a
bonus could still reach the write.

**Mark application has to follow the status rider**, which is why the verdict
needs a carrier across those three calls — §2.2.

---

## 5. The probability

Approved as provisional by 026 §7; final balance tuning is out of this
milestone's scope.

```
single = clamp(0, 85, B + floor(LCK / 2))
group  = max(0, single - 20)
```

**The cap is applied FIRST and the group penalty SECOND.** The other order
gives 85 for a group at LCK 99 where 65 is required. Base 50 at LCK 99 is
**85% single, 65% group**, which is the worked figure the delegation carries.

`B` is the ability's authored `apply` base, bounded 1..85 by the compiler:
zero would be indistinguishable from applying no mark, and a base above the cap
is a figure the game can never show. **The cap of 85 means an ordinary mark
application can never be certain, however high Luck goes.**

A chance of zero **takes no draw at all**, which is what keeps the RNG
accounting exact.

---

## 6. The reaction bonus

Authored in **sixteenths**, 1..15, and scaled as `(16 + n) / 16`, truncating.
4/16 is +25% and 8/16 is +50%, which are 026 §9's provisional endpoints
exactly.

**Sixteenths rather than percent, and Headquarters approved the cost.** 026-B
built and measured both: the sixteenths form is `reso_bonus` at **93 bytes**
and the shift-only alternative is **46**, so 47 bytes of bank 5 is the price of
a tunable bonus against one that can express only 25% and 50% with nothing
between. A balance pass that can pick two values has no room in it.

The accumulator is exact in sixteen bits: `act_dmg` is at most 382 before the
DEFEND halving, and 382 × 15 = 5,730.

---

## 7. Authoring

`assets/world/battle/resonance.marks`. **It is not a `.json` and that is not a
style choice** — `load_battle` globs `battle/*.json` and refuses anything but
exactly one match, so a second JSON file there would break the build on sight.
A text asset also suits the content: the sigils are pixel rows in the same
`.0123` alphabet `.battlesprites` uses.

Three record kinds:

```
apply <ABILITY> <base>              the ability applies a mark of its OWN
                                    element, at authored base probability
react <ABILITY> <element> <n>       the ability reacts to <element>, consuming
                                    the mark and scaling by (16 + n) / 16
mark <element>                      eight rows of eight: the sigil
```

### 7.1 What the compiler refuses, and why each refusal exists

* **a `mark` or `mark_base` key on an ability record** — permanently. A mark's
  type belongs to the ability's `element` and its probability to
  `resonance.marks`; a per-ability key would be a second place for the same
  fact to live. The refusal predates this milestone and its message, which
  claimed the fields were "emitted inert", was **inaccurate** and is corrected:
  nothing was ever emitted.
* **an applier whose element is `none`** — element 0 is the value that means NO
  MARK, so the application could never be observed.
* **an applier or reactor that is not `physical` or `magical`** — `reso_mark`
  is reached from the damage arm's claim, so a restorative ability's mark would
  never be applied, and a reaction scales a magnitude a restorative ability does
  not produce. Refused at the compiler rather than left to look like a runtime
  defect.
* **a base outside 1..85 or a bonus outside 1..15**.
* **a reactor whose element is `none`** — nothing can carry it.
* **an applied element with no sigil** — R18 violated silently: a mark that is
  set, expires and reacts while nothing on the screen ever said so.
* **a sigil for an element nothing applies** — 16 bytes of CHR and a tile index
  spent on something unreachable.

### 7.2 Every resource tree needs it

The fixture trees under `tests/fixtures/` symlink the whole `battle` directory
and inherit it. The Celestina game tree owns its own `battle.json` and
`field.battletiles`, so it **symlinks `resonance.marks`** into
`assets/world/battle/` — correct here because the two trees' `abilities`,
`elements` and `behaviours` are identical and only `party_abilities` differs,
so a copy could only drift. A tree that gains its own authoring needs its own
file; the build fails with a message that says so, which is the hazard that
broke `make axis-fixture` the day `characters/` was added.

---

## 8. Presentation

`bt_draw_indicators` tail-calls **`bt_draw_marks`**, which walks all eight
combatants and draws one 8×8 sprite per marked one, selecting the sigil with
`bt_mark_tile` indexed by the mark's type.

**`bt_mark_pos_any` has both arms.** The superseded `bt_mark_pos` resolved only
through the enemy cursor table, so a party-side mark had no position source at
all. A sigil sits one tile **above** the selection cursor's box, so a marked
combatant that is also the current target shows two distinguishable indicators
rather than one overwriting the other. The out-of-range path inherits
`bt_enemy_cursor`'s: parked below scanline 239 and therefore not displayed, so
a formation change that leaves an index past the new enemy count for one frame
draws nothing rather than drawing in the wrong place.

**`mark_draw` gets its first reader.** It publishes the SET of combatants whose
sigil was drawn this frame, one bit per slot — which is what lets a
rendered-frame oracle cross-check "the state says marked" against "a sprite was
emitted". It is a set rather than a count for the same reason `bt_ehit` is:
several marks can stand at once and a count cannot say which.

### 8.1 What it costs, measured

| Marks standing | Bank 4 cycles/frame | Live sprites | Peak sprites per scanline |
|---:|---:|---:|---:|
| 0 | 1,496 | 24 | 2 of 8 |
| 4 (enemies only) | — | 28 | 4 of 8 |
| 8 (every slot) | 2,938 | 32 | 5 of 8 |

Zero missed deadlines throughout. Two things about that:

* **A mark costs OAM, not queue bytes.** It does not compete with the menu
  column's 84 bytes and it adds no per-frame VRAM producer — which matters,
  because `M2F4_ACCEPTANCE_MATRIX.md` §5 requires the enemy painter's one-frame
  margin re-measured by anything that does. **A sprite-drawn mark does not
  trigger that obligation; a mark drawn by repainting enemy cells would.**
* **Eight is a bound, not an expectation**, and the figure came from injection
  on a fixture. With the authored content only party abilities apply marks, so
  four is the realistic maximum.

---

## 8a. The enemy side, and why it needed content

**A MARK LANDS ON THE SIDE THE APPLIER ATTACKS, AND A REACTION REQUIRES
HITTING THE MARKED COMBATANT.** So a cross-side reaction is structurally
unreachable: a party mark sits on an enemy and only a party action can consume
it, and an enemy mark sits on a party member and only an enemy action can. Each
side resonates with itself, and R16's one shared system is observable only if
both sides can.

The party side was already reachable: FLAME applies fire (WREN, SABLE) and
LUNGE reacts to it (ROWAN, BRIAR) — two different characters, which R06
requires.

The enemy side was **not**. An enemy applier and an enemy reactor must both be
FREE abilities, because an enemy has no MP and `ai_rule_ok` calls
`abil_affordable` before a rule can be chosen; the `caster` list pairs DRAIN
(free, dark) with DAZE (free, reacts to dark), and **no authored formation
fields two casters**, so the applier was always the creator and `reso_evaluate`
correctly refused. 026-D added DRAIN at weight 3 and DAZE at weight 2 to the
**aggressive** list — both already authored, both free, ATTACK still dominant
at 10 of 19 — which makes the four-enemy formation the accessible encounter.

`HostResonanceSharedSystem` holds all three premises and names the CONTENT as
the cause when one stops being true, so a content gap cannot present as an
engine defect. It is what found this one.

## 8b. The accessible encounter

026 §11 requires one, and the shipped content needed choosing rather than
changing. **On formation 0 a mark is unreachable**: a GRUB has 18 HP and FLAME
does 56, so the enemy that would carry the mark dies to the applying hit and
R19's KO clear correctly removes it. The first measurement reported zero
applications over ten turns and read as a broken application path.

A deliberate party attempt therefore needs an enemy that survives an applier:
**formation 1 (MIXED, CRAWLER at 46 HP engine / 90 game) and formation 2 (THE
WARDEN, 120)**. All measurement of the party side runs on formation 2.

## 9. Accepted limitations

1. **`bt_mark` is superseded and still present.** 026-C left two writers and no
   reader — `bt_anim_tick`'s expiry and `battle_entry.s`'s initialization. Its
   removal is scheduled for 026-E, where the negative-control anchor that
   depends on the expiry line is repointed in the same change.
   `HostBattleResonanceMark.test_the_superseded_single_enemy_mark_state_is_recorded_as_such`
   holds the obligation and fails if `bt_mark` ever acquires a reader.
2. **`act_sec_done` and `act_tseq`'s secondary-effect guard are unchanged.** No
   secondary effect exists to recurse, so R15 is satisfied by a producer that
   is absent rather than by a guard that fires.
3. **No enemy applies or reacts to a mark** until 026-D authors it.
4. **`ram_world.s:862` still describes `act_res_done` as a per-entry guard.**
   Addendum §1.5a makes it a per-combatant bitmask, action-wide, and the
   implementation follows the addendum. The comment is corrected in 026-C.
