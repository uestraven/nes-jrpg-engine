# M1-D.4 handoff — interaction dispatch

For whoever picks this up next, human or agent. The report is
`M1D4_REPORT.md`; the living description is
`docs/architecture/INTERACTION.md`; the approved proposal is
`M1D4_INVESTIGATION.md`.

---

## 1. What changed

| file | what |
|---|---|
| `src/world/interact.s` | **new.** `interact_update`, `interact_clear`, target, pick, flash |
| `src/world/demo.s` | A → interact; map selector → `B held + A`; `interact_update` in the loop; `interact_clear` on load and population replacement |
| `src/world/world.inc` | the `ACT_*` constants and five globals |
| `src/world/ram_world.s` | five bytes, in **BSS** |
| `tests/support.py` | `cycle_map()`, `cycle_map_sequential()` |
| `tools/maplib.py` | `world_map_select_mask()` |
| `tools/container/harness/harness.lua` | `H.selectMap()` |
| `tools/container/harness/qualify_world_interact.lua` | **new.** Authentic Mesen item |
| `assets/world/maps/overworld.json` | `o2` gains `interact: 0` |
| ~70 call sites | moved onto the three helpers |

---

## 2. The four things most likely to bite you

### 2a. `act_result` is a ONE-FRAME publication

`interact_update` clears all four `act_*` bytes at the top of **every** frame
and sets them only on the frame a press resolves. **A reader must sample every
frame.** A test that presses A and then looks sees zero.

**The Mesen harness got this wrong first:** `H.hold("a", 1)` consumed the one
frame the result is set, and every dispatch read as nothing while the emulated
tests passed. **When the two disagree about a dispatch, suspect the
sampling, not the ROM.**

### 2b. Interaction reads `player_dir`; collision reads `player_move_dir`

Not an inconsistency. Collision needs the direction a step is **travelling**,
latched for its duration. Interaction needs the direction the player is
**facing**, which is what they see and intend. Swapping either is a defect.

### 2c. A synthetic entity's `ent_def` is its SLOT INDEX

Anything resolving an authored record from `ent_def` must gate on
`ent_state == 0` **and** bound the index against `map_npc_count`. Both, for
different reasons. Without the gate a fixture in slot 3 resolves authored
record 3 of whatever map is loaded.

### 2d. A non-solid NPC cannot be faced by bumping it

The step succeeds and the player walks **onto** it, targeting the tile beyond.
Bumping only turns the player because a *solid* NPC refuses. To face a
non-solid NPC, arrive at the adjacent tile travelling toward it.

---

## 3. Measured figures

| | cycles |
|---|--:|
| ordinary non-interaction frame | **55** (max 70) |
| flash counting down, no dispatch | 63 |
| **a dispatch frame** | **646** |
| NMI, flash running vs not | **−0.1 — zero** |

**646 against an estimated 225–315.** Third time the estimate came in low
(collision: estimated ≤350, measured 435). Treat investigation estimates as a
floor.

**A dispatch frame cannot be the binding frame:** dispatch needs a standing
player, standing means no scrolling, no scrolling means no row streaming — and
the binding frame is a row-streaming frame with the player mid-step.

| production, complete-frame | worst idle | overruns |
|---|--:|--:|
| overworld, 6 NPCs | **5,269** (+769 vs 4,500) | 0 |
| village, 5 NPCs | 20,447 | 0 |

| | |
|---|--:|
| internal RAM free | **548** |
| reservation margin | **36 bytes** — held |
| new per-entity bytes | **0** |

**Qualification:** `make test-parallel` **724/724**, 0 failed, 0 errored,
0 skipped, inventory fully reconciled, ROM hash identical before and after.
Authentic Mesen **36 items, 1,716 checks, 0 failed**. Both ROMs
byte-identical. Production ROM
`23241ee9a73d302c9791f65ba0a4964ea01fd2e7213406c393727c37b1616ead`.

---

## 4. Negative controls

Apply with `tools/isolated_build.sh <rev> <worktree> tools/break_act_*.py`.

| control | must fail |
|---|---|
| `break_act_held.py` | `test_a_held_button_dispatches_exactly_once` |
| `break_act_standing.py` | `test_a_press_during_a_step_is_dropped` |
| `break_act_benchmark_guard.py` | `test_a_benchmark_population_dispatches_nothing` |
| `break_act_scene_isolation.py` | `test_a_dispatch_does_not_survive_a_scene_change` |

**Two of these initially passed**, which is the entire reason for running
them — `M1D4_REPORT.md` §8 has both stories. If you add a rule, add a control,
and **do not believe a control that passes.**

---

## 5. Deliberate, do not "fix"

* **`B held + A` for the map selector.** B's own press advances the region;
  the map change resets it to zero, so the side effect is erased. Both
  simultaneous and sequential orders are qualified.
