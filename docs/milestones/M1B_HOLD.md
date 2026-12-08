# M1-B — architectural acceptance and validation hold

**Status: TECHNICALLY ACCEPTED at its implementation boundary. HELD for owner
playtesting.** Not accepted, not closed, not merged, not tagged.

**Recorded:** 2026-12-07
**Authority:** *M1-B — Architectural Acceptance and Validation Hold*
**Branch held:** `m1b-player-movement` at `548d142`

---

## 1. What was accepted

> "Assignment 006 is technically accepted at its reported implementation
> boundary."

The accepted figures, as reported in `M1B_REPORT.md`:

| Accepted | Value |
|---|---|
| Passing regression tests | **361** |
| Passing Mesen assertions | **965** |
| Qualification items, zero failures | **27** |
| Continuous stability test | **18,210 frames** |
| Deterministic builds | production **and** diagnostic ROM |
| Preserved M0 qualification | yes |
| Release package | complete |

Also accepted by name: **the sprite clipping corrections and the eight-frame
movement timing correction** — the two defects in `M1B_REPORT.md` §13.

"At its implementation boundary" is the operative phrase. This is acceptance of
the engineering as reported. It is **not** owner acceptance, and §4 is what
separates the two.

---

## 2. Frozen pending owner evaluation

> "Retain the current movement speed, directional animation, input buffer and
> viewport confinement pending owner evaluation."

| Frozen | Current value | Where |
|---|---|---|
| Movement speed | 2 px/frame, 8 frames/step, 133 ms per metatile | `MOVEMENT_AND_COLLISION.md` §1 |
| Directional animation | 4 facings × 3 poses, 2-pose walk cycle at 4 frames | `ANIMATION.md` |
| Input buffer | one direction deep, beaten by a held direction, consumed on refusal | `MOVEMENT_AND_COLLISION.md` §2 |
| Viewport confinement | fixed camera; a step leaving the viewport is refused | `MOVEMENT_AND_COLLISION.md` §5 |

**These four are not to be tuned.** They are the judgement calls
`M1B_REPORT.md` §19 flagged as the ones only playing can settle, and changing
any of them before the owner plays would destroy the thing being evaluated.

If the owner's playtest asks for a different feel, each is a constant or a
single routine:

* speed — `MOVE_PX_PER_FRAME` and `MOVE_STEP_FRAMES`, which must still multiply
  to `MT_PIXELS` (there is a test);
* animation rate — `WALK_FRAMES`, which must still divide `MOVE_STEP_FRAMES`;
* buffer depth or precedence — `start_step_if_idle`;
* confinement — two comparisons in `target_metatile`, and M1-C removes them
  anyway.

---

## 3. Repository state — including a correction

> "Preserve the m1b-player-movement branch and release artifacts."
> "Do not merge M1-B into main, create its completion tag or push until owner
> acceptance is recorded."

| Requirement | State |
|---|---|
| `m1b-player-movement` preserved | **yes**, at `548d142`, working tree clean |
| Release artifacts preserved | **yes**, `release-demo/`, 8 of 8 checksums verified |
| Merged into `main`? | **no.** `main` is still at `a1518f2`, the `m1a-complete` baseline |
| M1-B completion tag? | **no.** Tags are `m0-complete` and `m1a-complete` only |
| History rewritten? | **no** |

### The push state, stated accurately

Earlier reports in this milestone said "nothing has been pushed". That was true
of **this engineering session's actions** and is no longer an accurate
description of the repository, so it is corrected here rather than left to be
discovered.

**No push was performed by the engineering session.** No `git push` was ever
run as part of this work.

**One M1-B commit is on the remote**, pushed by the repository owner from their
own shell. From the remote-tracking reflog:

```
refs/remotes/origin/m1b-player-movement
  0000000 -> 04d06a5   "update by push"   2026-12-06 22:55:16 UTC
```

| | |
|---|---|
| On `origin/m1b-player-movement` | `04d06a5` — the §4 palette correction, nothing later |
| Local only, never pushed | `d4739fd`, `861942d`, `ae28001`, `548d142` |
| `origin/main` | `095d2ae` — **23 commits behind** local `main`; no M0-C, M1-A or M1-B closure work is on it |

So the hold is intact in substance: `main` is untouched on both sides, there is
no completion tag anywhere, and the player entity, metasprite renderer,
animation, demonstration package and all documentation are local only. What is
on the remote is the palette correction, which the owner had already accepted
technically before pushing it.

This is recorded because "nothing pushed" is the kind of claim that stays in a
report after it stops being true, and because the owner is entitled to know
exactly which of their constraints the repository currently satisfies by
engineering restraint and which by accident.

---

## 4. What is still outstanding

| | |
|---|---|
| Owner playtesting | **awaited.** The hold exists for this |
| Owner acceptance record | **not written.** It is the precondition for merging and tagging |
| M1-B closure record | **not written.** M1-A's equivalent is `M1A_CLOSURE.md` |

Nothing further is to be done on M1-B until the playtest result arrives.

---

## 5. M1-C prerequisites — recorded, not started

> "The M1-C architecture must independently establish: ... Do not begin
> implementing these systems yet. M1-C is not authorized."

Six requirements. Recorded in
`docs/decisions/0004-m1c-architecture-prerequisites.md` with what M1-B already
knows about each, **as requirements rather than designs**, because two of them
(the vblank budget and attribute streaming) were already open questions this
milestone raised and the rest are new.

| | Requirement | M1-B's contribution |
|---|---|---|
| 1 | Production vblank and VRAM queue budgets accounting for OAM DMA | measured: OAM DMA is 513–514 cycles, ~23% of the 2,273-cycle vblank; the 96-byte queue ceiling was derived against an empty one |
| 2 | Attribute streaming strategy | `docs/decisions/0003`, already open; per-metatile palettes made it sharper |
| 3 | Nametable ownership and mirroring strategy | M1-B writes `$2000` only and never touches the mirroring register after boot |
| 4 | Four-directional scrolling seam management | nothing; M1-B does not scroll |
| 5 | Camera-relative sprite positioning | the seam exists and is one subtraction — `player_screen_pos` |
| 6 | Bounded resource decoding and streaming | `world_render_row` is already separate from the VRAM write for this reason |

**No code for any of these is to be written**, and none has been.

---

## 6. What this document does not claim

* It is **not** a closure record. M1-B is not complete.
* It records **technical** acceptance of the implementation as reported. It
  records no owner acceptance, because none has been given.
* **Nothing in M1-B is evidence about real hardware.** Every figure in §1 comes
  from this project's own emulator or from Mesen 2.1.1 under the pinned
  reference configuration. Physical validation remains deferred to optional M9.
