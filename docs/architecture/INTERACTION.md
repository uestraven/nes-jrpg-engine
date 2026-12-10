# Interaction dispatch

The player faces an NPC, presses A, and the NPC's authored interaction
reference is published for a future gameplay system to read. This is the
living description of the M1-D.4 implementation; the approved proposal is
`docs/milestones/M1D4_INVESTIGATION.md` and the measurements are in
`M1D4_REPORT.md`.

**Nothing interprets the reference.** This milestone delivers resolution and
publication, and deliberately not dialogue, scripts, shops, quests, cutscenes
or any event interpreter.

Read with `ENTITY_COLLISION.md` for the occupancy rules it shares a frame
with, `NPC_MANAGEMENT.md` for where authored identities come from, and
`MAP_TRANSITIONS.md` for the scene lifecycle it must not survive.

---

## 1. The controller contract

| button | production ROM |
|---|---|
| **A** | **interact** |
| **B held + A** | cycle the map — the diagnostic selector |
| B | cycle the region |
| SELECT | cycle the benchmark population |
| B held + SELECT | toggle the vblank timing band |
| START | reset the diagnostic counters |

**A was the map selector before M1-D.4.** It moved to `B held + A`, which is
the gesture shape `B held + SELECT` already established: B is a press-action,
so holding it does nothing on its own.

**Pressing B first does advance the region — a real, retained side effect of
the sequential gesture.** It is harmless *for the map selector*, because the
map change resets `demo_region` to zero, so the region advance is erased by
the action that modified it. **It is not harmless in general:** a sequential
`B` then `A` costs a **second scene load**, and that broke two Mesen items
until `H.selectMap()` was changed to press both on the same frame — see
§10. Pressing both together avoids the region cycle entirely, because
`handle_input` tests A first and returns without reaching B's handler.

**Both orders are qualified**, and `cycle_map_sequential()` exists to keep
the sequential one tested.

**A diagnostic gesture never dispatches an interaction.** `interact_update`
refuses outright when B is held.

**The M0 diagnostic ROM is untouched.** Its A is still the menu button.

**One definition each, in two languages**, because there were about seventy
call sites: `support.WorldSession.cycle_map()` for Python tests,
`maplib.world_map_select_mask()` for measurement tools, and `H.selectMap()`
for Lua harnesses.

---

## 2. Edge-triggered, by construction

`interact_update` reads **`pad1_new`**, which `input_poll` computes in the NMI
as `pad1 ^ pad1_prev & pad1`. So **one deliberate press produces at most one
dispatch**, with no debounce state, no repeat timer and nothing to get out of
step. Holding A for a thousand frames dispatches once.

---

## 3. Where it runs in the frame

**Inside `player_update`, at the movement-completion boundary** — M1-D.4-A
moved it there and the placement is the whole of buffered interaction.

```
    wait_frame
    handle_input          ; B held + A, B, SELECT, START
    player_update
      advance_step        ; the step may COMPLETE here
      trans_check         ; only on an arrival frame
      (trans_pending -> return; no interaction)
      interact_update     ; <-- HERE: after the metatile is committed,
                          ;     BEFORE continuous movement begins another
      start_step_if_idle
      advance_animation
    npc_tick
    ent_update_all
    camera_update
    stream_update
```

That one placement settles three requirements at once:

* **A pending transition always wins.** The frame is abandoned before an
  interaction is considered, so one can never dispatch across a scene change.
* **The player's logical metatile is current**, because `advance_step` has run
  and committed it if the step completed.
* **No step is cancelled and no partial step created.** Nothing in the
  dispatch path writes `player_step`, `player_off_*` or any `ent_*` field.

**A simultaneous direction and A suppresses the interaction**, because
`player_update` ran first and `player_step` is no longer zero — see §4.

**From `main_loop` -- where this used to be called -- buffering was
impossible.** With a direction held, `start_step_if_idle` had already begun
the next step by the time it ran, so `player_step` was non-zero again and a
buffered request could never be attempted. Continuous movement swallowed
every one.

**But a STANDING player is not a still world.** A step can *complete* inside
`player_update`; with the d-pad released `start_step_if_idle` starts no new
one, so `player_step` is zero when `interact_update` runs — and
`camera_update` and `stream_update` then run **afterwards**, following the
metatile the step just committed. **So a dispatch can share a frame with
camera movement and with terrain streaming**, and it is reachable by
releasing the d-pad and pressing A as a step lands.

An earlier version of this page claimed the two were mutually exclusive.
They are not; `M1D4_REPORT.md` §3 has the measured headroom for each
coincidence.

