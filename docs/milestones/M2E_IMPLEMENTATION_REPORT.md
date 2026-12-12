# M2-E implementation report — the scene-specific RAM overlay

**Assignment 021-B.** The approved 288-byte BSS overlay between exploration and
battle, implemented, with the targeted engineering qualification §6 requires.

**NO COMBAT IS IMPLEMENTED.** No roster, no enemy record, no turn order, no
action queue. M2-E is a memory mechanism.

**THIS IS NOT FINAL M2-E QUALIFICATION.** §9 reserves the frozen-revision full
regression and Mesen gate for 021-C, and it has not run. Nothing here may be
cited as M2-E's qualification result.

---

## 1. The implemented architecture

| | |
|---|---|
| mechanism | **`=` aliases in `src/world/ram_world.s`** over storage already reserved there (decision D1) |
| range | **`$04A2–$05C1`**, exclusive end `$05C2`, capacity `$0120` = **288** (decision D4) |
| physical RAM added | **zero** |
| new linker regions | **none** |
| relocated declarations | **none** |
| reclaimed allocations | **none** — D3 retains `attr_buf`, `scene_tmp` and `str_sel` |
| entity arrays, 16-byte battle state | **outside the overlay** (D5, D6) |
| new permanent ownership variable | **none** — the boundary reuses `bt_phase` |

Three source changes carry it, and nothing else in the engine moved:

1. **`ram_world.s`** — the two aliases, the capacity constants' consumers and
   thirteen link-time assertions.
2. **`world.inc`** — `BOV_SIZE`, `BOV_BASE_ADDR`, `BOV_END_ADDR` as constants,
   and `.global bov_base, bov_last`.
3. **`demo.s` and `battle_entry.s`** — the structural scene-return boundary.

### Why aliases, and why not a second linker region

Invariant 1 says `ram_world.s` is the only place storage is *reserved*, and
nothing added here reserves anything. The precedent is `chr_readback =
scene_tmp`, in that file since M1-B.

The idiomatic ld65 alternative — a second `MEMORY` region starting at the same
address with its own `bss` segment — **was rejected, and the reason is not
style**. Two regions covering one range are invisible to ld65's overlap
checking *by construction*: the linker cannot distinguish a deliberate overlay
from a mistake, so the one tool that would catch a 289th byte stops working.
Thirteen assertions take its place and the check moves from "nobody is looking"
to "the build fails".

---

## 2. The overlay alias definitions

```
bov_base      = attr_shadow                  ; $04A2, first byte
bov_last      = attr_stage_part + 16 - 1     ; $05C1, last byte INCLUSIVE
BOV_END       = bov_base + BOV_SIZE          ; $05C2, exclusive end
BOV_SIZE      = 288                          ; world.inc
BOV_BASE_ADDR = $04A2                         ; world.inc
BOV_END_ADDR  = $05C2                         ; world.inc
```

**The capacity lives in `world.inc` and the addresses in `ram_world.s`, and
that split is forced rather than chosen.** A constant cannot be imported across
modules the way a label can, so a battle-side consumer can only see
`BOV_SIZE` if the include defines it; the address-valued names are the opposite
case and are `.global`.

### The thirteen assertions

| | asserts |
|---|---|
| 3 | the base is **exactly `$04A2`**, the exclusive end **exactly `$05C2`**, the capacity **exactly `$0120`** — as **literals**, because a derived assertion would follow the declarations if they moved, which is the failure it exists to catch |
| 4 | the four physical members are contiguous and **exactly fill** the range |
| 5 | every battle-side alias is contained, with `bov_last` tested against the inclusive end so an off-by-one in either direction fails |
| 2 | `act_pending` is still the byte immediately **below** and `ent_def` immediately **above**, so a boundary sentinel cannot quietly end up watching an unrelated address |

### The physical layout, unchanged

```
  $04A1   act_pending        1   lower boundary sentinel, NOT in the overlay
+-$04A2-$05C1  THE OVERLAY, 288 bytes ----------------------------------------+
| $04A2-$0521  attr_shadow      128   reconstructed completely                |
| $0522-$05A1  attr_mirror      128   reconstructed completely                 |
| $05A2-$05B1  attr_stage        16   explicitly invalidated                   |
| $05B2-$05C1  attr_stage_part   16   explicitly invalidated                   |
+-----------------------------------------------------------------------------+
  $05C2   ent_def[0]         1   upper boundary sentinel, NOT in the overlay
```

**The battle-side interface is a base, a size and a last byte, and that is
all.** §3 forbids speculative combat structures, so what occupies the capacity
is a later milestone's decision.

---

## 3. Scene ownership and the transfer points

| # | phase | owner | routine-level transfer point |
|--:|---|---|---|
| 1 | exploration | exploration | — |
| 2 | exploration fade-out | **exploration** | `battle_enter` → `fade_out` |
| 3 | transfer in | *nobody* | — |
| 4 | battle acquisition and initialisation | **battle** | `battle_init_state` |
| 5 | composition, execution, recomposition | battle | `battle_compose`, `battle_frame` |
| 6 | battle fade-out | battle | `battle_fade_out` |
| 7 | battle release | *nobody* | `battle_restore` |
| 8 | exploration reconstruction | exploration | `load_scene` → `stream_init`, `stream_prepare_scene` |
| 9 | resumed exploration | exploration | `bt_phase` → `BT_PHASE_OFF`, after `load_scene` and the fade |

