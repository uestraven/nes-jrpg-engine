# M1-D.1 — engineering handoff

Assignment 009, complete. **Stop at the architectural review gate.** M1-D.2 is
not begun and is not authorised.

Read `M1D1_REPORT.md` for how this was built and what went wrong on the way;
`docs/architecture/MAP_TRANSITIONS.md` is the living description of what the
engine does. This document is the inventory.

---

## 1. Final runtime architecture

| Module | Role |
|---|---|
| `src/world/player.s` | `trans_check` — the scan, the suppression, the application. `player_init` consumes the entry record |
| `src/world/demo.s` | `main_loop` runs the fade around the load; `load_scene` rebuilds the destination and flushes OAM |
| `src/world/fade.s` | `fade_colour`, `fade_apply`, `fade_out`, `fade_in`, and the approved ramp `fade_seq` |
| `src/oamdma.inc` | `OAM_DMA_NOW` — the one definition of the DMA sequence, shared with the NMI |
| `src/world/ram_world.s` | all production RAM, per invariant 1 |
| `tools/gen_world_assets.py` | `validate_transitions` and the format-3 emitter |

**Control flow of one transition.** Step completes → `player_arrived` →
`trans_check` matches a record → sets `demo_map`, `entry_*`, `trans_pending`,
`trans_was_walk` → `player_update` returns immediately → `main_loop` runs
`fade_out` (12 frames) → `load_scene` (forced blank, ~26 frames) → composes
sprites, `OAM_DMA_NOW` → `ppu_render_on` → `fade_in` (12 frames).

---

## 2. Map-transition data format

**Format version 3.** 20-byte header, transition count at offset 18, records
follow. Six bytes each: trigger X, trigger Y, destination map id, entry X,
entry Y, facing. **16 records maximum per map.**

Read through window B as data, never executed. `map_trans_ptr` (2, zero page)
and `map_trans_count` (1) are set by `world_load_map`.

Full field table and the complete list of compiler rejections:
`MAP_TRANSITIONS.md` §2.

---

## 3. The approved fade

**Owner-selected Candidate B2.** Twelve frames each way, ramp
`1,1,1,1,2,2,2,2,3,3,4,4`, held in `fade_seq`. Both loops index that one
table — `fade_out` upward, `fade_in` downward — so the fade-in is the reverse
structurally rather than by a second table.

**Locked.** `HostApprovedFadeRamp` holds the ramp as a literal and fails if it
changes; the values are deliberately duplicated there so the test cannot move
with the code it pins. Do not refine, shorten or lengthen it without the
owner.

| | |
|---|--:|
| RAM | 6 bytes — `fade_buf` (4), `fade_level`, `fade_refused` |
| VRAM per fade frame | 44 of the 84-byte budget, in 5 commands |
| Steady-state cost outside a transition | **zero** |
| New PPU or OAM DMA paths | **none** |

**The comparison machinery is gone**: `trans_style`, the START + B gesture and
the six-frame Candidate B ramp are removed from the runtime, and §3 of the
final approval forbids replacing them with a configurable effects framework.
`test_the_comparison_machinery_is_gone_from_the_runtime` enforces that.

---

## 3a. Runtime destination validation

`trans_check` reads the record's destination fields into scratch and calls
**`trans_validate`** before committing anything. Carry set refuses the
transition: nothing is written, the refusal is counted through `count_error`,
and the source map, player state and presentation are left untouched.

It validates **map identity, supported format, entry coordinates, facing and
entry walkability** — the five the contract names — reusing
`world_map_table`, the `MAP_OFF_*` header constants and magic/version checks
`world_load_map` uses, and the `mt_flags` table with the `mt_collision` macro
the player's own collision query uses. Scratch only: `tmp0`–`tmp5` and `ptr`.
**No new persistent RAM**, and the 512-byte reservation is unchanged at 522
bytes free.

**What it does not do:** no checksumming, no transactional resource loader, no
arbitrary-ROM-corruption protection. A deliberately corrupted ROM can still
defeat it. The asset compiler refuses all five conditions at build time, so
this is a runtime backstop for a malformed resource, not a replacement for
`HostTransitionCompilerValidation`.

**Why it was needed although `world_load_map` already validated.** That
routine refuses an unknown id, bad magic or an unsupported version and commits
no state, and `load_scene` then redraws the still-loaded map — coherent, and
deliberate. The player was not: `entry_valid` had already been set, so
`player_init` placed the player at the record's unvalidated entry coordinates
*in the map that was still loaded*, and the fade ran. That is the partial
application the contract forbids.

