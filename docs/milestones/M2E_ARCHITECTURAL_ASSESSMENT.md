# M2-E architectural assessment — the scene-specific RAM overlay

**Assignments 021-A and 021-A.1.** 021-A produced the investigation and the
proposal; 021-A.1 records Headquarters' decisions and preserves the evidence.

**Headquarters has APPROVED all six architectural decisions** (§13), with seven
binding conditions. **Nothing is implemented.** No overlay exists, no alias is
declared, no scene control flow is changed, no qualification fixture exists, and
no production source or linker configuration is modified. **Assignment 021-B
must be explicitly released by the Milestone Manager before implementation
begins.**

**No qualification item in §11 has been executed**, including the §11G oracle
proposed to resolve U2. Where this document describes a test, it describes a
plan.

**What this document is.** An evidence-backed proposal for a reusable BSS
overlay between exploration and battle, with the measurements that support it
and the ones that refuse it. Where a figure is measured it says so and names
the tool; where it is derived from source it names the file and line; where it
is a judgement it is marked as a decision requiring approval (§13).

---

## 1. Baseline verification

| | |
|---|---|
| revision | `fad70a8d082cadeebc5cf80f835b3889a7abd380` |
| branch | `main` |
| working tree | **clean**, 0 modified files at the start of the assessment |
| production ROM | `76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3` |
| `release-m2d/jrpg-engine-demo.nes` | **identical** to the build output |
| `ca65` / `ld65` | self-report `V2.18`, built from the pinned **V2.19** source tarball |
| Python | 3.15.2 |

**The toolchain version string is not a discrepancy.** `build/jrpg-engine-demo-manifest.json`
records `toolchain.pinned.source_tag = "V2.19"` with the note that *"binaries
built from the V2.19 source tarball self-report 'V2.18'"*, and
`toolchain.ca65_reported` carries the observed string. Both halves are in the
manifest, so nothing is being reconciled silently.

**No discrepancies to report.** The accepted artifact identity, the revision and
the toolchain all match the assignment's baseline.

### Governing documents read

`CLAUDE.md` and everything its "read these first" table names for the areas
touched, plus `M2E_HANDOFF.md`, `M2D_CLOSURE.md`, `M2D_QUALIFICATION.md`,
`M2_MEMORY_LEDGER.md`, `PRODUCTION_MEMORY_MAP.md`, `BATTLE_SCENE.md`,
`BANKED_EXECUTION.md`, `PARTY_STATE.md` and `BATTLE_SYSTEM_DESIGN.md`.

**Where a historical estimate and the measured build disagree, this document
follows the build** — which is what §2 requires. Two such cases are recorded:
the bank-63 free run (§10) and `attr_buf`'s reachability (§3).

### Investigative instrumentation created for this assessment

§3 requires these be identified explicitly. All three read the production ROM
and the committed source; none modifies production source, the linker
configuration, any artifact or any gate.

| tool | what it establishes |
|---|---|
| `tools/ram_ledger.py` | §2's ledger and the ld65 reconciliation, generated from `ram_world.s` |
| `tools/measure_post_battle_continuation.py` | §7's control-flow evidence, instruction-level, three scenarios |
| `tools/measure_overlay_access.py` | §3/§8/§9's access evidence, by hooking every CPU memory access |

### Retained evidence, and what class of claim each supports

021-A.1 §2 requires static analysis, measured behaviour, instrumented execution
and unverified assumption be kept distinct. Every file is raw tool output,
preserved rather than transcribed.

| path | class |
|---|---|
| `evidence/m2e-overlay/ram_ledger.md` | **static analysis** — the full tabular ledger |
| `evidence/m2e-overlay/ram_ledger.csv` | **static analysis** — the machine-readable ledger, one row per declaration |
| `evidence/m2e-overlay/ld65_symbol_reconciliation.txt` | **static analysis** — per-symbol ld65 vs declared address, with type letters |
| `evidence/m2e-overlay/resource_report.txt` | **static analysis** — the baseline resource figures from the linker map |
| `evidence/m2e-overlay/post_battle_continuation.txt` | **measured behaviour** — instruction-level trace on the unmodified production ROM, three scenarios |
| `evidence/m2e-overlay/overlay_access.txt` | **measured behaviour** — every CPU access to the candidate ranges, attributed by routine and phase |
| `evidence/m2e-overlay/host_tests.txt` | **measured behaviour** — the host regression run, with revision and command recorded |

**No instrumented-execution evidence exists in this assessment, and that is a
property worth stating rather than an omission.** Nothing here injected memory,
loaded a save state or modified emulated state: both traces observe the
unmodified ROM. The poisoning work (§11B) is instrumented by definition and
belongs to 021-B, where its evidence must be written to a separate directory and
may never be cited as describing unmodified gameplay.

**Unverified assumptions are confined to §13's uncertainties U1, U4 and U5**,
each labelled there. No figure elsewhere in this document is an assumption.

---

## 2. The complete RAM ownership ledger

Generated by `tools/ram_ledger.py`; the machine-readable form is
`evidence/m2e-overlay/ram_ledger.csv`, one row per declaration with the symbol,
segment, inclusive range, byte count, owning subsystem, every reader and writer
as `file:proc`, NMI or main-thread ownership, lifetime class, overlay
eligibility and rationale.

**Addresses come from ld65, not from adding up `.res` directives.** The tool
computes each symbol's offset from the declaration order *and* reads the
linker's export for it, and **a mismatch is fatal**. A ledger that recomputed
addresses could agree with itself and disagree with the ROM.

The reconciliation artifact is
`evidence/m2e-overlay/ld65_symbol_reconciliation.txt`, and the accounting closes
exactly in both directions:

| | |
|---|--:|
| `.res` declarations in `ram_world.s` | **224** |
| of those, exported by ld65 and **reconciled, 0 mismatches** | **223** |
| declared but **not exported, because nothing references it** | **1** — `str_sel` |
| exported RAM symbols in the map | **224** |
| of those, `.res` declarations | 223 |
| of those, an **`=` alias** | **1** — `chr_readback` |

Two findings fall out of closing it in both directions rather than one.

**`str_sel` ($0087) is declared, is `.globalzp` in `world.inc`, and has no
reader or writer anywhere in `src/`.** ld65 omits it from the map entirely
because nothing references it. One byte of dead zero-page allocation. It is in
zero page, which D4's overlay cannot reach anyway, so it is recorded as a
reclamation note and nothing more — and **D3's disposition sets the precedent
for how to treat it: record, do not reclaim in M2-E.**

**`chr_readback` is invisible to the project's own symbol helper, and that
matters for the approved D1.** It exports with ld65 type `REA`; the regular
expression in `maplib.parse_exports` matches `R?L?[AZ]`, which covers label
types (`RLA`, `RLZ`) but not an equate's `E`. So `chr_readback` is **absent from
`maplib.symbols`** — verified — and `tools/container/gen_lua_symbols.py:228`
builds the Mesen Lua prelude from that same helper. **Since D1 declares the
overlay as `=` aliases, every one of them would be dropped the same way.** This
is risk R7 and qualification item A13; it is a prerequisite for 021-B, not a
cleanup. The reconciliation artifact therefore parses the map directly rather
than through the helper, which is how the alias became visible at all.

### Reconciliation against the assignment's figures

Every one of §4's seven figures reproduces exactly from fresh linker output:

| Region | Assignment | Measured | |
|---|--:|--:|---|
| Zero page | 166 | **166** | `ZEROPAGE $0000-$00A5` |
| Stack page | 256 | **256** | `$0100-$01FF`, reserved, never storage |
| OAM | 256 | **256** | `OAM $0200-$02FF`, page-aligned DMA source |
| PPU queue | 256 | **256** | `PPUQUEUE $0300-$03FF` |
| BSS | 686 | **686** | `BSS $0400-$06AD` |
| Committed | 1,620 | **1,620** | |
| Unallocated | 428 | **428** | |

### By lifetime class

| class | bytes | |
|---|--:|---|
| exploration-specific | 640 | means nothing during a battle |
| **shared** | **601** | used by BOTH scenes; **not overlay-eligible** |
| persistent | 107 | must survive a battle |
| battle-specific | 16 | `bt_phase` … `bt_ehit` |
| | **1,364** | declared; + 256 stack = 1,620 committed |

**"Exploration-specific" is not the same as "safe to overwrite", and the ledger
keeps them apart.** 640 bytes are exploration-specific; only **432** are marked
overlay-eligible. The 208-byte difference is the point of that column, and it
splits exactly:

| | bytes | why it is excluded |
|---|--:|---|
| **zero page, all of it** | **93** | §3 forbids a zero-page overlay, so these are excluded by instruction regardless of merit: the camera, the streaming cursors and scratch, the renderer scratch, the NPC counters, the entity scalars, and the **loaded-map cache** — which matters on its own account, because the battle *return* reloads from `map_*` and clobbering it would break the return itself |
| **entity table** | **96** | §5 requires it be assessed separately and it is (below). **Not free when the battle releases**: 23 accesses measured on the post-battle continuation frame |
| `occ_*` | 12 | saturating counters a test reads across a whole session; resetting them per scene destroys the measurement |
| `act_*` | 6 | the interaction dispatch interface, which `battle_restore` **deliberately clears** — a correctness requirement, not spare space |
| `player_arrived` | 1 | one byte, cleared every frame by `player_update` |
| | **208** | |

