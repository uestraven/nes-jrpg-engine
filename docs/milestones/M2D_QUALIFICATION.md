# M2-D — final qualification

**For architectural review.** The Executive approved the presentation and
interface implementation and froze it. This is the complete qualification of
the frozen state, the resource reconciliation, and the formal release package.

| | |
|---|---|
| milestone | **M2-D**, the battle scene foundation |
| assignments | 020, its architectural decision, the black-return correction, 020-C, 020-D, 020-E, 020-E.1, 020-E.2 |
| qualified revision | **`e980821`** (sweep), control corrections at **`a04f4b8`** — **tools and tests only, the ROM is unchanged** |
| production ROM | **`76f9d9fbc13428aab8429fe02108d6c1d23b5d35f2a642efdee10782ce708ba3`** |
| branch | `m2d-battle-scene` — **not merged, not tagged, not pushed** |
| scope | no M2-E, no further features, no artistic changes |

> **THE QUALIFIED ROM IS THE ROM THE EXECUTIVE APPROVED.** The control
> corrections in §2.6 changed `tools/` and `tests/` only, and the production
> ROM rebuilt byte-identical to the approved `76f9d9fb…`. Nothing in this
> qualification moved the artifact under review.

---

## 1. What M2-D is, and what it is not

A dedicated non-scrolling battle scene the Executive can enter, inspect,
navigate, preview animations in, and leave. Two environments, four enemy
formations across four size classes, four distinct 16 × 24 party members, and
a context-sensitive selection interface.

> **NO MECHANIC EXISTS.** Assignment 020 §14 excludes turns, initiative,
> damage, enemy AI, magic, skills, Resonance resolution, status effects,
> rewards, random encounters and saving. Every command is navigable and
> reports what it *would* do. That is the deliverable, not a shortfall.

### The authorized deferrals

| | |
|---|---|
| **the visual damage reaction** | **DEFERRED TO M2-F.** `bt_ehit` is allocated, has the correct lifecycle — cleared to `BT_NO_MARK` when an animation ends — and is **never read**. An authorized scope deferral, not an outstanding blocker: a damage reaction belongs with functional damage processing. `BATTLE_SCENE.md` §4, `BATTLE_SYSTEM_DESIGN.md` §3 |
| **Resonance rules** | reserved by design. The *rendering* capability is preserved and tested by injection; nothing in M2-D sets a mark. 020-E.2 §3 |
| **bounded NPC activation** | pre-existing and unchanged — `M1D2_REPORT.md` §6 |

---

## 2. The qualification — measured, on the frozen state

### 2.1 The gate

```
VERDICT: PASS -- 1211 tests, every one with a terminal outcome of pass,
```

**1,211 tests, zero skipped, zero missing, zero duplicated, zero unexpected.**
`make test-parallel`, four workers, 03:10 → 03:35. The runner reconciles its
inventory as set algebra over test identifiers, so a count alone could not
pass while running one test twice and omitting another.

A gate run reports **zero skips**; this one does.

### 2.2 The independent emulator

| | |
|---|--:|
| items | **44** |
| checks | **2,022** |
| items failed | **0** |

`make mesen-qualify`, 03:35 → 03:51. Includes the authentic `world-battle`
item at 173 checks and 26 captures, the 109,000-frame `world-stress` item, and
`transport-check`.

### 2.3 Determinism

| | |
|---|---|
| `make validate` | **exit 0** |
| `make world-validate` | **exit 0** |

Each performs a **complete second build** and compares the artifacts byte for
byte. Both ROMs are reproducible from the committed sources.

### 2.4 Hardware timing

**The water-animation vblank margin was RE-MEASURED, not carried forward** —
CLAUDE.md requires that after any change moving bank 62/63 code, and M2-D moved
a great deal of it.

| workload | minimum remaining vblank |
|---|--:|
| production route | 113 |
| synthetic state 0 | 113 |
| synthetic state 1 | 113 |
| **synthetic state 9** | **109** ← binding |
| **rendering-enabled writes OUTSIDE vblank** | **0** |

Unchanged from M2-D's first qualification despite the interface work adding
bank-63 code, a second CHR glyph set and 2,152 bytes to `BANK04`. **It remains
a cliff**: about 109 cycles is all a future NMI workload — an audio driver
above all — has before the R0 write leaves vblank. A measured margin, not an
allowance.

