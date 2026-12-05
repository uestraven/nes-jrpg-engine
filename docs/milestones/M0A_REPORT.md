# M0-A engineering handoff

Milestone: **M0-A — hardware feasibility and engineering foundation**
Status: **complete; conditionally accepted by the project architect**
Date: 2026-12-05

> **Superseded in part by M0-B.** The defect list in §13, the assumptions in §14
> and the blockers in §15 have all been reviewed and several resolved. Read
> `docs/milestones/M0B_DEFECT_REVIEW.md` and `docs/milestones/M0B_REPORT.md`
> alongside this document; where they disagree, they are newer. In particular:
> blocker B2 (no independent emulator) is **resolved**, defects D1 and D7/D8 are
> **fixed**, and the vblank-overrun band prediction in §13 D4 was **wrong** and
> is corrected in `docs/architecture/TIMING_AUDIT.md` §5.

M0 is **not** complete. M0-B is **not** authorised and has not been started.

---

## 1. Executive summary

M0-A is complete. The approved hardware target builds, runs and is exercised by a
ten-screen diagnostic ROM, and the engineering foundation the engine needs —
toolchain, reproducible build, memory contract, banking contract, timing budget
and verification apparatus — is in place and enforced by tests rather than by
convention.

**The headline technical finding is positive, and specific.** The approved
hardware contract (MMC3, 512 KiB PRG, 256 KiB CHR, 8 KiB battery-backed PRG RAM)
is not a speculative configuration: it corresponds exactly to the **NES-TKROM**
board type at its maximum documented capacities. The configuration is therefore
known to be buildable with period-correct parts. It also sets a precise
acceptance bar for cartridge sourcing — "MMC3-compatible" is not sufficient, the
board must be TKROM-equivalent, because the adjacent board types either lack save
RAM (TLROM), lack a battery (TSROM), or cap CHR at half the needed capacity and
use a different mapper (TKSROM, mapper 118).

What was built: a 786,448-byte NES 2.0 ROM that is byte-identical across
independent clean builds; 2 KiB of code in a pure-assembly runtime with **zero**
compiler stack or runtime overhead; a measured vertical-blank budget with the
heaviest engine workload sitting at 84% of it; and 177 automated tests across
three deliberately separated evidence classes.

What is **not** established: anything physical. No cartridge or console has been
tested. The 512 KiB / 256 KiB / 8 KiB figures are what this ROM *declares*; only
the bank diagnostics running on real hardware can say what a board provides. The
diagnostic ROM, and `docs/hardware/PHYSICAL_VALIDATION.md`, exist precisely to
close that gap, and the project's documentation says so throughout rather than
quietly implying otherwise.

Eight real defects were found and fixed during verification, including two that
would have been visible on real hardware and invisible in casual testing: the OAM
shadow buffer was never uploaded after a screen transition (real hardware would
have shown power-on OAM garbage as sprites on the menu), and the PRG bank test's
per-frame loop counter was destroyed by a subroutine, so it tested an
unpredictable number of banks per frame. Both are listed in §13.

**Recommendation: M0-A is ready for technical review. M0-B should not begin until
the two blocking items in §15 are resolved** — specifically, until the project
owner has run the physical validation guide and returned its results table, and
until a decision is made about emulator tooling.

---

## 2. Toolchain selection and justification

**Selected: cc65 2.19, used as a pure ca65 assembly toolchain with ld65 linking.**
Full evaluation in `docs/decisions/0001-toolchain-selection.md`.

No material technical blocker was found with the approved starting preference, so
by the terms of the assignment the alternatives were not adopted. Being plain
about the evidence: cc65 was installed, built from source and used to produce the
deliverable, so every claim about it is first-hand. **llvm-mos and NESFab were
evaluated from their published documentation only; neither was installed**, and
the decision record labels those claims as such.

The one substantive decision beyond the assignment's preference is to write
**pure assembly and compile no C at all**. Two reasons, both measurable:

* The milestone requires measuring compiler-generated stack and runtime overhead
  and enforcing an explicit RAM allocation. In pure ca65 that overhead is exactly
  **0 bytes**, and all 57 bytes of zero page and 179 bytes of working memory are
  accounted for by name in one file.
* The NMI handler has a 2,273-cycle hard deadline. In assembly the cost of every
  path is readable from the source; in C it is a property of the code generator.

Version pinning, and an honest wrinkle: the binaries built from the V2.19 source
tarball **self-report `V2.18`**, because cc65 derives its version string from git
metadata that a release archive does not carry. The authoritative identity of the
toolchain is therefore the tarball SHA-256
(`157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77`), which the
build manifest records alongside the self-reported string.

---

## 3. Implemented functionality

### Hardware runtime

