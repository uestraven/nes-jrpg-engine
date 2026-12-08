# Production runtime

The second ROM target: `build/jrpg-engine-demo.nes`, the world engine and its
M1-A demonstration application.

The accepted M0 diagnostic ROM is a **separate, frozen artifact**
(`docs/milestones/M0_CLOSURE.md` §3). This document is about what the
production runtime shares with it, what it does not, and why.

---

## 1. Two targets, one machine

Both ROMs are 786,448-byte NES 2.0 images under the identical hardware
contract: MMC3, 512 KiB PRG, 256 KiB CHR, 8 KiB battery-backed PRG NVRAM, 2 KiB
internal RAM, NTSC. `tests/test_host_world.py` asserts the two headers are
byte-identical.

| | `m0-diagnostics.nes` | `jrpg-engine-demo.nes` |
|---|---|---|
| Config | `config/rom.json` | `config/engine-demo.json` |
| Link profile | `diagnostic` | `world` |
| Application | ten diagnostic screens | world renderer + selector |
| RAM module | `src/runtime/ram.s` | `src/world/ram_world.s` |
| Banks 0–61 | PRG bank-test signatures | resources in 0 and 1, rest `$FF` |
| CHR units 0–3 | font and UI tiles | background tileset |
| Build | `make build` | `make world` |

`make` builds both. Neither can disturb the other: they share no object files,
no RAM allocation and no linker configuration.

---

## 2. What is shared, and what that cost

Assignment 005 §6 asks to extract or reuse hardware services where practical
and not to duplicate mature routines. Six translation units are reused
**completely unchanged**:

| Module | What it provides |
|---|---|
| `src/boot/header.s` | the NES 2.0 header — identical contract, so identical bytes |
| `src/boot/reset.s` | the whole boot sequence |
| `src/boot/vectors.s` | NMI, reset and IRQ vectors |
| `src/runtime/frame.s` | frame scheduler, NMI handler, `wait_frame` |
| `src/hardware/ppu/ppu.s` | PPU init, forced-blank access, the update queue |
| `src/hardware/apu/apu.s` | APU init and silence |
| `src/hardware/input/input.s` | controller polling with the DMC re-read mitigation |
| `src/hardware/mapper/mmc3.s` | MMC3 banking API |

### The one change to a shared routine

`src/boot/reset.s` ended with `jmp diag_main`. It now ends with
`jmp app_main`, and each ROM target supplies that symbol:

* `src/diagnostics/app_entry.s` — `app_main = diag_main`
* `src/world/app_entry.s` — `app_main = world_main`

**This cost exactly zero bytes.** `app_main` is an alias, not a trampoline, so
`jmp app_main` assembles to the same three bytes `jmp diag_main` did.

Verified rather than asserted: the rebuilt diagnostic ROM differs from the
frozen release in **8 bytes, all inside the build-identifier field at
`0x07D096`, and zero bytes outside it**. The diagnostic's machine code is
unchanged, and the 230-test M0 regression suite passes.

That is the whole extent of the change to the accepted foundation. No hardware
routine was rewritten, refactored or forked.

### One symbol satisfied without reserving memory

`ppu.s` contains `ppu_read_vram_tile`, which reads pattern memory back through
`$2007` into a 16-byte buffer. Only the CHR bank diagnostic calls it, but
`ld65` does not strip unreferenced code, so `chr_readback` must resolve.

Reserving 16 bytes of production RAM for it would be exactly what §6 forbids.
Instead `src/world/ram_world.s` **aliases** it onto `scene_tmp`, scratch the
engine already owns:

```asm
.export chr_readback
chr_readback = scene_tmp
```

Safe because the production engine never calls that routine, so the two uses
can never be live at once. If a later milestone needs pattern readback it gets
its own buffer and the alias goes away.

---

## 3. Bank layout

```
$8000-$9FFF  window A  MMC3 R6  bank 0: tileset, palettes, metatile tables
$A000-$BFFF  window B  MMC3 R7  bank 1: maps
$C000-$DFFF  fixed     bank 62  world engine: renderer, decoders, demo app
$E000-$FFFF  fixed     bank 63  boot, frame scheduler, hardware services
```

**The entire engine lives in the two fixed banks**, so every engine routine is
callable with an ordinary `jsr` no matter which resource bank is mapped. Nothing
in a switchable bank is ever executed — resources are read through a mapped
window only, which is what invariant 11 of `CLAUDE.md` requires.

### Bank 1 is linked at `$A000`