**Phase 2 retains EXPLORATION ownership, and that is not a technicality.**
Measured: **zero accesses of any kind** to the 288 bytes during the exploration
fade-out, because `fade_apply` reads the loaded map's palettes and touches none
of the attribute machinery. A battle-side write there therefore has no visible
consequence whatever — which is exactly why the premature-acquisition control
has to detect ownership directly.

### Enforcement is structural, with no new storage

1. **`battle_enter` does not return until the battle is over.** While it runs,
   `stream_update`, `stream_column`, `stream_row` and `attr_track_owner` are
   **not called** — not suspended by a flag, not called. A guard can be
   forgotten; a loop that never calls a routine cannot be.
2. **The return boundary** (§4) stops exploration resuming before
   reconstruction.
3. **Static tests** forbid the cross-references: `stream.s` and `renderer.s`
   may name no battle-side alias, and the battle-side consumer may name no
   exploration symbol in the range.

**The NMI is untouched and no overlay operation is added to it.** Its whole
call tree — `queue_flush`, `input_poll`, `apu_tick` — touches `ppu_queue`,
`oam_buffer`, the pads, the frame counters and `audio_*`, and **not one byte
inside `$04A2–$05C1`**. The far-call cadence, bank restoration and the
non-nested boundary are all unchanged; the overlay adds no call of any kind.

---

## 4. The structural scene-return boundary

### What was wrong

`battle_restore` returns through `handle_input` into `world_main`'s steady
path, and `trans_pending` is not set — so the frame ran to completion before
`main_loop` reconstructed anything. Measured instruction-level on the accepted
baseline `fad70a8` (rebuilt and hash-verified as `76f9d9fb…`):

> **ELEVEN steady-state exploration routines executed in the transfer window**
> — `player_update`, `interact_update`, `npc_tick`, `ent_update_all`,
> `camera_update`, `stream_update`, `camera_commit`, `ms_begin`,
> `player_draw`, `ent_draw_all`, `ms_end` — in both the non-scrolling and the
> scrolling scenario, and with a direction held through the exit.

### What was implemented

* `battle_restore` **leaves `bt_phase` at `BT_PHASE_EXIT`** instead of clearing
  it.
* `world_main` tests `bt_phase` **between `handle_input` and `player_update`**
  and branches back to `main_loop`.
* The reload branch clears it to `BT_PHASE_OFF` **after `load_scene` and the
  fade** — the phase 8 → 9 boundary.

| requirement (§4.1) | how it is met |
|---|---|
| no continuation into `player_update` | the guard precedes it; `player_update` is the first consumer |
| no later interaction, NPC, camera or streaming simulation | they are all below the guard |
| nothing added before `water_tick` | the guard is after `handle_input`, which is after `water_tick`; a host test asserts `wait_frame` and `water_tick` are still adjacent |
| `trans_pending` not misused | untouched. Its own early-out is **below** `player_update` and `interact_update`, so overloading it would have left two consumers running |
| no stack manipulation | none; an ordinary conditional branch |
| no new permanent ownership variable | none; `bt_phase` already meant "a battle scene exists" and only *when* it stops meaning that changed |

### Evaluated against the map and region selection paths, as §4.1 requires

**The assessment's proposal — testing `demo_redraw` — was not implemented.**
`handle_input` sets `demo_redraw` for the diagnostic map selector and the
region selector too, so that guard would also have cut their frames short.
Those paths are accepted behaviour. `bt_phase` is non-zero outside a battle
only on the return frame, so the selectors are **unaffected** and keep running
their frame out exactly as before.

### One correction, found by the test suite

**Clearing `bt_phase` before `load_scene` is wrong, and was the first
attempt.** It then reads `BT_PHASE_OFF` through the ~27 frames the scene load
spends in forced blank, and `support.leave_battle` polls exactly that byte to
decide a battle is over — so it returned mid-reconstruction and sampled
`ppu_mask` 0 and `chr_r0` 8 against 10. **Three M2-D tests failed on a correct
boundary.** This is the documented "`demo_redraw` indicates a *requested*
redraw, not a completed scene" trap reached from the other side: `load_scene`
clears `demo_redraw` at its own top, so by then that is no readiness signal
either.

### Termination, asserted rather than trusted

The guard branches **backwards**. It fires only while `bt_phase` is non-zero
outside a battle, and `main_loop` makes progress only if `demo_redraw` is also
non-zero. `battle_restore` is the single producer of that state and sets
`demo_redraw` in the same routine, so the redraw branch always runs and always
reaches the clear. `HostSceneReturnBoundary` asserts that coupling, so it
cannot be broken silently into a spin.

### The execution-lifecycle oracle (§11G), and two corrections to its design

`tools/qualify_scene_lifecycle.py`. It asserts **that the prohibited code did
not run**, not that memory survived — because the 021-A investigation measured
that the continuation frame reads none of the 288 bytes, so a corruption oracle
answers "no defect" on a build with no boundary at all.