**The 93 reconciles with `M2_MEMORY_LEDGER.md` §2's figure of 86.** That table
attributes `npc_*` (2) and the entity table's zero-page scalars (5) to their own
rows rather than to the exploration-only subtotal; 86 + 2 + 5 = 93. Both
documents are counting the same bytes.

### Aliases

There is exactly one alias in the production RAM map, and it is load-bearing
for this proposal:

```
chr_readback = scene_tmp          ; src/world/ram_world.s:768
```

`src/hardware/ppu/ppu.s` contains `ppu_read_vram_tile`, which reads pattern
memory back into a 16-byte buffer. **ld65 does not strip unreferenced code**, so
linking the shared PPU translation unit requires the symbol to resolve, and
assignment 005 §6 forbids reserving RAM because the diagnostic needed it — hence
an alias rather than 16 new bytes.

**Verified for this assessment: `ppu_read_vram_tile` has exactly one caller in
the whole tree, `src/diagnostics/chrbank.s:345`** — the *other* ROM, which never
links `ram_world.s`. The alias is therefore dead in the production artifact, and
`scene_tmp`'s overlay eligibility does not depend on reasoning about pattern
readback. **It does mean a third name over the same bytes if `scene_tmp` is
overlaid**, which is one reason §5 recommends leaving it out.

---

## 3. Reconciling 533, 447 and 432 bytes

All three figures are correct and they are measuring different things. The chain
is exact, with no rounding and no unexplained byte.

```
533  = 86 zero page + 447 BSS          M2_MEMORY_LEDGER.md §2, "exploration-only"
447  = 352 attribute machinery
     +  64 row buffers
     +  16 scene scratch
     +  11 transitions (trans_*, fade_*)
     +   4 arrival state (entry_*)
432  = 447 - 15                        the 15 being transitions 11 + arrival 4
```

* **The 86 zero-page bytes are unavailable by instruction.** §3 forbids a
  zero-page overlay, so the usable candidate is BSS only. **533 is not a
  capacity figure for this proposal and must not be quoted as one.**
* **The milestone manager's exclusion of 15 bytes is correct and is the right
  call.** `entry_*` is *written by* `battle_restore` and consumed by the
  returning `player_init`; `trans_sup_*` is armed by that same load;
  `trans_was_walk` is cleared by `battle_restore` so `main_loop` takes its
  direct-load branch. These are the mechanism of the return. Overlaying them
  would destroy the return path that makes the overlay's reconstruction free.
* **One byte sits in neither attribution and that is not an error.**
  `player_arrived` ($062A) is in the M2 ledger's unattributed remainder. The
  remainder totals 239 (`occ_*` 12 + `act_*` 6 + `ent_*` 96 + `pty_*` 81 +
  `bt_*` 16 + `audio_*`/`enabled_mask` 5 + far-call 4 + text 18 +
  `player_arrived` 1), and 447 + 239 = **686**, the linked BSS size. The
  arithmetic closes.

### The two source-derived ranges, independently verified

Both of §5's ranges verify byte-exactly against fresh linker output:

| range | bytes | members |
|---|--:|---|
| `$0400-$048F` | **144** | `row_buf_top` 32, `row_buf_bot` 32, `attr_buf` 64, `scene_tmp` 16 |
| `$04A2-$05C1` | **288** | `attr_shadow` 128, `attr_mirror` 128, `attr_stage` 16, `attr_stage_part` 16 |
| | **432** | |

**The attribute machinery is SPLIT across the two runs, and the 352 figure
hides that.** `attr_buf`'s 64 bytes are in run 1, separated from the other 288
by the row buffers and the scene scratch. A proposal that says "overlay the
352-byte attribute machinery" is describing two discontiguous ranges with 160
bytes of other people's storage between them.

**The 18 bytes between the runs are `occ_*` (12, `$0490-$049B`) and `act_*`
(6, `$049C-$04A1`)** — occupancy counters and the interaction dispatch
interface. Neither is in the candidate and neither should be: `battle_restore`
*deliberately clears* the interaction bytes, which is a correctness requirement
(§5 of assignment 020: no duplicate interaction may survive a battle), and the
occupancy counters are session-scoped measurements.

### Do not assume all 432 bytes are reclaimable — and they are not all the same kind

§5 says not to assume. Measured with `tools/measure_overlay_access.py` over a
workload that walks a scrolling map on **both** axes, enters a battle, drives
the interface, leaves and resumes:

| member | bytes | touched | finding |
|---|--:|---|---|
| `row_buf_top` | 32 | 32 of 32 | live; written whole before read |
| `row_buf_bot` | 32 | 32 of 32 | live, in `stream_row` |
| **`attr_buf`** | **64** | **0 of 64** | **unreachable in the production ROM** |
| `scene_tmp` | 16 | **1 of 16** | only byte 0 is used in production |
| `attr_shadow` | 128 | 128 of 128 | live; fully rebuilt per scene load |
| `attr_mirror` | 128 | 128 of 128 | live; copied from the shadow per load |
| `attr_stage` | 16 | 16 of 16 | live; write-before-read |
| `attr_stage_part` | 16 | 16 of 16 | live; write-before-read |

**`attr_buf` is not exploration-only — it is unreachable.** Its only readers and
writers are `world_render_row` and `world_render_view` in `src/world/renderer.s`,
and **neither has a caller anywhere in the tree**. `world_render_view` is
`.global` in `world.inc` and is exported to the Mesen Lua prelude by
`tools/container/gen_lua_symbols.py:126`, so it is *referenced*; it is never
*called*. M1-C replaced the full-scene renderer with `stream_prepare_scene`, and
`load_scene` calls that. **64 bytes should be reclaimed outright rather than
overlaid** — see §13, decision D3. Overlaying memory nothing reads is pure
complexity for no capacity.

**`row_buf_bot` nearly went into this document as dead too, and that is worth
recording.** The first version of the access audit walked east only, which never
calls `stream_row`, so `row_buf_bot` read as 0 of 32 touched — exactly the shape
of the "present and invisible" error that produced M1-E-A. The workload now
asserts the ROM's own `str_cols` **and** `str_rows` counters are both non-zero
before it draws any conclusion. **A coverage figure that does not state which
code paths the workload reached is not evidence.**

### The entity table, assessed separately

§5 requires this and forbids folding it into the primary proposal. It is not
folded in, and the measurement says it must not be:

> **23 accesses to the entity table occur after the battle has released the
> scene and before `load_scene` reconstructs it** — `anim_advance` ×12,
> `ent_update_all` ×6, `behaviour` ×3, `pace_h` ×2.

The entity table is read *and written* by exploration code on the continuation
frame §7 describes. Its 96 BSS bytes are therefore **not** free at the moment
ownership would return, and an overlay including it would publish garbage
sprites on the first restored frame. `M2_MEMORY_LEDGER.md` §2 separately argues
the table is the wrong *shape* for combatants — 12 bytes per slot of movement
state a turn-based combatant does not need. Both arguments point the same way.
**Recommendation: the entity table stays out of the overlay.** A battle roster
should be its own table inside the overlay's capacity.

---

## 4. Candidate architecture comparison

### Approach A — a single contiguous BSS overlay

Reorder `ram_world.s` so every overlay-eligible symbol is contiguous, then
define one overlay window over it.

| | |
|---|---|
| addresses | one range; with all 432 eligible bytes gathered, `$0400-$05BF` |
| capacity | 432 |
| physical allocation | counted once; the region is declared once |
| persistent/shared symbols | **every BSS symbol above the overlay moves.** `occ_*`, `act_*`, the entity table, `entry_*`, `trans_*`, `fade_*`, `audio_*`, the far-call ABI, the text renderer, all 81 party bytes and all 16 battle bytes change address |
| assembler/linker | one `.res`, one alias base, one pair of bounds assertions |
| bounds/overlap | simplest possible: one `.assert` on the overlay's size against the range |
| production/fixture builds | both relink; the fixtures share `ram_world.s` so they follow automatically |
| tests and symbols | **the Mesen Lua prelude and every emulated test that reads an absolute address shift.** Tests read symbols by name through `maplib.symbols`, so most follow automatically; anything with a literal address does not |
| code size / execution | **zero** at run time. No indirection, no bank switch, no flag |
| maintenance risk | **the diff is large and touches every subsystem's addresses at once.** The `.assert pty_hp_hi = pty_hp_lo + PTY_MAX` family and the 16-byte battle-block assertion still hold, but a reviewer cannot tell a deliberate move from an accidental one by reading the diff |

### Approach B — multiple explicit overlay ranges, existing arrangement retained

Keep every declaration where it is. Declare the battle's fields as **symbolic
aliases** over the existing ranges, in `ram_world.s`, with linker-time bounds
assertions.

