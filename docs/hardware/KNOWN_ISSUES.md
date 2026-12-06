# Known issues and expected oddities

Read this before validating. It is short, and most of it is about things that
**look like faults but are not** — if you report one of these as a failure we
will chase a problem that does not exist, and if you dismiss a real failure as
"probably one of those" we will miss one that does.

Applies to the diagnostic ROM in this package. Nothing here blocks validation.

---

## Things that look wrong and are not

### 1. The twelve sprites on graphics page 6 flicker

**Expected. Flickering is the pass condition.** The screen says
`FLICKER IS CORRECT HERE`.

The NES can draw at most eight sprites on any one horizontal line. Page 6 puts
twelve on one line deliberately and rotates which eight get drawn, so they take
turns. If all twelve were rock steady, something would be wrong — most likely
that you are not running on a genuine NES.

### 2. The screen goes black for about half a second during the CHR bank test

**Expected.** Reading graphics memory through the PPU is only valid with the
display switched off, so the 1,152-check sweep runs with rendering disabled. The
picture returns by itself. It is not a crash.

### 3. `WP INFO` may say `FAIL` on a perfectly good cartridge

**Expected on many boards, and it is informational only — not a pass/fail gate.**

The save screen checks whether the cartridge refuses writes when told to. Many
MMC3-compatible boards never implemented that feature, and several emulators
ignore it. `FAIL` here means "this board does not block writes", which is a fact
about the board, not a defect.

The line is labelled `WP INFO` rather than `WP TEST` for exactly this reason.
Record what it says and move on.

### 4. The frame timing test can be made to break the picture on purpose

**Expected at the highest settings.** Pressing **right** repeatedly raises the
graphics workload past what fits in the time the NES allows for updating the
screen. At `VRAM/FR: 128` the picture will be disturbed, and with the band
instrument on (**SELECT**) you will see a red band across the top.

That is the demonstration, not a fault. The default setting (`VRAM/FR: 016`) is
comfortably inside the limit.

**The predicted band at maximum load is about 15 television lines deep** — a thin
strip, roughly 6% of the screen height. If you see something much larger or much
smaller, that is a genuine finding and we want to know.

### 5. `ITERATIONS` on the stress test wraps back to zero

**Expected, roughly every 18 minutes.** The counter is a 16-bit number, so it
counts to 65535 and starts again. Note how many times it wrapped. `ERRORS` and
`MISSED` are what matter, and they should both stay at `00000`.

### 6. Sprites in the stress test constantly change shape

**Expected.** The test switches the character memory bank 60 times a second, so
the sprites are drawn from different graphics data every frame. It looks chaotic
on purpose.

### 7. Sprites flicker in the stress test and the frame timing test

**Expected.** Both pack more than eight sprites onto the same lines. See item 1.

### 8. The build identifier ends with `+`

Means the ROM was built from uncommitted changes. Fine for testing, but **note
it**, because that exact build cannot be reproduced by anyone else.

### 9. There is no underscore character anywhere on screen

**Deliberate.** The font covers ASCII 32 to 94, and the tile that would hold `_`
is used for a graphics-memory signature instead. Nothing in the interface needs
it.

### 10. Mesen and other emulators report `Mirroring: Horizontal`

**Not a discrepancy.** That is the emulator reporting a header field that mapper 4
ignores — the MMC3 controls mirroring at runtime, which the mirroring test
verifies directly. Only relevant if you run the ROM in an emulator.

---

## Real limitations of this ROM

Not faults, but things it genuinely cannot do.

### A. It cannot tell you whether its own screen updates overran the time limit

The ROM can detect that it missed a *frame* (the `MISSED` counter), but it
**cannot** detect from software that its graphics updates ran past the end of the
console's screen-update window. Nothing readable changes when that happens.

That is why the red band instrument exists, and why **check 11's photograph is
the most valuable single piece of evidence** in the whole procedure. It is the
only measurement of the console's real timing that software cannot fake.

### B. A flash cartridge cannot validate battery retention

An EverDrive stores saves on its microSD card. There is no battery involved in
your save, so a save surviving a power cycle on an EverDrive proves that the save
*format* works from a cold start — and proves nothing about whether a real
cartridge's battery circuit does.