| Area | Implemented |
|---|---|
| Boot and reset | documented init order: interrupts off, binary mode, stack, `$4017 = $40`, `$4010 = 0`, `$4015 = 0`, MMC3 IRQ disable, PPU rendering and NMI off, two vblank waits (the documented ~29,658-cycle PPU warm-up), deterministic clear of all 2 KiB of RAM with the OAM page filled `$FF`, explicit MMC3 configuration, palette and nametable init, then rendering and NMI armed last |
| Save preservation | reset never touches `$6000-$7FFF`; verified by booting with a pre-filled NVRAM image and asserting zero writes |
| Frame scheduler | NMI handler, 16-bit frame counter, `nmi_ready`/`nmi_count` hand-off needing no critical section, saturating missed-deadline counter, idle measurement |
| PPU | register init, a bounded vertical-blank update queue with byte-run and repeat-fill commands, and a separate forced-blank bulk access path |
| MMC3 | banking API with a zero-page shadow, both PRG modes' addressing understood (mode 0 used), both CHR modes, mirroring, PRG-RAM enable and write protect, IRQ disable, a documented default configuration, and six register-ownership rules |
| APU | documented init (frame IRQ inhibited, DMC IRQ disabled, sweeps disabled, channels silent) and a four-step tone sequencer driving all five native channels |
| Input | strobe-and-shift polling of both ports with the documented DMC re-read mitigation, bounded to four attempts, plus held and newly-pressed edge state |
| Text | nametable text helpers that transparently queue or write directly depending on whether rendering is enabled; 8-bit and 16-bit decimal and hex formatting |
| Save | a preliminary 32-byte diagnostic record in two slots, with a documented safe write order and a 16-bit checksum |

### Diagnostic ROM

Ten controller-operated screens. All assets — font, tiles, tones, DMC sample —
are original to this project; no copyrighted game graphics, fonts, music or ROM
data are incorporated.

| Screen | What it does |
|---|---|
| Main menu | ten entries, cursor navigation with wrap, build identifier displayed |
| System status | configured values and measured values in two visibly separated blocks, with an explicit on-screen note that the configured figures are *declared by the ROM, not detected* |
| Graphics test | six pages: background tiles with all four palettes; the attribute table at 2×2-tile granularity; an asymmetric glyph in all four flip combinations plus a multi-tile sprite and both sprite priorities; 16 sprites animated through the OAM shadow buffer and OAM DMA; horizontal and vertical scrolling; and twelve sprites on one scanline, **labelled `FLICKER IS CORRECT HERE`** |
| Controller test | held and newly-pressed state for all eight buttons as two vertical indicator columns, simultaneous-press count, raw port values, both ports. B stays testable because the screen exits on a one-second hold |
| Audio test | each of the five native channels individually plus a combined test; `$4015` mask shown live; on-screen note about DMC cycle stealing |
| PRG bank test | all 64 banks swept through **both** switchable windows, each verified against a per-bank-unique 36-byte signature recomputed on the 6502; execution from each switchable bank via its position-independent identity routine; and a cross-window check that sweeping one window does not disturb the other. Reports failing bank numbers and the bytes actually observed |
| CHR bank test | all 256 1 KiB units in four phases — through the 1 KiB window R2, through R5, and through both 2 KiB windows including the **ignored-low-bit alignment rule** — compared against a signature tile recomputed on the 6502. Plus a visible demonstration where each unit renders its own three-digit number through the sprite pattern table |
| Mirroring test | four marker-based alias checks covering both arrangements, a mode toggle, and a scroll-based visual comparison, with nametable 1 identifiably labelled |
| Save memory test | record create/read/update with alternating slots and increasing sequence numbers; deliberate corruption and its detection; an informational write-protect check; a non-destructive bit scan of all 8 KiB that restores every byte; and a **confirmation-gated** destructive full-address test that does detect aliasing |
| Frame timing test | continuous animated workload with operator-adjustable VRAM and sprite load, idle and worst-case idle measurement, missed-frame counting, and an on-screen red-emphasis vblank-overrun instrument |
| Stress test | counter-driven integrated workload — graphics, sprite animation, OAM DMA, controller polling, audio, PRG bank switching with per-frame signature verification, CHR bank switching, scrolling — with iteration and error counters, and no NVRAM writes |

### Build and verification apparatus

* Deterministic generators for the linker configuration, the 256 KiB CHR image
  and the build identifier.
* `make build / test / validate / timing / crosscheck / release / clean`.
* ROM structural validation, a determinism checker that performs a complete
  second build and compares byte for byte, a timing measurement harness, and a
  build manifest.
* A purpose-built NES verification emulator (§9).
* An independent emulator cross-check against jsnes (§9).

---

## 4. Hardware contract

Full contract, including the enforcement mechanism for every prohibited
dependency: `docs/architecture/HARDWARE_CONTRACT.md`.

| Component | Target | Status |
|---|---|---|
| Console | Unmodified NTSC NES | configured |
| CPU | Ricoh 2A03, 1.789773 MHz | configured |
| Instruction set | documented 6502 only | **enforced**: the verification emulator raises on any undocumented opcode |
| Internal CPU RAM | 2,048 bytes | **enforced**: 1,004 bytes used, no mirror use |
| Mapper | MMC3 / mapper 4, submapper 0 | **host-verified** in the header |
| PRG ROM | 524,288 bytes, 64 × 8 KiB | **host-verified**; capacity **not** physically verified |
| CHR ROM | 262,144 bytes, 256 × 1 KiB | **host-verified**; capacity **not** physically verified |
| PRG NVRAM | 8,192 bytes, battery-backed | **host-verified** in the header; retention **not** verifiable in software |
| Audio | native APU, five channels | **emulation-verified** |
| Input | standard controller | **emulation-verified**, both ports |
| Mirroring | mapper-controlled | **emulation-verified**, both arrangements |
| Region | NTSC | configured |
| Connector | 72-pin North American | **documented** (NESdev cartridge connector, verified 2026-12-05) |