---

## 4. Target selection

```
    target = player_mt + delta(player_dir)      ; cardinal, one metatile
```

**`player_dir`, not `player_move_dir`** — the opposite of what the collision
query reads, and deliberately. Collision needs the direction a step is
*travelling*, latched for its duration; interaction needs the direction the
player is *facing*, which is what the player sees and intends. Reading
`player_move_dir` would let a player interact with something behind them at
the end of a step.

**`player_try_step` assigns `player_dir` before any check**, so a player who
walked into a wall or an NPC is still facing it. Bumping into a solid NPC is
how a player comes to face one.

| rule | |
|---|---|
| **One cardinal metatile** | no diagonals, no range, no pixel targeting |
| **No same-tile interaction** | the tile underfoot is never a target, so standing on a non-solid NPC targets the tile ahead |
| **Map bounds** | the target must be inside the map |
| **Terrain** | checked explicitly through `player_can_enter`, the same contract the player's own movement uses. **A bounds check alone would not prevent interacting through a wall** |
| **The player must be standing to RESOLVE** | `player_step == 0`. A mid-step press is **buffered**, not dropped — §11 |

---

## 5. Eligibility and identity

The whole eight-slot table is scanned. **Never `ent_count`** — that is a
population count, and a prefix bound skips every occupied slot above a hole.

A slot is eligible when:

* **`ENT_F_ACTIVE` is set.** An inactive slot is never a target.
* **`ent_def` is a valid authored identity**, i.e. below `map_npc_count`.
* **its logical metatile equals the target.** A mover occupies its source for
  all sixteen frames of its step, so it stays interactable there until the
  step completes — and **its reserved destination is not interactable**,
  because nothing is standing there yet.

**`ENT_F_SOLID` is not consulted.** Solidity and interactability are
independent: the village's non-solid cat is interactable from an adjacent
tile.

**Ties break to the lowest authored identity.** Two eligible NPCs can share a
tile, because collision only stops two *solid* entities from doing so.
Authored identity is stable across deactivation and slot reuse, so the same
press picks the same NPC on a later visit; a lowest-slot rule would not.
**Sprite composition order is never consulted.**

### Synthetic populations are not authored content

A benchmark entity stores its **slot index** in `ent_def`, so a fixture in
slot 3 would otherwise resolve authored record 3 of whatever map is loaded —
an unrelated NPC with an unrelated reference.

**Two independent guards:** `interact_update` refuses outright unless
`ent_state` is 0 (the production population), and `interact_pick` bounds
`ent_def` against `map_npc_count` regardless.

---

## 6. References

Resolved from the authoritative authored record, with **no per-entity cache**:

```
    lda ent_def, x
    ldx #NPC_OFF_INTERACT
    jsr npc_field
```

This runs at most once per deliberate press, so a cache would buy nothing.

**Zero is the reserved no-interaction value.** The compiler defaults the field
to 0 when absent, and no authored NPC used 0 before M1-D.4 — so adopting it
cost nothing. A target with reference 0 is a **different outcome** from no
target at all.

**References are deliberately not unique.** The interior's `patron` and
`sweeper` both carry 6; the village `cat` and interior `innkeeper` both carry
5. Multiple NPCs may intentionally reference the same future handler.

---

## 7. The dispatch interface

| | |
|---|---|
| `act_result` | **0** no target · **1** target without an interaction · **2** resolved |
| `act_def` | authored identity, `ENT_FREE` when none |
| `act_id` | the interaction reference, 0 when none |
| `act_map` | `demo_map` **at the moment of dispatch** |

### A new event, not a standing request

**`interact_update` clears all four at the top of every frame** and sets them
only on the frame a press resolves. So a non-zero `act_result` always means
"an interaction event happened **this frame**", and there is no retained
request for a later frame to misread.

**That is a one-frame publication contract, and a reader has to sample every
frame.** A test that presses A and then looks will see zero. Both the
emulated tests and the Mesen harness learned this the hard way: the Lua
version first burned the publishing frame on its own button press and
reported every dispatch as nothing.

**`act_map` is what makes scene isolation enforceable.** An authored identity
is map-local and means nothing without the map it belongs to — M1-D.2 lost a
day to a test that compared one across a transition.

**No callback framework, event queue or interpreter**, and none is authorized.
A future dialogue system reads these four bytes.

### Cleared on

* initialization,
* every `load_scene` — so nothing survives a transition or a map selection,
* population replacement, because a synthetic entity's `ent_def` is a slot
  index rather than an authored identity.

---

## 8. Demonstration feedback

