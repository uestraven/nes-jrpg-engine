# R2 — assertion reconciliation ledger (022-E.3-R §4)

Historical failure occurrences mapped: **118 of 118**; unmatched: **0** 

Of those, **cascading occurrences** — a single defect reported by an assertion and then by the two proofs that depend on it — are 9 across 5 tags (`count`, then the pixel proof, then the restore check).

## initiative and tie key cleared

| field | |
|---|---|
| **occurrences** | 34 |
| **binding requirement** | a combatant's round state is established and not invented |
| **qualification method** | authentic controller-driven read of the model, per slot |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | cb_init = 0 and cb_tie = 0 at every observable point (M2-F.1 cleared them and nothing rolled) |
| **reconciled expectation** | every ELIGIBLE combatant carries cb_init in 1..255; the values are the ones the order is derived from |
| **classification** | **SR** |
| **disposition** | replaced by `checkInitiative`'s `-initiative-rolled-<slot>`; the arrays stay in the model read, so a byte that moves still shows |
| **evidence** | R6_mesen_final.txt; discrimination R5 no_invalidation |

## cb_order is the identity permutation

| field | |
|---|---|
| **occurrences** | 6 |
| **binding requirement** | the published order is the one the rolls imply |
| **qualification method** | order RE-DERIVED from cb_flags, cb_init and cb_tie with the comparator transcribed from `before` in combat_sched.s, then compared entry for entry |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | cb_order = {0,1,2,3,4,5,6,7} -- a defined permutation and explicitly NOT a turn order |
| **reconciled expectation** | cb_order equals the independently derived permutation of the eligible slots, followed by the $FF sentinel |
| **classification** | **SR** |
| **disposition** | replaced by `-order-derived`. §6.1 forbids deriving the expectation from cb_order itself and it is not: the inputs are the flags and the rolls |
| **evidence** | R6_mesen_final.txt; discrimination R5 no_invalidation, which names `-order-derived` with a stale order |

## round, turn and outcome all zero

| field | |
|---|---|
| **occurrences** | 6 |
| **binding requirement** | the round advances and no outcome is produced |
| **qualification method** | stage nibble and cursor decoded from the packed cb_turn; cb_outcome read directly |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | cb_round = 0, cb_turn = 0, cb_outcome = 0 |
| **reconciled expectation** | the stage is one of the five defined stages, the cursor is inside the eight order positions, cb_round >= 1 -- and **cb_outcome is still required to be 0**, unchanged |
| **classification** | **SR** |
| **disposition** | split: the outcome half of the inherited assertion is RETAINED verbatim, the round and turn halves are replaced by validity checks |
| **evidence** | R6_mesen_final.txt |

## rng_state equals the approved fixed seed

| field | |
|---|---|
| **occurrences** | 6 |
| **binding requirement** | the generator is seeded, never at its fixed point, and not a constant |
| **qualification method** | the four state bytes read authentically |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | rng_state = {7B,A1,9E,2C}, the approved literal, at every observable point |
| **reconciled expectation** | rng_state is never all zero. The literal is the designated non-zero FALLBACK and is qualified exhaustively where the assembly inputs can be driven (R3), which an authentic run cannot do |
| **classification** | **SR** |
| **disposition** | replaced by `-rng-nonzero`. `rng_calls == 0` is RETAINED unchanged -- nothing in combat_sched.s writes that byte, so a `> 0` expectation would have been invented and would have failed a correct build |
| **evidence** | R6_mesen_final.txt; qualify_production_rng.py R1/R3 |

## act_actor holds the empty sentinel

| field | |
|---|---|
| **occurrences** | 1 |
| **binding requirement** | only a combatant the order names may hold the turn |
| **qualification method** | membership of act_actor in cb_order, plus eligibility flags, plus agreement with bt_actor for a party slot |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | act_actor = $FF always |
| **reconciled expectation** | act_actor is $FF or an entry of cb_order; if it is a party slot, bt_actor agrees. act_target and act_react_src keep the sentinel expectation unchanged |
| **classification** | **SR** |
| **disposition** | replaced by `-act_actor-in-order`, `-act_actor-eligible` and `-presentation-actor`; strictly stronger than a range check |
| **evidence** | R6_mesen_final.txt; discrimination R5 enemy_to_party |

## an environment change writes no model byte

| field | |
|---|---|
| **occurrences** | 1 |
| **binding requirement** | an environment change preserves the combatant model |
| **qualification method** | per-field gameplay comparison, PLUS the whole-model difference classified against an AUTONOMOUS CONTROL INTERVAL that consumes a turn with no diagnostic gesture |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | all 235 bytes byte-identical across the SELECT |
| **reconciled expectation** | every combatant gameplay field byte-identical, and no byte outside the autonomously-changing set touched. Scheduler state is NOT exempted -- it is shown to move without any maintenance at all |
| **classification** | **OB** |
| **disposition** | the obligation is retained and the observation now distinguishes maintenance from progression. §6.2 forbids exempting scheduler fields and none is exempted |
| **evidence** | R6_mesen_final.txt; the control's own first version FAILED (idle frames change nothing) and is preserved in R6_mesen_run1.txt |

