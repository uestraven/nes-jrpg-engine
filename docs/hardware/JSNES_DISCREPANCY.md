# jsnes MMC3 discrepancy: the ignored low bit of R0 and R1

The independent emulator cross-check (`make crosscheck`) found a real
behavioural disagreement about the MMC3. It has been adjudicated against the
published specification and against a second independent emulator.

**Finding: the diagnostic ROM is correct and jsnes 3.1.0 is inaccurate. The ROM
is not being changed.**

| | CHR bank test result |
|---|---|
| `tools/nesemu` (this project) | 1,152 pass / 0 fail |
| **Mesen 2.1.1** (independent, accuracy-focused) | **1,152 pass / 0 fail** |
| jsnes 3.1.0 (independent) | 1,024 pass / **128 fail** |

The 128 failures are exactly the 128 checks in CHR test phase 2 that exercise
the alignment rule. Mesen agreeing with this project, against jsnes, is what
settles it.

## 1. Tested versions

| Item | Version | Provenance |
|---|---|---|
| jsnes | **3.1.0** | npm `jsnes@3.1.0` from `registry.npmjs.org`, installed 2026-12-05 |
| Mesen | **2.1.1** | `Mesen_2.1.1_Linux_x64.zip`, sha256 `7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9` |
| Diagnostic ROM | build `F7D4270B` onwards | 786,448 bytes, NES 2.0, mapper 4 |

jsnes is installed out of tree and is not a build or test dependency.

## 2. Expected register behaviour

NESdev *MMC3*, read 2026-12-05, on the bank data register `$8001`:

> R6 and R7 ignore the top two bits. **R0 and R1 ignore the bottom bit.**

and on the CHR layout:

> **2 KiB banks can only select even numbered CHR banks. (The lowest bit is
> ignored.)**

So for the 2 KiB window driven by R0 at PPU `$0000-$07FF`, writing an **odd**
value `U` must produce exactly the same mapping as writing `U - 1`:

| R0 value written | PPU `$0000-$03FF` | PPU `$0400-$07FF` |
|---|---|---|
| `U` (even) | unit `U` | unit `U + 1` |
| `U + 1` (odd) | unit `U` | unit `U + 1` |

The mapping must not move. That is the rule, and it is the rule the ROM tests.

## 3. Observed behaviour in jsnes 3.1.0

`node_modules/jsnes/src/mappers/mapper4.js`, `executeCommand`:

```js
  executeCommand(cmd, arg) {
    switch (cmd) {
      case Mapper4.CMD_SEL_2_1K_VROM_0000:
        // Select 2 1KB VROM pages at 0x0000:
        if (this.chrAddressSelect === 0) {
          this.load1kVromBank(arg, 0x0000);
          this.load1kVromBank(arg + 1, 0x0400);
        } else {
          this.load1kVromBank(arg, 0x1000);
          this.load1kVromBank(arg + 1, 0x1400);
        }
        break;

      case Mapper4.CMD_SEL_2_1K_VROM_0800:
        // Select 2 1KB VROM pages at 0x0800:
        if (this.chrAddressSelect === 0) {
          this.load1kVromBank(arg, 0x0800);
          this.load1kVromBank(arg + 1, 0x0c00);
        } else {
          this.load1kVromBank(arg, 0x1800);
          this.load1kVromBank(arg + 1, 0x1c00);
        }
        break;
```

`arg` is the value written to `$8001`, used **unmasked**. There is no `arg & 0xFE`
anywhere in the file. So for an odd `U`:

| R0 value written | jsnes `$0000-$03FF` | jsnes `$0400-$07FF` | Hardware |
|---|---|---|---|
| `U` (even) | unit `U` | unit `U + 1` | same — agrees |
| `U + 1` (odd) | unit `U + 1` | unit `U + 2` | **should be `U` and `U + 1`** |

The mapping moves by one unit, which the hardware does not do. The same omission
applies to R1 at `$0800-$0FFF`, and to both in CHR mode 1.

## 4. Minimal reproduction

### 4.1 Through the diagnostic ROM

```sh
make build
mkdir -p /tmp/jsnes-check && cd /tmp/jsnes-check
npm --registry=https://registry.npmjs.org install jsnes@3.1.0
cd -
make crosscheck
```

Expected output:

```
jsnes PRG bank test: pass=128 fail=0 state=2
jsnes CHR bank test: pass=1024 fail=128 state=2
CHR bank test: known difference -- jsnes does not implement the ignored low bit
of the 2 KiB CHR registers, so the 128 alignment checks fail under it. Per
NESdev MMC3 the ROM is correct.
RESULT OK: cross-check complete, no unexplained differences
```

`tools/crosscheck/jsnes_crosscheck.mjs` treats this one difference as known and
explained, and fails on any other, so the cross-check still has teeth.

### 4.2 Against Mesen, for comparison

```sh
tools/container/mesen.sh verify
```

Reports `CHR bank test : 1152 pass / 0 fail` — Mesen implements the rule.

### 4.3 Reduced test, independent of this ROM

The arithmetic alone demonstrates it, without needing the diagnostic:

```js
// jsnes 3.1.0, mapper 4, CHR mode 0.
// Write R0 = 9 (odd). Hardware maps units 8 and 9 to PPU $0000 and $0400.
nes.mmap.executeCommand(Mapper4.CMD_SEL_2_1K_VROM_0000, 9);
// jsnes calls load1kVromBank(9, 0x0000) and load1kVromBank(10, 0x0400),
// i.e. units 9 and 10. Hardware would map units 8 and 9.
```

The ROM detects this because every CHR unit carries a distinct signature tile,
so "unit 9 where unit 8 should be" is observable rather than invisible.

## 5. What the ROM does, and why it is not changing

CHR test phase 2, in `src/diagnostics/chrbank.s`, for each even unit `U`:

1. write `R0 = U`, verify the signature at PPU `$03F0` is unit `U`;
2. verify the signature at PPU `$07F0` is unit `U + 1`;
3. **write `R0 = U | 1` and verify `$03F0` is still unit `U`.**

Step 3 is the alignment check, 128 of them, and it is the one jsnes fails.

The assignment's instruction is explicit and correct: *do not weaken the ROM
diagnostic to satisfy jsnes, and do not modify third-party emulator source as a
substitute for independent verification.* Neither has been done:

* The ROM is unchanged. Step 3 stays.
* jsnes is unmodified. It is installed from npm and read, not patched.
* The cross-check records the difference as known rather than hiding it, and
  still fails on anything else.

Weakening step 3 would remove the only check that can detect a cartridge whose
2 KiB CHR windows are mis-wired — a real hardware fault class, on a real board,
for the sake of one emulator's omission.

## 6. Status of the assumption

M0-A listed this as unverified assumption **A7**. It is now:

* **documented** — NESdev states the rule in two places;
* **confirmed by an independent accuracy-focused emulator** — Mesen 2.1.1;
* **contradicted by one independent emulator** — jsnes 3.1.0, whose source shows
  why;
* **not yet physically verified.**

Physical validation check 7 settles it finally. If a real MMC3 cartridge passes
all 1,152 CHR checks, the rule is confirmed on silicon and A7 closes.

## 7. Should this be reported upstream?

Probably, and that is the project owner's call rather than an engineering
decision made here. The finding is specific and actionable: `mapper4.js` needs
`arg & 0xFE` for the two 2 KiB commands. This document is written so it can be
handed over as-is. Nothing in this project depends on the outcome.
