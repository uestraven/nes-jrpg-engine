# M1-B — closure record

**Status: CLOSED. Formally accepted by the project owner.** Closed
administratively under Engineering Assignment 007 §2.

**Closed:** 2026-12-07
**Baseline tag:** `m1b-complete`
**Merge revision:** see §7

M1-B is closed. **This does not complete M1.** M1-C is authorised separately by
Assignment 007 §3; M1-D is not authorised.

---

## 1. Owner acceptance

The project owner completed final gameplay validation of the revised M1-B
demonstration ROM and reported:

| # | Validation item | Result |
|---|---|---|
| 1 | Walking speed feels appropriate | **PASS** |
| 2 | Input responsiveness feels natural | **PASS** |
| 3 | Continuous walking is smooth | **PASS** |
| 4 | Stopping and turning feel natural | **PASS** |
| 5 | Walking animation matches movement speed | **PASS** |
| 6 | Map and region selection work correctly | **PASS** |
| 7 | No new graphical or gameplay defects | **PASS** |

**Additional observations: none. M1-B is formally accepted.**

### The acceptance history, in order

M1-B was accepted in three stages, and the sequence is part of the record
because the middle stage is why the third exists:

| | |
|---|---|
| **Technical acceptance** | at the implementation boundary, with a validation hold for playtesting — `M1B_HOLD.md` |
| **First playtest** | six items PASS, **walking speed too fast**, responsiveness and map selection pending. No other observations |
| **Movement tuning** | 2 px/frame → 1, 8-frame steps → 16, walk cadence 4 → 8 (Assignment 006-A) — `M1BA_REPORT.md` |
| **Final playtest** | **seven of seven PASS**, no observations |

The speed was the only thing the owner asked to change in the whole milestone.
Everything else about movement, collision, animation and rendering passed on
first contact.

### What this acceptance is

Unlike M0's eleven checks, these seven are **gameplay feel** judgements, and
that is the point of them: §2–§6 of `M1BA_REPORT.md` measured the step as
exactly 16 frames and 16 pixels in two independent emulators, and no
measurement can say whether 3.756 metatiles a second is comfortable. Only
item 7 overlaps with what automation covers.

**Nothing in this acceptance is evidence about real hardware.** Physical
validation remains deferred to optional M9.

---

## 2. Accepted engineering baseline

Preserved as required by Assignment 007 §1. Every figure was executed and
observed.

| Evidence | Value |
|---|---|
| Host, tool and emulated regression tests | **372 passing** |
| Targeted Mesen assertions (world items) | **212 passing**, 4 items, 0 failed |
| Full Mesen qualification at the previous revision | 27 items, 965 assertions, 0 items failed |
| Continuous stability qualification | **18,210 frames**, 303.0 emulated seconds |
| Frames with the player walking during that run | 15,420 (85%) |
| Deterministic ROM compilation | both targets byte-identical across independent clean builds |
| Release checksums verified | **8 of 8** |
| Preserved M0 diagnostic functionality | yes — machine code byte-identical, asserted by test |

Test composition at closure: `Host*` 173, `Tool*` 64, `Emulated*` 135.

Supporting detail: `M1B_REPORT.md` is the implementation handoff,
`M1BA_REPORT.md` the movement tuning handoff, `M1B_HOLD.md` the acceptance and
hold record, `M1A_ERRATUM.md` the palette defect and its correction.

---

## 3. Accepted artifact — frozen

| | Value |
|---|---|
| ROM | `release-demo/jrpg-engine-demo.nes` |
| Size | **786,448 bytes** |
| SHA-256 | `d408ba60c839c07c52d3a04fd9e9596a6fbfcafc4572d8d45cebc568fabf5c69` |
| Accepted prefix, as cited by the owner | `d408ba60` ✓ |
| **Source revision** | `1c18b306` ✓ |
| Manifest build identifier | `1C18B306` |
| Working tree at build | clean |
| PRG SHA-256 | `4d8fa51a1ae511c53c14eee96bcb807231427f6951a1336f815f2e5a7ac570d3` |
| CHR SHA-256 | `5f6b1f89bba0fc57367ae9a053fd3be2db6595a35ae6250a17953b3f2759ebbd` |

