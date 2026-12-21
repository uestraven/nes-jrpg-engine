# 026-F-R1 — corrective delegation: implementation and focused requalification

**Assignment:** 026-F-R1, Work Packages A through D, following the 026-F
qualification. **Branch:** `m2f6-resonance`.

**The 026-F candidate is preserved.** Celestina ROM
`e9ec3411cf87eacc3521c96748b5bcc8b1ce103da6176b775ef34221840ec9ea`, engine ROM
`f2b870f78e854d11a055378a73dd2887c986e9cca2db326bd19b3046f8ef490c`, the package
in `release-celestina-026f/` as it was built, and every file under
`evidence/m2f6-resonance/` and `game/celestina-demo/evidence-026f/` are
unchanged by this revision except where §4 records a re-run.

---

## 1. Work Package A — the reaction announcement

**`RESONANCE`, on the message line, followed by the damage figure.**
`cb_outcome_msg` gained an arm tested **before** criticality, because a
critical hit is an amplification the player already understands and a reaction
is the thing the mechanic exists for.

### 1.1 The trigger is `act_react_src`, not `AF_REACTION`, and that is the whole design

`AF_REACTION` is in `AF_PER_ENTRY`, which the top of every entry clears. **A
multi-entry action whose first entry reacted therefore reaches the reading hold
with the bit gone** — so the obvious trigger misses exactly the multi-hit and
group case §D.3 requires.

`act_react_src` was allocated by M2-F.1 as "whose mark a reaction consumed",
written once to its sentinel and read by nothing. 026-F-R1 gives it its first
reader: the reaction arm stores the consumed mark's **creator**, which is the
field's documented content, and `do_retire` clears it to its **sentinel** —
`CB_EMPTY`, not zero, because zero is combatant 0.

**The clearing point is load bearing in both directions.** Clearing at
commitment would delete the thing being announced, because the reading hold
publishes before retirement; not clearing at all would let a stale announcement
reach the next action, which §A forbids.

### 1.2 Every requirement in §A, and where it is held

| Requirement | How |
|---|---|
| Display only when a legitimate reaction occurs | `act_react_src` is written only on the reaction arm, which is reached only after the type match and the different-creator test |
| Both player- and enemy-triggered | `cb_outcome_msg` is side-agnostic; the enemy side is covered by `measure_resonance.py` checks E and F |
| Preserve damage, healing and status feedback | `put_number` follows the label exactly as it does for `HIT` and `CRITICAL`, so the figure is kept rather than replaced. `test_a_reaction_announces_itself_on_the_message_line` asserts the figure is present |
| Preserve attack-before-damage sequencing | untouched. `EmulatedActionSequencing`'s six oracles are unchanged and re-run; the announcement is published by the reading hold, after playback |
| No additional combat mutations or RNG draws | one already-allocated byte is written; no draw. `test_a_reaction_consumes_no_rng_draw` compares the draw count of a reacting and a non-reacting cast of the SAME ability |
| No stale messages in subsequent actions | `test_no_stale_announcement_survives_into_the_next_action` drives an ordinary action afterwards and requires the line never to say `RESONANCE` |
| Qualify actual rendered output | every announcement oracle decodes the **nametable**, not the state |

### 1.3 It cost nothing net, and four duplicate bit-walks paid for it

Bank 5 was at its ratified ceiling with two bytes spare. The announcement needs
about 25. The bytes came from removing a second copy rather than from a new
request:

| Recovery | Bytes |
|---|---:|
| `reso_bit` deleted; `reso_claim` indexes the generated `bt_bit` table with the slot | −11 |
| `hp_path`'s own `1 << n` walk → the same table | −5 |
| `reso_pack`'s three shifts → the generated `bt_round_bits` table | −5 |
| `reso_evaluate`'s second `jsr abil_current`, needed only because the old `reso_claim` clobbered Y | −3 |
| `bt_enemy_bit`'s walk → the same table (**bank 4**) | −5 |

**`1 << n` was computed by a `dex`/`asl`/`bne` loop in four places across two
banks that have no spare bytes** — `reso_bit`, `hp_path`, `bt_enemy_bit` and
`reso_claim`'s own. It is the second-copy shape in the one form where every
copy was correct, and collapsing it is what funded Work Package A.

The message text lives in **bank 6** as `bt_msg_reso`, not as a `.byte` beside
`s_hit` and `s_crit`: `put_label` reads through `ptr` and window B is mapped for
the whole battle, so a pointer into `$A000` is an ordinary read. Ten more bytes
of bank 5 saved for nothing but moving a literal.

### 1.4 The control that justifies the trigger

`break_reso_announce_per_entry.py` restores the obvious `AF_REACTION` trigger.
It **passes the single-entry oracle and fails the multi-entry one** — which is
the whole claim, and a control whose must-pass half was empty could not have
made it.

---

## 2. Work Package B — the accessible Executive encounter