| | baseline `fad70a8` | this build |
|---|--:|--:|
| phase A, prohibited entries | **11** | **0** |
| phase B, reconstruction entries | 7 | 7 |
| window closed (`load_scene` reached) | yes | yes |
| verdict | **FAIL** (required) | **PASS** |

**Correction 1 — the window.** §11G proposed
`[battle_restore, stream_prepare_scene return]`. That produces **false
positives**: `load_scene` itself calls five prohibited routines, three of them
*after* `stream_prepare_scene` returns. The window is
`[battle_restore entry, load_scene entry)`, and `load_scene`'s dynamic extent
is tracked by **stack pointer** so every routine it calls at any depth is
inside it. §4.1 requires the oracle distinguish reconstruction from
steady-state simulation; this is how.

**Correction 2 — the reconstruction inventory, reconciled not assumed.**
§4.1 requires the monitored inventory be reconciled against measured counts.
Phase B's seven entries are exactly:

| routine | × | why |
|---|--:|---|
| `camera_update` | 1 | `camera_init` calls it |
| `camera_commit` | **2** | once as `camera_init`'s tail call, once from `load_scene` after the scene is drawn |
| `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end` | 1 each | `load_scene`'s closing composition, so the first restored frame carries the player and the NPCs rather than parked OAM |

A first version of that table guessed `camera_commit: 1` and omitted
`camera_update`, and the oracle **failed on a correct build** — which is the
right failure: the inventory is part of the contract.

**Reconciling 11 against 021-A's 12–13.** The assessment's trace monitored a
wider set that also counted `attr_track_owner` and, on a scrolling map,
`attr_set_owner`. Those are streamer internals rather than steady-state
simulation: 11 + 1 = 12 on the boot map, 11 + 2 = 13 on a scrolling map. Both
figures are correct for what they counted.

---

## 5. Reconstruction and invalidation

**The contract is 256 reconstructed plus 32 safely invalidated. It is NOT 288
rewritten, and §4.5 says claiming that would be false.**

| field | bytes | disposition | mechanism |
|---|--:|---|---|
| `attr_shadow` | 128 | **reconstructed completely** | `stream_prepare_scene` writes all 128 |
| `attr_mirror` | 128 | **reconstructed completely** | its `copy_mirror` pass copies the shadow |
| `attr_stage` | 16 | **explicitly invalidated** | `stream_prepare_scene` clears `str_staged`; `stream_column` fills all 16 before setting it again |
| `attr_stage_part` | 16 | **explicitly invalidated** | same gate, same discipline |

`tools/qualify_overlay_reconstruction.py`, three rounds on the overlay fixture
whose battle-side writer produces the hostile state with real 6502
instructions:

| § | proof | result |
|---|---|---|
| returning loads reconstruct all shadow and mirror bytes | per-byte write tracking between `load_scene`'s entry and its return | **128 of 128 and 128 of 128, every round** |
| `str_staged` invalidated before any relevant consumer | read at reconstruction's end and at each later `attr_track_owner` entry | **0, every round** |
| staging arrays completely initialised before their first permitted read | per-byte: a read of a byte not written since the load is a violation | **0 violations** |
| every path capable of reading staging data respects the contract | the reading program counters are **collected, not assumed** | enumerated; no unexpected reader |
| subsequent horizontal and vertical streaming | both axes walked after each return | **+18 to +20 columns, +20 rows; `str_failed` 0, `str_overflow` 0** |

**No redundant clearing was added.** §4.5 forbids adding one to simplify a
test, and none is needed: the existing `stream_init` + `stream_prepare_scene`
pair already reconstructs 100% of the 256, and the return pays for it anyway
because it reloads the map.

**Retained through the established arrival mechanism**: the current map and
region, the player's metatile coordinates and facing, the arrival record,
transition suppression, interaction clearing, camera derivation and the
authored NPC reset. `EmulatedOverlayArrivalRecord` checks the first five on the
fixture across three rounds, from a position **off the authored spawn** so that
a return silently using the map's own spawn would be visible.

---

## 6. The alias tooling correction (R7)

**An `=` alias was invisible to the project's own symbol table, and had been
since M1-B.**

| | |
|---|---|
| in the ld65 **map** | type **`REA`**; `EXPORT_RE` matches `R?L?[AZ]` and does not match it |
| in the ld65 **debug file** | `type=equ`; `DBG_SYM_RE` matched only `type=lab` |
| consequence | **`chr_readback` was absent from `maplib.symbols()` entirely.** Nothing noticed because only the diagnostic ROM uses it |
| why it mattered now | D1 declares the overlay **as aliases**, and `gen_lua_symbols.py:228` builds the Mesen Lua prelude from the same table — **a Mesen script raises on a symbol not in the prelude** |

### The narrowest reliable mechanism

`parse_dbg_symbols` now also accepts an **address-valued equate**: `type=equ`
**carrying a `seg=` field**. `parse_exports` is untouched, because the map
offers no segment information and widening its type-letter pattern would be
guesswork.

