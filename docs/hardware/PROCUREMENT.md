# Hardware requirements and procurement options

**Nothing has been purchased, ordered or financially committed.** This document
identifies options and states, for each one, what the project owner must verify
before committing.

Evidence basis for this document: public technical documentation read on
2026-12-05 (see `docs/hardware/REFERENCES.md`). Vendor pages for commercial
products were **not** reachable from the engineering environment — the EverDrive
product page returned HTTP 429 on repeated attempts — so every claim about a
specific commercial product below is marked **UNVERIFIED** and carries the
question to ask.

## 1. The single most important finding

The approved hardware contract — MMC3, 512 KiB PRG, 256 KiB CHR, 8 KiB
battery-backed PRG RAM — **corresponds exactly to a real Nintendo board type**.

Per the NESdev TKROM page (verified 2026-12-05):

| Board | Mapper | PRG ROM | CHR ROM | PRG RAM | Battery |
|---|---|---|---|---|---|
| **NES-TKROM** | MMC3 | up to **512 KB** (128/256/512) | up to **256 KB** (128/256) | **8 KB** | **yes** |
| NES-TLROM | MMC3 | up to 512 KB | up to 256 KB | none | — |
| NES-TSROM | MMC3 | up to 512 KB | up to 256 KB | 8 KB | no |
| NES-TKSROM | mapper **118** | up to 512 KB | **128 KB only** | 8 KB | yes |

So the target is not a novel configuration: it is TKROM at its maximum. That
matters for two reasons. It means the configuration is known-buildable with
period-correct parts, and it means **TKSROM is not a substitute** — its CHR
capacity is half what this project needs and it is a different mapper.

This also sets the acceptance bar for any reproduction board: *"MMC3-compatible"*
is not sufficient. The board must be TKROM-equivalent.

## 2. Original NTSC NES console

| Option | Notes |
|---|---|
| **NES-001 front-loader** | The original 1985 North American model. **Has a CIC lockout chip.** The 72-pin connector is the usual failure point on these; connectors are a common replacement part. |
| **NES-101 top-loader** | The 1993 revision. **No CIC lockout chip**, which removes the whole lockout question for development. RF output only as shipped. Generally more reliable mechanically. |

**Recommendation: acquire both, and prioritise the front-loader for final
validation.** The front-loader is the machine with the lockout chip and the
marginal connector, so it is the one that will reveal compatibility problems. The
top-loader is the better day-to-day development machine precisely because it
removes a variable.

Verify before committing: that the console is NTSC (not PAL — PAL is out of
scope), that it powers on, and that the cartridge connector makes reliable
contact with a known-good cartridge.

## 3. Standard NES controller

| Option | Notes |
|---|---|
| Original NES-004 controller | The reference device. The ROM's expansion-device header byte declares exactly this. |
| Second original controller | The controller diagnostic reads both ports; a second controller tests port 2. |

Verify: all eight buttons respond, and no button is sticky. The controller
diagnostic is designed to show this directly — a worn membrane shows up as a
button that reports HELD without being pressed.

## 4. Development flash cartridge

The provisional preference is the **EverDrive N8 Pro**.

**UNVERIFIED.** The vendor page was not reachable from this environment. What
needs confirming before purchase, in priority order:

1. **Mapper 4 / MMC3 support with 512 KiB PRG and 256 KiB CHR.** The N8 Pro's
   mapper support is implemented in an FPGA, so the question is not only "does it
   list mapper 4" but "does its mapper-4 implementation address the full 512 KiB
   PRG and 256 KiB CHR". A device that supports mapper 4 only up to 256 KiB PRG
   would fail this project's PRG bank test on banks 32-63 — which is exactly what
   that test is for.
2. **8 KiB battery-backed save support for mapper 4.** Flash carts normally
   emulate save RAM and write it to the SD card. That is fine for development but
   note the consequence: **a save that survives on an EverDrive proves nothing
   about battery retention**, because there is no battery involved. Only a
   dedicated board can establish that.
3. **NES 2.0 header support.** The ROM uses a NES 2.0 header. Some loaders only
   parse iNES 1.0. If NES 2.0 is not supported, the fallback is to produce an
   iNES 1.0 header variant for development use only — which the build system can
   do, but it must be a separate artifact, never the release ROM.
4. **SD card requirements** — capacity limit, filesystem (FAT32 vs exFAT), and
   whether a specific card class is needed.
5. **Console compatibility** with both the NES-001 and NES-101.

Alternatives if the N8 Pro does not meet (1) or (2):