**Release identity verified against the manifest at closure** (§2.5): all three
packaged artifacts match their recorded size and SHA-256. The `.map` and `.dbg`
files are listed in the manifest as build artifacts and are deliberately not in
the package.

**This artifact is frozen.** It is the accepted M1-B deliverable. M1-C builds a
new ROM from the same target; this one is the reference the owner's seven PASS
results refer to.

The production ROM embeds **no** build identifier — it has no text renderer to
display one — so its bytes do not depend on the git state. The manifest carries
provenance instead.

---

## 4. The approved movement baseline, locked

Assignment 007 §5 requires these be preserved through M1-C. They are recorded
here so the closure record is the authority rather than a comment in a header:

| | Value |
|---|---|
| Movement directions | four cardinal, no diagonals |
| Metatile | 16 × 16 pixels |
| Speed | **1 pixel per native frame** |
| Step | **exactly 16 frames** |
| Walking speed | **≈ 3.756 metatiles/second** (60.0988 / 16) |
| Time per metatile | 266.2 ms |
| Walk animation interval | **8 frames**, two poses per step |
| Inter-step delay | **none** |
| Initial movement | immediate when idle and unblocked — one pixel on the first frame of input |
| Input buffer | one direction deep, beaten by a held direction, consumed on refusal |
| Collision | destination-validated before the step, from `mt_flags` bits 6–5 |

Enforced at **assembly time** by `.assert` directives in `src/world/world.inc`:
`px/frame × frames/step = MT_PIXELS`, and `frames/step = WALK_FRAMES × 2`. A
configuration that breaks either fails the build.

Movement remains **configurable**: 1/16, 2/8, 4/4 and 8/2 are documented and
tested as supported, with 1/16 the default.

---

## 5. Assignments closed

| Assignment | Subject | Status |
|---|---|---|
| 006 | M1-B player movement, collision and animation | **complete** |
| 006 §4 | palette architecture correction | **complete** |
| 006-A | M1-B movement tuning | **complete** |

---

## 6. Two repository observations

Reported rather than acted on, because neither is mine to change.

### A tag named `M1-A-release-demo` points at an M0-B commit

```
M1-A-release-demo -> 095d2ae  "M0-B: complete the commit list in the handoff report"
```

It is a **lightweight** tag with no reflog entry, so it was not created by this
engineering session. `095d2ae` is where `origin/main` sits, not where the M1-A
release was: the M1-A demonstration package was committed at **`376894c`**, and
the accepted M1-A baseline is the annotated tag `m1a-complete` at `a1518f2`.

**Nothing was done about it.** Deleting or moving another party's tag is not an
engineering decision, and the two authoritative M1-A references — `m1a-complete`
and `M1A_CLOSURE.md` §4 — are correct and unaffected. Flagged so that a later
reader who finds that tag does not take it for the M1-A artifact.

### The remote now has all of M1-B

| | |
|---|---|
| `origin/m1b-player-movement` | **`ae7cb95`** — the complete M1-B branch including the movement tuning and its handoff |
| `origin/main` | `095d2ae` — still well behind local `main` |

**No push was performed by this engineering session**, at any point. The branch
was pushed by the repository owner from their own shell; the earlier state of
this (one commit, `04d06a5`) is recorded in `M1B_HOLD.md` §3 and has since
advanced.

This is noted because the standing instruction is not to push without
authorisation, and a reader comparing the instruction against the remote should
see why the two differ. `main` and the tags remain unpushed.

---

## 7. Closure operations

| Step | Result |
|---|---|
| Repository state verified against the reported values | **matched**: `m1b-player-movement` at `ae7cb95`, `main` at `a1518f2` |
| Working tree before closure | **clean** |
| Owner acceptance recorded | §1 |
| `main` is an ancestor of the accepted branch | **verified** with `git merge-base --is-ancestor` before attempting anything |
| Release identity verified against the manifest | §3 |
| Fast-forward merge into local `main` | performed |
| Annotated tag | `m1b-complete` |
| Working tree after closure | clean |
| M1-C development branch created | `m1c-camera-streaming` |
| History rewritten | **no** |
| Pushed | **no** |