| | |
|---|---|
| addresses | the two existing runs: `$0400-$048F` (144) and `$04A2-$05C1` (288) |
| capacity | 288 using run 2 alone; 432 using both |
| physical allocation | **counted once, and demonstrably so**: there is no second `.res`. The battle names are `=` aliases, exactly as `chr_readback = scene_tmp` already is |
| persistent/shared symbols | **none move.** Zero address churn |
| assembler/linker | **no linker configuration change at all.** No new `MEMORY` region, no new `SEGMENTS` entry |
| bounds/overlap | one `.assert` per overlay field that it lies inside its declared range, plus one that the overlay's extent does not exceed it. Checked at **assembly/link time**, not at run time |
| production/fixture builds | unaffected; no artifact address changes except the battle bank's own code |
| tests and symbols | the alias names are new exports the Lua prelude must list; **nothing existing shifts** |
| code size / execution | **zero** at run time |
| maintenance risk | two ranges rather than one, and a reader must consult `ram_world.s` to see both names over one address — which is where that information belongs |

### Why not a second linker region

The idiomatic ld65 alternative — a second `MEMORY` region starting at the same
address with its own `bss` segment — was considered and is **rejected**. Two
`MEMORY` regions covering the same addresses are invisible to ld65's overlap
checking *by construction*: the linker cannot tell a deliberate overlay from a
mistake, and the one tool that would catch a 433rd byte stops working. A
symbolic alias with an `.assert` moves the check from "nobody is looking" to
"the build fails".

### Recommendation

**Approach B, staged, using run 2 only in the first stage.**

| stage | range | bytes | |
|---|---|--:|---|
| **1 (proposed)** | `$04A2-$05C1` | **288** | the attribute machinery less `attr_buf` |
| 2 (identified, not proposed) | `$0400-$043F` | 64 | the row buffers |
| not proposed | `$0440-$047F` | 64 | `attr_buf` — **reclaim instead**, D3 |
| not proposed | `$0480-$048F` | 16 | `scene_tmp` — carries the `chr_readback` alias |

**288 bytes meets the known requirement with margin.** Assignment 017 §1's
provisional estimate of record is **216 bytes of battle working memory**; run 2
alone exceeds it by 72. §5 says not to maximise capacity at the expense of
simplicity, and run 2 is the simplest defensible range available:

* all four members belong to one subsystem with one owner (`src/world/stream.s`);
* all four are **fully reconstructed by the returning scene load** — measured,
  not argued (§8);
* **no shared service names any of them** — measured and statically verified
  (§9);
* **zero accesses to them occur while the battle owns the scene** — measured;
* it is already contiguous, so Approach B needs no reordering.

Adding run 1 buys 64 more bytes, requires a second window, and brings in
`attr_buf`'s reclaim question and `scene_tmp`'s third name. That trade should be
made when a battle needs more than 288 bytes, not before.

### `ram_world.s` as the sole production storage authority

**Approach B preserves invariant 1 without an exception.** Invariant 1 says
`ram_world.s` is the only place storage is *reserved*. Approach B reserves
nothing new: the overlay is `=` aliases in `ram_world.s`, which is where the
existing `chr_readback = scene_tmp` alias already lives and is already
`.export`ed.

**What it does need is an explicit amendment to the documented contract**, and
this assessment proposes the wording rather than assuming it (§13, decision D1):

> One address range may carry more than one name when the two names' lifetimes
> are provably disjoint, both names are declared in `ram_world.s`, the overlap
> is asserted at link time, and the disjointness is enforced structurally
> rather than by convention.

**No exception is approved by assignment 021-A, and none is taken here.**

### Should the existing 16 bytes of battle state move into the overlay?

**No. They stay outside, and `bt_sel` is the reason.**

Verified from source: `bt_sel` ($06A6) is written only by `bt_next_env` and
`bt_next_form` in `src/world/battle.s`, and **`battle_init_state` deliberately
does not reset it** — so the selected environment and formation persist from one
battle to the next. §6 requires that behaviour be preserved. If `bt_sel` lived
in the overlay, exploration would reuse those bytes and the selection would be
destroyed between battles, which is an observable regression.

Two further reasons:

* **`bt_phase` is read while exploration owns memory.** It is how
  `support.BattleSession.in_battle()` and the `world-battle` Mesen item decide
  whether a battle is running. `battle_restore` sets `BT_PHASE_OFF` precisely so
  that read is meaningful outside a battle.
* Splitting the block to overlay 15 of 16 bytes would break the
  `.assert (bt_ehit + 1 - bt_phase) = 16` that pins the approved allocation, for
  a 15-byte saving against a 288-byte overlay.

**No speculative combat structures are proposed.** The overlay is a *capacity*
with a layout contract; what occupies it is 021-B's subject and is not designed
here.

---

## 5. Recommended exact address layout

```
  $0400-$041F   row_buf_top        32   exploration   stage 2 candidate
  $0420-$043F   row_buf_bot        32   exploration   stage 2 candidate
  $0440-$047F   attr_buf           64   UNREACHABLE   reclaim (D3), not overlay
  $0480-$048F   scene_tmp          16   exploration   excluded: chr_readback alias
  $0490-$049B   occ_*              12   exploration   excluded: session-scoped
  $049C-$04A1   act_*               6   exploration   excluded: cleared by return
+-$04A2-$05C1   THE PROPOSED OVERLAY, 288 bytes --------------------------------+
| $04A2-$0521   attr_shadow       128   rebuilt in full by stream_prepare_scene |
| $0522-$05A1   attr_mirror       128   copied from the shadow by copy_mirror   |
| $05A2-$05B1   attr_stage         16   write-before-read, gated by str_staged  |
| $05B2-$05C1   attr_stage_part    16   write-before-read, same gate            |
+------------------------------------------------------------------------------+
  $05C2-$0621   ent_*              96   assessed separately; NOT in the overlay
  $0622-$0631   entry_*/trans_*/fade_*  16   persistent: the return mechanism
  $0632-$0636   audio_*/enabled_mask     5   SHARED, and NMI-owned
  $0637-$063A   far-call ABI             4   SHARED
  $063B-$064C   text renderer           18   SHARED
  $064D-$069D   pty_*                   81   PERSISTENT
  $069E-$06AD   bt_*                    16   battle, OUTSIDE the overlay
  $06AE-$07FF   unallocated            338
```

**The overlay base is `$04A2` and its extent is `$0120` (288).** Two link-time
assertions are proposed:

```
.assert (attr_stage_part + 16 - attr_shadow) = BOV_SIZE, error, "..."
.assert BOV_TOP <= attr_shadow + BOV_SIZE, error, "..."
```

The first pins the physical range to the four symbols that constitute it, so
inserting a declaration between them fails the build. The second pins every
battle-side alias inside it.

---

## 6. Scene ownership and the transition lifecycle

Ownership is a property of **where control is**, not of a variable. The table
below is the proposed contract; the "responsible routine" column is existing
code in every row, which is what makes the contract enforceable without a new
runtime byte.

| # | phase | responsible routine | overlay owner | overlay valid | permitted access | active NMI services | precondition to leave |
|--:|---|---|---|---|---|---|---|
| 1 | exploration | `world_main` steady path | exploration | yes | `stream.s`, `renderer.s` only | queue flush, OAM DMA, `input_poll`, `apu_tick` | `player_step == 0` (§5 of 020) |
| 2 | exploration fade-out | `fade_out` | exploration | yes | `fade_apply` reads the **map's** palettes; **touches no overlay byte** | all | ramp complete, `fade_level` at max |
| 3 | battle acquisition | `battle_init_state` | **transferring** | **no** | nothing may read the overlay | all | battle state initialised |
| 4 | battle composition | `battle_compose` → `bt_load` | battle | yes, battle contents | battle bank, through `far_call` | queue flush, OAM DMA (forced blank: NMI off inside the window) | `ppu_render_on` |
| 5 | battle execution | `battle_frame` → `bt_update` | battle | yes | battle bank + shared services | all | `bt_phase == BT_PHASE_EXIT` |
| 6 | battle recomposition | `battle_compose` again | battle | yes | as phase 4 | as phase 4 | `BT_F_REDRAW` cleared |
| 7 | battle fade-out | `battle_fade_out` → `bt_fade_apply` | battle | yes | battle palettes only | all | ramp complete |
| 8 | battle release | `battle_restore` | **transferring** | **no** | **nothing** | all | `demo_redraw = 1` |
| 9 | exploration reconstruction | `load_scene` → `stream_init`, `stream_prepare_scene` | exploration | **becoming valid** | only the reconstructors | forced blank: NMI off | scene composed, OAM flushed, unblanked |
| 10 | resumed exploration | `world_main` steady path | exploration | yes | as phase 1 | all | — |

**Phase 8 → 9 is where the current loop does not hold the contract.** §7 is that
investigation. Phases 3 and 8 are the two windows in which the overlay has no
valid owner, and **both must be crossed with no exploration consumer and no
battle consumer executing**.