| Option | Notes |
|---|---|
| **PowerPak** (RetroUSB) | Older, mapper support via loadable mapper files. Long out of production; availability is the issue. |
| **A dedicated TKROM-equivalent board, reprogrammed** | Slower to iterate (reflash per build) but it is the actual target hardware, which makes it the highest-value test device. See §6. |
| **An MMC3 donor cartridge with sockets fitted** | Period-correct mapper by definition. Requires desoldering and socketing. |

**Recommendation: do not treat the flash cartridge as the validation device.** It
is the iteration device. The hardware contract is validated on a dedicated board.

## 5. SD storage and display

| Item | Requirement |
|---|---|
| SD card | Per the flash cartridge's documented limits (unverified). A small, slow, name-brand card is usually safer than a large fast one with these devices. |
| Display | **A CRT is required for honest validation.** The ROM's layout is confined to a conservative CRT-safe area (columns 2-29, rows 2-27), and the whole point of that constraint is that it cannot be checked on a display that shows the full 256×240 frame. |
| Video connection | Composite from an NES-001 (the NES-101 is RF-only as shipped, so a composite modification or an RF-capable display is needed). |
| Capture device | Optional but recommended: the vblank-overrun band and the sprite-flicker demonstration are much easier to assess from a captured still than from a moving picture. |

Note: a modern upscaler or HDMI modification is useful for day-to-day work but is
**not** acceptable as the sole validation display, because it normalises exactly
the overscan behaviour the CRT-safe layout exists to accommodate.

## 6. Dedicated cartridge PCB

Required capabilities, which are the acceptance criteria for any candidate:

| Requirement | Why |
|---|---|
| Genuine MMC3 or a verified equivalent | the ROM writes only documented MMC3 registers, but it writes *all* of them |
| 512 KiB addressable PRG ROM | 64 banks; the PRG bank test proves all 64 are distinct |
| 256 KiB addressable CHR ROM | 256 units; the CHR bank test proves all 256 are distinct |
| 8 KiB PRG RAM at `$6000-$7FFF` | the save diagnostic's address test covers all of it |
| Battery backing for that RAM | the only way retention can be established |
| `$A001` write-protect honoured | **nice to have, not required.** NESdev records that many mapper-4 implementations omit it; the diagnostic reports this as informational |
| Mapper-controlled mirroring via CIRAM A10 | the mirroring test writes `$A000` and verifies the alias relationships |
| 72-pin North American edge connector | verified: the NES connector is 72-pin, +5V on pin 36, GND on pins 1 and 72 |

Candidate categories:

| Option | Assessment |
|---|---|
| **An original NES-TKROM donor cartridge, socketed or reflashed** | The only option that is period-correct by construction. The mapper is a genuine MMC3 and the battery circuit is Nintendo's. Risks: the donor may be a 128 KiB or 256 KiB variant rather than 512 KiB, the battery will need replacing, and the ROM chips are mask ROM and must be replaced with programmable parts. **Verify the donor's actual PRG/CHR chip capacities, not just the board name printed on it.** |
| **A reproduction MMC3 board with a donor MMC3** | Widely available from retro-electronics suppliers. Uses a harvested MMC3 so mapper behaviour is genuine. Verify the board routes the full PRG A18 and CHR A17 lines and populates a battery holder. |
| **A reproduction board with a CPLD/FPGA MMC3 clone** | Avoids needing a donor mapper, but moves the mapper into something whose fidelity is unverified. If this route is taken, the PRG, CHR and mirroring diagnostics are not optional — they are the acceptance test for the clone. |

**Do not accept a board on the strength of an "MMC3-compatible" claim.** Several
commonly sold reproduction boards are TLROM-equivalent (no save RAM) or cap CHR
at 128 KiB. The specific questions to ask a supplier are: *what is the maximum
PRG this board addresses; what is the maximum CHR; is there a battery-backed 8 KiB
PRG RAM; and is the mapper a harvested MMC3 or a clone?*

## 7. Memory chips

| Role | Capacity needed | Candidate part families | Notes |
|---|---|---|---|
| PRG ROM | **512 KiB** | 5V parallel NOR flash in a 32-pin DIP/PLCC, e.g. the SST39SF040 / AM29F040 class; or a 27C040 EPROM | Flash is strongly preferred for development: a UV-erasable EPROM makes each iteration a 20-minute erase cycle |
| CHR ROM | **256 KiB** | 5V parallel NOR flash, e.g. the SST39SF020 / AM29F020 class; or a 27C020 EPROM | Same reasoning |
| PRG RAM | **8 KiB** | 6264-class 8K×8 static RAM | Must be the battery-backed position on the board |