**Narrow by measurement, not by hope.** On the production build there are
**8,313 `type=equ` records and exactly five carry `seg=`** —
`chr_readback`, `bov_base`, `bov_last`, `BOV_END` and `app_main`, all genuinely
addresses. `BOV_SIZE` (288), `PTY_MAX` (4), `ENT_MAX` (8), `Q_BUDGET_BYTES`
(96) and `BT_PHASE_OFF` carry none. §4.3 forbids classifying numeric constants
as storage, and `PTY_MAX` would otherwise have been published as address
`$0004`.

### Tested

`HostAddressValuedAliasVisibility`, six tests: the formerly omitted alias is
visible and still names the storage it aliases; the overlay aliases resolve at
`$04A2` and `$05C1`; ordinary `RLA` and `RLZ` labels are unaffected; **seven
named numeric constants are absent**; `str_sel` resolves at `$0087` through the
debug record; and the Lua prelude lists the new names.

**No physical-memory double counting.** Allocation totals come from the linker
map's **segment sizes**, and the ledger counts `.res` declarations — neither
counts symbols. `HostSceneOverlayDeclaration.test_physical_ram_is_unchanged`
asserts ZEROPAGE 166, BSS 686, OAM 256, PPUQUEUE 256 and committed 1,620.

**`str_sel` is the independent-source case §6.1 asks about.** It is declared
and `.globalzp` but has **no reader or writer anywhere**, so ld65 omits it from
the map entirely; the debug record is the only place its address appears, and
that is where the comparison reads it.

---

## 7. The qualification fixture, and proof of production isolation

`make overlay-fixture` — the **sixth** isolated test build.

| | |
|---|---|
| module | `src/world/overlay_probe.s`, linked only through `WORLD_EXTRA` |
| call sites | two, both `.ifdef ::OVERLAY_PROBE` in `battle_entry.s` |
| overrides | `WORLD_EXTRA`, `WORLD_NAME`, `GEN`, `OBJ` — **all four**, plus `-DOVERLAY_PROBE=1` |
| artifacts | `build/jrpg-overlay-fixture.*`, `build/generated-overlay`, `build/obj-overlay` |
| RAM of its own | **none**, including fixture-only permanent RAM |

### What it exercises

CPU writes to **all 288** bytes through `bov_base`, CPU reads of all 288
compared against the pattern, then a result block in the overlay's **last four
bytes**: magic `$5A`, the pattern index, the mismatch count and the frame
count. The write pass covers those four as well — that is what "all 288" means
— so the result is written afterwards.

**Its bookkeeping lives inside the overlay**, which is sound for the same
reason the overlay works: within a battle the overlay is battle-owned, so it
persists frame to frame. Exploration reclaims it only at `load_scene`, by which
time the probe has stopped running.

**Five patterns, one per battle frame, cycling**: `$00`, `$FF`, `$AA`, `$55`
and **the address's own low byte**. The fifth is *computed* rather than
tabulated, because a constant pattern cannot distinguish a byte that was
written from one that already held that value; `HostOverlayProbeContract`
asserts the constant table stays four entries so a fifth constant cannot
quietly replace it.

**The range is walked as two `absolute,y` chunks** from `bov_base` and
`bov_base + 256`, both derived from the alias, because 288 bytes does not fit
one 8-bit index. A host test forbids a literal chunk base.

### Isolation, proved against the artifact

| check | result |
|---|---|
| the production linker map carries `ovp_init`, `ovp_tick`, `ovp_pattern` or `overlay_probe` | **no** |
| `world.inc` names any test-only symbol | **no** — both symbols are `.import`ed inside their conditionals |
| the probe is in `WORLD_OWN`, the production module list | **no** |
| both call sites use `.ifdef ::` with the global qualifier | **yes, exactly two** — a bare `.ifdef` inside a `.proc` silently never fires |
| `overlay-fixture` is in `tools/isolated_build.sh`'s allowlist | **yes** |

**That last line was caught by an existing test, not by inspection.**
`HostIsolatedBuildTargets` exists because `party-fixture` was missing from the
allowlist and three M2-C controls failed to *build* rather than failing to
discriminate. It flagged `overlay-fixture` immediately.

---

## 8. Targeted test results and inventory

All run on this revision against the ROMs built from it. Raw output is in
`evidence/m2e-impl/`.

| suite | tests | result |
|---|--:|---|
| `test_host_*.py` | **614** | **OK**, 0 failures, 0 skips |
| `test_emulated_overlay.py` (new) | **19** | **OK** |
| `test_emulated_battle.py` | **86** | **OK** |

**CORRECTED HOST-TEST ARITHMETIC** (021-C §9). The figure this report first
gave — "baseline before 021-B was 610" — was wrong twice over: 610 was an
intermediate count taken part-way through this assignment, not a baseline, and
021-A.1 added no host test at all. Measured, with **all** build artifacts
present in every case:

| revision | host tests | |
|---|--:|---|
| `334c5eb` — M2-D closure | **578** | the accepted M2-D baseline |
| `46aa581` — 020-G closure | **579** | **+1**: `test_control_validation_is_mandatory_for_a_qualification` |
| `fad70a8` — the merge, and 021-A's baseline | **579** | tree identical to `46aa581`; 021-A and 021-A.1 added none |
| `f84c86d` — this implementation | **614** | **+35**, all in `test_host_world.py` |