### Can ownership be enforced structurally, with no new permanent variable?

**Yes, and the proposal takes that option.** Three existing structural facts do
the work:

1. **`battle_enter` does not return until the battle is over.** While it runs,
   `player_update`, `ent_update_all`, `camera_update`, `stream_update`,
   `interact_update` and `water_tick` are **not called** — not suspended by a
   flag, not called at all. `battle_entry.s`'s header states this is the
   strongest available form of §4's separation, and it is: a guard can be
   forgotten, a loop that never calls a routine cannot be. **This is the
   exploration-side enforcement and it already exists.**
2. **`HostBattleSceneContract` already asserts `battle.s` names no far-call
   symbol** (`test_the_scene_body_never_makes_a_far_call`). *Incidental finding:
   `src/world/battle_entry.s:31` attributes that assertion to a host test class
   whose name does not exist in `tests/`, so a reader following the comment
   finds nothing. Recorded, not corrected: §3 forbids production source changes.
   The stale name is deliberately not repeated here, because a host test
   asserts that no documentation names a test class that does not exist — and
   it caught this sentence's first draft.* The same mechanism extends to the overlay: a host test asserting
   that `src/world/stream.s` and `src/world/renderer.s` name no battle-side
   alias, and that `src/world/battle.s` names no exploration symbol in the
   overlay range. **This is the battle-side enforcement, and it is static.**
3. **`demo_redraw` already means "a scene load is pending".** It needs no
   companion; §7's proposed boundary reads it.

**Zero additional permanent RAM is required**, which §10 names as the preferred
outcome. No ownership byte, no generation counter, no validity flag. The two
reasons a runtime variable is usually needed — telling a consumer whether the
overlay is valid, and detecting a violation — are answered by the consumer not
running (1) and by a static test (2) respectively.

---

## 7. The post-battle continuation investigation

### The question

`handle_input` can call `battle_enter`, whose restoration path sets
`demo_redraw` and returns. **Can exploration processing execute after battle
release but before `load_scene` reconstructs the exploration working set?**

### Source-level control flow

`src/world/demo.s`, `world_main`:

```
main_loop:                              ; demo.s:106
        lda demo_redraw
        beq steady                      ; ---- not taken on the return frame:
        ...                             ;      demo_redraw is 1, so the load
        jsr load_scene                  ; demo.s:156  RECONSTRUCTION
        ...
steady:
        jsr wait_frame                  ; demo.s:194
        jsr water_tick                  ; demo.s:218
        jsr handle_input                ; demo.s:241  <-- battle_enter runs HERE
        jsr player_update               ; demo.s:242  <-- and this runs AFTER it
        lda trans_pending               ; demo.s:250
        bne main_loop                   ;      NOT set by battle_restore
        jsr npc_tick                    ; demo.s:263
        jsr ent_update_all              ; demo.s:264
        jsr camera_update               ; demo.s:265
        jsr stream_update               ; demo.s:266
        jsr camera_commit               ; demo.s:267
        jsr ms_begin / player_draw / ent_draw_all / ms_end
        jmp main_loop                   ; demo.s:303  -> NOW load_scene runs
```

`battle_restore` (`battle_entry.s:305`) sets `entry_*`, clears `act_pending`,
sets `BT_PHASE_OFF`, clears `trans_was_walk`, sets `demo_redraw = 1` — and
**does not set `trans_pending`**. The early-out at `demo.s:250` therefore does
not fire, and the whole remainder of the frame executes before control returns
to `main_loop`.

### Isolated execution trace

`tools/measure_post_battle_continuation.py`, instruction-level on the
production ROM, starting at the program counter reaching `battle_restore` and
ending when `load_scene` is entered. Evidence:
`evidence/m2e-overlay/post_battle_continuation.txt`.

| scenario | map | `str_staged` | consumers before reconstruction |
|---|---|--:|--:|
| 1 | boot map, 16×15, cannot scroll | 0 | **12** |
| 2 | scrolling map, column crossing staged | 255 | **13** |
| 3 | as 2, with a direction **held** through the exit | 255 | **13** |

In every scenario the routines entered, in first-entry order, are
`player_update`, `interact_update`, `npc_tick`, `ent_update_all`,
`camera_update`, `stream_update`, `attr_track_owner` (+ `attr_set_owner` in 2
and 3), `camera_commit`, `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end`
— **and only then `load_scene`**. `load_scene` is reached 1,917–2,124
instructions after `battle_restore`.

**The answer to §7's question is yes.** A complete frame of exploration
processing — behaviour, collision, camera, streaming, OAM composition — executes
on exploration working memory after the battle has released the scene and before
anything reconstructs it.

### What that would and would not break today

Honesty matters more here than a clean headline, so both halves are stated.

**It would not break the proposed 288-byte overlay on the frame measured.**
`tools/measure_overlay_access.py` records **zero** accesses to any of the 432
candidate bytes across that window. `attr_track_owner` is entered and returns
without reading `attr_stage`, and **the reason is arithmetic rather than a
guard**:

* `attr_track_owner` reads `attr_stage` only via `stream_attr_quadrants`, and
  only when ownership **changed** (`stream.s:2043`: `lda str_usepart / cmp
  str_ownnow / beq no_change`).
* `str_usepart` comes from `attr_set_owner`, which is a pure function of
  `cam_x`'s low four bits.
* §5 of assignment 020 requires battle entry at a **completed step**, so the
  camera is at rest, and at rest `cam_x` is a multiple of 8 (measured: 24 and
  32). One pixel of continuation movement crosses neither a tile boundary nor an
  8-pixel ownership boundary, so neither `stream_column` nor
  `stream_attr_quadrants` can fire on that single frame.
* Scenario 3 held a direction through the exit specifically to start a step on
  the continuation frame. It reached `attr_set_owner` and still did not reach
  `stream_attr_quadrants`.

**It is already doing real work on exploration working memory.** The same frame
performs **23 reads and writes of the entity table** — `anim_advance`,
`ent_update_all`, `behaviour`, `pace_h`. So the continuation frame is not inert;
it is simply not touching the particular 288 bytes proposed.

**Three independent zero-page gates happen to align, and not one of them was
written as an overlay boundary.** `str_staged`, the contested-quadrant test and
the ownership no-change test are all in zero page, which §3 forbids overlaying —
so they survive a battle while the BSS arrays they authorise reading would not.
**Safety by coincidence is not safety.** Nothing asserts any of it, a change to
the camera's rest alignment or to entry's completed-step rule would silently
remove it, and a stage-2 overlay or any future overlay member read
unconditionally would be exposed immediately.

### Proposed return boundary

**Test `demo_redraw` immediately after `handle_input` returns, and branch to
`main_loop`.**

```
        jsr handle_input
        lda demo_redraw            ; a scene load is pending: this frame's
        bne main_loop              ; exploration state is already stale
        jsr player_update
```

| | |
|---|---|
| guarantees | no exploration consumer runs between release and reconstruction. The branch precedes `player_update`, which is the first one |
| cost | one zero-page load and one branch, ~5 cycles, **after `water_tick`** — §7 forbids unmeasured overhead *before* it, and this is not before it |
| new RAM | **zero.** `demo_redraw` already means exactly this |
| input behaviour | preserved. `handle_input` has already run to completion; only the *stale* frame's simulation is skipped |
| **also fixes the map selector** | `handle_input` sets `demo_redraw` on the `B held + A` gesture too (`demo.s:662`, `demo.s:688`), so today a selector press also runs one full exploration frame against the outgoing map before reloading. One boundary covers both producers |

**Not implemented here.** §7 and §14 forbid it. It is decision D2 in §13.

An alternative — having `battle_restore` also set `trans_pending` — is
**rejected**: the early-out at `demo.s:250` sits *after* `player_update` and
`interact_update`, so it would leave two consumers running, and it would overload
a flag whose documented meaning is "a map trigger fired".

---

## 8. The exploration reconstruction contract

For each item §8 names: what happens today, and what the overlay changes.