**FOUR HARES is retained unchanged** as the ordinary low-level encounter it was.

`release-celestina-026f/README.md` now **opens** with a START HERE section that
sends the Executive to THE WARDEN before anything else, with the two-step
walkthrough, and explains in §1 why FOUR HARES cannot demonstrate Resonance
rather than leaving it to be discovered.

**The gesture in the instructions was wrong and was corrected before shipping.**
The first draft said `B` held + `A`, which is the *exploration* map selector;
the in-battle formation selector is **`B` held + `SELECT`**, with `SELECT`
alone cycling the environment and `SELECT` during targeting being the
single/all-target toggle. All three are now stated, because the delegation's
own requirement is that the Executive not have to discover things by trial and
error — and a wrong gesture is the worst case of that.

---

## 3. Work Package C — architecture confirmation

`docs/milestones/M2F6R1_ARCHITECTURE_CONFIRMATION.md`, with all five
confirmations and the test that fails if each stops being true. In summary:

* **C.1** — three verdicts at three scopes: `act_res_done` (per action, a
  bitmask), bit 7 of `cb_mark_meta` (per entry), `act_react_src` (per action).
  Each lifetime is bounded by a clear at a named point.
* **C.2** — the transient bit shares a byte with the creator and the round, and
  is raised with `ora` and consumed with `and`, neither touching bits 0-4. The
  case that matters is a FAILED application, and
  `test_a_failed_application_preserves_the_existing_marks_metadata` plants a
  mark of an element the cast is not applying so success and failure differ in
  the stored type rather than by inference.
* **C.3** — there is **no elemental affinity at all** (`damage`'s step 9 is
  absent), and `bt_abil_react` is authored independently of `bt_abil_elem`:
  LUNGE's element is `none` and it reacts to fire. Both halves asserted.
* **C.4** — measured from the built CHR image: the battle sprite reservation is
  **CHR units 16–19**, 4,096 bytes, 237 non-empty tiles, highest index 244,
  **11 tile indices and 176 bytes remaining**. The three sigils carry 16, 14
  and 14 non-zero bytes, so none is a blank allocation. **No new CHR.**
* **C.5** — compile-time proof (peak **5** on scanline 53, FOUR GRUBS) and the
  independent runtime confirmation (**32 sprites, peak 5**), both complete, with
  `break_reso_invisible_mark.py` discriminating.

---

## 4. Work Package D — focused requalification

Only what this revision affects. §D's instruction not to repeat unaffected
experiments is followed: the 109,000-frame engine stress run, the M1-era world
items and the host tiers unrelated to battle were not re-measured, and the
026-F figures for them stand.

Results are in §6 with the run's own figures.

---

## 5. A FINDING THE CORRECTIVE WORK SURFACED, REPORTED RATHER THAN FIXED

**`HostPythonDriverControlAnchors` had a hard-coded driver list, and
`run_resonance_controls.py` was not in it.** That is the exact defect the class
was written to fix — "a control that no driver lists was outside every check" —
reproduced one level up, and it cost this revision two stale controls:
`break_reso_reaction_draws.py` and `break_reso_replace_after_consume.py` both
anchored on a `jsr abil_current` that §1.3's recovery removed, and **a passing
757-test host tier said nothing**. They were found by applying the patches by
hand.

The list is now checked against the directory —
`test_every_control_driver_in_the_tree_is_in_this_class_s_list` — and that
immediately found **three more drivers that had never been anchor-checked**:

| Driver | Disposition |
|---|---|
| `run_nc_controls.py` | **EXEMPT.** Patches a 022-E.1 prototype tree this repository no longer contains and carries no `CONTROLS` dict. Its evidence is the 022-E.1 record |
| `run_scheduler_controls.py` | **EXEMPT.** Its `break_sched_*` controls patch `evidence/m2f2-feasibility/scheduler_e1g.s` — the preserved M2-F.2 scheduler prototype, not production source. The class copies production files, so a patch aimed outside that set reads as a stale anchor, which is the false alarm it must not raise |
| `run_reconciliation_controls.py` | **EXEMPT, WITH A FINDING AGAINST IT.** Adding it to `DRIVERS` was tried and it reports, measured: `break_prod_ready_displacement.py` is **STALE** — "the composition anchor matched 0 times, expected 1" — and the parser reads **zero** test keys out of it, so its key shape is a third spelling neither this class nor the sweep understands |

**The third is a pre-existing defect in 022-E.3-R's controls and it is NOT
fixed here.** Repairing it means re-anchoring a control against two years of
intervening change and teaching the parser a third key shape, which is outside
a corrective delegation that asked for a reaction message and an encounter.
**It is reported for Headquarters to direct.** A qualification that cites
022-E.3-R's reconciliation controls must cite this finding with them.

`test_the_exempt_table_is_reported_in_the_record` asserts every exemption is
named in this document, so the reason cannot live only in a source comment.

---

## 6. Requalification results

### 6.1 The artifacts