## a party combatant's every field survives a formation change

| field | |
|---|---|
| **occurrences** | 28 |
| **binding requirement** | a formation replacement preserves party gameplay state and invalidates the obsolete round |
| **qualification method** | per-field comparison over the gameplay arrays; cb_flags compared with its round bits masked; ACTED asserted cleared across the replacement |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | every one of the twenty arrays byte-identical, cb_init and cb_tie included |
| **reconciled expectation** | the gameplay arrays byte-identical; cb_init and cb_tie deliberately excluded because §6.3 requires them INVALIDATED and freshly constructed; ACTED required clear |
| **classification** | **SR** |
| **disposition** | replaced, with `-completion-invalidated` and `checkInitiative` carrying the opposite obligation. Measured: slot 3 held flags 21 before a replacement and 5 after, which is the invalidation working |
| **evidence** | R6_mesen_final.txt; discrimination R5 no_invalidation |

## interface state after a press

| field | |
|---|---|
| **occurrences** | 33 |
| **binding requirement** | the interface responds to the player, and every indicator reaches the FRAMEBUFFER |
| **qualification method** | unchanged -- the inherited framebuffer proofs, OAM boxes hashed with the indicator up and down, nametable glyph reads |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | pressed as soon as bt_phase == MENU |
| **reconciled expectation** | pressed only once FIVE readiness conditions hold: ACTIVE stage, a party actor published, that actor eligible, the menu phase, and the presentation settled past the two-frame highlight pipeline |
| **classification** | **OB** |
| **disposition** | **no assertion removed or weakened.** Every inherited framebuffer check is intact; only the moment of the press moved. MENU alone is no longer authority |
| **evidence** | R6_mesen_final.txt -- world-battle 189 checks, 0 failed |

## bt_phase is what a pre-scheduler driver assumed

| field | |
|---|---|
| **occurrences** | 1 |
| **binding requirement** | the phase observed is the phase the engine is in |
| **qualification method** | readiness waits, with an unexpected transition REPORTED rather than waited through |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | the phase after a blind press |
| **reconciled expectation** | the phase after a press delivered in an owned turn |
| **classification** | **OB** |
| **disposition** | observation boundary; the phase expectations themselves are unchanged |
| **evidence** | R6_mesen_final.txt |

## START returns to exploration

| field | |
|---|---|
| **occurrences** | 1 |
| **binding requirement** | START leaves the battle, from the command menu |
| **qualification method** | the gesture delivered in the MENU phase, which is the scope `cb_diag_request` enforces and `bt_input` enforced at 6571598 before it |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | START pressed from whatever phase the script had reached |
| **reconciled expectation** | START pressed in MENU; the MENU-only scope is RETAINED, not widened |
| **classification** | **OB** |
| **disposition** | the driver delivers the gesture where the engine has always accepted it. §6.4 |
| **evidence** | R6_mesen_final.txt |

## the dispatch returns to the menu

| field | |
|---|---|
| **occurrences** | 1 |
| **binding requirement** | a confirmed action's playback ends and the menu returns |
| **qualification method** | unchanged -- the phase is polled until it is the menu again |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | asserted after a dispatch the engine never accepted: the press that was supposed to start it landed in an unowned turn, so there was no playback to return from |
| **reconciled expectation** | asserted after a dispatch confirmed in an owned turn |
| **classification** | **CA** |
| **disposition** | **cascading.** The assertion itself is unchanged; it failed because the two presses before it were refused. Nothing about it needed reconciling once readiness did |
| **evidence** | R6_mesen_final.txt |

## the acting member's pose changes during playback

| field | |
|---|---|
| **occurrences** | 0 |
| **binding requirement** | playback animates the member whose turn it is |
| **qualification method** | bt_pose read for the ACTING slot rather than slot 0 |
| **artifact** | `4e186eeb…`, production-source `e5b4bd3` |
| **evidence classification** | independent emulator, authentic |
| **inherited expectation** | bt_pose[0] -- the acting member only by coincidence, since M2-D's script left the manual cycle at slot 0 |
| **reconciled expectation** | bt_pose[bt_actor]; the obligation is unchanged |
| **classification** | **OB** |
| **disposition** | corrected after it FAILED on the first reconciled run, which is preserved in R6_mesen_run1.txt |
| **evidence** | R6_mesen_final.txt |

## Totals

- occurrences accounted for: **118 of 118**
- classifications used: **SR** (authorized semantic replacement) and **OB** (readiness or observation-boundary correction)
- **PD (genuine production defect): 0** — no escalation
- **UC (unclassified): 0** — no escalation
- assertions removed or weakened: **0**