| item | retained / reset / reconstructed | by what | overlay changes it? |
|---|---|---|---|
| current map and region | **retained** | `demo_map`, `demo_region` — not overlaid, not written by the battle | no |
| player metatile coordinates | **reconstructed from retained state** | `battle_restore` copies `player_mt_*` into `entry_mt_*`; the returning `player_init` places the player | no |
| player facing | **reconstructed** | `entry_dir` → `player_init` | no |
| player movement state | **reset** | `player_init`; entry required `player_step == 0` so nothing is lost | no |
| arrival record | **written by the return** | `battle_restore` sets `entry_valid` | no — `entry_*` is excluded from the overlay |
| transition suppression | **re-armed** | the returning `player_init` arms `trans_sup_*` at the arrival tile | no — excluded |
| pending transition | **reset** | `main_loop` clears `trans_pending` before serving the load | no |
| loaded-map cache | **reconstructed** | `world_load_map` re-reads the header | no — excluded; the return *reads* it |
| camera position, bounds, committed scroll | **derived** | `camera_init` from the player; `cam_max_*` from the map size; `camera_commit` | no |
| streamer cursors and validity flags | **reset** | `stream_init`, then `stream_prepare_scene` clears `str_staged`, `str_ownnow`, `str_usepart` | no (zero page) |
| **attribute shadow** | **reconstructed in full** | `stream_prepare_scene` writes all 128 bytes | **YES — overlaid** |
| **attribute mirror** | **reconstructed in full** | `copy_mirror` copies the shadow, 128 bytes | **YES — overlaid** |
| **attribute staging** | **write-before-read** | `stream_column` fills all 16 entries, *then* sets `str_staged` | **YES — overlaid** |
| row buffers | **write-before-read** | `stream_prepare_scene` / `stream_column` / `stream_row` write whole before reading | not in stage 1 |
| scene scratch | **write-before-read** | only byte 0, written immediately before its queued read | not proposed |
| NPC population | **re-instantiated at authored origins** | `ent_set_state`, `npc_load`. **Accepted behaviour** | no |
| benchmark selection | **retained** | `ent_state`, zero page | no |
| interaction requests | **cleared deliberately** | `battle_restore` calls `interact_clear` and zeroes `act_pending` | no — excluded |
| persistent party state | **retained, untouched** | the battle writes no `pty_*` byte | no — excluded, and §11B verifies all 81 |
| palette, CHR, mapper, OAM | **reinstalled** | `world_configure_banks`, `world_load_palettes`, `ms_load_sprite_palette`, `mmc3_set_mirroring`, `OAM_DMA_NOW` before unblanking | no |

**Measured, not argued.** `tools/measure_overlay_access.py` records
`stream_prepare_scene` performing 1,920 writes into the candidate per scene load,
`stream_init` 128, and `copy_mirror` 128 reads and 128 writes — with
`attr_shadow` and `attr_mirror` each showing 128 of 128 bytes touched.

### Bytes that must be initialised before their first read

§8 asks particularly about staging buffers and validity flags that may have
relied on boot-time RAM clearing.

**Measured: zero candidate bytes are read before being written since the last
`load_scene`, across the whole workload** (`measure_overlay_access.py` section
2). For the proposed 288-byte overlay specifically:

| member | needs explicit initialisation? | why |
|---|---|---|
| `attr_shadow` | **no** | `stream_init` clears all 128 and `stream_prepare_scene` rewrites all 128 on every load, before any read |
| `attr_mirror` | **no** | `copy_mirror` writes all 128 from the shadow on every load |
| `attr_stage` | **no**, but for a *gated* reason | never read unless `str_staged` is non-zero, and `stream_column` sets that only after filling all 16 entries. `stream_prepare_scene` clears `str_staged` on every load |
| `attr_stage_part` | **no** | same gate, same discipline |

**One documented reliance on boot-time clearing exists and it must not be
misread.** `ram_world.s:437` says of `str_staged`: *"a scene load leaves the
staging arrays zeroed, and a spurious rewrite from them clobbers nine attribute
bytes of a freshly drawn scene."* The *protection* is the `str_staged` gate, not
the zeroes — the comment describes why the gate exists. With an overlay the
arrays would hold battle data rather than zeroes after a battle, and **the gate
still holds**, because `stream_prepare_scene` clears `str_staged` before any
consumer runs in phase 9. The §7 continuation frame is the single window where
that ordering does not hold, which is exactly why §7's boundary is required
rather than optional.

**No second restoration system is proposed.** §8 asks that necessity be
demonstrated before adding one, and it cannot be: the existing
`stream_init` + `stream_prepare_scene` pair already reconstructs 100% of the
proposed overlay, and it is already paid for on the return because the return
reloads the map anyway. **That is the single strongest argument for choosing run
2 as the overlay** — its reconstruction cost is zero marginal cycles.

The approved presentation is unaffected: the locked fade ramp, the correct
palette sources (`fade_apply` for the map, `bt_fade_apply` for the battle), the
full-brightness-before-direct-load ordering and the OAM flush before unblanking
are all outside the overlay and untouched.

---

## 9. Shared-service, NMI and far-call audit

### Static audit: who names the overlay candidate

Every `.s` file in `src/` was scanned for each candidate symbol, with comments
stripped:

| symbol | files that name it, besides `ram_world.s` |
|---|---|
| `row_buf_top` | `world/renderer.s`, `world/stream.s` |
| `row_buf_bot` | `world/renderer.s`, `world/stream.s` |
| `attr_buf` | `world/renderer.s` |
| `scene_tmp` | `world/stream.s` |
| `attr_shadow` | `world/stream.s` |
| `attr_mirror` | `world/stream.s` |
| `attr_stage` | `world/stream.s` |
| `attr_stage_part` | `world/stream.s` |
| `chr_readback` (alias) | `hardware/ppu/ppu.s`, `diagnostics/chrbank.s`, `runtime/ram.s` |

**`src/world/battle.s`, `battle_entry.s`, `wtext.s`, `party.s`, `metasprite.s`,
`farcall.s` and `runtime/frame.s` name none of them.**

§9 warns that a routine in an exploration module is not necessarily
exploration-exclusive, so each service on its list was checked individually:

| service | verdict | basis |
|---|---|---|
| `stream_queue_bytes` | **safe** — touches `ppubuf_len` and `tmp3`, then tail-calls `queue_write_bytes` | it lives in `stream.s`, the overlay's owning module, and is **still safe**; this is the case §9 is warning about and it checks out |
| text rendering (`wtext.s`) | safe | assembles into `wtext_buf` ($063B), outside the overlay; emits through `stream_queue_bytes` |
| metasprite services | safe | `oam_buffer` (page 2) and zero-page `ms_*` |
| palette and fade services | safe | `fade_buf` ($062C), outside; the battle uses `bt_fade_apply` for its own source |
| party accessors | safe | `pty_*` ($064D-$069D), outside, and verified intact by §11B |
| mapper services | safe | `mmc3_*` zero page |
| far-call trampoline | safe | `far_bank`/`far_addr`/`far_retv` ($0637-$063A) plus 5 stack bytes per level |
| NMI and queue consumption | safe | see below |

### Measured audit: zero accesses while the battle owns the scene

Static analysis cannot see an indirect or indexed access. `tools/measure_overlay_access.py`
hooks `cpu_read` and `cpu_write` on the emulator, so **every** access the CPU
makes is observed and attributed to the nearest preceding code symbol.

> **Result: NONE. No instruction executed while `bt_phase != BT_PHASE_OFF` read
> or wrote any of the 432 candidate bytes.**

The window is generous in the right direction: it opens the instant
`battle_init_state` sets `bt_phase` and closes only after the return is detected
at frame granularity, so it **includes** the §7 continuation frame. Every
routine that touched the candidate did so in the `exploration` or `post-battle`
phase: `stream_prepare_scene`, `stream_init`, `copy_mirror`, `attr_merge_field`,
`attr_queue_byte`, `stream_attr_quadrants`' internals and `ppu_write_vram`.

**This is a sample, not a proof over all inputs.** It covers one scrolling map
on both axes, one battle, a driven interface and a resumed walk. §11 specifies
the breadth the eventual qualification needs.

### The NMI

The NMI's complete call tree is `nmi_handler` → `queue_flush`, `input_poll`,
`apu_tick` (`src/runtime/frame.s:130,171,172`). The storage it touches, derived
from those four routines:

```
band_on, frame_count, nmi_count, nmi_ready, missed_count, idle_lo/hi,
spare_lo/hi, ppu_ctrl, ppu_mask, scroll_x, scroll_y, oam_dirty      (zero page)
nmi_tmp0-3                                                          (zero page)
pad1, pad1_prev, pad1_new, pad2, pad2_prev, pad2_new                (zero page)
ppubuf_len, ppu_queue                                               ($0300-$03FF)
oam_buffer                                                     (via $4014 DMA)
audio_channel, audio_playing, audio_timer, audio_step, enabled_mask ($0632-$0636)
```

**Not one byte of it is inside `$0400-$05C1`.** The NMI is therefore independent
of overlay ownership, which is what §9 requires, and **no overlay operation is
proposed for the NMI**. The handler remains window-agnostic: it runs entirely
from fixed bank 63, `queue_flush` reads RAM, `input_poll` reads `$4016`, and
invariant 3's prohibition on a mapper write in the handler is untouched.

### The far-call cadence

Unchanged by this proposal. `battle_frame` makes exactly one `far_call` per
frame at the scene level; `battle_fade_in`/`battle_fade_out` make one per ramp
step, sequentially. **No nesting is introduced** — the overlay adds no call of
any kind — so the non-nested qualification boundary stands, as does bank
restoration from `mmc3_banks + 6`.

**The overlay does not make a far call safe from inside the streamer.** That
prohibition is about **window A holding the tileset**, not about RAM, and it is
unaffected.

---

## 10. Resource reconciliation

**Physical memory and scene-specific logical capacity are different quantities
and §10 requires they be distinguished.** The overlay adds **no physical
memory**. It gives the battle scene 288 bytes of *logical* working memory that
cost zero physical bytes because exploration already owns them.

