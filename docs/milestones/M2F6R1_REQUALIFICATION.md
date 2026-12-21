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