| Artifact | 026-F | **026-F-R1** |
|---|---|---|
| **Celestina game ROM** | `e9ec3411c…` (preserved) | **`f10c1786e198e8e7358e2789e87142a5801b96deea670d193e81a970b11710b2`** |
| Engine demonstration ROM | `f2b870f78…` (preserved) | **`9db2709a2f9f71c308078fa057e5818efabe665961afaa42d310fad96522d9e3`** |
| Package | `release-celestina-026f/` | **`release-celestina-026fr1/`** |

**The 026-F package was RESTORED after this revision edited its README.** Work
Package B's rewrite was applied to `release-celestina-026f/README.md` before the
new candidate existed, which would have left that package describing a message
its ROM does not contain. It is restored verbatim from `447ae97` and its
checksums regenerated; the corrected instructions ship in the new package.

### 6.2 §D's nine items

| # | Item | Evidence | Result |
|---|---|---|---|
| 1 | Successful player Resonance | `measure_resonance.py` B; `EmulatedResonanceRules.test_a_mark_from_another_combatant_does_react` | **PASS** |
| 2 | Successful enemy Resonance | `measure_resonance.py` E (4 enemy-created marks over 13 rounds, authentic) and F | **PASS** |
| 3 | Group-target reactions | `test_a_multi_entry_reaction_still_announces`, driving the three-hit reactor | **PASS** |
| 4 | Correct reaction announcement | the three nametable oracles; `break_reso_announce_per_entry` discriminating | **PASS** |
| 5 | Attack and damage presentation timing | `EmulatedActionSequencing`'s six oracles, unchanged and re-run inside the battle suite | **PASS** |
| 6 | Absence of stale feedback | `test_no_stale_announcement_survives_into_the_next_action` | **PASS** |
| 7 | Resource and frame-budget compliance | §6.3 | **PASS** |
| 8 | Preservation of approved artwork | game regression 81/81, including the EN001-B Thorn Hare isolation tests and the CHR byte-identity check | **PASS** |
| 9 | Reproducible Celestina production ROM | `build-game.sh qualify` reports **IDENTICAL** across a complete second build | **PASS** |

### 6.3 The runs

| Run | Result |
|---|---|
| **Engine gate** | **1,602 tests, 0 failed, 0 skipped**, inventory reconciled, 2,573.8 s at efficiency 0.89, ROM `9db2709a…` unchanged across the run |
| **Game regression** | **81 of 81** |
| **Game emulator qualification** | **25 items, 2,484 checks, 0 failed** |
| **Engine emulator qualification** | **54 items, 3,658 checks, 0 failed**, `world-combat` attributed to `rom_sha256 = 9db2709a2f9f71c308078fa0…` |
| **Water-animation vblank margin** | **1,308 rendering-enabled writes, 0 outside vblank, minimum 109** (per workload 113 / 113 / 115 / 109). Banks 62 and 63 are byte-identical to 026-F's, so nothing that decides the figure moved — measured rather than inferred |
| **Determinism** | engine `9db2709a…` and game `f10c1786…` both byte-identical across a complete second build |
| **Missed deadlines** | 0 |

### 6.4 Resources

| Bank | 026-F | **026-F-R1** | Ratified ceiling |
|---|---:|---:|---:|
| 4 — presentation | 3,975 | **3,970** | 3,975 |
| 5 — combat execution | 5,363 | **5,363** | 5,363 |
| 6 — battle resources | 3,859 | **3,881** | 4,100 |
| 62 — fixed | 6,879 | **6,879** | — |
| 63 — fixed | 4,269 | **4,269** | 4,269 |

**Inside every ceiling. Bank 4 went DOWN by five**, bank 5 is unchanged at its
ceiling, and bank 6 took 22 — every one of which bought bank 4 or bank 5 bytes
back.

**RAM: still zero new.** `git diff f054d78..HEAD -- src/world/ram_world.s` is
**two inserted comment lines and one deleted one, and nothing else** — the
correction of `act_res_done`'s stale description. No `.res`, no new alias, no
new zero-page byte across the whole of 026.

**CHR: still no new allocation** — §C.4's measurement, 11 tile indices and 176
bytes remaining in a reservation that already existed.

### 6.5 The control sweep, re-run for what changed

§D forbids repeating unaffected experiments, so `randomside` and `statusslot`
were not re-swept: their patch target `combat_abil.s` is untouched by this
revision and their oracles passed in the enemy-AI suite (37 of 37). The other
nine were re-swept because their patched code or their oracle changed.

**Eleven patches on disk: eight discriminating, three unreachable with a
measured reason.** Two further objectives are retired with a reason and have no
patch of their own.