**The host count depends on which build artifacts exist, not only on the
source**, and that is worth recording because it invalidates a careless
comparison. `test_host_memory_map.py`, `test_host_signatures.py`,
`test_host_assets.py` and `test_host_rom.py` generate cases per ROM target, so
a worktree that built only `make world` reports **525** at the very revision
that reports **579** after `make all`. Any inventory figure must state the
build state it was taken in.

### New test classes

| class | tests | what it claims |
|---|--:|---|
| `HostSceneReturnBoundary` | 6 | the guard's position, that nothing was inserted before `water_tick`, that `trans_pending` is unused, the termination coupling, that the phase is cleared only after reconstruction, and that no ownership variable was added |
| `HostSceneOverlayDeclaration` | 8 | centralisation, no second `.res`, the literal addresses, the linked range, member contiguity, alias containment, the boundary bytes, and **physical RAM unchanged** |
| `HostAddressValuedAliasVisibility` | 6 | the formerly omitted alias, the overlay aliases, ordinary labels unaffected, **seven constants absent**, `str_sel` through the debug record, and the Lua prelude |
| `HostOverlayFixtureIsolation` | 6 | all four overrides, the artifact name, absence from `WORLD_OWN`, two globally qualified call sites, no test-only symbol in `world.inc`, and **absence from the production link** |
| `HostOverlayProbeContract` | 5 | no RAM of its own, access only through the alias, a four-entry constant table, no combat structure, two derived chunk bases |
| `HostBaselineRamAddresses` | 4 | the baseline is the whole RAM map, **no declaration moved**, `str_sel` compared through the debug record, and the only new names lie inside the approved range |
| `EmulatedOverlayBattleSideWrites` | 6 | *fixture-authentic* — all 288 written and read back, `$04A2` and `$05C1` explicitly, all five patterns, nothing outside disturbed, the writer absent from production |
| `EmulatedOverlayRestoration` | 5 | *fixture-authentic* — shadow rebuilt and mirror equal to it over four rounds, staging invalidated, streaming recovered on both axes, 81 party bytes, `bt_sel` persisting |
| `EmulatedOverlayOwnershipWindow` | 2 | *fixture-authentic* — only the battle side writes during a battle; **no overlay read in the transfer window** |
| `EmulatedOverlayArrivalRecord` | 2 | *fixture-authentic* — map, region, coordinates and facing restored from **off the authored spawn**; suppression armed at the arrival tile |
| `EmulatedOverlayPoisonInstrumented` | 4 | **INSTRUMENTED** — five poison patterns on the **production** ROM, the sentinels, NVRAM and `$A001` silent, shared infrastructure valid |

### The evidence classes, kept apart

| class | what it is | may it describe unmodified gameplay? |
|---|---|---|
| static | source and linker-map assertions | n/a |
| **fixture-authentic** | the overlay fixture running unmodified, nothing injected | **about the ENGINE**, never about shipped content |
| **instrumented** | writes emulated memory from outside | **NO.** Marked in the class name and docstring |

**The instrumented tests run on the PRODUCTION ROM deliberately.** Only the
fixture has a battle-side writer, so without injection the production overlay
simply keeps exploration's values through a battle and a restoration test on it
would pass whether or not reconstruction happened.

### Qualification matrix items executed

| item | status |
|---|---|
| A1–A14 | **executed** across the four host classes above; A13 (alias visibility) was a prerequisite and is met |
| B1–B8 | **executed**; B7's battle-side CPU coverage of all 288 bytes is the fixture, B8's repeated poisoned transitions are four rounds of five patterns |
| C (lifecycle) | **partially executed** — stationary and scrolling maps, both axes, held input through the exit, four rounds, the first restored frame and the first subsequent streaming. **Not yet: the eastern overworld clamp, all four facings, every environment and formation, and recomposition** |
| D (visual restoration) | **not executed** — the displayed-palette oracle and Mesen items are 021-C's |
| E (full regression and Mesen) | **not executed** — reserved to 021-C by §9 |
| F (timing) | **executed**; §11 below |
| G (lifecycle oracle) | **executed**, and it discriminates on the baseline |

---

## 9. Negative-control results

**All nine discriminate, both halves.** `evidence/m2e-impl/negative_controls.txt`.

| # | control | must FAIL | result | must PASS | result |
|--:|---|---|---|---|---|
| 1 | `bounds` | the **named** static assertion | rejected by `"bov_last is above the approved overlay range"` | — | — |
| 2 | `party` | `test_the_party_survives_every_transition` | 1 genuine assertion failure | `test_the_attribute_shadow_is_rebuilt…` | 1 passed |
| 3 | `early_claim` | `qualify_overlay_ownership.py` | reported FAIL | `EmulatedOverlayRestoration` | **5 passed** |
| 4 | `no_boundary` | `qualify_scene_lifecycle.py` **and** the host coupling test | both failed | `EmulatedBattleReturnLifecycle` | **10 passed** |
| 5 | `no_shadow_rebuild` | `qualify_overlay_reconstruction.py` + the mirror test | both failed | `EmulatedOverlayBattleSideWrites` | 6 passed |
| 6 | `stale_staging` | the reconstruction qualifier + the invalidation test | both failed | `EmulatedOverlayBattleSideWrites` | 6 passed |
| 7 | `shared_service` | `qualify_overlay_ownership.py` | reported FAIL | `EmulatedOverlayBattleSideWrites` | 6 passed |
| 8 | `arrival` | `EmulatedOverlayArrivalRecord` | failed | `test_nothing_immediately_outside…` | passed |
| 9 | `uninitialised` | the probe's verdict **and** the independent pattern check | both failed | `EmulatedOverlayRestoration` | passed |

