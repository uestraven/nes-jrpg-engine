# M2-F architectural assessment — functional combat and Resonance

**Assignment 022-A.** Architecture and resource feasibility for functional
turn-based combat and the Resonance mechanic.

> **ASSESSMENT ONLY. PRODUCTION IMPLEMENTATION IS NOT AUTHORIZED.** Nothing in
> this document is implemented. No production RAM is allocated, no production
> source is changed, the overlay contract is untouched and the accepted ROM is
> byte-identical. Every number below is marked **[MEASURED]**, **[CALCULATED]**,
> **[PROPOSED]** or **[ASSUMED]**.

| mark | meaning |
|---|---|
| **[MEASURED]** | observed this session from the accepted ROM, its map/debug files, or the reference emulator |
| **[CALCULATED]** | arithmetic over measured values |
| **[PROPOSED]** | a design proposal requiring Headquarters approval |
| **[ASSUMED]** | an unverified premise, called out so it can be challenged |

---

## 1. Executive summary and feasibility verdict

### VERDICT: **CONDITIONALLY FEASIBLE**

Functional turn-based combat and Resonance fit the accepted architecture. The
two constraints everyone expected to bind — the 288-byte overlay and the frame
budget — are both comfortable. The constraint that actually binds is **fixed
PRG capacity in bank 4**, and it is resolvable by relocating data rather than
by cutting scope.

**The four findings that decide it:**

1. **The battle frame has 19,873 cycles of idle on its worst measured
   condition — 66.7% of a frame** [MEASURED]. A battle frame runs no streamer,
   no entity update and no camera, so it is a fundamentally different frame
   from the exploration frame whose worst condition leaves **1,328**
   [MEASURED, accepted record]. Combat arithmetic costs hundreds of cycles, not
   tens of thousands. **Timing is not the binding constraint, and the
   assessment's main job was to stop people assuming it was.**

2. **A complete combat state for eight combatants fits in 217 of the 288
   overlay bytes, leaving 71 spare** [CALCULATED, §4]. That is with every field
   assignment 022-A §5 enumerates, a complete simultaneous-lifetime ledger, and
   no overlay expansion. Two decisions make it fit: **party HP/MP are updated
   directly in persistent party state** rather than staged, and **maximum HP/MP
   are derived** rather than cached.

3. **Bank 4 has only 2,172 bytes free, and combat code will not fit in it**
   [MEASURED free space; CALCULATED shortfall]. But **3,365 of bank 4's 6,020
   bytes are DATA, not code** [MEASURED] — generated battlefield tiles,
   attributes and palettes. Relocating that data to a resource bank read
   through **window B** raises bank 4's free space to about **5,274 bytes**
   [CALCULATED] while preserving one scene-level far call per frame and no
   nesting. `load_scene` already calls `world_configure_banks`, which restores
   window B to bank 1, so **the return path needs no new code** [MEASURED].

4. **The CHR discrepancies are an accounting artifact, fully reconciled**
   [MEASURED, §3.4]. The assignment's figures (122 / 109 / 118 distinct tiles)
   are correct and `config/engine-demo.json` is **stale**: it understates two
   banks and describes units 22–23 as unallocated when they hold background
   bank 2. The delta against a naive non-blank count is exactly one tile per
   bank — `BT_TILE_BACKDROP`, which is all-zero bits in all three banks.

### The conditions

| # | condition | why |
|---|---|---|
| **C1** | **Headquarters approves relocating the generated battle resource data out of bank 4 into a window-B resource bank** (D3) | without it combat code does not fit, and the alternatives are worse: splitting combat across banks needs a second far call per frame, and spending bank 63's 3,709 bytes consumes the scarcest fixed capacity in the project |
| **C2** | **Headquarters approves the 8-byte persistent RES/LCK allocation** (D2) | the numerical model uses both. The draw becomes **105 of the 124 authorized**, leaving **19**, with the **13-byte protected surplus untouched** [CALCULATED]. Not allocated by this assessment |
| **C3** | **Headquarters settles the Resonance precedence decisions in §9**, above all **trigger-before-apply ordering** and **whether a refresh reassigns creator identity** | the mechanic is not implementable without them, and §9 shows that the wrong choice permits same-action self-reaction |
| **C4** | **The all-target-plus-eight-marks worst case is resolved by vertical staggering, enforced at compile time** (D8) | §11 finds a genuine case reaching **9 sprites on one scanline** against the hardware's 8. The fix is placement, not scope, but it must be a build-time check rather than an authoring convention |
| **C5** | **ITEM is qualified through an explicitly temporary adapter, not a placeholder described as inventory** (D9) | M3 owns inventory. §12 defines the minimal interface and what may and may not be claimed |

**No blocker was found.** Every condition is a decision or a bounded piece of
engineering, not a wall.

### What is *not* feasible as currently imagined

* **Caching effective statistics and then applying Haste/Slow to the cache.**
  The cache must be invalidation-free, so speed statuses are applied **at the
  point of use**, not written into `cb_eagi` (§4.4, §8.2).
* **A general-purpose status/modifier event system.** §9 of the assignment
  forbids it and the 288 bytes would not survive it. Statuses are a fixed,
  mutually-exclusive-grouped set.
* **Treating the 71 spare overlay bytes as capacity for future systems.** They
  are the margin that makes the layout safe to implement, in a project whose
  own history includes a 288-byte range being exactly right only after two
  corrections.

---

## 2. Verified baseline and source inventory

### 2.1 Revisions [MEASURED]

| | |
|---|---|
| local `main` | `e1b17584b4de61463b1fab829e3db07bc40af694` |
| `origin/main` | `e1b17584b4de61463b1fab829e3db07bc40af694` — identical |
| assignment's accepted main | `e1b17584b4de61463b1fab829e3db07bc40af694` ✓ |
| accepted M2-E implementation | `d1ca441ef166f77aa15db3e85d07c6d453e24c21` ✓ |
| branch / HEAD | `main`, at the accepted revision |
| working tree at entry | **clean** |
| `m2e-complete` | annotated tag `e22411d…` → `e1b1758…` ✓ |
| `m2d-complete` | annotated → `fad70a8…` |
| `m1-complete` | annotated → `e54e4d4…` |

### 2.2 Reproducible build [MEASURED]

`check_determinism.py --target world` performed a complete second build and
compared byte for byte:

```
nes: identical  3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba
prg: identical  c76ebd79f55f8e0b248ef2f29121fc4ef4e97eb5800b52409269bc295d94d07e
chr: identical  c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1
determinism check passed: both builds are byte-identical
```

ROM SHA-256 matches the assignment's accepted value. Size **786,448 bytes**;
NES 2.0 header, **mapper 4**, submapper 0, 512 KiB PRG, 256 KiB CHR,
horizontal mirroring, battery, 8 KiB PRG-NVRAM, NTSC timing [MEASURED].

### 2.3 Preserved packages [MEASURED]

| package | files | status |
|---|--:|---|
| `release-m2e/` | 9 | `sha256sum -c SHA256SUMS.txt` **7 of 7 OK**; ROM byte-identical to the build |
| `release-m2d/` | 34 | unchanged |
| `release-engine/` | 38 | unchanged |
| `release-demo/` | 9 | unchanged |
| `release/` | 128 | unchanged |
| `evidence/owner-validation/` | 3 | unchanged |

### 2.4 Regression inventory reconciliation [MEASURED]

`gate_runner.py --list` yields the canonical inventory:

```
canonical inventory: 1287 tests
```

**Exactly the 1,287 the M2-E record identifies — zero drift.** The 021-C.2
qualification corrections added negative controls and harness code, not tests,
which is why the count is unchanged. Largest contributors: `test_host_world`
425, `test_emulated_world` 265, `test_emulated` 89, `test_emulated_battle` 86.
Host-only collection is **614, zero skips**, and is **artifact-dependent** —
560 with 10 skips before `make all` restored the fixture ROMs.

### 2.5 One non-material discrepancy [MEASURED]

The assignment names the repository `uestraven/nes-jrpg-engine`; the configured
remote is `https://github.com/uestraven/jrpg-engine.git`. Revisions, tags and
ROM all match, so this is a naming difference and **not** a baseline
discrepancy. Reported rather than silently reconciled.

### 2.6 Sources inspected

`CLAUDE.md`; `M2F_HANDOFF.md`, `M2E_CLOSURE.md`, `M2E_QUALIFICATION.md`,
`M2D_QUALIFICATION.md`; `BATTLE_SYSTEM_DESIGN.md`; `BATTLE_SCENE.md`,
`PARTY_STATE.md`, `PRODUCTION_MEMORY_MAP.md`, `BANKED_EXECUTION.md`,
`TEXT_RENDERING.md`, `PRODUCTION_FRAME_TIMING.md`; production assembly
(`battle.s`, `battle_entry.s`, `ram_world.s`, `world.inc`, `party.s`,
`wtext.s`, `farcall.s`, `renderer.s`, `demo.s`); generated definitions
(`world_battle.inc`, `world_battle_data.inc`, `world_party.inc`); the linker
map and debug files; the built CHR image; and `frame_budget.py`,
`resource_report.py`, `gate_runner.py`.

**Where the implementation and the documents disagree, the implementation is
taken as authoritative** — §3.4 and §3.5 are two instances.

### 2.7 Evidence produced by this assessment

New, in `evidence/m2f-assessment/`:

| file | what it is |
|---|---|
| `chr_occupancy.txt` | per-unit and per-window CHR occupancy from the built image, and the reconciliation of all four discrepancies |
| `prg_occupancy.txt` | segment extents, true sizes, per-bank occupancy and contiguous free runs from the accepted map |
| `battle_frame.txt` | complete-frame accounting for the battle frame across eight conditions |
| `window_b_reads.txt` | every read in `$A000–$BFFF` during a battle, with an exploration control proving the probe discriminating |

Two new tools, both **read-only, non-production assessment evidence rather than
qualification oracles**, and neither changes production source:

* `tools/measure_battle_frame.py` — reuses `frame_budget.py`'s accounting
  rather than copying it, with the battle call graph as the watch list.
* `tools/probe_window_b.py` — wraps the emulator's `cpu_read` to **count**
  window-B reads. Observation only: no state injected, no memory written.

---

## 3. Corrected resource ledger

### 3.1 Internal RAM by segment [MEASURED]

| segment | range | bytes |
|---|---|--:|
| `ZEROPAGE` | `$0000–$00A5` | **166** |
| stack page | `$0100–$01FF` | 256 (reserved, never storage) |
| `OAM` | `$0200–$02FF` | **256** |
| `PPUQUEUE` | `$0300–$03FF` | **256** |
| `BSS` | `$0400–$06AD` | **686** |
| **committed** | | **1,620** of 2,048 |
| **unallocated** | `$06AE–$07FF` | **428** (20.9%) |

Reservation accounting [MEASURED, `resource_report.py`]:

```
M1-D.0 reservation: 512 bytes, of which 97 drawn (assignment 019 §3 approves up to 124)
remaining reservation     415
unreserved surplus         13   (§3: must stay 13)
VERDICT: HELD -- the draw is authorised and the surplus is intact
```

**`$0800–$1FFF` is 6,144 bytes of mirrored address space, not spare RAM.**

### 3.2 Overlay membership and ownership [MEASURED]

| member | range | bytes | restoration |
|---|---|--:|---|
| `attr_shadow` | `$04A2–$0521` | 128 | **reconstructed** in full by `stream_prepare_scene` |
| `attr_mirror` | `$0522–$05A1` | 128 | **reconstructed** in full by `copy_mirror` |
| `attr_stage` | `$05A2–$05B1` | 16 | **invalidated** by clearing `str_staged` |
| `attr_stage_part` | `$05B2–$05C1` | 16 | **invalidated** likewise |
| total | **`$04A2–$05C1`** | **288** | **256 reconstructed + 32 invalidated** |

Boundaries asserted at link time: `act_pending + 1 = bov_base`,
`ent_def = BOV_END` (`$05C2`), capacity `$0120`, members contiguous and exactly
filling the range. Ownership transfer is **structural** — `battle_enter` does
not return until the battle is over, so the streamer is not called.

### 3.3 Persistent party state [MEASURED]

`PTY_MAX = 4`, 15 fields, **81 bytes** of BSS.

| | field | width | present |
|---|---|---|---|
| `PF_ID` | identity or `PTY_EMPTY` | 8-bit | ✓ |
| `PF_LEVEL` | level | 8-bit | ✓ |
| `PF_XP` | experience | **16-bit** | ✓ |
| `PF_HP`, `PF_HP_MAX` | hit points | **16-bit** each | ✓ |
| `PF_MP`, `PF_MP_MAX` | magic points | **16-bit** each | ✓ |
| `PF_ATK`, `PF_DEF`, `PF_AGI`, `PF_MAG` | base statistics | 8-bit | ✓ |
| `PF_EQ_WEAPON`, `PF_EQ_ARMOR`, `PF_EQ_ACCESSORY` | equipment **identifiers only** | 8-bit | ✓ |
| `PF_STATUS` | **persistent status flags, "bit meanings TBD"** | 8-bit | ✓ |
| RES, LCK | — | — | **ABSENT** |

**Two findings that change the memory proposal:**

* **`pty_status` already exists**, one byte per member, with its bit meanings
  explicitly undefined. **Persistent Poison and Blind need no new RAM** — they
  are two bits of a byte already allocated and already surviving exploration,
  transitions and battles (§8.6) [MEASURED].
* **Maximum HP and MP are already persistent**, so a battle never needs to
  cache them (§4.3).

### 3.4 CHR ownership — the discrepancies, resolved [MEASURED]

Measured by reading the built CHR image, `build/jrpg-engine-demo.chr`, tile by
tile. **The assignment's figures are correct and the configuration file is
stale.**

| region | physical units | PPU mapping | allocated tiles | non-blank | free |
|---|---|---|--:|--:|--:|
| world background tileset | 0 | R0 low, `$0000–$03FF` | 39 | 38 | — |
| **reserved** | 1 | rest of R0's 2 KiB window | — | 0 | — |
| **two glyph sets** | **2–3** | **R1, `$0800–$0FFF`** | **126 of 128** | **124** | **2** (tiles 254–255) |
| production sprite set | 4 | R2–R5 region in exploration | 12 frames | 48 | — |
| reserved | 5–7 | rest of the sprite table | — | 0 | — |
| animated water | 8–13 | R0, banks selected 0/8/10/12 | 3 × 39 | 114 | — |
| **battle background bank 0** | **14–15** | R0 during a battle | **122** | 121 | **6** |
| battle sprites | 16–19 | **R2–R5, the whole 4 KiB** | **234 of 256** | 234 | **22** |
| **battle background bank 1** | **20–21** | R0 during a battle | **109** | 108 | **19** |
| **battle background bank 2** | **22–23** | R0 during a battle | **118** | 117 | **10** |
| **unallocated** | **24–255** | — | — | 0 | **232 units, 237,568 bytes** |

**Discrepancy 1 — the one-tile delta.** A naive non-blank count gives 121 /
108 / 117 against the accepted 122 / 109 / 118. The missing tile is index 0,
`BT_TILE_BACKDROP`, which is **all-zero bits in every one of the three banks**
— it renders as background palette colour 0, the shared backdrop at `$3F00`.
It is allocated and used, and a blank-tile heuristic cannot see it. Verified
per bank: the only blank tile among indices 0–23 is index 0 [MEASURED].

**Discrepancy 2 — `config/engine-demo.json` is stale in three ways.** It says
units 14–15 hold 114 tiles (actual **122**), units 20–21 hold 76 (actual
**109**), and that units **22–255** are "UNALLOCATED, zero filled" when units
**22–23 hold background bank 2**. `bt_scene_chr` is
`[14, 14, 14, 20, 20, 22, 22, 20]` — **three** background banks are live, one
per (environment, formation) pair [MEASURED].

> **UNITS 22–23 ARE OCCUPIED AND MUST NOT BE CONSIDERED AVAILABLE.** The first
> genuinely free unit is **24**.

Per §4 of the assignment, **the configuration is not modified here.**
Correcting it is a documentation change this assessment recommends and does not
perform (risk R6, §16).

**Discrepancy 3 — the R1 window.** The assignment's "126 of 128" is exact:
set 1 occupies tiles 128–190 and set 2 tiles 191–253 (63 glyphs each, ASCII
32–94), so 126 tiles are allocated and **tiles 254–255 are free**. Of the 126,
**two are blank — tiles 128 and 191, the SPACE glyph of each set** — which is
why a non-blank count gives 124 [MEASURED].

**The simultaneous PPU mapping is what constrains M2-F, not the CHR total.**
During a battle: R0 selects **one** background bank (14, 20 or 22); R1 holds
the glyph sets; R2–R5 hold the battle sprites. So at any instant the
background pattern table is `one battle bank + the glyph sets` and the sprite
table is **full**:

| table | during a battle | free |
|---|---|--:|
| background `$0000–$07FF` | battle bank (R0) | 6 / 19 / 10 tiles by bank |
| background `$0800–$0FFF` | glyph sets (R1) | **2 tiles** |
| sprite `$1000–$1FFF` | units 16–19 | **22 tiles** |

**Free sprite tile indices** [MEASURED]: `48–49`, `108–109`, `168–169`,
`228–229` (four 2-tile interior gaps) and **`242–255`, a 14-tile contiguous
run** immediately above the existing indicators at 240–241. That run is where
Resonance sigils go (§11.4).

### 3.5 PRG occupancy and fixed-bank fragmentation [MEASURED]

