# M1-D.5 handoff — integrated world demonstration

The report is `M1D5_REPORT.md`; the approved assessment is
`M1D5_INVESTIGATION.md`. Deferred items, including the now-closed
black-screen entry, are in `M1D5_DEFERRED_ITEMS.md`.

---

## 1. What changed

| file | what |
|---|---|
| `assets/world/maps/overworld.json` | **eight metatiles** — `W~~W` → `####` at columns 14–17, rows 14–15 |
| `tools/world_routes.py` | `EXPLORATION`, `chained_exploration`, `tile_path_legs`, **`route_obstacles`** |
| `tools/measure_scene_visibility.py` | new — instruction-level scene-load timing |
| `tools/measure_east_overworld.py` | new — eastern traversal and held-into-solid |
| `tools/break_river_barrier.py` | new negative control |
| `tools/container/harness/qualify_world_visibility.lua` | new Mesen item |
| tests | 13 new across four classes |
| four documents + one source comment | the black-screen explanation, corrected in place |

**No runtime source changed.** `src/world/demo.s` has one comment clarified
and assembles to the same bytes.

---

## 2. The thing to understand before touching the map

**The overworld was TWO MAPS for four milestones.** Its river ran `W~~W` down
columns 14–17 on all thirty rows with no crossing, so the terrain was two
connected components of **343 and 338** walkable metatiles and both entries
were in the western one. Half the map had never been reached by a player, a
test or a measurement — and the two NPCs recorded as "unreachable" were simply
on the far side.

**The eight metatiles at columns 14–17, rows 14–15 are load bearing.**
Removing them does not cost you two NPCs; it costs you 343 metatiles, the
`o3` row-streaming workload and the integrated route. `break_river_barrier.py`
is the control and `HostWorldAccessibility` states the 338/343 split as a
number so the test records what the crossing is for.

**Why the compiler never caught it:** its validators ask whether an
*essential* tile stays connected to the spawn, which was always true. They do
not ask whether the whole map is one component. That is now a host test, it
costs eight milliseconds, and it needs no emulator.

---

## 3. Routing: the one definition, and the trap in it

**`world_routes.route_obstacles(m, keep=None)` is the single definition of
what a route that merely needs to ARRIVE must not step on:** stationary solid
NPCs **and transition triggers**.

**The second half is not optional.** The overworld's trigger back to the
village sits at **(8,14) — on the path row the crossing uses** — so a route
that avoided only parked NPCs stepped onto it from the arrival tile (8,15) and
the player was returned to the village before reaching the river. Two test
failures. CLAUDE.md already warned about this and I excluded only the first
half.

**A pacer's segment is deliberately NOT an obstacle, so what the router
returns is a CANDIDATE route.** A replayed walk must therefore **retry a
refused step within a bound and verify arrival** rather than treat a refusal
as a stall.

**That is not a claim that a pacer is harmless.** M1-D.3 measured that a pacer
can be **PINNED** — `behaviour` commits the reversed facing before `can_step`,
so a refusal shifts the oscillation window — and a pinned pacer holds its tile
indefinitely and **can** deny a route. The conservative guarantee lives in the
compiler, which uses the whole terrain segment and says `CANNOT BE ASSUMED TO
VACATE`; nothing here weakens it. Four claims, kept apart, in
`world_routes.route_obstacles`: static terrain connectivity, candidate route
planning, observed successful traversal, and the conservative essential-route
guarantee.
The village merchant paces (6,2)–(9,2) straight across the shortest way to the
west door, which is why the integrated traversal records 12 refusals and
239 input frames against 227 route-search steps.

---

## 4. Three counts, and they are different numbers

| | |
|---|--:|
| route-search steps | **227** |
| logical metatile advances | **220** |
| controller-input frames | **239** |

`227 − 220 = 7`, the crossings: route search counts the step that *fires* a
transition; the player's metatile is then the arrival tile in another map.
`239 − 227 = 12`, the pacer refusals. **Both are derived from the plan, never
written down** — a literal was wrong on the first attempt, because the plan
has seven crossing steps and I counted six.

**A transition ends the whole step, not just its current leg.** Breaking only
the inner loop kept walking the remaining legs in the *destination* map and
reported the stall twenty metatiles from where it began.

---

## 5. The black screen: what is true, and what three documents used to say

**`load_scene` takes 825,256 cycles — 27.7 frames — and the screen is black
for 27 of them because rendering is OFF.** That is what filling both physical
nametables costs. The palettes are the real, full-brightness ones throughout.

| | cycles from `load_scene` entry |
|---|--:|
| PPUMASK register → `$00` | 21,149 |
| `ppu_mask` **shadow** → `$1C` | 795,776 |
| `frame_begin` entered | 795,839 |
| **PPUMASK register → `$1C`** | **825,232** |
| `load_scene` returned | 825,256 |

**Two claims to keep straight:**

* **`demo_redraw` indicates a REQUESTED redraw, not a completed scene.** It is
  cleared at the *top* of `load_scene`, so it reads zero for the whole blank.
