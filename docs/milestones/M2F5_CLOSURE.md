# M2-F.5 — CLOSURE

Functional abilities, resource costs, status effects and expanded enemy AI,
with the Executive playtest corrections and the approved Thorn Hare artwork.

**Nothing is published. Publication is reserved for the Executive.**

---

## 1. Accepted artifacts

| | |
|---|---|
| **Celestina game ROM** | **`4e83f70ad0f3feff33c8a1859b39149c124a967ac6eb3fc5f00331b8f247f0bc`** |
| engine demonstration ROM | `e827681ba8e152675b6f696cee645b215363d83ac9e724f701615243bd620b1d` |
| final source revision | `d309010` |
| branch | `m2f5-functional-abilities-status` |

**Both reproduce byte-identically from a clean detached checkout of
`d309010`** — verified, not assumed: a fresh worktree at that revision,
`build-game.sh` then `make world`, both hashes matching the working tree's.

The game ROM is the **sole Executive playtesting target** (025-E-R1); the
engine demonstration ROM is an internal engineering and regression resource.

## 2. Working tree

Clean at closure — `git status --porcelain` empty. Every figure below comes
from the artifact or from an executed run.

## 3. Acceptance chain

| assignment | subject | disposition |
|---|---|---|
| 025-C / 025-D | abilities, costs, statuses, enemy AI | implemented, technically qualified |
| 025-E | integrated technical qualification | complete, ROM `45fd2878…` |
| 025-E-R1 | game-first integration | complete, ROM `5ca2870e…` |
| **F5-PRES-001** | incomplete multi-target damage reactions | corrected (025-F) |
| **F5-UI-001** | unclear ability resource costs | corrected (025-F) |
| 025-F-R1 / 025-G | the six corrective items | **"corrective engineering is accepted"** |
| **EN001-B** | approved Thorn Hare artwork | **accepted and integrated** |
| **F5-PRES-002** | premature group-target damage reactions | corrected (025-F-R2) |
| 025-F-R2 §1 | remaining playtest criteria | **"all remaining Executive playtest criteria are satisfactory"** |

The Executive's acceptance statements are the directives themselves; this
record cites them rather than paraphrasing a validation matrix that was not
produced.

## 4. Qualification of record

| item | result |
|---|---|
| engine gate (`make test-parallel`) | see §4.1 |
| game regression | **81 / 81**, four modules, no loader errors |
| independent emulator, **game ROM** | **25 Mesen items, 2,484 checks, 0 failed** — current, run against `4e83f70a…` |
| independent emulator, **engine ROM** | see §4.3 |
| water vblank margin | **1,308 writes, 0 outside vblank, minimum 109** (113 / 113 / 115 / 109 per workload) |
| determinism | both ROMs byte-identical on a complete second build |
| negative controls | §5 |

### 4.1 Engine gate inventory

Reconciled as set algebra by `gate_runner.py` — missing, duplicated and
unexpected identifiers are each fatal, because a count alone would pass while
running one test twice and omitting another.

| | |
|---|---|
| discovered | **1,551** |
| executed / passed | **1,551** |
| failed / errored / skipped | **0 / 0 / 0** |
| wall clock | 2,049.7 s across 4 workers, efficiency 0.92 |
| ROM during the run | `e827681b…`, **unchanged** |
| verdict | **PASS — every test with a terminal outcome of pass, inventory reconciled, artifacts unchanged** |

**The first closure run failed at 1,550 of 1,551 and that failure is retained
rather than erased.** `EmulatedOverlayBattleSideWrites` reported `[224] != []`
— offset 224 is `anm_kind`. F5-PRES-002 changed `bt_hurt_tick`'s producer from
`act_stage != 0` to `== ACT_STAGE_PLAY`, so the latch-release path now runs on
every stage that is not playback rather than on stage 0 alone: the old form
reached `live_action` for a non-zero stage, found the probe's own pattern in
`anm_kind`, read it as "already shown for this action" and returned **without
writing**; the new form writes 0.

That write is correct — clearing the latch outside playback is what makes one
action produce exactly one reaction — so the byte is engine-owned on more
frames than before, not wrongly written. It joins `q_pending` in the probe's
engine-owned set, **excluded by symbol**, with the other 282 still strict. No
production source changed; the ROM is byte-identical across both runs.

### 4.2 Game regression inventory

| module | tests |
|---|---|
| `test_game_celestina` | 23 |
| `test_game_celestina_battle` | 35 |
| `test_game_en001_hare` | 15 |
| `test_game_celestina_abilities` | 8 |
| **total** | **81** |