**A colour-emphasis flash, and explicitly demonstration-only.**

**This is not gameplay presentation and nothing should be built on it.** It
exists because this milestone has no consumer for an interaction reference
and the production ROM has no text renderer. It has no layering rules, and it
deliberately shares its mechanism with an engineering instrument — the vblank
timing band owns red emphasis, this owns green. When something *interprets* a
reference, the flash has no reason to exist. Recorded in
`M1D5_DEFERRED_ITEMS.md` §3.

| outcome | flash |
|---|---|
| no target | **nothing** |
| target without a reference | **6** rendered frames |
| resolved reference | **18** rendered frames |

**It works through the `ppu_mask` shadow, not the register.** The main thread
ORs `PPUMASK_EMPH_G` into `ppu_mask`; the NMI publishes `ppu_mask` to $2001
exactly as it already did. So:

* **PPUMASK publication stays under the interrupt's existing ownership**, and
  the forced-blank rules are untouched;
* **there is no main-thread/interrupt race to prevent**, because the main
  thread is the only writer of both `act_flash` and `ppu_mask`;
* **the NMI costs nothing extra**;
* **`src/runtime/frame.s`, which is shared with the diagnostic ROM, needed no
  change at all.**

**Green, not red.** The vblank timing band owns `PPUMASK_EMPH_R` and its
behaviour is preserved untouched, so the two instruments stay
distinguishable.

**Exactly one bit is ever touched**, so restoration is exact: background and
sprite enables, the left-column bits, greyscale and the band's red emphasis
all pass through. The base mask is never permanently modified.

**Cancelled on every scene load**, and its bit removed from `ppu_mask`
explicitly — `ppu_render_on` rewrites the mask wholesale, so a countdown
crossing a load would otherwise be counting a bit that is no longer set.

---

## 9. What this is not

* **No dialogue rendering, scripts, shops, chests, quests, cutscenes, event
  scripting, combat or persistent NPC state.**
* **No automatic NPC facing change.** An NPC does not turn to face the
  player; that needs separate approval, and `ent_dir` is load bearing for
  collision reservations.
* **No new animation behaviour.** The known limitation that `ENT_BEH_ANIM`
  animates a stationary NPC with walking frames stands untouched —
  `M1D3_CLOSURE.md` §2.
* **No text renderer, sound driver or new artwork** was added for the
  demonstration.
* **No per-entity cache**, no event machinery, no general engine
  optimization.

---

## 10. The shared map-selector helper, and the trap in it

`H.selectMap()` must stay **as cheap as the single press it replaced** and
must leave `pad1` **reading clear**. Its first version pressed B, waited for
the region reload, then pulsed A — and broke three Mesen items that had
passed for milestones:

| item | what happened |
|---|---|
| `world-timing` | measured **exactly double** the bytes a scene load writes — two loads instead of one |
| `world-stress` | **exhausted its frame budget** |
| `world-entities` | discovered **one** benchmark population instead of ten |

**The third is the one to remember.** `input_poll` runs in the NMI, which is
**off during a forced-blank scene load**, so `pad1` keeps its stale value
across it. `H.press` waits only for `pad1` to become **non-zero** — so the
next press saw the stale value, believed it had been observed, and released
before the ROM ever received a SELECT edge.

---

## 11. Buffered interaction

**A press during a step is held, not lost.** The Executive approved this in
assignment 012-A; the former discard behaviour is superseded.

| | |
|---|---|
| press while **standing** | resolves on that frame |
| press **during a step** | records **one** pending request, attempted at the arrival boundary |
| several presses in one step | **coalesce** — `act_pending` is a flag, not a count |
| **holding** A | one request; `pad1_new` is edge-triggered |
| the attempt | **expires the request whatever the outcome** |
| across two steps | **impossible** — consumed before `start_step_if_idle` can begin another |

**One byte of state, and nothing about the target in it.** §6 forbids
capturing a slot or a reference at press time; the tile, identity, terrain
and reference are resolved when the attempt runs, against the metatile
`advance_step` has just committed — never the source tile and never a
speculative destination.

**Resolution uses the facing at ARRIVAL.** With a direction held that is the
direction of travel, which is what a player walking up to an NPC expects.

**Continuous movement is not interrupted.** A resolved interaction does not
suppress the next step: §5 permits that priority and does not require it, and
declining it keeps movement uninterrupted. A solid NPC stops the player via
collision anyway.

**Cleared on** initialization, every scene load, and population replacement.
A diagnostic gesture (`B held + A`) and a synthetic benchmark population
create **no request at all**, not merely a suppressed attempt.
