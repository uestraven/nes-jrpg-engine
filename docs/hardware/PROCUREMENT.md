# Hardware requirements and procurement options

**Nothing has been purchased, ordered or financially committed.** This document
identifies options and states, for each, what must be verified before committing.

Updated for M0-B. The EverDrive N8 Pro has been selected as the development
flash cartridge by the project architect, and its advertised capabilities are now
recorded. **They are classified as documented, not physically verified.**

Evidence basis, stated plainly: all hardware facts below come from public
technical documentation read on the dates given in
`docs/hardware/REFERENCES.md`. Several vendor pages were **not reachable from
the engineering environment** — `everdrive.me` returned HTTP 429 on repeated
attempts, `manualslib.com` is DNS-blocked by the corporate resolver, and
`infiniteneslives.com` returned 404 for every path tried. Where a figure comes
from a page that could not be read, that is said so explicitly.

---

## 1. The hardware contract is a real board type

The approved architecture — MMC3, 512 KiB PRG, 256 KiB CHR, 8 KiB battery-backed
PRG RAM — **is exactly NES-TKROM at its maximum documented capacities.**

| Board | Mapper | Max PRG | Max CHR | PRG RAM | Battery | Verdict for this project |
|---|---|---|---|---|---|---|
| **NES-TKROM** | **4 (MMC3)** | **512 KB** | **256 KB** | **8 KB** | **yes** | **the target** |
| NES-TLROM | 4 (MMC3) | 512 KB | 256 KB | none | — | **no save memory** |
| NES-TSROM | 4 (MMC3) | 512 KB | 256 KB | 8 KB | **no** | **RAM not retained** |
| NES-TKSROM | **118** | 512 KB | **128 KB** | 8 KB | yes | **wrong mapper, half the CHR** |
| NES-TLSROM | **118** | 512 KB | **128 KB** | none | — | wrong mapper, half the CHR, no save |
| NES-TL1ROM / TLBROM | 4 | 128 KB | 128 KB | none | — | quarter PRG, half CHR |
| NES-TQROM | **119** | 512 KB | 64 KB ROM + 8 KB RAM | 8 KB | — | wrong mapper, mixed CHR ROM/RAM |

Two consequences:

1. The configuration is **known buildable with period-correct parts**. It is not
   speculative.
2. **"MMC3-compatible" is not an acceptance criterion.** Every near neighbour in
   that table fails on something, and three of them are a different mapper.
   The board must be TKROM-equivalent.

The assignment's instruction not to substitute TLROM, TSROM or TKSROM is
therefore not a preference — each of those is missing something the engine
requires.

---

## 2. Original NTSC NES console

| Option | Notes |
|---|---|
| **NES-001 front-loader** | The 1985 North American model. **Has the CIC lockout chip.** The 72-pin connector is the usual failure point; connectors are a common replacement part. |
| **NES-101 top-loader** | The 1993 revision. **No CIC lockout chip**, which removes that variable. RF output only as shipped. Mechanically more reliable. |

**Recommendation: acquire both; validate on the front-loader.** The front-loader
is the machine with the lockout chip and the marginal connector, so it is the one
that will find compatibility problems. The top-loader is the better day-to-day
development machine precisely because it removes a variable.

Verify: NTSC not PAL (PAL is out of scope), powers on, and makes reliable
contact with a known-good cartridge.

---

## 3. Standard NES controller

Two original NES-004 controllers. The controller diagnostic reads both ports, so
a second one tests port 2, and a spare distinguishes a worn controller from a
console fault.

Verify: all eight buttons respond and none is sticky. The controller diagnostic
shows a worn membrane directly — it reports HELD with nothing pressed.

---

## 4. Development flash cartridge — EverDrive N8 Pro (selected)

**Selected: EverDrive N8 Pro, North American 72-pin version.**

### Advertised capabilities — documented, NOT physically verified

