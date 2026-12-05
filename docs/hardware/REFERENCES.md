# Technical references

Every hardware claim in this project traces to one of these. Each entry records
the URL and the date it was read, because wiki pages change.

The NESdev wiki is not versioned, so "verified" here means: the page was fetched
on the stated date and the specific fact used in this project was read from it.
Where two NESdev pages use the same word for different things, that is called out
explicitly rather than silently resolved.

## Primary — NESdev wiki

| Topic | URL | Verified | Used for |
|---|---|---|---|
| MMC3 | https://www.nesdev.org/wiki/MMC3 | 2026-12-05 | register addresses and bit fields for `$8000`-`$E001`; PRG layout for both values of bit 6; CHR layout for both values of bit 7; the ignored low bit of R0/R1; 512 KiB PRG / 256 KiB CHR / 8 KiB PRG RAM maxima; the note that many mapper-4 implementations omit PRG-RAM write protection |
| Programming MMC3 | https://www.nesdev.org/wiki/Programming_MMC3 | 2026-12-05 | the bank-select/bank-data write pair; the explicit warning that an interrupt between the two writes is a thread-safety concern and that a handler which switches banks must restore the `$8000` selection; the recommendation to keep a zero-page shadow of the last `$8000` value; and that init code, vectors and handlers belong in the fixed `$E000-$FFFF` bank |
| Init code | https://www.nesdev.org/wiki/Init_code | 2026-12-05 | the reset sequence: `sei`, `cld`, `$4017 = $40` to disable the APU frame IRQ, stack pointer setup, mapper init, `$2000`/`$2001` zeroing, `$4010 = 0`, the two vblank waits and the ~30,000-cycle PPU warm-up, RAM clearing, and the `$FF` fill of the OAM page |
| PPU power-up state | https://www.nesdev.org/wiki/PPU_power_up_state | 2026-12-05 | writes to `$2000`, `$2001`, `$2005` and `$2006` are ignored for about **29,658 CPU cycles** after reset; the vblank flag is random at power-on and unchanged by reset; OAM, palette and nametable contents are unspecified; the standard init is two `bit PPUSTATUS` / `bpl` loops, and a wait loop whose length evenly divides the frame length must be avoided |
| PPU registers | https://www.nesdev.org/wiki/PPU_registers | 2026-12-05 | `$2000`-`$2007` bit fields: PPUCTRL bit 3 = sprite pattern table and bit 4 = background pattern table; PPUMASK bit 5 = red emphasis (used by the vblank-overrun instrument); the shared `$2005`/`$2006` toggle, which a `$2002` read resets; `$2007` reads below `$3F00` are delayed one access through the read buffer and need a priming read |
| PPU frame timing | https://www.nesdev.org/wiki/PPU_frame_timing | 2026-12-05 | 341 dots × 262 scanlines; 1:3 CPU:PPU ratio; 29,780 ⅔ CPU cycles per frame; vblank set at scanline 241 and cleared at scanline 261; 20 scanlines = 6,820 dots = 2,273 ⅓ CPU cycles; the odd-frame dot skip occurs only when rendering is enabled |
| NES 2.0 | https://www.nesdev.org/wiki/NES_2.0 | 2026-12-05 | every header byte used by this ROM, byte by byte: the `(byte7 & $0C) == $08` identifier, the submapper nibble, the `64 << shift` PRG-NVRAM formula, the CPU/PPU timing values, the miscellaneous-ROM field, and `$01` as the default expansion device for a standard controller |
| Mirroring | https://www.nesdev.org/wiki/Mirroring | 2026-12-05 | "To configure a cartridge board for vertical mirroring, connect PPU A10 to CIRAM A10"; "for horizontal mirroring, connect PPU A11 to CIRAM A10" — the wiring statements this project uses to pin down the ambiguous naming |
| APU | https://www.nesdev.org/wiki/APU | 2026-12-05 | the `$4000`-`$4017` map; `$4015` write mask `---D NT21` and its read layout; `$4017` bit 6 as the IRQ inhibit flag; pulse `$4000` as `DDLC VVVV`; `$4001` bit 7 as the sweep enable |
| APU DMC | https://www.nesdev.org/wiki/APU_DMC | 2026-12-05 | `$4010` bit 7 IRQ enable, bit 6 loop, bits 3-0 rate; `$4011` direct 7-bit load; sample address `$C000 + A*64`, valid `$C000`-`$FFC0`; length `L*16 + 1`, 1 to 4081 bytes; DMC DMA halts the CPU for **1 to 4 cycles** per fetch and can corrupt `$4016`/`$4017` and `$2007` reads on the NTSC 2A03 |
| Standard controller | https://www.nesdev.org/wiki/Standard_controller | 2026-12-05 | bit 0 reads **1 if pressed, 0 if not**; shift order A, B, Select, Start, Up, Down, Left, Right, first bit out is A; reads 9 and later return 1 on official controllers |
| Controller reading | https://www.nesdev.org/wiki/Controller_reading | 2026-12-05 | the strobe-and-read sequence; a DMC fetch coinciding with a `$4016`/`$4017` read clocks the shift register twice and deletes a bit, usually seen as a spurious Right; the documented mitigations are repeated reads with comparison, or OAM-DMA cycle alignment. **The page does not specify an attempt count**, so the four-attempt bound in `input_poll` is this project's engineering choice, not a documented figure |
| CIC lockout chip | https://www.nesdev.org/wiki/CIC_lockout_chip | 2026-12-05 | the lock/key handshake; the front-loading NES has a CIC, the Famicom and top-loading NES do not; the charge-pump and cut-pin-4 options |
| Cartridge connector | https://www.nesdev.org/wiki/Cartridge_connector | — | **not yet read**; the 72-pin pinout claim in the hardware contract is carried over from the assignment and is unverified |

