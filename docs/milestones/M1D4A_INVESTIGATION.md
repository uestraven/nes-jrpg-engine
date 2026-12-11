# M1-D.4-A — buffered interaction: pre-implementation investigation

Assignment 012-A §3. Baseline `4a02ff5`.

**Conclusion: no material movement-architecture change is required**, so §3's
stop condition is not triggered and implementation proceeds. The reasoning is
below; the one change that touches `player_update` is a **call-site move**,
not a change to movement semantics.

---

## 1. Where the boundary actually is

`player_update` today:

```
    lda #0
    sta player_arrived
    jsr advance_step            ; sets player_arrived on the completion frame
    lda player_arrived
    beq no_arrival
    jsr trans_check
no_arrival:
    lda trans_pending
    bne leaving                 ; a transition abandons the frame
    jsr start_step_if_idle      ; <-- A HELD DIRECTION STARTS THE NEXT STEP
    jmp advance_animation
leaving:
    rts
```

and `interact_update` runs **after** `player_update` returns, from
`main_loop`.

**That placement cannot satisfy §5.** With a direction held,
`start_step_if_idle` begins the next step *inside* `player_update`, so by the
time `interact_update` runs `player_step` is non-zero again and a buffered
request could never resolve while the player is standing. Continuous movement
would swallow every buffered interaction.

**The only point that satisfies "at the movement-completion boundary before
another step begins" is between the `trans_pending` check and
`jsr start_step_if_idle`.** So `interact_update` moves from `main_loop` into
`player_update`, at that point.

### Why that is not a material movement change

| preserved | |
|---|---|
| `MOVE_PX_PER_FRAME` = 1, `MOVE_STEP_FRAMES` = 16 | untouched |
| step cancellation | none — nothing writes `player_step` or `player_off_*` |
| step shortening | none |
| directional input buffering | `player_buffer` and `start_step_if_idle` unchanged |
| movement lock | none introduced |
| `advance_step`, `trans_check`, `player_arrived` | unchanged |

**A transition still wins**, because the insertion is *after* the
`trans_pending` early-out: on a transition frame `player_update` returns at
`leaving` and no interaction is considered.

---

## 2. One byte, and why one is enough

**At the insertion point, `player_step == 0` means EITHER "stationary" OR
"the step just completed".** That single condition covers both cases the
contract distinguishes, so no separate arrival flag is needed —
`player_arrived` exists but is not required for this.

So the whole of the new state is **one pending flag**:

| | |
|---|---|
| `act_pending` | non-zero: one interaction request is outstanding |

§3 asks whether an existing safe state bit would do. **Examined and
rejected:** `act_result` is cleared at the top of every frame, so it cannot
hold anything across one; `act_flash`'s spare high bits would mix an
unrelated lifetime into a countdown and make both harder to reason about;
`player_buffer` belongs to directional input and holds `DIR_*`. **One byte,
as §8 prefers at most.**

| | |
|---|--:|
| current free | 548 |
| **after** | **547** |
| reservation margin | 36 → **35** |

---

## 3. State lifecycle

| event | effect on `act_pending` |
|---|---|
| **newly pressed A**, no B held, production population | **set** |
| a second press during the same step | **coalesces** — it is a flag, so no counting |
| **held** A | nothing; `pad1_new` is edge-triggered |
| `player_step == 0` at the insertion point | **consumed and cleared, before the attempt** |
| the attempt fails for any reason | **already cleared** — it expires on the attempt, not on success |
| B held + A (map selector) | **never set** |
| synthetic benchmark population | **never set** |
| initialization, scene load, population replacement | **cleared** by `interact_clear` |

**It cannot span two steps.** The flag is consumed at the completion boundary
*before* `start_step_if_idle` can begin another, so by the time a second step
exists the request is gone.

**Nothing about the target is captured at press time** — §6. The flag is one
bit of "somebody asked"; the tile, the identity, the terrain and the
reference are all resolved when the attempt executes.

---

## 4. Proposed execution order

```
    main_loop
      wait_frame
      handle_input              ; B held + A, B, SELECT, START
      player_update
        advance_step            ; the step may COMPLETE here
        trans_check             ; only on an arrival frame
        (trans_pending -> return; no interaction)
        interact_update         ; <-- MOVED HERE
          flash_tick
          clear the four published bytes
          newly pressed A, not B held, production population -> set pending
          player_step == 0 and pending -> consume, resolve, publish
        start_step_if_idle      ; continuous movement, unchanged
        advance_animation
      npc_tick, ent_update_all, camera_update, stream_update
```

---

## 5. Two behavioural consequences, stated plainly

### Continuous movement is NOT interrupted

§5 permits a resolved interaction to "take priority over beginning the next
movement step on that frame". **I propose not to take it.** Not taking it
preserves uninterrupted continuous movement unconditionally and introduces no
hitch; and when the target is a solid NPC, `start_step_if_idle`'s own
collision check refuses the step anyway, so the player stops for the reason
they already would. Taking priority would cost a one-frame stall on every
successful interaction while walking.

### Simultaneous direction and A resolves against the PRE-STEP facing

Because `interact_update` now runs before `start_step_if_idle`, a player who
presses A and a new direction on the same frame interacts with **what they
were already facing**, and then begins moving in the new direction.

**This supersedes an accepted M1-D.4 expectation.** `test_simultaneous_
direction_and_a_suppresses_the_interaction` asserts that such a press
publishes nothing — true under the discard design, false under the Executive's
buffered one. §10 requires it to be updated rather than quietly deleted, and
`test_a_press_during_a_step_is_dropped` likewise becomes
"...is buffered and resolves on arrival".

---

## 6. Expected cost

| | estimate |
|---|--:|
| creating a request | a few cycles on top of the existing press check |
| consuming one | the same path a stationary dispatch already takes |
| ordinary frame overhead | **unchanged**, ~55 cycles |

**These are estimates and the report will carry measurements.** My estimates
have come in low three times running — the collision query (estimated ≤350,
measured 435) and the dispatch frame (estimated 225–315, measured 646) — so
§9's measurement list is the figure of record, not this table.

**§9's correction is carried into this assignment:** dispatch and streaming
are **not** mutually exclusive, which M1-D.4's report wrongly claimed and the
final review rejected. Buffered resolution lands on the movement-completion
frame — exactly the frame that also carries camera movement and streaming —
so the coincidence is now the *normal* case rather than a constructed one.
