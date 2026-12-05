# Pre-validation defect review (M0-B)

Reviews every open defect and every unverified assumption recorded in
`docs/milestones/M0A_REPORT.md` against one question: **could this make the
project owner's physical test results wrong, or stop them completing the
procedure?**

Anything that could was fixed. Nothing that could has been deferred.

**Summary: 3 fixed, 5 kept as documented behaviour, 1 accepted with a
workaround.** Two of the three fixes are defects found during this review rather
than carried over from M0-A.

| | Count |
|---|---|
| Defects carried over from M0-A | 6 |
| Defects found during this review | 2 |
| Fixed | 3 |
| Kept as documented behaviour, by design | 4 |
| Accepted with a documented workaround | 1 |
| Unverified assumptions reviewed | 12 (+7 timing, in `TIMING_AUDIT.md` §6) |

---

## Part 1 — Defects

### D1 — Include-file dependencies were not tracked — **FIXED**

**Description.** The Makefile listed only `.s` files as prerequisites. Editing
`src/engine.inc` or `src/hardware/nes.inc` did not rebuild the modules that
include them, so `make build` could link stale object files.

**Severity: high.** Upgraded from the "medium" recorded in M0-A once judged
against hardware validation rather than developer convenience.

**Impact on original hardware.** A ROM built from a stale object file is not the
ROM the sources describe. On hardware it could do anything — wrong banking,
wrong RAM layout, a diagnostic that reports a pass it did not perform.

**Can it invalidate physical test results? YES, silently.** This is the worst
kind of defect for a validation campaign: the artifact and the sources disagree
and nothing says so. Every result obtained from such a ROM would be
untrustworthy, and the owner would have no way to tell.

**Reproduction.**
```sh
make build
touch src/engine.inc
make build          # before the fix: nothing was reassembled
```

**Disposition: fixed.** `ca65 --create-full-dep` now emits the include graph per
module and the Makefile `-include`s the resulting `.d` files. Verified: touching
`src/engine.inc` reassembles all 26 modules. Determinism is unaffected —
independent clean builds remain byte-identical.

---

### D2 — `make -j` untested — **ACCEPTED, with a workaround**

**Description.** The generators are not written to be safe against each other
when run concurrently.

**Severity: low.**

**Impact on original hardware.** A corrupted generated file would normally fail
the build or fail `make validate`. The realistic bad case is a torn
`build/generated/chr.bin` producing a ROM whose CHR does not match what the
tests expect — which the CHR signature tests would catch on the host, before
anything reached a cartridge.

**Can it invalidate physical test results?** Only if someone used `make -j`,
ignored a validation failure, and flashed the result. The release package is
built serially and its hashes are recorded, so the artifact the owner receives
cannot be affected.

**Reproduction.** `make clean && make -j8 build` — outcome unverified.

**Disposition: accepted.** Documented in `BUILD_SYSTEM.md`; the release
procedure is serial. Making the generators concurrency-safe is a convenience
improvement, not a correctness one, and does not belong in a pre-validation
change window.

---

### D3 — The CHR sweep blanks the screen for about half a second — **BY DESIGN**

**Description.** PPU pattern reads through `$2007` are only valid with rendering
disabled, so the 1,152-check sweep runs in forced blank.

**Severity: not a defect.**

**Impact on original hardware.** A black screen for roughly half a second.