### The clarifications §7 made mandatory

**Control 3 detects the ownership violation directly, and it has to.** Measured:
**zero accesses of any kind** to the 288 bytes during the exploration fade-out
on a correct build, because `fade_apply` reads the map's palettes. So the
premature acquisition has **no observable consequence** — every restoration
test passes — and only the phase-and-side classification sees it.

**Control 4 is the demonstration §7 asked for.** The lifecycle oracle fails
with 11 prohibited entries while **all ten `EmulatedBattleReturnLifecycle`
tests pass**. A lifecycle violation and observable corruption are different
things, and on this build the second does not follow from the first.

**Control 1 is distinguished as a static guard.** The driver requires the
**named assertion text** in the build output, not merely a non-zero exit —
§7: "a generic build failure is not evidence of runtime discrimination."

**Control 9 goes through the qualification-only consumer**, as §7 requires. No
combat was created to provide one.

### The driver's own guards

`tools/run_overlay_controls.py` enforces every rule §7 attaches rather than
assuming it: the patch must report applying; the mutated artifact must build
except where the build failure *is* the evidence; **a selection that runs zero
tests is reported as a STALE KEY, not a result**; and a must-fail outcome must
carry `failures=` — `errors=` alone means the test could not run and is
**not** accepted as discrimination. No control passes because a command
returned non-zero.

### One correction during this work

**`party` first reported NOT PROVEN, and the control was right.** Its must-pass
set was the whole `EmulatedOverlayBattleSideWrites` class, but diverting the
writer's second chunk necessarily breaks the writer's *own* coverage checks —
so the failure was in my expectation, not the control. Narrowed to
`test_the_attribute_shadow_is_rebuilt_after_every_transition`, which is
genuinely unaffected because chunk A still writes the shadow and the mirror.
**Two other selections would not have been observable as first written** and
were corrected before the final run: `arrival` and `uninitialised` had
production-ROM must-pass or must-fail keys, and the patch is in
`overlay_probe.s`, which only the fixture links.

---

## 10. RAM and PRG reconciliation

### Internal RAM — every required figure, unchanged

`evidence/m2e-impl/resource_report.txt`, from this build's own linker map.

| resource | required by §8 | measured | |
|---|--:|--:|---|
| zero page | 166 | **166** | |
| stack | 256 | **256** | reserved, never storage |
| OAM | 256 | **256** | |
| PPU queue | 256 | **256** | |
| BSS | 686 | **686** | |
| committed RAM | 1,620 | **1,620** | |
| unallocated RAM | 428 | **428** | 20.9% |
| reservation draw | 97 / 124 | **97 / 124** | |
| authorised headroom | 27 | **27** | |
| protected surplus | 13 | **13** | untouched |
| **logical overlay capacity** | 288 | **288** | `$04A2–$05C1` |

`resource_report.py` **VERDICT: HELD** — the draw is authorised and the surplus
is intact. Condition C1 is met: **zero additional permanent RAM.**

**Physical versus logical, kept apart.** The overlay adds no physical memory.
It gives the battle side 288 bytes of *logical* working memory that cost zero
physical bytes because exploration already owns them. Every figure above is
physical; only the last row is logical.

**Condition C2 is checked against the preserved baseline, not re-derived.**
`HostBaselineRamAddresses` compares all 224 symbols in
`evidence/m2e-overlay/ld65_symbol_reconciliation.txt` — recorded at `fad70a8`
before any M2-E change — against this build. **Zero relocated, zero vanished**,
`str_sel` still at `$0087` through the debug record, and the only new RAM names
are `bov_base`, `bov_last` and `BOV_END`, all inside the approved range.

### PRG — the return boundary's actual cost

| bank | baseline `fad70a8` | this build | Δ |
|---|--:|--:|--:|
| 62 (`WORLD` + `WORLDRO`) | 6,869 | **6,879** | **+10** |
| 63 (`CODE`+`RODATA`+`WORLD2`+`WORLDRO2`) | 4,232 | **4,227** | **−5** |
| 4 (`BANK04`, the battle scene) | 6,020 | **6,020** | **0** |
| | | | **net +5** |

**+10 in bank 62** is the guard (`lda bt_phase` 3, `bne` 2) plus the
ownership-return write (`lda #BT_PHASE_OFF` 2, `sta bt_phase` 3). **−5 in bank
63** is the `sta bt_phase` pair `battle_restore` no longer needs. Bank 62 has
~1,313 contiguous bytes free above `$DAD4`; bank 63 ~3,709 above `$F087`.

**The fixture's cost is separate and does not enter the production figures**, as
§8 requires: `overlay_probe.o` contributes 228 bytes to `WORLD2` and 4 to
`WORLDRO2` **in the fixture build only**.

### CHR

