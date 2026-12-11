# M1-D.4 — interaction dispatch: report

Assignment 012, implemented against the architecture approval at `8ddfc56`.
**What was built:** a reusable interaction-dispatch mechanism. The player
stands next to a map-authored NPC, faces it, presses A, and the NPC's
authored interaction reference is published for a future gameplay system to
read.

**Nothing interprets the reference.** No dialogue, scripts, shops, quests,
cutscenes or event machinery — all excluded by §15.

The living description is `docs/architecture/INTERACTION.md`; the approved
proposal is `M1D4_INVESTIGATION.md`.

---

## 1. Four things already existed, which is why this is small

| the assignment asks for | what it already had |
|---|---|
| a newly-pressed button, not held | `pad1_new`, computed in the NMI by `input_poll` |
| a diagnostic modifier idiom | **`B held + SELECT`**, shipped since 009 |
| reference resolution with no new cache | `npc_field`, given an authored identity |
| visible feedback, no text or sound | `ppu_mask` colour emphasis, published by the NMI |

**So the feature is: compute one adjacent tile, scan eight slots, read one ROM
byte, publish four.** `src/world/interact.s` is the whole of it.

---

## 2. The controller contract

| button | production ROM |
|---|---|
| **A** | **interact** |
| **B held + A** | cycle the map — the diagnostic selector |
| B | cycle the region |
| SELECT | benchmark population |
| B held + SELECT | vblank timing band |
| START | reset counters |

**The objection to `B held + A` dissolves on inspection.** Pressing B first
fires B's own new-press and advances the region — but `handle_input`'s A path
writes `demo_region = 0`, so **the map change erases the side effect of the
modifier**. Pressing both on the same frame avoids it entirely, because the A
path returns before reaching B's handler. **Both orders are qualified.**

**About seventy call sites moved**, and the gesture now has **one definition
per language**: `support.WorldSession.cycle_map()`,
`maplib.world_map_select_mask()`, `H.selectMap()`. Nothing spells it out
again.

**The M0 diagnostic ROM is untouched** — its A is still the menu button, so
`tools/measure_timing.py` and the `qualify_diag` / `qualify_save` /
`qualify_session` harnesses keep pressing A alone. §1 required that.

---

## 3. Measured cost — and my estimate was low for the third time

| | cycles |
|---|--:|
| **ordinary non-interaction frame** | **55** (max 70) |
| while a flash is counting down, no dispatch | 63 |
| **a dispatch frame** | **646** |
| **NMI, flash running vs not** | **−0.1 — zero** |

**I estimated 225–315 at the checkpoint and measured 646.** That is more than
double, and it is the third time this arithmetic has come in under the
measurement: I estimated a 250–350 ceiling for the collision query and
measured 435. **The estimates in an investigation document should be read as
the lower bound of a range whose top I have repeatedly failed to guess.**

**The NMI figure is a measurement, not an assertion.** The flash works by
ORing `PPUMASK_EMPH_G` into the `ppu_mask` **shadow**, which the NMI already
published — so the interrupt does no extra work, there is no main-thread /
interrupt race to prevent because the main thread is the only writer of both
`act_flash` and `ppu_mask`, and **`src/runtime/frame.s`, which is shared with
the diagnostic ROM, needed no change at all.**

### WITHDRAWN: "a dispatch frame cannot be the binding frame"

**An earlier version of this report claimed dispatch and streaming are
mutually exclusive** — dispatch needs a standing player, standing means no
scrolling, no scrolling means no streaming. **The architect rejected that and
was right.** Assignment 012's final review §1.

**The ordering makes the coincidence reachable:**

```
    player_update
      advance_step        -> the step COMPLETES: player_step = 0
      start_step_if_idle  -> d-pad RELEASED, so no new step starts and
                             player_step STAYS zero
    interact_update       -> player_step == 0, so A dispatches
    camera_update         -> follows the player's NEW metatile: camera MOVES
    stream_update         -> may cross a boundary: it STREAMS
```

A player who releases the d-pad and presses A on the frame a step completes
gets all of it. **Standing-player eligibility proves nothing about scrolling
on a movement-completion frame**, and inferring it from `player_step` alone
was the error.

### Measured, with complete-frame accounting

`tools/measure_interact_coincidence.py`, every cycle charged including the
NMI. **Instrumented and labelled as such**: the d-pad release is timed
against the ROM's own `player_step`, which no human can do reliably. It
writes no emulated memory and injects no state — it only chooses which frames
to press buttons on.

