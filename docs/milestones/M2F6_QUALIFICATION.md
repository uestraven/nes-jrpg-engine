# M2-F.6 — Resonance: integrated qualification

**Assignment:** 026-C through 026-F, following Headquarters' acceptance of
026-B and the expansion of the bank 4 and bank 5 ceilings.
**Branch:** `m2f6-resonance`. **Status:** qualification complete; Executive
playtest (026-G) and administrative closure (026-H) remain LOCKED.

| Artifact | SHA-256 |
|---|---|
| **Celestina game ROM** (the playtest target) | `e9ec3411cf87eacc3521c96748b5bcc8b1ce103da6176b775ef34221840ec9ea` |
| Engine demonstration ROM (internal) | `f2b870f78e854d11a055378a73dd2887c986e9cca2db326bd19b3046f8ef490c` |

Reproducible build:

```
make world                                   # the engine demonstration
bash game/celestina-demo/build-game.sh       # the game, -> build/celestina-jrpg.nes
bash game/celestina-demo/build-game.sh qualify   # + regression, Mesen, determinism
```

The playtest package is `release-celestina-026f/`, with focused instructions
and the full checksum list.

---

## 1. What was built

| Package | Content |
|---|---|
| **026-C** | The mechanic adopted into production. `src/world/combat_reso.s` is in `WORLD_OWN`, every `.ifdef ::RESONANCE_FEASIBILITY` gate is gone, the generator emits unconditionally and `make resonance-feasibility` is RETIRED rather than deleted — it would now link the module twice. |
| **026-D** | The resources and the enemy side. Three ability tables and a per-element sigil table in bank 6; DRAIN and SPORE added to the `aggressive` behaviour list so an enemy-side event is reachable. **Three pre-existing defects found and fixed** — §4. |
| **026-E** | The presentation. `bt_draw_marks` walks all eight combatants, `bt_mark_pos_any` gives the party side the position `bt_mark_pos` never had, `mark_draw` gets its first reader, and the sigil placement is **proven at compile time** and confirmed at run time. |
| **026-F** | This qualification, the ten named controls, the game integration and the playtest package. |

The living description is `docs/architecture/RESONANCE.md`. 026-A's
reconciliation is `M2F6_RECONCILIATION.md` and 026-B's feasibility measurement
is `M2F6_FEASIBILITY.md`; **the latter's figures are FIXTURE figures and must
not be quoted as production ones.**

---

## 2. Resources

Every figure re-derived from `ld65`'s map, not estimated.

| Bank | Occupancy | Ratified ceiling | Spare |
|---|---:|---:|---:|
| 4 — battle presentation | **3,975** | 3,975 | **0** |
| 5 — combat execution | **5,361** | 5,363 | **2** |
| 6 — battle resources | **3,859** | 4,100 | 241 |
| 62 — fixed | **6,879** | — | unchanged |
| 63 — fixed | **4,269** | 4,269 | 0 |

**Inside every ceiling, and the bank 4 and bank 5 figures match 026-B's
measured request exactly** — +77 and +404 — with the three defect fixes of §4
absorbed by recovering bytes rather than by a second request.

**RAM: zero new, of any kind.** `git diff f054d78..HEAD -- src/world/ram_world.s`
contains no `.res` change and no new `=` alias. Committed RAM stays 1,628 of
2,048, the reservation draw stays 105 of 124 and the 13-byte surplus is intact.
Creator identity and the round of application are packed into the
already-reserved `cb_mark_meta`.

**CHR: no new allocation.** Three 8×8 sigils occupy 48 bytes inside the sprite
pattern table's existing four-unit reservation, at tile indices 242–244. The
CHR image is the same size and **11 tile indices and 176 bytes remain**.

---

## 3. Qualification results

| Category | Result |
|---|---|
| **Engine gate** | **1,591 tests, 0 failed, 0 skipped**, inventory reconciled as set algebra (0 missing, 0 duplicated, 0 unexpected), 2,410.9 s at efficiency 0.87, ROM unchanged across the run |
| **Game regression** | **81 of 81**, four modules |
| **Game emulator qualification** | **25 items, 2,484 checks, 0 failed** |
| **Engine emulator qualification** | §3a |
| **Negative controls** | §5 |
| **Water-animation vblank margin** | **1,308 rendering-enabled writes, 0 outside vblank, minimum 109 cycles** — unchanged, and inside the escalation threshold of 100 by nine. Banks 62 and 63 are byte-identical to the accepted build, so nothing that decides the figure moved; it was measured rather than inferred |
| **Determinism** | Engine `f2b870f7…` byte-identical across a complete second build; game IDENTICAL |
| **Missed deadlines** | 0 |
| **Queue refusals** | `wtext_refused` 0, `wtext_bad` 0 |