| | baseline | proposed after | Δ |
|---|--:|--:|--:|
| zero-page usage | 166 | **166** | 0 |
| **physical BSS usage** | 686 | **686** | **0** |
| **overlay capacity (logical, battle-only)** | 0 | **288** | **+288** |
| **permanent RAM allocation** | 1,620 | **1,620** | **0** |
| total committed RAM | 1,620 | **1,620** | 0 |
| remaining unallocated RAM | 428 | **428** | 0 |
| reservation draw | 97 of 124 | **97 of 124** | 0 |
| authorised allocation headroom | 27 | **27** | 0 |
| protected unreserved surplus | 13 | **13** | **0 — untouched** |

**Zero additional permanent RAM, which §10 names as the preferred outcome.** The
reservation draw does not move, the 124-byte ceiling is not approached and the
13-byte surplus is not touched. `resource_report.py`'s verdict stays **HELD**
without modification, because nothing it measures changes.

**The 428 unallocated bytes are not one pool, and this is worth recording
because a future proposal will assume they are.** From the linked map: 338
contiguous bytes in the BSS region (`$06AE-$07FF`) plus 90 in the zero-page
region (`$00A6-$00FF`). **No contiguous absolute-RAM allocation larger than 338
bytes is possible today** without moving something.

### PRG

| | baseline | proposed after |
|---|--:|--:|
| `BANK04` (battle scene) | 6,020 of 8,192; **2,172 free** | unchanged by the overlay itself |
| bank 62 (`WORLD` + `WORLDRO`) | 6,869 used; **1,323** contiguous free above `$DAD4` | **+0** |
| bank 63 (`CODE`+`RODATA`+`WORLD2`+`WORLDRO2`) | 4,232 of 7,936; **3,704** contiguous free above `$F087` | **+5 bytes** for §7's return boundary |
| switchable banks 5–61 | ~456 KiB, reachable only through `far_call` | unchanged |

**A correction to a carried-forward figure.** `M2E_HANDOFF.md` §5 records bank
63's free space as *"~4,953 plus a smaller run"*. Measured on this build it is
**3,704 contiguous**, because M2-D's `WORLD2` growth consumed the difference.
§2 requires the measured build take precedence; the handoff figure predates
M2-D's link.

**Fragmentation remains the constraint, not the total.** The overlay needs no
PRG at all; §7's boundary needs 5 bytes in bank 62 (`world_main` lives in
`WORLD`), which has 1,323 contiguous free.

### CHR, stack, timing

| | |
|---|---|
| CHR | **unchanged.** The overlay is RAM only. Three background banks at 122/109/118 of 128, battle sprites in units 16–19, font and highlight set in R1's window with 2 tiles spare |
| stack | **unchanged, 16 bytes sampled** at M2-D. The overlay adds no call; §7's boundary adds none. §3's prohibition on stack-page reuse is respected |
| initialisation cost | **zero.** §8 establishes that `stream_init` + `stream_prepare_scene` already reconstruct 100% of the proposed overlay on the returning load, which the return already performs |
| transition cost | **+~5 cycles per exploration frame** for §7's boundary, to be measured at implementation. Nothing is added to a transition itself |
| vblank | **the 109-cycle sampled minimum is not an available allocation** and nothing here draws on it. The overlay adds no NMI work |

---

## 11. The qualification matrix

**None of this has been executed. No test below has passed, because none of it
exists** — the overlay is not implemented. This is the plan 021-B would have to
satisfy.

### A. Static and host verification

| # | check | fails when |
|--:|---|---|
| A1 | every overlay alias resolves inside `$04A2-$05C1`, asserted at link time | an alias is added past the end |
| A2 | the overlay's extent equals the sum of its four physical members | a declaration is inserted between them |
| A3 | the linker map's BSS size is still **686** and ZEROPAGE still **166** | the overlay accidentally reserved storage |
| A4 | **physical allocation counted exactly once**: `ram_world.s` contains no second `.res` over the range, and the map exports no symbol in `$04A2-$05C1` that is not a known member or alias | an overlay implemented as a second region or segment |
| A5 | `ram_world.s` remains the sole production storage authority: no other module contains `.res` | a module declares its own |
| A6 | `src/world/stream.s` and `renderer.s` name **no** battle-side alias; `src/world/battle.s` names **no** exploration member of the overlay | a cross-scene reference, which is the violation the design forbids |
| A7 | `pty_*`, `bt_*`, `entry_*`, `trans_*`, `fade_*`, `occ_*`, `act_*`, the entity table, the far-call ABI and the text renderer are all **outside** the overlay range | a boundary slips |
| A8 | `resource_report.py` still reports draw 97 of 124 and surplus 13, verdict HELD | any permanent allocation crept in |
| A9 | production and fixture isolation: `make axis-fixture` and `make capacity-fixture` still build, and no fixture rule writes a production artifact | the four-override rule regresses |
| A10 | `ppu_read_vram_tile` still has no production caller, so the `chr_readback` alias stays dead | something calls it and `scene_tmp` becomes live during a readback |
| A11 | the 16-byte battle block assertion still holds and `bt_sel` is outside the overlay | the block is split |
| **A12** | **C4: every overlaid field is named in a source-level manifest as either RECONSTRUCTED or SAFELY INVALIDATED, and the mechanism named for it exists.** `attr_shadow`/`attr_mirror` → rebuilt by `stream_prepare_scene`; `attr_stage`/`attr_stage_part` → invalidated by that routine clearing `str_staged` | a field is added to the overlay with neither mechanism, which is the condition §8 shows produces a nine-attribute-byte defect |
| **A13** | **R7: every overlay alias is resolvable through the tooling** — present in `maplib.symbols` and in the generated Mesen Lua prelude | the alias exports as `REA` and is silently dropped, so every test that names it resolves nothing and the Mesen script raises. **This must pass before any test relies on an alias** |
| **A14** | **C2: every pre-existing RAM symbol keeps its baseline address**, compared against `evidence/m2e-overlay/ld65_symbol_reconciliation.txt` | the overlay relocated an allocation instead of aliasing one |

### B. Memory isolation

| # | check | method |
|--:|---|---|
| B1 | poison the overlay during battle with **`$00`, `$FF`, `$AA`, `$55` and an address-dependent pattern** (`addr & $FF`), then verify the restored scene is correct | instrumented execution only |
| B2 | detect any **read of an unwritten overlay byte** after a scene load | the per-byte write-tracking hook `measure_overlay_access.py` already implements; it must report 0 |
| B3 | **sentinels immediately outside both boundaries** — `$04A1` (`act_pending`) and `$05C2` (`ent_def[0]`) — unchanged by any battle | an off-by-one in either direction is caught by the byte that would be hit first |
| B4 | **all 81 party bytes** byte-identical across a battle | read `pty_*` before and after |
| B5 | **no write to `$6000-$7FFF` and no write to `$A001`** other than the documented protect/unprotect pairs | NVRAM and its protection register |
| B6 | shared infrastructure valid after return: queue, OAM, pads, mapper shadow, far-call ABI, text renderer, `audio_*` | compare against a pre-battle capture |
| **B7** | **C5: qualification-only battle-side CPU writes covering the ENTIRE overlay.** All 288 bytes of `$04A2–$05C1` written **from the battle side, by the CPU**, in a qualification build only — then the restored scene verified | a partial write would leave untested bytes looking safe. **CPU writes, not injected memory**: injection proves the oracle, a battle-side write proves the *ownership transfer*. The build carrying it must be isolated the way `make probe-fixture` is, and must not reach the production ROM |
| **B8** | **C6: repeated poisoned-memory transitions**, not one round trip — a sequence of exploration → battle → exploration cycles, each poisoning with a different B1 pattern, with the restored scene verified after every one | a single clean round trip can pass on leftover state that happens to be correct; a repeated sequence with changing patterns cannot |

**Whole-RAM equality must exclude `$0100-$01FF`** — the stack page is scratch by
definition, and including it once reported a *refused* `party_put` as writing
five bytes that were the test's own call mechanism. **It must not use an
indiscriminate exclusion mask otherwise.** §11B is explicit: account for
legitimate mutable runtime fields individually. The ones that legitimately differ
across a battle are `frame_count`, `nmi_count`, `idle_*`, `spare_*`, the pad
bytes, `fade_level`, `bt_*`, `demo_redraw`, the saturating counters and
`entry_*`/`trans_sup_*` (which the return deliberately writes). Each is named,
not masked by range.

**Instrumented and authentic evidence stay apart.** B1 injects memory and is
instrumented by definition; its evidence goes to the instrumented directory and
**may never be cited as describing unmodified gameplay**. C and D below must run
authentic.

### C. Scene lifecycle

Repeated transitions across representative production maps and positions:
stationary maps and scrolling maps; non-zero camera positions; map edges and
**clamped** camera positions on both axes; authored transition tiles; maps
containing NPCs; all four player facings; **held input and pending interaction at
the moment of entry and of exit**; every supported battle environment and
formation; and battle **recomposition** via `BT_F_REDRAW`.

