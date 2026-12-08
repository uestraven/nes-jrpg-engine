# M1-A — world engine foundation

**Engineering Assignment 005**, including Architectural Addendum A.
**Branch:** `m1a-world-engine`, from the `m0-complete` tag.
**Date:** 2026-12-06.
**Not merged. Not pushed.**

---

## 0. Summary

M0 is closed. A second ROM target exists and renders original compiled map
resources through the production engine architecture.

| | |
|---|---|
| M0 closure | complete; `main` at `6537dbd`, tag `m0-complete` |
| Production ROM | `build/jrpg-engine-demo.nes`, 786,448 bytes |
| Demonstration environments | **3**, all rendering correctly |
| Oversized map | 32 × 30 metatiles = **4.00 screens** |
| Distinct regions of it verified | **4** |
| World qualification | **110 assertions, 0 failed**, 3 items |
| Host regression suite | **286 tests, OK** (230 → 286) |
| Stability run | **18,210 frames / 5.05 emulated minutes**, 93 scene loads, 0 errors |
| Steady-state cost | **0.00 VRAM bytes/frame**, 4 PPU register writes |
| Diagnostic ROM | machine code **unchanged**; 8 bytes differ, all build identifier |
| Clean-build determinism | both targets byte-identical across two builds |

**M0 is not reopened. M1-B has not been started. No claim is made that physical
hardware compatibility has been verified.**

---

## 1. M0 closure confirmation

| Step | Result |
|---|---|
| Repository state verified | clean tree |
| Owner's eleven results recorded | `docs/milestones/M0_CLOSURE.md` §1 — all PASS, no defects |
| Closure report finalised | `M0_CLOSURE.md` |
| Assignments 001–004 and continuations marked complete | eight assignments, §4 of that document |
| Emulator and hardware architecture locked | §5 |
| Canonical release and evidence preserved | §3 — artifact frozen, `evidence/` committed |
| Fast-forward merge into `main` | **verified possible first**, then performed |
| Annotated tag | `m0-complete` |
| Working tree clean | verified |
| M1-A branch created | `m1a-world-engine` |

The six canonical values were **re-verified at closure** against
`release/m0-diagnostics-manifest.json` rather than copied from the previous
report: ROM 786,448 bytes, build id `9212EF68`, source revision
`9212ef68463ec900…`, `working_tree_dirty: false`, SHA-256 `9f095733…`,
packaging revision `52654c6`. All confirmed.

### Baseline tag and merge revision

| | |
|---|---|
| Tag | `m0-complete`, annotated, at `6537dbd` |
| Merge | `main` fast-forwarded `095d2ae` → `6537dbd` |
| Commits advanced | 16, **zero merge commits**, no history rewrite |

`git merge-base --is-ancestor` was checked before the merge, so the
fast-forward was known to be possible rather than attempted and hoped for.

Physical hardware validation remains deferred to optional M9 and documented as
unverified. M0 was not reopened for it.

---

## 2. Production runtime architecture

Full detail: `docs/architecture/PRODUCTION_RUNTIME.md`.

Two ROM targets on one machine, under the identical hardware contract. The
header bytes are asserted identical.

```
$8000-$9FFF  window A  MMC3 R6  bank 0: tileset, palettes, metatile tables
$A000-$BFFF  window B  MMC3 R7  bank 1: maps
$C000-$DFFF  fixed     bank 62  world engine: renderer, decoders, demo app
$E000-$FFFF  fixed     bank 63  boot, frame scheduler, hardware services
```

**The entire engine lives in the two fixed banks**, so every routine is
callable with an ordinary `jsr` whatever is mapped. Nothing in a switchable
bank is ever executed — invariant 11.

**Bank 1 is linked at `$A000`**, the single exception to the `$8000` rule. That
lets it be mapped into window B and read at its real addresses while bank 0
stays in window A, so the tileset and the maps are both addressable at once with
no pointer fixup and no bank switch per lookup. The alternative — one window,
switching per access — would have cost two MMC3 register writes per metatile,
960 of them per scene load.

### Reuse, and the one change to a shared routine

Eight translation units are reused **completely unchanged**: header, reset,
vectors, the frame scheduler and NMI handler, PPU services and the update
queue, APU, input, MMC3.