**Evidence.** `EmulatedMalformedTransitionRecords` injects each malformed case
into the emulated cartridge's PRG — the compiler makes them unauthorable —
locating the record by a unique six-byte search rather than a computed offset.
Six tests: five refusals plus a **negative control** that walks the unmodified
record through the identical harness, without which all five refusals would
pass against a transition system that never fired. Against a build with
`trans_validate` bypassed: **five fail, the control passes.** These tests are
instrumented by construction and are deliberately not promoted to an
authentic claim.

---

## 4. The sprite-flash correction

`load_scene` performs the OAM DMA itself, in forced blank, before unblanking,
via `OAM_DMA_NOW`.

**Do not remove it.** Without it the first visible frame of every scene load
is drawn from the previous map's OAM — one frame, 16.6 ms, of the player and
NPCs at their source-map positions. The steady-state NMI DMA sequence is
**unchanged**; the macro expands to exactly the instructions the handler
already had, so the vertical blank pays nothing.

**It is deliberately not in `ppu_render_on`.** That file is shared with the
diagnostic ROM, and putting it there changed 4,093 bytes of an accepted
release artifact.

Regression tests, all three retained:

| Test | Covers |
|---|---|
| `test_the_first_visible_frame_of_a_scene_load_shows_the_new_sprites` | released input |
| `test_a_scene_load_shows_the_new_sprites_with_the_direction_held` | held input |
| `test_entering_an_interior_shows_the_interior_sprites` | a population-changing connection |

**Negative-control evidence.** Against the pre-fix ROM, rebuilt in an isolated
worktree at `ffa7f7a`, all three **fail**; against the fix all three pass.
`tools/investigate_sprite_flash.py` reports **12 stale frames before, 0
after** across six connections both directions over two laps, both input
states, and seven of the ten benchmark populations including the moving
eight-active workload.

---

## 5. Owner validation record

| | |
|---|---|
| Approved comparison revision | `2b750ee` |
| Selected presentation | **Candidate B2** |
| Owner-validated ROM sha256 | `529f0d269ab8f05fc988b1d4d78046f02a3405af0999b76cd40e5d5c52174e88` |
| Preserved at | `evidence/owner-validation/candidate-b2-slow-fade.nes` |
| Also preserved | `candidate-a-abrupt.nes`, the alternative the owner compared against |

All four criteria passed for both candidates: sprite flashes eliminated,
transition duration appropriate, visual presentation polished, movement
resumes naturally. Additional observations: none. **The artistic decision is
final.**

`test_the_owner_validated_rom_is_preserved` checks the bytes, not the claim.

**This is owner-validated presentation, not engineering qualification.** The
owner validated how it looks and feels, by hand, on the comparison ROM. The
engineering qualification in §8 is a separate claim about a later build, and
neither substitutes for the other.

---

## 6. Final resource allocations

### Internal RAM — from the linker map

| | bytes |
|---|--:|
| `ZEROPAGE` | 161 |
| `BSS` | 597 |
| `OAM` | 256 |
| `PPUQUEUE` | 256 |
| stack page | 256 |
| **committed** | **1,526 of 2,048** |
| **unallocated** | **522 (25.5%)** |

**The M1-D.0 reservation holds by 10 bytes** (522 against 512). M1-D.1's
share is **19 bytes**. `tools/resource_report.py` reads this from the map and
refuses to run if a segment is unclassified.

### ROM

| | bytes |
|---|--:|
| PRG used | 14,638 |
| CHR | 262,144 |
| ROM file | 786,448 |

---

## 7. Performance measurements

### Transition detection, on step-completion frames

| | cycles |
|---|--:|
| 1 record | 101 |
| 3 records, **worst measured** | **166** |
| per additional record | ~32 |
| 16-record maximum, computed | ~580 |

**0.56% of a frame; 3.7% of the 4,500-cycle reservation.** 29
step-completion frames across all six connections. The 10.4 cycles/frame
average is reported last because it describes no actual frame.

### Presentation intervals

| | frames | ms |
|---|--:|--:|
| final movement step (ordinary walking) | 16 | 266 |
| activation → first visible destination | 39 | 649 |
| **fully black interval — the loader** | **26** | **433** |
| activation → palettes fully restored | 51 | 849 |