| bank | role | used | % | free | largest contiguous run |
|---|---|--:|--:|--:|---|
| 0 | window A, tileset + sprite set | 135 | 1.6% | 8,057 | `$8087–$9FFF` = **8,057** |
| 1 | window B, maps (`RESMAP`) | 6,351 | 77.5% | 1,841 | `$B8CF–$BFFF` = **1,841** |
| **4** | **switchable, battle scene** | **6,020** | **73.5%** | **2,172** | **`$9784–$9FFF` = 2,172** |
| 62 | fixed, world | 6,879 | 84.0% | 1,313 | `$DADF–$DFFF` = **1,313** |
| 63 | fixed, runtime + world2 | 4,298 | 52.5% | 3,894 | `$F083–$FEFF` = **3,709**, plus `$FF41–$FFF9` = 185 |
| 2–3, 5–61 | **unallocated** | 0 | — | 57 × 8,192 = **466,944** | reachable only by far call |

**Bank 4's composition, measured from the map's label layout** — the finding
that decides D3:

| block | range | bytes | kind |
|---|---|--:|---|
| generated battlefield data | `$8000–$8C1D` | **3,102** | **DATA** — env tiles (576 × 2), scene tile lists (8), attributes, palettes, pose tables |
| battle code | `$8C1E–$95F7` | 2,522 | code |
| interface strings and tables | `$95F8–$96FE` | **263** | **DATA** — command/submenu/message strings |
| `bt_fade_apply` | `$96FF–$9783` | 133 | code |
| | | **6,020** | **data 3,365 / code 2,655** |

**55.9% of bank 4 is data.** [CALCULATED]

### 3.6 Stack depth [MEASURED]

| sample | depth | of 256 |
|---|--:|--:|
| exploration, pre-banked-execution (historical) | 12 | |
| banked execution observed (M2-A) | 19 | |
| battle, accepted M2-E sample | 16 | |
| **battle, this assessment's eight conditions** | **21** | **235 free** |

**This assessment observed 21 bytes, deeper than the accepted 16-byte sample.**
That is not a contradiction: it is a **larger sample**, covering actor change,
targeting and animation playback, which the accepted figure did not. It
reinforces the existing rule — **sampled stack depth is not a bound**, and
assignment 017 §1 decided against stack-page reuse. Far-call depth *n* costs
`5n + 10` bytes; M2-F adds no nesting, so it adds no far-call depth.

### 3.7 Main-thread frame cost [MEASURED]

**Two different frames, and conflating them is the error this section exists to
prevent.**

| frame | worst measured idle | of 29,781 |
|---|--:|--:|
| **exploration**, worst of 70 conditions (`frame_budget.py`, accepted record) | **1,328** | 4.5% |
| **battle**, worst of 8 conditions (`measure_battle_frame.py`, this session) | **19,873** | **66.7%** |

Battle frame detail [MEASURED, `evidence/m2f-assessment/battle_frame.txt`]:

| condition | frame | NMI side | main side | idle | idle % | phases reached |
|---|--:|--:|--:|--:|--:|---|
| steady menu | 29,778 | 1,275 | 4,310 | 24,141 | 81.1% | MENU |
| cursor moves | 29,782 | 1,274 | 8,320 | 20,144 | 67.6% | MENU |
| **actor change** | 29,780 | 1,274 | **8,581** | **19,873** | **66.7%** | MENU/TARGET |
| into ability list | 29,781 | 1,274 | 8,579 | 19,887 | 66.8% | MENU/TARGET |
| targeting | 29,780 | 1,274 | 8,567 | 19,895 | 66.8% | MENU/TARGET/ANIM |
| all-target toggle | 29,781 | 1,275 | 4,310 | 24,144 | 81.1% | MENU |
| action playback | 29,781 | 1,275 | 8,581 | 19,881 | 66.8% | MENU/TARGET |
| recompose (SELECT) | 29,781 | 1,275 | 4,582 | 23,875 | 80.2% | TARGET |

**Zero overruns, zero incomplete frames, every frame reached `wait_frame`.**
The ~4,300-cycle floor is the steady battle frame; a queued text redraw roughly
doubles it to ~8,580.

Three honest limits on this measurement:

* **Eight conditions are not an exhaustive worst case.** The accepted
  exploration figure comes from 70.
* **Scene composition is not in it.** `battle_compose` runs in **forced
  blank** — 84,563 cycles, 2.8 frames [MEASURED, accepted record] — so it
  appears in no rendered frame's accounting. M2-F must keep it that way.
* **No combat computation exists to measure.** The 19,873 figure is what is
  *available*, not what will remain.

### 3.8 Vblank timing [MEASURED, accepted record]

| | |
|---|--:|
| **minimum water-vblank margin** | **109 cycles** |
| NMI entry → last PPU write, battle, max of 40 samples | 1,674 |
| same, minimum | 624 |
| vblank window | 2,276 |

> **THE 109-CYCLE MARGIN IS NOT DISCRETIONARY CAPACITY.** It is a sampled
> minimum that **moved 111 → 109 at M2-D purely from code relocation** — an
> indexed read costs one extra cycle when its index carries across a page.
> **M2-F must re-measure it**, because relocating 3,102 bytes out of bank 4
> (D3) and adding code to bank 62/63 will move exactly the kind of boundary
> that moved it last time. M2-F must add **no** work to the NMI.

### 3.9 VRAM queue, OAM and per-scanline sprites [MEASURED, accepted record]

| | measured | ceiling |
|---|--:|--:|
| battle VRAM queue high-water | **66** | **84** (`Q_BUDGET_WORLD`) |
| queue refusals / partial drains | 0 / 0 | — |
| OAM occupancy | **28** | 64 |
| **maximum sprites per scanline** | **4** | **8** |

Queue costs that bound presentation [MEASURED, accepted record]: the menu
column **66** bytes, four party names **48**, a message line **30**, a fill
**5** regardless of count, a 16-character write **20**. `stream_queue_bytes`
**refuses a command whole**. **Any two queued text writes in one battle frame
exceed 84**, which is why `bt_update` writes at most one per frame — a
constraint M2-F inherits and §11 works within.

---

## 4. Byte-level combat memory proposal [PROPOSED]

### 4.1 The two decisions that make it fit

**Decision A — party HP and MP are updated DIRECTLY in persistent party state;
nothing is staged.** Enemy HP lives in the overlay.

| | direct update (**recommended**) | staged in the overlay |
|---|---|---|
| overlay cost | enemy HP only, **8 bytes** | all eight combatants, **24 bytes** (HP 16 + MP 8) + writeback code |
| the panel | `bt_status_all` already reads `pty_hp_*` — **unchanged** | must be retargeted at the staged copy |
| outcome semantics | battle damage **persists**, which is what a traditional JRPG does and what defeat handling needs | a writeback point that can be missed, and a mid-battle abort leaves state that agrees with nothing |
| risk | an aborted battle persists partial damage | the writeback is a new failure mode with no oracle |

The deciding argument is **the panel**. M2-D's status panel reads persistent
party state today; staging would mean either a second read path or rewriting an
Executive-approved interface. And the project's own history says a staged copy
that can disagree with its source is the shape of defect it keeps finding — the
`ent_beh` cache survived only because it has exactly one initialization point
and no invalidation point.

**Synchronization and outcome semantics** [PROPOSED]:

| outcome | party HP/MP | statuses |
|---|---|---|
| **victory** | as fought — already written | battle-only statuses cleared; Poison and Blind written to `pty_status` |
| **defeat** | as fought (all party HP 0) | M3 owns the consequence; M2-F defines the state, not the penalty |
| **escape** | as fought | battle-only cleared; Poison and Blind persist |
| **abort** (not reachable today) | as fought | same as escape |

A KO'd member's HP of 0 persisting **is the intended semantics**, and revival
outside battle is M3's.

**Decision B — maximum HP and MP are DERIVED, never cached.** For a party
member, `pty_hpmax_lo/hi` is already in persistent RAM at zero cost. For an
enemy, maximum HP is in its ROM definition. A uniform accessor branches on
side. **Saves 16 bytes** and removes a cache that could disagree with its
source.

### 4.2 The layout — 217 of 288 bytes, 71 spare

`bov_base = $04A2`. All offsets are from `bov_base`; every address below is
inside `$04A2–$05C1` and nothing moves the boundary.

#### Per-combatant arrays — 19 arrays × 8 entries = 152 bytes

Structure of arrays, indexed `0–3` party / `4–7` enemy, so a combatant index is
one register and every field is `lda cb_field, x`.

| off | address | array | what it holds |
|--:|---|---|---|
| 0 | `$04A2` | `cb_id` | party character id, or enemy definition id |
| 8 | `$04AA` | `cb_flags` | bit0 side, bit1 present, bit2 alive, bit3 eligible, bit4 defending, bit5 back row, bit6 acted-this-round, bit7 spare |
| 16 | `$04B2` | `cb_hp_lo` | current HP low — **enemies only**; party slots mirror `pty_hp_lo` for uniform reads |
| 24 | `$04BA` | `cb_hp_hi` | current HP high |
| 32 | `$04C2` | `cb_eatk` | **effective** ATK |
| 40 | `$04CA` | `cb_edef` | effective DEF |
| 48 | `$04D2` | `cb_eagi` | effective AGI — **base-derived only**, speed status applied at use |
| 56 | `$04DA` | `cb_emag` | effective MAG |
| 64 | `$04E2` | `cb_eres` | effective RES |
| 72 | `$04EA` | `cb_elck` | effective LCK |
| 80 | `$04F2` | `cb_init` | this round's initiative value |
| 88 | `$04FA` | `cb_st_incap` | incapacitation: kind in bits 4–7 (0 none, 1 Sleep, 2 Paralysis, 3 Confusion), rounds in bits 0–3 |
| 96 | `$0502` | `cb_st_speed` | speed: kind in bits 4–7 (0 none, 1 Haste, 2 Slow), rounds in bits 0–3 |
| 104 | `$050A` | `cb_st_pois_sil` | Poison rounds in bits 0–3, Silence rounds in bits 4–7 |
| 112 | `$0512` | `cb_st_blind` | Blind rounds in bits 0–3, bits 4–7 reserved |
| 120 | `$051A` | `cb_mark` | Resonance mark id, or `BT_NO_MARK` (`$FF`) |
| 128 | `$0522` | `cb_mark_meta` | creator index in bits 0–2, creator-valid in bit 3, expiry round parity in bits 4–5, bits 6–7 spare |
| 136 | `$052A` | `cb_ai` | enemy behaviour cursor / boss phase; unused for party slots |
| 144 | `$0532` | `cb_limit` | limited-use counters, two abilities × 4 bits |

#### Round and turn state — 11 bytes

| off | address | name | size | what |
|--:|---|---|--:|---|
| 152 | `$053A` | `cb_order` | 8 | initiative order: combatant indices, ascending turn |
| 160 | `$0542` | `cb_vis_pose` | 8 | per-combatant presentation pose, extending M2-D's four-member `bt_pose` to eight |
| 168 | `$054A` | `cb_turn` | 1 | index into `cb_order` |
| 169 | `$054B` | `cb_round` | 1 | round counter, used modulo 2 for mark expiry |
| 170 | `$054C` | `cb_outcome` | 1 | none / victory / defeat / escape / abort |

**`cb_count` is deliberately absent.** Population is **derived** by scanning
`cb_flags`, for the reason `ent_count` and `party_count` exist as routines: a
stored count invites a prefix bound that skips every live combatant above a
hole. Nothing may iterate on a count.

#### Action resolution — 15 bytes

One action is in flight at a time.

| off | address | name | what |
|--:|---|---|---|
| 171 | `$054D` | `act_actor` | acting combatant index |
| 172 | `$054E` | `act_ability` | ability id |
| 173 | `$054F` | `act_target` | primary target index |
| 174 | `$0550` | `act_tmask` | target bitmask — one bit per combatant, so group and multi-hit share one representation |
| 175 | `$0551` | `act_kind` | ATTACK / MAGIC / SKILL / DEFEND / ITEM / FLEE |
| 176 | `$0552` | `act_stage` | the resolution state machine's position (§6.4) |
| 177 | `$0553` | `act_hit_idx` | which hit of a multi-hit |
| 178 | `$0554` | `act_hits` | total hits |
| 179 | `$0555` | `act_dmg_lo` | this hit's resolved magnitude, low |
| 180 | `$0556` | `act_dmg_hi` | high |
| 181 | `$0557` | `act_flags` | bit0 missed, bit1 critical, bit2 fully negated, bit3 reaction triggered, bit4 mark applied, bit5 all-target, bit6 healing, bit7 spare |
| 182 | `$0558` | `act_mark_roll` | the application roll's outcome, kept for the one-roll-per-target rule |
| 183 | `$0559` | `act_react_src` | whose mark the reaction consumed |
| 184 | `$055A` | `act_cost_paid` | **the cost-deduction guard** — nonzero once cost is deducted for this action |
| 185 | `$055B` | `act_committed` | **the double-execution guard** — nonzero once the action is committed |

**`act_cost_paid` and `act_committed` are the two bytes that answer §7's
"animation playback cannot repeat a committed action or deduct its cost
twice".** They are separate because the failures are separate: a replayed
animation must not re-resolve, and a re-entered resolution must not re-deduct.

#### Arithmetic scratch — 12 bytes

| off | address | name | size | what |
|--:|---|---|--:|---|
| 186 | `$055C` | `cmb_a`…`cmb_h` | 8 | the damage pipeline's operands and intermediates |
| 194 | `$0564` | `cmb_prod` | 4 | multiply/divide accumulator, 16×8 → 24-bit |

**Combat arithmetic must NOT use `tmp0`–`tmp7`, `ptr`, `cnt0` or `cnt1`.**
`wtext_cursor` stores its row in `cnt0`, `wtext_dec` its digit count in `cnt1`,
and `tmp0`/`tmp1` are the live cursor between `wtext_cursor` and
`wtext_write` — a battle text loop that kept an index in `cnt0` already hung
`bt_load` once. `tmp7` is the only scratch byte `wtext` does not touch, which
is too little to compute damage in. Dedicated overlay scratch removes the
hazard entirely.

#### RNG — 5 bytes

| off | address | name | size | what |
|--:|---|---|--:|---|
| 198 | `$0568` | `rng_state` | 4 | 32-bit xorshift state (§7.9) |
| 202 | `$056C` | `rng_calls` | 1 | consumption counter, for deterministic testing |

#### Presentation — 17 bytes

| off | address | name | size | what |
|--:|---|---|--:|---|
| 203 | `$056D` | `anm_stage` | 1 | playback sub-state |
| 204 | `$056E` | `anm_timer` | 1 | frames remaining in the current step |
| 205 | `$056F` | `anm_subject` | 1 | combatant being animated |
| 206 | `$0570` | `anm_kind` | 1 | which animation |
| 207 | `$0571` | `anm_shake` | 1 | damage-reaction phase (§11.1) |
| 208 | `$0572` | `dmg_show` | 3 | displayed magnitude low/high + anchor column |
| 211 | `$0575` | `mark_draw` | 1 | bitmask of marks needing a redraw |
| 212 | `$0576` | `q_plan` | 4 | pending partial VRAM update descriptor (§11.2) |
| 216 | `$057A` | `q_cursor` | 1 | position within that plan |

#### The remainder

| off | address | | bytes |
|--:|---|---|--:|
| 217 | **`$057B–$05C1`** | **SPARE** | **71** |

**The arithmetic closes exactly**: offset 287 is `$05C1`, the overlay's last
byte. Total proposed **217**, spare **71** (24.7%) [CALCULATED].

### 4.3 What is deliberately NOT in the overlay

| not stored | where it lives instead | why |
|---|---|---|
| party HP/MP | `pty_hp_*`, `pty_mp_*` — updated directly | Decision A; saves 24 bytes and keeps the panel's read path |
| maximum HP/MP | `pty_hpmax_*` / enemy ROM record | Decision B; saves 16 bytes; a derived value that cannot disagree |
| enemy MP | nowhere — **enemies pay no MP** [PROPOSED] | enemy costs are free or limited-use (`cb_limit`); saves 8–16 bytes and removes a resource the player cannot see anyway |
| combatant count | derived from `cb_flags` | the `ent_count` lesson |
| battle phase, actor, command cursor | the existing **16-byte** `bt_*` state | unchanged by M2-F; `bt_phase` keeps its overlay-ownership meaning |
| persistent Poison / Blind | **`pty_status`**, already allocated | §3.3; zero new RAM |
| effective-statistic *modifiers* from status | applied at point of use | §4.4 |

### 4.4 Lifetime, initialization and access ownership

| group | lifetime | initialized | written by | reuse restriction |
|---|---|---|---|---|
| per-combatant arrays | one battle | `battle_init_state`, all 8 slots, before the first frame | combat resolution only | **never** read before that initialization; the fixture's read-before-write oracle extends to cover it |
| `cb_init`, `cb_order`, `cb_turn` | one **round** | round initialization | initiative generation | `cb_order` entries beyond the live population are invalid, not zero |
| `cb_st_*` | one battle; Poison/Blind exported at exit | `battle_init_state` from `pty_status` | status processing | durations are **nibbles**: a value above 15 is unrepresentable |
| `cb_mark`, `cb_mark_meta` | one battle, individually ≤ 2 rounds | cleared at init | Resonance processing only | creator-valid bit must be clear whenever `cb_mark` is `BT_NO_MARK` |
| `act_*` | one **action** | cleared at action commitment | the resolution state machine | `act_committed` / `act_cost_paid` cleared **only** at turn completion |
| `cmb_*` | one expression | not initialized — write before read | arithmetic only | **no caller may assume survival across a far call** |
| `rng_state` | one battle | seeded at battle entry (§7.9) | the RNG only | consumption order is part of the contract |
| presentation | one animation | animation start | presentation only | `q_plan` is valid only while `q_cursor` < its length |