### Terminology conflict, resolved

The MMC3 register page labels `$A000` bit 0 as "Nametable arrangement (0:
horizontal (A10); 1: vertical (A11))". The Mirroring page says PPU A10 → CIRAM
A10 *is* vertical mirroring and PPU A11 → CIRAM A10 *is* horizontal mirroring.
The two pages use "horizontal" and "vertical" in opposite senses — one is
describing the arrangement of the nametables, the other the mirroring of them.

This project resolves the ambiguity by naming the **wiring**, and then verifies
the resulting alias relationships on the target rather than trusting either
label. See `docs/architecture/BANKING_CONTRACT.md` §5 and the mirroring
diagnostic.

## Secondary — toolchain

| Topic | URL | Verified | Used for |
|---|---|---|---|
| cc65 project | https://cc65.github.io/ | 2026-12-05 | target list, tool inventory; the site does not state a current version or cover linker configuration |
| cc65 V2.19 release | https://github.com/cc65/cc65/releases/tag/V2.19 | 2026-12-05 | the pinned release tag |
| cc65 V2.19 source | https://github.com/cc65/cc65/archive/refs/tags/V2.19.tar.gz | 2026-12-05 | SHA-256 `157b8051aed7f534e5093471e734e7a95e509c577324099c3c81324ed9d0de77`, recorded from the downloaded file |
| llvm-mos-sdk | https://github.com/llvm-mos/llvm-mos-sdk | 2026-12-05 | NES target and mapper list including MMC3; C/C++ only; linker scripts, symbol maps, whole-program zero-page allocation; backend self-described as "young-ish"; no documented versioning scheme |
| llvm-mos wiki | https://llvm-mos.org/wiki/Welcome | 2026-12-05 | **HTTP 403 in this environment**; not read. The llvm-mos assessment rests on the SDK README alone |
| NESFab | https://pubby.games/nesfab.html | 2026-12-05 | own language targeting the NES; automatic bank placement; self-described beta, "likely has bugs and missing features"; the page does not cover assembly interoperability, debugging, or licence |

## Tertiary — development and cartridge hardware

| Topic | URL | Verified | Used for |
|---|---|---|---|
| Mesen 2 releases | https://api.github.com/repos/SourMesen/Mesen2/releases/latest | 2026-12-05 | current release 2.1.1; the Linux x64 archive is a single 83 MB binary, SHA-256 `7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9`, which requires glibc 2.34 and fails on this host (glibc 2.26) |
| EverDrive N8 Pro | https://krikzz.com/our-products/cartridges/everdrive-n8-pro-nes.html | — | **HTTP 429 in this environment**; not read. All EverDrive claims in `PROCUREMENT.md` are flagged as requiring project-owner verification |

## How to re-verify

`tools/measure_timing.py` and the test suite encode the timing and register facts
used here, so a change to any of them shows up as a test failure rather than a
quietly stale document. The facts that **cannot** be re-verified by any automated
means in this repository are the physical ones, which is the whole subject of
`docs/hardware/PHYSICAL_VALIDATION.md`.