**The ~430 ms load is a property of this loader, not a hardware minimum.**
Owner-accepted; no optimization attempted.

### Preserved budgets

`Q_BUDGET_WORLD` = **84**, unchanged. Four-pixel maximum palette seam,
unchanged. 1 px/frame scrolling only. Four 16×16 metasprites per scanline
including the player. The synthetic eight-active / three-rendered envelope
stands, and remains a *qualified synthetic resource envelope* rather than a
production capacity guarantee.

### The historical margin is not a current measurement

**+71 cycles is a HISTORICAL figure and has not been re-measured.** It is
008-C.2's worst three-rendered frame of a 36,232-frame run — 4,571 against
4,642 — taken on a build with **no transition system and no fade**. Earlier
drafts of this handoff said that margin "stands unchanged", which was a claim
without evidence behind it. Corrected.

**The integrated runtime's headroom, measured** (`tools/frame_budget.py`,
complete-frame accounting, state 9 — eight active, three rendered, moving):

| | cycles |
|---|--:|
| worst measured condition (walk south), main side | 23,580 |
| **idle on that frame** | **4,829 (16.2%)** |
| overruns / unaccounted cycles, every condition | **0 / 0** |
| **against the 4,500-cycle reservation** | **+329** |

Two qualifications, both load-bearing:

1. **Smaller sample than the historical figure** — seven routed conditions,
   not 36,232 frames with 1,200 instruction-level samples. Not an exhaustive
   worst case.
2. **It excludes transition detection**: these routes run on the benchmark
   map, which carries zero transition records, so `trans_check` early-exits.
   Composing it with the 166-cycle step-completion cost on a three-record map
   leaves roughly **+180**, and that composition is arithmetic over two
   measurements rather than one measured frame.

**Transition detection is charged against the future-system allocation**: 166
of 4,500 cycles, 3.7%. No optimization work was undertaken and none is
proposed.

---

## 8. Regression and gate results

### The authoritative gate — one run, `make test-parallel`

```
  tests expected / executed  630 / 630
  passed                     630
  failed                       0
  errored                      0
  skipped                      0
  expected failures            0
  unexpected successes         0
  TOTAL WALL CLOCK          1122.4 s
  parallel efficiency         0.82
  ROM SHA-256               97597124...  (identical before and after)

  VERDICT: PASS -- 630 tests, every one with a terminal outcome of pass,
           inventory reconciled, artifacts unchanged
```

Every §7 requirement met: the inventory was **dynamically discovered** and
reconciled as set algebra over test identifiers (missing, duplicated and
unexpected are each fatal, because a count alone would pass while running one
test twice and omitting another); **every expected test executed exactly
once**; **every terminal outcome successful**; **zero** failures, errors and
skips; and the ROM, map and debug artifacts were **unchanged** before and
after.

Zero skips is the part worth checking rather than assuming: `make test-quick`
reports four skips by design, and the gate recipe begins `unset JRPG_QUICK`
so the three stability runs and the gate-path inertness check all execute.

**Determinism:** `make validate` and `make world-validate` both performed a
complete second build and compared byte for byte — **identical** for the
diagnostic ROM, the production ROM, and every PRG and CHR image.

### Four verification defects found and fixed during this qualification

Both were **sampling-timing faults in the tests**, not ROM defects, and both
were exposed by the ramp getting longer:

1. `test_repeated_transitions_do_not_accumulate_corruption` and
   `test_the_fade_restores_the_authored_palettes_exactly` waited
   `run_frames(40)` — enough for the superseded six-frame fade (26 blank + 6),
   not for the approved twelve-frame one. The first failed reporting
   `fade_level 4`, which reads like palette corruption and was a sample taken
   mid-fade.
2. Having fixed that, they then read the palettes **one brightness row dark**.
   `fade_level` reaching 0 is a main-thread write; the full-brightness palette
   it queues does not reach PPU memory until the next vertical blank. Both now
   wait on `fade_level == 0` **and** `ppubuf_len == 0`.

A fixed frame count is unreliable here and `CLAUDE.md` already says so. Both
sites now wait on the ROM's own completion state.

3. **The Mesen harness asserted map format version 2** after M1-D.1 moved it
   to 3, so the authentic qualification failed on four maps for a reason
   unrelated to the ROM. Mesen's sandbox cannot read the build config, so the
   literal must live in the harness; `HostHarnessFormatVersion` now compares
   it against `config/engine-demo.json`.
