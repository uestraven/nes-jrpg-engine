# M1-D.4 — interaction dispatch: pre-implementation investigation

Assignment 012 §3. **This is the architectural investigation checkpoint**:
the input contract, target selection, moving-NPC eligibility, reference
resolution, dispatch interface, persistent RAM, expected costs and diagnostic
compatibility — reported before any substantial implementation.

Baseline `f8d7ad1`, branch `m1d-interaction-dispatch`. M1-D.3 closure is
`M1D3_CLOSURE.md`.

---

## 1. What already exists, and therefore need not be built

Four things the assignment asks about are already in place, which is most of
why this can be small.

| need | already there |
|---|---|
| **New-press detection** | `input_poll` computes `pad1_new = pad1 ^ pad1_prev & pad1` in the NMI, every frame. §4's "newly pressed rather than held" is free |
| **A diagnostic modifier idiom** | **`B held + SELECT`** already toggles the vblank band. A held modifier over a press-action is the shipped convention, not a new invention |
| **ROM field lookup by authored identity** | `npc_field` — A = authored index, X = field offset, returns the byte through `map_npc_ptr`. Resolving `interact` is one existing call |
| **A visible feedback channel** | `band_on` tints the screen via `PPUMASK_EMPH_R` **from the NMI**. An existing register path, no text renderer, no sound driver, no second OAM path |

**So the whole feature is: compute one adjacent tile, scan eight slots, read
one ROM byte, publish four bytes.**

---

## 2. Input contract — and the A-button conflict, measured

### The conflict

`handle_input` in `src/world/demo.s` currently binds, all on **new** presses:

| button | production ROM action |
|---|---|
| **A** | **cycle `demo_map`** — the map selector |
| B | cycle `demo_region` |
| SELECT | cycle the benchmark population |
| **B held + SELECT** | toggle the vblank band |
| START | reset the diagnostic counters |

The D-pad is deliberately **not** read here; `player_update` reads it directly.

### What it would cost to free A

I counted the dependents rather than guessing:

| | call sites |
|---|--:|
| **A, world ROM (map cycling)** | **41** in `tests/test_emulated_world.py`, **17** across 9 world Lua harnesses, ~12 world measurement tools — **about 70** |
| B, world ROM (region cycling) | 2 Python, 4 Lua — **6** |
| A, **diagnostic** ROM (menu) | 10 — **unaffected either way**, different ROM |

### Proposal: A becomes interact; the map selector becomes `B held + A`

**Recommended.** It matches the shipped `B held + SELECT` idiom exactly, and
it removes no diagnostic capability — map, region, population and counter
reset all remain reachable.

**The obvious objection does not apply.** Pressing B to hold it fires B's own
new-press and advances the region — but `handle_input`'s A path already does
`lda #0 / sta demo_region`, so a map change resets the region to its first
one. **The side effect is erased by the action it modifies**, so `B held + A`
has no net cost. The existing `B held + SELECT` has the same shape without
that cancellation.

**The honest price is churn: about 70 call sites.** §4 says not to *silently*
remove benchmark or diagnostic coverage; this removes none, but it is a large
mechanical edit and I will not pretend otherwise. **Mitigation: give the
gesture ONE definition per language** — `support.select_map()` in Python and a
`selectMap()` helper in the Lua harness — so the next change touches two
places instead of seventy. That is the rule `maplib.bench_labels()` and
`HostRouteHelperSingleSource` already enforce elsewhere; three copies of a
route finder cost a day during M1-D.3.

### The alternative, if that churn is unwelcome

**Interaction on B, map selector left on A.** Six call sites instead of
seventy. The cost is that the engine's "talk" button is not the conventional
one, which matters for the eventual game and for owner playtesting. **I
recommend against it** but it is a one-line change of mind at this checkpoint
and a much larger one later.

### The contract itself

* **One deliberate press, at most one interaction.** `pad1_new` is already
  edge-triggered, so holding A dispatches exactly once by construction — no
  debounce state, no repeat timer.
* **Nothing is auto-repeated**, and no interaction is queued or buffered.
* **D-pad handling is untouched**, so movement input buffering is preserved.

---

## 3. Where it runs in the frame

`main_loop` today:

```
    wait_frame
    handle_input          ; A/B/SELECT/START on pad1_new; no D-pad
    player_update         ; advances the step, may set trans_pending
    (trans_pending -> abandon the rest of the frame)
    npc_tick
    ent_update_all
    camera_update
    stream_update
```

**Proposal: resolve and dispatch immediately after the `trans_pending`
early-out, before `npc_tick`.** Not inside `handle_input`.

That single placement answers §9's ordering question and §10's isolation
requirement together:

* **A transition wins.** If `player_update` set `trans_pending`, the frame is
  abandoned before the interaction is considered, so an interaction can never
  coexist with a transition or dispatch across one.
* **The player's logical tile is already current**, because `advance_step` has
  run and committed the metatile if the step completed.
* **No step is cancelled and no partial step is created**, because nothing in
  the dispatch path writes `player_step`, `player_off_*` or any `ent_*` field.