| Capability | Advertised | Source |
|---|---|---|
| PRG storage | **8 MiB** | NESdev wiki, EverDrive N8 Pro, read 2026-12-05 |
| CHR storage | **8 MiB** | same |
| Battery RAM | **256 KiB** | same ("Battery RAM: 256 KB") |
| Mapper support | 204 mappers as of OS v2.14; **mapper 004 (MMC3) is in the list** | same |
| NES 2.0 | supported; large mapper numbers above 255 since OS **v2.01** | Stone Age Gamer downloads page, read 2026-12-05 |
| Other features | FDS images, NSF, multiple save-state slots, USB port, ARM I/O co-processor | NESdev wiki |

The project's requirement is 512 KiB PRG, 256 KiB CHR and 8 KiB save — **well
inside** the advertised 8 MiB / 8 MiB / 256 KiB. On the advertised figures there
is no capacity concern, which is a material improvement on the M0-A position.

**Two caveats that matter:**

* The NESdev page's per-mapper support is shown in a colour matrix that does not
  survive as text, so "mapper 4 appears in the list" is weaker than "mapper 4 is
  fully supported at all capacities". The page was last edited February 2023.
* The firmware changelog records **"MMC3 support for 1MB PRG" added in
  v25.1109** (9 Nov 2025). 1 MiB exceeds what standard MMC3 can address with
  6-bit R6/R7, so this is presumably an extended-PRG variant — but it is direct
  evidence that the N8 Pro's mapper-4 implementation has had capacity work done
  on it recently. Our 512 KiB is standard and should be unaffected. **Record the
  firmware version during validation** so any result can be tied to a specific
  implementation.

### Firmware versions

From the Stone Age Gamer downloads page (read 2026-12-05):

| Version | Date | Note |
|---|---|---|
| **v25.1123** | 23 Nov 2025 | latest; mapper 44 fix |
| v25.1109 | 9 Nov 2025 | **MMC3 support for 1 MB PRG** |
| v25.0107 | 7 Jan 2025 | |
| v2.15 | 12 Oct 2023 | **the oldest version that can install `.efu` firmware directly** |
| v2.14 | 11 Jun 2022 | 204 mappers; needed to migrate saves from v2.12 or earlier |
| v2.01 | 17 Dec 2019 | NES 2.0 mapper numbers above 255 |

Installation, from the same page:

* `.efu` is the current format and installs **from the cartridge's own menu**.
* `.zip` is the legacy format: unzip and copy the `EDN8` folder to the SD card
  root. (Notes for v25.0107 say the folder is `MEGA`; the page does not explain
  the discrepancy. Follow the notes shipped with the file actually downloaded.)
* A cartridge running **below v2.15 cannot install `.efu` directly** — install
  v2.15 first, then the `.efu`.
* Saves from v2.12 or earlier may need v2.14 first to migrate to the newer
  folder structure before upgrading to v2.15.

**Obtain firmware only from the official source.** The links on the Stone Age
Gamer page point at Krikzz's releases; prefer krikzz.com directly.

### No custom mapper core is to be used

The cartridge supports per-game mapper `.rbf` files, and the assignment is
explicit: **normal execution must not depend on a custom mapper core, a modified
ROM header, or a mapper override.** The canonical ROM stays NES 2.0, mapper 4,
submapper 0, and must run on the cartridge's built-in mapper-4 implementation.

If it turns out that it does not, that is a **finding to report, not a thing to
work around** — it would mean the cartridge's mapper-4 implementation does not
cover the standard configuration, which is exactly the sort of thing the
diagnostic exists to discover.

### Verify before and during validation

Pre-flight (now **validation check 0**, before any diagnostic runs): read the
cartridge's own **ROM Info** screen and record what it reports, against these
expected values:

| Field | Expected |
|---|---|
| Mapper | **4** |
| Submapper (if shown) | **0** |
| PRG size | **512 KB** |
| CHR size | **256 KB** |
| Save RAM | **8 KB** |
| Battery | **yes / present** |
| Mapper supported | **yes** |
| Firmware / OS version | *record whatever it says* |