| condition | worst complete-frame idle | margin vs 4,500 |
|---|--:|--:|
| **dispatch on a movement-completion frame** | **22,156** | **+17,656** |
| **dispatch + camera movement** | **8,319** | **+3,819** |
| **dispatch + COLUMN streaming** | **8,319** | **+3,819** |
| completion + camera + ROW streaming, no dispatch | **5,386** | **+886** |
| completion + camera + COLUMN streaming, no dispatch | 7,180 | +2,680 |
| **worst frame measured in this harness** | **5,386** | **+886** |

**Zero frames overran. Zero missed deadlines.**

**The dispatch frame is not the worst frame**, which is the opposite of what I
expected: a dispatch landing on a column crossing left **8,319** cycles, while
a row crossing with no dispatch left **5,386**. Row streaming costs
substantially more than a dispatch does.

### Dispatch + ROW streaming: why it was not sampled

A row crossing needs **vertical** camera movement, so it needs the player
approaching an NPC **vertically** with the camera in its vertical scroll
zone. The overworld's reachable NPCs do not offer that combination:

| NPC | why not |
|---|---|
| `o0` (2,2), `o2` (13,2) | row 2 — the camera is **clamped at the top**, so a vertical approach moves it not at all |
| `o1` (3,27) | row 27 — **clamped at the bottom** |
| `o4` (8,20) | mid-map, so the camera *would* scroll — but it is a **`pace_h` NPC and steps aside** before the player arrives |
| `o3` (29,14), `o5` (28,3) | **unreachable** — no adjacent tile the player can stand on |

**That is a content fact, not an architectural one**, and the distinction
matters: the engine permits the combination, the authored demonstration does
not contain a stationary NPC away from the map's vertical edges. A map that
authored one would produce it.

**The engine permits the combination; the authored content does not contain
it.** That is a demonstrated reason, and it is a *content* reason rather than
an architectural one — which is the distinction the review asked me not to
blur.

**I am not going to publish the arithmetic as a measurement.** Subtracting a
646-cycle dispatch from the 5,386-cycle row-streaming frame would suggest
about +240, but a dispatch frame and that particular row-crossing frame were
never the same frame, and M1-D.3 recorded what happens when a cost measured on
one build is subtracted from an absolute measured on another.

**And the search did not intensify as far as I first implied.** Raising
`--attempts` from 200 to 800 produced **byte-identical counts** — 32 measured
frames either way. The knob saturates after one pass, because the player ends
each approach standing against its target and the re-approach does not
recover. **So the 800-attempt run is not more evidence than the 200-attempt
one**, and the unsampled row-streaming dispatch rests on the content
argument above, not on an exhaustive search.

### Complete-frame accounting, production maps

| | worst idle | overruns | unaccounted |
|---|--:|--:|--:|
| overworld, 6 authored NPCs | **5,269** (17.7%) | **0** | **0** |
| village, 5 authored NPCs | 20,447 (68.7%) | 0 | 0 |

**+769 against the 4,500-cycle production target.** Against the M1-D.3 build
the worst condition moved 5,336 → 5,269, i.e. **−67 cycles**, which is the
per-frame overhead; none of `frame_budget`'s scripted conditions presses A,
so none of them pays the 646.

**Contracts held:** production 4,500; synthetic 3,750 (eight-active /
three-rendered) and 4,500 (two-NPC); zero missed deadlines;
`Q_BUDGET_WORLD` 84 — the dispatch path queues no VRAM at all.

---

## 4. Resources — measured from the linker, not projected

| | |
|---|--:|
| `act_result`, `act_def`, `act_id`, `act_map` | 4 |
| `act_flash` | 1 |
| **total** | **5** |
| BSS before / after | 561 / **566** |
| **internal RAM free** | **548** |
| **reservation margin** | **36 bytes** — held |
| new per-entity bytes | **0** |

Exactly the five projected. Addresses `$049C`–`$04A0`, contiguous, in **BSS**
— not zero page, where the NPC block in `ram_world.s` lives and where M1-D.3's
counters first landed by accident.

**These are the interface, not a cache.** A future gameplay system reads them,
and the production ROM has **no text renderer**, so a figure a test must see
has to be a named variable the Mesen symbol profile exports. The eight-slot
capacity is untouched and nothing scales with `ENT_MAX`.

---

## 5. A new event, not a standing request

`interact_update` **clears all four bytes at the top of every frame** and sets
them only on the frame a press resolves. A non-zero `act_result` therefore
always means "an interaction event happened **this frame**", and there is no
retained request for a later frame to misread — which is what §6 asked for in
preference to event machinery.

**A reader must sample every frame**, and that is the sharpest edge in the
design. Recorded in §8 below: the Mesen harness got it wrong first and
reported every dispatch as nothing.

`act_map` is published alongside the identity because **an authored identity
is map-local and means nothing without its map** — M1-D.2 lost a day to a test
that compared one across a transition. Everything is cleared at
initialization, at every `load_scene`, and on population replacement.