Must include **the first visible restored frame** and **the first subsequent
column and row streaming operations** — the overlay's correctness is only
observable once the streamer reads what the reconstruction wrote.

**The eastern clamp on the overworld is mandatory**, because it is the one camera
state nothing examined before M1-E-A, and because a clamped camera is where
`stream_column` stages an off-map column.

### D. Visual restoration

Actual nametable, attribute, palette, OAM and frame observations, through
`displayed_palette_mismatches` — **the one displayed-palette oracle**; a second
copy is forbidden and `HostPaletteOracleSingleSource` enforces it.

**A non-zero PPUMASK is not proof of visual restoration**, and neither is a
correct nametable index: the M2-D black-return defect passed every logical
assertion with `ppu_mask = 28` and 24 live sprites. Required: distinct colours in
the frame, the PPU palette compared byte-for-byte against a pre-transition
reference, and agreement with a frame captured before the battle.

The M2-D interface, selection behaviour, character presentation and
demonstration animations must be preserved and re-verified.

### E. Full regression and Mesen

**The complete accepted inventory is retained and augmented, never replaced.**

| | M2-D reference | after |
|---|--:|---|
| regression tests | **1,211**, zero skips | ≥ 1,211 + new |
| Mesen items | **44** | ≥ 44 + new |
| Mesen checks | **2,022** | ≥ 2,022 + new |
| discriminating negative controls | **19** | ≥ 19 + 9 (§12) |
| ROM determinism | both ROMs reproducible | unchanged |

New Mesen scenarios: **authentic** — a battle round trip on a scrolling map at a
clamped camera, verifying the restored attributes and palettes from rendered
output; **instrumented, separate directory** — the B1 poison patterns.

Inventory reconciliation stays set algebra over test identifiers, where missing,
duplicated and unexpected are each fatal.

### F. Timing and resource budgets

Re-measure, with complete-frame accounting: NMI entry to the final PPU write;
the **water-vblank margin across all four established workloads** (the 109-cycle
minimum is a cliff and bank-63 code motion has moved it before); the complete
exploration frame; the battle frame; VRAM queue high-water and refusal counts
(66 of 84 at M2-D); OAM and scanline occupancy (28 of 64, 4 of 8); stack depth
(16); scene-transition and forced-blank duration; PRG fragmentation; internal RAM
usage.

**No rendering-enabled PPU writes outside authorised timing windows**, verified
by `tools/measure_water_vblank.py`, whose control
`tools/break_water_timing.py` must keep failing.

**Any material regression requires disposition, not silent acceptance.** §7's
boundary adds ~5 cycles per exploration frame; that is a figure to measure and
record, not to assume negligible.

### G. The execution-lifecycle oracle — proposed, NOT implemented

**This is the mechanism assignment 021-A.1 §3 requires in place of an oracle
that waits for observable memory corruption. It is a proposal. It has not been
implemented, executed or tested, and no result is claimed for it.**

#### Why a corruption oracle is the wrong instrument here

§7 established the problem precisely. Twelve to thirteen exploration routines run
after battle release and before reconstruction, and **none of them reads any of
the 288 approved bytes on that frame** — not because anything forbids it, but
because `cam_x` is a multiple of 8 at rest and a one-pixel move crosses neither a
tile boundary nor an ownership boundary. So an oracle that asks *"did the
restored scene come out wrong?"* answers **no** on a build with no return
boundary at all. It would report the violation as absent, and D2 as unnecessary.

That is U2, and it is a specific instance of a failure this project has found
repeatedly: an oracle that can only see a *consequence* is silent whenever the
consequence happens to be unreachable. The M1-E-A clamped-palette defect was
present and invisible for four milestones for the same reason.

#### What the oracle asserts instead

**That the prohibited code did not execute.** Not that memory survived; that
control never reached a consumer while the overlay had no valid owner.

The contract is §6's: between phase 8 (`battle_restore` sets `demo_redraw`) and
the completion of phase 9 (`stream_prepare_scene` returns), **no exploration
consumer may execute**. The oracle is a direct reading of that:

| | |
|---|---|
| **window** | opens when the program counter reaches `battle_restore`; closes when `stream_prepare_scene` returns |
| **prohibited set** | the entry addresses of `player_update`, `interact_update`, `npc_tick`, `ent_update_all`, `camera_update`, `stream_update`, `camera_commit`, `ms_begin`, `player_draw`, `ent_draw_all`, `ms_end` — the exact set §7's trace observed, resolved from the linker map by name |
| **verdict** | **PASS iff the prohibited set is entered zero times inside the window** |
| **instrument** | instruction-level program-counter observation, the method
`tools/measure_post_battle_continuation.py` already implements and which already
reports the baseline figure of 12–13 |
| **independent of** | memory contents entirely. No poisoning, no comparison, no palette oracle. It cannot be defeated by a consequence that happens to be unreachable |

**It discriminates today, before any overlay exists.** Run against the current
baseline it reports **12–13 prohibited entries** and must FAIL; run against a
build carrying D2's boundary it must report **0** and PASS. That is a genuine
discriminating failure on the shipped revision, which is what makes it a
qualification item rather than a tautology — and it is why control 4 in §12 can
be written to bite immediately.

**It must be stated as an execution-lifecycle claim and never as a
memory-integrity claim.** A pass means prohibited code did not run; it does not
by itself mean the restored scene is correct. §11B and §11D remain required, and
C4's reconstruct-or-invalidate manifest (A12) remains required. Three separate
claims, three separate oracles, no substitution between them.

Each must **apply cleanly**, **select a non-zero number of tests**, and produce a
**genuine discriminating failure** rather than a build, loader or discovery
error. `HostNegativeControlAnchors` and the zero-test guards in
`tools/run_farcall_controls.sh` are preserved — all three of the failures found
at M2-D's closure were of exactly these shapes.

| # | control | breaks | must FAIL | must PASS |
|--:|---|---|---|---|
| 1 | `break_overlay_bounds.py` | extends an overlay alias one byte past `$05C1` | A1, A2, B3 (the `$05C2` sentinel = `ent_def[0]`) | the rest of the battle suite, so the failure is the boundary and not the scene |
| 2 | `break_overlay_party.py` | points an overlay alias into `pty_hp_lo` | B4, A7, the party persistence tests | battle interface tests, proving the corruption is silent without B4 |
| 3 | `break_overlay_early_claim.py` | transfers ownership before `fade_out` completes — claims the overlay in `battle_enter` **above** `jsr fade_out` | the exploration fade's final frames, D | battle composition, since the battle itself is unaffected |
| 4 | `break_overlay_no_boundary.py` | **reverts D2's return boundary** | **the §11G execution-lifecycle oracle, which reports 12–13 prohibited entries** — and C7 requires exactly this: detection *independent of visible corruption* | the memory-isolation and displayed-palette tests, **which is the point**: they pass on the broken build, so the control proves the corruption oracles cannot see this defect and the lifecycle oracle can |
| 5 | `break_overlay_no_shadow_rebuild.py` | skips `stream_prepare_scene`'s `attr_shadow` rebuild on a *returning* load only | D's displayed-palette oracle | the first boot scene, proving the defect is return-specific |
| 6 | `break_overlay_stale_staging.py` | sets `str_staged` non-zero at the end of `stream_prepare_scene`, so stale staging is consumed after restoration | D, and the nine-attribute-byte signature `ram_world.s:437` describes | stationary maps, which never stage a column |
| 7 | `break_overlay_shared_service.py` | makes `stream_queue_bytes` read an overlay byte | A6, B6, and a battle-time access in the §9 audit | exploration, where the overlay is exploration-owned and the read is harmless — the asymmetry is the point |
| 8 | `break_overlay_arrival.py` | moves `entry_*` or `trans_sup_*` into the overlay range | A7, the return-position and suppression tests | the battle scene itself |
| 9 | `break_overlay_uninitialised.py` | removes the battle's initialisation of one overlay field | B2 (read-before-write) and the battle's own behaviour | exploration, since the field means nothing there |

**Control 4 is the one that justifies D2's boundary, and its must-PASS half is
as load-bearing as its must-FAIL half.** The memory-isolation and
displayed-palette tests must **pass** on the broken build. That is not a
weakness in them — it is the demonstration that this defect class is invisible
to a corruption oracle, which is precisely why condition C7 requires an
independent one. A control whose must-FAIL and must-PASS halves are both
asserted cannot be satisfied by an oracle that sees nothing.

**U2 is resolved and the resolution is recorded in §11G**, not designed around:
the control bites on the shipped revision because the oracle reads the execution
lifecycle rather than its consequences.

---

## 13. The approved architectural contract, risks and uncertainties

### Headquarters decisions — APPROVED

**All six decisions submitted under assignment 021-A are approved.** Assignment
021-A.1 §3 records the dispositions; they are the binding architectural contract
for 021-B, and they supersede the recommendations this assessment offered.