Prohibited dependencies are all enforced by an executing test, not by inspection.
The ones worth naming here: undocumented opcodes (the emulator raises), accesses
to `$4018-$401F` or `$4020-$5FFF` (recorded and asserted empty), mapper / APU
frame / DMC interrupts (asserted never enabled), undefined startup RAM and mapper
register contents (the ROM is booted from three different power-on states and the
first screen must be identical), and CHR RAM (declared as none).

---

## 5. Memory allocation and remaining capacity

### Internal RAM — 2,048 bytes

| Region | Reserved | Used | Free |
|---|---|---|---|
| Zero page `$0000-$00FF` | 256 | **57** | 199 |
| Stack `$0100-$01FF` | 256 | 256 reserved (worst case under 32 bytes) | — |
| OAM shadow `$0200-$02FF` | 256 | 256 | 0 |
| PPU update queue `$0300-$03FF` | 256 | 256 | 0 |
| Working memory `$0400-$07FF` | 1024 | **179** | 845 |
| **Total** | **2048** | **1004** | **1044** |

**Compiler-generated stack and runtime overhead: 0 bytes.** The ROM is pure
assembly; no cc65 software stack, zero-page register block or library
initialisation is linked. The manifest records this figure explicitly.

Zero-page allocation is grouped by *owner*, which is what makes the
interrupt-safety argument checkable: `tmp0`-`tmp7`, `ptr`, `cnt0`, `cnt1` are
main-thread only and `nmi_tmp0`-`nmi_tmp3` are interrupt-only. No variable is
reserved that no code references — eleven such were removed during review, and
two more (`frame_missed`, `save_slot`) in final cleanup.

### PRG ROM — 524,288 bytes

| | Bytes | Share |
|---|---|---|
| Linked content | 13,128 | 2.50% |
| Unused (filled `$FF`) | 511,160 | 97.50% |

Per bank: banks 0-61 hold nothing but their 67-byte signature block, leaving
8,125 bytes free in each; bank 62 holds the diagnostic application
(6,666 of 8,192 bytes used, 1,526 free); bank 63 holds the runtime,
interrupt handlers, vectors, the DMC sample and the diagnostic overflow
(5,308 of 8,192 used, 2,884 free). The runtime itself — boot, frame
scheduler, PPU, APU, input, mapper, text and save code — is 2,096
bytes.

**Remaining capacity for the game: 503,750 bytes across the 62
switchable banks, plus 1,526 bytes in bank 62 and 2,884 bytes
in bank 63.**

The fixed-bank pressure is worth flagging now rather than later: the two fixed
banks together are only 16 KiB and are the only always-mapped code space. The M0
diagnostic already needs about 10 KiB of it. A production engine will need a
deliberate policy about what earns a place in a fixed bank.

### CHR ROM — 262,144 bytes

100% populated by construction: every one of the 256 units carries generated
content and a unique signature tile. For the game, units 0-7 are the only ones
with a committed purpose (font, UI, patterns, sprites); units 8-255 are
diagnostic signature data and are available.

### PRG NVRAM — 8,192 bytes

64 bytes used by the two diagnostic record slots; 8,128 bytes are scan scratch
and are free. The production save system is M3 work.

---

## 6. ROM banking configuration

Full rules in `docs/architecture/BANKING_CONTRACT.md`.

PRG mode 0 throughout (`$8000` bit 6 held at 0):

| CPU range | Window | Source |
|---|---|---|
| `$8000-$9FFF` | A | switchable, MMC3 R6 — switchable banks are linked here, and this is the only window code may execute from |
| `$A000-$BFFF` | B | switchable, MMC3 R7 — data access through computed pointers only |
| `$C000-$DFFF` | C | fixed bank 62 — diagnostic application |
| `$E000-$FFFF` | D | fixed bank 63 — boot, runtime, handlers, vectors, DMC sample |

CHR mode 0 is the initial and default configuration: two 2 KiB windows at PPU
`$0000`/`$0800` (R0, R1) and four 1 KiB windows at `$1000`-`$1FFF` (R2-R5). Mode 1
is exercised by the CHR diagnostic. R0 and R1 ignore bit 0 of their value, and
the diagnostic **verifies that rule** rather than assuming it.

Default mirroring is `$A000 = $00`, which is CIRAM A10 = PPU A10: `$2000` aliases
`$2800`, the nametables sit side by side, suited to horizontal scrolling. The two
NESdev pages involved use "horizontal" and "vertical" in opposite senses, so the
project states the convention in terms of the **wiring** and then verifies the
alias relationships on the target.

Race prevention, concretely: **only the main thread writes an MMC3 register**, and
only through `src/hardware/mapper/mmc3.s`. The NMI handler does not touch the
mapper, so the bank-select/bank-data write pair can never be split by an
interrupt that also writes `$8000`. No interrupt masking is used anywhere in the
runtime. The IRQ handler's single `$E000` write is a defensive path for an
interrupt that cannot occur while mapper IRQs are disabled.

