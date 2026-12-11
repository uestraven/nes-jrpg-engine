# M1-D.4-A handoff — buffered interaction

The report is `M1D4A_REPORT.md`; the investigation is
`M1D4A_INVESTIGATION.md`; the living description is
`docs/architecture/INTERACTION.md` §11.

---

## 1. What changed

| file | what |
|---|---|
| `src/world/interact.s` | split into **record a request** and **attempt it**; `act_pending` cleared in `interact_clear` |
| `src/world/player.s` | **`jsr interact_update`** between the `trans_pending` early-out and `start_step_if_idle` |
| `src/world/demo.s` | the `main_loop` call **removed** |
| `src/world/ram_world.s` | `act_pending`, **one byte**, in BSS |
| `src/world/world.inc` | one global |
| tests | 9 new, 2 renamed from superseded expectations |
| `tools/break_act_*.py` | 3 new, `break_act_standing.py` removed |

---

## 2. The one thing that will break if you move it

**`interact_update` must stay inside `player_update`**, between the
`trans_pending` early-out and `start_step_if_idle`.

**From `main_loop`, buffering silently stops working.** A held direction has
already started the next step by then, so `player_step` is non-zero and a
buffered request can never be attempted while the player is standing.
Continuous movement swallows every one — and no test of the *stationary*
path notices.

`break_act_no_buffering.py` is the control for that class of regression.

---

## 3. Why one byte is enough

**At the insertion point `player_step == 0` means EITHER stationary OR the
step just completed.** One condition serves both cases, so no arrival flag is
needed — `player_arrived` exists and is deliberately not used here.

`act_pending` is:

* a **flag, not a count** — presses inside one step coalesce for free;
* **consumed before the attempt** — it expires whatever the outcome;
* **empty of target information** — §6 forbids capturing a slot or reference
  at press time;
* **unable to span two steps** — the attempt precedes `start_step_if_idle`.

| | |
|---|--:|
| internal RAM free | **547** |
| reservation margin | **35 bytes** |
| new per-entity bytes | **0** |

---

## 4. Measured cost

| | cycles |
|---|--:|
| ordinary non-interaction frame | 61–67 |
| **creating a request** | **78** |
| **consuming one that resolves** | **664** |
| consuming one that finds nothing | 249 |
| NMI, flash running vs not | **−0.2 — zero** |

| complete-frame, production | worst idle | margin |
|---|--:|--:|
| overworld, `frame_budget` | 5,274 | +774 |
| **overworld, buffered harness** | **4,770** | **+270** |
| dispatch + camera + column streaming | 7,877 | +3,377 |

**Quote 4,770.** The buffered harness reaches a worse frame than
`frame_budget`'s scripted conditions, because they do not hold a direction
through an arrival while pressing A. Zero overruns, zero missed deadlines.

**Consumption is the same code path as a stationary dispatch**, which is why
the resolving figure equals the dispatch figure.

---

## 5. Superseded expectations — do not "restore" them

| was | is now |
|---|---|
| `test_a_press_during_a_step_is_dropped` | `test_a_mid_step_press_is_buffered_and_resolves_on_arrival` |
| `test_simultaneous_direction_and_a_suppresses_the_interaction` | `test_simultaneous_direction_and_a_uses_the_pre_step_facing` |

Both inversions are the Executive's decision, not drift. The second is a real
behaviour change: **A plus a new direction on the same frame interacts with
what the player was already facing**, then moves.

---

## 6. Negative controls

`tools/isolated_build.sh <rev> <worktree> tools/break_act_*.py`

| control | must fail |
|---|---|
| `break_act_no_buffering.py` | 5 buffering tests; stationary tests must still pass |
| `break_act_premature.py` | 7, incl. arrival-metatile resolution |
| `break_act_stale_request.py` | broadly — the one-frame guarantee |
| `break_act_held.py` | held-button suppression |
| `break_act_benchmark_guard.py` | benchmark isolation |
| `break_act_scene_isolation.py` | scene isolation |

**Do not believe a control that passes.** Four have been vacuous at some
point in this project and each exposed a test that proved nothing.

---

## 7. A trap that has now caught me three times

**Do not step "away" from something by taking the opposite of the approach
direction.** For the village elder at (3,1) the player stands at (3,0) and
"away" is **off the top of the map** — the step is refused, nothing moves,
and a "mid-step" press becomes a stationary one. It looked like a classifier
bug. The same mistake appeared in an emulated test and in the Mesen harness
during M1-D.4. **Pick a neighbour that is in the walkable grid.**

## 7b. And a second one, if a passing test suddenly fails after a timing change

**A per-slot invariant holds at the END of that slot's update, and
`run_frames(1)` does not land there.** A PPU frame boundary is not the end of
the main loop's work, so a frame-boundary read can fall *inside*
`ent_update_all` — between `step_advance` clearing `ent_step` and
`anim_advance` running, where `ent_pose` is still the previous frame's.

`EmulatedBlockedNpcAnimation` sampled exactly there, passed for two
milestones, and failed on this build because moving `interact_update` shifted
the main loop's phase by a few hundred cycles. **The engine behaviour did not
change.** The fix is **two consecutive samples, judge the second** — an NPC
genuinely walking on the spot holds a step pose on every sample, so the test
still catches what it is for. `M1D4A_REPORT.md` §7.

---

## 8. Owner playtesting instructions

**ROM: `build/jrpg-engine-demo.nes`.** NTSC, MMC3, controller 1.
**Not `release-demo/`** — that is a preserved M1-D.1 artifact with neither
collision nor interaction.

| | |
|---|---|
| **A** | talk to whoever you are facing |
| **B held, then A** | change map |
| B | change region |
| SELECT | change benchmark population |
| START | reset counters |

**What changed in this build: you no longer have to be standing still when
you press A.**

Feedback is still a brief green screen tint — long (~18 frames) for an NPC
with an interaction reference, short (~6) for one without, nothing when you
are facing empty space. There is no dialogue box; nothing interprets an
interaction yet.

### The thing to judge — responsiveness

This is the one remaining acceptance item.

1. **Walk at an NPC and press A early**, while still moving — a tile or two
   before you arrive. You should get the flash **the moment you arrive**, not
   have the press ignored. Before this build it was dropped and you had to
   stop first.
2. **Try pressing very early**, right as a step begins, and **very late**,
   just before you land. Both should work.
3. **Mash A while walking in.** You should get **one** flash on arrival, not
   several.
4. **Keep walking after it flashes.** Movement should not stutter — a
   successful interaction does not stop you.
5. **Press A early while walking at empty ground.** Nothing should flash, and
   the press should not "save itself" for the next thing you walk up to.
6. **In the village**, walk at the elder (north-west, past the fence gap and
   along the top) pressing A early. Then try the stray cat at (9,11) — it is
   non-solid, so you walk through it; press A early as you approach and you
   should talk to it on arrival.

### Still not here

No dialogue, text, sound, shops, chests, quests or cutscenes. NPCs do not
turn to face you. Stationary `anim` NPCs still animate with walking frames —
a known limitation awaiting idle artwork.