4. **The stress run's "screen is not blank" check had been reading
   off-screen nametable space since M1-C** — a fixed address that was the
   screen's middle row only while the view stepped by regions. 660 of 825
   fully rendered samples read a uniform row of tile 0 while the screen
   showed a good scene. It now samples `emu.getScreenBuffer()`.

**And one genuine engine defect**, which is recorded in §4 of
`M1D1_REPORT.md` rather than here because it was the ROM and not the tests: a
walked transition did not reset `demo_region`, so arriving in a map with
fewer regions than the inherited index placed the viewport outside the
destination. Found by the 18,100-frame authentic stress run, 4,200 frames in,
after every targeted transition test had passed.

---

## 8a. New verification added by this assignment

| Class | Tests |
|---|--:|
| `HostTransitionCompilerValidation` | 12 |
| `HostApprovedFadeRamp` | 5 |
| `EmulatedMalformedTransitionRecords` | 6 |
| `HostHarnessFormatVersion` | 1 |
| `EmulatedTransitionLifecycle` | 7 |
| `EmulatedTransitionSpriteComposition` | 3 |

Covering every §5 item: map format and compiler validation, destination
validation, multiple entrances, reciprocal transition suppression, held and
released directional input, destination placement and facing, repeated
traversal, invalid transition handling, camera and terrain reconstruction, OAM
and VRAM lifecycle, entity cache reinitialization, exact palette restoration.

---

## 9. Authentic Mesen evidence

**Complete run: 33 items, 1,305 checks, 0 items failed.** Pinned Mesen 2.1.1.

| item | checks |
|---|--:|
| `world-transitions` | **97** |
| `world-render` | 104 |
| `world-entities` | 134 |
| `world-player` | 72 |
| `world-seam` | 25 |
| `world-stress` (18,100 frames) | 23 |
| `world-timing` | 13 |
| `world-scroll` | 13 |
| `capture-transition` | 4 |
| the save, determinism and diagnostic items | the balance |

`mode-guard` reports two failed checks **by design**: it is the negative
control that deliberately violates an execution-mode rule and exits 95, and
the suite counts that as its expected outcome. A run in which it *passed*
would mean the mode separation had stopped being enforced.

`tools/container/harness/qualify_world_transitions.lua`, **authentic mode** —
no memory writes, no injected state, no cheats, no save states. Every
transition happens because the player walks onto a trigger.

It qualifies **the approved production presentation**, which is now the only
one the ROM has; the two style-parameterised runs it replaced can no longer
be expressed because there is no style to pass.

Routes are generated from the authored maps by breadth-first search over the
same collision classification the compiler validates with — six false failures
during development came from hand-written button sequences a map edit had
invalidated.

**What only Mesen can answer:** whether a frame is *actually black* and
whether a colour flashes. The Python emulator models PPU memory and registers,
not video.

---

## 10. Remaining limitations

1. **522 bytes of internal RAM free — a 10-byte margin** over the M1-D.0
   reservation. The binding resource constraint on M1-D.2: three more bytes
   of per-entity state across twelve slots would breach it.
2. **The ~430 ms scene load is unoptimized.** Owner-accepted, and a property
   of this loader rather than a hardware minimum.
3. **A walked transition always opens the destination at region 0.** Correct
   for a diagnostic region selector, and the fix for a defect the stress run
   found. A future design wanting a different arrival region is a deliberate
   change with a test to update, not an oversight.
4. **Arrival suppression is not load-bearing in this topology.** No arrival
   tile is also a trigger, so it is verified as a state machine rather than
   through observed behaviour; the test asserts the topology fact, so
   authoring an overlap makes it say so.
5. **No production NPC behaviour, visibility management or activation
   policy.** 42.1% of sustained frames render more than three NPCs because
   nothing stops the fixture's NPCs wandering into view. M1-D.2's subject.
6. **Six connections, four maps, benchmark populations, one tileset.** A
   demonstration topology with no production art.
7. **No interaction, dialogue, conditional connection or locked door.** Not
   authorised.
8. **The Mesen transition check cannot see a one-frame OAM staleness** — its
   video and sprite samples are a frame apart. That is recorded in the
   harness, and `EmulatedTransitionSpriteComposition` under the Python
   emulator is what covers it.