Reset and interrupt reachability: the vectors and all three handlers are in bank
63, which the mapper hardwires. No bank selection, valid or garbage, can make an
interrupt unserviceable; a test asserts each vector points into `$E000-$FFF9` and
matches its expected symbol.

No generalised cross-bank execution framework exists, by design.

---

## 7. Measured timing results

Full analysis, including the line-by-line budget derivation and what the
instrumentation cannot see: `docs/architecture/FRAME_TIMING.md`.
Reproduce with `make timing`.

Documented budget: NTSC vertical blank is 20 scanlines = 6,820 PPU dots =
**2,273 ⅓ CPU cycles**. That is the hard deadline for PPU access from the NMI
handler. The frame deadline (29,780 ⅔ cycles) is soft: missing it repeats a
frame but corrupts nothing.

| Workload | NMI total (max) | **vblank-critical (max)** | % of budget | Idle count | Missed |
|---|---|---|---|---|---|
| Menu, idle | 750 | 101 | 4% | 2066 | 0 |
| System status | 1372 | 723 | 32% | 1802 | 0 |
| Graphics, OAM animation | 1280 | 631 | 28% | 1915 | 0 |
| Graphics, scanline limit | 1280 | 631 | 28% | 1761 | 0 |
| Controller | 1421 | 772 | 34% | 1874 | 0 |
| Audio, all five channels | 1536 | 554 | 24% | 1923 | 0 |
| PRG bank sweep | 1980 | 1331 | 59% | 1658 | 0 |
| Mirroring | 1081 | 432 | 19% | 1968 | 0 |
| Save memory | 2006 | 1357 | 60% | 1694 | 0 |
| Frame timing, default | 2553 | 1814 | 80% | 1251 | 0 |
| **Stress test** | 2656 | **1917** | **84%** | 1130 | 0 |
| Frame timing, **max operator load** | 4667 | **3928** | **173%** | 283 | 0 |

**Worst case under the engine's own rules: 1,917 of 2,273 cycles, 84% of budget.**
No workload misses a frame deadline.

The last row is deliberate. The frame timing screen lets the operator raise the
load past the limit so the overrun can be observed; `Q_BUDGET_BYTES = 96` in
`src/engine.inc` is the enforced ceiling for everything else, and a test asserts
that no other screen crosses it. The derived ceiling is: 2,273 budget − 514 OAM
DMA − 110 fixed overhead = 1,649 cycles ÷ 15 cycles per transferred byte ≈ 109
bytes, rounded down to 96 to leave room for command headers and DMC cycle
stealing (1-4 cycles per fetch, up to about 20 cycles in a vblank).

Instrumentation cost: the idle counter costs nothing the program would otherwise
use (it runs only in slack time) at a fixed 14 cycles per iteration; the
vblank-overrun band costs 8 cycles per frame when enabled and 5 when disabled,
both inside the critical window and both included in the figures above.

**These are emulation-verified figures, not hardware measurements.** The emulator
does not model DMC DMA cycle stealing and services frame timing at instruction
rather than dot granularity. The on-screen red band exists so the project owner
can confirm the same result on a real console, which is check 11 of the physical
validation guide.

---

## 8. Automated test results

**177 tests, all passing.** Run with `make test`.

Three evidence classes, deliberately separated so that a reader of the output
knows what kind of claim each result is.

| Class | Tests | Proves |
|---|---|---|
| `Host*` | 59 | the built artifacts are well formed |
| `ToolCpu*` | 36 | the verification emulator itself is correct |
| `Emulated*` | 82 | the ROM behaves correctly under a hardware model |

Coverage against the milestone's required verification list:

| Required | Where |
|---|---|
| ROM header correctness | `HostRomImage` — every byte cross-checked against `config/rom.json` |
| ROM file length | `test_total_file_length` — exactly 786,448 |
| PRG and CHR artifact extraction | `test_prg_and_chr_artifacts_match_the_rom`, `test_artifacts_contain_no_nes_header` |
| Reset and interrupt vectors | `test_interrupt_vectors_are_in_the_fixed_bank` |
| Linker memory boundaries | `HostMemoryMap` — per-region bounds, mirror exclusion, stack-page protection |
| Bank allocation | `test_no_bank_overflows`, `test_every_bank_has_its_signature_block` |
| Memory allocation overlap | `test_ram_segments_do_not_overlap`, `test_total_internal_ram_use_fits_2kib` |
| Bank signature generation | `HostPrgSignatures`, `HostChrSignatures` — including that all 64 PRG and all 256 CHR signatures are mutually distinct |
| Diagnostic checksum behaviour | `test_checksum_is_the_documented_sum`, `test_corruption_is_detected` |
| Save format validation | `EmulatedSaveMemoryTest` — 13 tests |
| Asset tile sizes | `HostFont`, `HostChrLayout` |
| Palette restrictions | `HostPalette` — all entries ≤ `$3F`, `$0D` excluded |
| Deterministic builds | `tools/check_determinism.py` via `make validate` |
| Prohibited memory dependencies | `EmulatedProhibitedDependencies`, `EmulatedStartupSaveSafety` |

