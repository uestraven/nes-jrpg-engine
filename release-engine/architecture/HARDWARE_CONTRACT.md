# Hardware contract

Status: **provisional** — established for M0-A, subject to verification against an
obtainable physical cartridge board (see `docs/hardware/PROCUREMENT.md`).

Everything in this document is a constraint on the engine, not an aspiration. A
change to any row here is a change to the project's hardware target and needs
project-owner authorisation.

## 1. Target

| Component | Target |
|---|---|
| Console | Unmodified North American NTSC NES |
| CPU | Ricoh 2A03 |
| Instruction set | Documented 6502 instructions supported by the 2A03 |
| CPU clock | 1.789773 MHz (NTSC) |
| Internal CPU RAM | 2,048 bytes |
| Internal nametable RAM | 2,048 bytes |
| Resolution | 256 × 240 |
| Mapper | Standard MMC3 / mapper 4, submapper 0 |
| PRG ROM | 524,288 bytes (64 × 8 KiB banks) |
| CHR ROM | 262,144 bytes (256 × 1 KiB units) |
| PRG NVRAM | 8,192 bytes, battery-backed |
| Audio | Native NES APU (2 pulse, triangle, noise, DMC) |
| Input | Standard NES controller |
| Mirroring | Mapper-controlled, switchable at runtime |
| Region | NTSC |
| Cartridge connector | North American 72-pin |

Total ROM image: 16-byte NES 2.0 header + 512 KiB PRG + 256 KiB CHR =
**786,448 bytes**.

## 2. Evidence classification

Three different kinds of claim appear throughout this project's documentation and
they are never mixed:

| Class | Meaning | Where it comes from |
|---|---|---|
| **Documented** | A published hardware specification says so | NESdev wiki, manufacturer data sheets — see `docs/hardware/REFERENCES.md` |
| **Assumed** | An engineering decision or inference not yet verified | marked explicitly in each document |
| **Host-verified** | Checked against the built artifacts on a development machine | `make validate`, `tests/test_host_*.py` |
| **Emulation-verified** | Checked by executing the ROM under a software model | `tests/test_emulated.py` plus `tools/nesemu` |
| **Physically verified** | Observed on real hardware by the project owner | nothing in this milestone — see §6 |

No physical capability of any cartridge or console is verified as of M0-A.
The configured 512 KiB / 256 KiB / 8 KiB figures are what this ROM *declares*;
only the PRG and CHR bank diagnostics running on real hardware can establish
what a given board actually provides.

## 3. Prohibited dependencies

The runtime must not depend on any of the following. Each row names the
mechanism that enforces it.

| Prohibited | Enforcement |
|---|---|
| Cartridge coprocessors executing game logic | all logic is 6502 in PRG ROM; nothing else exists to execute it |
| Expansion audio | `test_emulated.py::test_no_expansion_audio_registers_are_written` |
| CPU RAM beyond the 2 KiB contract | `test_host_memory_map.py` region and mirror checks |
| Mapper extensions beyond standard MMC3 | `test_host_rom.py` submapper check; only documented MMC3 registers are written |
| Emulator-specific behaviour | the verification emulator is purpose-built and documents its own gaps; nothing in the ROM probes emulator features |
| Emulator debugging interfaces | none exist in the ROM |
| Save states | the save diagnostic uses only cartridge NVRAM |
| External computers or network services | none; the ROM is self-contained |
| Nonstandard controllers | only $4016/$4017 bit 0 is read |
| Undocumented CPU instructions | `tools/nesemu/cpu.py` raises on any undocumented opcode, so an EMULATED test run is a proof of absence |
| Undefined startup RAM contents | `test_emulated.py::test_boot_is_identical_from_three_different_power_on_states` |
| Undefined mapper register contents | same test: the mapper powers on at `$FF`, `$00` and `$55` in turn |
| Writes to $4018-$401F (CPU test registers) | `test_emulated.py::test_no_access_to_the_cpu_test_registers_or_expansion_region` |
| Anything in $4020-$5FFF | same test |
| CHR RAM | header declares none; PPU writes below $2000 are discarded by the model |
| Mapper, APU frame or DMC interrupts | `test_no_...irqs`, `test_dmc_irq_is_disabled`, `test_apu_frame_irq_is_inhibited` |

A development flash cartridge may be used for testing, but no capability unique
to it may become a runtime dependency.

## 4. Interrupt policy

The PPU vertical-blank NMI is the **only** interrupt source that is ever enabled.

* The MMC3 scanline IRQ is disabled at the first opportunity during reset
  (`$E000` is written before the first vblank wait) and is never enabled.
* The APU frame counter IRQ is inhibited by writing `$40` to `$4017`.
* The DMC interrupt is disabled by writing `$00` to `$4010`; the audio
  diagnostic only ever writes rate values with bit 7 clear.
* `irq_handler` exists purely as a defensive net. It acknowledges every
  documented source and returns, so a spurious IRQ or a stray `BRK` cannot wedge
  the machine. It is never expected to execute.

Later milestones that want MMC3 scanline interrupts (for a status-bar split, for
example) must revise this section first.

## 5. CPU timing facts this project relies on

Documented, from `PPU frame timing` and `Cycle reference chart`:

| Quantity | Value |
|---|---|
| CPU : PPU clock ratio | 1 : 3 |
| Dots per scanline | 341 |
| Scanlines per frame | 262 |
| PPU dots per frame (rendering off) | 89,342 |
| CPU cycles per frame | 29,780 ⅔ |
| Vertical blank | 20 scanlines = 6,820 dots = **2,273 ⅓ CPU cycles** |
| Odd-frame dot skip | one dot shorter on odd frames **when rendering is enabled** |

The vblank figure of 2,273 CPU cycles is the hard budget for PPU access from the
NMI handler. `docs/architecture/FRAME_TIMING.md` accounts for it line by line and
records the measured figures.

## 6. What M0-A does not establish

* That any physical cartridge board provides 512 KiB of addressable PRG, 256 KiB
  of addressable CHR, or 8 KiB of battery-backed PRG RAM.
* That the battery retains the save across a real power cycle. Retention cannot
  be established in an emulator at all; the procedure is in
  `docs/hardware/PHYSICAL_VALIDATION.md`.
* That the MMC3 PRG-RAM write-protect bits are honoured by the board that is
  eventually used. NESdev records that many mapper-4 implementations omit write
  protection, so the diagnostic reports this check as informational.
* That the timing budget holds on real silicon. The measured figures come from a
  software model; the on-screen vblank-overrun band exists so the project owner
  can confirm the same result visually on a real console.
* Anything about PAL hardware. PAL is explicitly out of scope.