* **The `ppu_mask` shadow alone is never proof that a frame has rendered.**
  The register is what the PPU obeys, and it is written one vblank later
  **inside `frame_begin`, inside `load_scene`.** The window is sub-frame. A
  frame-granular probe cannot see that and reported it as a whole frame; that
  was my error, and the architect caught it by reading `frame_begin`.
  **`frame_begin` does that write DIRECTLY, on the main thread** — it waits
  for vblank, stores `ppu_mask` to `$2001` itself, then enables the NMI. The
  NMI publishes `ppu_mask` on every *subsequent* frame. Calling the initial
  publication an NMI write, as an earlier version of this page did, gets the
  writer wrong.

**No `wait_frame` was added and no `scene_visible` byte was allocated.** It is
an observation defect. Do not "fix" the runtime for it.

**`src/world/demo.s`'s mention of dark palettes is CORRECT** — it describes
the *walked* path, where `fade_out` really does leave `fade_level` at its
darkest. Only the diagnostic path was misdescribed.

---

## 6. Measured CPU, and which figure to quote

| condition | worst idle | margin |
|---|--:|--:|
| **camera + ROW streaming, no dispatch** | **4,770** | **+270** |
| sustained eastern traversal (2,891 frames) | 5,644 | +1,144 |
| dispatch + ROW streaming (`o3`) | 6,674 | +2,174 |
| dispatch + COLUMN streaming | 7,874 | +3,374 |
| held input into solid `o3` (240 frames) | 22,422 | +17,922 |

**Quote 4,770, +270.** It is unchanged by this milestone and it remains the
worst frame measured anywhere. Production reservation 4,500; zero overruns,
zero missed deadlines, zero refused required VRAM operations.

**Do not compare the eastern 5,644 against the western 4,770 as a controlled
result.** They come from different harnesses with different input patterns.
What the eastern figure establishes is that the newly reachable terrain
breached nothing.

**`o3` is the production fixture for dispatch + row streaming.** It is `still`
and solid at (29,14) with a non-zero reference, approached southward down
column 29 where the camera target is well inside `cam_max_y`. No instrumented
fixture is needed.

---

## 6b. The negative control, and the two traps it found

`tools/isolated_build.sh <rev> <worktree> tools/break_river_barrier.py`
restores `W~~W` on rows 14-15. It must produce **8 failing results across 6 of
the 7 new test classes**, and it must **leave passing**:

* `test_the_crossing_shares_no_attribute_cell_with_the_river` — river tiles are
  uniformly palette 1, so the palette rule was never what the crossing was for;
* all five `EmulatedDiagnosticSceneVisibility` tests — independent of the map;
* **the asset compiler**, whose validators ask only whether *essential* tiles
  stay connected to the spawn. They always did, and that is why this went
  unnoticed for four milestones.

**Do not believe a control that passes.** On its first run this one left
`test_every_authored_npc_is_approachable_through_the_connected_world` passing:
`fresh()` in `test_host_npc.py` does **not** call `validate_npcs`, so
`m["_npcs"]` was absent and the NPC loop iterated nothing. The test had been
passing on the real build while checking nothing.

**And a pacer's segment is the wrong obstacle set for connectivity.** Making
the test non-vacuous reported `o1` at (3,27) unapproachable, because `o4`'s
terrain segment is the maximal open run on row 20 — the whole width of the
western half. For CANDIDATE planning use `parked_tiles`' rule — stationary
solid NPCs only. For the conservative GUARANTEE the compiler keeps the whole
segment, because a pacer cannot be assumed to vacate.

---

## 7. Owner playtesting instructions

**ROM: `build/jrpg-engine-demo.nes`.** NTSC, MMC3, controller 1.
**Not `release-demo/`** — that is a preserved M1-D.1 artifact with no
collision, no interaction and no river crossing.

| | |
|---|---|
| **d-pad** | walk |
| **A** | talk to whoever you are facing — works if pressed a little early |
| **B held, then A** | change map (engineering selector) |
| B | change region |
| SELECT | change benchmark population |
| START | reset counters |

**What is new: half the overworld.**

### The route to walk

1. **You start in the village.** Walk down and slightly right into the **cat**
   at (9,11) — you walk *through* it, and you can still press A to talk to it.
2. Go to the **west house door** (left-hand doorway on the upper row of
   buildings). Inside, walk to the far right — there is an NPC **pacing up and
   down** beside the right-hand wall. Talk to it, then come back out.
3. **East house door.** Inside, an NPC paces left and right. Talk to it, then
   come back out.
4. Leave the village southward.
5. **Follow the path east.** It now crosses the river. Before this build the
   path stopped at the water on both banks and you could never get across.
6. **Keep going east to the end of the path.** There is an NPC standing on it.
   Walk at them and **press A a little before you arrive** — you should get
   the flash the moment you stop. Then **hold the direction into them**: you
   should be stopped, not pushed through.
7. **Head north along the eastern edge.** There is another NPC near the top.
   Talk to it.
8. **Come back west across the river** and into the village again.

### What to judge

* Does the eastern half feel like part of the same place, or like a different
  map bolted on?
* Does the crossing read as a crossing?
* Is anything you want to reach unreachable?
* Is the screen ever black when it should not be? **A map change with
  `B held + A` goes black for about half a second — that is the engineering
  selector rebuilding both nametables, and it is deliberate.** The *walked*
  transitions still fade.

### Still not here

No dialogue, text, sound, shops, chests, quests, cutscenes, combat, inventory
or saving. NPCs do not turn to face you. Stationary animated NPCs still use
walking frames — a known limitation awaiting idle artwork. No animated
terrain; that is M1-E.