Check 9d-5 is the flash-cartridge version of the question. **Check 13 needs a
dedicated board with a battery, and should be recorded as NOT APPLICABLE
otherwise.**

### C. The save format is preliminary

One 32-byte record per slot, two slots, a 16-bit checksum, no wear levelling and
no journalling. It is enough to prove the memory works. The production save
system is later-milestone work.

### D. Nothing here has been tested on real hardware

Every result so far comes from software: this project's own emulator, and
Mesen 2.1.1 in a container. Both pass, and a human-driven run in the reference
emulator is the validation that gates the current milestone
(`EMULATOR_VALIDATION.md` §9).

**None of that is evidence about a console.** These remain explicitly
unverified, and are **deferred to optional M9** rather than blocking the
current milestone:

* original NES electrical behaviour;
* physical cartridge operation;
* physical battery-backed retention;
* physical CRT presentation;
* real-silicon timing behaviour, including CPU/PPU alignment, which the
  reference emulator pins to one fixed value while real hardware varies.

The hardware procedures in this package exist so that those questions *can* be
answered when someone chooses to, not because they are outstanding work.

---

## Known build-system issues

Only relevant if you build the ROM yourself; they do not affect the package.

| | Issue | Workaround |
|---|---|---|
| D2 | `make -j` (parallel build) is untested | build serially; the release package is built serially |
| D6 | `make test` takes about three minutes | `-k Host` runs the fast subset |

---

## Limitations of the reference emulator

Only relevant if you run the ROM in Mesen; see `EMULATOR_VALIDATION.md`. None of
these is a fault in the ROM, but each bounds what an emulator run can tell you.

| | Limitation | What it means for you |
|---|---|---|
| E1 | **`--testRunner` times out after 100 seconds** unless `--timeout=N` is passed, and the switch is absent from Mesen's own `--help`. Measured: a run stops at ~29,400 frames on the default and completes 60,000 with `--timeout=900`. | Only affects scripted runs. Interactive use is unaffected. |
| E2 | **`Cheats.DisableAllCheats` does not stop a cheat added through the scripting interface.** Measured: with the setting on, Mesen accepted a cheat and the patched ROM byte changed from `$43` to `$AA`. It governs cheat files and the cheat database only. | Do not rely on that setting alone. Ship no cheat files, which this package does not. |
| E3 | **Controller port 2 cannot be driven from Mesen's scripting interface** — the port argument is ignored and every value drives player 1. | Pad 2 is **not** emulation-verified under Mesen. It is verified in the project's own emulator and is on the hardware checklist. Worth checking on a real console. |
| E4 | **Audio is not verified in the container at all** — its audio device is a dummy. | On your desktop you *can* hear it, and that is genuinely useful feedback. |
| E5 | **jsnes does not implement the MMC3's ignored low bit on the 2 KiB CHR registers**, so 128 of the CHR bank test's 1,152 checks fail under it. Per NESdev the ROM is correct and jsnes is inaccurate. | Expected if you try jsnes. Mesen and the project's own emulator both agree with the ROM. |

---

## Research gaps

Things we could not establish from the engineering environment.

| Gap | Why | Affects |
|---|---|---|
| EverDrive vendor specifications and manual | `everdrive.me` refused connections; `manualslib.com` is blocked by the corporate DNS resolver | microSD requirements — **follow the manual in your box**, not our guess |
| Reproduction cartridge PCB suppliers | every URL tried returned 404 | sourcing a dedicated cartridge, which is a later gate |
| Chip programmer models and their supported-chip lists | same | same |

None of these blocks validation with an EverDrive.

---

## If something fails

1. **Write down exactly what you saw**, including any numbers on screen.
2. **Photograph it** — for the bank tests the on-screen numbers are the diagnosis.
3. Check the Troubleshooting section of `PHYSICAL_VALIDATION.md` (T1-T11). The
   single most common NES fault by a wide margin is a dirty cartridge connector,
   and it is worth ruling out first.
4. Note it in `RESULTS_TEMPLATE.md` and send it back.

A failure is a useful result. The bank tests in particular are designed to fail
loudly on a cartridge that does not have the memory it claims, and reporting one
is the procedure working.