### 2.5 The battle scene's own budgets

| | measured | limit |
|---|--:|--:|
| VRAM queue high-water | **66** | 84 |
| OAM occupancy | **28** | 64 |
| sprites per scanline | **4** | 8 |
| sampled stack depth | 16 | 256 |
| NMI entry → last PPU write | 1,675 | 2,276 |
| scene composition (forced blank) | 84,570 cycles, 2.8 frames | — |

The 66 is exactly the menu column's arithmetic — 6 × (7 + `Q_CMD_HEADER`) —
which confirms the one-queued-write-per-frame discipline holds in practice:
nothing ever queued the column and a message line together, which would have
been 96 and had one refused whole.

Sprites per scanline rose from 3 to 4 because the battlefield pointer can share
a band with a party member's two cells. Still half the hardware limit.

### 2.6 Negative controls — **19**, and three of them were broken

All nineteen now discriminate on both halves. **They did not at first, and the
sweep is what found it.**

| defect | what it was |
|---|---|
| `break_battle_cursor.py`, `break_battle_bounds.py` | **could not apply their patches.** Both anchored on code 020-E rewrote; both printed `BUILD FAILED` an hour into the sweep. The same shape CLAUDE.md records for `break_wtext_range.py` |
| the driver | **reported a stale key as success.** A `unittest -k` filter matching nothing exits non-zero under discovery, and the driver read that as *"FAILED as required"* — so `btstalecur` and `btformcursor` both passed on **Ran 0 tests**. The **ninth** vacuous shape found in this project |
| `btstalecur`'s key list | **a must-fail key the defect could not reach.** `EmulatedBattleTargetMode` tests the single/all toggle and the *battlefield* pointer, neither touched by a stale *menu* cursor. It belongs in the must-pass half, where it says something |

The driver now prints `SELECTED NO TESTS -- STALE KEY` for either half, and
**`HostNegativeControlAnchors`** applies every control's patch to a copy of the
sources, checks every key names a class or method that exists, and asserts the
zero-test guard is present. It caught the third stale key **within a second of
being written**; the sweep had needed an hour to find two of the three.

> **This is why a passing summary line is not a result.** "19 controls" was
> true and three of them verified nothing.

### 2.7 Host and emulated coverage

| | |
|---|--:|
| host tests | **578** |
| emulated battle tests | **86** |
| gate total | **1,211** |

---

## 3. Resource reconciliation

### 3.1 Internal RAM — 2 KiB

| | bytes |
|---|--:|
| ZEROPAGE | 166 |
| BSS | **686** |
| OAM | 256 |
| PPUQUEUE | 256 |
| stack page | 256 |
| **committed** | **1,620 of 2,048** |
| **unallocated** | **428 (20.9%)** |

| the reservation | |
|---|--:|
| M1-D.0 protected reservation | 512 |
| drawn | **97** of the **124** authorised |
| remaining reservation | **415** |
| unreserved surplus | **13 — must stay 13** |
| **verdict** | **HELD** |

**M2-D's own allocation is 16 bytes and has not moved since it was approved.**
Everything 020-C, 020-D, 020-E, 020-E.1 and 020-E.2 added was built from spare
bits of `bt_flags`, existing scratch, ROM tables and CHR:

* three new flags — `BT_F_MSG`, `BT_F_NAMES`, and `BT_F_CURSOR`'s new meaning
  — are spare bits of an existing byte;
* `bt_menu_emit` assembles its field in `wtext_buf`, not a buffer of its own;
* the single/all restoration reuses `bt_target` rather than remembering a copy;
* `bt_scene_chr` and the composited tile lists are ROM tables.

**27 of the 124 authorised bytes are deliberately not taken**, and the 13-byte
surplus is a floor rather than a pool.

### 3.2 PRG ROM

| segment | bytes |
|---|--:|
| HEADER / VECTORS | 22 |
| CODE | 1,493 |
| RODATA | 64 |
| DMCSAMPLE | 65 |
| WORLD (bank 62) | 6,541 |
| WORLDRO (bank 62) | 328 |
| WORLD2 (bank 63) | 2,492 |
| WORLDRO2 (bank 63) | 183 |
| RESTILE / RESSPR (bank 0) | 135 |
| RESMAP (bank 1) | 6,351 |
| **BANK04** — the battle scene | **6,020 of 8,192** |
| **total linked** | **23,694** |