The one change: `src/boot/reset.s` ended with `jmp diag_main` and now ends with
`jmp app_main`, which each target aliases
(`src/diagnostics/app_entry.s`, `src/world/app_entry.s`).

**It cost exactly zero bytes**, and that is verified rather than asserted:

```
rebuilt diagnostic vs frozen release: 8 bytes differ
range 0x07D096..0x07D09D  (the build-identifier field)
bytes differing outside that field: 0
```

The 230-test M0 regression suite passes unchanged. That is the entire extent of
the change to the accepted foundation — no hardware routine was rewritten,
refactored or forked.

`chr_readback` is **aliased** onto production scratch rather than reserved.
`ld65` does not strip unreferenced code, so linking `ppu.s` requires the symbol
even though only the CHR diagnostic calls it; reserving 16 bytes for the
diagnostic's sake is what §6 forbids.

Three M0 tools gained a profile parameter rather than being forked:
`gen_linker_cfg.py`, `validate_rom.py` and `check_determinism.py`. The
diagnostic path through each is unchanged, and the generated diagnostic linker
configuration is byte-identical.

---

## 3. Production memory allocation

Full table: `docs/architecture/PRODUCTION_MEMORY_MAP.md`.

| Region | Range | Used | Free |
|---|---|---|---|
| Zero page | `$0000-$00FF` | **80** | 176 |
| CPU stack | `$0100-$01FF` | — | — |
| OAM shadow | `$0200-$02FF` | 256 | 0 |
| PPU update queue | `$0300-$03FF` | 256 | 0 |
| Working memory | `$0400-$07FF` | **149** | 875 |

Zero page breakdown: 50 bytes of state the reused hardware services require,
20 bytes of world engine state actually in use, **10 bytes of provisional
reservation** for M1-B's player and M1-C's camera.

Working memory: two 32-byte row buffers, a 64-byte attribute buffer, 16 bytes of
scene scratch, 5 bytes of APU driver state.

**Allocated versus provisional is distinguished explicitly**, as §7 requires.
Nothing in this ROM reads or writes the 10 provisional bytes, and they are
named for the milestone that will.

**The 8 KiB PRG NVRAM is allocated to nothing.** §7 warns against treating it
as unrestricted working memory without an ownership contract; the contract for
now is that it is a player's save, not scratch, and boot leaves it
write-protected. The production save format is later-milestone work.

A test reads the **linker map** rather than the source and asserts: nothing in
the `$0800-$1FFF` mirrors, zero page does not overflow, the OAM buffer is page
aligned, working memory stays inside internal RAM, and **no diagnostic-only
symbol is allocated** in the production ROM.

How combat, inventory, dialogue, NPC and save state could coexist is sketched
in that document §5 — explicitly as a sketch, with nothing reserved.

---

## 4. Metatile format

Full detail: `docs/architecture/METATILE_FORMAT.md`. Version 1.

16 × 16 logical metatile = four native 8 × 8 tiles, compiled to **five parallel
arrays**:

```
mt_tile_tl[N]  mt_tile_tr[N]  mt_tile_bl[N]  mt_tile_br[N]  mt_flags[N]
```

Five bytes per metatile, no padding. Structure-of-arrays because the 6502 has
no multiply: a lookup is `lda mt_tile_tl, y`, one indexed load. A 5-byte record
would need a multiply by 5; an 8-byte record would waste 3 bytes per metatile.

Flags byte: palette (bits 0–1), terrain class (2–4), collision class (5–6), one
reserved bit (7) earmarked for animation. **Collision metadata is recorded;
collision behaviour is not implemented** — exactly the split §8 asks for.

### The 2 × 2 palette rule