* **Directional input and A in the same frame both take effect**: the D-pad
  drives movement in `player_update`, the interaction resolves afterwards.

---

## 4. Target selection

```
    target = player_mt + delta(player_dir)      ; cardinal, one metatile
```

**`player_dir`, not `player_move_dir`.** This is the opposite of the collision
query's choice and deliberately so: collision needs the direction the step is
*travelling* (latched), whereas interaction needs the direction the player is
*facing* — which is what the player sees and intends. `player_try_step`
assigns `player_dir` before any check, so **a player who walked into a wall or
an NPC is still facing it** and can interact with it. That falls out of
M1-D.3's refusal path at no cost.

Per §5: cardinal only, one metatile, no diagonals, nothing through walls
(the target must be inside the map; `target_metatile`'s existing bounds logic
applies), no inactive NPCs, and **no dependence on OAM ordering or sprite
visibility** — the scan reads `ent_mt_*` and `ent_flags`, never OAM.

### Two eligibility decisions, which I am asking you to confirm

**(a) The player must be standing: `player_step == 0`.** Dispatching mid-step
would mean interacting from a tile the player is already leaving, and the
facing may differ from the travel direction. Refusing is the predictable
logical-tile semantics §5 prefers. **Consequence: an A press during a step is
dropped, not buffered.** That satisfies "one press, at most one interaction"
and keeps movement buffering untouched — but it is a real responsiveness
choice and the alternative is to buffer A like a direction.

**(b) A moving NPC is eligible at its SOURCE tile**, i.e. its `ent_mt_*`,
until its step completes. This reuses collision's rule exactly — a mover
occupies its source for all sixteen frames — so interaction and collision
agree about where an NPC *is*, and no new concept is introduced. A pacer
walking away is therefore interactable for up to sixteen frames after it
visually starts moving.

---

## 5. NPC eligibility, identity, and ties

**Solidity and interactability are independent**, as §6 requires. The scan
tests `ENT_F_ACTIVE` only; `ENT_F_SOLID` is not consulted. **The village's
non-solid cat is interactable while the player stands on the same tile as
it** — which is itself a useful demonstration case.

**Identity is `ent_def`, never the slot index.** `ent_def[slot]` is the
authored record index; the two diverge as soon as a slot is reused, and
M1-D.2's architecture review already caught one bug of that shape.

**Ties are possible and must be resolved.** Collision stops two *solid*
entities sharing a tile, but a non-solid NPC may share a tile with a solid one
— so the target tile can hold two eligible NPCs.

**Proposal: lowest authored identity (`ent_def`) wins**, scanning the whole
table and keeping the minimum. Not the lowest slot, and explicitly not
composition order. Authored identity is stable across deactivation and slot
reuse, so the same press yields the same NPC on a later visit; a slot-index
rule would not. Cost is one comparison per slot.

**The whole table is scanned, never `ent_count`.** A prefix bound skips every
occupied slot above a hole — `break_npc_prefix_bound` is the standing control
for that, and §13 asks for noncontiguous occupancy coverage.

---

## 6. Interaction references

**Resolved from the authoritative authored definition**, with no new cache:

```
    lda ent_def, x          ; authored identity of the chosen target
    ldx #NPC_OFF_INTERACT
    jsr npc_field           ; -> A = the interaction reference
```

§7 forbids another per-entity cache without a measured requirement, and there
is none: this runs at most once per deliberate press, not per frame.

### Zero remains the reserved "no interaction" value

| | |
|---|---|
| Authored range validated | 0..255 |
| Default when the field is absent | **0** |
| NPCs currently authoring 0 | **none** |

**So adopting 0 as "no interaction" costs nothing and breaks nothing.** The
field's own comment already calls it reserved.

**References are deliberately not unique**, and the authored data already
proves it: the interior's `patron` and `sweeper` both carry **6**, on the same
map, and the village `cat` and interior `innkeeper` both carry **5** across
maps. §7's "multiple NPCs may intentionally reference the same future handler"
is therefore already demonstrable with shipped content — §11's sharing case
needs no new authoring.

**One authoring gap:** no NPC authors 0, so §11's "an NPC without an
interaction reference" is **not** demonstrable today. I propose adding
`"interact": 0` to exactly one existing NPC rather than adding an NPC.

---

## 7. Dispatch interface

§8 wants three distinguishable outcomes and the context a future consumer
needs. **Proposal — four bytes, published once per frame:**

| | |
|---|---|
| `act_result` | **0** no target · **1** target without an interaction · **2** resolved interaction |
| `act_def` | authored identity of the target, `ENT_FREE` when none |
| `act_id` | the interaction reference, 0 when none |
| `act_map` | `demo_map` **at the moment of dispatch** |

**`act_map` is what makes §10 enforceable.** An authored identity means
nothing without the map it belongs to — M1-D.2 lost a day to a test that
compared a map-local identity across a transition. A consumer that checks
`act_map` cannot act on the previous map's NPC.

**`load_scene` clears all four**, beside the existing `sta trans_sup_valid` /
`sta entry_valid` clears, so no request or result survives a scene load. That
is the belt; the frame ordering in §3 is the braces.

