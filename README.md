# nes-jrpg-engine

A reusable, hardware-native JRPG engine for the unmodified Nintendo Entertainment
System, and eventually an original full-length JRPG built on it.

All runtime game logic executes on the original NES CPU. This is not an
NES-inspired modern game, not an emulator implementation, and not a game that
relies on modern processing hardware inside its cartridge.

`nes-jrpg-engine` is a provisional technical repository name. It is not the final
game title or a commercial engine name.

## Status

**Milestone M0-A — hardware feasibility and engineering foundation.** Complete
and submitted for technical review. M0 is *not* complete; M0-B is not authorised.

The deliverable is a self-contained, controller-operated diagnostic ROM that
exercises the approved hardware target, plus the build system, memory and banking
contracts, and verification apparatus the engine will be built on.

See `docs/milestones/M0A_REPORT.md` for the engineering handoff, including known
defects, unverified assumptions and outstanding blockers.

## Hardware target

| Component | Target |
|---|---|
| Console | Unmodified North American NTSC NES |
| CPU | Ricoh 2A03 at 1.789773 MHz |
| Mapper | Standard MMC3 / mapper 4 |
| PRG ROM | 512 KiB (64 × 8 KiB banks) |
| CHR ROM | 256 KiB (256 × 1 KiB units) |
| PRG NVRAM | 8 KiB, battery-backed |
| Audio | Native NES APU |
| ROM image | 786,448 bytes (NES 2.0 header + PRG + CHR) |

This corresponds exactly to the **NES-TKROM** board type at its maximum
capacities. Full contract, including the prohibited-dependency list and how each
prohibition is enforced: `docs/architecture/HARDWARE_CONTRACT.md`.

## Quick start

```sh
# One-time: install the pinned toolchain (see docs/architecture/BUILD_SYSTEM.md)
curl -sL https://github.com/cc65/cc65/archive/refs/tags/V2.19.tar.gz \
  | tar -xz -C /tmp && cd /tmp/cc65-2.19 \
  && make -j8 PREFIX="$HOME/.local/cc65-2.19" \
  && make install PREFIX="$HOME/.local/cc65-2.19"

# Build the ROM
make build          # -> build/m0-diagnostics.nes  (786,448 bytes)

# Check it
make validate       # ROM structure + byte-identical rebuild
make test           # 177 tests (about three minutes)
make timing         # per-workload NMI cost and spare CPU time
make release        # all of the above, and print the artifact hashes
```

Requirements: cc65 2.19 and Python 3 (standard library only).

## Repository layout

```
src/
  boot/          NES 2.0 header, reset, interrupt vectors, per-bank signatures
  hardware/
    nes.inc      hardware register and constant definitions
    ppu/         PPU init, vblank update queue, forced-blank bulk access
    apu/         APU init and the diagnostic tone driver
    mapper/      MMC3 banking API and the bank signature macro
    input/       controller polling with the DMC re-read mitigation
  runtime/       RAM allocation, frame scheduler, text helpers, save records
  diagnostics/   the ten diagnostic screens
  engine.inc     shared symbol and constant declarations
assets/
  diagnostics/   the original 5x7 diagnostic font
tools/
  gen_*.py       deterministic generators: linker config, CHR image, build id
  romsig.py      the PRG/CHR signature formulas, shared with the tests
  maplib.py      ld65 map and debug file parsers
  split_rom.py   .nes -> raw .prg and .chr
  make_manifest.py, validate_rom.py, check_determinism.py, measure_timing.py
  nesemu/        purpose-built NES verification emulator
tests/           177 tests in three clearly separated classes (see below)
config/rom.json  the single authoritative ROM configuration
docs/
  architecture/  hardware contract, memory map, banking, frame timing, build
  hardware/      references, procurement, physical validation
  decisions/     decision records
  milestones/    milestone reports
```