**Unchanged.** The overlay is RAM; no CHR was added or moved.

---

## 11. Timing measurements

Every figure from this build. Raw output in `evidence/m2e-impl/`.

### The water-vblank margin — re-measured across all four workloads

| workload | minimum remaining vblank | M2-D |
|---|--:|--:|
| production route | **113** | 113 |
| synthetic state 0 | **113** | 113 |
| synthetic state 1 | **115** | 113 |
| synthetic state 9 | **109** | 109 |
| **rendering-enabled writes OUTSIDE vblank** | **0** | 0 |

**The binding minimum is unchanged at 109 cycles, and one workload improved by
2.** 16 authentic phase offsets per workload. The 109 figure **is a sampled
minimum, not an allocation**, and nothing in M2-E draws on it: no overlay
operation was added to the NMI.

### Frames, queue, sprites and stack

| | measured | ceiling |
|---|--:|--:|
| VRAM queue high-water, battle | **66** | 84 |
| queue refusals (`str_overflow`) | **0** | — |
| partial drains | **0** | — |
| maximum OAM occupancy | **28** | 64 |
| maximum sprites per scanline | **4** | 8 |
| sampled stack depth | **12** outside the NMI, **16** in the battle harness | 256 |
| NMI entry → last PPU write | **1,674** (max of 40; min 624) | 2,276 |

### Exploration frame workload — a controlled comparison, not an absolute

`frame_budget.py`, complete-frame accounting over **70 conditions** —
stationary, east, west, south, north, reversing and a mixed route across every
benchmark population. **The same tool was run on the accepted baseline
`fad70a8` in its own worktree** and the 70 conditions matched pairwise, because
CLAUDE.md requires the measured delta be cited rather than either absolute.

| | baseline `fad70a8` | this build |
|---|--:|--:|
| conditions measured | 70 | 70 |
| **frame overruns** | **0** | **0** |
| unaccounted cycles | 0 | 0 |
| minimum idle, worst condition | 1,336 | **1,328** |

| the delta | |
|---|--:|
| **largest idle LOSS on any condition** | **−17 cycles** |
| largest idle gain | +8 cycles |
| conditions where idle decreased | 51 of 70 |

**The boundary costs at most 17 cycles of idle on the worst of 70 conditions.**
The guard itself is `lda bt_phase` + `bne` = **6 cycles** on every exploration
frame; the remainder is alignment and page-crossing noise from 15 bytes of code
motion, the same effect that moved the water margin 111 → 109 at M2-D. Against
a worst-condition idle of 1,328 cycles that is **1.3%**, and **no condition
overran before or after**.

### Scene transition and forced blank

| | frames | cycles |
|---|--:|--:|
| exploration → battle | 28 total, **2** forced blank | 833,854 |
| battle → exploration | 39 total, **25** forced blank | 1,161,440 |
| `battle_compose` (`render_off` → `render_on`) | 2.8 | **84,563** |

First correctly rendered frame: 27 after the entry gesture, 38 after the exit.
The return's 25 forced-blank frames are `load_scene` rebuilding both
nametables, which is what it has always cost.

### Determinism

`make validate` and `make world-validate` both performed a **complete second
build** — 33 assembler and linker invocations — and compared byte for byte:

```
diagnostic  prg identical  chr identical   determinism check passed
production  prg identical  chr identical   determinism check passed
```

### Disposition

**No material degradation, and no governing contract is at risk.** RAM is
byte-for-byte unchanged; PRG grows by 5 bytes into banks with over a kilobyte
free; the vblank minimum is unmoved at 109 with zero writes outside vblank;
there are no queue refusals; and the worst exploration condition lost **17
cycles of idle out of 1,328**, with **zero overruns on either build**. Nothing
requires disposition under §8.

**The 17 cycles are reported rather than waved past.** §8 says a material
degradation requires disposition, and the way to know whether 17 is material is
to measure it against the same tool on the same conditions — which is why the
baseline was rebuilt and re-measured rather than quoted from M2-D.

---

## 12. Remaining qualification work

**021-C owns the formal gate, and §9 reserves it.** What this assignment did
*not* execute:

| | |
|---|---|
| **the full frozen-revision regression gate** | `make test` / `make test-parallel` over the complete inventory with zero skips |
| **the Mesen qualification** | 44 items / 2,022 checks at M2-D, plus new authentic and instrumented overlay scenarios |
| **matrix item D, visual restoration** | the displayed-palette oracle, nametable, attribute, palette and OAM observation of the first restored frame |
| **the rest of matrix item C** | the **eastern overworld camera clamp**, all four facings, every environment and formation, and **recomposition** |
| **a Mesen prelude round trip** | the aliases are emitted and host-tested, but no Mesen script has yet read the overlay |

**The M2-D inventory is retained in full and only grew.** 1,211 gate tests, 44
Mesen items, 2,022 checks and 19 controls remain; this work adds 31 host tests,
19 emulated tests, 9 controls and 3 qualifier tools.

---

## 13. Open risks and limitations