`BANK04` has **2,172 bytes free**. It grew from M2-D's original 3,642 because
the composited tile lists are per (environment, formation) — eight lists where
there were four formations.

### 3.3 CHR ROM — 256 KiB, and the figure that binds

**Simultaneously mapped capacity is what binds, not the total.** One 2 KiB
background window is 128 tiles and only one is mapped at a time.

| background bank | CHR units | tiles | scenes |
|---|---|--:|---|
| 0 | 14–15 | **122 of 128** (95.3%) | MEADOW × GRUBS, MIXED, WARDEN |
| 1 | 20–21 | **109 of 128** (85.2%) | MEADOW × COLOSSUS; CAVERN × GRUBS, COLOSSUS |
| 2 | 22–23 | **118 of 128** (92.2%) | CAVERN × MIXED, WARDEN |

6,144 bytes of background CHR across three banks, plus 4,096 bytes of battle
sprites at units 16–19. 241 authored background tiles reduce to 24 shared
terrain and interface tiles plus **353 composited patterns**, deduplicated.

The two font glyph sets occupy R1's window: the production font at tiles
128–190 and the **highlight set at 191–253**, with **two tiles spare**.

`BT_BANK_RESERVE` holds six tiles back when packing a second scene into a
bank — first-fit once filled a window to exactly 128 of 128, which is legal
and brittle.

---

## 4. The release package

`release-m2d/`, regenerated against this clean committed revision: the
demonstration ROM and its SHA-256, the source revision, build and controller
instructions, the frames the independent emulator rendered during the
authentic `world-battle` item, the known limitations, and the owner validation
checklist.

The interface review material — 26 captures at native resolution and 3 ×
integer scale plus six 4 × close-ups — is `evidence/m2d-art-review/`.

**`release/`, `release-demo/`, `release-engine/` and `evidence/` are accepted
records of earlier milestones and are untouched; the packager refuses to write
into them.**

---

## 5. Limitations carried into review

1. **No mechanic exists** — §1.
2. **No visual damage reaction.** Deferred to M2-F; `bt_ehit` retained.
3. **The Resonance mark's draw path is unreachable** in M2-D, deliberately,
   and tested by injection.
4. **HP and MP are four digits.** Party state holds them as 16-bit; the asset
   compiler refuses an authored maximum above 9,999 because a value too wide
   renders *wrong* rather than clipping. Five digits would need a wider panel,
   and two rows per member does not fit — four members from row 23 reaches
   row 30, the attribute table.
5. **No status-panel highlight for anything but the name.** An attribute
   quadrant is two tile rows, so a palette highlight could never affect one
   member's row alone; the name highlight sidesteps that with a second glyph
   set and no attribute change.
6. **An enemy may not cross a palette boundary** — a build error, not an
   artifact.
7. **In CAVERN, an enemy's transparent margin shows the floor colour**, which
   is correct compositing; a battlefield whose enemy area were not flat would
   reveal the rectangle again.
8. **The `major` 65–80 px enemy class is `subject to qualification`**, not
   approved. The 80 × 80 works in both environments.
9. **The artwork is provisional.** It establishes no character, setting, title
   or style.
10. **NPC positions reset** on returning from a battle — the arrival path
    working as designed, asserted by a test, and not to be "fixed" by storing
    per-NPC state.
11. **The vblank margin is a sampled minimum, not an allowance**, and it is
    **109 cycles**.
12. **Sprite palette entries 1–3 of palettes 1–3 are never written by the
    ROM** — pre-existing, proved by marking all sixteen bytes and forcing a
    scene load.

---

## 6. What this qualification does not claim

* **It is not a merge or a tag.** The branch is unmerged, untagged, unpushed.
* **It is not M2-E**, and no part of it authorises the memory overlay.
* **Sampled cycle measurements are not an exhaustive worst case.** The water
  sweep is 1,308 writes across four workloads and sixteen phase offsets; the
  battle figures are the maxima of their samples.
* **The rendered-pixel oracle in the emulated suite is a software
  rasterisation of PPU state**, not an emulator's video output. The
  independent emulator's actual output is the captured frames.
