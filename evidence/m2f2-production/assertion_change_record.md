# Assertion-change record — 022-E.2-R §5.2

Every inherited test whose assertion or observation boundary this assignment
changed, with the seven fields §5.2 requires. **Tests held pending a separate
disposition are listed in §B and have NOT been modified.**

---

## A. Changes applied

### A1 `EmulatedCombatInitialization.test_every_volatile_field_starts_cleared_and_the_mark_is_the_sentinel`

| field | content |
|---|---|
| **1. test** | as above |
| **2. original requirement** | every volatile per-slot field is zero after a battle entry, and `cb_mark` is `$FF` rather than 0 — 020-E.2's defect, where a mark "cleared" to 0 meant ENEMY 0 and the Resonance icon appeared over an unrelated creature |
| **3. original assertion** | `s.u8(n, i) == 0` for `cb_init`, `cb_tie`, `cb_st_incap`, `cb_st_speed`, `cb_st_pois_sil`, `cb_st_blind`, `cb_mark_meta`, `cb_limit`, read from live RAM after `enter_battle()`; `s.u8("cb_mark", i) == CB_NO_MARK` |
| **4. why it conflicts** | `cb_init` and `cb_tie` are **scheduler-owned** from the first frames of a battle: `do_roll` draws initiative and the tie key within ~4 frames of entry, which §9.2 requires it to do. By the time the scene is visible they are non-zero. The requirement is about what `cb_initialize` leaves, and the observation boundary no longer isolates that |
| **5. replacement assertion** | the identical field list and the identical comparisons, read from a **model snapshot taken at `cb_entry` service 0's return** (`model_at_initializer()`), which is the instant `cb_initialize` finishes. No field was dropped |
| **6. preserved obligation** | all nine assertions retained verbatim; the `$FF`-not-0 mark check is untouched. The post-draw values of `cb_init`/`cb_tie` are qualified separately by `qualify_production_scheduler.py` **S1** (Candidate A over all 65,536 (agility, byte) pairs) and **S5** (eligibility, strict ordering, sentinel fill) |
| **7. discriminating evidence** | `break_sched_nc.py NC03`/`NC27` applied to the production module fail S1; `NC04`/`NC05`/`NC23` fail S5 — so the fields this test stopped watching at entry are watched by controls elsewhere |

### A2 `EmulatedCombatEnvironmentPreservation.test_an_environment_change_preserves_the_whole_model`

| field | content |
|---|---|
| **1. test** | as above |
| **2. original requirement** | an environment-only recomposition writes **none** of the 235 model bytes — not the arrays, not the action singletons, not the guards, not the RNG, not the presentation group |
| **3. original assertion** | poison all 235 bytes, perform the SELECT gesture, re-read all 235 from live RAM, require zero differing offsets |
| **4. why it conflicts** | the gesture helper settles over several frames in which the scheduler legitimately writes its own fields, so the comparison measured the scheduler rather than `cb_initialize` |
| **5. replacement assertion** | the identical poison, the identical 235-byte comparison, taken **across `cb_entry` service 0** — the one call a recomposition makes. `model_across_gesture()` |
| **6. preserved obligation** | all 235 bytes still compared; §3's prohibition on a reduced comparison is honoured — **no field was excluded** |
| **7. discriminating evidence** | `break_combat_newform_always_raised.py` makes an environment change behave as a formation replacement and this test fails on it |

### A3 `EmulatedCombatFormationReplacement.test_the_scene_scalars_survive_a_formation_replacement`

| field | content |
|---|---|
| **1. test** | as above |
| **2. original requirement** | a formation change is not a new battle: the round counter, the turn cursor and the RNG belong to the BATTLE, so `init_scalars` must not run again |
| **3. original assertion** | write `cb_round=3`, `cb_turn=2`, `rng_calls=17`, `rng_state=$11`; perform the chord; require each unchanged |
| **4. why it conflicts** | `cb_turn=2` is stage ROUND_INIT, so the scheduler **correctly** re-initializes the round and bumps `cb_round` 3 → 4 between the press and the maintenance call. The test reported "the round counter was reset" while `init_scalars` had not run at all |
| **5. replacement assertion** | the same four scalars, compared across the service-0 call (`watch=` capture), so the question asked is "did the initializer reset them" rather than "did anything change in the next few frames" |
| **6. preserved obligation** | all four scalars retained; the claim is unchanged and is now strictly about the initializer |
| **7. discriminating evidence** | `break_combat_newform_always_raised.py` and `break_combat_redraw_cleared_early.py` both reach `init_scalars` on a recomposition |

### A4 `EmulatedCombatFormationReplacement.test_the_party_survives_a_formation_replacement`