**Merge revision: `e47c5e8`**, the commit carrying this record. `main` was
fast-forwarded from `a1518f2` to `e47c5e8`, advancing **9 commits with zero
merge commits** and no history rewrite. The ancestry check was run immediately
before the merge, so the fast-forward was known to be possible rather than
attempted and hoped for.

A document cannot state its own hash, so this paragraph was written by a
follow-up commit — the same two-step M0-C and M1-A used, and the reason
`6537dbd` and `a1518f2` exist.

---

## 8. Revisions

| Revision | |
|---|---|
| `04d06a5` | M1-B §4 palette correction |
| `d4739fd` | M1-A owner approval and palette-correction record |
| `861942d` | player entity, movement, collision, metasprites, animation |
| `ae28001` | documentation, handoff report, owner-playable package |
| `548d142` | release provenance separated in the report |
| `48b63dc` | architectural acceptance and validation hold |
| `1c18b30` | **the accepted walking speed** — the source revision of the accepted ROM |
| `ae7cb95` | movement tuning handoff — **the merge revision** |

Distinct values that are easy to conflate:

| | |
|---|---|
| Source revision of the accepted ROM | `1c18b306` |
| Packaging revision | `1c18b30` — the same commit; the package was rebuilt and committed together with it |
| Merge revision | `ae7cb95` |
| Baseline tag | `m1b-complete`, at the closure commit |
| Previous baseline | `m1a-complete` at `a1518f2` |

---

## 9. What M1-B delivered

A player that walks. Specifically:

* a **reusable player entity** whose position is logical — map metatile
  coordinates — with the screen position derived every frame and stored
  nowhere, which is what makes M1-C's camera a change to one subtraction;
* **four-directional grid movement** with single-pixel interpolation,
  documented direction priority, one-deep input buffering and no inter-step
  delay;
* **destination-validated terrain collision** from the compiled metatile flags,
  with water kept a distinct class from solid;
* a **metasprite renderer** on the accepted M0 OAM path, with per-quadrant
  clipping taken from the hardware reference rather than reasoned about;
* **directional standing and walking animation**, twelve frames of original
  artwork, with the cadence tied to distance so it survives a speed change;
* **fixed-camera exploration** with viewport confinement — the part M1-C
  replaces;
* the **palette correction**: every 16 × 16 metatile carries its own palette,
  and all four demonstration environments use it.

### Carried into M1-C

| | |
|---|---|
| 1 | The **vertical blank** is the budget that shrank, not the main thread. OAM DMA takes ~23% of it. **Re-derive the queue ceiling; do not inherit 96 bytes.** Assignment 007 §13 |
| 2 | The **even view-origin rule** must go, and `docs/decisions/0003` is the open question it leaves. Assignment 007 §6 forbids imposing even-metatile camera alignment |
| 3 | `player_screen_pos` is the **camera seam** — one subtraction |
| 4 | Viewport confinement is **two comparisons** in `target_metatile`, to be removed from normal exploration while world-boundary collision stays |
| 5 | **Column access is not O(1)**: one row-table lookup per row. Measure before assuming vertical streaming costs what horizontal does |
| 6 | `world_render_row` is already separate from the VRAM write, and the attribute merge is **idempotent**, both for this |
| 7 | The metatile coordinate commits at the **end** of a step; mid-step the player is "at" the tile it is leaving |
| 8 | A second entity needs no renderer change; the 8-sprite limit bites at four entities on a row |
| 9 | M0's six carried limitations still stand — `M0_CLOSURE.md` §8 |
| 10 | **Nothing is evidence about real hardware.** Optional M9 |

---

## 10. Closing note

The defect that defined this milestone was found by the project owner reading a
document, not by any test: M1-A asserted that an NES attribute byte selects one
palette for a 32 × 32 pixel area, which is false, and had built a pipeline that
enforced the false rule on map authors. Three tests asserted the wrong
behaviour and passed.

The second-largest was found by the stability run reporting two sprites where
four were expected — a clipping threshold written from reasoning about the
visible picture instead of from the page that states the rule.

Both have the same shape, and `CLAUDE.md` §1 now carries the lesson: open the
hardware reference **before** writing the constant, not after. M1-C has more
hardware constants than any milestone so far — scrolling registers, mirroring,
nametable wrapping at 30 rows rather than 32 — and Assignment 007 §6 names five
reference pages for exactly that reason.