---

## 6. Two independent guards against synthetic entities

**A benchmark entity stores its SLOT INDEX in `ent_def`** (`entity.s:261`), so
a fixture in slot 3 would otherwise resolve authored record 3 of whatever map
is loaded — an unrelated NPC with an unrelated reference.

1. `interact_update` refuses unless **`ent_state == 0`**, the production
   population.
2. `interact_pick` bounds **`ent_def < map_npc_count`** regardless.

They catch different things, and §4 asked for both.

---

## 7. o3 IS UNREACHABLE — an approved decision that could not be carried out

§5 approved "changing overworld NPC o3 to `interact: 0`". **o3 sits at (29,14)
and has no reachable adjacent tile at all** — the overworld's reachable region
is 338 of its 681 walkable metatiles, and o3 is outside it. So is **o5 at
(28,3)**.

**Two of the six overworld NPCs can never be met by the player.** Putting the
demonstration's only no-reference NPC on one of them would have made §11's
"an NPC without an interaction reference" permanently undemonstrable.

**The zero reference is on `o2` at (13,2) instead** — reachable, stationary in
the sense that matters (it animates in place), and the nearest equivalent.
`o3` keeps its original 33. Reported rather than silently substituted, and
the authored record says why.

**That two authored NPCs are unreachable is itself worth recording.** It is
pre-existing, it is not a defect of this milestone, and nothing depends on
them.

---

## 8. Verification

| | |
|---|--:|
| `EmulatedInteractionDispatch` | **19 tests** |
| authentic Mesen, all items | **36 items, 1,716 checks, 0 failed** |
| — `world-interact` | 61 checks |
| — `world-collision` / `world-npcs` / `world-entities` | 78 / 262 / 144 |
| `HostNpcItineraryCopies` | 4, now covering three generated copies |

### The full Mesen run caught three regressions the targeted runs missed

**`world-interact` passed from its first clean run.** What broke was
everything *else* that selects a map, because `H.selectMap()` is shared — and
only the full qualification exercises all of it.

| item | what my helper did to it |
|---|---|
| `world-timing` | measured **exactly double** the bytes a scene load writes: the helper pressed B (region reload) and then A (map load) |
| `world-stress` | **exhausted its frame budget** — the helper was far slower than the single press it replaced |
| `world-entities` | SELECT stopped cycling populations: **1 discovered instead of 10** |

**The third was the instructive one.** `input_poll` runs in the NMI, which is
**off during a forced-blank scene load**, so `pad1` keeps the stale `A|B`
value across it. `H.press` waits only for `pad1` to become **non-zero** — so
the next press saw the stale value, believed it had been observed, and
released before the ROM ever received a SELECT edge. The population never
cycled, and the harness reported one population where there are ten.

Both fixes are in `H.selectMap`: **press both buttons on the same frame**, so
`handle_input`'s A path returns before B's handler and there is exactly one
scene load with no region churn; and **wait for `pad1` to read clear** before
handing back, so no stale value can be mistaken for the next press.

`world-entities` is now richer than before — **144 checks against 17** —
because it had been aborting early on that bug rather than reporting it.

### The negative controls earned their keep — twice

Four controls, one per rule. **Two of them initially PASSED**, which is the
entire reason for running them.

| control | removes | now fails |
|---|---|---|
| `break_act_held.py` | `pad1_new` → `pad1` | held-button suppression |
| `break_act_standing.py` | the `player_step == 0` gate | mid-step drop |
| `break_act_benchmark_guard.py` | the `ent_state` gate | benchmark isolation |
| `break_act_scene_isolation.py` | `interact_clear` in `load_scene` | scene isolation |

**`break_act_standing` passed because the test was vacuous.** It stepped
*away* from a solid NPC and pressed A mid-step — but mid-step the target is
the tile the player is moving *into*, and collision guarantees that tile is
free. There was nothing to dispatch with or without the guard. The test now
steps **onto a non-solid NPC**, which does not block, so the tile ahead
genuinely holds an interactable NPC.

**`break_act_benchmark_guard` passed twice, for two different reasons.**
First, the test pressed A in four directions from the spawn, and **no
benchmark layout places an entity adjacent to the spawn** — `ent_def_crowd`
deliberately skips offset 0. Then, once it walked up to a fixture, it picked
one standing **inside a village wall** at (5,5): `ent_set_state` clamps a
fixture to the map but does not require walkable terrain, so
`player_can_enter` refused the target before the `ent_state` gate was ever
consulted. The test now requires both tiles to be open terrain and tries
several benchmark states.

### Four defects of mine, all in test and harness code