Two deviations from the structure suggested in the assignment, both deliberate:
`src/hardware/cpu/` was not created (there is no CPU-specific code beyond the
boot sequence and the interrupt handlers, which live in `boot/` and `runtime/`),
and `scripts/` was not created (everything is a `make` target or a tool in
`tools/`). `config/` holds `rom.json`; the linker configuration is generated into
`build/generated/` rather than committed, because it is 130 mechanical lines
derived from `rom.json`.

## What the diagnostic ROM does

Ten controller-operated screens:

| Screen | Checks |
|---|---|
| System status | configured versus measured values, kept visibly separate |
| Graphics test | six pages: background tiles, palettes, the attribute table, sprite flipping and priority, OAM DMA animation, scrolling, and a labelled sprite-per-scanline limit demonstration |
| Controller test | all eight buttons, held and newly-pressed, simultaneous presses, both ports |
| Audio test | each of the five native APU channels individually, plus combined |
| PRG bank test | all 64 banks through both switchable windows, with execution from switchable banks and cross-window interference checks |
| CHR bank test | all 256 1 KiB units through 1 KiB and 2 KiB windows, including the ignored-LSB alignment rule, plus a visible demonstration |
| Mirroring test | alias checks for both arrangements, and a visual comparison |
| Save memory test | record write/read/update, corruption detection, write protection, a non-destructive bit scan, and a confirmed destructive address test |
| Frame timing test | idle and worst-case idle measurement, missed-frame counting, and an on-screen vertical-blank overrun instrument |
| Stress test | a counter-driven integrated workload with error counting |

All diagnostic assets — font, tiles, tones and the DMC sample — are original to
this project. No copyrighted game graphics, fonts, music or ROM data are
incorporated.

## Evidence classes

The project never conflates these, and neither should a reader of its results:

| Class | Means | Where |
|---|---|---|
| **Host** | the built artifacts were inspected on a development machine | `make validate`, `tests/test_host_*.py` |
| **Tool** | the verification emulator itself was tested | `tests/test_tool_cpu.py` |
| **Emulated** | the ROM was executed under a software model of the hardware | `tests/test_emulated.py` |
| **Physical** | observed on a real console by the project owner | **nothing yet** — `docs/hardware/PHYSICAL_VALIDATION.md` |

Mesen 2 is the preferred debugging emulator but cannot run in the current
engineering environment: its Linux build requires glibc 2.34 and the host has
2.26, with no SDL2 and no X server available. Emulated execution is therefore
provided by `tools/nesemu`, written for this project, which documents exactly
what it does and does not model. `docs/milestones/M0A_REPORT.md` records this as
an outstanding blocker.

**No physical hardware capability is established by this milestone.** The
configured 512 KiB / 256 KiB / 8 KiB figures are what the ROM declares; only the
bank diagnostics running on a real cartridge can say what a board provides.

## Documentation

| Document | Covers |
|---|---|
| `docs/architecture/HARDWARE_CONTRACT.md` | the target, the prohibited-dependency list, interrupt policy, timing facts |
| `docs/architecture/MEMORY_MAP.md` | the CPU and PPU address space, measured RAM usage, the save record format |
| `docs/architecture/BANKING_CONTRACT.md` | PRG and CHR banking, register ownership rules, mirroring |
| `docs/architecture/FRAME_TIMING.md` | the vblank budget, measured results, instrumentation and its cost |
| `docs/architecture/BUILD_SYSTEM.md` | toolchain installation, targets, artifacts, reproducibility |
| `docs/hardware/REFERENCES.md` | every technical reference with its verification date |
| `docs/hardware/PROCUREMENT.md` | hardware options and what must be verified before buying |
| `docs/hardware/PHYSICAL_VALIDATION.md` | step-by-step validation on a real NES, written for a non-programmer |
| `docs/decisions/0001-toolchain-selection.md` | why cc65/ca65, and why not llvm-mos or NESFab |
| `docs/milestones/M0A_REPORT.md` | the M0-A engineering handoff |
| `CLAUDE.md` | conventions and invariants for anyone, human or agent, working in this repository |

## Licence and content

All code, documentation and assets in this repository are original to this
project. No third-party or commercial NES content is included.