If the cartridge reports different values, **stop and report them**. Do not
override the mapper, and do not edit the header to make the cartridge happier —
a mismatch is data about the cartridge.

### What an EverDrive cannot establish

**Battery retention.** The N8 Pro has 256 KiB of battery RAM, but save handling
on these cartridges is mediated by the firmware and the SD card. A save that
survives a power cycle on an EverDrive demonstrates that *the save record format
survives a cold start* — which is worth knowing — but it says **nothing** about
whether a future dedicated cartridge's battery circuit works. Those are separate
questions and the validation guide keeps them separate. Conflating them is the
easiest available route to a false pass.

---

## 5. SD storage and display

| Item | Requirement |
|---|---|
| microSD card | The vendor's documented limits could not be read in this environment (both the product page and the manual were unreachable). Follow the manual shipped with the cartridge. A small, slow, name-brand card is generally safer with these devices than a large fast one. |
| **CRT television** | **Required** for validation checks 2 and 11. The interface is confined to a conservative CRT-safe area, and that constraint is unverifiable on a display that shows the full 256×240 frame. Check 11's red band is also a CRT measurement. |
| Video connection | Composite from an NES-001. The NES-101 is RF-only as shipped. |
| Camera | Required for check 11; the photograph is the evidence. |

A modern upscaler or HDMI modification is useful day to day but is **not**
acceptable as the sole validation display: it normalises the overscan behaviour
the CRT-safe layout exists to accommodate.

---

## 6. Dedicated cartridge PCB — a separate acceptance gate

**EverDrive validation and dedicated-cartridge validation are two different
gates, and passing the first does not imply the second.**

| | EverDrive gate | Dedicated cartridge gate |
|---|---|---|
| Proves the ROM boots and the diagnostics run | yes | yes |
| Proves 512 KiB PRG is addressable | on the cartridge's FPGA mapper | **on a real MMC3** |
| Proves 256 KiB CHR is addressable | on the FPGA mapper | **on a real MMC3** |
| Proves 8 KiB PRG RAM is addressable | firmware-mediated | **on the real chip** |
| Proves **battery retention** | **no** | **yes — only here** |
| Proves `$A001` write protection | no (FPGA behaviour) | **yes** |
| Proves CIC lockout compatibility | the EverDrive carries its own solution | **yes** |

### Acceptance criteria for any candidate board

| Requirement | Why |
|---|---|
| Genuine MMC3, or an equivalent that passes all three banking diagnostics | the ROM writes every documented MMC3 register |
| 512 KiB addressable PRG ROM | 64 banks; the PRG test proves all 64 are distinct |
| 256 KiB addressable CHR ROM | 256 units; the CHR test proves all 256 are distinct |
| 8 KiB PRG RAM at `$6000-$7FFF` | the destructive address test covers all of it |
| **Battery backing** | the only way retention can be established |
| Mapper-controlled mirroring via CIRAM A10 | the mirroring test writes `$A000` and verifies the aliases |
| 72-pin North American edge connector | verified: 72 pins, +5 V on pin 36, GND on pins 1 and 72 |
| `$A001` write protection | **nice to have, not required** — many mapper-4 implementations omit it |

### Candidate routes

| Route | Assessment |
|---|---|
| **An original NES-TKROM donor cartridge** | The only route that is period-correct by construction: genuine MMC3, Nintendo's battery circuit, and a region-matching CIC available from the same donor. Risks: the donor may be a 128 or 256 KiB variant rather than 512 KiB; the 1990s battery is certainly dead and must be replaced; the mask ROMs must be replaced with programmable parts. **Verify the donor's actual chip capacities, not the board name silkscreened on it.** |
| **A reproduction MMC3 board taking a harvested MMC3** | Widely sold by retro-electronics suppliers. Mapper behaviour is genuine because the mapper is genuine. Verify that the board routes the full PRG A18 and CHR A17 lines and populates a battery holder. |
| **A reproduction board with a CPLD/FPGA MMC3 clone** | Avoids needing a donor mapper but moves the mapper into something whose fidelity is unverified. If this route is taken, the three banking diagnostics are not optional — they *are* the acceptance test for the clone. |

