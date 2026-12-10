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

## 2. A black-screen window after a map selection — presentation

| | |
|---|---|
| **What** | After a **diagnostic map selection** there is a window with rendering **enabled**, `demo_redraw` **zero**, `fade_level` **zero**, and a **fully black screen**. `load_scene` writes dark palettes and the real ones have not been applied yet |
| **Scope** | **presentation**, per the review's §3 |
| **Why not now** | Pre-existing, and outside Assignment 012's subject. Reproduced with `interact_update` **stubbed out**, so it is not caused by interaction dispatch |
| **Evidence** | A captured frame: 258-byte PNG, uniformly black, with `ppu_mask` = `$1C` (background and sprites **on**, no emphasis), `fade_level` 0, player at the spawn. `M1D4_REPORT.md` §8 |
| **How it surfaced** | `H.selectMap()` changed the harness's timing and it sampled a frame the old single A press never landed on. The harness had been passing over it |
| **Containment** | `qualify_world_npcs.lua` now **asserts the scene becomes visible** before it starts counting flat frames, rather than skipping early frames — a guard that merely ignored them could hide a renderer that never came back |

**The owner-visible walked transition is a different path and is not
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