9. **Physical hardware validation has not been performed** for any of this.
   Every claim here is host-verified or emulation-verified, never
   physically verified.

---

## 10a. Final ROM identities and commit

| artifact | sha256 |
|---|---|
| **`build/jrpg-engine-demo.nes`** (production) | `97597124923ca473f0d6d23f2c1df355e70b7a7a44a2b6630d2d2eb9ecd8238c` |
| `build/m0-diagnostics.nes` | **commit-dependent — see below.** `make build` at the revision; content pinned by `HostDiagnosticRomUnchanged` |
| `evidence/owner-validation/candidate-b2-slow-fade.nes` | `529f0d269ab8f05fc988b1d4d78046f02a3405af0999b76cd40e5d5c52174e88` |
| `evidence/owner-validation/candidate-a-abrupt.nes` | `d1a05292ed0b42635fd212c635cfc9e9dc715157e66b67354d2d0d692c60b935` |

**Both ROMs build deterministically** — `make validate` and
`make world-validate` each performed a complete second build and compared the
ROM, PRG and CHR byte for byte.

### Why the diagnostic ROM's hash moved, and which value is authoritative

An earlier version of this handoff recorded the diagnostic ROM as
`73ba591f…`, and the closing message reported `22816cba…`. Both were real
builds; the discrepancy is structural, not a transcription error.

**The diagnostic ROM embeds an 8-byte build identifier derived from the git
commit** (`src/diagnostics/status.s` and `menu.s` display it). So its hash is
a function of the commit that contains it, and **cannot be recorded inside
that commit** — writing the hash changes the tree, which changes the commit,
which changes the hash. `73ba591f…` was built from the working tree *before*
the closure commit; `22816cba…` was built after it, at revision `4794715`.

**The production ROM does not embed the build identifier**, which is why its
hash at revision `4794715` — `4674e57e…` — was identical before and after that
commit, and can therefore be recorded in the commit that produces it. That
asymmetry is the whole explanation. (The production hash in the table above is
`97597124…`, which is a *different revision*: `trans_validate` changed runtime
bytes. Both are correct for their own revision, which is exactly why every ROM
hash in this project must be quoted with the revision it belongs to.)

**Authoritative rule, replacing both recorded values:** the production ROM
hash is quoted directly because it is reproducible from the committed tree.
The diagnostic ROM's hash is **not quoted as a fixed value**; it is obtained
by `make build` at the revision in question, and
`HostDiagnosticRomUnchanged` is what pins its *content* — it asserts the ROM
differs from the accepted release only in those 8 identifier bytes, which is a
stronger and stable claim than any single hash.

**Preserved, as §7 requires:** `release/` and `release-demo/` — the accepted
M1-C release packages — are untouched, and the diagnostic ROM differs from its
accepted release only in its 8-byte build identifier
(`HostDiagnosticRomUnchanged`).

### Branch and push status, corrected

| | |
|---|---|
| Owner-approved comparison revision | `2b750ee` |
| Branch | `m1d-map-transitions` |
| Merged | **no** — `main` is still at `9161f6c` |
| Tags | **none altered** |
| Pushed to `origin` | **yes** — `https://github.com/uestraven/jrpg-engine.git` |

**This corrects an earlier statement.** Previous messages said "nothing
pushed". I never executed `git push`, and that is what those statements
actually described — but they asserted repository state, and the repository
state is that the branch IS on `origin`. The remote-tracking reflog records
`update by push` for `4794715`, `2b750ee`, `ffa7f7a` and earlier commits, and
`git branch -vv` shows the local branch level with `origin`, not ahead of it.

The pushes were therefore performed outside this session. I cannot attribute
them further than that, and I am not treating their existence as authorisation
for anything: **no merge has happened and none will be initiated without
explicit owner instruction.**

---

## 11. What must not be reopened

* The approved ramp and the twelve-frame presentation.
* The forced-blank OAM flush.
* `trans_validate`, and the rule that a transition commits nothing until it
  passes.
* The steady-state NMI DMA sequence.
* `Q_BUDGET_WORLD` = 84 and the queue-refusal contract.
* The accepted four-pixel seam boundary, camera synchronisation, the movement
  parameters and the queue integrity contract.
* The 4,500-cycle future-system reservation.
* The diagnostic ROM's bytes, and the accepted M1-C release package.