Hard requirements, which are worth stating because getting them wrong destroys
parts: **5 V tolerant** (the NES bus is 5 V, there is no level shifting), and
**access time fast enough for the NES bus** — the usual guidance for NES
cartridge ROM is 120 ns or better, and faster parts are cheap, so there is no
reason to be marginal here.

Package choice must match the board. Verify the board's footprint (DIP-32,
PLCC-32, TSOP) before ordering chips, not after.

## 8. Cartridge lockout

Verified from the NESdev CIC lockout chip page (2026-12-05): the lock chip is in
the console and the key chip is in the cartridge; a failed handshake makes the
console pulse `/RESET` at about 1 Hz — the familiar flashing-screen symptom. **The
front-loading NES has a CIC. The Famicom and the top-loading NES do not.**

| Option | Assessment |
|---|---|
| **Genuine CIC harvested from a donor cartridge** | Works on an unmodified front-loader, which is what the project mandate requires. Needs an NTSC-region CIC (codes 3193/6113 per the wiki). This is the option that satisfies "operates on an unmodified NES". |
| **Reverse-engineered CIC clone** | The wiki documents a PIC-based clone of Tengen's "Rabbit" chip. Functionally equivalent; a legal review is the project owner's call, not an engineering question this document can settle. |
| **Charge-pump voltage attack** | Boards from Camerica, Color Dreams, AVE and AGCI used a −5 V charge pump to freeze the console's CIC. The wiki notes later front-loaders added protection diodes on the CIC data pins but not the reset pins. Historically effective; electrically it is an attack on the console, and reliability varies by console revision. |
| **CIC-less, relying on a modified console** | Cutting pin 4 of the console's CIC disables the lockout. **This conflicts with the project mandate**, which requires an unmodified NES, so it is acceptable for development convenience only and must not become the shipping assumption. |

**Recommendation: plan for a genuine NTSC CIC harvested from a donor.** Use a
top-loader for day-to-day development, where the question does not arise, and
validate on an unmodified front-loader with a real CIC fitted.

## 9. Programming equipment

| Item | Purpose | Notes |
|---|---|---|
| A universal parallel-chip programmer | writing the PRG and CHR devices | Needs to support the chosen flash/EPROM families and the chosen package. The common hobbyist programmers in this class handle 32-pin 5 V parallel flash; verify the specific part is in the device list before buying |
| Package adapters | PLCC/TSOP to DIP, if the board is not DIP | Only needed if the board's footprint is not DIP |
| An in-cartridge programmer | flashing a populated board over USB without removing chips | Avoids socket wear entirely and is much faster to iterate with. Verify it supports the specific board |
| Soldering equipment | temperature-controlled iron, flux, solder wick, desoldering tool | Required for harvesting an MMC3 and a CIC from donors, and for the battery holder |
| UV eraser | only if EPROMs are used | Avoidable by choosing flash |

Verify before committing: that the programmer's supported-device list names the
exact flash part, and that the board's footprint matches the package.

## 10. Cartridge shell

| Item | Notes |
|---|---|
| Standard 72-pin NES shell | New reproduction shells are widely available, as are used shells from donor cartridges |
| Shell screws | NES cartridges use a 3.8 mm security bit; a reproduction shell may use standard Phillips |
| Label and sleeve | Cosmetic, and out of scope until M8 |

## 11. Suggested acquisition order

The order matters, because each step de-risks the next.

1. **Console (top-loader) + controller + CRT.** Enough to run anything.
2. **Flash cartridge**, once (1) and (2) of §4 are confirmed with the vendor.
   This unblocks every diagnostic except battery retention and the capacity
   questions a flash cart cannot answer.
3. **A TKROM donor cartridge.** Confirms what a genuine board of this type
   actually provides, and supplies an MMC3 and a CIC for later.
4. **Console (front-loader).** The lockout and connector test case.
5. **Dedicated board, memory chips and programmer.** Only after the diagnostics
   have passed on a flash cartridge, so that a failure on the dedicated board is
   unambiguously a hardware problem.

## 12. Open questions for the project owner

1. Does the EverDrive N8 Pro's mapper-4 implementation address the **full** 512
   KiB PRG and 256 KiB CHR? (Blocks step 2.)
2. Does its loader accept a **NES 2.0** header? (If not, a development-only
   iNES 1.0 variant is needed.)
3. Is a CIC clone acceptable to the project, or must a harvested genuine CIC be
   used? (Affects donor sourcing.)
4. Is validation on an unmodified **front-loader** required for sign-off, or is a
   top-loader sufficient? The project mandate says unmodified NES, which points
   to the front-loader; this should be stated explicitly.
5. What is the intended production quantity? One-off validation and a production
   run have very different answers for boards, programming and chip packages.