The tests that matter most are the ones that **prove the diagnostics can fail.**
A bank test that cannot fail is not a bank test, so four tests deliberately break
the hardware model and assert the ROM notices: aliasing the mapper's bank-select
bits makes the PRG test report failures; the same for CHR; making the model ignore
`$A000` makes the mirroring checks fail; and sticking one NVRAM byte makes the
save bit scan fail and report the right address.

---

## 9. Emulator test results

### Preferred emulator: blocked

Mesen 2 is the project's preferred debugger and **cannot run in this engineering
environment**. Mesen 2.1.1's Linux x64 release is a single 83 MB binary
(SHA-256 `7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9`)
that requires glibc 2.34, 2.32 and 2.29 symbols; the host provides glibc 2.26.
There is also no SDL2 and no X server. The failure is a hard dynamic-linking
error, not a configuration problem. This is recorded as a blocker in §15.

### Verification emulator: `tools/nesemu`

Rather than report emulated execution as unavailable, a purpose-built
verification emulator was written: a cycle-counting 6502 covering all 151
documented opcodes, the MMC3 in both PRG and CHR modes with the ignored-low-bit
rule and the `$A001` gating, PPU registers and memory with mapper-controlled
mirroring and the `$2007` read buffer, OAM DMA at 513/514 cycles, NTSC frame
timing, and both controller ports.

It is **instrumented for this project's specific obligations**, which is the main
reason it was worth writing: it raises on any undocumented opcode, and it records
every access to `$4018-$401F` and `$4020-$5FFF`, so those prohibitions are
enforced by construction rather than by code review. It measures the NMI
handler's duration and its vblank-critical portion from outside, by watching the
stack pointer and the last PPU access, which perturbs the ROM not at all.

36 tests cover the emulator itself so that an emulated failure can be attributed
to the ROM rather than to the instrument.

What it does **not** model, and therefore what no result from it can claim: pixel
rendering and sprite evaluation (so the 8-sprites-per-scanline limit is asserted
from OAM contents, not from a rendered frame), DMC DMA cycle stealing, the MMC3
scanline IRQ, and anything analogue or CRT-related.

### Results

| Check | Result |
|---|---|
| Boot to a correctly rendered menu | pass |
| Boot identical from three power-on states (RAM garbage and mapper registers `$FF`, `$00`, `$55`) | pass |
| Every menu entry opens its screen and B returns | pass |
| **PRG bank test** | **128 pass / 0 fail** (64 banks × 2 switchable windows) |
| **CHR bank test** | **1152 pass / 0 fail** (256 + 256 + 384 + 256 checks) |
| Mirroring alias checks | 4 / 4 pass |
| Save: write, update, corruption detection, write protect, bit scan, destructive address test, reset retention, simulated power cycle | pass |
| Audio: all five channels individually plus combined; `$4012` = 252, `$4013` = 4 | pass |
| Graphics: six pages, flip combinations, both priorities, OAM animation, scrolling, scanline limit rotation | pass |
| Controller: all eight buttons, held/new distinction, simultaneous presses, both ports | pass |
| Stress test: 150 frames | 0 errors, 0 missed frames |
| No undocumented opcode executed, no test-register or expansion-region access, no mapper/APU/DMC IRQ enabled, no NVRAM write at startup or from any non-save screen | pass |

### Independent cross-check, and a real disagreement

`make crosscheck` runs the ROM under **jsnes 3.1.0**, an unrelated third-party
JavaScript NES emulator, installed out of tree and not a build or test
dependency. It loads the ROM as mapper 4 from its NES 2.0 header, runs, and
renders the menu identically.

| Diagnostic | `tools/nesemu` | jsnes 3.1.0 |
|---|---|---|
| PRG bank test | 128 pass, 0 fail | **128 pass, 0 fail** |
| CHR bank test | 1152 pass, 0 fail | 1024 pass, **128 fail** |

The 128 failures are exactly the CHR phase-2 alignment checks, which program CHR
register R0 with an **odd** unit number and assert that the mapping does not move.

**The specification decides this, not a preference between emulators.** NESdev
MMC3 states that R0 and R1 ignore their bottom bit and that 2 KiB banks can only
select even-numbered CHR banks. jsnes's `src/mappers/mapper4.js` maps `arg` and
`arg + 1` directly without masking, so it does not implement that rule. **The ROM
is correct and the emulator is inaccurate.** The cross-check treats this as a
known, explained difference and fails on any other.

This is the most useful single result in this section, because it is a reminder of
what the 1152-pass figure actually means: that the ROM and one emulator agree.
Physical validation settles it.

---

## 10. Build artifacts and SHA-256 hashes

Built from commit `f7d4270`, build identifier **`F7D4270B`**, on a clean
working tree. Reproduce with `make clean && make release`.