| | approved disposition | relation to the 021-A recommendation |
|---|---|---|
| **D1** | **Centrally declared scene-exclusive aliases in `ram_world.s`** | as recommended (Approach B). One `.res` authority, `=` aliases, link-time assertions, no new linker region |
| **D2** | **A mandatory structural scene return boundary** | as recommended, and **mandatory** rather than contingent on the overlay |
| **D3** | **Retain `attr_buf` AND `scene_tmp`; defer reclamation** | **differs from the recommendation, which asked for an explicit reclaim-or-retain decision now.** Headquarters chose retain-and-defer. `attr_buf`'s 64 bytes and `scene_tmp`'s 16 stay allocated, stay out of the overlay, and are not reclaimed in M2-E |
| **D4** | **Exactly 288 bytes at `$04A2–$05C1`** | as recommended (stage 1). **"Exactly"** — the stage-2 extension to the row buffers is **not** approved and must not be taken |
| **D5** | **The existing 16-byte battle state remains outside the overlay** | as recommended |
| **D6** | **The entity arrays remain outside the overlay** | as recommended |

**D3 changes the shape of §3's findings but not their content.** `attr_buf` is
still unreachable and `scene_tmp` is still 15/16 unused; what changes is the
disposition — those facts are now *recorded limitations retained by decision*,
not pending work. §10's resource figures are unaffected, because the
recommendation never proposed reclaiming them inside the overlay's accounting.

### Binding conditions

Assignment 021-A.1 §3 attaches seven conditions. Each is mapped to the
qualification item that enforces it; none is assumed satisfied.

| | condition | enforced by |
|---|---|---|
| C1 | **Zero additional permanent RAM** | A3, A8 — the linker map's BSS must stay 686 and ZEROPAGE 166, and `resource_report.py` must still report draw 97 of 124 with surplus 13 |
| C2 | **No relocated allocations or duplicate reservations** | A4, plus the ld65 reconciliation artifact: every pre-existing symbol must keep its baseline address, and no second `.res` may cover `$04A2–$05C1` |
| C3 | **No overlapping linker regions** | A4 — one `MEMORY` region, one `SEGMENTS` entry; §4 rejects the two-region mechanism precisely because ld65 cannot see the overlap |
| C4 | **Reconstruction or demonstrably safe invalidation of every overlaid exploration field** | A12 (new) and §8's table: `attr_shadow` and `attr_mirror` are *reconstructed*; `attr_stage` and `attr_stage_part` are *safely invalidated* by `stream_prepare_scene` clearing `str_staged`. **Both mechanisms must be asserted, not observed** |
| C5 | **Qualification-only battle-side CPU writes covering the entire overlay** | B7 (new) — all 288 bytes written from the battle side, by the CPU, in a qualification build only |
| C6 | **Repeated poisoned-memory transitions** | B1 and B8 (new) — not a single poisoned round trip but a repeated sequence, each round with a different pattern |
| C7 | **A negative control detecting prohibited exploration execution independently of visible corruption** | control 4, reframed around the §11G execution-lifecycle oracle. This is the condition that resolves U2 |

### Risks

| | risk | mitigation |
|---|---|---|
| R1 | **The overlay's safety during the continuation frame is currently incidental**, resting on three unasserted zero-page gates and on `cam_x` being a multiple of 8 at rest | D2's boundary makes it structural. Until D2 lands, **no overlay should be implemented** |
| R2 | A future overlay member read **unconditionally** by a post-battle consumer would be exposed immediately, with no gate to save it | D2, plus negative control 4 |
| R3 | **A stage-2 extension to the row buffers changes the risk profile**, because `stream_row`'s writes are not gated the way `attr_stage` is | Re-run §7's trace and §9's audit before extending. Do not treat stage 1's evidence as covering stage 2 |
| R4 | The overlay's correctness depends on `stream_prepare_scene` rebuilding `attr_shadow` and `attr_mirror` **in full, on every load** — which nothing currently asserts | A2/A3 plus negative control 5 |
| R5 | Bank-63 code motion has moved the water-vblank margin before (111 → 109) | §11F re-measures all four workloads. 5 bytes in bank 62 is small but the margin is a cliff, not an allowance |
| R6 | `scene_tmp` would carry a **third** name if ever overlaid | Excluded by D4, and D3 retains it unreclaimed |
| **R7** | **The approved D1 mechanism produces symbols the existing tooling cannot see.** An `=` alias exports with ld65 type `REA`; `maplib.parse_exports`' `EXPORT_RE` matches `R?L?[AZ]` and so **drops it silently**. `chr_readback` is absent from `maplib.symbols` today for exactly this reason, and `tools/container/gen_lua_symbols.py:228` builds the Mesen Lua prelude from that same helper — **a Mesen script raises on a symbol not in the prelude**, and every emulated test resolves symbols by name through it | **A13 (new) is mandatory before any alias is relied on by a test.** Options for 021-B, none chosen here: widen `EXPORT_RE` to accept address-valued equates; read the `.dbg` file's `equ` records; or have the prelude emit the alias from the overlay's own declared base. **This is a prerequisite, not a cleanup** |

### Uncertainties

| | |
|---|---|
| **U1** | **UNRESOLVED. Every measurement here is a sample.** One scrolling map on both axes, one battle, one driven interface, one resumed walk. §11C specifies the breadth qualification needs, and **a byte reported untouched is untouched by this workload** |
| **U2** | **RESOLVED by Headquarters, through §11G.** The concern was that control 4 might not discriminate at stage 1, because §7 found the continuation frame reads none of the 288 bytes. The resolution is **not** to widen the overlay until corruption becomes visible, but to assert the **execution lifecycle directly**: the control fails because prohibited code *ran*, whatever it touched. §11G specifies the oracle and condition C7 binds it |
| **U3** | **SUPERSEDED by D3.** Whether `world_render_view` is retained deliberately remains undetermined from the source, but the disposition no longer depends on it: Headquarters retains `attr_buf` and defers reclamation |
| **U4** | **UNRESOLVED.** The ~5-cycle cost of D2's boundary is **derived from the instruction timings, not measured.** §11F measures it |
| **U5** | **UNRESOLVED.** **No figure here describes a battle using the overlay**, because no such build exists. The 288-byte capacity is an allocation, not a demonstrated workload |

**Two of the five are resolved and three are not.** U2 is resolved by decision
and by the §11G mechanism; U3 is superseded by D3. U1, U4 and U5 remain open and
are all of the same kind — **they are discharged by executing the qualification,
not by argument**, and none may be treated as closed before 021-B runs it.

---

## 14. Repository status

**No production source, linker configuration, artifact or release package was
modified.** The production ROM remains
`76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3`.

### Files created

| path | |
|---|---|
| `docs/milestones/M2E_ARCHITECTURAL_ASSESSMENT.md` | this assessment |
| `tools/ram_ledger.py` | §2's ledger and ld65 reconciliation generator |
| `tools/measure_post_battle_continuation.py` | §7's instruction-level trace |
| `tools/measure_overlay_access.py` | §3/§8/§9's memory-access audit |
| `evidence/m2e-overlay/ram_ledger.md` | the full tabular ledger |
| `evidence/m2e-overlay/ram_ledger.csv` | the machine-readable ledger |
| `evidence/m2e-overlay/ld65_symbol_reconciliation.txt` | the per-symbol linker reconciliation |
| `evidence/m2e-overlay/post_battle_continuation.txt` | §7's evidence |
| `evidence/m2e-overlay/overlay_access.txt` | §9's evidence |
| `evidence/m2e-overlay/resource_report.txt` | the baseline resource figures |
| `evidence/m2e-overlay/host_tests.txt` | the host regression run |

### Files changed

**None.** No tracked file is modified; every path above is an addition.

### Verification — assignment 021-A.1 §4

| required confirmation | result |
|---|---|
| linker-symbol reconciliations remain valid | **223 of 224 declarations exported and reconciled, 0 mismatches**, plus the 1 alias and 1 unexported declaration accounted for in §2 |
| baseline resource figures unchanged | **ZP 166, BSS 686, OAM 256, queue 256, committed 1,620, unallocated 428; draw 97 of 124; surplus 13; VERDICT HELD** |
| host-test outcomes supported by retained evidence | **579 tests, OK, 0 failures**, captured in `host_tests.txt` with the revision and command |
| approved M2-D ROM byte-identical | **`76f9d9fb…`**, identical in `build/` and `release-m2d/` |
| no accepted release artifact changed | confirmed — no tracked file modified |
| no production source or linker configuration changed | confirmed — no tracked file modified |

**One correction to the 021-A report.** It stated "all 224 exported RAM symbols
agree". The precise figure is **223 reconciled declarations with 0 mismatches**;
the 224th map export is the `chr_readback` alias, and `str_sel` is a 225th
declaration that is not exported at all. Closing the accounting in both
directions is what produced findings R7 and the `str_sel` note, so the
imprecision was worth correcting rather than restating.

### Stop condition

Stopped at documentary preservation and delivery, as assignment 021-A.1 §7
requires. No production assembly is modified, no alias is implemented, no scene
control flow is changed and no qualification fixture is introduced. **Assignment
021-B must be explicitly released by the Milestone Manager before implementation
begins.**