| Control | Result |
|---|---|
| `announceperentry` | **DISCRIMINATING** — the multi-entry oracle fails 1 of 1 while BOTH single-entry oracles pass, which is precisely the claim |
| `selftrigger`, `expirywrap`, `reactiondraws`, `markonmiss`, `invisiblemark` | **DISCRIMINATING**, unchanged from 026-F |
| `randomside`, `statusslot` | **DISCRIMINATING** at 026-F; not re-swept, unaffected |
| `markonnegated`, `remarkafter`, `repeateval` | **unreachable**, with the same measured reasons §10.2 of `M2F6_QUALIFICATION.md` records, re-confirmed |

**`M2F6_QUALIFICATION.md` §10 says "twelve patches" and the correct figure is
eleven.** The two retired objectives have no patch of their own — one has no
producer to break and one is covered by 025-F-R2's existing control — so
counting them as patches overstated the inventory by two. Corrected here rather
than left to be quoted.

---

## 7. Limitations, revised

`M2F6_QUALIFICATION.md` §9 stands except for its first entry, which this
revision closes:

* ~~**No textual reaction feedback.**~~ **Closed.** The message line announces
  `RESONANCE` with the damage figure.
* The sigil artwork is still placeholder and artistic approval has not been
  sought.
* `bt_mark` is still superseded and present, for the reason §9.3 records.
* Cross-side reactions are still structurally unreachable.
* The ice mark's reactor is still on no Celestina character's list.
* Victory and defeat are still not processed.
* Enemy-side **reaction** is still demonstrated by injection; enemy-side
  **application** is authentic.
* The eight-mark occupancy figure is still a forced state.
* **New:** `run_reconciliation_controls.py` carries one stale control and an
  unparseable key shape, both pre-existing — §5.

---

## 8. 026-F-R2 — the approved WREN substitution

Headquarters approved **Option 1**: make the ice combination accessible rather
than remove it. **WREN's BLAZE becomes FLURRY, in the Celestina game tree
only.**

| Artifact | |
|---|---|
| **Celestina game ROM** | **`408adf25a1ee953ac223a63630856ec29e1c597a0c8ba6002bf053341707c5de`** |
| Engine demonstration ROM | `9db2709a2f9f71c308078fa057e5818efabe665961afaa42d310fad96522d9e3` — **byte-identical**, verified |
| Package | `release-celestina-026fr1/`, refreshed |

**Preserved:** `e9ec3411c…` (026-F), `f10c1786e…` (026-F-R1 before the
substitution) and all historical evidence.

### 8.1 The three combinations, as shipped

| Mark | Applied by | Consumed by |
|---|---|---|
| fire | FLAME — SABLE, WREN, CELESTINA · BLAZE — SABLE, BRIAR | **LUNGE** — CELESTINA, BRIAR |
| ice | FROST — SABLE | **FLURRY** — WREN |
| dark | DRAIN — a thorn hare | **SPORE** — a different thorn hare |

Fire access and group magic are preserved: WREN keeps FLAME, and SABLE and
BRIAR keep BLAZE. **No resource allocation**: the party lists are fixed-width,
so bank 6 is unchanged at 3,881 and banks 4, 5, 62 and 63 are untouched.

### 8.2 Authentic verification — the engineering requirement

`GameEmulatedResonanceCombinations` drives both combinations **entirely through
the controller**: the formation is reached with the real `B` held + `SELECT`
gesture, the application is rolled by the engine at its authored probability,
and the follow-up is cast by a different character on a later turn because that
is how the scheduler orders them. Nothing is injected.

Both **PASS**. The ice run's evidence, verbatim from the oracle:

```
messages ['', 'RESONANCE   14']   mark_after 255   meta_after 0
hp_fell 47   breaker_slot 3 (WREN)   creator 1 (SABLE)
applier_casts 11   reentries 1   break_attempts 1
```

— the mark and its creator metadata consumed, damage dealt, and the
announcement rendered.

### 8.3 Four harness defects the authentic drive exposed, every one mine

The engine was right in all four cases, and each read as a broken reaction:

1. **A missed follow-up is not a failed reaction.** R07 makes a miss unable to
   reach the evaluation, so the mark is still standing and a later turn can try
   again — measured: `act_flags` 129, message `MISS`, HP unmoved, `cb_mark`
   still 1. The first draft returned there.
2. **`battle_cast_row` assumed the command cursor started at ATTACK.**
   `bt_cmd` is not reset between actors, so a second cast navigated the command
   column and resolved as **DEFEND** — `act_flags` 128, message `DEFENDING`,
   mark untouched. The helper walks the cursor home itself now, in `support`,
   so both suites get the fix.
3. **A refused cast consumes no turn.** `abil_affordable` refuses pre-commit,
   so once SABLE's 30 MP is spent the same actor owns the turn for ever —
   measured: **7 FROST casts then 91 consecutive refusals**, the whole budget
   drained with no mark. Leaving and re-entering refreshes MP, which is the
   authentic remedy, and the re-entry count is reported.