| | |
|---|---|
| **R1** | **The overlay is qualified for ONE battle-side consumer, and it is the fixture's.** No production code writes the overlay. A real battle subsystem is M2-F's and inherits the contract, not a proof |
| **R2** | **A stage-2 extension to the row buffers is NOT approved** — D4 says "exactly 288". `stream_row`'s writes are not gated the way `attr_stage` is, so §7's trace and §9's audit would both need re-running first |
| **R3** | **The transfer windows are enforced by one guard and three static tests.** The guard is four cycles and a branch; if a future edit moves `handle_input`'s call site the host test fails, but nothing prevents a *new* consumer being added below the guard |
| **R4** | **`world_render_view` is still `.global`, still in the Lua prelude, and still has no caller**, so `attr_buf`'s 64 bytes remain unreachable. Retained by D3; a future caller would make them live again and they are NOT in the overlay |
| **R5** | **The alias mechanism depends on ld65 recording `seg=` for an address-valued equate.** A toolchain change could silently drop it, and the symbol would vanish from `maplib.symbols` the way `chr_readback` did. `HostAddressValuedAliasVisibility` fails loudly if it happens |
| **R6** | **The 109-cycle vblank margin is a cliff and remains the sharpest limit.** An audio driver is the next claimant |

### Limitations carried forward unchanged

Every M2-D limitation stands, including the deferred visual damage reaction
(`bt_ehit` retained, M2-F) and NPC positions resetting to authored tiles on
return.

### U1, U4 and U5 — the 021-A uncertainties

| | disposition |
|---|---|
| **U1** — every measurement is a sample | **STILL OPEN.** Broadened — both axes, four rounds, five patterns, held input, 70 frame conditions, 16 phase offsets per workload — but still a sample. Matrix item C is incomplete, so U1 cannot close until 021-C |
| **U4** — the boundary's cost was derived, not measured | **RESOLVED.** PRG: **+10 bytes bank 62, −5 bank 63, net +5**. Cycles, by controlled comparison against `fad70a8` on the same tool over 70 matched conditions: **at most 17 cycles of idle lost**, 0 overruns before and after. The guard is 6 of those; the rest is code-motion noise |
| **U5** — no figure described a battle using the overlay | **PARTIALLY RESOLVED.** A battle-side consumer now writes and reads all 288 bytes through the approved aliases, with the battle frame measured. It remains a **fixture** consumer: no production battle uses the capacity, so U5 does not close |

**Two of three remain open, and neither is closed by argument.** §11 of the
assessment said they are discharged by executing the qualification; 021-C is
that execution.

---

## 14. Changed-file and commit inventory

Branch **`m2e-scene-overlay`**, from `3606e7c` (the 021-A.1 assessment commit),
itself from the accepted baseline `fad70a8`.

| commit | stage |
|---|---|
| `9f126f6` | 4.1 — the structural scene-return boundary and the §11G lifecycle oracle |
| `994f157` | 4.2 / 4.3 — the centrally declared overlay and alias visibility |
| `60df9c5` | 5 / 6.2 — the qualification-only consumer and its tests |
| `e8e7bda` | 4.4 / 4.5 — the reconstruction and ownership qualifiers |
| `f382b3e` | 10 — the living documents |

### Production source changed

| file | change |
|---|---|
| `src/world/ram_world.s` | the two aliases, `BOV_END`, thirteen assertions |
| `src/world/world.inc` | `BOV_SIZE` / `BOV_BASE_ADDR` / `BOV_END_ADDR`, `.global bov_base, bov_last` |
| `src/world/demo.s` | the guard after `handle_input`; the ownership return after the fade |
| `src/world/battle_entry.s` | `battle_restore` leaves the phase set; two conditional probe hooks; one stale comment corrected |

### Test-only and tooling

`src/world/overlay_probe.s` (new, fixture-only), `Makefile` (`overlay-fixture`),
`tools/isolated_build.sh` (allowlist), `tools/maplib.py` (alias recognition),
`tools/container/gen_lua_symbols.py` (prelude), `tests/support.py`,
`tests/test_host_world.py`, `tests/test_emulated_overlay.py` (new), three
`tools/qualify_overlay_*.py` / `qualify_scene_lifecycle.py`, nine
`tools/break_overlay_*.py`, `tools/run_overlay_controls.py`.

### Documentation

`docs/architecture/PRODUCTION_MEMORY_MAP.md` §3a,
`docs/architecture/BATTLE_SCENE.md` §8, `CLAUDE.md`, and this report.

### Evidence

**`evidence/m2e-impl/` — new, and kept separate from the preserved 021-A
evidence in `evidence/m2e-overlay/`**, as §11 requires. Each file records the
revision and the ROM identity it applies to.

---

## 15. Production ROM

```
3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba
```

**It differs from M2-D's accepted `76f9d9fb…` by design**: the scene-return
boundary is production code. The accepted M2-D artifact is preserved untouched
in `release-m2d/`, and no accepted release artifact was modified.

Overlay fixture: `6ebb1966c6ff4deafd5956543edd90ae28c0ca8c647ce071a2fa6ea693195736`.

---

## 16. Stop condition

Stopped at the implementation report and targeted engineering qualification, as
§12 requires. **021-C formal qualification is not begun**, no Executive
validation is claimed, no milestone closure is asserted, no functional combat
exists and M2-F is not started. Nothing has been pushed, merged, tagged or
published.
