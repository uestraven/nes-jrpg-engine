# Items recorded for M1-D.5 assessment

**This is a record, not work.** M1-D.5 is not authorised and has not been
begun. Assignment 012's final architectural review asks for these to be
written down and left alone, which is what this file is.

Each entry says what it is, why it was not fixed now, and what evidence
exists.

---

## 1. Two authored overworld NPCs are unreachable — content integration

| | |
|---|---|
| **What** | `o3` at (29,14) and `o5` at (28,3) have **no reachable adjacent tile**. The player can never stand next to either, so neither can be collided with, interacted with, or seen up close |
| **Scope** | **content integration**, per the review's §2 |
| **Why not now** | §2: "Do not relocate them during this correction" |
| **Evidence** | The overworld's reachable region is **338 of its 681 walkable metatiles**; both NPCs are outside it. Measured by flood fill from the authored spawn — `M1D4_REPORT.md` §7 |
| **Consequence today** | The overworld authors six NPCs and the player can meet four. Nothing depends on the other two; no test, measurement or qualification uses them |
| **Related** | This is why `interact: 0` went to `o2` (13,2) rather than `o3`. That substitution is **approved** (§2) |

**Not a defect of M1-D.4 or M1-D.3.** It is pre-existing map geometry, and it
was found because interaction needs the player to stand next to an NPC.

---

## 2. ~~A black-screen window after a map selection~~ — RESOLVED, and it was never a defect

**CLOSED by Assignment 013 §2.** It is kept here rather than deleted because
two successive explanations of it were wrong and the record of that is worth
more than a tidy file.

### What this entry used to say, and why it was wrong

> "After a diagnostic map selection there is a window with rendering
> **enabled**, `demo_redraw` zero, `fade_level` zero, and a fully black
> screen. `load_scene` writes dark palettes and the real ones have not been
> applied yet."

**`load_scene` does not write dark palettes.** Palette RAM holds
`0f0919270f0111310f0616300f071830` — the real, full-brightness values — for
the entire window. `world_load_palettes` does pass every entry through
`fade_colour`, but a diagnostic selection never calls `fade_out`, so
`fade_level` is zero and `fade_colour` at zero is the identity.

**A second hypothesis was also wrong**, recorded in
`M1D5_INVESTIGATION.md` §4 before it was measured properly: "one frame where
the `ppu_mask` shadow reads `$1C` while the register reads `$00`", with a
`wait_frame` proposed to close it. The architect rejected that and was right.
`ppu_render_on` tail-calls `frame_begin`, which waits for vblank, writes
PPUMASK **directly** from the shadow and only then returns — so the
discrepancy cannot outlive `frame_begin`, and `frame_begin` is *inside*
`load_scene`. A frame-granular probe cannot see that, because `run_frames(1)`
can return in the middle of the vblank wait and make a sub-frame window look
like a whole frame.

### What is actually true, measured

`tools/measure_scene_visibility.py`, instruction by instruction:

| | cycles from `load_scene` entry |
|---|--:|
| `ppu_render_off` entered | 11 |
| PPUMASK register → `$00` | 21,149 |
| `ppu_render_on` entered | 795,773 |
| `ppu_mask` **shadow** → `$1C` | 795,776 |
| `frame_begin` entered | 795,839 |
| **PPUMASK register → `$1C` (publication)** | **825,232** |
| `load_scene` returned | 825,256 |

**The screen is black for 27 frames of deliberate forced blank**, which is
what filling both physical nametables costs. Publication happens **24 cycles
before `load_scene` returns**, and at that moment the destination is already
composed: OAM slot 0 is 111, not the parked `$FF`, and the palettes are the
real ones. The shadow/register window is **29,456 cycles — one vblank wait,
sub-frame, interior to `load_scene`.**

### The two findings that were real

**`demo_redraw` INDICATES A REQUESTED REDRAW, NOT A COMPLETED SCENE.** It is
cleared at the *top* of `load_scene`, before `ppu_render_off`, so it reads
zero for all 27 blank frames and never distinguishes "loading" from "loaded".
Everything that treated it as readiness was reading a flag that cannot answer
the question — which is why `support.WorldSession.wait_ready` watches the
frame counter and OAM instead.

**THE `ppu_mask` SHADOW ALONE IS NOT PROOF THAT A FRAME HAS RENDERED.** The
register is what the PPU obeys. **`frame_begin` writes PPUMASK DIRECTLY, on the main thread.** It is not an NMI publication: `frame_begin` waits for vblank, writes `ppu_mask` to `$2001` itself, then enables the NMI. The NMI publishes `ppu_mask` on every *subsequent* frame, so the initial publication and the steady-state one are different writers. The captured 258-byte black
PNG was taken in exactly that sub-frame window: the shadow said `$1C`, the
register said `$00`, and the screen was legitimately blanked.

### Classification and disposition

**An observation and readiness-testing defect, not a renderer defect** —
Assignment 013 §2's own words for this outcome. The correction was to the
verification method, not the runtime: **no `wait_frame` was added and no
`scene_visible` byte was allocated.** `EmulatedDiagnosticSceneVisibility`
pins the ordering, the composition and the sub-frame bound;
`qualify_world_visibility.lua` supplies the rendered-frame half.

**The owner-visible walked transition is a different path and was never
affected**: it fades up from black deliberately, which is the approved B2
presentation the owner validated.

---

## 3. Demonstration feedback is not gameplay presentation

**Recorded so the distinction is not lost**, per the review's §3.

The colour-emphasis flash that marks a successful dispatch is
**demonstration-only**. It exists because this milestone has no consumer for
an interaction reference and no text renderer, and it is the cheapest
unambiguous signal that reuses an existing register path.

| | |
|---|---|
| **What it is** | a whole-screen green tint for 6 or 18 frames, through the `ppu_mask` shadow |
| **What it is not** | any part of the intended player experience |
| **When it should go** | when something *interprets* a reference — dialogue, or any gameplay response. At that point the flash has no reason to exist |

**Do not build on it.** It is not a presentation API, it has no layering
rules, and it deliberately shares the mechanism of an engineering instrument
(the vblank timing band owns red; this owns green).

---

## 4. Nothing interprets an interaction reference

`act_id` is resolved, published, and unused. Dialogue, scripts, shops,
chests, quests, cutscenes and event scripting are all excluded from M1-D.4 by
§15 and remain later work.

**The interface a future consumer reads is four bytes and a one-frame
contract** — `docs/architecture/INTERACTION.md` §7. A consumer that polls less
often than every frame will miss dispatches.