4. **`AF_REACTION` is not the signal for a multi-entry follow-up.** FLURRY is
   three hits, so entries 2 and 3 clear the flag entry 1 raised: `act_flags`
   read 144 at playback while the line said `RESONANCE   14` and the mark was
   gone. **This is the same phenomenon that made `act_react_src` the
   announcement's trigger**, arriving from the other direction — the oracle now
   reads the action-scoped record and checks it names the applier's slot.

### 8.4 The standing content requirement, as a test

`GameHostResonanceAccessibility.test_every_party_mark_has_an_accessible_party_follow_up`
asserts that every mark-bearing ability in the game has a follow-up carried by
a **different** character and **affordable** by them — listed is not reachable,
which is why BRIAR's unaffordable BLAZE does not count as access. It fails on
the pre-substitution content and passes now.

Two companions pin the rest: the substitution itself (WREN has FLURRY, not
BLAZE, and keeps FLAME; SABLE and BRIAR keep BLAZE) and
`test_the_engine_demonstration_roster_is_untouched`, because the fixture trees
symlink the engine's battle set and a change there would have reached all six.

### 8.5 Targeted requalification

| Run | Result |
|---|---|
| **Game regression** | **86 of 86** (81 + 5 new) |
| **Game emulator qualification** | **25 items, 2,484 checks, 0 failed** |
| **Game determinism** | **IDENTICAL** across a complete second build |
| **Engine battle suite** | **110 of 110** — the shared `support` helpers changed, so the suite that uses them was re-run in full |
| **Engine host / tool tiers** | **759 of 759** and **64 of 64** |
| **Engine ROM** | **byte-identical** to 026-F-R1's, so the engine gate, its Mesen qualification and the water margin are unaffected and were not re-run — §D's instruction not to repeat unaffected experiments |

### 8.6 One content figure worth knowing

**The ice line is rate-limited.** SABLE is the only FROST carrier and 30 MP
buys about seven attempts per battle at roughly even odds, so an unlucky fight
can show none — the oracle needed one battle re-entry to land it. This is
recorded in the playtest instructions rather than tuned, because balance is not
approved here.
---

## 9. 026-F-R2 — defect F6-UI-001, MAGIC and SKILL separated

The Executive reported that both commands displayed the same abilities. They
did, and the cause was architectural rather than presentational.

### 9.1 The defect

`bt_sub_ability` resolved a submenu row as `bt_char_abil[character * 4 + row]`
**with no reference to `bt_cmd` at all**. Every character's whole authored list
appeared under both commands, so a player pressing SKILL was offered spells and
a player pressing MAGIC was offered weapon skills. Nothing was wrong with the
costs, the affordability checks, the commitment or the resolution: the row
resolved to a real ability and the action executed correctly. What was missing
was any notion of category anywhere in the engine or the resources.

### 9.2 The correction, and why it is in the asset compiler

**The classification is the RESOURCE's.** An ability's category is DERIVED from
its authored `kind` — `physical` is a **SKILL**, everything else is **MAGIC** —
so no ability record needed editing and no provisional assignment or balance
parameter moved, which §2 of the delegation forbids doing merely to achieve
menu separation. An explicit `category` key overrides the derivation, so future
content can classify freely without the engine learning a second rule;
`validate_battle` refuses a value that is not one of the two and names the
offending ability.

| Command | abilities | authored `kind` |
|---|---|---|
| **MAGIC** | FLAME, BLAZE, FROST, MEND, RALLY, WAKEN, PURGE, SOOTHE, DAZE, DRAIN, SPORE | `magical`, `heal`, `revive`, `cleanse`, `status` |
| **SKILL** | LUNGE, FLURRY, GUARD | `physical` |

The compiler emits two new tables into bank 6 — `bt_char_abil_cat` (32 B, the
lists split by command and compacted, `AB_EMPTY` padded) and
`bt_char_cat_count` (8 B, how many rows each pair has) — and `bt_sub_ability`
is an **index** again rather than a walk.

**A FILTERED WALK WAS WRITTEN FIRST AND MEASURED 68 BYTES AGAINST THE 25 THE
DIRECT INDEX COSTS**, in a bank already at its ratified ceiling. Three rounds
of tightening left it 26 over. Moving the split into the compiler is what made
the correction fit without an allocation request — and it removes the
possibility of the classifying rule living in two places.

### 9.3 Two defects the implementation produced, both found by rendering

* **The count sentinel collided with a real row.** The cursor asks
  `bt_sub_ability` how many rows exist; `BT_SUB_COUNT` was the sentinel first,
  and `bt_menu_draw` iterates **six** rows — so row 4 asked for the count and
  got it back as an ability id. Rendered as MAGIC's fifth and sixth rows
  reading `RALLY 8MP` and `MEND  3MP`. The sentinel is `AB_EMPTY`, which cannot
  be a row because a row indexes four slots.
* **Removing the row bound let rows 4 and 5 read the next block.** A character
  with no skills rendered a SKILL list of `BLAZE 9MP` and `MEND  3MP`. The
  bound lives inside `bt_sub_ability`, after the sentinel test and nowhere
  else.