| Artifact | Bytes | SHA-256 |
|---|---|---|
| `build/m0-diagnostics.nes` | 786,448 | `ff50bf74b2874fcaa7f0382764d8da3c6d0d7777f621f50b35c6717cf0804f0f` |
| `build/m0-diagnostics.prg` | 524,288 | `9a9d2d3292239460c0f3d8a63569eb1c5bcda20a263287f4492d4f3628559217` |
| `build/m0-diagnostics.chr` | 262,144 | `f624711ebe080d3e6d8e77a5df57f2396d582fb1ea19e6a1c1cc4aaefaef89b1` |
| `build/m0-diagnostics.map` | 51,797 | `ccacaa97f3e96e37432853816b439ddf507eae47a0678acd6b5e8e886c6e81a3` |
| `build/m0-diagnostics.dbg` | 1,089,822 | `1adb2a36bd3fb7db5f786da480a037968df64321d7047cf1ab42db0f1d333a5c` |

Independent clean rebuild: **byte-identical** for `.nes`, `.prg` and `.chr`,
verified by `tools/check_determinism.py`, which performs a complete second build
into a fresh directory and compares.

Note on the build identifier: a ROM necessarily carries the hash of the commit it
was built *from*, which is why the identifier displayed on the ROM's menu is
`F7D4270B` rather than the hash of the commit that records these numbers.
`make clean && make release` at commit `f7d4270` reproduces the hashes above
exactly; a build from any other commit differs **only** in the eight-character
identifier string embedded in PRG bank 62.

That last claim was verified rather than asserted: building the same sources with
a clean-tree identifier (`F7D4270B`) and with a dirty-tree identifier
(`F7D4270+`) and diffing the two 786,448-byte images gives **exactly one
differing byte**, at file offset `0x7D09D` — CPU address `$D08D` in bank 62,
which is the eighth character of `str_build_id`.

The `.map` and `.dbg` hashes are included for completeness but are not part of
the shipped artifact set.

---

## 11. Hardware procurement recommendations

Full options, with the verification question attached to each:
`docs/hardware/PROCUREMENT.md`. **Nothing has been purchased, ordered or
financially committed.**

Four recommendations worth surfacing here:

1. **Target NES-TKROM equivalence, and say so to any supplier.** The hardware
   contract is exactly TKROM at maximum capacity. "MMC3-compatible" does not
   imply it: TLROM has no save RAM, TSROM's RAM has no battery, and TKSROM is
   mapper 118 with CHR capped at 128 KiB. The questions to ask are: what is the
   maximum PRG this board addresses, what is the maximum CHR, is there a
   battery-backed 8 KiB PRG RAM, and is the mapper a harvested MMC3 or a clone.

2. **Acquire both console models, and validate on the front-loader.** The
   NES-001 front-loader has the lockout chip and the marginal cartridge
   connector, so it is the machine that will reveal compatibility problems. The
   NES-101 top-loader has no lockout chip, which makes it the better
   day-to-day development machine precisely because it removes a variable.

3. **Do not treat the flash cartridge as the validation device.** It is the
   iteration device. A flash cartridge cannot answer the battery retention
   question at all — it keeps saves on its SD card — and if its mapper-4
   implementation caps PRG at 256 KiB it will fail the PRG bank test for reasons
   that have nothing to do with the eventual cartridge.

4. **Plan for a genuine NTSC CIC harvested from a donor.** The project mandate
   requires an unmodified NES, which means the cartridge must satisfy the
   front-loader's lockout. Disabling the console's lockout is a development
   convenience that conflicts with the mandate and must not become the shipping
   assumption.

Suggested acquisition order, each step de-risking the next: top-loader +
controller + CRT; then a flash cartridge once its mapper-4 capacity is confirmed;
then a TKROM donor cartridge (which also supplies an MMC3 and a CIC); then a
front-loader; then a dedicated board, memory chips and programmer, only after the
diagnostics pass on a flash cartridge so that a failure on the dedicated board is
unambiguously a hardware problem.

Five open questions for the project owner are listed in `PROCUREMENT.md` §12. The
two that block progress are in §15 below.

---

## 12. Physical validation instructions

`docs/hardware/PHYSICAL_VALIDATION.md` — fourteen checks, written for a project
owner who does not read 6502 assembly, with expected visual and audible
behaviour, pass/fail conditions for each, eleven troubleshooting entries keyed to
observable symptoms, and a results table to fill in and return.

Checks 1-12 take about 30 minutes. Check 13 (battery retention) needs the console
off for ten minutes, then ideally 24 hours. Check 14 (lockout) needs an
unmodified front-loader.

Three things in it cannot be established any other way, and are the reason the
document exists:

* **Check 2 — the display fits the television.** The whole interface is confined
  to a conservative CRT-safe area, and that constraint is unverifiable on a
  display that shows the full 256×240 frame.
* **Check 11 — the vertical-blank overrun band.** The ROM tints the screen red for
  exactly as long as the NMI handler runs, so the depth of the red band *is* the
  overrun in scanlines. A photograph either confirms the measured 84% / 173%
  figures on real hardware or refutes them.
* **Check 13 — battery retention.** Not approximable in software.

The guide's instruction to the operator is explicit: write down what you see, not
what you expected to see, and do not mark anything PASS that you did not observe.

---

## 13. Known defects

### Fixed during this milestone, recorded because they are instructive