* **The flash is GREEN** (`PPUMASK_EMPH_G`). The vblank timing band owns red,
  and its behaviour is untouched so the two stay distinguishable.
* **The flash goes through the `ppu_mask` SHADOW**, never the register. That
  is why the NMI costs nothing, why there is no race, and why shared
  `src/runtime/frame.s` needed no change. Do not move it into the NMI.
* **Mid-step presses are dropped, not buffered.** Approved.
* **`o2`, not `o3`, carries `interact: 0`** — §7 of the report. o3 and o5 are
  unreachable.
* **Three generated copies** of the Mesen plan, one per harness name stem.
  `HostNpcItineraryCopies` pins them identical and current.

---

## 6. Loose ends

1. **Nothing interprets a reference.** `act_id` is published and unused.
2. ~~**Two overworld NPCs — o3 (29,14) and o5 (28,3) — are unreachable.**~~
   **RESOLVED in M1-D.5, and the diagnosis here was too narrow.** They were
   not two awkward placements: the overworld's river ran the full height of
   the map with no crossing, so it was **two connected components of 343 and
   338 walkable metatiles** and both NPCs were simply on the far side. Half
   the map was unreachable. An eight-metatile river crossing fixed all of it
   — `M1D5_INVESTIGATION.md` §2.
3. ~~**A pre-existing black-screen window after a map selection:** rendering
   enabled, `demo_redraw` zero, `fade_level` zero, dark palettes not yet
   applied.~~ **WRONG ON BOTH COUNTS, corrected in M1-D.5.** Rendering was
   **off**, and the palettes were the real full-brightness ones throughout.
   The screen is black for **27 frames of deliberate forced blank**, which is
   what filling both physical nametables costs. `demo_redraw` reads zero for
   all of them because it is cleared at the *top* of `load_scene`: **it
   indicates a REQUESTED redraw, not a completed scene.** The `ppu_mask`
   shadow read `$1C` while the register still read `$00` for one vblank wait
   **inside `frame_begin`, inside `load_scene`** — a sub-frame window, and
   **the shadow alone is never proof that a frame has rendered.** An
   observation defect, not a renderer defect; no runtime change was needed.
   `M1D5_DEFERRED_ITEMS.md` §2 has the measurements.
4. **No automatic NPC facing change**, no new animation behaviour, and the
   `ENT_BEH_ANIM` idle-animation limitation stands untouched.
5. **Nothing is physically verified.**

---

## 7. Owner playtesting instructions

**ROM: `build/jrpg-engine-demo.nes`.** NTSC, MMC3, controller 1 only.

**NOT `release-demo/`** — that holds the preserved M1-D.1 artifact
(`56bb22b5…`), which has neither collision nor interaction.

### The controls have changed

| | |
|---|---|
| **A** | **talk to whoever you are facing** |
| **B held, then A** | change map — this used to be A alone |
| B | change region |
| SELECT | change the benchmark population |
| START | reset the counters |

### What a successful interaction looks like

There is **no dialogue box** — this milestone resolves the interaction and
publishes it, and nothing interprets it yet. The feedback is a **brief green
tint over the whole screen**:

| | |
|---|---|
| **long flash** (~18 frames) | you talked to someone **with** an interaction reference |
| **short flash** (~6 frames) | someone is there, but has **no** reference |
| **nothing at all** | you are not facing anybody |

### Try these, in the village

You start in the fence gap at the centre.

1. **The elder**, north-west past the fence gap and along the top. Walk into
   them so you are facing them, then press A → **long flash**.
2. **Hold A down** and keep holding. It flashes **once**, not repeatedly.
   Release, press again → it flashes again.
3. **Face empty grass** and press A → **nothing**. The feedback only means
   something because it stays silent here.
4. **The stray cat**, south of the path below the pond's east side at (9,11).
   It is **non-solid**: you walk straight through it. Stand on it and press A
   → you talk to whatever is *ahead* of you, not the cat, because interaction
   is adjacent-only. Step off, turn to face it, press A → **long flash**.
5. **Press A while walking.** Nothing happens — interaction needs you
   standing still. That is deliberate.

### And on the overworld

South through the village gate.

6. **The NPC at (13,2)**, up and to the right of where you arrive, has **no
   interaction reference**. Facing it and pressing A gives the **short
   flash** — the engine found somebody, and they have nothing to say.
7. **Two NPCs on the far east side can never be reached** — that is
   pre-existing map geometry, not a new fault.

### In the interior (the west house door in the village)

8. **The patron and the sweeper share one interaction reference** (both 6).
   Talking to either gives the same long flash: references are deliberately
   not unique, so several NPCs can share a future handler.

### What is NOT here

No dialogue, text, sound, shops, chests, quests or cutscenes. NPCs do not turn
to face you. Stationary `anim` NPCs still animate with walking frames — a
known presentation limitation awaiting idle artwork.