**Suppliers could not be surveyed from this environment.**
`infiniteneslives.com` — the best-known source of NES homebrew PCBs and of the
INL Retro Programmer — returned HTTP 404 on every path attempted, as did the
NESdev reproduction-cartridge pages. **This is an unresolved research gap, not a
conclusion that no supplier exists.** It needs either a working network path or
the project owner's own browser.

The questions to put to any supplier are fixed, regardless of who they are:

1. What is the maximum PRG this board addresses?
2. What is the maximum CHR?
3. Is there a battery-backed 8 KiB PRG RAM, with the holder populated?
4. Is the mapper a harvested MMC3 or a clone? If a clone, what is it?
5. What chip packages does the board accept?

---

## 7. Memory chips

| Role | Capacity needed | Candidate part families | Notes |
|---|---|---|---|
| PRG ROM | **512 KiB** | 5 V parallel NOR flash in 32-pin DIP or PLCC — the SST39SF040 / AM29F040 class; or a 27C040 EPROM | **Flash strongly preferred.** A UV-erasable EPROM turns every build iteration into a 20-minute erase cycle. |
| CHR ROM | **256 KiB** | 5 V parallel NOR flash — SST39SF020 / AM29F020 class; or 27C020 EPROM | same reasoning |
| PRG RAM | **8 KiB** | 6264-class 8K×8 static RAM | must occupy the board's battery-backed position |
| Battery | 3 V lithium | CR2032 class, with a holder rather than solder tabs | a holder makes the inevitable replacement trivial |

Hard requirements, worth stating because getting them wrong destroys parts:

* **5 V tolerant.** The NES cartridge bus is 5 V and there is no level shifting.
* **Access time fast enough for the NES bus.** The usual guidance for NES
  cartridge ROM is **120 ns or better**. Faster parts cost the same, so there is
  no reason to be marginal.
* **Package must match the board.** Verify the board's footprint (DIP-32,
  PLCC-32, TSOP) *before* ordering chips.

### Capacity arithmetic

| | Bytes | Device |
|---|---|---|
| PRG | 524,288 | one 4 Mbit (512 KiB) device |
| CHR | 262,144 | one 2 Mbit (256 KiB) device |
| PRG RAM | 8,192 | one 64 Kbit (8 KiB) SRAM |

`m0-diagnostics.prg` and `m0-diagnostics.chr` in the release package are exactly
the bytes those two devices must contain — no header, no padding, no
transformation.

---

## 8. Cartridge lockout

Verified from the NESdev CIC lockout chip page (2026-12-05): the lock chip is in
the console and the key in the cartridge; a failed handshake makes the console
pulse `/RESET` at about 1 Hz, which is the familiar flashing screen. **The
front-loading NES has a CIC. The Famicom and the top-loading NES do not.**

| Option | Assessment |
|---|---|
| **Genuine NTSC CIC harvested from a donor** | Works on an unmodified front-loader, which is what the project mandate requires. Needs an NTSC-region part (wiki lists codes 3193 and 6113). **This is the option that satisfies "operates on an unmodified NES".** |
| Reverse-engineered CIC clone | The wiki documents a PIC-based clone of Tengen's "Rabbit" chip. Functionally equivalent; whether it is acceptable is the project owner's call, not an engineering question. |
| Charge-pump voltage attack | Boards from Camerica, Color Dreams, AVE and AGCI used a −5 V charge pump to freeze the console's CIC. Later front-loaders added protection diodes on the CIC data pins but not the reset pins. Historically effective; electrically it is an attack on the console and reliability varies by revision. |
| CIC-less, with a modified console | Cutting pin 4 of the console's CIC disables the lockout. **This conflicts with the project mandate**, which requires an unmodified NES. Acceptable for development convenience only; it must not become the shipping assumption. |

