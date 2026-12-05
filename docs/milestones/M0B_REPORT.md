# M0-B preparation handoff

Milestone: **M0-B — pre-validation preparation**
Status: **the physical validation package is ready for the project owner**
Date: 2026-12-05

M0 is **not** complete. M0-B is **not** complete. The hardware architecture is
**not** locked. M1 is **not** authorised. No physical test is marked passed.

---

## 0. What to do with this

If you have a cartridge in your hand, start with **`release/QUICK_START.md`** —
ten minutes to a running ROM, and the two tests that answer the biggest question.
Everything else here is background.

The package is `release/`. Copy the whole directory. You will not need a
compiler, this repository, or anything from the engineering environment.

---

## 1. Pre-validation defect review

Full detail: **`docs/milestones/M0B_DEFECT_REVIEW.md`**

All six open M0-A defects and all twelve unverified assumptions were reviewed
against one question: *could this make the owner's physical results wrong, or
stop them finishing?* Anything that could was fixed.

| | Count |
|---|---|
| M0-A defects reviewed | 6 |
| New defects found during the review | **2** |
| **Fixed** | **3** |
| Kept as documented behaviour, by design | 4 |
| Accepted with a documented workaround | 1 |

### The three fixes

**D1 — include-file dependencies were not tracked.** Editing `src/engine.inc`
did not rebuild the modules that include it, so `make build` could link stale
object files. A ROM built that way is not the ROM its sources describe, and
nothing would say so. **This silently invalidates every hardware result**, which
is why it was upgraded from medium to high and fixed first. Now handled by
`ca65 --create-full-dep`; verified by touching `engine.inc` and watching all 26
modules reassemble. Determinism unaffected.

**D7 — PRG NVRAM was left writable from boot (found in this review).** `mmc3_init`
wrote `$A001 = $80` and nothing restored protection until the save screen was
visited, so the cartridge's save memory was writable for the whole session.
Nothing was actually writing it — there is a test for that — but a stray write
would destroy the record that check 13 depends on, and **a save lost to a stray
write looks exactly like a dead battery.** That is a hardware fault report for a
fault that does not exist. Boot now writes `$A001 = $C0`; only the save paths
lift the protection and each restores it.

**D8 — `$2007` reads were safe from DMC corruption only by accident (found in
this review).** NESdev records that a DMC DMA collision with a `$2007` read
causes **three extra reads** on the 2A03. The CHR and mirroring tests both read
`$2007`. They were safe, because `diag_screen_begin` silences the APU — but
nothing checked it. A future screen that played audio and then read `$2007`
would get corrupted data and **report false CHR failures on a good cartridge**.
Now an asserted invariant, enforced by two tests and recorded in `CLAUDE.md`.

### One documentation error, worth calling out on its own

The predicted vblank-overrun band in check 11 was documented as **"roughly 50-80
television lines"**. That came from dividing the overrun by cycles per *dot*
instead of per scanline. **The correct figure is about 15 lines.**

Left uncorrected, the owner would have looked for a band five times too large,
found a thin one, and could reasonably have reported a genuine pass as a
failure — or worse, reported the ROM as broken. Corrected in three documents.

### Changes to the diagnostic ROM, disclosed in full

| Change | Effect on the ROM image |
|---|---|
| Boot write-protects PRG NVRAM (`$A001 = $C0` instead of `$80`) | one immediate operand |
| Include-dependency tracking | **none** — build system only |

**No diagnostic screen, test procedure, expected value or pass/fail condition
changed.** All fourteen original validation checks are preserved as written, plus
the new check 0. Everything else in this milestone is documentation, tests, or
emulator instrumentation.

---

## 2. Timing audit

Full detail: **`docs/architecture/TIMING_AUDIT.md`**. Reproduce with `make timing`.

**Conclusion: the budget holds with margin. No change to the timing architecture
is needed.**

| | Cycles | % of the 2,273-cycle vblank |
|---|---|---|
| M0-A reported worst case (stress test) | 1,917 | 84% |
| + DMC DMA at its fastest NTSC rate, **measured** | 1,941 | 85% |
| + worst-case interrupt-entry latency, analytic | **1,947** | **86%** |
| **Remaining margin** | **326** | 14% |