Neither was visible in state: `bt_sub` was a correct row number throughout.

### 9.4 A REAL PRE-EXISTING ENGINE DEFECT, FOUND BY UI06

**`status_apply` returned with X destroyed on the two post-roll refusal exits,
and `do_apply` called `reso_mark` with it.**

026-D documented that `range_reject` leaves X at zero and stashed the target
across the draw — but reloaded it at `have_dur`, where the status is
**written**. That protects every `sta cb_st_*, x` in the routine and leaves the
spent-retry-budget and roll-missed exits returning `X = 0` to the caller.
`do_apply`'s next line is `jsr reso_mark`, on the strength of a comment saying
nothing between the two touches X.

So **a probabilistic status that MISSED sent the mark application to combatant
0**: it read a party member's `cb_mark_meta`, found no pending bit, and
returned — leaving the real target's bit raised and no mark rolled for at all.
Had combatant 0's pending bit been raised, it would have MARKED a party member.

| | |
|---|---|
| Measured | FROST's slow is 40%, so **9 of 13 landed hits never reached the mark roll**; one application in thirteen, where ~7 is expected |
| Presented as | a broken application path — 120 turns, 13 casts, one mark, one break attempt |
| Invisible to | every status oracle (the status lands correctly whenever it lands, and a failed roll is meant to do nothing) and every damage, message and retirement oracle |
| Why fire worked | FLAME carries no status, so `status_apply` returns at its FIRST exit with X intact. **FROST is the only mark-applier with a probabilistic status**, which is why the ice walkthrough is what found it |
| Fix | the reload moves to immediately after `jsr range_reject`. `ldx` leaves C and A alone, so neither refusal test moves, and `certain:` reaches `have_dur` with X already valid — **size-neutral, bank 5 unchanged at 5,363** |
| Effect | the ice oracle went from **356 seconds and a failure** to **28 seconds and a pass** |

`EmulatedResonanceRules.test_the_application_pending_bit_never_survives_an_applying_action`
is the oracle: the pending bit raised by `reso_evaluate` must be consumed by
`reso_mark` in the same entry, and no party slot may acquire one. It derives
the ability from the authored tables and fails saying so if the content stops
carrying a mark-applier with a probabilistic status.
`break_status_x_restore_site.py` is the control, and
`break_status_target_slot.py` — 026-D's — was **repointed in the same change**,
because moving the reload made its anchor stale.
`HostPythonDriverControlAnchors` caught that within three seconds of the move.

### 9.5 Three expired premises, none a defect

Each failed looking like something it was not.

1. **`world-battle`'s interface walk dispatched "row 0".** MAGIC row 0 is now
   the character's first SPELL, and for BRIAR that is **BLAZE at 9 MP, which
   BRIAR cannot afford**. `abil_affordable` refuses pre-commit and consumes no
   turn — correct behaviour — so `bt_phase` stayed at TARGET with
   `act_stage` 0 and seven checks failed on a working build. Measured: actor 2,
   cmd 1, sub 0, ability 1, stage 0. The harness now **discovers** an
   affordable row and says plainly when the acting character can afford none,
   which is a statement about content.
2. **`test_the_ability_cost_display_is_unaffected`** compared MAGIC's rendered
   rows against the first four of the UNSPLIT list — a correct menu against the
   wrong expectation.
3. **`test_only_slot_zero_battle_chr_and_palette_differ_from_ch001d`** did not
   allow the two new split tables, which differ between the trees for exactly
   the reason `bt_char_abil` does: WREN's FLURRY-for-BLAZE substitution.

And one host premise was **half discharged**: `bt_mark`'s only reader,
`bt_mark_pos`, was six of the thirty-nine dead bytes this work recovered, so
`test_the_superseded_single_enemy_mark_state_is_recorded_as_such` now requires
**zero** readers — stricter than the one it required before.

### 9.6 Resources — no allocation, and bank 4 got smaller

| Bank | Before | After | Ceiling |
|---|---|---|---|
| 4 (BANK04) | 3,970 | **3,968** | 3,975 ratified — **7 spare** |
| 5 (BANK05) | 5,363 | **5,363** | 5,363 ratified — unchanged, the X fix is size-neutral |
| 6 (BTRES) | 3,881 | **3,921** | 4,100 ratified |
| 62 + 63 | unchanged | unchanged | — |

**39 bytes were recovered before a byte was spent**: the dead `bt_cursor_pos`
(33 B, no caller since 020-E) and `bt_mark_pos` (6 B, no caller since 026-C).
**Zero new RAM, zero-page, overlay, CHR or palette.**

### 9.7 Qualification

Keyed to the delegation's criteria.

