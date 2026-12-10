# M1-D.5 closure — integrated world demonstration

**Architecturally and owner-accepted.** Assignment 014 §1 records final
acceptance. The engineering detail is `M1D5_REPORT.md`, the approved
assessment is `M1D5_INVESTIGATION.md`, and the handoff is
`M1D5_HANDOFF.md`.

| | |
|---|---|
| accepted at | `8bab1d8` |
| production ROM | `e21ebecf4df77916d2b2e62ec90501d93eeeef9a3b36e9e20b5abb22e95a39c3` |
| branch | `m1d-integrated-demonstration` |

---

## 1. Owner validation — all eight items PASS

| item | result |
|---|---|
| river crossing is accessible and visually understandable | **PASS** |
| eastern overworld feels naturally connected | **PASS** |
| both newly accessible NPCs can be approached and interacted with | **PASS** |
| village and interior connections work naturally | **PASS** |
| movement and camera streaming remain smooth | **PASS** |
| collision and buffered interaction remain responsive | **PASS** |
| scene transitions remain visually correct | **PASS** |
| overall integrated demonstration feels satisfactory | **PASS** |

**Executive observations: none.**

---

## 2. Outstanding corrections

**There are none.** No architectural review correction was issued against
Assignment 013. The three commits delivered under the integration approval —
`f47e76c`, `b511eaf` and `8bab1d8` — are the whole of the work, and the third
carries the final qualification. If a correction is raised later it will be
handled as its own assignment rather than folded into M1-E.

---

## 3. Final qualification

| | |
|---|--:|
| tests | **747 / 747 passed** |
| failures, errors, skips | **0 / 0 / 0** |
| inventory | reconciled — 0 missing, 0 duplicated, 0 unexpected |
| authentic Mesen items | **37** |
| authentic Mesen checks | **1,740** |
| determinism | both ROMs **byte-identical** across a complete second build |
| internal RAM available | **547 bytes** |
| margin above the protected reservation | **35 bytes** |
| minimum sampled production headroom | **4,770 cycles** |
| overruns, missed deadlines, refused VRAM operations | **0 / 0 / 0** |

---

## 4. What this milestone established

**The overworld was two maps.** Its river ran `W~~W` down columns 14–17 on all
thirty rows with no crossing, so the authored terrain was two connected
components of **343 and 338** walkable metatiles with both entries in the
western one. **Half the map had never been reached by a player, a test or a
measurement for four milestones.** An eight-metatile crossing — `path` laid
over water, the convention `expanse.json` established in M1-C — made it one
component of 689, 100% reachable, at **zero** change in compiled size.

**`o3` became the production fixture for a workload M1-D.4-A could not
sample**: a resolved dispatch coinciding with vertical camera movement and row
streaming, **6,674 cycles idle, +2,174**, through ordinary gameplay input with
no instrumented fixture.

**The diagnostic black screen was never a renderer defect.** `load_scene`
takes 825,256 cycles — 27.7 frames — and the screen is black for 27 of them
because rendering is **off**. Four documents said otherwise and are corrected
in place. `demo_redraw` indicates a **requested** redraw, not a completed
scene; the `ppu_mask` **shadow** is never proof that a frame has rendered.
**No runtime change was made.**

**Two of my own errors are on the record**: a route that excluded parked NPCs
but not transition triggers, and an accessibility test that was vacuous until
the negative control failed to break it — the fifth such test this project has
found by disbelieving a passing control.

---

## 5. Known limitations carried forward

1. Nothing interprets an interaction reference; `act_id` is published and
   unused.
2. The demonstration flash remains demonstration-only and is not a
   presentation API.
3. Stationary `anim` NPCs animate with walking frames — awaiting idle artwork.
4. The 27-frame diagnostic blank is unchanged, deliberately.
5. Sampled measurements are not exhaustive worst cases.
6. Nothing is physically verified.
