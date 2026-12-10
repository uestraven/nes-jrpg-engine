# M1-D.4-A — buffered interaction: report

Assignment 012-A. **What changed:** a press made during a movement step is
now held as one pending request and attempted at the movement-completion
boundary, against the metatile the step has just committed. The Executive
approved this; the former decision to discard mid-step presses is superseded.

The investigation is `M1D4A_INVESTIGATION.md`; the living description is
`docs/architecture/INTERACTION.md`.

---

## 1. Owner validation recorded

| | |
|---|---|
| the eight functional criteria | **passed** |
| interaction responsiveness | **unsure** |
| feedback duration distinction | **unsure** |

**The architect accepted the temporary feedback mechanism on engineering
verification, and distinguishing its two durations is not a required final
gameplay acceptance criterion.** The remaining owner acceptance requirement
is **buffered interaction responsiveness**, which is what this milestone
addresses.

---

## 2. The boundary was forced, not chosen

`interact_update` moved out of `main_loop` and into `player_update`, between
the `trans_pending` early-out and `start_step_if_idle`.

**From its old position buffering was impossible.** With a direction held,
`start_step_if_idle` begins the next step *inside* `player_update` — so by the
time `interact_update` ran from `main_loop`, `player_step` was non-zero again
and a buffered request could never be attempted while the player was
standing. **Continuous movement would have swallowed every buffered press.**

### Not a material movement change

| | |
|---|---|
| `MOVE_PX_PER_FRAME` 1, `MOVE_STEP_FRAMES` 16 | untouched |
| step cancellation or shortening | none |
| directional input buffering | untouched |
| movement lock | none |
| `advance_step`, `trans_check`, `player_arrived` | unchanged |

A transition still wins: the insertion is **after** the `trans_pending`
check, so on a transition frame `player_update` returns before any
interaction is considered.

---

## 3. One byte, and one condition for both cases

**At the insertion point `player_step == 0` means EITHER stationary OR the
step completed on this frame.** That single test serves the immediate and the
buffered case, so no arrival flag was needed — `player_arrived` exists and is
not used for this.

| | |
|---|--:|
| `act_pending` | **1 byte** |
| internal RAM free | **547** |
| reservation margin | **35 bytes** — held |
| new per-entity bytes | **0** |

Measured from the linker, not projected. §8 preferred at most one byte.

**A flag, not a count**, so several presses inside one step coalesce for
free; `pad1_new` is edge-triggered, so holding A cannot add another.
**Consumed before the attempt**, so it expires whatever the outcome.
**Nothing about the target is captured at press time** — §6 — so the tile,
identity, terrain and reference are all resolved when the attempt runs.

**It cannot span two steps**, because the attempt happens before
`start_step_if_idle` can begin another one.

---

## 4. Measured cost

| | cycles |
|---|--:|
| ordinary non-interaction frame | **61–67** (mean 67) |
| **creating a buffered request** | **78** |
| **consuming one that RESOLVES** | **664** |
| consuming one that finds no target | **249** |
| flash counting down, no dispatch | 75 |
| **NMI, flash running vs not** | **−0.2 — zero** |

**Consumption is the same code path as a stationary dispatch**, which is why
the resolving figure is the dispatch figure: the only difference is where
`player_step == 0` came from.

**The 249-cycle figure landed in the harness's `plain` bucket rather than a
`REQUEST-consumed` label.** My classifier labelled creation correctly and
failed to label consumption, and I would rather report the number with that
caveat than invent a label for it. The 78 and 664 figures are labelled.

### Complete-frame accounting

| | worst idle | margin | overruns |
|---|--:|--:|--:|
| overworld, `frame_budget` mixed route | 5,274 | +774 | 0 |
| village, `frame_budget` mixed route | 20,433 | +15,933 | 0 |
| **overworld, buffered-interaction harness** | **4,770** | **+270** | **0** |

**The buffered harness reaches a worse frame than `frame_budget` does**, and
that is the figure of record: **4,770 cycles, +270**. It is a
continuous-movement row-streaming frame, which `frame_budget`'s scripted
conditions do not produce because they do not hold a direction through an
arrival while pressing A. Zero missed deadlines throughout.

---

## 5. Dispatch and streaming are not mutually exclusive — and buffering makes the coincidence ORDINARY

M1-D.4's report claimed they were; the final review rejected that and was
right. **Buffering changes the character of the evidence**: reaching a
dispatch on a movement-completion frame used to require releasing the d-pad
on exactly the right frame, which no human can do and which had to be
labelled instrumented. Now the player holds a direction, presses A part-way
through a step, and the resolution lands at the arrival boundary **with the
direction still held** — so the camera moves and the terrain streams on the
same frame. That is what a player does walking up to someone and pressing A
a little early.

| condition | worst complete-frame idle | margin |
|---|--:|--:|
| dispatch on a movement-completion frame | 7,877 | +3,377 |
| dispatch + camera movement | 7,877 | +3,377 |
| dispatch + COLUMN streaming | 7,877 | +3,377 |
| camera + ROW streaming, no dispatch | **4,770** | **+270** |
| camera + COLUMN streaming + an NPC decision | 6,725 | +2,225 |

**The dispatch frame is still not the worst frame.** Row streaming costs far
more than a dispatch does.

**Dispatch + ROW streaming remains unsampled, for a content reason**, not an
architectural one: a row crossing needs vertical camera movement, and every
reachable overworld NPC is on row 2 or row 27 where the vertical camera is
clamped, is a `pace_h` NPC that steps aside, or is unreachable. The engine
permits the combination; the authored demonstration does not contain it.