| | Criterion | Evidence |
|---|---|---|
| UI01 | MAGIC shows only magic | `EmulatedMenuCategories.test_each_command_displays_only_its_own_category`, over two distinct characters, read from the RENDERED nametable |
| UI02 | SKILL likewise | the same test, both categories per character |
| UI03 | every displayed ability executes the correct action | `test_a_displayed_row_commits_the_ability_it_shows`; `HostAbilityCategories.test_no_ability_is_lost_or_duplicated_by_the_split` is its build-time half |
| UI04 | empty categories behave understandably | `test_an_empty_category_offers_nothing_and_cancels` — one cursor row, five blanks, A refused, B returns |
| UI05 | costs remain accurate | `test_the_ability_cost_display_is_unaffected` against the game's own generated tables |
| UI06 | fire and ice combinations remain accessible | `GameEmulatedResonanceCombinations`, both through AUTHENTIC controller input — **and this is what found §9.4** |
| UI07 | navigation and cancellation correct | `test_the_cursor_wraps_within_the_filtered_list`; `EmulatedBattleTargetMode` re-derives its rows |
| UI08 | rendered menus match authored categories | every assertion in `EmulatedMenuCategories` reads the nametable, which is also why the negative control is discriminating |
| UI09 | resource and timing ceilings compliant | §9.6; water margin re-measured |
| UI10 | the game ROM reproduces byte-identically | `build-game.sh qualify`'s complete second build |


---

## 10. 026-G-R1 — context-sensitive command visibility

The Executive reported that a character is offered commands it cannot use.
MAGIC is now omitted when the acting character knows no magic and SKILL when it
has no weapon skills, and the column is **compacted**.

### 10.1 The architecture, as ratified

**`bt_cmd` REMAINS THE COMMAND IDENTITY AND IS NEVER A FILTERED ROW.**
Headquarters ratified that choice explicitly, and it is what keeps the nine
routines that compare `bt_cmd` against `BT_CMD_*` correct without touching one
of them — `bt_command_chosen`, `bt_group_ok`, `bt_sub_ability`'s category term,
the request publication and the pose sequencer among them. The row is derived
from the identity in two accessors and nowhere else, which
`HostCommandVisibility.test_the_runtime_never_treats_bt_cmd_as_a_row` pins.

The alternative — making `bt_cmd` a row index — would have been byte-neutral at
the call sites, because `lda abs` and `jsr abs` are both three bytes. It was
rejected: nine fragile swaps, each having to tolerate the accessor's register
clobber, for a cosmetic feature.

| | |
|---|---|
| `bt_cmd_block` | → `Y` = the character's eight-byte block, resolved through `pty_id` |
| `bt_cmd_index` | → `Y` = that block plus `bt_cmd` |
| `bt_row_cmd` | a MENU row → the command it shows, `BT_CMD_NONE` past the end |

### 10.2 The visibility is the resource's

Four eight-byte blocks per character in bank 6 — row→command (with the row
count in the padding the stride already pays for), command→row,
and the selectable command below and above each one — all **derived from
`bt_char_cat_count`**, nothing newly authored. The stride is eight so the
runtime's index is three shifts and no multiply.

**THE NEIGHBOUR TABLES ARE WHAT MADE THE CURSOR AFFORDABLE.** The obvious
shape — step the id, ask whether it is selectable, repeat — measured **nine
bytes of bank 4 per arm plus a twenty-byte predicate**, in a bank that had
seven. Four bytes of bank 6 per character replace all of it with one indexed
read.

**A hidden command still has neighbour entries**, because the cursor can be
standing on one when the actor changes and a key pressed before the clamp is
seen. The answer is the nearest selectable command in that direction, which is
not the same as stepping from where the hidden command would have sat — a first
draft did that and **DOWN from a hidden SKILL skipped DEFEND entirely**.

### 10.3 The resource request, and why it was made on a measurement

The work could not be built inside the 7 bytes F6-UI-001 left. The request was
submitted with the **measured** figure rather than an estimate — the
implementation was completed and demonstrated working first — and Headquarters
raised the ceiling to exactly that figure.

| Bank | Before | After | Ceiling |
|---|---|---|---|
| **4** (presentation) | 3,968 | **4,056** | **4,056**, raised for this work |
| 5 (combat execution) | 5,363 | **5,363** | 5,363 — unchanged |
| 6 (battle resources) | 3,921 | **4,049** | 4,100 — inside, no request |
| 62 + 63 (fixed) | unchanged | unchanged | — |

**Zero new RAM, zero-page, overlay, CHR or palette.** There was no dead code to
fund it: the only unreferenced routine is `bt_next_actor` (39 bytes), whose
retention Headquarters confirmed is not being reversed.

### 10.4 A stale character index, found and corrected

Both of `bt_cmd_block`'s guards reach the exit through a `bcs`, which is **taken
with the carry set** — so a shared `sec` / `rts` returned "valid" for exactly
the cases it was written to reject, with `Y` holding whatever the caller left
there.

The consequence is not theoretical. The command column is redrawn from the
**dirty chain**, a frame or more after `cb_sync_actor` asks for it, so
`act_actor` really is `CB_EMPTY` at the draw. Measured: character 1's menu
rendered `ATTACK, ITEM, FLEE, blank, FLEE, ATTACK` **with the cursor on two
rows at once**.