**This is a published-state endpoint, not a callback framework.** No
registration, no table of handlers, no interpreter — §8 and §15 exclude all of
that, and §8 says a minimal verifiable endpoint is sufficient. A future
dialogue system reads these four bytes.

---

## 8. Persistent RAM

| | bytes |
|---|--:|
| `act_result`, `act_def`, `act_id`, `act_map` | **4** |
| feedback countdown (§9) | **1** |
| **total proposed** | **5** |
| current free | 553 |
| **after** | **548**, reservation margin **36** of 41 |

**Scratch would not do**, which §12 asks me to prefer. The result must be
readable by a test and by a Mesen script, and the production ROM has **no text
renderer** — a figure a test must see has to be a named variable the symbol
profile exports. These five bytes *are* the interface, not a cache of
something already stored.

Nothing is per-slot, so nothing scales with `ENT_MAX`, and the eight-slot
capacity is untouched.

---

## 9. Demonstration feedback — proposed, as §11 asks

**Reuse the existing colour-emphasis path.** `band_on` already tints the
screen via `PPUMASK_EMPH_R` **from inside the NMI**, which is the only place
allowed to write a PPU register while rendering.

**Proposal: one countdown byte that the NMI reads exactly as it reads
`band_on`**, flashing the screen for a few frames when a press resolves:

| outcome | signal |
|---|---|
| no target | **nothing** |
| target without an interaction | **short** flash |
| resolved interaction | **longer** flash |

No dialogue window, no text renderer, no sound driver, no new OAM path — all
four excluded by §11. It is unambiguous to an owner holding a controller, and
the emulated tests read `act_*` directly rather than the flash.

**It touches invariant 4 and must not.** The main thread sets a countdown in
RAM; the NMI alone writes `PPUMASK`. Same structure as `band_on`, which has
shipped since M0.

---

## 10. Expected cost

Per **deliberate press**, not per frame:

| | cycles, estimated |
|---|--:|
| target tile from `player_mt` + `player_dir` | ~25 |
| scan 8 slots, flags + two coordinate compares, keep min `ent_def` | ~120–180 |
| `npc_field` through window B | ~60–90 |
| publish four bytes | ~20 |
| **total** | **~225–315** |

**Frames that pay it: only those where A is newly pressed and the player is
standing.** A human presses A a few times per second at most, against 60
frames per second — so unlike collision, which is paid on every movement
decision, this is paid on a frame the player chose.

**These are estimates and I will measure them.** M1-D.3 taught me not to trust
this arithmetic: I estimated a 250–350-cycle ceiling for the collision query
and measured **435**. §12 requires measurement on actual dispatch frames and
on frames where interaction coincides with movement and streaming, and the
`measure_collision.py` harness already classifies frames that way.

**Contracts to hold:** production 4,500; synthetic 3,750 (eight-active /
three-rendered) and 4,500 (two-NPC); zero missed deadlines; `Q_BUDGET_WORLD`
84 — the dispatch path queues no VRAM at all.

---

## 11. Diagnostic compatibility

| | under the proposal |
|---|---|
| map selector | **`B held + A`** |
| region selector | B, unchanged |
| benchmark population | SELECT, unchanged |
| vblank band | `B held + SELECT`, unchanged |
| counter reset | START, unchanged |
| **diagnostic ROM menu** | **A, untouched** — different ROM, 10 call sites unaffected |

Nothing is removed. §4's "do not silently remove benchmark or diagnostic
coverage" is met by changing the gesture, not the capability — and by saying
plainly that ~70 call sites move.

---

## 12. What I am not proposing

Per §15: no dialogue rendering or scripts, no shops, chests, quests,
cutscenes, event scripting, combat or persistent NPC state; no character
artwork and **no dedicated idle animation** (the known limitation from
`M1D3_CLOSURE.md` §2 stands untouched); no advanced NPC behaviour, no bounded
activation work, no general engine optimization.

Also not proposed, though adjacent: **no automatic NPC facing change** when
interacted with. §9 requires that to be separately proposed and approved, and
I am not proposing it — an NPC turning to face the player is a presentation
decision, and `ent_dir` is load bearing for collision reservations.

---

## 13. Decisions I need from you

1. **The A-button arrangement.** `B held + A` for the map selector, at ~70
   call sites of churn plus one helper per language — or interaction on B at
   ~6 sites, keeping A as the selector. **I recommend `B held + A`.**
2. **Mid-step A presses: dropped, or buffered?** I propose **dropped**,
   requiring `player_step == 0`, for predictable logical-tile semantics.
3. **Tie-breaking by lowest authored identity**, not lowest slot. I recommend
   authored identity because it is stable across slot reuse.
4. **One existing NPC gains `"interact": 0`** so §11's "no interaction
   reference" case is demonstrable. I propose the overworld's `o3` rather than
   any village NPC, to keep the village's own cases intact.
5. **The feedback flash** — colour emphasis for a few frames, short versus
   long. Confirm this is acceptable as the §11 mechanism.

Nothing else in §4–§10 needs a decision to proceed.