Identical treatment to A3: every `CB_ARRAYS` field of every party slot is still
compared byte for byte, with an injected value on each side so the comparison
cannot be satisfied by both sides holding the initial value — only the instant
moved, to the maintenance call. **Why it conflicted:** `CB_ARRAYS` includes
`cb_init` and `cb_tie`. **Discriminating evidence:** `break_combat_party_rederived.py`.

### A5 `EmulatedCombatFormationReplacement.test_every_formation_replaces_every_instance` and `test_a_depleted_instance_comes_back_at_full_health`

Identical treatment; `assert_enemies_match_formation` gained an optional
`model=` so the same assertions read the snapshot instead of live RAM.
**Discriminating evidence:** `break_combat_identity_comparison.py`, the
rejected design, which these tests are the reason for.

### A6 `EmulatedBattleActiveCharacter.test_exactly_one_name_is_highlighted_and_it_is_the_actor` and `test_the_acting_member_stands_forward_and_no_other_does`

| field | content |
|---|---|
| **1. test** | as above |
| **2. original requirement** | exactly one status row is highlighted and it is the acting member's; the acting member stands `BT_READY_OFFSET` forward and no other member does |
| **3. original assertion** | read the nametable and OAM immediately after `enter_battle()`, then press **RIGHT** to walk to the next slot and repeat |
| **4. why it conflicts** | two reasons, both measured. **(a)** the visible highlight follows `bt_actor` by a **2-frame rendering-pipeline boundary** — `tools/qualify_presentation_pipeline.py` timed every stage: publication, sync and names-dirty on frame 6, four 12-byte queue writes and the NMI drain on frame 7, highlight and ready displacement on frame 8, **no stage missing**. **(b)** RIGHT is the retired manual cycle (P06), so it can no longer walk the slots |
| **5. replacement assertion** | the assertions are **unchanged**. `settle_presentation()` runs up to `PRESENTATION_FRAMES = 3` — the measured boundary plus one — and **fails** if the highlight has not arrived; `advance_to_next_actor()` reaches the next slot by completing the current turn, which is how the scheduler publishes one |
| **6. preserved obligation** | exclusivity, identity and the ready displacement all retained, and the bound is derived from the measurement rather than chosen. An indefinite redraw delay fails |
| **7. discriminating evidence** | `break_battle_cursor.py` (the stale-indicator control) and the queue acceptance/drain trace in `presentation_pipeline.txt` |

---

## B. Held for separate disposition — NOT MODIFIED

### B1 `EmulatedBattleActiveCharacter.test_the_actor_cycles_only_through_occupied_slots`

* **Original requirement** — LEFT/RIGHT cycle the acting member through the
  OCCUPIED party slots and no other, so every member's ready position and row
  behaviour can be evaluated by hand (020-E §7).
* **Original assertion** — press RIGHT `PTY_MAX` times and require the set of
  observed `bt_actor` values to equal the set of occupied slots.
* **Conflict** — P06 retires the manual cycle: a second actor-selection
  authority would contradict the scheduler rather than duplicate it.
* **Proposed semantic replacement** — assert the ratified behaviour instead:
  (i) LEFT and RIGHT cannot change `bt_actor` or `act_actor`; (ii) they cannot
  set an ACTED bit or advance `cb_turn`; (iii) directional input still moves
  the target in TARGET. The first two are observed across a bounded press
  sequence in a scheduler phase and in an owned MENU; the third reuses the
  inherited targeting assertions.
* **Preserved obligation** — that every occupied slot does take a turn is
  retained, and strengthened, by `qualify_production_scheduler.py` **S7**
  (four complete rounds by round and by actor, 0 duplicates, 0 missing) and
  `EmulatedSchedulerRound.test_every_eligible_combatant_acts_before_the_round_repeats`.

### B2 `EmulatedBattleActiveCharacter.test_the_ready_position_never_writes_the_formation`

* **Original requirement** — the ready offset is a presentation offset, not
  formation state: when a member stops acting its sprites return exactly to
  its assigned column.
* **Original assertion** — `assertNotEqual(bt_actor, first)` after one RIGHT,
  then require the previous actor's sprites back at the assigned column and
  **not** at the forward column.
* **Conflict** — only the first line: it requires RIGHT to change the actor.
  **The requirement itself is intact and still matters.**
* **Proposed semantic replacement** — reach the actor transfer through a
  **naturally scheduled** one (`advance_to_next_actor()`), then keep both
  original position assertions verbatim.
* **Preserved obligation** — unchanged; this is a change of how the transfer
  is produced, not of what is required of it.

**Neither B1 nor B2 has been touched.** Their current failures stand in the
historical record exactly as measured.
