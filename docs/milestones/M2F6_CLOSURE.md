# M2-F.6 — Resonance: milestone closure

Assignment 026-H. **Administrative closure only**; §5 authorises no new
production engineering, and none was performed.

Engineering state recorded at the revision in §2. Executive validation
**10 of 10 PASS**, command-visibility revalidation **3 of 3 PASS**, outstanding
acceptance blockers **none**.

---

## 1. The accepted production artifact

| | |
|---|---|
| Package | `release-celestina-026gr1/` |
| ROM | `celestina-jrpg.nes` |
| **SHA-256** | **`c87289d8914d1631db6268f9cd64c21c6cd6ffc3d1d2b166ca0051958751fbeb`** |
| Manifest | `celestina-jrpg-manifest.json` |
| Built by | `game/celestina-demo/build-game.sh` |

Verified two ways: against the package's own `SHA256SUMS.txt` (20 of 20 files
OK, 0 failed) and against the artifact the build produced. **Reproducibility**
was established by `build-game.sh qualify`'s complete second build, which
reported `IDENTICAL c87289d8…`, and again from the tag in §9.

The engine demonstration ROM is `3177e65c…`, reproduced byte-identically by
`make world-validate` (`nes`, `prg` and `chr` all `identical`). It is an
internal engineering and regression resource and is **not** an Executive
playtesting target — 025-E-R1's game-first policy.

## 2. The accepted production-source revision

| | |
|---|---|
| Branch | `m2f6-resonance` |
| Revision | **`431c76d373c1ba7472d91e0336f50eb448925967`** |
| Tag | `m2f6-complete`, annotated, **local only** |

## 3. Technical qualification and Executive acceptance

The milestone's qualification is **compositional**, and §5 requires complete
gate results and subsequent targeted qualification be distinguished. They are:

### 3.1 The complete protected inventory

| Tier | Result |
|---|---|
| Engine gate, complete inventory, zero skips | **see §4** |
| Game regression, four modules | **88 of 88** |

### 3.2 Targeted qualification after 026-F-R1

Each of these was run against the artifact it names, and no unaffected
experiment was repeated.

| Run | Result | Revision |
|---|---|---|
| Engine Mesen | **54 items, 3,665 checks, 0 failed** | `3177e65c…`, attribution read from each item's own `rom_sha256` rather than assumed |
| Game Mesen | **25 items, 2,491 checks, 0 failed** | `c87289d8…` |
| Engine host tier | **777 of 777** | `431c76d` |
| Engine tool tier | **64 of 64** | `431c76d` |
| Engine battle suite | **120 of 120** | `431c76d` |
| Water vblank margin | **109 cycles**, 1,308 rendering-enabled writes, **0 outside vblank** | `3177e65c…` |
| Determinism, engine | byte-identical, `make world-validate` | `3177e65c…` |
| Determinism, game | byte-identical, complete second build | `c87289d8…` |

### 3.3 Executive acceptance

Recorded by Headquarters in 026-H: validation 10/10 PASS, command-visibility
revalidation 3/3 PASS, no blockers. The packages the Executive played are
preserved unmodified — see §6.

## 4. Regression inventory reconciliation

See the gate record appended at §4a. The runner reconciles the inventory as
**set algebra over test identifiers** — missing, duplicated and unexpected are
each fatal — because a count alone would pass while running one test twice and
omitting another.

## 5. Acceptance criteria, negative controls and retained limitations

### 5.1 Criteria

| Series | Criteria | Disposition |
|---|---|---|
| 026-B | four feasibility checks | PASS — two authentic, two instrumented, and said which |
| 026-F | the Resonance rules R01–R19 | qualified, `M2F6_QUALIFICATION.md` |
| 026-F-R1 | the reaction announcement, the accessible encounter, five architecture confirmations | `M2F6R1_ARCHITECTURE_CONFIRMATION.md`, each with its sentry test |
| 026-F-R2 | the WREN substitution | both party combinations verified through **authentic controller input** |
| F6-UI-001 | UI01–UI10 | `M2F6R1_REQUALIFICATION.md` §9.7 |
| 026-G-R1 | CV01–CV08 | `M2F6R1_REQUALIFICATION.md` §10.5 |