---

## 6. Two accepted expectations superseded, updated in place

§10 requires these to be updated explicitly rather than quietly deleted.

| was | is now | why |
|---|---|---|
| `test_a_press_during_a_step_is_dropped` | `test_a_mid_step_press_is_buffered_and_resolves_on_arrival` | the Executive decision inverts it |
| `test_simultaneous_direction_and_a_suppresses_the_interaction` | `test_simultaneous_direction_and_a_uses_the_pre_step_facing` | `interact_update` now runs before `start_step_if_idle` |

**The second is a real behaviour change worth stating plainly.** A player who
presses A and a *new* direction on the same frame now interacts with **what
they were already facing**, and then begins moving in the new direction.
Under the discard design the press was simply lost. §5 asks for this to be
documented; the renamed test is where it is pinned.

**`tools/break_act_standing.py` is removed.** It patched the same gate as the
new `break_act_premature.py`, and the rule it defended no longer exists.

### Continuous movement is not interrupted

§5 permits a resolved interaction to take priority over beginning the next
step and does not require it. **I declined.** Declining keeps continuous
movement uninterrupted unconditionally and introduces no hitch; and when the
target is a solid NPC, `start_step_if_idle`'s own collision check stops the
player for the reason they already would have stopped.

Verified by measurement, not assertion: four metatiles covered in 48 frames
with A held, and the same four without it.

---

## 7. Verification

| | |
|---|--:|
| `EmulatedBufferedInteraction` | **9 tests** |
| `EmulatedInteractionDispatch` | **19 tests**, two renamed |
| negative controls | **3 new**, 1 removed |

### The controls all fail, and the first one isolates cleanly

| control | removes | fails |
|---|---|--:|
| `break_act_no_buffering.py` | clears the request every frame | **5** buffering tests; **every stationary test still passes** |
| `break_act_premature.py` | the standing gate | **7**, including arrival-metatile resolution |
| `break_act_stale_request.py` | the consumption | broad — the one-frame guarantee breaks everywhere |

**`break_act_no_buffering` is the interesting one.** Removing the `sta
act_pending` that *records* a request would have broken every dispatch
including the stationary one and proved nothing about buffering. Clearing the
flag each frame instead leaves the stationary case working — press and
consume in one frame — and removes only the ability to hold one across a
step. That is exactly the Executive's decision, undone.

### A measurement defect of mine, for the third time

The buffered-cost probe stepped "away" from the NPC by taking **the opposite
of the approach direction** — which for the village elder at (3,1) means
stepping **off the top of the map** from (3,0). The step was refused, the
player never moved, and the "mid-step" press was a stationary one; the
create/consume classes never appeared and the cause looked like the
classifier. **This is the third time this project has been bitten by assuming
the opposite direction is walkable** — the same error appeared in an emulated
test and in the Mesen harness during M1-D.4. The reason is now a comment at
the fix.

### A latent sampling race in an M1-D.3 test, exposed by the call-site move

The gate's first run failed one test that had passed for two milestones:
`EmulatedBlockedNpcAnimation.test_a_blocked_pacer_stands_rather_than_walking_
on_the_spot` reported **`POSE_STEP_B` at (7,2) with `ent_step` zero** — the
village merchant.

**The engine is correct and was not changed.** `anim_advance` forces
`POSE_STAND` whenever `ent_step` is zero and the behaviour is not
`ENT_BEH_ANIM`, so the invariant holds **at the end of each slot's update**.
But `run_frames(1)` lands on a **PPU frame boundary**, which is not the end of
the main loop's work — it can fall between `step_advance` clearing `ent_step`
and `anim_advance` running, where the pose is still the previous frame's step
pose. **Moving `interact_update` into `player_update` shifted the main loop's
phase by a few hundred cycles and the boundary started landing inside that
window.**

| | |
|---|---|
| reproduced | **3 of 3** runs, deterministically |
| a reimplementation of the test's path | **0 bad frames** — the divergence was the phase, not the route |
| fix | require **two consecutive idle samples** and judge the second |
| after | **866 idle frames watched, `POSE_STAND` on every one** |

Two consecutive idle samples exclude exactly that one-frame window and nothing
else: an NPC genuinely walking on the spot holds a step pose on *every*
sample, which the test still catches — and `EmulatedBlockedNpcAnimation`'s
other half, which asserts `ENT_BEH_ANIM` *does* keep cycling, is unchanged and
still passes.

**The general lesson, recorded in `CLAUDE.md`:** a per-slot invariant that
`ent_update_all` establishes is only true at the end of that slot's update,
and a frame-boundary read can precede it. Any timing change can expose this,
so it is a property of the sampling method rather than of the change that
revealed it.

---

## 8. Limitations

1. **Buffered resolution uses the facing at arrival**, which with a held
   direction is the direction of travel. A player who buffers A and then
   changes direction mid-step interacts with where they end up facing, not
   where they were looking when they pressed.
2. **A press and a new direction on the same frame uses the pre-step
   facing** — §6.
3. **The request does not survive a step.** A press made during a step that
   is then interrupted by a transition is discarded with the scene.
4. **Nothing interprets a reference.** `act_id` is published and unused.
5. **Consumption cost is reported from an unlabelled bucket** — §4.
6. **Dispatch + ROW streaming is unsampled** for a content reason — §5.
7. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies.
8. **Nothing is physically verified.**