Every other switchable bank is linked at `$8000`. Bank 1 is the exception,
deliberately: linking it at `$A000` lets it be mapped into **window B** and read
at its real link addresses, so the tileset (window A) and the maps (window B)
are both addressable at once, with no pointer fixup and no bank switch per
lookup.

That is why a metatile lookup is a single indexed load. The alternative — one
window, switching per access — would have cost two MMC3 writes per metatile,
960 of them per scene load.

Banking is set by `world_configure_banks`, which is the single place it is
decided, and it is re-asserted on every scene load rather than assumed. It costs
a handful of cycles in forced blank and it means a scene can never render from
the wrong bank — a fault that would look like corrupt artwork rather than like a
banking bug.

CHR: `R0 = 0` and `R1 = 2` put CHR units 0–3 in the background pattern table at
PPU `$0000-$0FFF`. The MMC3's 2 KiB registers ignore bit 0, which is why those
values are 0 and 2 rather than 0 and 1.

---

## 4. Boot and frame structure

Boot is the shared sequence: MMC3 programmed, APU silenced, controllers
initialised, frame scheduler armed, PPU shadows set, nametables and OAM
cleared — then `jmp app_main` into `world_main`.

`world_main` configures banks, then loops:

```
if a redraw is pending:  load_scene          (forced blank)
wait_frame                                    (one NMI)
handle_input
```

### Scene loading versus steady state

This distinction is the centre of the design, and
`PRODUCTION_FRAME_TIMING.md` has the measurements.

**Scene load** runs in forced blank. It writes 1,040 VRAM bytes, which is far
beyond what a vertical blank can carry, so `ppu_render_off` is called first and
`ppu_render_on` after. Assignment 005 §12 permits exactly this for bulk
initialisation and forbids pretending it fits in one vblank.

There is **no `wait_frame` between `ppu_render_off` and `ppu_render_on`** —
invariant 6 of `CLAUDE.md` — because NMI is disabled in that window and nothing
would release the wait.

**Steady state** is every other frame: the NMI's fixed costs only. Measured at
**0.00 VRAM bytes per frame** and 4 PPU register writes, leaving the entire
96-byte queue budget unspent. M1-A has a fixed viewport, so there is nothing
per-frame to do yet.

Scroll is restored explicitly after each load. The renderer writes `PPUADDR`,
which shares the PPU's internal address register with the scroll latches, so
leaving it alone would start the next frame at an arbitrary offset. The
stability run checks scroll is back at the origin after every one of 93 scene
loads.

---

## 5. Engine and game ownership

Decision record 0002 makes this repository a reusable engine. In this target:

**Engine-owned** — `src/world/renderer.s`, `demo.s`, `ram_world.s`,
`world.inc`: the renderer, the decoders, the memory layout, the formats and
their version checks. None of these files names a map, a tileset, a tile, a
place or a character. There is a test.

**Game-owned** — everything under `assets/world/`: the artwork, the palettes,
the metatile definitions, the maps. Temporary engineering fixtures for M1-A,
replaced wholesale by a game repository.

**The seam** is `--resource-root`, a parameter of
`tools/gen_world_assets.py` and `WORLD_ROOT` in the Makefile. The compiled
resource identifiers the engine uses come from the generated
`world_defs.inc`, not from engine source, so a different resource set needs no
engine change. Also tested.

**Versioned interfaces.** The compiled tileset and map headers each carry a
format version, and `world_load_map` checks the magic and the version *before*
believing any other field. A pinned-revision submodule makes version skew a
real, expected failure mode, so refusing a resource set the engine does not
understand is better than rendering it wrongly.

---

## 6. Error handling

Both engine entry points that can fail return **carry set** and leave previous
state intact:

* `world_load_map` — unknown id, bad magic, or an unimplemented version.
* `world_set_view` — odd origin, or a view that would read outside the map.

The demonstration counts each rejection in `demo_errors` and renders the
previous scene. **A visibly unchanged screen is a debuggable outcome;
rendering a rejected resource would be noise.** The stability test asserts
`demo_errors` stays zero, so a silent fallback would have made that test
meaningless.

---

## 7. What M1-A does not do

Out of scope per Assignment 005 §19, and absent from this ROM: player movement,
collision behaviour, walking animation, smooth scrolling, incremental map
streaming, map transitions, NPCs, dialogue, combat, inventory, progression,
quests, the production save format, final artwork, music, narrative, branding.

The demonstration selector is an **engineering fixture**, not exploration
gameplay. It has no player and no movement; it picks which compiled map and
which aligned region to render.