**The effective-statistic cache has exactly one initialization point and no
invalidation point, deliberately** — the `ent_beh` precedent from 008-C.2,
which was architecturally accepted on that basis. It follows that:

> **Haste and Slow must NOT be written into `cb_eagi`.** The speed status is
> applied where initiative is generated, reading `cb_st_speed` beside
> `cb_eagi`. Writing it into the cache would give the cache an invalidation
> point, and the first bug would be a Slow that never wore off.

The same rule covers Blind (accuracy, at the hit roll) and Defend (`cb_flags`
bit 4, at the damage step).

### 4.5 The RES/LCK costing — costed, NOT allocated [CALCULATED]

Two new persistent arrays, `pty_res` and `pty_lck`, `PTY_MAX` bytes each:

| | now | with RES/LCK | change |
|---|--:|--:|--:|
| BSS | 686 | 694 | **+8** |
| committed RAM | 1,620 | 1,628 | +8 |
| free RAM | 428 | **420** | −8 |
| reservation draw | **97 / 124** | **105 / 124** | **+8** |
| authorized headroom remaining | 27 | **19** | −8 |
| remaining reservation | 415 | 407 | −8 |
| **protected surplus** | **13** | **13** | **0 — untouched** |

**The draw stays inside its authorization with 19 bytes to spare and the
13-byte surplus is not touched.** `resource_report.py` would still report
**HELD**.

Placement: adjacent to the existing single-byte party arrays in `ram_world.s`,
**not** between the halves of a 16-bit pair — `ram_world.s` asserts that
adjacency because `party_get` reaches a high byte at `base + PTY_MAX`. Two new
field ids `PF_RES`, `PF_LCK` and `PF_COUNT` 15 → 17, validated at the single
site `pty_resolve`.

Enemy RES and LCK come from the ROM definition and cost no RAM.

> **NOT ALLOCATED BY THIS ASSESSMENT.** D2 requests the authorization.

### 4.6 Preserved invariants

* `ram_world.s` remains the sole declaration authority; every combat name is a
  **new `=` alias over the existing overlay members**, exactly as `bov_base`
  and `bov_last` are, with the same style of link-time containment assertion —
  `.assert cb_id = bov_base`, `.assert q_cursor < BOV_END`, and an assertion
  that the proposed layout's last byte is within the range.
* The overlay's **base, exclusive end and capacity are unchanged**. No
  expansion, no second `MEMORY` region, no zero-page overlay, no stack reuse,
  no NVRAM scratch.
* The existing **16-byte** `bt_*` allocation is unchanged and stays outside the
  overlay (decision D5).
* **256 reconstructed + 32 invalidated** is unaffected: combat writes the same
  physical bytes exploration reconstructs. No redundant clear is added.
* Dormant allocations retained by Headquarters — `attr_buf`, `scene_tmp`'s
  upper 15 bytes, `str_sel` — are **not reclaimed** and not used.

---

## 5. Banking and execution architecture [PROPOSED]

### 5.1 The problem, measured

Combat needs: initiative generation and ordering, eligibility, the resolution
pipeline (accuracy, damage, criticals, elements, healing, saturation), status
application and per-round processing, Resonance application and reaction
resolution, enemy behaviour evaluation, and outcome detection.

**Estimated code size** [CALCULATED from comparable modules — `battle.s`'s 2,655
bytes of presentation, `party.s`'s 396, `stream.s`'s streaming logic]:

| subsystem | estimate |
|---|--:|
| turn/round/action state machines and dispatch | 700–900 |
| damage, accuracy, critical, element, healing arithmetic | 600–800 |
| 16×8 multiply / divide helpers | 150–250 |
| status application and per-round processing | 400–600 |
| Resonance application, reaction lookup and resolution | 500–700 |
| enemy behaviour evaluation | 400–600 |
| initiative generation and sort | 200–300 |
| RNG | 60–100 |
| outcome detection and export | 200–300 |
| presentation hooks (damage reaction, KO, sigils) | 400–600 |
| **total** | **3,610–5,150** |

**Against bank 4's 2,172 free bytes, combat does not fit.** [CALCULATED]

### 5.2 Why the obvious alternatives are worse

| option | assessment |
|---|---|
| **A second battle bank for combat logic** | **Rejected.** Code executes only from window A, one bank at a time. A frame needing both presentation (bank 4) and combat (bank 5) needs **two far calls per frame**, which the constraint forbids, or **nesting**, which is explicitly unqualified. |
| **Combat logic in fixed bank 63** (3,709 free) | **Rejected as the primary plan.** It fits numerically and needs no far call at all, but it spends the scarcest capacity in the project — bank 63 is the only home left for shared services, and an audio driver is the obvious next claimant. Retained as a **partial** fallback in §5.5. |
| **Spread combat across frames with a dispatcher** | **Not needed.** This is the right answer when cycles are scarce, and with 19,873 idle cycles they are not. Adding multi-frame state to a turn machine would add exactly the class of invalidation bug `M1D0_STREAMING_ANALYSIS.md` §4 records. |
| **Shrink the presentation** | **Rejected.** The interface is Executive-approved. |

### 5.3 The recommendation — relocate the DATA, not the code

**Move the 3,102 bytes of generated battlefield data out of bank 4 into a
resource bank read through window B (`$A000–$BFFF`).**

| | now | proposed | change |
|---|--:|--:|--:|
| bank 4 code | 2,655 | 2,655 + combat | |
| bank 4 data | 3,365 | **263** (interface strings stay) | **−3,102** |
| **bank 4 free** | **2,172** | **5,274** | **+3,102** |
| combat estimate | — | 3,610–5,150 | |
| **margin** | — | **124 to 1,664 bytes** | |

[CALCULATED]

**It fits, and the low end of the estimate is uncomfortably tight** — 124
bytes of margin against the pessimistic estimate. §16 carries this as risk R1
with two named relief valves: the 263-byte string block can follow the data
into window B, and `bt_fade_apply`'s 133 bytes could move to bank 63.

**Why window B works here** [MEASURED]:

* `mmc3_set_prg_b` already exists and `world_configure_banks` maps bank 1 into
  window B once per scene load.
* **Nothing in the battle path reads window B — MEASURED, not inferred.**
  `tools/probe_window_b.py` wraps the reference emulator's `cpu_read` to count
  every read in `$A000–$BFFF` (observation only: no state injected, no memory
  written, ROM unmodified). Across **192 battle frames** spanning MENU,
  SUBMENU, TARGET, ANIM and a SELECT recomposition: **0 reads, 0 distinct
  addresses.** The same probe over **60 exploration frames** records **1,158
  reads at 270 distinct addresses**, which is what proves the probe
  discriminating rather than silently broken — the project's rule that a
  control whose effect is invisible proves nothing. A source-level `grep` for
  `$A000`-range operands and map-pointer symbols in `battle.s` and
  `battle_entry.s` independently finds nothing, but **the grep could not see a
  computed pointer and the measurement can.** Evidence:
  `evidence/m2f-assessment/window_b_reads.txt`.
* The **streamer is not running** during a battle, so nothing else needs bank
  1 mapped.
* **`load_scene` calls `world_configure_banks`**, which restores bank 1 to
  window B. The battle return already performs a `load_scene`, so **the
  restoration costs no new code**.
* The **NMI is window-agnostic** — it runs entirely from fixed bank 63 and
  reads no resource through either window — so an NMI during a battle frame is
  unaffected.

**What M2-F must add**: one `mmc3_set_prg_b` at battle entry, after
`battle_compose` has read anything it still needs from bank 1 (it reads
nothing), and an assertion-backed test that window B holds the battle resource
bank throughout the battle and bank 1 afterwards.

### 5.4 The per-frame execution model

**Unchanged from M2-D: exactly one scene-level far call per frame.**

```
main_loop (fixed bank 63)
  jsr wait_frame
  jsr water_tick                 <-- immediately after wait_frame; see §3.8
  jsr handle_input
  lda bt_phase / bne  ...        <-- the M2-E return boundary, unchanged
  far_bank = 4 ; far_addr = battle_frame
  jsr far_call                   <-- THE ONE CALL, 149 cycles
      battle_frame (bank 4, window A)
        bt_input                 read pad1, advance the selection interface
        combat_tick              <-- NEW: the turn/action state machine
        bt_update                at most ONE queued text write per frame
        presentation             ms_begin / draw / ms_end
      rts
  (far_call restores window A from mmc3_banks + 6)
```

**Preserved** [all MEASURED as true of the accepted build, and unchanged by
this proposal]:

| guarantee | how it is preserved |
|---|---|
| one scene-level far call per frame | combat lives in bank 4 beside presentation |
| no nested far calls | `combat_tick` is an ordinary `jsr` inside bank 4 |
| no mapper writes from NMI | M2-F adds nothing to the NMI |
| no switchable-bank dependency in NMI | the handler stays in fixed bank 63 |
| mapper restoration | `far_call` restores window A from `mmc3_banks + 6`; window B is restored by the return's `world_configure_banks` |
| **84-byte queue budget** | at most one queued text write per frame, as M2-D already enforces |

**Window B is read through computed pointers only, never executed** —
invariant 11 is satisfied because no code is placed there.

### 5.5 Complete-frame accounting for the proposed battle frame [CALCULATED]

| component | cycles | basis |
|---|--:|---|
| NMI side | 1,275 | [MEASURED] |
| `far_call` | 149 | [MEASURED, accepted ABI] |
| presentation + interface, worst observed | 8,581 | [MEASURED] — includes a queued text redraw |
| **combat computation, estimated worst turn** | **3,000–6,000** | [CALCULATED] — one action's resolution against up to 4 targets, with status and Resonance processing |
| **total** | **13,005–16,005** | |
| **remaining idle** | **13,776 to 16,776** | of 29,781 |

**Even the pessimistic estimate leaves more than 45% of the frame idle.**
[CALCULATED]

Three rules keep it that way, and they are architecture rather than
optimization:

1. **Resolution is spread over the action state machine's stages, one stage per
   frame where a stage is expensive** (§6.4). A four-target group spell
   resolves one target per frame, which is also what the presentation wants.
2. **Scene composition stays in forced blank.** 84,563 cycles is 2.8 frames
   and must never be attempted with rendering on.
3. **No far call from inside anything that reads through a window**, and no
   second far call per frame.

> **Proposed estimates are kept separate from measured evidence throughout this
> section.** The only measured figures are the 19,873-cycle idle, the 1,275
> NMI side, the 8,581 presentation worst case, the 149-cycle far call and the
> bank occupancies. Everything about combat's own cost is an estimate, because
> no combat code exists.

---

## 6. Round, turn and action state machines [PROPOSED]

### 6.1 Carried-forward design

From `BATTLE_SYSTEM_DESIGN.md` §1–§2 and the assignment's §7: **maximum four
party and four enemies**; **individual initiative turns within rounds**;
**substantial initiative variance influenced by AGI**; **commands chosen
immediately before execution**; **no advance turn-order display**; **no ATB**;
**revived combatants become eligible in the following round**; **defending
lasts until the actor's next turn**; **initiative modifications affect
subsequent round ordering**.

### 6.2 The battle state machine

`bt_phase` keeps its existing seven values and its overlay-ownership meaning.
Combat adds no phase constant; it adds `act_stage` **within** the existing
phases, which is what keeps the M2-E return boundary intact.

```
            battle_enter
                 |
                 v
        [ BT_PHASE_ENTER ]  compose in forced blank, seed RNG,
                 |          battle_init_state for all 8 slots
                 v
        ROUND INIT  <-------------------------------+
         roll cb_init, sort cb_order, cb_turn = 0   |
         tick round-scoped statuses, expire marks   |
                 |                                  |
                 v                                  |
        TURN SELECT ---- no eligible actor ---------+
         advance cb_turn past ineligible slots      |
                 |                                  |
     +-----------+--------------+                   |
     | party actor              | enemy actor       |
     v                          v                   |
[ MENU / SUBMENU / TARGET ]  AI SELECT              |
 player chooses              resource-driven        |
     |                          |                   |
     +-----------+--------------+                   |
                 v                                  |
        COMMIT  act_committed = 1                   |
         deduct cost, act_cost_paid = 1             |
                 |                                  |
                 v                                  |
        [ BT_PHASE_ANIM ]  RESOLVE + PLAYBACK       |
         act_stage walks §6.4                       |
                 |                                  |
                 v                                  |
        TURN COMPLETE                               |
         clear act_*, defending expiry              |
                 |                                  |
         more turns? --- yes ---> TURN SELECT        |
                 | no                               |
                 v                                  |
        ROUND EXPIRE  cb_round += 1 ----------------+
                 |
         outcome? ---> [ BT_PHASE_EXIT ] -> battle_restore
```

### 6.3 Transitions and permitted mutations

| transition | condition | permitted mutations |
|---|---|---|
| ENTER → ROUND INIT | composition complete, fade done | all per-combatant arrays; `rng_state` |
| ROUND INIT → TURN SELECT | `cb_order` built | `cb_init`, `cb_order`, `cb_turn`, `cb_round`, status durations, mark expiry |
| TURN SELECT → MENU | actor is a party member and **eligible** | `bt_actor`, `bt_cmd`, `bt_sub`; **no combat state** |
| TURN SELECT → AI SELECT | actor is an enemy and eligible | `cb_ai`, `act_*`; **never party state** |
| TURN SELECT → TURN SELECT | actor ineligible | `cb_turn` only |
| TURN SELECT → ROUND EXPIRE | `cb_turn` past the end of `cb_order` | `cb_round` |
| MENU/TARGET → COMMIT | a valid target exists and the cost is payable | `act_*` |
| COMMIT → RESOLVE | `act_committed` set **in the same step as** the cost deduction | HP, MP, statuses, marks, `cb_flags` |
| RESOLVE → TURN COMPLETE | `act_stage` reached its terminal stage | clears `act_*` |
| TURN COMPLETE → TURN SELECT | an actor remains and no outcome | `cb_flags` bit 4 (defending) expiry for this actor |
| any → EXIT | outcome detected | `cb_outcome` only |

**Forbidden mutations, each with a negative control in §14:** the selection
interface must not write HP, MP, statuses or marks; AI must not write party
base statistics; presentation must not write combat state at all; and
**nothing outside COMMIT may set `act_committed` or `act_cost_paid`**.

### 6.4 The action resolution state machine — `act_stage`

Ordered, and **the order is the contract** that §9 proves things about.

| stage | what happens | may it repeat? |
|--:|---|---|
| 0 `VALIDATE` | re-validate the target against current state; a dead or absent target is re-selected per §6.6 | yes, idempotent |
| 1 `COST` | deduct MP/HP/limited-use **once**, guarded by `act_cost_paid` | **no** |
| 2 `ANNOUNCE` | queue the message line (≤ 30 queue bytes, one write) | yes |
| 3 `WINDUP` | actor animation; the 8-pixel ready displacement | yes |
| 4 `PER_TARGET_HIT` | accuracy roll for the current `act_tmask` bit | **no**, per target |
| 5 `PER_TARGET_REACT` | **Resonance REACTION check — before application** (§9.3) | **no**, per target |
| 6 `PER_TARGET_RESOLVE` | damage/healing arithmetic, saturation, apply to HP | **no**, per target |
| 7 `PER_TARGET_APPLY` | **Resonance APPLICATION roll** (§9.3) | **no**, per target |
| 8 `PER_TARGET_STATUS` | status application roll | **no**, per target |
| 9 `PER_TARGET_SHOW` | damage reaction, number, KO check for this target | yes |
| 10 `NEXT_TARGET` | advance to the next `act_tmask` bit, or the next hit of a multi-hit; back to stage 4 | — |
| 11 `SETTLE` | actor returns; clear `mark_draw` | yes |
| 12 `DONE` | terminal | — |

**Stages 4–9 run once per (target, hit) pair** and the loop back is stage 10.
**Stage 1 runs exactly once per action, whatever the target count** — a group
spell pays its cost once (§7.7).

**Expensive stages take a frame each.** A four-target group spell therefore
takes at least 4 × (stages 4–9) frames, which is also the readable
presentation.

### 6.5 The double-execution and double-cost guards

> **`act_committed` and `act_cost_paid` are the whole answer to "animation
> playback cannot repeat a committed action or deduct its cost twice".**

* `act_cost_paid` is set **in stage 1, in the same code path as the
  deduction**. Stage 1 tests it first and skips if set. **Re-entering stage 1
  for any reason cannot deduct twice.**
* `act_committed` is set at COMMIT and tested by the input handler: **while it
  is set, no controller input can start another action.** This is also the
  answer to "repeated controller input" — the A button during playback is
  consumed and ignored, exactly as `act_pending` coalesces presses in
  exploration.
* Both are cleared **only at TURN COMPLETE**, never by the presentation.
* A per-(target, hit) bit in `act_tmask` is **cleared as it is consumed**, so a
  replayed stage cannot hit the same target twice within one action.

### 6.6 The awkward cases, resolved [PROPOSED]