1. **The Mesen harness burned the publishing frame.** `H.hold("a", 1)`
   consumed the one frame `act_result` is set, so every dispatch read as
   nothing — while the emulated tests, which read after each single-frame
   step, passed. **When the two disagree about a dispatch, suspect the
   sampling.**
2. **A non-solid NPC cannot be faced by bumping it.** The step succeeds, the
   player walks onto it, and A targets the tile beyond. Bumping works only
   because a *solid* NPC refuses.
3. **Two walkers overshot** by holding a direction until the target appeared;
   a held direction starts the next step in the same frame the current one
   completes. One left a measurement two tiles away facing a roof, reporting
   a dispatch that could not happen.
4. **A `def` field initialised to 0** in the Lua harness could coincidentally
   match authored identity 0 on a frame that published nothing. It starts at
   `ENT_FREE` now.

### One pre-existing finding, surfaced by the harness change

> **THIS PARAGRAPH IS WRONG AND IS KEPT FOR THE RECORD. Corrected by
> Assignment 013 §3; the measurements are in `M1D5_DEFERRED_ITEMS.md` §2.**
> Rendering was **off**, not enabled, and `load_scene` does **not** write dark
> palettes — palette RAM holds the real full-brightness values throughout,
> because a diagnostic selection never fades and `fade_colour` at level 0 is
> the identity. The screen is black for **27 frames of deliberate forced
> blank**, which is what filling both physical nametables costs. `demo_redraw`
> reads zero for all of them because it is cleared at the *top* of
> `load_scene`: **it indicates a REQUESTED redraw, not a completed scene.**
> The `$1C` in the captured evidence came from the `ppu_mask` **shadow**.
> The register is written one vblank later, **inside `frame_begin`, inside
> `load_scene`**, so the window is sub-frame — and `frame_begin` makes that
> write **DIRECTLY on the main thread**, not through the NMI. The NMI
> publishes `ppu_mask` on every subsequent frame.
> **The shadow alone is never proof that a frame has rendered.** An
> observation defect, not a renderer defect.

**There is a window after a map selection with rendering enabled,
`demo_redraw` zero, `fade_level` zero and a FULLY BLACK screen** —
`load_scene` writes dark palettes and the real ones have not been applied yet.
Reproduced with `interact_update` stubbed out, so it is **not** caused by this
milestone; the harness simply never sampled that frame before `H.selectMap()`
changed its timing.

`qualify_world_npcs.lua` now **asserts the scene becomes visible** before it
starts counting flat frames, rather than skipping early frames — a guard that
merely ignored them could hide a renderer that never came back.

---

## 8a. Qualification

| | |
|---|--:|
| `make test-parallel` | **724 / 724 passed**, 0 failed, 0 errored, **0 skipped**, 1,159 s |
| inventory reconciliation | 724 discovered; **0 missing, 0 duplicated, 0 unexpected** |
| expected failures / unexpected successes | 0 / 0 |
| build artifacts during the run | ROM SHA-256 **identical before and after** |
| authentic Mesen, all items | **36 items, 1,716 checks, 0 items failed** |
| determinism, production ROM | byte-identical on a complete second build |
| determinism, diagnostic ROM | byte-identical |
| **production ROM** | `23241ee9a73d302c9791f65ba0a4964ea01fd2e7213406c393727c37b1616ead` |

**Preserved historical artifacts**, untouched and not regenerated: the M1-D.1
production ROM `97597124…`, the M1-D.2 ROM `3785232d…`, the M1-D.3 ROM
`2f493433…`, `release-demo/jrpg-engine-demo.nes` (`56bb22b5…`),
`release/m0-diagnostics.nes` (`9f095733…`), `evidence/owner-validation/` and
the committed evidence tree.

---

## 9. Limitations

1. **Nothing interprets a reference.** `act_id` is published and unused.
2. **A mid-step press is dropped, not buffered.** Deliberate, approved, and a
   real responsiveness choice: pressing A during a step does nothing.
3. **No automatic NPC facing change.** An NPC does not turn toward the
   player; §9 requires separate approval and `ent_dir` is load bearing for
   collision reservations.
4. **The known `ENT_BEH_ANIM` limitation stands** — a stationary `anim` NPC
   animates with walking frames because no idle artwork exists
   (`M1D3_CLOSURE.md` §2). Untouched, as §15 requires.
5. **Two overworld NPCs are unreachable** — §7. Pre-existing.
6. **o3 could not take the approved change** — §7.
7. **The one-frame publication demands per-frame sampling.** Any future
   consumer that polls less often will miss dispatches.
8. **Sampled, not exhaustive.** M1-D.0's fourth acceptance condition applies.
9. **Nothing is physically verified.** Every claim is host- or
   emulation-verified.