### 10.5 Qualification — CV01 to CV08

| | Criterion | Evidence |
|---|---|---|
| CV01 | both categories → both commands | `HostCommandVisibility` at the compiler; `EmulatedCommandVisibility.test_each_character_is_offered_only_the_commands_it_has` from the rendered nametable |
| CV02 | no magic → no MAGIC | the same pair, and the emulated one **asserts an omission was actually exercised** rather than passing on a roster that has none |
| CV03 | no skills → no SKILL | the same pair; this is the shipped case — SABLE in the game, two of four in the engine demonstration |
| CV04 | neither → neither | **`HostCommandVisibility.test_a_character_with_neither_category_is_offered_neither`** — unreachable in content, so `command_blocks` is callable and is driven with counts nothing authors |
| CV05 | compacted rows execute the correct commands | `test_every_displayed_row_executes_the_command_it_shows` — each row reached, the **rendered** cursor confirmed on it and nowhere else, then pressed and classified; plus the build-time inverse check |
| CV06 | transitions and cancellation | `test_the_cursor_skips_an_omitted_command_in_both_directions`, `test_the_cursor_is_clamped_when_the_new_character_lacks_its_command`, and the cancellation assertion inside CV05's walk |
| CV07 | unaffordability does not remove a category | `test_an_unaffordable_ability_does_not_remove_its_category` — the pool is drained to zero and the column must not change |
| CV08 | Resonance unchanged | `EmulatedResonanceRules` 12/12, `GameEmulatedResonanceCombinations` both combinations through authentic input, game Mesen 25 items unchanged |

### 10.6 Results

| Run | Result |
|---|---|
| Engine host tier | **777 of 777** |
| Engine tool tier | **64 of 64** |
| Engine battle suite | **120 of 120** |
| Engine Mesen | **54 items, 3,665 checks, 0 failed** — attribution verified against ROM `3177e65c…`, not assumed |
| Game regression | **88 of 88** |
| Game Mesen | **25 items, 2,491 checks, 0 failed** |
| Water vblank margin | **109**, 1,308 writes, **0 outside vblank** — unchanged |
| Determinism | engine `3177e65c…` and game `c87289d8…`, both byte-identical on a complete second build |
| Negative control | `cmdcursorrow` **DISCRIMINATING**, both halves |

### 10.7 The control, and the misclassification it exposed

`break_cmd_cursor_row.py` marks the cursor on row `bt_cmd` — the pre-026-G
comparison, correct only while row and command were the same number. **Every
state value stays perfect**: `bt_cmd` is right, the arms still skip, the clamp
still works, the labels are right, and A still executes the command `bt_cmd`
names. What moves is the glyph: for a character missing a category, every
command below the omission is marked one row too far down.

The first sweep reported **NOT PROVEN**, and the reason is worth recording.
`HostCommandVisibility` was listed as must-PASS, and the patch removes the very
`cmp bt_cmd` that class pins — so a key the defect *legitimately* breaks sat in
the wrong half. That is a misclassification, not a weak oracle, and the fix was
to name the two detectors as must-fail and the compiler-side tests individually
as must-pass.

### 10.8 Harnesses reconciled

Counting DOWN presses to reach a command stopped working, which is the
delegation's item 3 and cost ten oracle failures before it was done.

* **`support.battle_move_to_command`** walks by identity, and
  `battle_open_category` **reports** a category the character does not have
  rather than walking somewhere else and opening it.
* **The Lua harness resolves the cursor's row from the RENDERED LABELS**, which
  needs no new symbol and makes the claim a rendered one: the cursor marks the
  row whose label is the selected command. Its "row 2 reads SKILL" check became
  "every row reads a recognised label in ascending command order, the rows below
  the last are blank, and ATTACK is first" — stronger, and true of any roster.
  `world-battle` went from 183 checks to **190**.
* **The upward wrap lands on `nShown - 1`, not `CMD_COUNT - 1`.** A character
  with five rows wrapping upward lands on row 4, and the literal would have
  looked for the cursor on a blank row.
* **F6-UI-001's UI04 is SUPERSEDED, not deleted.** It asserted the command
  present with an empty list; the Executive judged that wrong, so the oracle now
  asserts the stricter replacement — the command is absent, the cursor cannot
  reach it, and a build that went back to the empty list fails there. The
  renamed key moved into `menucategory`'s must-pass half, and **not because it
  went stale**: the absence is decided by the asset compiler, which that control
  does not touch, so it passes under that defect.
* The capture slugs in `qualify_world_battle.lua` are the ENGINE roster's names,
  hard-coded, so a Celestina run writes `iface-command-rowan.png` for
  CELESTINA. The harness is **left alone** — an accepted qualification record
  cites those CRCs by name — and the playtest package renames them by party slot
  instead.
