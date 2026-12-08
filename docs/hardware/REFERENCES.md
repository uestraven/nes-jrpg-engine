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
| PPU nametables | https://www.nesdev.org/wiki/PPU_nametables | 2026-12-06 | "A nametable is a 1024 byte area of memory"; "30 rows of 32 tiles each, for 960 ($3C0) bytes", so 256x240 pixels; nametables at `$2000`, `$2400`, `$2800`, `$2C00`; the 64 attribute bytes follow the 960 tile bytes inside the same 1 KiB |
| PPU attribute tables | https://www.nesdev.org/wiki/PPU_attribute_tables | 2026-12-06 | "An attribute table is a 64-byte array at the end of each nametable", at `$23C0`, `$27C0`, `$2BC0`, `$2FC0`; "Each byte controls the palette of a 32x32 pixel or 4x4 tile part of the nametable and is divided into **four 2-bit areas**", each quadrant "16x16 pixels or 2x2 tiles"; and the encoding `value = (bottomright << 6) | (bottomleft << 4) | (topright << 2) | (topleft << 0)`. **This entry was added on 2026-12-06 as an erratum**: M1-A cited this page while asserting the opposite of what it says. See `docs/milestones/M1A_ERRATUM.md` |
| PPU OAM | https://www.nesdev.org/wiki/PPU_OAM | 2026-12-06 | byte 0 is the Y position and "Sprite data is delayed by one scanline; you must subtract 1 from the sprite's Y coordinate before writing it here"; "Hide a sprite by moving it down offscreen, by writing any values between #$EF-#$FF here"; byte 3 is the X position and values $F9-$FF are "past the right edge of the screen, thus invisible"; "it is impossible to place a sprite partially off the top of the screen" and "It is not possible to have a sprite partially visible on the left edge"; 32 bytes of secondary OAM, "enough for 8 sprites", feeding "eight internal sprite output units". **The page does not describe wrapping in either axis**, and does not itself state the per-scanline drop behaviour -- it links to a separate sprite-overflow article, which was not read |
| CPU addressing modes | https://www.nesdev.org/wiki/CPU_addressing_modes | 2026-12-08 | absolute indexed `a,x`/`a,y` is listed as **"4+"** cycles, and "+ means add a cycle for write instructions or for page wrapping on read instructions, called the \"oops\" cycle"; "Store instructions always have this \"oops\" cycle." Used to establish that `lda ent_beh, x` costs 4 cycles only while the array does not straddle a page boundary, and that `sta ent_beh, x` always costs 5 |
| PPU palettes | https://www.nesdev.org/wiki/PPU_palettes | 2026-12-08 | **HTTP 403 in this environment on two attempts; NOT READ.** It was wanted for the palette-value encoding behind Assignment 009's fade candidate — which nibble carries hue and which carries brightness, and whether `$0D` is unsafe. **No claim in this project rests on it.** The fade instead derives from the tileset's own authored palettes, where the notes record `01`/`11`/`31` as "dark blue, blue, pale blue", `06`/`16`/`30` as "dark red, red, white", and `0F` as the backdrop black in all four palettes. A build-time check refuses any fade output whose low nibble is `$D`, so the unresolved question about `$0D` cannot affect the ROM |
| CIC lockout chip | https://www.nesdev.org/wiki/CIC_lockout_chip | 2026-12-05 | the lock/key handshake; the front-loading NES has a CIC, the Famicom and top-loading NES do not; the charge-pump and cut-pin-4 options |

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
| EverDrive N8 Pro | https://krikzz.com/our-products/cartridges/everdrive-n8-pro-nes.html | — | **HTTP 429 in this environment** on repeated attempts; not read. All EverDrive claims in `PROCUREMENT.md` are flagged as requiring project-owner verification |
| jsnes 3.1.0 | https://github.com/bfirsh/jsnes (npm `jsnes@3.1.0`) | 2026-12-05 | used as the independent emulator cross-check (`make crosscheck`). Its `src/mappers/mapper4.js` was read directly: it maps the 2 KiB CHR windows as `arg` and `arg + 1` without masking bit 0, so it does not implement the ignored low bit of R0/R1 — see §"Cross-check disagreement" below |
| NES-TKROM | https://www.nesdev.org/wiki/TKROM | 2026-12-05 | TKROM is MMC3 with up to 512 KB PRG, up to 256 KB CHR and 8 KB battery-backed PRG RAM — exactly this project's hardware contract. TLROM has no PRG RAM, TSROM's RAM is not battery-backed, and TKSROM is mapper 118 with CHR capped at 128 KB |
| iNES Mapper 004 | https://www.nesdev.org/wiki/INES_Mapper_004 | 2026-12-05 | chip-level limits: up to 512K PRG, up to 256K CHR, an 8K PRG RAM window. The page gives no per-board breakdown |
| Cartridge connector | https://www.nesdev.org/wiki/Cartridge_connector | 2026-12-05 | the NES cartridge edge connector is **72-pin** (Famicom is 60), +5V on pin 36, GND on pins 1 and 72; A0-A14 with /ROMSEL supplying the A15 information, M2, CPU R/W, PPU A0-A13 and /A13, PPU /RD and /WR, CIRAM A10 and /CE, /IRQ |

## Cross-check disagreement, and how it was resolved

`make crosscheck` runs the ROM under **jsnes 3.1.0**, an unrelated third-party
JavaScript NES emulator, and compares the bank diagnostics' own result counters
against the figures obtained from this project's emulator.

| Diagnostic | tools/nesemu | jsnes 3.1.0 |
|---|---|---|
| PRG bank test | 128 pass, 0 fail | **128 pass, 0 fail** |
| CHR bank test | 1152 pass, 0 fail | 1024 pass, **128 fail** |

The 128 failures are exactly phase 2's third sub-check, which programs CHR
register R0 with an **odd** unit number and asserts the mapping does not move.

**The documentation decides this.** NESdev MMC3 (verified 2026-12-05) states of
the bank data register: "R0 and R1 ignore the bottom bit", and of the CHR
layout: "2 KiB banks can only select even numbered CHR banks. (The lowest bit is
ignored.)" jsnes's `mapper4.js` maps `arg` and `arg + 1` directly without
masking, so it does not implement that rule. **The ROM's check is correct and the
emulator is inaccurate.**

This is what an independent cross-check is for: it located a real behavioural
disagreement, and the disagreement was settled against a published specification
rather than by preferring whichever emulator was convenient. It is also a
reminder that the 1152-pass figure from this project's own emulator is only
evidence that the ROM and that emulator agree. **Physical validation settles it
for certain** — `docs/hardware/PHYSICAL_VALIDATION.md` check 7.

## How to re-verify

`tools/measure_timing.py` and the test suite encode the timing and register facts
used here, so a change to any of them shows up as a test failure rather than a
quietly stale document. The facts that **cannot** be re-verified by any automated
means in this repository are the physical ones, which is the whole subject of
`docs/hardware/PHYSICAL_VALIDATION.md`.