326 cycles is **21 queued VRAM bytes, or 2.9 scanlines**. That is the figure to
design against, and it is not generous.

Every term the assignment named is accounted for individually in the audit:
interrupt-entry latency (+6, analytic — the longest documented instruction is 7
cycles), register preservation (13), branch and page-crossing penalties (counted;
no indexed read in the handler crosses a page because the queue and OAM buffer
are page-aligned), OAM DMA alignment (514 worst case), DMC DMA (3-4 cycles per
fetch, +2 inside an OAM DMA, ≤24 per vblank), the queue (15 cycles/byte + ~40 per
command), scroll and address restoration (25), audio and controller polling (both
**outside** the critical window, by design), instrumentation (8 enabled / 5
disabled), and worst-case mapper interaction (**zero** — the NMI handler writes no
mapper register, by contract).

### Two gaps found and closed

**The VRAM byte budget was unenforced.** `Q_BUDGET_BYTES = 96` was documented and
respected, but nothing checked it — and **the queue's own 256-byte size does not
protect the budget**: one 250-byte command would cost ~3,800 cycles of flush,
about 170% of the entire vblank window. The emulator now counts `$2007` writes
inside the NMI, and a test asserts the budget per screen. Worst screen: stress
at 56 bytes (58% of budget).

**The emulator did not model DMC DMA at all.** M0-A's figures were measured with
no cycle stealing, and said so. A model now exists, with its approximations
stated and tested rather than implied.

### Does the timing diagnostic detect real failures?

| | Answer |
|---|---|
| Frame deadline | **Yes**, demonstrated by fault injection: stealing enough CPU time moves `missed_count` from 0 to 20 over 90 frames. A counter that could not be made to move would be worthless, so this is tested. |
| Relative headroom | **Yes.** `idle_min` is a software counter but a *calibrated* one — the spin loop costs a fixed 14 cycles per iteration. |
| **Vblank overrun** | **No, and this is a real limitation.** The ROM cannot detect from software that its PPU writes ran past vblank; nothing readable changes, and `missed_count` measures a different deadline. There is now a test pinning this down: at the overloaded setting the handler demonstrably overruns by 1,655 cycles while `missed_count` stays at zero. |

The mitigation for the last row is the red-emphasis band, whose depth in
scanlines *is* the overrun. It is the only hardware-truthful timing instrument
this project has, which is why check 11's photograph matters more than any other
single piece of evidence.

### Timing assumptions needing physical verification

Seven, listed as T1-T7 in the audit. The two most interesting:

* **T5** — the handler only ever *writes* `$2007`, and a failed DMA halt on a
  write cycle retries rather than repeating, so writes should be safe from the
  collision that corrupts reads. That is reasoning from documentation, not
  observation.
* **T6** — NESdev documents the controller re-read mitigation but **specifies no
  attempt count**. The four-attempt bound is this project's engineering choice.
  The guide now asks the owner to work the controller *while the combined audio
  test is playing*, which is the only way to exercise it.

---

## 3. Independent emulator investigation

Full detail: **`docs/hardware/EMULATOR_ENVIRONMENT.md`**

**M0-A blocker B2 is resolved. Mesen 2.1.1 now runs headlessly and reproducibly
in a container, and verifies the ROM independently.**

```sh
make mesen-verify      # headless verification; result in the exit code
make mesen-capture     # boot and capture the screen to a PNG
```

Pinned: `ubuntu:22.04` (glibc 2.35) + Mesen 2.1.1, archive sha256
`7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9`. The archive
is fetched once on the host and its hash verified at build time, so the image
needs no network; every run uses `--network none`.

### Result: all checks pass

Mesen's own NES 2.0 header parse — an independent reading of every field the
hardware contract declares:

```
[iNes] NES 2.0 file: Yes        [iNes] CHR RAM: 0 KB
[iNes] Mapper: 4 Sub: 0         [iNes] Work RAM: 0 KB
[iNes] PRG ROM: 512 KB          [iNes] Save RAM: 8 KB
[iNes] CHR ROM: 256 KB          [iNes] Battery: Yes
```

and, driven by Lua: boots and draws the menu (read back from Mesen's nametable);
rendering and the vblank NMI enabled; PPU palette memory correct; **execution
observed at the NMI handler via an exec breakpoint**; **PRG bank test 128 pass /
0 fail**; **CHR bank test 1,152 pass / 0 fail**; mirroring 4 of 4.

### Four problems had to be solved, and three gave no error message

Recorded because anyone automating Mesen will hit them:

1. **glibc** — the original blocker. Solved by the container. The only one that
   said what was wrong.
2. **No GL driver under Xvfb** — Mesen started, made 21 threads, and sat at 2%
   CPU forever. Solved with Mesa's software rasteriser.
3. **A modal first-run configuration wizard** — blocks `--testRunner`
   indefinitely with no output at all. **Found only by capturing the virtual
   display and looking at the dialog.** Solved by seeding a minimal settings
   file.
4. **The Lua sandbox** — no `io` library, `dofile` cannot read from disk, and
   `emu.log` does not reach stdout even with `--enableStdout`. The only channel
   out is the process exit code, so every check reports through `emu.stop()` and
   the wrapper decodes the codes. Symbol addresses are injected as a generated
   prelude, so nothing about the ROM's layout is hard-coded in Lua.

The Lua API's enum values and state-table shape are undocumented;
`emu.memType.nesMemory`, `emu.memType.nesPpuMemory` and the exec callback type
were all identified by experiment.

### One limitation, deliberately not pursued

**Per-screen screenshot capture is not automated.** `--testRunner` drives input
but does not render (verified: a capture is uniformly black); GUI mode renders
but needs keyboard input, and Mesen's bindings are opaque integer key codes
assigned at runtime, with Select unbound. Rather than reverse-engineer an
undocumented key table:

* the main menu *is* captured by `make mesen-capture`;
* screen *content* is already verified — by Mesen reading the nametable, and in
  far more detail by this project's emulator, which decodes every screen to text;
* per-screen captures are a trivial interactive operation on desktop Mesen, and
  §7 of the environment document gives the owner that procedure.

This is a deliberate stop. The verification value is obtained.

---

## 4. Review of the jsnes discrepancy

Full detail: **`docs/hardware/JSNES_DISCREPANCY.md`**

**The ROM is correct and jsnes 3.1.0 is inaccurate. Nothing in the ROM changed.**

| | CHR bank test |
|---|---|
| `tools/nesemu` (this project) | 1,152 pass / 0 fail |
| **Mesen 2.1.1** | **1,152 pass / 0 fail** |
| jsnes 3.1.0 | 1,024 pass / **128 fail** |

The 128 failures are exactly the alignment checks that write an **odd** value to
CHR register R0 and assert the mapping does not move. NESdev MMC3 states it in
two places: *"R0 and R1 ignore the bottom bit"*, and *"2 KiB banks can only
select even numbered CHR banks. (The lowest bit is ignored.)"*

jsnes's `src/mappers/mapper4.js` calls `load1kVromBank(arg, ...)` and
`load1kVromBank(arg + 1, ...)` with `arg` **unmasked** — there is no `& 0xFE`
anywhere in the file. The document quotes the code, gives the register-level
expected versus observed table, and includes a reduced reproduction that does not
need the diagnostic ROM.

As instructed: the diagnostic was not weakened, and jsnes was not patched. It is
installed from npm and read, not modified. The cross-check records this as a
known, explained difference and still fails on anything else.

Mesen independently confirming the rule is what moved assumption A7 from open to
substantially closed. Physical check 7 settles it finally.

---

## 5. Updated procurement recommendations

Full detail: **`docs/hardware/PROCUREMENT.md`**

### EverDrive N8 Pro — documented, not physically verified

| Capability | Advertised | Our requirement |
|---|---|---|
| PRG storage | 8 MiB | 512 KiB |
| CHR storage | 8 MiB | 256 KiB |
| Battery RAM | 256 KiB | 8 KiB |
| Mapper 4 (MMC3) | in the supported list | required |
| NES 2.0 | supported; mapper numbers >255 since OS v2.01 | required |

**On the advertised figures there is no capacity concern** — a material
improvement on the M0-A position, where this was the leading open question.

Two caveats kept visible: the wiki's per-mapper support is a colour matrix that
does not survive as text, so "mapper 4 is listed" is weaker than "fully supported
at all capacities"; and the firmware changelog records *"MMC3 support for 1MB
PRG"* added in **v25.1109** (Nov 2025), which is evidence that the mapper-4
implementation has had recent capacity work. Our 512 KiB is standard and should
be unaffected — **and the firmware version is to be recorded during validation**
so any result ties to a specific implementation.

Firmware versions, installation formats and the **v2.15 `.efu` prerequisite** are
tabulated. No custom mapper core, header edit or mapper override is to be used:
if the ROM only runs with one, that is a finding, not a workaround.

### Dedicated cartridge sourcing — a separate acceptance gate

The report now states plainly what each gate can and cannot prove. The EverDrive
gate cannot establish battery retention, `$A001` write protection, or CIC
lockout compatibility; only a dedicated board can.

Board identification is settled: the contract is exactly **NES-TKROM** at maximum
capacity. The full comparison table shows why no neighbour substitutes — TLROM
has no save RAM, TSROM no battery, TKSROM and TLSROM are **mapper 118 with CHR
capped at 128 KiB**, TQROM is mapper 119 with mixed CHR ROM/RAM. *"MMC3-compatible"
is not an acceptance criterion.*

Chip-level requirements are specified: one 4 Mbit 5 V parallel NOR flash for PRG,
one 2 Mbit for CHR, a 6264-class 8K×8 SRAM in the battery-backed position, **120 ns
or better**, package matched to the board before ordering.

**Three research gaps, recorded rather than papered over.** The EverDrive vendor
page returned HTTP 429 on repeated attempts; `manualslib.com` is DNS-blocked by
the corporate resolver; and **every `infiniteneslives.com` path returned 404** —
which is the best-known source of NES homebrew PCBs and of the in-cartridge
programmer. Those three gaps block the dedicated-cartridge gate, not the
EverDrive gate, and need either a working network path or the owner's own
browser. **Nothing was inferred to fill them.**

Nothing has been purchased, ordered or financially committed.

---

## 6. The physical validation package

`release/` — copy the whole directory.

| File | What it is |
|---|---|
| `m0-diagnostics.nes` | the ROM; the only file that goes on the SD card |
| `m0-diagnostics.prg` | raw program-ROM data for a dedicated cartridge |
| `m0-diagnostics.chr` | raw character-ROM data |
| `m0-diagnostics-manifest.json` | what is in the ROM and how it was built |
| `SHA256SUMS.txt` | checksums, `shasum -a 256 -c` compatible |
| `QUICK_START.md` | ten minutes to a running ROM |
| `PHYSICAL_VALIDATION.md` | the full fifteen-check procedure |
| `RESULTS_TEMPLATE.md` | fill in and return |
| `KNOWN_ISSUES.md` | things that look like faults and are not |

`tools/make_release.py` refuses to package a ROM that is not exactly **786,448
bytes**, re-verifies every copy against the build, and warns when the build came
from a dirty tree. `release/` is committed deliberately so the owner can obtain
it without a toolchain.

---

## 7. Quick Start

`release/QUICK_START.md`. Checksum the files; get official Krikzz firmware (note
the v2.15 prerequisite); prepare the card per the manual *in the box*, since the
vendor's page could not be read from here; copy the ROM; **check the cartridge's
own ROM Info screen before launching**; run it; then the two tests that answer
the biggest question — PRG bank test expecting `00128 / 00000`, and CHR bank test
expecting `01152 / 00000`.

It names the three results we most want, and ends with: *write down what you see,
not what this document says you should see.*

---

## 8. Comprehensive physical test instructions

`release/PHYSICAL_VALIDATION.md` — now **fifteen** checks. All fourteen original
checks are preserved; the changes are additions and two corrections.

**New check 0 — what the cartridge thinks the ROM is.** Read the EverDrive's own
ROM Info screen and compare against expected values *before* running any
diagnostic, with the expected table and an explicit instruction **not** to
override the mapper, install a custom mapper core, or edit the ROM. A mismatch is
information about the cartridge; overriding it would hide the one thing the check
exists to find. Without this, a cartridge limitation would surface later as an
apparent ROM or console fault.

**Check 9d now distinguishes all five kinds of restart** — console RESET,
restarting the ROM, out to the cartridge menu and back, another ROM and back, and
a full power-off. They prove different things and a single verdict loses that; the
guide says what a failure of each one means. It also documents that an EverDrive
stores saves on the microSD card, that **9d-5 passing is not battery evidence**,
and the EverDrive-specific caution that some cartridges write the save on exit to
the menu rather than continuously.

**Check 12 is now a 30-minute integrated stress test**, with start and end
counters recorded, **controller interaction during the run as part of the test**
(the workload polls the controller every frame, so an untouched controller leaves
that path half exercised), the expected `ITERATIONS` wrap roughly every 18
minutes, and an explicit list of what is *not* a failure.

**Check 13 must be recorded NOT APPLICABLE on a flash cartridge**, not passed. An
EverDrive would "pass" it on SD-card evidence, and writing PASS there would be the
easiest available route to declaring the save system validated when it has not
been.

**New evidence-collection section** — what to photograph and why, per check,
asking for images only where they prove something, plus how to photograph a CRT.
The five images that matter: ROM Info, the main menu, both bank-test result
screens, and **the red band at maximum load**.

**Two corrections:** the band prediction (50-80 lines → ~15 lines), and check 2's
dependency is on checks 2 and 11 rather than 2 and 4.

Eleven troubleshooting entries keyed to observable symptoms are unchanged, and
still lead with the dirty cartridge connector, which is the most common NES fault
by a wide margin.

---

## 9. Automated regression verification

Full clean rebuild, full suite, and both independent emulators, at commit
`366854fd` on a clean tree.

### Test totals

| Class | M0-A | **M0-B** | Change |
|---|---|---|---|
| `Host*` — built artifacts | 59 | 59 | — |
| `Tool*` — the verification emulator | 36 | **42** | +6 (DMC DMA model) |
| `Emulated*` — the ROM under a hardware model | 82 | **89** | +7 |
| **Total** | **177** | **190** | **+13** |
| Independent: Mesen 2.1.1 | — | **8 checks, all pass** | new |
| Independent: jsnes 3.1.0 | 2 checks | 2 checks | 1 known difference |

**190 of 190 pass. No previously passing test regressed.**

The seven new emulated tests: the VRAM byte budget per screen; worst-case load
with DMC DMA inside the vblank budget; the timing diagnostic detecting a real
failure; vblank overrun *not* being programmatically detectable; `$2007` never
read with the DMC enabled (two tests); and NVRAM write-protected from boot.

### Changes to the measured figures

| | M0-A | M0-B | Change |
|---|---|---|---|
| Zero page used | 57 bytes | 57 | — |
| Working memory used | 179 bytes | 179 | — |
| **Total internal RAM used** | **1,004 / 2,048** | **1,004 / 2,048** | — |
| Compiler stack and runtime | 0 | 0 | — |
| PRG linked | 13,128 (2.50%) | 13,128 (2.50%) | — |
| Bank 62 (diagnostic) | 6,666 / 8,192 | 6,666 / 8,192 | — |
| Bank 63 (runtime) | 5,308 / 8,192 | 5,308 / 8,192 | — |
| CHR | 100% populated | 100% | — |
| **Worst-case vblank-critical** | **1,917 (84%)** | **1,947 (86%)** | **+30, fully charged** |
| **Remaining timing margin** | 356 (not then charged) | **326 cycles (14%)** | — |
| Worst VRAM bytes per frame | not measured | **56 of 96** | newly measured |

The only ROM change was one immediate operand, so RAM and ROM utilisation are
unchanged. The vblank figure rose because more terms are now charged, not because
the handler got slower.

### Reproducibility

Independent clean rebuild: **byte-identical** for `.nes`, `.prg` and `.chr`.

---

## 10. Artifact hashes

Built from commit **`366854fd`**, build identifier **`366854FD`**, clean tree.
Reproduce with `make clean && make release-package`.

| Artifact | Bytes | SHA-256 |
|---|---|---|
| `release/m0-diagnostics.nes` | 786,448 | `2674ef9369f2ba92950aca22c63828b9dd0825d736e3d3713393b1234fe2780b` |
| `release/m0-diagnostics.prg` | 524,288 | `62588a8a7b8e148df50a6c40648db6b632d0f53956387e2d01cc4b95d5a1c4c2` |
| `release/m0-diagnostics.chr` | 262,144 | `f624711ebe080d3e6d8e77a5df57f2396d582fb1ea19e6a1c1cc4aaefaef89b1` |
| `release/m0-diagnostics-manifest.json` | 14,739 | `5960d2831de471a8cf414845207238d16025da816e4d91f67335bca7278c222c` |
| `release/QUICK_START.md` | 6,857 | `eb3fbca2c5e51ca5c8b4ab2ce219f2e82876fd336f24e82fc96c7d860e87b945` |
| `release/PHYSICAL_VALIDATION.md` | 40,818 | `d7b8c6d6f53faa26d1407438e61f995c7b84c1bdd9754994024da8a8b8e97ee7` |
| `release/RESULTS_TEMPLATE.md` | 9,974 | `0322e6842e9fc4e686f3fa25d6438999f8fa9db7496cb0740f4edcb034fb1c72` |
| `release/KNOWN_ISSUES.md` | 6,950 | `4650c9d8af46dc64244398c1dfcc75a0717ad6c63c5c21b28df1f655c8f6d895` |
| `release/SHA256SUMS.txt` | 688 | `99f7685536d10a3db854262af6d5235ebadaca326fb57996ef1ec68a57b875ce` |

The CHR image is **unchanged from M0-A** — the one ROM change was in PRG.

Note on the build identifier: a ROM carries the hash of the commit it was built
*from*, so the identifier on the menu is `366854FD`. The commit that records
these hashes follows and changes no source, so an image built from it differs
only in that eight-character string.

---

## 11. Git commit identifiers

All work is committed locally. **I have not pushed anything.** The remote
`origin` (`github.com/uestraven/jrpg-engine`) was added on request and
`refs/remotes/origin/main` exists at the M0-A head `9b88e30`, pushed by the
project owner outside this session.

| Commit | Summary |
|---|---|
| `c293022` | containerised Mesen 2 independent verification |
| `87f2fda` | timing audit, defect review, and two fixes |
| `8aec230` | physical validation package, quick start, procurement update |
| `366854f` | point M0-A's defect list forward, refresh README and CLAUDE.md |

| `60ba0c8` | handoff report and the final release package |

M0-A commits `60d0e83`, `4c12c6a`, `f48d489`, `4cdd673`, `90deca3`, `f7d4270`,
`d115e41`, `9b88e30` are unchanged.

Artifact hashes in §10 are from a clean-tree build at `366854fd`. The commit
that records them, `60ba0c8`, changes no source.

---

## 12. Remaining blockers

### B1 — Physical validation has not been performed (blocking)

Unchanged in substance, and now fully prepared for. No cartridge or console has
been tested. Assumptions A1-A6 remain open and between them cover whether the
hardware contract is achievable at all.

**Needed:** the owner works through `release/QUICK_START.md` and then
`PHYSICAL_VALIDATION.md`, and returns `RESULTS_TEMPLATE.md` with the five
photographs. Checks 0-12 need a console, a controller, a CRT and an EverDrive.
Checks 13 and 14 need a dedicated board and an unmodified front-loader
respectively, and can follow.

**~~B2 — Emulator tooling~~ — RESOLVED.** Mesen 2 runs in a container and
verifies the ROM independently. Per-screen screenshot automation is the one
remaining limitation and is documented with a desktop procedure.

### B3 — Flash cartridge capability: downgraded from blocker to open question

The EverDrive's advertised capacity comfortably exceeds the requirement, so this
no longer blocks acquisition. What remains is a **verification step, not a
blocker**: validation check 0 has the owner read the cartridge's own ROM Info
screen and record what it says before trusting it.

### B4 — Dedicated cartridge sourcing is blocked by network access (new, not blocking B1)

`infiniteneslives.com` returned 404 on every path, so reproduction PCB suppliers
and the in-cartridge programmer could not be surveyed. The board *requirements*
are fully specified and board *identification* is settled (TKROM-equivalent); what
is missing is who sells one and which programmer handles the chips.

This blocks the dedicated-cartridge gate — and therefore battery retention
(check 13) and lockout compatibility (check 14) — but **not** EverDrive
validation, which is the next gate. Needs a working network path or the owner's
own browser.

---

## 13. Readiness recommendation

**The physical validation package is ready. Hand it over.**

Everything the assignment asked for in a pre-validation window is done: the
defect review found and fixed three things that could have corrupted the
campaign's results, the timing budget survives every term being charged with 14%
margin, independent emulator verification is working and agrees, the jsnes
discrepancy is adjudicated with the ROM vindicated, and the package is
self-contained and hash-verified.

**Three things are worth saying plainly.**

**First, the most valuable fixes were the ones that would have produced false
hardware verdicts, not crashes.** A stale object file, a save lost to a stray
write that looks like a dead battery, a corrupted `$2007` read that makes a good
cartridge report CHR failures, and a band prediction five times too large — none
of those would have stopped the owner finishing. All four would have produced
confident, wrong conclusions about hardware. That is the failure mode a
pre-validation review exists to catch, and it is why the review was run against
"could this make the results wrong" rather than "does this crash".

**Second, two emulators agreeing is not hardware, and the project says so
everywhere.** Mesen's agreement on 1,152 CHR checks is genuinely good evidence,
and it settled a real disagreement — but Mesen and `tools/nesemu` are both
software, and the one measurement that cannot be faked in software is the red
band in check 11. If that photograph comes back looking nothing like 15
scanlines, the timing budget every later milestone is designed against is wrong,
and it is much cheaper to learn that now.

**Third, do not start M1, and do not lock the architecture.** Both are explicitly
out of scope, and both would be premature for the same reason: the memory,
banking and timing contracts still rest on software-only evidence. The next
decision point is the returned results table.

### Recommended order

1. **Hand over `release/`.** Nothing else is needed to begin.
2. **Owner runs checks 0-12** on a top-loader with an EverDrive and a CRT.
   Roughly an hour plus 30 minutes of mostly unattended stress test.
3. **Review the returned results** before any further engineering. If the bank
   tests pass, the configuration is viable on that cartridge; if the band
   photograph matches, the timing budget is sound.
4. **Then** resolve B4 and source a dedicated board, which closes battery
   retention and lockout — the two gates an EverDrive cannot.
5. Only after that does locking the hardware architecture make sense.

### Carried forward for later milestones

* **326 cycles of margin is 21 VRAM bytes per frame.** A production frame that
  wants more throughput has to buy it — skip OAM DMA on frames with no sprite
  movement (514 cycles), or split large updates. Treat it as a design constraint
  from the start, not a tuning exercise later.
* **16 KiB of fixed-bank space is the scarcest resource in the memory contract**,
  and the M0 diagnostic already uses about 12 KiB of it. A fixed-bank policy is
  needed before the engine grows.
* **Keep the diagnostic ROM building and passing.** It is the only thing that
  will say when a change breaks the hardware contract, and it is far cheaper to
  maintain continuously than to resurrect.
* **The red band should survive into the production engine** as a debug build
  option. It is the only hardware-truthful timing instrument available.
