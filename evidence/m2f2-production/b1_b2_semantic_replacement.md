# B1 and B2 — standalone semantic-replacement records

022-E.2-R §5 / §7. **NEITHER INHERITED ASSERTION HAS BEEN MODIFIED.** Both
tests still fail exactly as measured, and their failures stand in the
historical record. These are the proposals, submitted for disposition.

---

## B1 — `EmulatedBattleActiveCharacter.test_the_actor_cycles_only_through_occupied_slots`

| # | field | content |
|---|---|---|
| 1 | **exact test name** | `test_emulated_battle.EmulatedBattleActiveCharacter.test_the_actor_cycles_only_through_occupied_slots` |
| 2 | **original requirement** | 020-E §7: LEFT and RIGHT cycle the acting member through the OCCUPIED party slots and no others, so that every member's ready position and front/back row behaviour can be evaluated by hand. M2-D had no turn order to derive an actor from, and §12 forbade implementing turns, so a manual cycle was the method §7 asked for |
| 3 | **original assertion** | press RIGHT `PTY_MAX` times, collecting `bt_actor` after each, and require the collected set to equal the set of occupied party slots. Measured failure on candidate `4e186eeb…`: `Items in the second set but not the first` — `bt_actor` never leaves its initial value, because the press is inert |
| 4 | **why it conflicts with authorized behaviour** | **P06 retires the manual cycle.** The scheduler is the exclusive active-combatant authority; a manual cycle would contradict it rather than duplicate it, because a press could move the acting member away from the combatant whose turn the scheduler published. The arm is retired in place — `jmp bt_names_dirty` ahead of the inherited `jsr bt_next_actor`, which is **retained unreferenced** because deleting inherited presentation code is not authorized. The requirement itself is therefore unsatisfiable by design, not by defect |
| 5 | **proposed replacement assertion** | three assertions of the **ratified** behaviour, named `test_the_retired_actor_cycle_cannot_alter_ownership`: (a) across a bounded LEFT/RIGHT/LEFT sequence in an unowned scheduler phase AND in an owned MENU, `bt_actor`, `act_actor` and `cb_turn` are all unchanged; (b) no `cb_flags` ACTED bit is set and `cb_round` does not advance across that sequence; (c) directional input still moves `bt_target` in TARGET, which is the legitimate directional meaning §5 requires preserved |
| 6 | **preserved regression obligation** | the original *purpose* — that every occupied slot does get its turn, and that each member's ready position and row behaviour can be observed — is retained and **strengthened**: `qualify_production_scheduler.py` **S7** records four complete rounds by round and by actor with 0 duplicates and 0 missing; `EmulatedSchedulerRound.test_every_eligible_combatant_acts_before_the_round_repeats` asserts the same on the ROM; and `test_the_acting_member_stands_forward_and_no_other_does`, now reaching each slot through `advance_to_next_actor()`, still checks the ready position for every occupied slot |
| 7 | **discriminating evidence** | `qualify_integrated_lifecycle.py` **L06** fails if the manual cycle is live (it asserts `bt_actor`, `act_actor` and `cb_turn` unchanged across LEFT/RIGHT/LEFT); `EmulatedSchedulerActorAuthority.test_the_manual_actor_cycle_is_inert` is the gate-resident equivalent. A control that removes the `jmp` restores the inherited behaviour and fails both |

---

## B2 — `EmulatedBattleActiveCharacter.test_the_ready_position_never_writes_the_formation`

| # | field | content |
|---|---|---|
| 1 | **exact test name** | `test_emulated_battle.EmulatedBattleActiveCharacter.test_the_ready_position_never_writes_the_formation` |
| 2 | **original requirement** | 020-E §6.1: the ready offset is a PRESENTATION offset and not formation state. When a member stops acting, its RENDERED sprites return exactly to its assigned column — the authored table in ROM is never rewritten |
| 3 | **original assertion** | `first = bt_actor`; press RIGHT; `assertNotEqual(bt_actor, first)`; then require the previous actor's sprite x positions to include its assigned column and **not** the forward column. Measured failure: `AssertionError: 0 == 0` at the `assertNotEqual` — the press is inert, so the actor never changes and the position assertions are never reached |
| 4 | **why it conflicts with authorized behaviour** | **only the first line conflicts.** It uses the retired manual cycle to produce an actor transfer. The two position assertions — the substance of the test — are unaffected by anything M2-F.2 changed, and `bt_ready_offset` still reads only `bt_phase`, so the displacement still follows whichever member `bt_actor` names |
| 5 | **proposed replacement assertion** | replace the press and the `assertNotEqual` with `advance_to_next_actor()`, which completes the current turn and waits for the scheduler to publish a different actor, failing if none arrives within a bound — then **keep both original position assertions verbatim**, including the "the previous actor is still standing forward" negative. The transfer is thereby naturally scheduled, as §4 requires |
| 6 | **preserved regression obligation** | unchanged. This is a change to how the transfer is produced, not to what is required of it. The formation table's integrity is still asserted by the rendered position returning exactly to the assigned column |
| 7 | **discriminating evidence** | the measured pipeline in `evidence/m2f2-production/presentation_pipeline.txt` shows the ready displacement reaching OAM on the same frame the highlight transfers, so a build that failed to withdraw the offset would be visible at that boundary; `break_battle_cursor.py` remains the stale-indicator control |

---

## Why these are submitted together

B2 depends on B1's remedy: `advance_to_next_actor()` exists because the manual
cycle is retired, and it is the mechanism both replacements use to reach a
different acting member. Dispositioning B1 alone would leave B2 with no
authorized way to produce the transfer its requirement is about.