**Recommendation: plan for a genuine NTSC CIC harvested from a donor.** Develop
on a top-loader, where the question does not arise, and validate on an
unmodified front-loader with a real CIC fitted.

The EverDrive carries its own lockout solution, so EverDrive validation says
nothing about the dedicated cartridge's lockout. Separate gate.

---

## 9. Programming equipment

| Item | Purpose | Verify |
|---|---|---|
| A universal parallel-chip programmer | writing the PRG and CHR devices | that the **exact** flash part is in its supported-device list, and that it handles the chosen package |
| An in-cartridge programmer | flashing a populated board over USB without removing chips | that it supports the specific board. This is much faster to iterate with and avoids socket wear entirely. The best-known device in this class is the INL Retro Programmer, whose vendor site could not be reached from this environment. |
| Package adapters | PLCC or TSOP to DIP | only if the board is not DIP |
| Soldering equipment | temperature-controlled iron, flux, wick, desoldering tool | needed to harvest an MMC3 and a CIC from donors, and for the battery holder |
| UV eraser | only if EPROMs are used | avoidable by choosing flash |

**Unresolved: the specific programmer and its supported-chip list.** This needs
the project owner's own browser or a working network path. It does not block
EverDrive validation, only the dedicated-cartridge gate.

---

## 10. Cartridge shell

Standard 72-pin NES shell, new reproduction or from a donor. NES cartridges use a
3.8 mm security bit; reproduction shells often use standard Phillips. Label and
sleeve are cosmetic and out of scope until M8.

---

## 11. Suggested acquisition order

Each step de-risks the next.

1. **Top-loading NES, controller, CRT.** Enough to run anything.
2. **EverDrive N8 Pro (72-pin) and a microSD card.** Unblocks validation checks
   0-12. Advertised capacity comfortably exceeds the requirement.
3. **A TKROM donor cartridge.** Establishes what a genuine board of this type
   provides, and supplies an MMC3 and an NTSC CIC for step 5.
4. **Front-loading NES.** The lockout and connector test case; validation
   check 14.
5. **Dedicated board, memory chips, programmer.** Only after the diagnostics
   pass on the EverDrive, so that a failure here is unambiguously a hardware
   problem. This is the gate that closes battery retention.

---

## 12. Open questions for the project owner

Reduced from five to four; the EverDrive capacity question is answered on
advertised figures.

1. **Which firmware version is on the cartridge as shipped, and should it be
   updated before validation?** Recommendation: record the as-shipped version,
   run validation on it, and only update if something fails — so that a result
   can be tied to a specific implementation. Note that below v2.15 an `.efu`
   cannot be installed directly.
2. **Is a CIC clone acceptable, or must a harvested genuine CIC be used?**
   Affects donor sourcing.
3. **Is validation on an unmodified front-loader required for sign-off?** The
   mandate says unmodified NES, which points to the front-loader. Worth stating
   explicitly.
4. **What is the intended production quantity?** A one-off validation cartridge
   and a production run have very different answers for boards, programming and
   chip packages.

### Research gaps this document cannot close from here

| Gap | Blocked by | Needed for |
|---|---|---|
| EverDrive vendor specifications and manual | `everdrive.me` HTTP 429; `manualslib.com` DNS-blocked | microSD requirements; confirming mapper-4 capacity from the vendor rather than the wiki |
| Reproduction PCB suppliers and their board specifications | `infiniteneslives.com` 404 on every path | the dedicated-cartridge gate |
| Programmer models and supported-chip lists | same | the dedicated-cartridge gate |

None of these blocks EverDrive validation, which is the next gate.