### 5.2 Negative controls

**Fourteen live patches in `run_resonance_controls.py`**, plus three listed as
UNREACHABLE with a measured reason and two RETIRED with a reason. A
qualification citing a control count must cite those two tables with it.

| | |
|---|---|
| Discriminating | `randomside`, `statusslot`, `markonmiss`, `selftrigger`, `expirywrap`, `reactiondraws`, `announceperentry`, `invisiblemark`, `statusxsite`, `menucategory`, `cmdcursorrow` |
| Unreachable, **measured** | `markonnegated`, `remarkafter`, `repeateval` — each with its sentry test in `HostResonanceControlReachability` |
| Retired, with a reason | `recursivesecondary`, `prematurereaction` |

Both mandatory checks — 020-G §4 — pass from the gate:
`HostNegativeControlAnchors` and `HostPythonDriverControlAnchors`, 35 of 35
including the directory-completeness check and the exempt table.

### 5.3 Retained limitations

Accepted, not outstanding.

1. **No victory, defeat or escape.** A wiped party idles forever; leaving and
   re-entering is the authentic remedy and refreshes MP and HP.
2. **A defeated enemy does not disappear** and the background is not restored.
3. **No battle rewards and no result write-back.** `pty_*` is not written by a
   battle, which is what makes re-entry a refresh.
4. **Resonance presentation is the weakest of the three events.** The reaction
   announces itself on the message line; the marker artwork and a distinct
   reaction effect are deferred.
5. **All balance parameters are provisional**, including every Resonance
   probability and bonus. The WREN FLURRY substitution is **provisional
   demonstration content**, not progression or balance approval.
6. **Mark application needs a surviving target.** On FOUR HARES the creature
   that would carry a mark dies to the applying hit — a content finding, which
   is why the playtest instructions open with THE WARDEN.
7. **An enemy GROUP attack is unreachable** — `validate_abilities` refuses a
   group-target ability in a behaviour list, so SEQ05 is asserted on the party
   side of the same producer.
8. **The enemy painter's one-frame margin** is accepted for the current
   workload only; a new per-frame VRAM producer must re-measure it.
9. **Simultaneous production text rendering and world streaming is not
   authorised** — a measurement, not an optimization, is what is missing.
10. **Far-call nesting is designed safe and not qualified**; production must
    not nest.
11. **`act_mark_roll` is written and never read** — see §7.
12. **The rendered tearing criterion is replaced by instruction-level mapper
    timing qualification under an explicit architectural exception**, and the
    reason Mesen's output is indistinguishable remains unknown.
13. **The diagnostic NPC benchmark populations are still on SELECT** in the
    engine demonstration — inherited behaviour, carried forward as a
    maintenance obligation before a demo release.
14. **`attr_buf`, `scene_tmp`'s upper 15 bytes and `str_sel` are dead
    allocation**, retained by decision D3.
15. **The harness capture slugs name the engine roster**, so a Celestina run
    writes `iface-command-rowan.png` for CELESTINA. The harness is left alone
    because an accepted record cites those CRCs by name; the playtest package
    renames them by party slot.
16. **Two historical M2-F.2 candidate packages carry a `PACKAGE.json` that has
    never matched its own `SHA256SUMS.txt`.** Every ROM, manifest and capture
    verifies; the metadata discrepancy is reported rather than regenerated.

## 6. Preservation

Every previous release package verifies against its own manifest, unmodified:

| Package | Files | Result |
|---|---|---|
| `release-celestina-025f/` | 4 | 4 OK, 0 failed |
| `release-celestina-025fr2/` | 6 | 6 OK, 0 failed |
| `release-celestina-025g/` | 3 | 3 OK, 0 failed |
| `release-celestina-en001b/` | 7 | 7 OK, 0 failed |
| `release-celestina-m2f5/` | 51 | 51 OK, 0 failed |
| `release-celestina-026f/` | 12 | 12 OK, 0 failed |
| `release-celestina-026fr1/` | 18 | 18 OK, 0 failed |
| `release-celestina-026fr2/` | 19 | 19 OK, 0 failed |
| **`release-celestina-026gr1/`** | **20** | **20 OK, 0 failed** |
| `release-m2d/`, `release-m2e/`, `release-m2f4r2/`, `release-m2f5/` | 106 | all OK, 0 failed |

The preserved ROM lineage, each still byte-for-byte what its record says:
`4e83f70a…` (025-F-R2) → `e9ec3411…` (026-F) → `408adf25…` (026-F-R1) →
`b47e7f4d…` (026-F-R2) → **`c87289d8…` (026-G-R1, accepted)**. Eleven game
evidence directories are retained, including `evidence-026f`, `evidence-026fr1`
and `evidence-026fr2ui`, each from the candidate whose name it carries.

## 7. The production resource ledger, finalised

Ratified by 026-H §3 and **measured on the accepted artifact**, not restated:

| Resource | Occupied | Ceiling | |
|---|---|---|---|
| Bank 4 (BANK04) | **4,056** | **4,056** | ratified; zero remaining |
| Bank 5 (BANK05) | **5,363** | **5,363** | ratified; zero remaining |
| Bank 6 (BTRES) | **4,049** | **4,100** | 51 remaining |
| Bank 63 (CODE+RODATA+WORLD2+WORLDRO2) | **4,269** | **4,269** | ratified; zero remaining |
| Bank 62 (WORLD+WORLDRO) | **6,879** | existing authorisation | unchanged |
| Combat overlay | **246** | 288 | **42 protected** |
| Permanent RAM, committed | **1,628** of 2,048 | — | unchanged |
| — reservation draw | **105** of the 124 authorised | — | **VERDICT: HELD** |
| — unreserved surplus | **13** | must stay 13 | intact |
| CHR | 5 units occupied, the Resonance tiles inside the existing sprite reservation | — | retained |
| Palette | no additional allocation | — | — |

Bank 63's 4,269 and the overlay's 246 + 42 = 288 are **link-time assertions**,
not prose: `ram_world.s` asserts `CBV_SIZE = 246`, `CBV_SPARE = 42` and
`CBV_SIZE + CBV_SPARE = BOV_SIZE`.

**Zero new permanent RAM across the whole of 026** — `git diff 724faa4..HEAD --
src/world/ram_world.s` contains no `.res` change, so every `cb_*`, `act_*` and
`bt_char_*` addition is an `=` alias over the already-approved overlay or a
bank-6 table.

### 7.1 Withdrawn allowances

026-H §3 withdraws the unused temporary feasibility and corrective-engineering
allowances. The one with a name is **`act_mark_roll` at `cbv_base + 197`**:
026-B's feasibility design stored the mark roll for a later read, and the
shipped `reso_mark` consumes its draw immediately, so the byte has **one writer
(the per-action clear in `combat.s`) and zero readers**.

It is **not reclaimed** — removing it would shift every overlay field above it,
which is production engineering §5 forbids — and it is **not available**: the
246/42 ledger stands as ratified, and reusing the byte needs a new
authorisation like any other draw. Recorded as limitation 11 so it cannot be
mistaken for spare capacity, the `bt_mark` discipline applied to an allowance.

## 8. Carry-forward

`M2F7_HANDOFF.md` transfers knowledge and **authorises nothing**. The mandatory
requirements 026-H §4 names are recorded there, under M2-F.7, BPI-002, combat
balancing and M2-F.8.