### 4.3 The engine ROM's Mesen evidence, and a staleness finding

`build/evidence/qualification-summary.json` holds **54 items / 3,658 checks /
0 failed** — but it was written at the 025-F qualification, against engine ROM
`3954e092…`. The engine ROM has changed twice since (025-G's cost suffix,
025-F-R2's sequencing gate) and is now `e827681b…`.

**That figure therefore describes a ROM that is no longer the artifact**, and
is not quoted as current anywhere in this document. The capture-attribution
rule this project already carries — *a capture is attributed by the ROM hash
its run recorded, not by its mtime* — is the same hazard one level up: a
summary file is attributed by the ROM it ran against, and nothing in the file
itself says which.

**Re-run at closure against `e827681b…`: 54 items, 3,658 checks, 0 items
failed.** The figures match the stale summary's exactly — which is the point
worth stating: identical numbers would have hidden the staleness completely,
and only the timestamp and the ROM hash distinguished a current result from a
plausible one.

The **game** ROM's 25-item run is current and was executed against
`4e83f70a…` as part of 025-F-R2's qualification.

## 5. Negative-control inventory

| | |
|---|---|
| defect patches in `tools/` | **157** |
| live driver entries, ten Python drivers | **102** |
| retired, with a recorded reason | **16** |
| `run_farcall_controls.sh` | 19 patches (M2-A set) |
| `run_nc_controls.py` | the NC objective set, feasibility-prototype scope |

**Retired is not deleted.** A control that quietly vanishes from a driver is
indistinguishable from one nobody noticed was stale, so each retirement names
its patch and why, and its first-sweep evidence stands.

Both mandatory gate checks pass (020-G §4): **every control's patch still
applies to the current sources**, and **every driver key selects a non-zero
number of tests** — `HostNegativeControlAnchors` and
`HostPythonDriverControlAnchors`, 16 tests, OK.

### 5.1 Swept in this milestone

| control | verdict |
|---|---|
| twelve `run_abil_controls` entries (025-C/D) | 12 discriminating, 1 masked, 0 not proven |
| `presonevictim` (F5-PRES-001) | **discriminating** |
| `uicostsuffix` (F5-UI-001) | **discriminating** |
| `seqpremature` (F5-PRES-002) | **discriminating** |
| `doubleapply` (re-anchored) | **discriminating** |
| `enemynorestore` (re-anchored) | **discriminating** |
| the resolver set, after its driver was repaired | **10 discriminating, 1 masked, 1 retired** |

**102 registered is not 102 swept**, and this table says which were. The
remainder are anchor-verified and carry their own milestones' evidence.

## 6. Documented limitations, carried forward

Every one is accepted rather than outstanding.

1. **No victory or defeat.** Nothing ends a battle but START; a wiped party
   idles, and leaving and re-entering restores it because no battle writes the
   persistent party state back.
2. **No message when a turn is skipped.** A slept or paralysed combatant's
   turn passes silently — bank 4 is at its ceiling.
3. **MP returns on re-entry.** Battle-local MP is seeded from the persistent
   pool at entry and never written back.
4. **No elemental effect.** `elem` is authored and compiled; nothing reads it.
5. **No Resonance mark in ordinary play.** The artwork, the state, the
   position helper and the draw path remain; nothing earns one.
6. **A defeated enemy's artwork stays on screen** — there is no defeat
   presentation. What *is* qualified is that a creature struck down on its last
   hit has its cells restored rather than left blanked.
7. **An enemy group attack is unreachable by authored content.** The compiler
   refuses a group-target or MP-cost ability in a behaviour list.
8. **Reactions are sequential, not simultaneous.** Affordable for formations
   0–2 and not for the COLOSSUS (94 bytes to blank against 84).
9. **The ability menu column costs the whole 84-byte frame budget.** A future
   per-frame VRAM producer in a menu frame would have a row refused whole.
10. **An authored ability cost may not exceed 9 for a one-digit unit, 99
    overall.** Three characters cannot hold a third digit and a unit.
11. **The painter's one-frame margin is accepted for the current workload
    only.** Any new per-frame VRAM producer must re-measure it.
12. **The water vblank margin is a sampled minimum of 109 cycles, not an
    allowance**, and must be re-measured after any change that moves bank 62
    or 63 code.
13. **Simultaneous production text rendering and world streaming is not
    authorised** — the combined workload has never been measured.
14. **Far-call nesting is designed safe and not qualified.** Production code
    must not nest one.
15. **SELECT cycles the diagnostic NPC benchmark populations** — inherited
    behaviour, carried as a maintenance obligation: diagnostic controls must be
    separated from gameplay controls before a demo release.
16. **The engine demonstration keeps the placeholder GRUB.** EN001-B replaced
    the artwork in the Celestina game only.

## 7. Resource ledger — final

### Internal RAM

| | |
|---|---|
| zero page | 166 |
| BSS | 694 |
| OAM + queue + stack | 768 |
| **committed** | **1,628 of 2,048** |
| unallocated | 420 (20.5%) |
| reservation draw | **105 of the 124 authorised** |
| remaining reservation | 407 |
| unreserved surplus | **13 — intact** |
| **verdict** | **HELD** |

**The 105 is M2-F.1's authorised `pty_res`/`pty_lck` draw on top of M2-D's 97
— it is not new.** Verified: `git diff 724faa4..HEAD -- src/world/ram_world.s`
contains **no `.res` change at all**, only a corrected comment on `bt_ehit`. So
**zero new permanent RAM** across 025-F, 025-G, EN001-B and 025-F-R2 is
accurate, and 025-C's eight battle-local MP bytes are `=` aliases over the
overlay rather than BSS.

### PRG

| bank | bytes | ceiling |
|---|---|---|
| BANK04 (4, battle presentation) | **3,898** | 3,898 |
| BANK05 (5, combat execution) | **4,959** | 4,959 |
| BTRES (6, battle resources) | **3,805** | 4,100 |
| bank 62 + 63 (fixed) | **11,148** | unchanged since M2-F.3 |
| RESMAP (1) | 6,351 | 8,192 |
| total linked | 30,383 | — |

CHR 262,144, unchanged. **Bank 63 remains ratified at 83/83 with zero
authorised capacity remaining**; any further net growth needs explicit
Headquarters authorisation.

**Bank 4 shrank twice during the corrections** — 3,916 → 3,901 (025-G, by
rendering the cost suffix at build time) → 3,898 (025-F-R2, by folding two
reads of `act_flags` into one). Neither correction requested an allocation.

## 8. Preserved artifacts

| | |
|---|---|
| release packages | **24 of 25 carry a manifest; every ROM, manifest and capture verifies.** Two pre-existing exceptions, §8.1 |
| EN001-B's Mesen evidence | restored to `evidence-en001b/`; 025-F-R2's went to `evidence-025fr2/` |
| accepted engine artifacts | `45fd2878…`, `3954e092…`, `b4e9f568…` and every earlier ROM retained |
| accepted game artifacts | `5ca2870e…`, `aace7f1c…`, `4af3c3ed…`, `0f5ba57d…` retained |

Nothing was overwritten or regenerated.

### 8.1 Two pre-existing manifest discrepancies, found during this closure

`release-m2f2-candidate/PACKAGE.json` and
`release-m2f2-candidate-r2/PACKAGE.json` **do not match their own
`SHA256SUMS.txt`**, and never have: both directories are byte-for-byte as
committed at `db24ef0` (M2-F.2 era), with a clean working tree, so the
manifest was written before a final edit to the metadata file and the checksum
was not regenerated.

**Everything that matters in both packages verifies** — the ROM, the build
manifest and all ten captures are `OK`; only the human-readable `PACKAGE.json`
fails.

**Deliberately not corrected.** Regenerating the checksum would edit an
accepted historical record to make a verification pass, which is the wrong
direction; the discrepancy is reported instead. `release-engine/` carries no
`SHA256SUMS.txt` at all, which is also how it was committed.

This was found by actually running the check across all 25 directories rather
than by asserting that prior packages were intact — an earlier draft of this
section claimed "all nine verify", which was wrong in both the count and the
result.

## 9. Policy recorded as binding

**Game-first development (025-E-R1) is binding for every subsequent
milestone.** From M2-F.6 onward:

* the Celestina game is the primary production target and the **sole Executive
  playtesting target**;
* **game integration is part of implementation**, not a follow-on step;
* **a milestone with no playable game build is INCOMPLETE**;
* the placeholder engine demonstration remains an internal engineering and
  regression resource;
* no Celestina-specific dependency may enter reusable engine code.

## 10. Handoff

M2-F.6 and later remain **unauthorised**. `M2F_HANDOFF.md` §7.4 still governs
what needs Headquarters authorisation, and this milestone removes nothing from
that list. Specifically still unauthorised: every numerical balance parameter,
Resonance mark storage, any further permanent RAM draw against the remaining
headroom, far-call nesting, and simultaneous text rendering with world
streaming.

**M2-F.5 administrative closure and commencement of M2-F.6 remain subject to
Executive validation.** This document records the engineering state; it does
not grant either.