| Defect | Consequence had it shipped |
|---|---|
| `ppu_render_on` cleared `oam_dirty` instead of setting it | the OAM shadow buffer prepared during a screen transition never reached OAM. On real hardware the menu would have displayed power-on OAM garbage as sprites. Invisible in an emulator that zeroes OAM |
| The PRG bank test's per-frame loop counter lived in X, which `verify_sig` clobbers | the test checked an unpredictable number of banks per frame. It still reached 128/128 eventually, which is exactly why this was dangerous |
| The destructive save test's zero pass reloaded A from the page counter inside the loop | filled NVRAM with page numbers instead of zeroes, so a stale record could have been mistaken for valid |
| The write-protect check clobbered the first byte of the scan region without restoring it | the "safe" bit scan was not actually non-destructive |
| The first save record went to slot B rather than slot A | cosmetic, but the slot-selection logic was wrong |
| `queue_flush` held its byte counter in zero page (5 cycles) rather than Y (2) | 3 extra cycles per transferred byte of a 2,273-cycle budget — about 20% of the available byte throughput |
| Forced-blank redraws left stale controller edge state | a button held across a screen transition was reported as newly pressed afterwards |
| Three on-screen strings exceeded the 28-column CRT-safe width | would have been cut off on a real television |

### Open

| # | Defect | Severity | Notes |
|---|---|---|---|
| D1 | The Makefile does not track include-file dependencies. Editing `src/engine.inc` or `src/hardware/nes.inc` does not rebuild the modules that include them | **medium** — will cause a confusing stale-object-file debugging session | Workaround documented in `CLAUDE.md` and `BUILD_SYSTEM.md`: run `make clean` after editing any `.inc`. Fix with `ca65 --create-dep`; candidate for M0-B |
| D2 | `make -j` is untested; the generators are not written to be concurrency-safe against each other | low | Serial builds take about 10 seconds |
| D3 | The CHR bank sweep blanks the screen for roughly half a second | **by design, not a defect** — PPU pattern reads require rendering disabled. Documented on screen and in the validation guide |
| D4 | At maximum operator-selected load the frame timing test overruns the vblank budget by about 1,655 cycles | **by design** — that is what the screen is for. Pinned by a test so the documented threshold stays honest |
| D5 | The MMC3 PRG-RAM write-protect check may report FAIL on boards that do not implement `$A001` bit 6 | **informational by design** — NESdev records that many mapper-4 implementations omit it. Reported as `WP INFO`, not as a pass/fail gate |
| D6 | `make test` takes about three minutes, almost all of it in the emulated tests | low | The emulator is pure Python. `-k Host` runs the fast subset |

No open defect blocks M0-A review. D1 is the one worth fixing early, because it
wastes engineering time in a way that is hard to diagnose.

---

## 14. Unverified assumptions

Each of these is an assumption the project currently rests on, with the thing
that would settle it.

| # | Assumption | How it gets settled |
|---|---|---|
| A1 | A physical board provides all 512 KiB of addressable PRG | PRG bank test on hardware — validation check 6 |
| A2 | A physical board provides all 256 KiB of addressable CHR | CHR bank test on hardware — validation check 7 |
| A3 | A physical board provides 8 KiB of addressable PRG RAM | destructive address test on hardware — check 9e |
| A4 | The battery retains the save across a power cycle | **only** the physical procedure — check 13 |
| A5 | The measured vblank budget holds on real silicon | the red-band photograph — check 11 |
| A6 | The CRT-safe area is conservative enough for real televisions | check 2, on a CRT |
| A7 | The MMC3 ignores bit 0 of R0/R1 as documented | documented and asserted by the ROM; jsnes disagrees (see §9). Settled by check 7 on hardware |
| A8 | `$A001` write protection is honoured | informational; check 9's `WP INFO` on the actual board |
| A9 | The four-attempt bound on controller re-reads is sufficient against DMC interference | **this is an engineering choice, not a documented figure** — NESdev does not specify an attempt count. Settled by checks 3 and 5 on hardware with the combined audio test running |
| A10 | The EverDrive N8 Pro supports mapper 4 at full 512 KiB / 256 KiB and accepts a NES 2.0 header | vendor documentation; the page was unreachable from this environment (HTTP 429) |
| A11 | A standard controller reads 1 for a pressed button | **documented and verified** (NESdev standard controller, 2026-12-05), listed here only because the whole input layer depends on it |
| A12 | 60 Hz NTSC frame timing figures | documented and verified; the emulator models them at instruction granularity |

A1-A6 are the substance of why physical validation is a blocker and not a
formality.

---

## 15. Outstanding blockers

### B1 — Physical validation has not been performed (blocking for M0-B)

No cartridge or console has been tested. Assumptions A1-A6 are all open, and
between them they cover whether the hardware contract is achievable at all.

**Needed:** the project owner runs `docs/hardware/PHYSICAL_VALIDATION.md` and
returns the results table, with a photograph for check 11. Checks 1-12 need a
console, a controller, a CRT and a flash cartridge. Checks 13 and 14 need a
dedicated board with a battery and an unmodified front-loader respectively, and
can follow later.

**Why it blocks M0-B:** M0-B's work builds on the memory and timing contracts
established here. If the PRG bank test fails on the chosen board, the banking
contract changes. If the red band is thicker than measured, the vblank budget
changes, and with it the per-frame update ceiling every later system is designed
against.