| case | resolution |
|---|---|
| **skipped turn** (Sleep, Paralysis, KO at turn start) | TURN SELECT skips the actor without entering MENU. **The status still ticks** at round init, so a skipped turn is not a free turn. Confusion does **not** skip — it redirects targeting (§8.3) |
| **KO during action processing** | the target's `cb_flags` alive bit clears at stage 9. Remaining `act_tmask` bits are **kept**: a group spell still resolves against the others. A *single*-target action whose target dies mid-multi-hit **stops**, remaining hits are discarded, and **no cost is refunded** |
| **actor KO'd mid-action** (a counter, or Poison at round init) | the action **completes**. Commitment already happened; unwinding it would need a transaction log the 288 bytes cannot afford, and traditional JRPGs resolve the committed action |
| **simultaneous defeat** (last enemy and last party member fall in the same action) | **DEFEAT takes precedence.** Checked in the fixed order defeat → victory at stage 9, so the result is deterministic and not dependent on target order |
| **invalidated target** (dead or absent by the time the action resolves) | stage 0 re-validates. **Single target** → redirect to the nearest live combatant on the same side; if none, the action is **fully negated** (cost already paid, `act_flags` bit 2 set, no reaction possible per §9). **Group** → the dead target's bit is cleared and the rest resolve |
| **cancelled action** | cancellation is only permitted **before** COMMIT. B in TARGET returns to MENU, B in MENU returns to the previous actor only if that actor has not committed. **After COMMIT there is no cancel** |
| **repeated controller input** | `act_committed` blocks new actions; the existing one-frame publication discipline (`act_result`'s lesson) means a press is consumed on the frame it resolves |
| **no eligible actor at all** (whole party asleep) | TURN SELECT exhausts `cb_order` and the round expires. Statuses tick, so the deadlock is bounded by the longest incapacitation duration — **15 rounds maximum**, because durations are nibbles |

### 6.7 Victory, defeat, escape and return

| outcome | condition | `cb_outcome` | then |
|---|---|--:|---|
| **victory** | no enemy has `cb_flags` alive | 1 | clear battle-only statuses, export Poison/Blind to `pty_status`, M3 owns rewards |
| **defeat** | no party member has alive | 2 | export nothing; M3 owns the consequence |
| **escape** | a FLEE action succeeded (§7.11) | 3 | export Poison/Blind |
| **abort** | not reachable in M2-F | 4 | reserved |

**Return to exploration is unchanged and must stay unchanged**:
`battle_restore` leaves `bt_phase` at `BT_PHASE_EXIT`, the guard in `demo.s`
branches back to `main_loop`, and the reload branch clears the phase **after**
`load_scene` and the fade. The direct-load path must be at **full brightness
before the scene's palettes are installed** — the defect that shipped a black
screen past a passing qualification.

---

## 7. Numerical combat model and RNG [PROPOSED]

> **Every constant in this section is PROVISIONAL and requires Headquarters
> approval.** The formulas, widths, order, rounding and bounds are the
> proposal; the numbers are a starting point chosen to make the statistics
> matter.

### 7.1 Widths, bounds and conventions

| quantity | width | range | rationale |
|---|---|---|---|
| HP, MP (current and max) | **16-bit** | 0–9,999 | `PF_HP` is already 16-bit; **9,999 is the panel's four-digit limit** and the asset compiler already refuses an authored maximum above it |
| ATK, DEF, AGI, MAG, RES, LCK | **8-bit** | 1–255, demo range **1–99** | one byte per statistic; the demo is 30–60 minutes |
| level | 8-bit | 1–99 | |
| damage, healing | **16-bit** intermediate, **clamped to 0–9,999** | | a 16×8 product needs 24 bits of intermediate; see `cmb_prod` |
| probabilities | 8-bit percent | 0–100 | compared against `rng_range(100)` |
| durations | **4-bit** | 0–15 rounds | nibble-packed (§4.2) |

**Conventions, applied everywhere:**

* **Integer arithmetic only.** No fixed point.
* **Division is by powers of two where possible** (`lsr`), and
  `floor` otherwise. **All division truncates toward zero.**
* **Saturating, never wrapping.** Every add clamps at the maximum and every
  subtract at 0. A 16-bit HP add that would exceed `hp_max` yields `hp_max`.
* **Minimum damage is 1** on any hit that is not a miss and not fully negated,
  so a high-DEF target is tough rather than invulnerable.
* **Evaluation order is fixed and is part of the contract**, because
  truncation makes it observable: `base → attacker scaling → defender
  reduction → row → element → critical → clamp`.

### 7.2 Effective statistics

```
eff(stat, combatant) = clamp(1, 255, base(stat) + equipment_delta(stat))
```

For a party member, `base` is `pty_<stat>`; **`equipment_delta` is 0 in M2-F**
and the term exists so M3 can fill it without changing a formula (§12.2). For
an enemy, `base` comes from the ROM record and there is no equipment term.

Computed **once**, at `battle_init_state`, into `cb_e*`. **Status modifiers are
NOT folded in** (§4.4).

### 7.3 Initiative and tie-breaking

```
cb_init[i] = eff_agi_with_speed(i) + rng_range(AGI_VARIANCE)
eff_agi_with_speed(i) = clamp(1, 255,
        cb_eagi[i] * speed_num(i) / speed_den(i))
  where Haste = 3/2, Slow = 1/2, none = 1/1
```

| constant | provisional value | effect |
|---|--:|---|
| `AGI_VARIANCE` | **24** | "substantial variance": a 12-point AGI gap is usually but not reliably decisive |

Ordering is **descending `cb_init`**. **Ties break by combatant index**, which
is deterministic, testable, and slightly favours the party (indices 0–3) — a
defensible bias in a game that should be "challenging but fair".

**Initiative modifications affect subsequent rounds**: Haste or Slow applied
during round *n* changes `cb_init` at round *n+1*'s initialization, never
mid-round. The order within a round is fixed once `cb_order` is built, which is
also what makes "no advance turn-order display" honest rather than hidden.

**Why 24 and not a multiplier**: an additive variance keeps a slow character
occasionally fast without ever making AGI irrelevant, and it is one `rng_range`
call. With demo AGI in 8–40, a 24-point window means the fastest party member
leads most rounds and is not guaranteed to.

### 7.4 Physical damage — scaled subtraction

```
raw   = cb_eatk[a] * power / 16                  ; power is the ability's, 16 = x1.0
red   = cb_edef[t] / 2
dmg   = raw - red
dmg   = dmg * row_num / row_den                  ; §7.8
dmg   = dmg * elem_num / elem_den                ; §7.9
if critical: dmg = dmg * 3 / 2
if defending: dmg = dmg / 2
dmg   = clamp(1, 9999, dmg)
```

[PROPOSED] **Scaled subtraction is retained** as the design requires. `power`
is an 8-bit ability field in sixteenths, so an ordinary attack is `power = 16`
and a heavy skill `power = 28` without a second multiply width.

### 7.5 Magical damage

```
raw   = cb_emag[a] * power / 16
red   = cb_eres[t] / 2
... identical pipeline from here, EXCEPT row has no effect (§7.8)
```

**RES is to MAG what DEF is to ATK**, which is the simplest rule that makes the
eighth statistic matter and is why D2 asks for it.

### 7.6 Accuracy, evasion and criticals

```
hit = ability_accuracy
    + (cb_eagi[a] - cb_eagi[t]) / 4
    - (BLIND_PENALTY if blind(a))
hit = clamp(5, 99, hit)
miss if rng_range(100) >= hit
```

| constant | provisional | note |
|---|--:|---|
| `ability_accuracy`, ordinary attack | **90** | |
| AGI divisor | **4** | a 20-point AGI advantage is +5 to hit |
| `BLIND_PENALTY` | **40** | Blind is punishing but not disabling |
| accuracy floor / ceiling | **5 / 99** | **nothing is ever a guaranteed hit or a guaranteed miss** |

**Criticals are luck-influenced:**

```
crit = CRIT_BASE + cb_elck[a] / 4
crit = clamp(0, CRIT_CAP)
critical if rng_range(100) < crit
```

| constant | provisional | note |
|---|--:|---|
| `CRIT_BASE` | **2** | |
| LCK divisor | **4** | LCK 40 → +10 |
| `CRIT_CAP` | **25** | LCK cannot make criticals routine |
| critical multiplier | **× 3 / 2** | deliberately not × 2; see §7.13 |

**Healing is never critical** and never misses.

### 7.7 Healing and ability costs

```
heal = cb_emag[a] * power / 16 + ability_flat
heal = heal / 2  if the group toggle is active        ; §7.10
hp   = min(hp + heal, hp_max)                          ; saturating
```

**Costs** — four kinds, as the design requires:

| kind | field | deduction |
|---|---|---|
| free | cost = 0 | none |
| **MP** | `cost_mp` 8-bit | `pty_mp` (party). **Enemies pay no MP** |
| **HP** | `cost_hp` 8-bit | `pty_hp` / `cb_hp`; **may not reduce the payer below 1** — an HP cost cannot be suicide |
| **limited-use** | `cost_slot` 0–1, charges 0–15 | a nibble of `cb_limit`, restored at battle **start**, not within a battle |

**Cost is checked at MENU** (an unaffordable ability is not selectable) **and
deducted exactly once at stage 1**, guarded by `act_cost_paid`.

**No separate skill-point resource exists** — SKILL abilities use MP, HP or
limited-use charges, per the assignment.

### 7.8 Defence and row modifiers

| situation | multiplier | applies to |
|---|---|---|
| **DEFEND** active (`cb_flags` bit 4) | **× 1/2** | all incoming damage |
| **back row**, dealing melee | **× 1/2** | the attack's outgoing damage |
| **back row**, receiving melee | **× 1/2** | incoming melee only |
| back row, ranged / magic / healing | **× 1** | **unaffected** — the design is explicit |

[Carried forward from `BATTLE_SYSTEM_DESIGN.md` §2.] Row is `cb_flags` bit 5,
and M2-D already **renders** the row with a horizontal offset, so it is visible
before it means anything. **Changing a character's row is not in M2-F** — the
design's open decision 6.

`DEFEND` is set at the actor's turn and **cleared at the start of that actor's
next turn**, which is `cb_flags` bit 4 cleared at TURN COMPLETE for that actor
one full cycle later.

### 7.9 Elements, resistance and immunity

A 4-bit element id (0 = none/physical, 1–8 used, 9–15 reserved) on each ability
and a **2-bit affinity per element** on each combatant definition, packed 4
affinities per byte — **4 bytes per enemy record** covers 8 elements.

| affinity | multiplier | |
|--:|---|---|
| 0 | **× 1** | neutral |
| 1 | **× 2** | weak |
| 2 | **× 1/2** | resistant |
| 3 | **× 0** | **immune → the action is FULLY NEGATED** |

**A fully negated action cannot trigger a Resonance reaction** (§9.3) and sets
`act_flags` bit 2. **Immunity is the only route to zero damage** — the
minimum-1 clamp is applied *after* the element multiplier only when the
affinity is not immune.

**Enemy weaknesses and resistances are hidden from the player**, per the
design, and **no automatic tactical recommendation exists**.

### 7.10 The group toggle

> **A toggled group spell retains its full MP cost and applies half potency per
> target.**

```
if act_flags bit5 (all-target):
    magnitude = magnitude / 2        ; AFTER attacker scaling and defender
                                     ; reduction, BEFORE row and element
```

**The rounding and interaction rules, stated because truncation makes them
observable** [PROPOSED]:

* The halving **truncates** (`lsr`), so an odd magnitude loses the remainder:
  magnitude 7 → 3.
* It is applied **once**, to each target's own magnitude, **after** the
  defender's reduction — so a high-DEF target is not halved twice.
* The **minimum-1 clamp is applied last**, so a halved value never becomes 0
  except by immunity.
* The halving **does not** affect the accuracy roll, the critical roll, status
  application probability, or cost.
* It **does** reduce Resonance application probability (§9, `GROUP_MARK_MALUS`).
* Healing is halved by the same rule.

### 7.11 Flee

```
flee = FLEE_BASE
     + (cb_eagi[a] - fastest_live_enemy_agi) / 2
     + cb_elck[a] / 8
flee = clamp(5, 90, flee)
```

| constant | provisional |
|---|--:|
| `FLEE_BASE` | **50** |
| cap | **90** — fleeing is never certain |

A failed flee **consumes the turn**. Fleeing is forbidden in a boss encounter
by a flag on the encounter record (M2-G's authority).

### 7.12 The RNG [PROPOSED]

**A 32-bit xorshift, 4 bytes of state, with an explicit consumption contract.**

```
; rng_next -> A, advancing rng_state (4 bytes) and rng_calls
x ^= x << 13 ; x ^= x >> 17 ; x ^= x << 5      (32-bit xorshift)
return the low byte
```

| property | choice | why |
|---|---|---|
| algorithm | **32-bit xorshift** | ~40–60 cycles in 6502, period 2³²−1, no multiply, passes the bit-level tests that matter at this scale. An 8-bit LFSR has a 255-step period — a battle would visibly cycle |
| state | **4 bytes**, in the overlay | zero permanent RAM |
| **seeding** | at battle entry, from `frame_count` ⊕ `cb_id[]` ⊕ a fixed odd constant, **never zero** | a zero state is a xorshift's fixed point. The seed is *not* `frame_count` alone, because a scripted encounter entered at a deterministic frame would repeat |
| **deterministic testing** | a test-only entry point seeds a **known** value, and `rng_calls` makes consumption observable | the seed path is the only test hook; the generator is production code |
| **range reduction** | **rejection sampling**: for `rng_range(n)`, reject values ≥ `256 - (256 mod n)` and redraw | `% n` biases low values — for `n = 100` the first 56 values are 1.5% likelier. A battle makes thousands of rolls and the bias would show up as a damage skew |
| **distribution bias** | eliminated by rejection, bounded by a redraw cap of 8, after which the value is taken modulo `n` | an unbounded redraw loop has no worst-case frame cost; 8 redraws make the residual bias ~10⁻¹⁰ |
| **consumption order** | **fixed and contractual**: initiative (one per combatant, index order) → accuracy → critical → element-free → Resonance application → status application → AI selection | a reordered consumption changes every outcome from the same seed, so it must be pinned by a test or no RNG test means anything |

**`rng_calls` is the oracle that makes the consumption order testable** — a
test asserts both the outcome and the number of draws, so a refactor that adds
a draw fails loudly.

### 7.13 Worked examples [CALCULATED from the proposed constants]

**Setup.** ROWAN (party, front): ATK 28, DEF 18, AGI 22, MAG 10, RES 12,
LCK 14, HP 180/180. SABLE (party, back): ATK 14, DEF 11, AGI 31, MAG 30,
RES 22, LCK 20, MP 48/48. GRUB (enemy): ATK 16, DEF 10, AGI 12, RES 6, HP 44,
fire-weak. BOSS: ATK 34, DEF 26, AGI 18, RES 24, HP 900, fire-resistant.

**Example 1 — ROWAN attacks GRUB (ordinary, front row, power 16).**
```
raw  = 28 * 16 / 16            = 28
red  = 10 / 2                  =  5
dmg  = 28 - 5                  = 23
row  = front, melee            x1   -> 23
elem = none                    x1   -> 23
hit  = 90 + (22-12)/4 = 92, clamped 92   -> hits unless rng_range(100) >= 92
crit = 2 + 14/4 = 5            -> 5% chance; if critical, 23*3/2 = 34
GRUB (HP 44) dies in 2 hits, or 1 critical + 1 hit.
```

**Example 2 — SABLE casts a fire spell on GRUB (power 24, MP 6).**
```
raw  = 30 * 24 / 16            = 45
red  = 6 / 2                   =  3
dmg  = 45 - 3                  = 42
row  = back, MAGIC             x1   -> 42   (row does not affect magic)
elem = fire vs fire-weak       x2   -> 84
clamp                                -> 84
GRUB dies in one cast. MP 48 -> 42.
```

**Example 3 — the same spell toggled to all-target, four GRUBs.**
```
per target: raw 45, red 3, dmg 42
group halving                  /2   -> 21
elem fire-weak                 x2   -> 42
GRUB (44 HP) SURVIVES with 2 HP.
MP cost is UNCHANGED at 6.
```
**This is the group toggle behaving exactly as intended**: four targets for one
cost, at a real price — each survives where a single cast would kill.

**Example 4 — BOSS attacks ROWAN; ROWAN is DEFENDING.**
```
raw  = 34 * 16 / 16            = 34
red  = 18 / 2                  =  9
dmg  = 34 - 9                  = 25
defending                      /2   -> 12
ROWAN (180 HP) survives 15 such hits; 7 if not defending.
```

**Example 5 — BOSS attacks SABLE in the back row with a melee attack.**
```
raw 34, red 22/2 = 11, dmg = 23
back row receiving melee       /2   -> 11
SABLE's back row halves it. A ranged or magical boss attack would not be halved.
```

**Example 6 — the minimum-damage clamp.**
```
SABLE (ATK 14) attacks BOSS (DEF 26):
raw = 14, red = 13, dmg = 1 -> clamp(1, ...) = 1
```
A physically weak character is **useless but not harmless** against a tank,
which is the intended shape: SABLE should be casting.

### 7.14 Preliminary balance analysis [CALCULATED]

**Does each statistic matter?**

| statistic | observable effect in the examples |
|---|---|
| **ATK** | 28 vs 14 is a 23-vs-1 damage difference against DEF 26 — scaled subtraction makes ATK sharply non-linear against armour, which is what makes party composition matter |
| **DEF** | DEF 26 reduces ROWAN's 28 raw to 15; DEF 10 reduces it to 23. A 16-point DEF gap is a **35% damage reduction** |
| **AGI** | ±24 variance against an AGI gap of 9 (22 vs 31) means SABLE leads most rounds, not all. AGI also gives ±5 accuracy per 20 points |
| **MAG** | 30 vs 10 is 45 vs 15 raw — magic is the back row's reason to exist |
| **RES** | GRUB's RES 6 vs BOSS's RES 24 is 3 vs 12 reduction, so the boss resists magic meaningfully without being immune |
| **LCK** | LCK 14 → 5% criticals, LCK 20 → 7%, LCK 40 → 12%, capped at 25%. Small, steady, and it also feeds Resonance application (§9) and flee |

**Are the extremes bounded?**

* **Maximum single hit**, demo range: ATK 99, power 28, DEF 1, critical,
  weakness → `(99*28/16 - 0) * 2 * 3/2` = **519**. Against a 900-HP boss that
  is 58% — large, requiring maximum statistics, a heavy skill, a weakness and a
  critical together.
* **Minimum** is 1, by clamp.
* **No multiplicative stacking blows up**: the only multipliers are row (1/2),
  element (2 or 1/2), critical (3/2) and defend (1/2), and the critical is
  **3/2 rather than 2** precisely so that critical + weakness is ×3 rather than
  ×4.

**Is grinding mandatory?** No — and the reason is structural rather than a
balance claim: **the demonstration is 30–60 minutes with no experience curve
tuned for attrition**, scaled subtraction means a level advantage shows up as
armour penetration rather than as an HP race, and the damage floor of 1
guarantees any party can finish any fight eventually. **This is a
[PROPOSED] expectation, not a measured one** — real balance needs the
encounter set, which is M2-G's.

---

## 8. Status-effect contract [PROPOSED]

### 8.1 Storage

Four bytes per combatant, 32 bytes total, nibble-packed (§4.2). **Mutually
exclusive groups make an illegal combination unrepresentable** rather than
checked, which is this project's preferred shape.

| byte | bits 4–7 | bits 0–3 |
|---|---|---|
| `cb_st_incap` | kind: 0 none, 1 **Sleep**, 2 **Paralysis**, 3 **Confusion** | rounds remaining |
| `cb_st_speed` | kind: 0 none, 1 **Haste**, 2 **Slow** | rounds remaining |
| `cb_st_pois_sil` | **Silence** rounds | **Poison** rounds |
| `cb_st_blind` | reserved | **Blind** rounds |

**Mutually exclusive:** Sleep / Paralysis / Confusion (one incapacitation at a
time); Haste / Slow (one speed modifier). **Independent:** Poison, Silence,
Blind, and any one incapacitation plus any one speed modifier — so up to
**five** effects can be live on one combatant simultaneously.

**Persistent statuses need no new RAM.** `pty_status` already exists with
undefined bit meanings: **bit 0 = Poison, bit 1 = Blind**, bits 2–7 reserved.
Durations are *not* persistent — a persistent Poison is "poisoned until cured",
and it enters the next battle with a fresh duration.

### 8.2 Effects

| status | effect | applied where |
|---|---|---|
| **Poison** | at round init, HP −`max(1, hp_max / 16)`; **cannot reduce below 1** | round init |
| **Sleep** | turn skipped; **cleared immediately when the sleeper takes damage** | TURN SELECT; damage stage 9 |
| **Silence** | MAGIC unavailable; SKILL still available | MENU, as an unselectable command |
| **Blind** | accuracy −40 | the hit roll |
| **Paralysis** | turn skipped; **not** cleared by damage | TURN SELECT |
| **Confusion** | turn **not** skipped — the actor acts with a **random target on a random side** | AI-style target override at COMMIT |
| **Haste** | effective AGI ×3/2 for the **next** round's ordering | round init |
| **Slow** | effective AGI ×1/2 likewise | round init |

**Poison cannot kill.** That is a deliberate choice: a status that kills during
an unskippable round-init tick is the kind of thing a player experiences as
unfair, and it also avoids a KO occurring outside any action's resolution.

### 8.3 Application and resistance

```
apply = ability_status_chance - cb_eres[t] / 4
apply = clamp(0, 95, apply)
applied if rng_range(100) < apply
```

* **Immunity** is a per-combatant 8-bit mask in the ROM record — one bit per
  status. An immune target's roll is skipped entirely.
* **95 is the cap**: no status application is ever guaranteed.
* A **KO'd** target cannot receive a status.

### 8.4 Duration, refresh and replacement

| event | result |
|---|---|
| applying the **same** status | **duration refreshes** to the ability's value (not additive) |
| applying a **different** status in the **same exclusive group** | **replaces** it, with the new duration |
| applying a status in a **different** group | coexists |
| duration reaching 0 | the status clears at **round init**, before initiative is rolled |

**Durations are decremented once per round at round init, for every
combatant**, which is one pass over 8 slots and is cheap. **Not** per turn:
per-turn ticking makes a status's real length depend on turn order, which is
invisible to the player.

| status | provisional duration |
|---|--:|
| Poison | **6** rounds (or persistent outside battle) |
| Sleep | **3** |
| Silence | **4** |
| Blind | **5** |
| Paralysis | **2** |
| Confusion | **3** |
| Haste / Slow | **5** |

Durations are **4-bit**, so 15 is the hard maximum and the asset compiler must
refuse a larger authored value.

### 8.5 KO, revival and cleansing

| event | statuses |
|---|---|
| **KO** | **all battle-only statuses clear**; Poison and Blind are retained on the record so revival does not launder them |
| **revival** | the combatant becomes alive with the HP the reviving ability grants, and is **eligible only in the FOLLOWING round** — carried forward from the approved design. Implemented by **not** inserting the revived index into the current `cb_order` |
| **cleansing** | an ability clears a named status, or a group mask. Clearing an incapacitation writes kind 0; clearing Poison/Blind writes duration 0 **and** must clear the corresponding `pty_status` bit at export |

**An incapacitated actor interacts with the machine as follows** — the
assignment asks explicitly:

| | Sleep / Paralysis | Confusion |
|---|---|---|
| initiative | **rolled normally** and the actor occupies its place in `cb_order` | rolled normally |
| turn | **skipped** at TURN SELECT | **taken**, with targeting overridden |
| defending | a skipped turn **does not** clear a previously set DEFEND — it expires at the actor's next *taken* turn | cleared normally |
| status expiration | **ticks at round init regardless** — a skipped turn is not a free turn | ticks |
| pending action | none can exist: commitment happens after TURN SELECT | the action commits with an overridden target |

### 8.6 Battle exit

| status | at battle exit |
|---|---|
| Poison | **exported** to `pty_status` bit 0 |
| Blind | **exported** to bit 1 |
| Sleep, Silence, Paralysis, Confusion, Haste, Slow | **cleared** |

Exported on **victory, escape and abort**. On **defeat**, M3 owns the
consequence and M2-F writes nothing beyond `cb_outcome`.

**No general-purpose event or modifier system is proposed**, per §9 of the
assignment. The eight statuses are a closed set with hand-written handlers.

---

## 9. The complete Resonance contract [PROPOSED]

### 9.1 Reconciling the original twelve rules with Headquarters direction

| # | original rule (`BATTLE_SYSTEM_DESIGN.md` §3) | status under the new direction |
|--:|---|---|
| 1 | one active mark per combatant | **unchanged** |
| 2 | a mark remains active through the end of the following round | **unchanged**, and §9.6 makes it exact |
| 3 | an identical mark refreshes duration | **unchanged**, plus a new question: does it reassign the creator? (§9.5) |
| 4 | a different mark replaces | **unchanged** |
| 5 | a compatible follow-up consumes the mark and triggers a reaction | **NARROWED**: the follow-up must be **by a different combatant** |
| 6 | a missed attack cannot trigger a reaction | **BROADENED**: missed **or completely negated** |
| 7 | a reaction takes no additional accuracy roll | **retained, and distinct from** the new rule that a reaction takes no additional **Resonance probability** roll. Both hold |
| 8 | a group ability evaluates each target independently | **unchanged** |
| 9 | no recursive reaction chains | **unchanged**, and §9.11 proves it |
| 10 | enemies can use Resonance | **unchanged** — both sides create and trigger |
| 11 | active marks are visible | **unchanged as a requirement**; the inherited indicator is **rejected** and §11.4 proposes a replacement |
| 12 | combinations are defined through resources | **unchanged** |

**New requirements with no original counterpart:** resource-defined base
application probability influenced by the **acting** combatant's LCK; ordinary
abilities **cannot** reach guaranteed application through Luck; application
requires a **successful qualifying action**; a failed application **preserves
the original action and any existing mark**; **at most one application roll and
one reaction per target per action**; toggled group casting **reduces**
application probability.

### 9.2 Storage

Two bytes per combatant, already budgeted in §4.2:

| byte | field | bits |
|---|---|---|
| `cb_mark` | mark id, or `BT_NO_MARK` = `$FF` | 8 |
| `cb_mark_meta` | **creator** combatant index | 0–2 |
| | **creator valid** | 3 |
| | **expiry round parity** | 4–5 |
| | spare | 6–7 |

**Invariant:** `cb_mark == BT_NO_MARK` ⟺ `cb_mark_meta` bit 3 is clear. A
negative control breaks exactly this (§14).

### 9.3 The complete ordered action-resolution algorithm

This is §6.4's stages 4–9 written out, and **the order is the contract**.

```
for each target bit T set in act_tmask:            ; group: independent
  for each hit H in 1..act_hits:                   ; multi-hit

    ; ---- stage 4: HIT ----------------------------------------------
    if not accuracy_roll(actor, T):
        act_flags.missed = 1
        goto next_hit                              ; rule 6: no reaction, no application

    ; ---- stage 5: REACTION, BEFORE APPLICATION ---------------------
    ; "at most ONE reaction per target per action" -> only on H == 1
    if H == 1
       and cb_mark[T] != BT_NO_MARK
       and cb_mark_meta[T].valid
       and cb_mark_meta[T].creator != actor         ; rule 5 (narrowed)
       and compatible(cb_mark[T], ability_mark_of(act_ability))
       and not act_flags.fully_negated:
            reaction = lookup_reaction(cb_mark[T], ability_mark_of(act_ability))
            act_react_src = T
            act_flags.reaction = 1
            CONSUME: cb_mark[T] = BT_NO_MARK ; meta.valid = 0
            ; NO Resonance probability roll, NO accuracy roll (rule 7)

    ; ---- stage 6: RESOLVE ------------------------------------------
    magnitude = damage_or_heal(actor, T, act_ability)
    if act_flags.reaction:
        magnitude = magnitude * react_num / react_den   ; §9.9
        apply any non-damage reaction effect
    if element_affinity(T, element) == IMMUNE:
        magnitude = 0 ; act_flags.fully_negated = 1
    apply magnitude to T's HP (saturating)

    ; ---- stage 7: APPLICATION --------------------------------------
    ; "one application roll per target per action" -> only on H == 1
    ; "requires a SUCCESSFUL qualifying action"
    if H == 1
       and ability_mark_of(act_ability) != NONE
       and not act_flags.missed
       and not act_flags.fully_negated:
            p = base_probability(act_ability)
                + cb_elck[actor] / 2
                - (GROUP_MARK_MALUS if act_flags.all_target else 0)
            p = clamp(0, MARK_CAP, p)
            if rng_range(100) < p:
                 ; rule 3 / rule 4
                 if cb_mark[T] == ability_mark_of(act_ability):
                     refresh duration                  ; §9.5 decides creator
                 else:
                     cb_mark[T] = ability_mark_of(act_ability)
                 cb_mark_meta[T].creator = actor
                 cb_mark_meta[T].valid   = 1
                 cb_mark_meta[T].parity  = (cb_round + 1) & 3
                 act_flags.applied = 1
                 mark_draw |= bit(T)
            ; else: FAILED -- the original action already resolved at stage 6
            ;       and any existing mark was NOT touched

    ; ---- stage 8: STATUS -------------------------------------------
    status_application(actor, T, act_ability)

    ; ---- stage 9: SHOW ---------------------------------------------
    damage reaction, number, KO check, defeat-then-victory check
```

**Why REACTION precedes APPLICATION.** It is the only order in which an action
that both triggers and applies is well defined, and it is what makes
same-action self-reaction impossible: the mark an action creates at stage 7
cannot be consumed by stage 5 of the same (target, hit), because stage 5
already ran. The opposite order would let one action apply a mark and
immediately consume it. **§9.11 proves both properties.**

### 9.4 Provisional constants

| constant | provisional | justification |
|---|--:|---|
| base application probability | **resource-defined, 20–50** | per ability, in its ROM record. A cheap attack sits at 20, a dedicated Resonance ability at 50 |
| LCK term | **`+ floor(LCK / 2)`** | as the assignment's provisional formula |
| **`MARK_CAP`** | **85** | the assignment's provisional cap, **and it is the rule that "ordinary abilities cannot reach guaranteed application through Luck"** |
| `GROUP_MARK_MALUS` | **20** | a toggled group cast trades mark reliability for breadth, as it already trades potency |
| **ordinary offensive reaction bonus** | **× 5/4 to × 3/2** (+25% to +50%) | the assignment's range. **Not a doubling** |
| mark lifetime | **through the end of the following round** | rule 2 |

**The evaluation of `min(85, base + floor(LCK/2))`:** with base 20–50 and demo
LCK 1–99, the term contributes 0–49, so the cap binds only for `base + LCK/2 >
85` — i.e. a 50-base ability at LCK ≥ 70. **The cap is doing real work exactly
where it should**: a maximum-LCK character with a dedicated Resonance ability
is reliable at 85% and **never certain**. For an ordinary 20-base attack, even
LCK 99 gives 69%. **Recommended as-is**, with `GROUP_MARK_MALUS` added.

### 9.5 Creator identity and replacement semantics

> **DECISION REQUIRED: does refreshing an identical mark reassign creator
> identity? RECOMMENDED: YES.**

| | refresh **reassigns** creator (**recommended**) | refresh **preserves** the original creator |
|---|---|---|
| rule | creator is always "the combatant who most recently applied this mark" — **one** rule | creator is "whoever first applied the current unbroken run of this mark" — **two** rules, and the run's start is invisible |
| consequence | the refresher can never trigger what it just refreshed; everyone else can | a combatant who refreshed a mark *can* trigger it, because it is not the creator — **a player cannot see why** |
| state | `cb_mark_meta.creator` is written on every successful application, refresh or replace. **One write site** | needs a "was this a refresh" branch that skips the creator write |
| exploit surface | §9.10 analyses the two-actor alternation it permits | permits a *self*-combo through refresh, which is worse |

**Replacement** always reassigns the creator — a different mark is a new mark.

**A KO'd combatant's mark is cleared** along with its battle-only statuses, and
`cb_mark_meta.valid` clears with it, so a revived combatant cannot carry a
stale creator reference. **If the creator is KO'd, the mark survives** — its
creator index still names a slot, and the rule is about *who may not trigger*,
which is answered by the index whether or not that combatant is alive. A
negative control checks precisely this (§14).

### 9.6 Exact expiration semantics, and the wraparound

A mark applied during round *r* **expires at the end of round *r+1***, i.e. it
is cleared at **round *r+2*'s initialization**, before initiative is rolled.

**The counter is 2 bits and that is deliberate.** `cb_mark_meta.parity` stores
`(cb_round + 1) & 3` — the round in which the mark is still live, modulo 4.
Round initialization clears a mark when:

```
((cb_round - parity) & 3) >= 1   and   the mark is valid
```

Because a mark's maximum lifetime is **two round boundaries** and the modulus
is **4**, the comparison is unambiguous: a live mark's parity is always either
`cb_round` or `cb_round - 1` (mod 4), and anything else is expired. **A
2-bit counter with a maximum age of 2 cannot alias**, which is why 2 bits is
enough and why `cb_round` itself may wrap freely in 8 bits.

**`cb_round` wraparound is harmless** for the same reason: only `cb_round & 3`
is ever compared.

### 9.7 Multi-hit and group behaviour

| situation | behaviour |
|---|---|
| **group action** | each target evaluated **independently** (rule 8): its own accuracy roll, its own reaction check, its own application roll |
| **multi-hit, same target** | **reaction on hit 1 only; application on hit 1 only.** Later hits deal damage and do nothing to marks. This is the assignment's "no more than one application roll and one reaction per target per action" |
| **multi-hit where hit 1 misses** | no reaction and no application for that target, even if hits 2+ connect. Rule 6 applies to **the qualifying hit**, and hit 1 is the qualifying hit |
| **random-target action** | each selected target is a separate bit in `act_tmask` and follows the group rule. A target selected twice gets **one** bit, so it cannot be double-marked |
| **group action where one target is immune** | that target is `fully_negated`: no reaction, no application. The others are unaffected |

### 9.8 Healing, immunity, resistance, KO and revival

| interaction | rule |
|---|---|
| **healing can apply a mark** | yes — a supportive mark is how protective combinations exist (§9.9) |
| **healing can trigger a reaction** | yes, if compatible. Healing never misses, so rule 6 does not block it |
| **element immunity** | `fully_negated` → no reaction, no application |
| **element resistance** | halves damage; **does not** affect marks |
| **status immunity** | independent of Resonance — a status-immune target can still be marked |
| **KO'd target** | cannot be marked and cannot be the subject of a reaction. Its mark is cleared |
| **revived combatant** | starts with **no mark**, and is ineligible until the following round |
| **the creator is KO'd** | the mark **survives**; the creator index still blocks that slot from triggering (§9.5) |

### 9.9 Reaction compatibility and the resource format

**Combinations are resource-defined** (rule 12). A combination record:

| field | width | meaning |
|---|--:|---|
| `mark_id` | 1 | the mark present on the target |
| `follow_mark` | 1 | the mark the incoming action carries |
| `effect` | 1 | reaction effect id |
| `num`, `den` | 1 | magnitude multiplier, e.g. 5/4, 3/2 |
| `extra` | 1 | effect parameter — a status to inflict, an amount to shield |
| | **6 bytes** | |

Lookup is a linear scan of a table sorted by `mark_id`; with a demo set of
12–20 combinations that is **72–120 bytes** and a scan of at most 20 records,
well inside the budget.

**Representative combinations** [PROPOSED]:

| mark | follow-up | reaction | effect |
|---|---|---|---|
| **EMBER** | wind ability | **IGNITE** | damage × 3/2 |
| **FROST** | physical attack | **SHATTER** | damage × 5/4, and Paralysis at +20 application |
| **STATIC** | water ability | **CONDUCT** | damage × 3/2, hits **all** enemies at half |
| **WARD** (supportive) | any heal | **MENDING** | healing × 3/2 |
| **WARD** | any incoming attack | **ABSORB** | damage × 3/4 against the warded ally, mark consumed |
| **VIGOR** (supportive) | buff ability | **SURGE** | grants Haste 5 |

**Both sides can create and trigger**, so an enemy pair can combine on a party
member and a party pair on an enemy. The table does not know which side a
combatant is on.

### 9.10 Analysis of repetitive low-cost combination exploitation

**The exploit to look for**: two actors alternating a cheap ability to get a
reaction on every action after the first.

With creator reassignment on refresh (§9.5), the loop is:

```
round r: A attacks T with EMBER-bearing ability -> applies EMBER (creator A)
round r: B attacks T with a wind ability        -> B != A, compatible
                                                  -> REACTION (x3/2)
                                                  -> mark CONSUMED
                                                  -> B's own application rolls,
                                                     may create a new mark (creator B)
round r+1: A triggers B's mark ... and so on
```

**Four things bound it, and none of them is a special case:**

1. **The application roll.** At base 20 + LCK/2, an ordinary attack applies a
   mark **20–69%** of the time. The loop breaks whenever a roll fails, which
   for ordinary abilities is most of the time.
2. **Consumption without replacement.** A reaction consumes the mark; the
   reacting action's *own* application must then succeed to continue the chain.
   **Two consecutive successes are needed per cycle**, so an ordinary pair
   sustains the loop at roughly `p²` ≈ 4–48%.
3. **The reaction bonus is +25% to +50%, not ×2.** The assignment's choice is
   exactly what makes a sustained combo worth having and not worth building a
   whole strategy around. At ×3/2 the loop's expected value over two turns is
   roughly `1 + p²/2` times plain attacking — **a modest bonus**.
4. **Cost.** A dedicated 50-base Resonance ability is MP-costed, so the
   reliable version of the loop is MP-limited. `cb_limit` exists for abilities
   that must be rarer still.

**The residual risk** is a free, 50-base, mutually-compatible pair of
abilities, which would sustain at ~72% and should simply not be authored.
**The mitigation is a validation rule, not a runtime rule**: the asset compiler
should refuse a **free** ability whose base application probability exceeds a
threshold (provisionally 25). That is a §10 validation rule and it is in the
proposed format.

### 9.11 Proofs by worked example

**Claim 1 — a same-actor reaction cannot occur.**

```
Round 1. A attacks T, applies EMBER.
         cb_mark[T] = EMBER, creator = A, valid = 1
Round 1. A attacks T again with a wind ability.
         stage 5: cb_mark_meta[T].creator (= A) != actor (= A)?  FALSE
         -> no reaction.
         stage 7: wind ability's mark is, say, GALE != EMBER
         -> REPLACES: cb_mark[T] = GALE, creator = A
Round 2. A attacks T with a fire ability compatible with GALE.
         stage 5: creator (= A) != actor (= A)?  FALSE  -> no reaction.
```
**A can never consume its own mark, at any distance in time**, because the
creator test is on identity and not on recency. ∎

**Claim 2 — one action cannot apply a mark and then consume it.**

```
B attacks T with an EMBER ability, T currently unmarked.
  stage 5: cb_mark[T] == BT_NO_MARK -> no reaction. (Nothing to consume.)
  stage 6: damage applied.
  stage 7: application succeeds -> cb_mark[T] = EMBER, creator = B.
  stage 8, 9: no mark logic.
  stage 10: next target -- a DIFFERENT target bit. T's bit is cleared.
```
Stage 5 for this (target, hit) has already executed and **cannot run again for
the same target**, because `act_tmask`'s bit for T is cleared at stage 10 and
hit 1 is the only hit permitted a reaction. ∎

**Claim 3 — repeated multi-hit application cannot occur.**

```
C uses a 3-hit FROST skill on T.
  H = 1: stage 5 reaction check (allowed), stage 7 application roll (allowed).
         Suppose the application succeeds: cb_mark[T] = FROST, creator = C.
  H = 2: stage 5 guarded by `H == 1` -> SKIPPED.
         stage 7 guarded by `H == 1` -> SKIPPED. Damage only.
  H = 3: same.
```
**One application roll and one reaction per target per action**, by
construction rather than by a counter that could be miscleared. ∎

**Claim 4 — recursive reaction chains cannot occur.**

```
B triggers A's EMBER on T -> IGNITE, damage x3/2.
  The reaction's effect is applied INSIDE stage 6 of B's action.
  A reaction is NOT an action: it has no act_* record of its own, it never
  enters COMMIT, and stage 5 is reached only from the per-target loop of a
  committed action.
  So IGNITE's damage cannot itself pass through stage 5.
Even where a reaction's `effect` inflicts a status or hits other targets
(CONDUCT), those are applied as effects at stage 6 and 8 -- they do not
re-enter the stage loop.
```
**Rule 9 holds structurally**: recursion is impossible because a reaction is
not representable as an action. ∎

**Claim 5 — a failed application preserves the original action and the
existing mark.**

```
D attacks T (marked FROST, creator E) with an EMBER ability.
  stage 5: creator E != D, but compatible(FROST, EMBER) is FALSE
           -> no reaction, mark NOT consumed.
  stage 6: damage resolves normally -- the original action is unaffected.
  stage 7: application roll FAILS.
           The else branch does nothing: cb_mark[T] is still FROST,
           creator still E, parity unchanged.
```
∎

### 9.12 Mark-state transition table

States: **NONE**, **MARKED(m, creator c, parity p)**.

| from | event | to |
|---|---|---|
| NONE | application succeeds, mark m, actor a, round r | MARKED(m, a, (r+1)&3) |
| NONE | application fails | NONE |
| NONE | compatible follow-up | — (no mark; no reaction) |
| MARKED(m,c,p) | application of **m** succeeds by actor a | MARKED(m, **a**, (r+1)&3) — **refresh, creator reassigned** (§9.5) |
| MARKED(m,c,p) | application of **m′ ≠ m** succeeds by a | MARKED(m′, a, (r+1)&3) — replace |
| MARKED(m,c,p) | application fails | MARKED(m,c,p) — unchanged |
| MARKED(m,c,p) | compatible follow-up by **a ≠ c**, action hit and not negated | **NONE** + reaction |
| MARKED(m,c,p) | compatible follow-up by **a = c** | MARKED(m,c,p) — no reaction |
| MARKED(m,c,p) | follow-up missed or fully negated | MARKED(m,c,p) — rule 6 |
| MARKED(m,c,p) | round init with `((cb_round - p) & 3) >= 1` | **NONE** — expired |
| MARKED(m,c,p) | bearer KO'd | **NONE** |
| MARKED(m,c,p) | battle ends | **NONE** — marks never persist |

**No unresolved precedence decision is treated as approved.** §9.5 (creator on
refresh) and §9.3 (reaction before application) are the two that need
Headquarters' word, and D6 requests both.

---

## 10. Combat resource formats and enemy intelligence [PROPOSED]

All records are fixed-width, compiled by the existing asset pipeline into a
**window-B resource bank** (§5.3), validated at build time, and **referenced by
index with a declared limit**.

### 10.1 Enemy definition — 24 bytes

| off | field | width | notes |
|--:|---|--:|---|
| 0 | `name` index | 1 | into a string table; ≤ 8 characters for the panel |
| 1 | `hp_lo`, `hp_hi` | 2 | max HP, ≤ 9,999 |
| 3 | `atk`, `def`, `agi`, `mag`, `res`, `lck` | 6 | 1–255 |
| 9 | `level` | 1 | **hidden from the player** |
| 10 | `elem_affinity` | 4 | 8 elements × 2 bits |
| 14 | `status_immune` | 1 | one bit per status |
| 15 | `behaviour` index | 1 | into the behaviour table |
| 16 | `size_class` | 1 | 32 / 48 / 64 / 80 px, matching M2-D |
| 17 | `chr_tile_base` | 1 | existing compositing data |
| 18 | `xp_reward_lo/hi` | 2 | M3 consumes it; M2-F only carries it |
| 20 | `mark_anchor_x/y` | 2 | **where this enemy's Resonance sigil sits** (§11.4) |
| 22 | `flags` | 1 | boss, flee-forbidden, no-reward |
| 23 | reserved | 1 | |

**Limits:** 64 enemy definitions (6-bit index), **1,536 bytes**.

### 10.2 Ability — 16 bytes

| off | field | width | notes |
|--:|---|--:|---|
| 0 | `name` index | 1 | ≤ 6 characters — the menu column's label width |
| 1 | `kind` | 1 | physical / magical / heal / buff / cleanse |
| 2 | `power` | 1 | sixteenths (§7.4) |
| 3 | `flat` | 1 | healing's flat term |
| 4 | `accuracy` | 1 | 5–99 |
| 5 | `element` | 1 | 4-bit element, 4-bit spare |
| 6 | `cost_kind` | 1 | free / MP / HP / limited |
| 7 | `cost_amount` | 1 | |
| 8 | `cost_slot` | 1 | which `cb_limit` nibble |
| 9 | `target_mode` | 1 | single / all / random-n / self / ally / **toggleable** |
| 10 | `hits` | 1 | 1–8 |
| 11 | `status_id`, `status_chance`, `status_dur` | 3 | duration ≤ 15 |
| 14 | `mark_id` | 1 | the mark this ability carries, or NONE |
| 15 | `mark_base` | 1 | base application probability |
| | | **16** | |

**Limits:** 128 abilities (7-bit index), **2,048 bytes**.

### 10.3 Character ability availability — 8 bytes per character

A fixed list of up to 8 ability indices per character, with the **level** at
which each unlocks packed alongside. For `PTY_CHAR_COUNT` characters this is
**8 × count** bytes; the demo's roster makes it well under 100.

**Not hard-coded around the demonstration's identities**: the table is
generated from `characters/`, indexed by `pty_id`, exactly as `chardef_name`
and `chardef_sprite` already are.

### 10.4 Element and status property tables

| table | size |
|---|--:|
| element properties: name index, sigil tile, 1 byte of flags | 8 × 3 = **24** |
| status properties: name index, icon tile, default duration, flags | 8 × 4 = **32** |

### 10.5 Resonance combinations — 6 bytes each

§9.9. **12–20 combinations = 72–120 bytes.** Sorted by `mark_id`; the
validator refuses a duplicate `(mark_id, follow_mark)` pair, and refuses a
**free** ability with `mark_base > 25` (§9.10).

### 10.6 Enemy behaviour — a weighted, conditional rule list

A behaviour is a list of up to 8 rules, each **6 bytes**:

| off | field | width | meaning |
|--:|---|--:|---|
| 0 | `condition` | 1 | always / HP below threshold / self-status / ally-count / round parity / phase |
| 1 | `cond_param` | 1 | threshold in sixteenths of max HP, a status id, a count |
| 2 | `ability` | 1 | index |
| 3 | `target_pref` | 1 | random / lowest HP / highest ATK / lowest DEF / the marked / self / an ally |
| 4 | `weight` | 1 | 1–255 |
| 5 | `phase_mask` | 1 | which boss phases the rule is active in |

**Selection**: evaluate each rule's condition against permitted state, sum the
weights of the eligible rules, draw `rng_range(total)` and pick. **One RNG draw
per enemy turn**, at a fixed point in the consumption order.

**Limits:** 32 behaviours × 8 rules × 6 bytes = **1,536 bytes**.

### 10.7 Boss phases

A boss's `behaviour` carries a **phase** field in `cb_ai`'s high bits:
`cb_ai` = phase in bits 5–7, rule cursor in bits 0–4. A phase table entry is
**4 bytes**: HP threshold in sixteenths, the phase to enter, a palette or pose
change id, and a message index. Up to 4 phases per boss, **16 bytes**.

**Phase transitions are checked at the boss's turn start**, not mid-action, so
a phase change cannot alter an action already committed.

### 10.8 What enemies may and may not know

> **Enemies may inspect permitted current combat state and must not possess
> knowledge of future player decisions.**

| permitted | forbidden |
|---|---|
| any combatant's current HP and HP max | any `act_*` field of an action not yet committed |
| `cb_flags`, `cb_st_*`, `cb_mark` | the player's menu cursor position (`bt_cmd`, `bt_sub`) |
| `cb_order`, `cb_turn`, `cb_round` | `rng_state` — AI must consume the RNG, never peek |
| its own `cb_ai`, `cb_limit` | anything in `pty_*` other than what combat exposes |

The enforcement is structural: **AI selection runs at TURN SELECT, before the
player's next MENU exists**, so there is nothing to peek at. A negative control
makes AI read `bt_cmd` and a test must fail (§14).

### 10.9 Evaluation against representative encounters [PROPOSED]

**Four GRUBs** (ordinary): one behaviour, three rules — "always → attack,
lowest-HP target, weight 70", "self HP < 4/16 → defensive skill, weight 20",
"round parity 0 → EMBER-bearing bite, weight 10". **18 bytes.** Produces
varied-but-readable behaviour and can create Resonance.

**The phased boss**: three phases. Phase 0 (HP > 10/16) — physical attacks and
a FROST ability. Phase 1 (HP ≤ 10/16) — adds an all-target magical attack at
weight 30 and prefers the lowest-DEF target. Phase 2 (HP ≤ 4/16) — a
limited-use heavy skill at weight 50, plus a cleanse of its own statuses.
**8 rules = 48 bytes + 12 bytes of phase table.**

This exercises every condition kind, the phase mask, targeting preferences, a
limited-use cost and Resonance creation — **with no code specific to this
boss**.

### 10.10 Total estimated PRG consumption [CALCULATED]

| table | bytes |
|---|--:|
| enemy definitions, 64 | 1,536 |
| abilities, 128 | 2,048 |
| behaviours, 32 × 8 rules | 1,536 |
| character availability | ~100 |
| combinations, 20 | 120 |
| element + status properties | 56 |
| boss phases, 4 bosses | 64 |
| strings (names, messages) | ~600 |
| **total** | **~6,060** |

**Against the window-B resource bank's 8,192 bytes, alongside the 3,102 bytes
of relocated battlefield data, this does NOT fit: 6,060 + 3,102 = 9,162.**
[CALCULATED]

**Resolution**: the demo needs nothing like 64 enemies or 128 abilities.
Sizing the tables to the demonstration — **16 enemies, 48 abilities, 12
behaviours** — gives `384 + 768 + 576 + 100 + 120 + 56 + 64 + 600 = 2,668`,
and `2,668 + 3,102 = 5,770` of 8,192, leaving **2,422**. The **index widths
stay wide** (so the engine is not re-architected to grow content) while the
**tables are sized by the resource compiler** from what is actually authored —
which is how `RESMAP` already works. Risk R2, §16.

---

## 11. Rendering feasibility [PROPOSED]

**The Executive-approved M2-D interface is preserved**: traditional side-view
composition, one context-sensitive selection cursor, multiple pointers only
during all-target selection, **no selection cursor during action playback**,
existing HP/MP field widths, the yellow name highlight and the eight-pixel
ready displacement.

**The highlight and the displacement must follow actual initiative.** Today
they follow `bt_actor`, which the demonstration advances on A. M2-F sets
`bt_actor` from `cb_order[cb_turn]` at TURN SELECT — **the same byte, a
different writer**, so the approved presentation is unchanged. An actor change
must redraw **only the names** (48 queue bytes), not the menu column.

### 11.1 Damage reaction — `bt_ehit` made implementable

`bt_ehit` is allocated, written in three places and **read nowhere**. It names
an enemy; M2-F's reaction must work for a **background-composited** enemy,
which cannot move.

| option | assessment |
|---|---|
| **A. Palette flash** — swap the enemy's background palette entry for 2–4 frames | **RECOMMENDED.** 4 queued bytes for a 4-entry palette write, no CHR, no OAM, no tile rewrite. **An attribute quadrant covers 32×32 pixels and selects a palette per 16×16 quadrant**, and `validate_battle` already refuses an enemy whose palette disagrees with any quadrant it covers — so **an enemy occupies whole quadrants of a single palette, and flashing that palette cannot touch its neighbours.** This is only true because of that existing validation rule |
| B. Horizontal tile shift | rejected: rewriting an enemy's tiles costs its whole cell list in queue bytes, far over 84 |
| C. A sprite overlay flashed on top | rejected: a 64×64 enemy needs 32 sprites |
| D. CHR bank swap to a "hit" variant | rejected: a second 2 KiB background bank per environment, and R0 is already the water/battle bank |

**Recommended mechanism**: `bt_ehit` holds the enemy index, `anm_shake` the
remaining frames. At stage 9 the resolution sets both; the presentation writes
the flash palette on the frame it starts and the normal palette when
`anm_shake` reaches 0. **8 queue bytes total across the effect** — two 4-byte
palette writes — against a budget of 84 with at most one text write (20) in the
same frame. `bt_ehit` is cleared when the animation ends, **which is the
lifecycle it already has**.

**A party member's damage reaction is different and cheaper**: party members
are **sprites**, so a 2-pixel horizontal jitter via OAM costs **zero queue
bytes**.

### 11.2 Defeated enemies

| option | assessment |
|---|---|
| **A. Restore the underlying battlefield tiles** | **RECOMMENDED**, and the data already exists: `bt_env_tiles_<env>` holds the **un-composited** battlefield (576 tiles), which is exactly what is behind a defeated enemy |
| B. A "defeated" composited variant | rejected: doubles the scene tile lists |
| C. Leave the enemy drawn | rejected: unreadable |

**The cost is the problem and partial updates are the answer.** An 80×80
enemy is 10×10 = **100 tiles**. At the 84-byte budget with a 4-byte command
header, a frame can carry **at most 80 payload bytes** and realistically ~60
alongside other writes — so a large enemy's removal **must** span frames.

`q_plan` (4 bytes) and `q_cursor` (1) exist for this: a plan is
`(first_tile_index, count, env, cursor)` and each frame emits the next run of
≤ 48 tiles as **one** byte-run command (52 queue bytes). A 100-tile enemy
clears in **3 frames**; a 4×4 boss cell (16 tiles) in one.

**Visible intermediate frames are a presentation decision, not an accident.**
Two frames of partial clearing read as a dissolve; three do too. The
recommendation is to **clear top-to-bottom** so it reads as the creature
sinking, and to hold the KO animation for at least as many frames as the plan
needs — so the clearing is never the thing the eye is drawn to.

**Background attributes**: because an enemy occupies whole quadrants of its own
palette (§11.1), restoring the battlefield's attribute bytes for those
quadrants is a **separate, small write** — at most 4 attribute bytes for an
80×80 enemy's quadrants, 8 queue bytes as a byte run. It must be the **last**
part of the plan, so an intermediate frame never shows restored tiles under the
enemy's palette.

**Large formations**: the 80×80 boss is one enemy, so only one plan is ever in
flight. Four small enemies dying to one group spell is the hard case — **the
plans queue, one enemy at a time**, which costs up to 12 frames and is
acceptable because the victory sequence is not interactive.

### 11.3 Party KO presentation

Party members are sprites from four 16×24 designs with ten poses each
[MEASURED: units 16–19, 234 of 256 tiles occupied].

**Recommended** [PROPOSED]: a **KO pose** per character design, reusing one of
the existing ten pose slots if one is unused by combat, or **one of the four
2-tile blank gaps at sprite indices 48–49, 108–109, 168–169, 228–229**
[MEASURED] — which are exactly one per character design, 64 tiles apart,
strongly suggesting a spare pose slot per design already exists. A KO pose is 6
tiles (16×24), so a 2-tile gap is **not** enough; the 14-tile run at 242–255
can hold **two** 6-tile poses but not four.

> **This is a real constraint and the honest answer is that four KO poses do
> not fit in the current sprite table.** Three options, for D8: (a) one
> **shared** KO pose, 6 tiles at 242–247, used by all four designs with each
> member's own palette — cheapest, and distinguishes slot from identity poorly;
> (b) **reuse** an existing pose (a "hurt" frame) tinted by palette — zero new
> tiles; (c) **no KO sprite**: park the member's sprite entirely and show the
> KO in the status panel, which is where a player looks for HP anyway — **zero
> tiles, zero OAM, and it also frees sprites in exactly the frames where the
> party is losing**.

**Recommendation: (c) plus (a)** — park the sprite and draw a single shared
6-tile "fallen" pose at 242–247, in the member's own palette. **Character
identity comes from the palette and the panel name, not from slot-based
artwork**, which is the distinction the assignment asks for: the artwork is
shared, the identity is not.

**Revival** restores the normal pose and the panel figure. Final artwork is
M5's.

### 11.4 Resonance indicators

> **The inherited orange dot/diamond is rejected.** It was a dark-olive icon
> (sprite palette 3's `$18`) that appeared on every ordinary confirmation and
> that the Executive rejected on sight.

**Proposed: persistent 8×8 sprite sigils, one per mark type, above the marked
combatant.**

| requirement | mechanism |
|---|---|
| **distinguishable mark types** | one **distinct 8×8 tile per mark**, from the 14-tile free run at **242–255** [MEASURED]. Six mark types = 6 tiles, leaving 8 |
| **persistent visibility** | drawn every frame a mark is live, from `cb_mark` — **a stale sigil is unrepresentable**, the `bt_cursor_draw` pattern |
| **brief application feedback** | the sigil **blinks for 8 frames** on the frame it is applied, driven by `mark_draw`. Zero extra tiles |
| **reaction feedback** | on consumption the sigil is **replaced for 8 frames by a single shared "burst" tile**, then removed. One more tile |
| **immediate removal** | `cb_mark = BT_NO_MARK` removes it on the next frame, because the draw is derived |

**CHR cost: 7 tiles of the 14 free** (6 sigils + 1 burst). **Zero queue
bytes** — sigils are sprites.

**The eight-simultaneous-marks worst case** [CALCULATED]:

| | sprites |
|---|--:|
| party members, 4 × 16×24 | **24** |
| current measured OAM occupancy | **28** of 64 |
| **8 mark sigils, 8×8** | **+8** |
| all-target selection pointers, up to 4 | **+4** |
| **total** | **40 of 64** |

**OAM is comfortable.** **Per-scanline is not, and this is the one genuine
rendering risk.**

The party's **28-pixel vertical stagger against a 24-pixel sprite** means no
two party members share a scanline, so the party contributes **at most 2
sprites** to any line [existing, compile-time-enforced]. But enemies are
background tiles whose **tops can be at the same height**: a formation of four
same-size enemies in a row has four mark anchors on **the same scanline**.

```
worst case on one scanline:
  4 enemy mark sigils          4
  4 all-target pointers        4
  party sprite on that line    2
                             ---
                               10   -- against the hardware's 8
```

**Two of the four-sprite-per-scanline budget the project already observes
would be exceeded, and the result is dropped sprites, not slowdown.**

**The fix is placement, enforced at build time** [PROPOSED, condition C4]:

1. **`mark_anchor_y` is a per-enemy field** (§10.1), so a formation's four
   anchors can be **staggered vertically by at least 8 pixels**.
2. **The all-target pointer is anchored on the opposite side and offset** — the
   pointer to the enemy's left edge, the sigil above its top-right — so a
   pointer and a sigil never share a line.
3. **`validate_battle` gains a check**: for every formation, in every
   environment, **no two mark anchors may occupy the same 8-pixel scanline
   band, and no anchor may share a band with a pointer position.** This is the
   same kind of rule as the existing party-stagger check, which is the
   precedent for enforcing a scanline property at compile time.

With staggering, the worst line carries **1 sigil + 1 pointer + 2 party
sprites = 4**, which is exactly the budget the project already measures and
accepts.

**Placement sketch** (MEADOW, four small enemies; `·` = 8-pixel band):

```
   band 0   [sigil A]                          <- enemy A anchor y = 24
   band 1              [sigil B]               <- enemy B anchor y = 32
   band 2   [ptr A]                            <- pointer offset below sigil
   band 3                         [sigil C]    <- enemy C anchor y = 40
   ...
```

Final artistic production is deferred to M5; what D8 is asked to approve is the
**mechanism and the compile-time check**.

---

## 12. M3 dependency boundaries [PROPOSED]

**Nothing here claims complete inventory, equipment, progression, event or save
functionality.** Each item defines the **minimal combat-facing interface** and
says explicitly what is and is not provided.

### 12.1 Inventory and consumable items — and how ITEM is qualified

**The problem**: ITEM is one of six approved commands and must be navigable and
meaningful, but the inventory system is M3's.

**Proposed boundary** — a **three-function interface** M2-F calls and M3
implements:

```
item_count()                -> how many distinct item kinds are usable in battle
item_at(slot)               -> an item id and a count
item_consume(id)            -> C clear if a unit was consumed
```

**M2-F ships an explicitly temporary adapter** backed by a **fixture-only**
table of three healing items with fixed counts, held in **`cb_limit`-style
nibbles inside the overlay's spare bytes** — **not** in persistent RAM, so
nothing about it survives a battle and nothing about it is mistaken for
inventory.

> **WHAT MAY BE CLAIMED: "the ITEM command selects a battle item, consumes a
> charge and applies its effect through the same resolution pipeline as an
> ability." WHAT MAY NOT: that an inventory exists.** Items do not persist,
> cannot be acquired, and are not shown outside battle. A host test must assert
> the adapter is **absent from the production build**, the way
> `overlay_probe.s` already is.

This satisfies "define how ITEM can be meaningfully qualified without
prematurely implementing the M3 inventory system": the **resolution path** is
qualified with real coverage, and the **storage** is explicitly a fixture.

### 12.2 Equipment-derived statistics

`eff(stat) = base + equipment_delta(stat)` with **`equipment_delta` returning 0
in M2-F** (§7.2). The term exists, is called, and is tested to return 0 —
so M3 fills in one function and no formula changes. **`pty_eq_*` already
holds equipment identifiers with no effects**, which is exactly this boundary.

### 12.3 Progression and rewards

M2-F **carries** `xp_reward` in the enemy record and **computes a battle
total** into the overlay's spare bytes at victory. It **does not** write
`pty_xp`, apply levels or change statistics. M3 consumes the total through:

```
battle_reward_xp()    -> the 16-bit total for the concluded battle
battle_reward_clear()
```

### 12.4 Defeat handling

M2-F sets `cb_outcome = DEFEAT` and returns. **It does not implement a game
over, a reload or a penalty** — M3's. The party's HP is as fought (all zero),
which is the state a defeat handler needs.

### 12.5 Persistent party updates

M2-F writes **only**: `pty_hp_*`, `pty_mp_*` (direct update, Decision A) and
`pty_status` bits 0–1 (Poison, Blind). **It writes nothing else** — not XP, not
level, not equipment, not base statistics. A host test asserts the set of
`party_put` field ids combat may use, extending the existing test that forbids
the demonstration interface from calling `party_put` at all.

### 12.6 Event and save integration

**Neither is touched.** Combat has no event hooks and performs no NVRAM access.
`save.s` remains unlinked from the production target. **Encounter integration
is M2-G's authority** and M2-F's battle entry stays the existing SELECT + A
gesture.

---

## 13. Staged implementation plan [PROPOSED]

The assignment's sequence is sound. Two refinements: **M2-F.1 must carry the
banking relocation**, because every later stage needs the space; and **a new
M2-F.2a** separates initiative from the turn lifecycle, because initiative is
where the RNG contract is established and it is independently testable.

| stage | scope | depends on | key deliverables |
|---|---|---|---|
| **M2-F.0** | this assessment | — | `M2F_ARCHITECTURAL_ASSESSMENT.md`; decisions D1–D10 |
| **M2-F.1** | **banking relocation + combatant initialization and battle state** | D1, D2, D3 | battle data moved to a window-B bank; the overlay aliases and their link-time assertions; `battle_init_state` filling all 8 slots; RES/LCK if approved |
| **M2-F.2** | **initiative and turn lifecycle** | F.1, D4, D5 | the RNG with its consumption contract; `cb_init`/`cb_order`; TURN SELECT, eligibility, round init/expire |
| **M2-F.3** | **core action resolution** | F.2 | `act_stage` stages 0–12; physical damage; accuracy; criticals; the **cost and commitment guards** |
| **M2-F.4** | **magic, skills and targeting** | F.3 | magical damage; healing; the four cost kinds; group/multi-hit/random targeting; the group toggle |
| **M2-F.5** | **status effects and enemy AI** | F.4, D7 | the eight statuses; the behaviour format and weighted selection; boss phases |
| **M2-F.6** | **Resonance mechanics and presentation** | F.5, D6, D8 | marks, creator semantics, the reaction algorithm; sigils and the compile-time stagger check |
| **M2-F.7** | **battle outcomes** | F.6, D9 | victory/defeat/escape; status export; the M3 interfaces; the ITEM adapter |
| **M2-F.8** | **final functional combat qualification** | all | the full formal gate; resource remeasurement; the negative-control sweep |

### 13.1 Per-stage resources, tests, acceptance and escalation

| stage | resource implication | targeted tests | acceptance | escalate if |
|---|---|---|---|---|
| **F.1** | bank 4: −3,102 data, +~300 code; **+8 B RAM if D2 approved**; overlay 0 new bytes | host: the 13 existing overlay assertions **plus** new containment for every combat alias; window-B mapping; `HostBaselineRamAddresses` unchanged | ROM builds; resource verdict **HELD**; window B restored after a battle; **all 1,287 existing tests pass** | bank 4 free after relocation is below 4,000 B; any pre-existing RAM address moves |
| **F.2** | ~900 B bank 4 | deterministic RNG from a fixed seed; `rng_calls` pinned; rejection-sampling distribution over 10⁶ draws; eligibility with empty/KO slots; round transitions | initiative is reproducible from a seed; **no eligible actor** terminates | the RNG costs more than 100 cycles per draw; a distribution test shows > 0.5% bias |
| **F.3** | ~1,400 B | damage arithmetic boundaries (0, 1, 9,999, saturation); **cost deducted exactly once**; **action not executed twice**; minimum-damage clamp | worst battle frame idle **> 10,000 cycles**; queue high-water ≤ 84 | idle falls below 8,000; any arithmetic overflows 16 bits |
| **F.4** | ~1,000 B | group halving and its rounding; cost kinds incl. HP-cost floor of 1; multi-hit; invalidated targets | a group spell pays one cost and halves per target | the four-target group action cannot resolve inside the frame budget |
| **F.5** | ~1,000 B code + ~1,200 B resources | every status's lifecycle; simultaneous and mutually exclusive statuses; duration nibble bounds; weighted AI selection; boss phase thresholds; **AI cannot read `bt_cmd`** | five simultaneous effects behave; the phased boss transitions | a status needs a fifth storage byte; AI needs state the overlay cannot hold |
| **F.6** | ~1,200 B code + 7 CHR tiles | §9.11's five claims as tests; the transition table exhaustively; expiry incl. `cb_round` wraparound; **8 simultaneous marks rendered**; per-scanline occupancy | no same-actor reaction, no recursion, no double application; **≤ 4 sprites per scanline measured** | the stagger check cannot satisfy a formation; sprites per scanline exceeds 4 |
| **F.7** | ~500 B | victory/defeat/escape; status export to `pty_status`; **combat writes only the permitted `party_put` fields**; the ITEM adapter absent from production | repeated entry and exit leaves exploration correct | defeat needs M3 behaviour to be meaningful |
| **F.8** | remeasure everything | the full gate; Mesen; controls; determinism | **zero unexplained skips or inventory changes**; water margin re-measured and reported | the water-vblank margin falls below ~100 cycles |

> **The full formal gate runs at F.8, not after every change.** Iterate with
> `make test-quick`; each stage runs its own targeted tests plus the host
> suite. A 1,287-test gate per stage would cost more than the implementation.

### 13.2 Demonstration-specific tests needing revision

**These tests assert that combat does NOT work, and they were right to.**
Replacing them must **preserve the architectural coverage underneath**.

| test / class | why it changes | what must be preserved |
|---|---|---|
| the host test forbidding the demonstration interface from calling `party_put` | combat **must** write HP/MP | **narrow it, do not delete it**: assert combat writes **only** `PF_HP`, `PF_MP` and `PF_STATUS` |
| `EmulatedBattleResonanceMark.test_the_rendering_capability_is_preserved` | marks become reachable, so an injected mark is no longer the only route | keep a test that the draw path renders a mark; add real application coverage |
| `test_a_steady_battle_frame_queues_nothing` and the queue-peak tests | combat queues more | keep the **arithmetic** assertions (peak pinned to a value, not to `<= 84`) and keep sampling at the NMI vector, not at a frame boundary |
| `bt_ehit`-is-never-read assertions | it becomes read | assert it is **cleared when the animation ends** — the lifecycle, which is the part that was already right |
| `EmulatedBattleCommandCursor` and the menu tests | the menu becomes driven by initiative | keep the **nametable** oracle; a cursor test that reads only the variable is the defect this class exists to catch |
| M2-D's "no mechanic exists" assertions | directly contradicted | replace with assertions about **which** mechanics exist, so the document and the tests cannot drift |

---

## 14. Qualification and negative-control strategy [PROPOSED]

### 14.1 Inherited obligations, all carried forward

Every M2-E obligation applies: the three evidence classes kept apart; the
overlay ownership, lifecycle and reconstruction oracles; read-before-write;
boundary and party-state integrity; NVRAM isolation; displayed-palette
verification through the **one** oracle; the corrected physical-register
visibility oracle and its two black-frame controls; inventory reconciliation as
set algebra; fixture isolation; reproducible builds; and
`HostNegativeControlAnchors`.

**Final qualification requires**: pinned **Mesen 2.1.1**, **zero unexplained
skips or inventory changes**, reproducible builds on all targets, and
**complete resource remeasurement** — RAM, PRG, CHR, stack, frame, vblank,
queue, OAM and per-scanline sprites.

### 14.2 The three claims, three oracles rule — extended to combat

**Direct execution, memory isolation and visual oracles remain separate
claims.** M2-E measured that a corruption oracle **cannot** see a missing
return boundary, and combat adds a third kind of blindness: **a state oracle
cannot see a presentation defect.** `BT_F_CURSOR` was set, correct and drawn by
nothing.

| claim | oracle | may NOT substitute for |
|---|---|---|
| the right code ran | `qualify_scene_lifecycle.py`, extended to combat routines | either other |
| the right memory was touched by the right owner | `qualify_overlay_ownership.py`, with combat as a third owning side | either other |
| the right thing was **drawn** | the nametable, the OAM-difference method and `render_background_colours` | either other |

**The rendered-feedback requirement is explicit in the assignment and it is
where this project has been burned most often.** A damage flash, a defeated
enemy's restored tiles, a KO pose and a mark sigil each need a **rendered**
oracle: palette bytes compared against a reference for the flash; background
colours re-rasterised for the restoration; **OAM-box difference hashing** for
the sprites, because a `$00–$3F` palette index is not an RGB value and
comparing them made a cursor oracle vacuous.

### 14.3 Coverage design

| area | coverage |
|---|---|
| **overlay initialization and access** | every one of the 217 proposed bytes written by `battle_init_state` before any read; **production** access, not the fixture's probe — M2-E's writer was qualification-only and this is the first real consumer |
| **ownership and bounds** | combat may touch only `$04A2–$05C1`; a write one byte either side fails; `act_pending` and `ent_def` unchanged across a battle |
| **reconstruction and invalidation** | the 256 + 32 contract after a combat battle, per byte, with combat having written hostile values everywhere |
| **RNG, deterministic** | a fixed seed reproduces an entire battle; `rng_calls` pinned per action kind |
| **RNG, statistical** | 10⁶ draws: uniformity of `rng_range(100)`, no period under 2²⁰, rejection bias < 0.1% |
| **arithmetic boundaries** | damage at 0/1/9,999; HP saturation both ways; a 16×8 product at maximum; the minimum-1 clamp; truncation direction |
| **empty, invalid and KO slots** | a party of two in slots 0 and 3; one enemy; all four party KO'd; `cb_order` containing only live indices |
| **initiative and rounds** | eligibility, skipped turns, revival-next-round, Haste/Slow affecting the **following** round |
| **costs and conservation** | MP before/after; a group spell's single deduction; HP cost's floor of 1; limited-use charges; **an action cannot resolve twice** |
| **statuses** | each lifecycle; five simultaneous; exclusive-group replacement; nibble bounds; export to `pty_status`; KO/revival |
| **Resonance** | §9.11's five claims; the transition table exhaustively; expiry with `cb_round` wrapping; creator KO; refresh vs replace |
| **simultaneous statuses and marks** | eight marks plus five statuses each, with the presentation measured |
| **rendered feedback** | §14.2 |
| **outcomes** | victory, defeat, escape; simultaneous defeat resolving to DEFEAT |
| **repeated entry and exit** | ten consecutive battles; exploration correct each time; **at least two distinct maps asserted** so the test cannot be vacuous |
| **inherited budgets** | all of §3, remeasured |

### 14.4 Proposed negative controls

Each must **apply cleanly to the current sources** and every selected test key
must **execute a nonzero number of tests** — both enforced from the gate by
`HostNegativeControlAnchors`.

| # | control | the defect | must FAIL | must PASS |
|--:|---|---|---|---|
| 30 | `combat_overlay_overrun` | write one byte past `BOV_END` | the ownership qualifier **and** a link-time assertion | reconstruction tests |
| 31 | `combat_overlay_early` | read `cb_hp` before `battle_init_state` | the read-before-write oracle | the ownership qualifier |
| 32 | `combat_double_execute` | re-enter resolution without testing `act_committed` | the action-conservation test | the damage arithmetic tests |
| 33 | `combat_double_cost` | deduct MP without testing `act_cost_paid` | the MP-conservation test | the single-action damage test |
| 34 | `combat_eligibility` | include KO'd combatants in `cb_order` | the initiative eligibility test | the round-transition test |
| 35 | `combat_overflow` | drop the 9,999 clamp | the arithmetic boundary test | the ordinary damage test |
| 36 | `combat_status_expiry` | tick durations per **turn** instead of per round | the duration tests | the application tests |
| 37 | `combat_mark_creator` | skip the `creator != actor` test | **§9.11 claim 1** (same-actor reaction) | the ordinary reaction test |
| 38 | `combat_mark_recursion` | let a reaction's damage re-enter stage 5 | **claim 4** (recursion) | the single-reaction test |
| 39 | `combat_mark_order` | apply **before** reacting | **claim 2** (same-action self-consumption) | the mark transition table |
| 40 | `combat_chr_collision` | place a sigil tile over sprite index 240 | a rendered-sprite oracle for the existing cursor | the sigil visibility test |
| 41 | `combat_restore_tiles` | clear a defeated enemy without restoring attributes | the **rendered** background-colour oracle | the tile-index test — **which must still pass**, because a tile-index oracle cannot see a palette defect |
| 42 | `combat_ai_peek` | let AI read `bt_cmd` | an AI-isolation test | the weighted-selection test |
| 43 | `combat_scanline` | place two mark anchors in one 8-pixel band | the compile-time `validate_battle` check | every runtime test — **the defect must be caught at build time** |

**Control 41 is the sharpest** and is modelled on M2-D's flat-filler control,
where **every tile index was correct and only rendered pixels saw the defect**.
Control 43 is the inverse: a defect that must be impossible to build rather
than detectable at runtime.

---

## 15. Architectural decision register

**Local to M2-F. These identifiers do not overwrite historical decision
records (`docs/decisions/0001`–`0005`).** None is approved by this assessment.

### D1 — Combat memory representation and overlay layout

**Recommended**: structure-of-arrays, **19 per-combatant arrays of 8 plus 65
bytes of singletons = 217 of 288**, with party HP/MP updated **directly** and
maximum HP/MP **derived**. §4.

| | |
|---|---|
| alternatives | (a) stage party HP/MP in the overlay — +24 bytes and a writeback that can be missed; (b) array-of-structures — a 19-byte stride needs a multiply per access; (c) cache maximum HP/MP — +16 bytes and a cache that can disagree |
| tradeoffs | direct update means an aborted battle persists damage. Deriving maxima costs a side branch per access |
| resources | **217 of 288 bytes, 71 spare** [CALCULATED]. Zero new permanent RAM |
| risks | the layout is proposed, not implemented; a missed field would consume spare bytes |
| **authorization requested** | the layout, the direct-update decision and the derivation decision |

### D2 — Persistent RES/LCK allocation

**Recommended**: allocate **8 bytes** — `pty_res` and `pty_lck`, 4 each.

| | |
|---|---|
| alternatives | (a) omit RES and LCK and drop magical defence and luck from the model — removes two of eight approved attributes; (b) hold them in the overlay — they are **persistent character data** and would vanish between battles; (c) derive from level — makes them not attributes |
| resources | draw **97 → 105 of 124**; headroom **27 → 19**; free RAM **428 → 420**; **surplus 13 untouched**; verdict stays HELD [CALCULATED] |
| risks | 19 bytes of authorized headroom remain for all of M3 |
| **authorization requested** | the 8-byte allocation. **Not allocated by this assessment** |

### D3 — Combat banking and execution model

**Recommended**: **relocate the 3,102 bytes of generated battlefield data from
bank 4 to a resource bank read through window B**, keep combat code in bank 4
beside the presentation, and keep **one scene-level far call per frame with no
nesting**. §5.

| | |
|---|---|
| alternatives | (a) a second battle bank — needs two far calls per frame or nesting, both forbidden/unqualified; (b) combat in fixed bank 63 — fits, but spends the scarcest capacity in the project; (c) a multi-frame dispatcher — unnecessary at 19,873 idle cycles |
| resources | bank 4 free **2,172 → 5,274** against a combat estimate of **3,610–5,150** [MEASURED + CALCULATED]. Restoration costs **no new code**: `load_scene` already calls `world_configure_banks` |
| premise, measured | **0 window-B reads across 192 battle frames**, against **1,158 over 60 exploration frames** as the discriminating control [MEASURED] |
| risks | **R1**: the pessimistic estimate leaves 124 bytes. Relief: move the 263-byte string block too, or `bt_fade_apply`'s 133 bytes to bank 63 |
| **authorization requested** | the relocation and the execution model |

### D4 — Numerical combat model and RNG

**Recommended**: §7 in full — scaled subtraction, the fixed evaluation order,
saturating arithmetic with a minimum of 1, 8-bit statistics, 16-bit HP/MP
bounded at 9,999, and a **32-bit xorshift with rejection sampling and a
contractual consumption order**.

| | |
|---|---|
| alternatives | (a) multiplicative damage — explodes at high statistics; (b) an 8-bit LFSR — a 255-step period would visibly cycle; (c) `% n` range reduction — a measurable low-value bias over thousands of rolls |
| resources | ~810–1,150 bytes of bank 4; **5 overlay bytes** |
| risks | every constant is provisional; real balance needs M2-G's encounter set |
| **authorization requested** | the formulas, widths, order, bounds and the RNG strategy. **The constants are provisional** |

### D5 — Turn, action and status lifecycle

**Recommended**: §6's machines and §8's status contract, with **`act_committed`
and `act_cost_paid`** as the double-execution and double-cost guards, durations
ticked **per round at round init**, and statuses stored in **mutually exclusive
groups** so an illegal combination is unrepresentable.

| | |
|---|---|
| alternatives | (a) one duration byte per status — 64 bytes instead of 32; (b) per-turn ticking — a status's real length would depend on turn order; (c) a transaction log to unwind a committed action — the 288 bytes cannot afford it |
| resources | 32 overlay bytes of status, 15 of action state |
| risks | the awkward cases in §6.6 are proposals; "Poison cannot kill" is a design choice |
| **authorization requested** | the machines, the guards, the tick timing and the exclusive groups |

### D6 — Resonance resolution contract and balance

**Recommended**: §9 in full. Two precedence decisions need Headquarters
specifically:

1. **Reaction is checked BEFORE application** (§9.3) — without this, an action
   can apply a mark and immediately consume it.
2. **A refresh REASSIGNS creator identity** (§9.5) — one rule instead of two,
   and the alternative permits a self-combo through refresh.

| | |
|---|---|
| constants | base **20–50** resource-defined, `+ floor(LCK/2)`, **`MARK_CAP` 85**, **`GROUP_MARK_MALUS` 20**, reaction bonus **×5/4 to ×3/2** |
| alternatives | apply-then-react (rejected, §9.11 claim 2); creator preserved on refresh (rejected, §9.5); reaction ×2 (rejected — the assignment's range and §9.10's exploit analysis both argue against) |
| resources | 16 overlay bytes; ~500–700 bytes of code; 72–120 bytes of combination table; **7 CHR tiles** |
| risks | §9.10's two-actor alternation; mitigated by the roll, consumption-without-replacement, the modest bonus, cost, **and a compile-time rule refusing a free ability with `mark_base > 25`** |
| **authorization requested** | the algorithm, the transition table, both precedence decisions, the constants and the validation rule |

### D7 — Combat resource and enemy AI formats

**Recommended**: §10's fixed-width records — enemy 24 B, ability 16 B,
behaviour rule 6 B, combination 6 B — with **wide index widths and
demo-sized tables**.

| | |
|---|---|
| alternatives | (a) variable-length records — smaller, but no `abs,x` indexing; (b) narrow indices — re-architecting to grow content later; (c) scripted AI bytecode — an interpreter, and the design says resource-defined, not programmable |
| resources | **~2,668 bytes** at demo sizes, **~6,060** at maximum index widths. With 3,102 bytes of relocated data, **5,770 of 8,192** [CALCULATED] |
| risks | **R2**: the maximum table sizes do not fit beside the battlefield data. The tables must be sized from authored content, as `RESMAP` already is |
| **authorization requested** | the formats, the limits, the validation rules and demo-sized tables |

### D8 — Presentation and CHR strategy

**Recommended**: palette-flash damage reaction via `bt_ehit`; defeated enemies
restored from the **existing un-composited battlefield tiles** through a
multi-frame `q_plan`; **parked sprite plus one shared 6-tile fallen pose** for
party KO; **persistent 8×8 sprite sigils** from the 14-tile free run; and a
**compile-time scanline-stagger check in `validate_battle`**.

| | |
|---|---|
| alternatives | damage: tile shift, sprite overlay, CHR swap — all rejected on queue or sprite cost; KO: four distinct poses (**does not fit** — 24 tiles against 14 free), or no sprite at all; sigils: background glyphs (would fight the streamer's nametable ownership and cost queue bytes every frame) |
| resources | **7 CHR tiles of the 14 free** at sprite indices 242–255; OAM **40 of 64** worst case; **8 queue bytes** for a flash, **52** per clearing frame; zero queue bytes for sigils [CALCULATED from MEASURED CHR and OAM] |
| risks | **R3**: the eight-mark worst case reaches **10 sprites on one scanline** without staggering. The compile-time check is the mitigation and **condition C4** |
| **authorization requested** | all four mechanisms and the new `validate_battle` rule |

### D9 — M3 dependency boundaries and outcome interfaces

**Recommended**: §12 — a three-function item interface with an **explicitly
temporary, fixture-only** adapter; `equipment_delta` returning 0; XP carried
and totalled but **never written** to `pty_xp`; defeat setting `cb_outcome`
only; combat writing **only** `PF_HP`, `PF_MP` and `PF_STATUS`; no event or
save integration.

| | |
|---|---|
| alternatives | (a) omit ITEM from the menu — changes an Executive-approved interface; (b) implement a minimal real inventory — M3's scope, and a placeholder described as inventory is exactly what the assignment forbids |
| resources | the adapter lives in the overlay's **spare** bytes and in a fixture-only table; zero persistent RAM |
| risks | **R4**: a temporary adapter that outlives its label. Mitigated by a host test asserting it is absent from the production build, as `overlay_probe.s` already is |
| **authorization requested** | the interfaces and the adapter, **with its temporary status recorded** |

### D10 — Implementation sequence and qualification strategy

**Recommended**: §13's nine stages with the banking relocation in **F.1**, and
§14's coverage and **14 new negative controls (30–43)**, with the **full formal
gate reserved for F.8**.

| | |
|---|---|
| alternatives | (a) a full gate per stage — costs more than the implementation; (b) relocation as its own stage — leaves F.1 unable to build; (c) Resonance before status — the reaction effects need statuses to exist |
| resources | 14 new controls; the inventory will grow well past 1,287 and **every change must be explained** |
| risks | **R5**: M2-D's "no mechanic exists" tests must be **narrowed, not deleted** — the coverage underneath them is real |
| **authorization requested** | the sequence, the per-stage acceptance criteria and the control set |

---

## 16. Outstanding risks and blockers

**No blockers.** Six risks, each with a named mitigation.

| # | risk | severity | mitigation |
|--:|---|---|---|
| **R1** | **Combat code may not fit even after relocation.** The estimate is 3,610–5,150 against 5,274 available; the pessimistic end leaves **124 bytes** | **high** | two relief valves measured and held in reserve: the 263-byte interface string block follows the data to window B, and `bt_fade_apply`'s 133 bytes move to bank 63 (3,709 free). Stage F.1's escalation condition is "bank 4 free below 4,000 after relocation" |
| **R2** | **Maximum-width resource tables do not fit beside the relocated battlefield data** — 9,162 of 8,192 | medium | size tables from authored content with wide index widths, as `RESMAP` already does: demo sizes give 5,770 of 8,192 |
| **R3** | **Eight simultaneous marks plus all-target pointers reach 10 sprites on one scanline** against the hardware's 8 | **high** | per-enemy `mark_anchor_y`, opposite-side pointer anchoring, and a **compile-time** `validate_battle` stagger check. Control 43 requires the defect be unbuildable |
| **R4** | **The temporary ITEM adapter outliving its label**, and being read as an inventory | medium | fixture-only storage in overlay spare bytes; a host test asserting absence from the production build; explicit wording about what may and may not be claimed |
| **R5** | **M2-D's "no mechanic exists" tests will be contradicted**, and deleting them would silently drop real coverage | medium | §13.2 names each one and what must be preserved. Narrow, never delete |
| **R6** | **`config/engine-demo.json`'s CHR table is stale** — it understates two background banks and calls occupied units 22–23 unallocated. A future allocation could collide | medium | §3.4 records the measured truth. **Not corrected here** — §4 of the assignment forbids silently modifying allocation policy. Recommended as a documentation change in F.1 |

### Measurement limitations, stated plainly

* **The battle-frame figure comes from eight conditions, not seventy.** It is a
  sampled minimum and not an exhaustive worst case.
* **No combat code exists**, so every cost attributed to combat is an estimate
  derived from comparable modules.
* **The water-vblank margin was not re-measured.** It is quoted from the
  accepted record at **109 cycles**, and D3's relocation will move bank 62/63
  layout — the exact change that moved it 111 → 109. **F.1 must re-measure
  it.**
* **The 21-byte battle stack depth is deeper than the accepted 16-byte
  sample** and is still a sample, not a bound.
* **Balance is analysed, not tested.** Real balance needs M2-G's encounters.

### Changed files, and working-tree status

| file | kind |
|---|---|
| `docs/milestones/M2F_ARCHITECTURAL_ASSESSMENT.md` | **new** — this assessment |
| `tools/measure_battle_frame.py` | **new** — read-only measurement, non-production evidence |
| `evidence/m2f-assessment/chr_occupancy.txt` | **new** — measured |
| `evidence/m2f-assessment/prg_occupancy.txt` | **new** — measured |
| `evidence/m2f-assessment/battle_frame.txt` | **new** — measured |

**No production assembly, linker configuration, build rule, asset, test or
existing tool was modified.** No production RAM was allocated. The overlay
contract is untouched. Dormant allocations were not reclaimed. No release
package was modified. The accepted production ROM is **byte-identical** at
`3a78f48201cce2ed00aa0b196156a997626a8f5ace00d2b54151de91b6f2b1ba`. Nothing was
merged, tagged, rewritten or published.

---

## VERDICT: CONDITIONALLY FEASIBLE

Functional turn-based combat and Resonance fit the accepted architecture, with
real margin on the two resources everyone expected to bind: **217 of 288
overlay bytes** and **19,873 of 29,781 cycles in the worst measured battle
frame**. The binding constraint is **fixed PRG capacity in bank 4**, and it is
resolved by relocating **3,365 bytes of data** that have no reason to occupy an
executable bank.

**Conditional on five Headquarters decisions**, all named in §1: the bank-4
data relocation (C1/D3), the 8-byte RES/LCK allocation (C2/D2), the two
Resonance precedence rules (C3/D6), the compile-time scanline stagger check
(C4/D8) and the explicitly temporary ITEM adapter (C5/D9).

**Stopping at the architectural review gate.** This assessment is submitted to
the M2-F Milestone Manager for review and escalation to Project Headquarters.
**M2-F.1 is not begun.**