**Can it invalidate physical test results?** Only by being mistaken for a crash.
The validation guide states it explicitly ("the screen goes black for about half
a second — that is normal") and `KNOWN_ISSUES.md` repeats it.

**Reproduction.** CHR BANK TEST, press A.

**Disposition: keep.** The alternative — spreading PPU reads across frames with
rendering toggling on and off — would be slower, more complex, and would make
the test's own timing a variable.

---

### D4 — Maximum operator load overruns the vblank budget — **BY DESIGN**

**Description.** At `VRAM/FR: 128` the frame timing test queues 157 VRAM bytes
per frame and the handler's PPU access runs about 1,655 cycles past the end of
vertical blank.

**Severity: not a defect — it is the test's purpose.**

**Impact on original hardware.** A visible red band at the top of the picture
when the band instrument is on, and graphical disturbance when it is off. Both
are the intended demonstration.

**Can it invalidate physical test results?** Only if the owner mistook the
intended overrun for a fault. The guide's check 11 asks for it explicitly and
predicts the band's size.

**One correction made during this review.** The predicted band was documented as
"roughly 73 scanlines". That divided 1,655 cycles by cycles per *dot* instead of
per scanline. The correct figure is **1,655 / 113⅔ = 14.6 scanlines**. Corrected
in `FRAME_TIMING.md`, `TIMING_AUDIT.md` and the validation guide. Left
uncorrected, the owner would have looked for a band five times too large and
could have reported a genuine pass as a failure.

**Reproduction.** FRAME TIMING TEST, SELECT to enable the band, then RIGHT until
`VRAM/FR: 128`.

**Disposition: keep, with the corrected prediction.**

---

### D5 — The write-protect check may report FAIL on a conforming board — **BY DESIGN, relabelled**

**Description.** The save screen writes `$A001` with the deny-writes bit set and
checks that a write is refused. NESdev records that many mapper-4
implementations omit the PRG-RAM protect bits entirely, and that several
emulators ignore them to avoid conflicting with the MMC6.

**Severity: low, but with a real risk of misinterpretation.**

**Impact on original hardware.** On a board that does not implement `$A001`
bit 6, the check reports FAIL while the board is working correctly.

**Can it invalidate physical test results? YES, by misinterpretation** — a
correct board could be rejected. The mitigation is labelling, which is why the
on-screen line reads `WP INFO` rather than `WP TEST`, why the guide states "this
is informational, not a pass/fail gate", and why `KNOWN_ISSUES.md` lists it
first.

**Reproduction.** SAVE MEMORY TEST; read the `WP INFO` line.

**Disposition: keep as informational.** The check has diagnostic value — knowing
whether the board honours write protection matters for the production save
system — so it should not be removed, only clearly labelled.

---

### D6 — `make test` takes about three minutes — **BY DESIGN**

**Severity: none.** Host-side only; no bearing on hardware.

**Disposition: keep.** `-k Host` runs the fast subset in under a second.

---

### D7 — PRG NVRAM was left writable for the whole session — **FIXED (found in this review)**

**Description.** `mmc3_init` wrote `$A001 = $80` (chip enabled, writes
permitted) at boot and nothing restored protection until the save screen was
visited. The cartridge's save memory was therefore writable from power-on
onwards, for the entire session.

**Severity: medium.**

**Impact on original hardware.** No code path outside the save screen writes
`$6000-$7FFF` — there is a test for that — so nothing was actually corrupting
anything. But a writable NVRAM is exposed to any stray write: a wild store
through a corrupted pointer, a brownout during a write cycle, or any future
code defect. The mapper can prevent all of that at zero cost, and was not being
asked to.

**Can it invalidate physical test results? YES, in the worst way** — by
destroying the save the retention check depends on. Check 13 asks the owner to
write a record, power the console down for ten minutes and confirm the record
survived. A save lost to a stray write would look exactly like a dead battery,
and would be reported as a hardware fault that does not exist.

**Reproduction.** Boot the ROM and read the mapper's `$A001` shadow; before the
fix, bit 6 was clear.

**Disposition: fixed.** Boot now writes `$A001 = $C0` — chip enabled, writes
denied. Only `save_store`, `wp_test`, `safe_scan`, `corrupt_slot_b` and
`destructive_test` lift the protection, and each restores it before returning.
Asserted by
`tests/test_emulated.py::test_nvram_is_write_protected_from_boot`, which also
checks that visiting other screens leaves it protected.

---

### D8 — `$2007` reads were safe from DMC corruption only by accident — **FIXED (found in this review)**

**Description.** The CHR bank test and the mirroring test read `$2007`. NESdev's
DMA page records that a DMC DMA collision with a `$2007` read causes **three
extra reads** on the 2A03. Those reads were in fact safe, because
`diag_screen_begin` silences the APU and neither screen starts audio — but
nothing checked it, and nothing stopped a future screen from reading `$2007`
with the DMC running.

**Severity: medium as a latent defect; zero as shipped.**

**Impact on original hardware.** A `$2007` read corrupted by a DMC collision
returns the wrong byte. In the CHR test that is a **false failure report** on a
perfectly good cartridge; in the mirroring test, a wrong alias verdict.

**Can it invalidate physical test results? YES** — this is precisely the class of
fault that makes a good board look broken. It would also be very hard to
diagnose from the owner's end, since it would appear as scattered,
non-reproducible CHR unit failures.

**Reproduction.** Not reproducible as shipped. It would appear if a screen
started DMC playback and then read `$2007`.

**Disposition: fixed by making the invariant checked.** The verification
emulator now records every `$2007` read taken while `$4015` bit 4 is set, and
two tests assert the list is empty — one across every screen, one specifically
across the CHR sweep and the mirroring checks. The hazard is also now recorded
in `docs/hardware/REFERENCES.md` and in the banking contract.

---

## Part 2 — Unverified assumptions

A1-A12 are from `M0A_REPORT.md` §14. Seven further timing assumptions (T1-T7)
are reviewed in `docs/architecture/TIMING_AUDIT.md` §6.

| # | Assumption | Can it invalidate physical results? | Disposition |
|---|---|---|---|
| **A1** | A board provides all 512 KiB of addressable PRG | **No — it is what the test measures.** A board that does not will fail the PRG bank test, which is the correct outcome. | Validation check 6. The failing-bank pattern is diagnostic: failures confined to banks 32-63 mean a 256 KiB board; every odd bank means a disconnected address line. |
| **A2** | A board provides all 256 KiB of addressable CHR | No — same reasoning. | Validation check 7. |
| **A3** | A board provides 8 KiB of addressable PRG RAM | No — the destructive address test measures it. | Validation check 9e. |
| **A4** | The battery retains the save across a power cycle | **Yes.** Only a dedicated board with a battery can answer this; an EverDrive keeps saves on its SD card and would give a misleading pass. | Check 13 is now explicitly gated on a dedicated board, and the EverDrive's SD-based save behaviour is documented in the guide so an EverDrive pass is not read as battery evidence. |
| **A5** | The measured vblank budget holds on real silicon | **Yes, if the prediction is wrong in the owner's direction.** | Check 11, with the band prediction corrected to 14.6 scanlines (see D4). |
| **A6** | The CRT-safe area is conservative enough | No — check 2 measures it. A failure is a real finding about the layout. | Check 2, on a CRT. |
| **A7** | The MMC3 ignores bit 0 of R0/R1 | **No longer an open assumption for emulation.** Mesen 2.1.1 agrees with this project (1,152/0); jsnes 3.1.0 does not implement the rule. Documented in `docs/hardware/JSNES_DISCREPANCY.md`. | Hardware settles it finally: check 7. |
| **A8** | `$A001` write protection is honoured | Yes, by misinterpretation — see D5. | Informational labelling; `KNOWN_ISSUES.md`. |
| **A9** | Four re-read attempts suffice against DMC interference | **Yes.** NESdev documents the re-read mitigation but specifies **no attempt count**, and records that a collision can cause 1, 3, or with a bus conflict 0 or 4 extra reads. The four-attempt bound is this project's engineering choice. | Checks 3 and 5. The guide now asks the owner to work the controller **while the combined audio test is playing**, which is the only way to exercise the interaction. |
| **A10** | The EverDrive supports mapper 4 at full capacity and accepts NES 2.0 | **Yes — it is a precondition for the whole campaign.** A flash cartridge that caps mapper-4 PRG at 256 KiB would fail the PRG bank test for reasons that have nothing to do with the cartridge under test. | Resolved to "documented, not verified": see `PROCUREMENT.md` §4. Validation check 0 (new) has the owner read the EverDrive's own ROM Info screen and record what it reports **before** running any diagnostic, so a cartridge limitation is identified up front rather than mistaken for a ROM fault. |
| **A11** | A standard controller reads 1 for a pressed button | No. Documented and verified against NESdev; the whole input layer would fail check 3 immediately if it were wrong. | Closed. |
| **A12** | 60 Hz NTSC frame timing figures | No. Documented and verified against the cycle reference chart. | Closed; see `TIMING_AUDIT.md` §1. |

### Assumptions reclassified by this review

* **A7 is substantially closed.** Two independent emulators now disagree and the
  disagreement has been adjudicated against the specification, with Mesen — the
  accuracy-focused one — agreeing with the ROM.
* **A10 moved from "unverified" to "documented, not physically verified"**, with
  advertised figures and firmware versions recorded, and a new pre-flight check
  so the cartridge is characterised before it is trusted.
* **A4 was narrowed.** It previously read as "the battery retains the save". It
  is now split: EverDrive retention (SD-card based, proves the *format* survives
  a cold start) and dedicated-board retention (battery, the real question).
  Conflating them would have been the single easiest way to declare a false pass.

---

## Part 3 — Changes made to the diagnostic ROM

Disclosed in full, as the assignment requires. Two changes, both in the "fix"
category, neither altering any diagnostic's logic or its expected results.

| Change | File | Effect on the ROM image |
|---|---|---|
| Boot leaves PRG NVRAM write-protected (`$A001 = $C0` instead of `$80`) | `src/hardware/mapper/mmc3.s` | one immediate operand changes; two bytes of code |
| Include-dependency tracking | `Makefile` | **none** — build system only, no source change |

Everything else in this review is documentation, tests, or emulator
instrumentation. No diagnostic screen, test procedure, expected value or
pass/fail condition changed, so **all fourteen physical validation checks are
preserved as written**, with the corrections noted in D4 and A9.

Artifact hashes for the resulting ROM are in `docs/milestones/M0B_REPORT.md` §9
and in `release/SHA256SUMS.txt`.