> **ERRATUM, 2026-12-06 — this subsection is wrong.** It claims the hardware
> forces one palette per 32 × 32 pixel attribute byte. It does not: the byte
> holds **four independent 2-bit palette selections**, one per 16 × 16 metatile,
> so all four metatiles in a cell may differ
> (<https://www.nesdev.org/wiki/PPU_attribute_tables>, read 2026-12-06). The
> restriction described below is a self-imposed engine simplification that was
> documented as a hardware constraint and enforced on map authors.
>
> The text is left as written because this is the milestone record of what was
> delivered, and the engine does still behave this way. **Do not read it as a
> statement about the NES.** Full account, consequences and scope:
> `docs/milestones/M1A_ERRATUM.md`. Corrected in M1-B (Assignment 006 §4).
> The *even view origin* requirement in this subsection is genuine and
> unaffected.

The one part of the design the hardware forces, and the part worth reading.

An NES attribute byte selects the palette for 32 × 32 pixels = 2 × 2 metatiles,
so four metatiles sharing a cell cannot differ in palette. Three options; this
project took the third:

| Approach | Problem |
|---|---|
| Palette per 2 × 2 block, separate attribute layer | authors the map twice, in two grids at different resolutions |
| Palette per metatile, renderer picks a winner | colours become an accident |
| **Palette per metatile, build-time validation** | constrains authoring, but colours are always what was authored |

The pipeline **rejects** any map whose aligned 2 × 2 blocks disagree, naming
every offending cell and each metatile's palette. The renderer then takes the
block's top-left palette — which is not really a choice, because the build has
already proved the other three agree.

Two consequences worth stating:

* All four 2-bit fields take the same value, so an attribute byte is written
  **blind, with no read-modify-write**. Attribute generation therefore *cannot*
  corrupt a neighbouring cell.
* The view origin must be **even** in both axes, or the attribute grid offsets
  by half a cell. `world_set_view` refuses an odd origin; the pipeline refuses
  an odd `init_view`; the Mesen run asserts the live origin is even.

The demonstration tileset makes this painless: grass, tufts, paths, trees and
fences share palette 0, so a path crosses a field without crossing an attribute
boundary. Only water, structures and interiors differ, and those sit naturally
in blocks.

Limits: 256 tiles and 256 metatiles per tileset, exactly 4 palettes of 4
colours, **entry 0 identical in all four** because real hardware has one
backdrop. Current use: 39 tiles, 19 metatiles.

---

## 5. Map format and capacity

Full detail: `docs/architecture/MAP_FORMAT.md`. Version 1.

16-byte header, then a row pointer table, then one byte per metatile. Random
access to `(x, y)`:

```
row_ptr = row_table[y]      two indexed loads
index   = row_ptr[x]        one indexed load
```

**No multiplication.** The row table costs 2 bytes per row and removes the
`y * width` multiply entirely — and it is *also* the seam where row compression
goes later without the renderer changing, because the renderer only ever asks
for a row. The indirection pays for itself now, so it is not speculative.

| | Value |
|---|---|
| Max width / height | 255 metatiles each |
| Max encoded size, one map | **8,000 bytes** (must fit one PRG bank) |
| Encoded size | `16 + 2 × height + width × height` |
| Decoding scratch | **64 bytes, and it does not grow with the map** |
| Scene load | 1,040 VRAM bytes |

The byte budget binds before the dimension limits: 88 × 88 fits at 7,920 bytes;
255 × 255 would be 65,551 and is rejected.

**Bank boundary, stated plainly:** for M1-A a map must fit one PRG bank and all
maps must fit bank 1. The three demonstration maps plus the table total 1,614
of 8,192 bytes. Lifting that is M1-C streaming work; the route is visible
because `world_configure_banks` is the single place banking is decided.

**Honest asymmetry:** row access is O(1) but **column access is not** — a
vertical strip costs one row-table lookup per row. Fine today; worth measuring
if vertical scrolling becomes the hot path. Deciding now, without the
measurement, would be guessing.

---

## 6. Asset pipeline

Full detail: `docs/architecture/ASSET_PIPELINE.md`.

`tools/gen_world_assets.py` converts authored text into native binaries:

| Input | |
|---|---|
| `tiles/<sheet>.tiles` | 8 × 8 indexed pixel art, one character per pixel |
| `tilesets/<name>.json` | palettes, tile order, metatile definitions |
| `maps/<name>.json` | ASCII map art with a legend |

| Output | |
|---|---|
| `world_chr.bin` | CHR image, background tileset in units 0–3 |
| `world_tileset.inc` | `RESTILE`: header, palettes, metatile tables |
| `world_maps.inc` | `RESMAP`: map table, headers, row tables, rows |
| `world_defs.inc` | counts, versions, map ids |

**Why text artwork and not PNG:** no dependency (the project is pure standard
library, and the build's reproducibility is a documented property); a changed
pixel shows as a changed character in a diff rather than "binary files
differ"; and the colour indexing is explicit.

**Determinism:** emission follows authored declaration order, never dictionary
or filesystem order; outputs are written only when changed; nothing carries a
timestamp, hostname, path or build counter — and there is a test that greps for
all four.

### Validation is the point

24 rejection tests, each proving one branch fires, plus a baseline test proving
the valid input is accepted — without which the negative tests could all pass
for the wrong reason.

Rejected: malformed tile rows, unknown pixel characters, truncated tiles,
duplicate names, a future format version, wrong palette counts, non-NES
colours, **a mismatched backdrop across palettes**, metatiles referencing
unlisted tiles, unknown terrain or collision classes, wrong row lengths or
counts, unknown legend characters, over-limit dimensions, over-budget encoded
size, out-of-bounds or odd initial views, tileset mismatches, non-dense map
ids, and **2 × 2 palette conflicts**.

A tile that is drawn but not listed is a **note, not an error** — but it is
reported, because an artist who forgets to list a tile otherwise sees nothing
on screen and has no clue why.

---

## 7. Rendering implementation

Full detail: `docs/architecture/WORLD_RENDERER.md`.

**The working set is one metatile row, not one map.** The 32 × 30 overworld is
960 bytes in PRG ROM; rendering any region costs 64 bytes of RAM and copies no
part of the map anywhere. A map ten times larger would still cost 64 bytes.

That makes §9's "do not decompress a large map into the 2 KiB of internal RAM"
structurally true rather than true by luck: no code path *could* hold a whole
map, because the renderer never asks for more than a row.

Scene rendering, in forced blank: clear the attribute buffer; for each of 15
metatile rows decode 16 metatiles into two 32-byte row buffers and write both
rows with `ppu_write_vram`; then write all 64 attribute bytes at once.

`world_render_row` is deliberately separate from the VRAM write — M1-C decodes
identically and hands the bytes to the bounded queue instead. That is the
reusable interface §12 asks for, and the split cost nothing to make now.

Both fallible entry points return **carry set** and leave previous state
intact. The demonstration counts rejections and re-renders the previous scene:
a visibly unchanged screen is debuggable, where rendering a rejected resource
would be noise. The stability test asserts the count stays zero, so a silent
fallback would have made that test meaningless.

---

## 8. Demonstration environments and Mesen screenshots

Three original environments, all through the same code path. **Temporary
engineering fixtures**: original work, establishing no setting, character,
title or style.

| Map | Size | Screens | Shows |
|---|---|---|---|
| `village` | 16 × 15 | 1.00 | buildings, path, pond, trees, fences — four palettes in one scene |
| `overworld` | 32 × 30 | **4.00** | forest band, fields, a river, a crossing path |
| `interior` | 16 × 15 | 1.00 | stone room, floor, rug, pillars — a different tile and palette set entirely |

### Actual screenshots

`evidence/screenshots/authentic/`, real 256 × 240 PNGs from Mesen 2.1.1:

| File | Content |
|---|---|
| `qualify_world-world-village.png` | the village |
| `qualify_world-world-overworld.png` | the overworld, region (0,0) |
| `qualify_world-world-interior.png` | the interior |
| `qualify_world-world-overworld-region-0-0.png` | oversized map, origin (0,0) |
| `qualify_world-world-overworld-region-16-0.png` | origin (16,0) |
| `qualify_world-world-overworld-region-0-14.png` | origin (0,14) |
| `qualify_world-world-overworld-region-16-14.png` | origin (16,14) |
| `qualify_world_stress-world-stress-map0/1/2.png` | each environment during the stability run |

**Four distinct regions of the oversized map verified**, each compared against
the compiled map data.

### Not just a screenshot

§15 is explicit that capturing a screenshot is not proof of correct rendering.
`qualify_world.lua` reads the rendered nametable and attribute table out of
Mesen's **own PPU memory** and compares them byte by byte against what the
**compiled resources** say — the metatile tables in bank 0 and map rows in bank
1, read through the same mapped windows the engine uses.

That makes it end-to-end: authored text art → host conversion → compiled binary
→ metatile expansion → nametable addressing → attribute generation.

Per environment: 960 nametable bytes, 64 attribute cells, 16 palette entries,
plus a check that the screen uses several distinct tiles rather than a uniform
fill — because a renderer that silently stopped working would still produce a
screenshot.

---

## 9. Timing measurements

Full detail: `docs/architecture/PRODUCTION_FRAME_TIMING.md`.
**Emulation-verified under Mesen 2.1.1. Not a hardware measurement.**

§14 forbids inheriting the diagnostic's workload as the production budget. It
was not inherited; it was measured.

### Steady state, 300 frames

| | |
|---|---|
| VRAM bytes per frame | **0.00** |
| PPU register writes per frame | **4.00** (`$2000` ×1, `$2001` ×1, `$2005` ×2) |
| Accesses during active rendering | **0** |
| Accesses on the pre-render line | **0** |
| Missed frame deadlines | **0** |
| Main-thread slack | **2,065 spin iterations ≈ 28,910 CPU cycles** |

~97% of the frame is idle. M1-A renders a fixed viewport, so there is genuinely
nothing per-frame to do.

### Scene load, forced blank

| | |
|---|---|
| VRAM bytes | **1,040** = 960 nametable + 64 attribute + 16 palette |
| Classification | **all `blanked`** |
| Accesses during active rendering | **0** |
| Missed frames across six consecutive loads | **0** |

The measurement matching the format's prediction byte for byte is a useful
check that the renderer does what the format says, not merely something that
looks right.

### Headroom for M1-C

| | Bytes/frame |
|---|---|
| Queue budget | 96 |
| Used in steady state | **0.00** |
| **Available** | **96** |

A diagonal scroll with both attribute strips needs 94 bytes — it fits, with 2
to spare, and that is before noting that a 16-pixel metatile means a new column
is needed only every 8 frames at 2 px/frame. **This is a projection from
measured per-frame costs, not a measurement of scrolling**; M1-C measures the
real thing.

Not measured: real hardware, DMC DMA cycle stealing, scrolling, sprites, audio
playback.

---

## 10. RAM and ROM utilisation

### RAM — internal, 2,048 bytes

| | Bytes | |
|---|---|---|
| Zero page | 80 | 50 shared services, 20 engine, 10 provisional |
| OAM shadow | 256 | page aligned, required by `$4014` |
| Update queue | 256 | |
| Working memory | 149 | 64 row buffers, 64 attributes, 16 scratch, 5 APU |
| CPU stack | 256 | reserved |
| **Used** | **997** | |
| **Free** | **1,051** | |

PRG NVRAM (`$6000-$7FFF`, 8,192 bytes): **allocated to nothing**.

### ROM — 786,448 bytes

| Segment | Address | Bytes | |
|---|---|---|---|
| `HEADER` | — | 16 | NES 2.0 |
| `RESTILE` | `$8000` | **119** | tileset header, palettes, metatile tables |
| `RESMAP` | `$A000` | **1,614** | map table, three maps |
| `WORLD` | `$C000` | **808** | renderer, decoders, demonstration app |
| `CODE` | `$E000` | **1,493** | boot, scheduler, hardware services |
| `RODATA` | `$E5D5` | 64 | |
| `DMCSAMPLE` | `$FF00` | 65 | present because `apu.s` asserts its length |
| `VECTORS` | `$FFFA` | 6 | |
| `CHR` | — | 262,144 | 624 bytes of tileset in units 0–3; rest zero |

| | |
|---|---|
| PRG code and data in use | **4,185 bytes of 524,288** (0.8%) |
| PRG banks allocated | 0, 1, 62, 63 — banks 2–61 are `$FF` filler |
| CHR in use | **624 bytes of 262,144** (0.2%) |

The engine is small and the content is tiny. That is the expected shape at M1-A:
the architecture is in place and almost none of the capacity is spent.

---

## 11. Automated test results

The existing infrastructure was **extended, not replaced**, as §15 requires.

| | Tests |
|---|---|
| M0 baseline | 230 |
| New in M1-A (`tests/test_host_world.py`) | **56** |
| **Total** | **286, OK** |

New coverage, by the assignment's list:

| Required | Where |
|---|---|
| Asset conversion determinism | `HostWorldDeterminism`, 3 tests |
| NES CHR encoding | `HostWorldChrEncoding`, 5 — including a hand-computed bitplane expectation |
| Palette validation | `HostWorldTilesetValidationRejects` |
| Metatile encoding and decoding | `HostWorldMetatileEncoding`, 3 — full round trip over every combination |
| Attribute-table generation | `HostWorldAttributeGeneration`, 2 |
| Map bounds | `HostWorldValidationRejects` |
| Invalid map references | same |
| Resource bank boundaries | `HostWorldRom` |
| Production memory allocation | `HostWorldMemoryAllocation`, 6 — read from the linker map |
| ROM header and length | `HostWorldRom`, 3 |
| Production boot, rendering, regions, PPU timing, mapper state, controller selection | Mesen: `qualify_world.lua`, `qualify_world_timing.lua` |
| Engine/game separation (Addendum A) | `HostEngineGameSeparation`, 4 |

### Mesen qualification

| Item | Assertions | Result |
|---|---|---|
| `world-render` | 86 | pass — three environments, four regions, verified against resources |
| `world-timing` | 11 | pass — steady state against forced-blank loading |
| `world-stress` | 13 | pass — §12 |
| **Total** | **110, 0 failed** | |

All three are wired into `tools/container/qualify.py`, and **the M0 hygiene test
caught that they were not** — `test_the_orchestrator_runs_every_qualification_script`
failed until they were registered. A qualification script nothing invokes is
not qualification, and the test written in M0 enforced that in M1-A.

Authentic execution throughout: every world run reported `mutating_calls = 0`,
cross-checked by the driver. Evidence classes remain separate.

---

## 12. Stability test results

18,100 frames requested; **18,210 run** (the loop advances in fixed chunks).

| | |
|---|---|
| Completed frames | **18,210** |
| Emulated duration | **303.0 s = 5.05 minutes** |
| Wall clock | 67.3 s |
| Scene loads | **93** |
| Detected errors | **0** |
| Unexpected resets | **0** |
| Invalid PPU accesses | **0** in 3,720 sampled frames |
| PPU accesses counted in total | 206,351 |
| Missed frame deadlines | **0** |
| Bank shadow drift | **0** |
| Scroll drift after a scene load | **0** |
| Uniform (blank) screens | **0** |
| Distinct screen fingerprints | 3 |
| Terminal report | complete, `@@X 0` matched the process exit |
| Mutating emulator calls | **0** |

Exercised continuously, not once: rendering, controller-driven map selection,
scene initialisation, tileset and palette loading, resource bank changes and
viewport selection. The bank shadow was byte-identical at the start and end.

Checks are made **every sample window**, not only at the end, so a failure
would be located in time rather than merely detected. Memory-corruption
evidence is a screen fingerprint sampled from the nametable and attribute
table, which is a stronger check than "the screen is not blank".

**A defect this found:** the first version took three screenshots at fixed
frame numbers and all three landed on the same scene, so they evidenced
nothing. Captures are now keyed to the first sighting of each map.

---

## 13. Demonstration ROM location, size and SHA-256

**Path: `release-demo/`** — `/local/home/paulcoh/workplace/jrpg-engine/release-demo`

A separate directory from `release/`, deliberately: that holds the frozen
accepted M0 artifact, and overwriting it with a demonstration build would
destroy an accepted deliverable.

| File | Bytes | SHA-256 |
|---|---|---|
| `jrpg-engine-demo.nes` | **786,448** | `32905c7f806ea60df425e6c757fe2ed7dcab649669be0860816dd0de83778102` |
| `jrpg-engine-demo.prg` | 524,288 | `97114ab40b20232ead13435576e206dbb3abb49b860517b3a8c8a78bbcec06e5` |
| `jrpg-engine-demo.chr` | 262,144 | `12caa5bb3b6cdea5becfe52e893efce3dc805014beb5545fb5ac28120759ee5d` |
| `jrpg-engine-demo-manifest.json` | 15,031 | `49dde0aaf6d6849fe9b6c156a0cff36deb2540f02bf172be78d591081e6d9b42` |
| `DEMO_QUICK_START.md` | 5,331 | `6a79bd6cd035855b9de2180ee7601128a5dfc043f09c156659a55bae0fdba8e9` |
| `EMULATOR_VALIDATION.md` | 16,872 | `43ae0e66213c4712e64c746bd23e6b3d98122193fe07672ee8f34055c7e03fbb` |
| `SHA256SUMS.txt` | 731 | `c07f42383ba82bed48dc0fe183862bfed46717d5860ec89a607f828678ea0c82` |
| `reference-emulator/` | 2 files | the contract and generated settings |

**8 of 8 checksums verified** with `sha256sum -c`.

Built from a verified clean tree: manifest reports build id `A93DF801`, commit
`a93df801…`, `working_tree_dirty: false`.

One property worth noting: **the production ROM embeds no build identifier**,
because it has no text renderer to display one. Its bytes are therefore
identical whether the tree is clean or dirty — confirmed by accident when a
dirty build produced the same hash. The manifest carries the provenance
instead. If an on-screen build identifier turns out to matter for owner
reporting, it needs a font in the tileset and is a small, separate change.

Clean-build determinism: both targets verified byte-identical across two
independent builds.

---

## 14. Owner validation instructions

`release-demo/DEMO_QUICK_START.md`. About five minutes, on a PC or Mac, with
**no NES, no cartridge, no compiler, no Docker and no development tools**.

1. Get Mesen 2.1.1 — skip if you already have it from the M0 validation.
2. **File → Open** → `jrpg-engine-demo.nes`. A village should appear at once.
3. Turn off **Enable HD packs** and **Remove sprite limit** — both default to
   on in Mesen and both would change what you see.
4. **RIGHT** cycles the three environments. **DOWN** moves the viewport around
   the oversized overworld. **SELECT** toggles the vertical-blank timing band.
5. On the overworld, press DOWN to see four distinct regions of a map four
   times the size of the screen.

What would be a real defect: garbled graphics, a screen of one repeated tile,
**colours bleeding between areas** (the engine guarantees that cannot happen
and the build rejects maps that would cause it), a region showing the wrong
part of the map, or a map that does not change on RIGHT.

Also worth reporting: anything wrong in the instructions. They have been
followed on Linux only.

**This is not gameplay.** There is no player, no movement and no collision in
this build, and the artwork is a temporary fixture.

---

## 15. Known defects and limitations

### One known defect, found after technical acceptance

| Defect | Status |
|---|---|
| **The attribute byte holds four independent 2-bit palette selections, one per 16 × 16 metatile. M1-A treats it as one palette per 32 × 32 area, discards three of the four, makes the asset pipeline reject mixed-palette blocks, and documented the restriction as a hardware constraint while citing a page that says the opposite.** | **Open.** Raised by the project architect on 2026-12-06, after the milestone was technically accepted. Documentation corrected the same day (`docs/milestones/M1A_ERRATUM.md`); code, pipeline and tests corrected in M1-B (Assignment 006 §4). No M1-A map renders wrongly — the loss is capability, not correctness. |

This defect was not found by any test, because the tests asserted the wrong
behaviour was enforced. It was found by reading the hardware reference, which
`CLAUDE.md` §3 required at the time the claim was written and which was not
done.

### Issues found and fixed during M1-A

Those worth recording:

| Found | Nature |
|---|---|
| Stability screenshots all captured the same scene | the evidence proved nothing; captures now keyed to each map's first sighting |
| Stability frame assertion required an exact count | the loop advances in chunks, so it lands on or past the target; now asserts `>=` |
| Interior palette's two mid tones too close | the room rendered flat; palette 3 now carries a white for contrast |
| Three M0 tools were diagnostic-specific | parameterised by profile rather than forked, diagnostic paths unchanged |
| `qualify_world.lua` not registered with the orchestrator | caught by the M0 hygiene test |

### Limitations

| | |
|---|---|
| 1 | **Fixed viewport.** No scrolling — M1-C. |
| 2 | **One nametable.** The renderer writes `$2000` only; scrolling needs the second and a matching mirroring mode. |
| 3 | **Vertical region step is 14, not 15**, because `VIEW_MT_H` is odd and an even step must round down. Consecutive vertical regions overlap by one metatile row. Visible in the demonstration; a pixel-scrolling camera will not have this property. |
| 4 | **Column access is not O(1)** — one row-table lookup per row. Fine today. |
| 5 | **A map must fit one PRG bank**, and all maps bank 1. Currently 1,614 of 8,192 bytes. |
| 6 | **No sprites**, so sprite palettes are deliberately left unwritten. |
| 7 | **No on-screen build identifier** — §13. |
| 8 | **Collision metadata is recorded but unused.** By design; M1-B. |
| 9 | Carried from M0: pad 2 not drivable under Mesen, audio unverified by automation, DMC DMA derived not measured, abnormal-termination save behaviour untested. |
| 10 | **Nothing here is evidence about real hardware.** Optional M9. |

---

## 16. Engine and game separation

Decision record `docs/decisions/0002-engine-game-separation.md`, recorded
**before** any content was written — because content is where the boundary
blurs, and a line drawn after a village map and a tree tile exist gets drawn
around them instead of where it belongs.

| Engine-owned | Game-owned |
|---|---|
| renderer, decoders, memory layout, formats and their version checks, asset pipeline, verification apparatus | artwork, palettes, tilesets, maps, and later characters, narrative, balance, music |

The test: *if replacing it would produce a different game on the same engine it
is game-owned; if replacing it would produce a broken or differently capable
engine it is engine-owned.*

**Enforced, not merely stated** — a convention nothing checks decays:

* no engine module names a map, tileset, tile, place or character in code;
* `--resource-root` / `WORLD_ROOT` is a real build parameter, exercised as one;
* compiled resources carry format versions and the loader checks them before
  believing any other field;
* map identifiers are generated into `world_defs.inc`, not written into engine
  source.

No game repository was created, no engine source duplicated, and no plugin
system, scripting VM or speculative abstraction introduced.

---

## 17. Git commit identifiers

Branch **`m1a-world-engine`**, from tag `m0-complete` at `6537dbd`.

| # | Commit | Subject |
|---|---|---|
| 1 | `a93df80` | M1-A: production world engine, map renderer and asset pipeline |
| 2 | *this commit* | M1-A: demonstration package, evidence and handoff |

M0-C closure commits, now on `main`:

| | |
|---|---|
| `d8e8106` | M0-C: closure record, and the engine/game separation decision |
| `6537dbd` | M0-C: record the actual merge revision in the closure report |

`main` is at `6537dbd`, tagged `m0-complete`. **Nothing has been pushed.**

---

## 18. Recommendation on M1-B readiness

**Recommend accepting M1-A and authorising M1-B.**

### Why the foundation is sound

Every acceptance criterion in §18 of the assignment is met. The things that
give most confidence are not the passing counts but three structural results:

1. **The renderer's RAM cost does not scale with content.** 64 bytes for any
   map the format allows. That was the hard requirement and it is satisfied
   structurally rather than by fitting under a limit.
2. **Attribute bytes are assembled complete and written whole**, never
   read-modified-written, so attribute generation cannot corrupt a neighbouring
   cell. *(As originally written, this item credited the build-time palette
   constraint for that property. Per the 2026-12-06 erratum the constraint
   should not exist; the no-RMW property comes from writing complete bytes and
   survives its removal.)*
3. **The diagnostic ROM's machine code is unchanged.** The accepted M0
   foundation absorbed a second application without being disturbed, verified
   by byte comparison and 230 passing tests.

### What M1-B should know before starting

* **Collision metadata is already in `mt_flags`** bits 5–6, three classes.
  Reading it needs no format change.
* **Ten bytes of zero page are reserved** for the player and camera, and 176
  more are free.
* **The entire 96-byte queue budget is unspent**, and `world_render_row` is
  already separate from the VRAM write — the interface incremental updates
  need.
* **The palette defect is M1-B's first task**, ahead of movement. Assignment
  006 §4 is explicit: remove the pipeline rejection, build the attribute byte
  from four metatile palettes derived from **destination nametable quadrants**
  rather than source-map alignment, cover all 256 byte combinations, and add a
  mixed-palette fixture. See `docs/milestones/M1A_ERRATUM.md`.
* **The even-origin rule will become the camera's problem.** A pixel-scrolling
  camera cannot keep the view origin on even metatiles, so M1-C will need
  either to write attributes per scroll step or to reconsider the guarantee.
  **This is the one design question M1-A leaves open**, and it is worth
  resolving before scrolling code is written rather than after.
* **Column access is asymmetric.** Measure before assuming vertical scrolling
  is as cheap as horizontal.

### What should not be assumed

Nothing in M1-A is evidence about real hardware. Physical validation remains
deferred to optional M9. The demonstration is not gameplay, and the artwork is
a fixture.

**M0 is not reopened. M1-B has not been started. No claim is made that physical
NES compatibility has been verified.**