### 3a. The engine emulator qualification

**54 items, 3,658 checks, 0 items failed**, including the 109,000-frame stress
run. The figures equal M2-F.5's exactly -- and **that is why the attribution
was checked rather than assumed**: M2-F.5's closure found an engine Mesen
summary whose figures were identical to a current run's and which predated the
ROM, so only the timestamp and the hash distinguished a result from a plausible
one. Every world item in `evidence/m2f6-resonance/mesen/` records
`rom_sha256 = f2b870f78e854d11a055378a...`, which is this build.

---

## 4. THREE PRE-EXISTING DEFECTS, FOUND BY MEASURING THE ENEMY SIDE

**`range_reject` clobbers X, and nothing said so.** `xorshift32_c` ends with
`ldx #7` and a `dex`/`bne` loop, so it returns **X = 0**; `reduce` uses X as a
shift counter and leaves it at **$FF**. The three scratch bytes it destroys —
`cmb_a + 6`, `cmb_a + 7`, `cmb_prod + 2` — have been documented since the
`ai_choose` defect. The REGISTER clobber had not been, and three production
sites depended on X surviving it.

| # | Site | Consequence, measured |
|---|---|---|
| 1 | `tseq_build`'s `random` arm | `ai_nth_eligible`'s `tseq_side_base` read X = 0 as a PARTY actor, so the foe range came back as slots 4–7 and **an ENEMY's `random` ability struck another ENEMY**. `act_tseq` resolved to 4, 7, 6 and 4 over four DRAIN publications, with enemy HP falling 18 → 17, 18 → 17 and 18 → 7 and the party untouched. DRAIN is the only `random` ability in the authored set |
| 2 | `status_apply` | It stashed Y across the roll and not X, and every write at `have_dur` is `sta cb_st_*, x` — so **every PROBABILISTIC status landed on combatant 0**. Three of the four authored statuses are probabilistic (FROST's slow 40, SPORE's poison 60, DAZE's sleep 45), so an enemy's poison and sleep always afflicted party slot 0 and a party FROST slowed its own slot 0 rather than the enemy it struck |
| 3 | `ai_fallback` | Reached from `ai_choose`'s budget-exhaustion branch with X already zero, so on exactly that path an enemy's fallback ATTACK targeted another enemy |

**Every one was invisible to every state oracle, and that is the finding.** The
entries resolved, applied, retired and reported exactly as they should; what
was wrong was WHO they reached. `ai_choose` had already been corrected with an
`ldx act_actor` and `do_crit` is safe because `damage` reloads X itself — so
two of five call sites were right by accident rather than by contract.

The clobber is now documented in both routine headers. The fixes cost **nine
bytes, paid for by recovering nine from `combat_reso.s`**: `reso_claimed` and
`reso_claim` became one test-and-set, `reso_creator` was inlined at its single
reader, and `reso_mark`'s saturation guard went because the carry is
unreachable (an authored base is bounded at 85 and `floor(LCK / 2)` at 127, so
the sum is at most 212). **No additional resource request was needed.**

### 4a. And a fourth: `act_kind` was never a cleared latch

`world-combat` has required every per-action latch clear on a settled scene
since 023-D, and `act_kind` passed **because an ATTACK's kind IS zero** — the
only enemy commands were ATTACK and LUNGE. 026-D gave the aggressive list two
MAGIC abilities and the check failed at once, reading 1 on two settled scenes.

It is not cosmetic: `abil_current` tests the kind AND the ability index, and
`act_ability` is cleared to **zero**, which is in range — so a stale MAGIC
reports ability 0 as being in flight on a scene with no action. It joins the
cleared latches in `do_retire`, at three bytes, paid for by keeping
`reso_expire`'s swept round in Y instead of scratch.

---

## 5. The negative controls

`tools/run_resonance_controls.py`. Twelve patches, **ten of the delegation's
named objectives live and two retired with a recorded reason**. The driver
borrows `run_resolver_controls`' sweep loop rather than copying it — the loop
carries the disposable worktree, the named build, the `tool` dispatch and the
`SELECTED NO TESTS -- STALE KEY` guard, every line of which exists because a
sweep once reported something it had not measured.

Results in §11.

### 5a. The two retired, and why

| Objective | Disposition |
|---|---|
| **recursive secondary effects** | No patch. `act_sec_done` guards a secondary effect per recipient per entry and **nothing authors a secondary effect**, so there is no producer to make recurse. R15 is satisfied by an absent producer rather than by a guard that fires — the same disposition M2-F.2 recorded for its revived check |
| **premature reaction presentation** | Already covered by `break_seq_premature_reaction.py`, 025-F-R2's control, whose oracle `EmulatedActionSequencing` is in the gate. A second patch at the same site would be a second copy of one control |

### 5b. The sharpest of the ten

**`break_reso_invisible_mark`.** It withholds the sigil's `ms_draw_8x8` and
leaves `cb_mark`, `cb_mark_meta`, the expiry and every reaction exactly
correct — so every state oracle passes and only something that reads OAM sees
it. **That is the `BT_F_CURSOR` defect aimed at Resonance**: a flag that was
set and never read, which let the battle menu navigate correctly while drawing
no cursor at all for a whole milestone.

---

## 6. The presentation, and how it is qualified

### 6.1 A compile-time proof, not only a runtime observation

`_validate_mark_placement` derives the worst per-scanline sprite count over
**every formation with every combatant marked** — a state no authored content
reaches, which 026-B had to inject to observe at all. It refuses three things:
a sigil not wholly on screen, a sigil sharing an 8×8 box with its own
combatant's selection cursor, and a per-scanline count above the hardware's
eight.

**Proven peak: 5 sprites, on scanline 53, formation FOUR GRUBS.**

### 6.2 And the runtime confirms it independently

`EmulatedResonanceOccupancy` marks all eight combatants and rasterises the live
OAM: **32 sprites, peak 5 per scanline**, agreeing with the compiler exactly.
Two derivations of one number, obtained from different things.

`HostResonanceMarkPlacement` pins the figure rather than bounding it — `<= 8`
is satisfied by a layout that has crept to the hardware's exact limit — and
proves the validator can refuse, by collapsing the party's 28-pixel stagger
onto one y.

### 6.3 What the three events are, and which is weakest

| Event | What the player sees |
|---|---|
| **Application** | the element's sigil appears above the marked combatant, on the frame the mark lands |
| **Persistent indication** | it stays there across rounds, redrawn from `cb_mark` every frame, so a stale sigil is unrepresentable |
| **Reaction** | it vanishes on the consuming hit, and the damage figure is visibly larger |

**The reaction event is the weakest of the three and that is stated rather than
dressed up.** It is a disappearance plus a larger number, not an announcement.
A dedicated `RESONANCE` outcome message was priced — an `AF_REACTION` arm in
`cb_outcome_msg` beside the existing `AF_CRITICAL` one, about **25 bytes of
bank 5 including the string** — and **not taken**, because bank 5 has two bytes
spare against a ratified ceiling and 026 §6 forbids exceeding one. It is
offered as the first candidate should Headquarters authorise further bank 5
growth after the playtest.

### 6.4 The rejected indicator is not reintroduced

`ind_mark` — one generic orange sparkle — is no longer drawn by anything. The
production path selects a sigil per mark TYPE from `bt_mark_tile`, and
`HostBattleResonanceMark`'s preserved-capability test is **inverted** to
require the real path rather than the placeholder.

---

## 7. The content, and two findings about it

### 7.1 A mark is unreachable on the first formation

A hare has **18 HP** and FLAME does about **56**, so the enemy that would carry
the mark **dies to the applying hit** and R19's KO clear correctly removes it.
The first measurement reported zero applications over ten turns and read as a
broken application path.

A deliberate attempt therefore needs **MIXED** or **THE WARDEN**. This is
recorded in the playtest instructions as the first thing to do, because a
player who tries it on FOUR HARES will conclude the feature does not work.

### 7.2 The enemy reactor is SPORE, and measurement chose it

Enemy-side Resonance needs a formation with two members of a class that both
applies and reacts; only `caster` qualified and no formation fields two
casters. 026-D put a free applier and a free reactor in the `aggressive` list —
free because an enemy has no MP and `ai_rule_ok` calls `abil_affordable`.

**DAZE was the first choice and it inflicts SLEEP.** Measured: party slot 0
then failed to own a turn in 3,600 frames across 40 other turns, because an
incapacitated member cannot be scheduled. That is the mechanic working, and it
makes the demo's first encounter able to lock a character out. **SPORE reacts
to the same element and inflicts poison, which blocks no turn** — and poison's
per-round damage is itself new to the shipped game, which the playtest
instructions say.

---

## 8. Three inherited oracles whose premises expired

Each failed looking like an engine defect, and each is corrected to be stricter
rather than relaxed.

1. **`mark_draw == CB_NO_MARK`** — it NAMED the one enemy showing a mark, so
   zero meant enemy 0 and the sentinel was mandatory. R01 and R16 make a single
   name unable to express what is drawn, so it is a **bitmask** and its empty
   value is zero; `$FF` would now mean all eight combatants carry a sigil
   before a frame is drawn. The sentinel rule is about a byte that NAMES
   something.
2. **`party-preserved-cb_st_*` and `-cb_hp_*`** — a formation replacement
   crosses a round boundary, where `status_tick` decrements durations and
   `status_poison` damages. Measured: `cb_st_incap` 19 → 18 and HP
   47 → 43 → 39 → 35 → 31, four points each, which is `POISON_STEP` exactly.
   Both read equal until 026-D because the aggressive list carried no status
   ability, so **the comparison was vacuous**. The relaxation is
   **directional and conditional**: a duration may only fall, HP may only fall
   and only while the member is poisoned. A rise, or an unpoisoned member's HP
   moving, still fails.
3. **The enemy-action census read the PUBLISHED target** — `tseq_build`'s
   `random` arm draws again and overwrites `act_target`, so for a `random`
   ability the combatant published at stage 1 is not the one the entry resolves
   against. It reads `act_tseq` now, which is what the resolver walks.

---

## 8a. The acceptance matrix

026 §12's mandatory categories, each against the evidence that covers it.

| Category | Evidence | Verdict |
|---|---|---|
| **Mark lifecycle** | `measure_resonance.py` A (entry sentinel, authentic), B (application, authentic), D (expiry, instrumented); `EmulatedResonanceRules` expiry and wrap | PASS |
| **Probability** | `HostResonanceAuthoring` bounds the authored base at 1..85 and the bonus at 1..15; the runtime caps BEFORE the group penalty; measured 10 enemy attempts / 4 landings against a computed 41% | PASS |
| **Compatibility** | `test_a_combatant_cannot_react_to_its_own_mark` and `test_a_mark_from_another_combatant_does_react`, with `selftrigger` discriminating between them | PASS |
| **Multi-hit** | R13 structural via `act_res_done` as a per-combatant bitmask; `repeateval` unreachable with a measured reason (§10.2) | PASS, with the reachability recorded |
| **Group targeting** | R14 — each entry claims its own evaluation; the group penalty applied after the cap; `AF_ALL_TARGET` read in `reso_mark` | PASS |
| **Secondary effects** | R15 — `act_sec_done` per recipient per entry; no producer exists, so the control is retired with the reason (§5a) | PASS, with the absence recorded |
| **Enemy behaviour** | `measure_resonance.py` E (4 enemy-created marks over 13 rounds, authentic) and F (an enemy reaction, instrumented); `HostResonanceSharedSystem` holds the three content premises | PASS |
| **Presentation** | the compile-time placement proof (peak 5 on scanline 53) and the independent runtime confirmation (peak 5, 32 sprites); `invisiblemark` discriminating | PASS |
| **Performance** | mechanic 86.7 cycles mean per entry; presentation +1,442 cycles/frame at eight simultaneous marks; **0 missed deadlines, 0 queue refusals**; water margin 109 unchanged | PASS |
| **Preservation** | both ROMs deterministic; banks 62 and 63 byte-identical; RAM, CHR and the overlay unchanged; 1,591 engine tests and 81 game tests with zero skips | PASS |

---

## 9. Accepted limitations

1. **No textual reaction feedback** — §6.3, priced at ~25 bytes of bank 5 and
   not taken.
2. **The sigil artwork is placeholder.** Three shapes, distinct in silhouette,
   artistic approval not sought.
3. **`bt_mark` is superseded and still present** — two writers, no reader.
   Removal is deferred because the negative-control anchor
   `test_the_completion_publication_is_anchored_on_the_mark_expiry` depends on
   its expiry line, and
   `HostBattleResonanceMark.test_the_superseded_single_enemy_mark_state_is_recorded_as_such`
   holds the obligation and fails the day it acquires a reader.
4. **Cross-side reactions are structurally unreachable.** A mark lands on the
   side the applier attacks and a reaction needs that combatant hit, so each
   side resonates with itself.
5. **The ice mark's reactor is not in the shipped party.** FROST applies it and
   FLURRY consumes it; FLURRY is on no Celestina character's authored list.
6. **Victory and defeat are still not processed.** Unchanged and out of scope.
7. **Enemy-side reaction is demonstrated by injection.** The authentic run
   observed enemy APPLICATION — four marks with enemy creators across thirteen
   rounds — and the reaction arm's side-agnosticism is proven by a planted mark,
   because an authentic enemy reaction needs two enemies to choose the same
   target in consecutive turns.
8. **The 8-mark occupancy figure is a forced state.** With the authored content
   only four marks can stand at once in practice.

---

## 10. The control sweep, in full

`python3 -I tools/run_resonance_controls.py`. **Twelve patches: seven
discriminating, three unreachable with a measured reason, two retired with a
reason.** Every patch on disk applies to the current sources --
`HostNegativeControlAnchors` and `HostPythonDriverControlAnchors` check that
from the GATE, which is the hour M2-D paid twice to learn.

### 10.1 Discriminating -- seven

| Control | Must-fail oracle | Result |
|---|---|---|
| `randomside` | `test_a_random_target_ability_strikes_the_opposing_side` | 1 of 1 failed; `EmulatedEnemyAction` (3) and `EmulatedEnemyRngAccounting` (2) passed |
| `statusslot` | `test_a_probabilistic_status_lands_only_on_a_target_of_the_action` | 1 of 1 failed; `EmulatedEnemyTurnDiscipline` (3) passed |
| `markonmiss` | `test_a_missed_action_applies_no_mark` | 1 of 1 failed; `EmulatedResonanceOccupancy` (2) and `test_a_miss_changes_no_hp` passed |
| `selftrigger` | `test_a_combatant_cannot_react_to_its_own_mark` | failed; `test_a_mark_from_another_combatant_does_react` passed |
| `expirywrap` | `test_the_expiry_age_is_correct_across_the_round_counter_wrap` | failed; **the ordinary expiry still passed**, which is what makes it a control about the WRAP rather than about expiry |
| `reactiondraws` | `test_a_reaction_consumes_no_rng_draw` | 1 of 1 failed; the reaction oracle passed |
| `invisiblemark` | `EmulatedResonanceOccupancy` **and** `test_an_injected_mark_renders_its_own_elements_sigil` | 2 of 2 and 1 of 1 failed, while **both state oracles passed** |

**`invisiblemark` is the sharpest and `randomside` and `statusslot` are the
most valuable.** The first withholds the sprite and leaves every byte of state
correct; the other two restore defects that **shipped**, and under both of them
every state oracle in the suite passes.

### 10.2 Unreachable, with the reason measured -- three

CLAUDE.md's rule is that a control which does not fire is a result about
reachability **but only once the reason is measured**. These stay LIVE, not
retired: the patch still applies, and the day the content makes the defect
reachable the control starts discriminating. `HostResonanceControlReachability`
holds the content fact each rests on and fails if it changes.

| Control | Measured reason |
|---|---|
| `markonnegated` | **AF_NEGATED has exactly one producer** -- `do_entry`'s post-commit re-validation -- and nothing in the shipped content reaches it: each entry of a group action has a distinct target and poison floors at 1 HP. Dropping it from `do_apply`'s guard changes nothing observable |
| `remarkafter` | **No authored ability both applies a mark and reacts to one.** The appliers are FLAME, BLAZE, FROST and DRAIN; the reactors are LUNGE, FLURRY, SPORE and DAZE; the intersection is empty. So re-raising the pending bit reaches `reso_mark`, which returns at `bt_abil_mbase == 0` |
| `repeateval` | **Neither half of what a repeated evaluation needs exists.** The only multi-hit ability is FLURRY at three hits and it REACTS, so its first hit consumes the mark and the later two find nothing; and no multi-hit ability APPLIES, so there is no second roll to double |

### 10.3 Retired, with the reason -- two

See §5a.

### 10.4 One must-fail key was wrong, and the sweep is what said so

`markonmiss` listed `test_a_miss_changes_no_hp` as must-fail, reasoning that
removing a structural guard removes everything the structure guaranteed. The
sweep measured "no assertion failure", and the reason is that a **missed entry
never computes a magnitude at all**, so `apply_hp` subtracts nothing however far
down the path it gets. The key moved to the must-pass half, where it says
something -- the mark guard and the HP guarantee are independent, and the patch
removes only the first. **A must-fail key that names a test the defect cannot
reach reports a correct implementation as an unproven control.**

---

## 11. Reproducing this qualification

```
make world && make world-validate                 # engine + determinism
make test-parallel                                # 1,591 tests, zero skips
make mesen-qualify EVIDENCE=evidence/m2f6-resonance/mesen
python3 -I tools/measure_water_vblank.py          # 1,308 writes, 0 outside
python3 -I tools/measure_resonance.py             # the six functional checks
python3 -I tools/run_resonance_controls.py        # the twelve controls
bash game/celestina-demo/build-game.sh qualify    # 81/81, 25 items, identical
```