### B2 — Emulator tooling decision (blocking for efficient M0-B work)

Mesen 2 cannot run here (glibc 2.26 against a 2.34 requirement, no SDL2, no X
server). The project currently has a purpose-built verification emulator, which
is good for automated assertions and poor for interactive debugging — it has no
picture, no debugger and no trace viewer.

**Options, in descending order of value:**

1. An engineering environment with glibc 2.34+, SDL2 and a display (or Xvfb).
   This gets Mesen 2 and its debugger, which is what the milestone asked for.
2. Build Mesen 2 from source against the available glibc. Plausible but it is a
   large .NET and C++ project and the effort is unestimated.
3. Build an older, lighter emulator with a Lua scripting interface (FCEUX) from
   source. Needs SDL2 and Qt, which are also absent.
4. Keep the current arrangement and accept that interactive debugging happens on
   the project owner's machine.

**Recommendation: option 1.** The purpose-built emulator should stay regardless —
its instrumentation and its prohibited-access recording are things Mesen would
not give us — but a real emulator with a debugger will be needed the moment a
bug is not reproducible from a test assertion.

### B3 — Flash cartridge capability unconfirmed (blocking for B1)

The EverDrive N8 Pro product page returned HTTP 429 on repeated attempts from
this environment, so its mapper-4 PRG/CHR capacity, save handling and NES 2.0
support are all unverified (A10). This blocks step 2 of the acquisition order,
and therefore blocks B1.

**Needed:** confirmation from the vendor's documentation that mapper 4 is
supported at the full 512 KiB PRG and 256 KiB CHR, and that the loader accepts a
NES 2.0 header. If NES 2.0 is not supported, an iNES 1.0 development-only build
variant is a small change — but it must be a separate artifact, never the release
ROM.

---

## 16. Git commit identifiers

All work is committed locally. **Nothing has been pushed to a remote**; no remote
is configured and no authorisation to push was given.

| Commit | Summary |
|---|---|
| `60d0e83` | repository, build system and hardware runtime foundation |
| `4c12c6a` | all ten diagnostic screens |
| `f48d489` | verification emulator, test suite, and the defects it found |
| `4cdd673` | architecture, hardware and decision documentation |
| `90deca3` | independent emulator cross-check against jsnes |
| `f7d4270` | final cleanup, and this report |
| `d115e41` | the release artifact hashes recorded in §10 |

Artifact hashes in §10 are from a clean-tree `make clean && make release` at
commit `f7d4270`. The commit that records them changes no source, so the only
difference in an image built from it is the one build-identifier byte described
in §10.

---

## 17. Readiness for M0-B

**M0-A is ready for technical review.** Every acceptance criterion in the
assignment is met:

| Criterion | Status |
|---|---|
| Selected toolchain documented and reproducible | yes — pinned by source tarball hash, builds from scratch in ~20 s |
| A valid native NES ROM builds successfully | yes — 786,448 bytes, exactly as specified |
| Full ROM matches the approved mapper and memory configuration | yes — every header byte cross-checked against `config/rom.json` |
| All available automated tests pass | yes — 177 / 177 |
| Emulator execution validated or blocked and identified | both — validated under a purpose-built emulator and cross-checked against an independent one; Mesen 2 identified as blocked with the specific reason |
| PRG and CHR banking diagnostics exist | yes — and they are shown to be capable of failing |
| Controller and audio diagnostics exist | yes |
| Save memory diagnostic exists | yes, including a confirmation-gated destructive test |
| Timing budgets documented | yes, with measured figures and a derivation |
| Memory allocation documented | yes, enforced against the linker's own output |
| Hardware procurement options documented | yes, with the verification question attached to each |
| Physical validation instructions complete | yes — fourteen checks and a results table |
| Release artifacts have recorded hashes | yes — §10 |
| Outstanding defects and limitations disclosed | yes — §13, §14, §15 |

**Recommendation: do not begin M0-B until B1 and B3 are resolved.**

The reasoning is not procedural. M0-B will build on the memory contract, the
banking contract and the vblank budget established here, and all three are
currently supported by software-only evidence. The cross-check in §9 is a direct
demonstration of why that matters: two emulators disagreed about a documented
MMC3 behaviour, and only hardware can close that kind of question for certain.
Building a milestone's worth of work on an unvalidated timing budget would mean
re-deriving every per-frame design decision if the budget turns out to be wrong.

B2 does not block M0-B starting, but it will slow it down, and the right time to
fix an environment problem is before the work that needs the tool.

Three things are worth doing first in M0-B regardless, because they are cheap and
they compound:

1. Fix D1 (include-file dependency tracking). It will otherwise cost debugging
   time repeatedly.
2. Decide the fixed-bank policy. 16 KiB of always-mapped code space is the
   scarcest resource in the entire memory contract, and the M0 diagnostic already
   uses 10 KiB of it.
3. Keep the diagnostic ROM building and passing as the engine grows. It is the
   only thing that will tell us when a change breaks the hardware contract, and
   it is much cheaper to maintain continuously than to resurrect later.
