# Engineering Assignment 004 — final consolidated handoff

Covers Assignments **004**, **004-R**, **004-F** and **004-G**.

**Milestone:** revised M0-B
**Branch:** `m0b-assignment-004`, branched from `095d2ae`
**Sessions:** 2026-12-05 and 2026-12-06
**Not merged to `main`. Not pushed.**

---

## 0. Summary

The qualification apparatus is built, executed, and has found real defects —
including three in its own tests. Every requirement of Assignment 004 and its
revisions is now met except the two recorded in §1 as partial, and the blocker
that stopped the previous handoff is resolved.

| | |
|---|---|
| Mesen qualification | **24 items, 820 assertions, 0 items failed** — one orchestrated run, one revision |
| Deliberate failures (the mode guard proving itself) | 2 |
| Host regression suite | **230 tests, OK** |
| Sustained stress | **109,000 frames / 30.23 emulated minutes**, clean |
| Diagnostic screens captured | **17** genuine 256×240 PNGs |
| Native save files preserved | **8**, with provenance and hashes |
| Clean-build determinism | byte-identical across two independent builds |
| ROM vs previous canonical artifact | **exactly 8 bytes differ**, and they are the build-identifier field |
| Release package | `release/`, 128 files, **127 of 127** checksums verified |
| Defects found and fixed | 15 |

**Recommendation: emulator-first acceptance of revised M0-B, subject to the
owner running `release/EMULATOR_VALIDATION.md` §9.** That procedure needs no
hardware. Physical hardware validation and dedicated cartridge manufacturing
are **deferred to optional M9** and are documented as unverified without
blocking acceptance — §13.

**M0 is not complete. M1 has not been started. No claim is made anywhere that
physical NES compatibility has been verified.**

---

### The orchestrated run

`tools/container/qualify.py` ran the whole suite against one revision
(`ef16151`), rather than the results being assembled from separate sessions.
**24 items, 820 assertions, 0 items failed.**

| Item | Mode | Assertions | Notes |
|---|---|---|---|
| `probe_api` | authentic | 1 | sandbox capabilities |
| `qualify_config` | authentic | 19 | observable configuration checks |
| `mesen-rom-header` | host | 1 | Mesen's own header parse agrees with the contract |
| `qualify_screens` | authentic | 123 | 17 screenshots |
| `qualify_diag` | authentic | 141 | every self-test to completion |
| `qualify_timing` | authentic | 88 | PPU classification, both controls |
| `qualify_integration` | authentic | 234 | controller-driven |
| `mode-guard` | authentic | 20 | **exit 95 as required**; 18 pass then the deliberate violation |
| `save-write` … `save-destruct` | authentic | 42 | six separate processes |
| 4 × save host hash checks | host | 4 | byte-identity and the erase |
| `determinism-1`, `-2` | authentic | 38 | identical cycle counts |
| `determinism` | host | 1 | 25,430,049 both times |
| `qualify_session` | authentic | 62 | 22,853 frames |
| `qualify_stress` | authentic | 20 | 109,000 frames, 472.2 s |
| `transport-check` | **instrumented** | 26 | transports agree; fault injection |

Reproducibility note: the per-item figures match the earlier individual runs
exactly, which is the point of re-running them together.

---

## 1. Final acceptance matrix

| Requirement | Source | Status |
|---|---|---|
| Full diagnostic qualification scripts | 004 | **MET** — 141 assertions |
| Real screenshots of all ten diagnostic screens | 004 | **MET** — 17 PNGs, length and CRC-32 checked |
| Controller-driven integration testing | 004 | **MET** — 234 assertions |
| Native persistence across independent processes | 004 | **MET** — six processes, hashes compared host-side |
| Independent timing qualification | 004 | **MET** — §4 |
| PPU access timing investigation | 004 | **MET** — §4, with both control directions |
| Minimum 108,000 / 109,000-frame stress run | 004, 004-F | **MET** — §3 |
| Representative normal-speed session | 004 | **MET** — 22,853 frames, 380.3 emulated seconds |
| Additional established emulator investigation | 004, 004-F §6 | **MET** — §7 |
| Desktop owner instructions, Windows and macOS | 004, 004-F §8 | **MET** — `EMULATOR_VALIDATION.md`; see the caveat below |
| Revised architecture documentation | 004 | **MET** — `REFERENCE_EMULATOR.md` |
| Emulator-first release packaging | 004, 004-F §9 | **MET** — §9 |
| Complete regression execution | 004 | **MET** — 230 tests |
| Reproducibility and clean-build determinism | 004, 004-F | **MET** — §6 |
| Release artifact hashes | 004-F §9 | **MET** — §9 |
| Non-invasive stdout reporting | 004-R | **MET** |
| Execution-mode separation | 004-R §5, 004-G §5 | **MET** — §5 |
| Reporting channel robustness | 004-R §6 | **MET** — §8 |
| Reference configuration qualification | 004-R §7 | **MET** — §10, with two settings shown ineffective |
| Timeout resolution | 004-G §2 | **MET** — §2 |
| Persistence evidence preserved | 004-G §3 | **MET** — §8 |
| Local commits, clean tree | 004-G §11 | **MET** — §12 |

Two things are **PARTIAL**, and both are limits of the environment rather than
of the work:

* **Windows and macOS owner instructions are written but not walked through.**
  No Windows machine and no Mac was available at any point. Every step for
  those platforms is marked `[DOCUMENTED]` in `EMULATOR_VALIDATION.md`, and
  only the Linux-container facts are marked `[VERIFIED]`. A wrong instruction
  in an owner-facing document is a real defect, and the document says so and
  asks to be told.
* **Controller port 2 is not emulation-verified under Mesen** — its scripting
  interface ignores the port argument. Verified in the project's own emulator
  and on the hardware checklist instead. §11.

---

## 2. Timeout resolution evidence

The blocker that stopped the previous handoff. `--testRunner` enforces a
wall-clock timeout defaulting to **100 seconds**; the switch is
**`--timeout=N`**, in seconds.

### Source-confirmed

Read from the tagged Mesen 2.1.1 source by the project architect, in
`UI/Utilities/CommandLineHelper.cs` and `UI/Utilities/TestRunner.cs`:
`TestRunnerTimeout` defaults to 100; `ProcessCommandLineArgs` recognises
`timeout=` followed by an integer; `TestRunner` compares
`Stopwatch.ElapsedMilliseconds` against `timeout * 1000`; the argument is
**omitted from `GetAvailableSwitches`**; the loop imposes no frame ceiling.

### Experimentally verified, here

| Invocation | Frames | Wall clock | Exit |
|---|---|---|---|
| default | 29,400 of 60,000 | 100 s | 255 |
| **`--timeout=900`** | **60,000 of 60,000** | **202 s** | **0** |

The pinned binary behaves as the tagged source describes, so **no binary
provenance investigation was needed**. Reproduce with
`tools/container/ceiling_probe.sh`; `MESEN_TIMEOUT=100` restores the failure.

### Why it was not found by experiment

The switch is absent from `GetAvailableSwitches`, so it never appears in
`--help` — and `--help` could not be captured anyway: it opens the GUI and
hangs under Xvfb, and the `help.txt` baked into the image contains only an
`XOpenDisplay failed` exception because the build had no display. Five guessed
spellings were tried, including values small enough to have killed a run in
seconds. Reading the source was the only route, and reaching for it sooner is
the lesson.

### My own diagnosis was wrong, twice

Recorded because the reasoning errors matter more than the conclusion.

1. "A ~100-second wall-clock ceiling" — right, but asserted without a
   mechanism.
2. "A ~30,000-frame limit" — **wrong**. It rested on the bare probe stopping at
   exactly 29,400 four times while wall clock varied 100–104 s. But the frame
   count was reproducible only because the *workload* was identical across
   those four runs. The three runs with genuinely different throughput — 42,
   268 and 294 fps — all stopped at ~100 s, and that was the signal I explained
   away.

A figure reproducible across runs of the same workload says nothing about which
variable is causal.

Six hypotheses were eliminated by direct experiment before the answer arrived
(the harness itself, `xvfb-run`, `print` volume, video/audio cost, a frame
limit, and five switch spellings); all are recorded in
`REFERENCE_EMULATOR.md` §8 so they are not retried.

### Coordinated timeout layers

Ordered so Mesen times out first and still flushes its report — only Mesen can
write the harness report and the save file on the way out.

| Layer | Value |
|---|---|
| Mesen `--timeout=N` | `N` |
| shell `timeout` | `N + 60` |
| Python `subprocess` | `N + 180` |
| harness frame budget | per script |

Recorded in every run's evidence JSON under `timeouts`. Three host tests assert
the driver and both shell wrappers keep passing the switch.

---

## 3. Continuous stress-test results

**One continuous emulator process. 109,000 frames. Exit 0 with a complete
terminal report.**

| | |
|---|---|
| Completed frames | **109,000** of 109,000 |
| Emulated duration | **1,813.7 s = 30.23 minutes** at 60.0988 fps |
| Wall-clock duration | 480.8 s |
| Effective throughput | 226.7 fps (3.75× real time) |
| Missed frame deadlines | **0** |
| Invalid PPU accesses | **0** in 7,320 sampled frames across 61 windows |
| PPU accesses counted in total | 36,879,452 |
| Unexpected resets | **0** |
| Mapper errors | **0** — bank indices advanced in all 61 windows, none frozen |
| Execution errors (`err_count`) | **0** |
| Process exit status | **0** |
| Complete terminal report | **yes** — `@@X 0` received and matched the process exit |
| Execution mode | authentic; `mutating_calls = 0`, verified by the driver |

### Counters

| | Initial | Final |
|---|---|---|
| `frame_count` | 142 | 43,606 |
| `iter_count` | 72 | 43,536 |
| `err_count` | 0 | 0 |
| `missed_count` | 0 | 0 |
| `stress_bank` | 8 | 16 |
| `stress_chr` | 80 | 24 |
| `sprite_count` | 32 | 32 |

Both 16-bit counters wrapped exactly once, and both arithmetic checks close:
142 + 109,000 ≡ 43,606 (mod 65,536), and 43,464 + 65,536 = **109,000**
iterations — exactly 1.000 per frame, sustained for the whole run. That
internal consistency is worth more than either figure alone.

### Why 109,000 and not 108,000

NTSC runs at 60.0988 fps, not 60. 108,000 frames is 1,797.0 s and falls **three
seconds short** of thirty minutes; 109,000 gives 1,813.7 s. The script now
defaults to 109,000 and prints an explicit `SHORTFALL` line if given a target
under 1,800 emulated seconds, so a shortened run cannot be mistaken for a pass.

### Conditions

Controller-driven (`down`×9, `A`, then **no input at all** for the rest of the
run, then `B`), non-invasive observation, stdout reporting, reference
configuration, native NTSC timing at a measured 29,780.500 CPU cycles per
frame. Accelerated wall-clock execution, which is not overclocking: the
emulated cycle counts are identical either way.

The PPU watcher is **gated** for this run — it classifies inside a 120-frame
window at the start of each 1,800-frame interval, a 6.7% duty cycle, and counts
without classifying the rest of the time. Ungated, one `emu.getState()` per PPU
access cut throughput to 42 fps in an earlier run. The ungated total confirms
traffic continued throughout.

---

## 4. Timing results

### Evidence classes, kept apart

| Class | Source | Supports |
|---|---|---|
| Synthetic | 19 fabricated tuples fed to the classifier | that the classifier's logic is right. **Nothing about the ROM.** |
| ROM execution, Mesen | the write watcher on real traffic | what the ROM does under Mesen's model |
| ROM execution, project emulator | `make timing`, 60 frames per workload | what the ROM does under the project's own model |
| Physical | nothing in this report | — |

### Worst-case vblank-critical workload and margin

From the project's own emulator, excluding the deliberate overload screen:

| | Cycles | Share of the 2,273-cycle window |
|---|---|---|
| Worst workload (STRESS) | **1,917** | **84.3%** |
| **Remaining margin** | **356** | 15.7% |
| Next worst (SAVE MEMORY) | 1,357 | 59.7% |

Independently, Mesen measures that screen's steady-state VRAM traffic at
**56.00 `$2007` writes per frame** with zero out-of-window accesses, against a
measured overrun threshold of 61–77 writes per frame on the frame timing
screen. Both models place the stress workload below the overrun point.

**Caveat:** those two screens do not have the same NMI — the frame timing
screen also animates a sprite canvas, scrolls every frame and runs audio — so
its threshold is not directly transferable. What transfers is that two
independent models agree on the direction and the crossing region.

### Actual PPU access timing

All nine non-timing screens, 180 frames each: **zero** accesses during active
rendering, **zero** on the pre-render line, **zero** OAM DMA bursts begun
during active rendering, every screen within the 96-byte budget.

| Screen | VRAM bytes/frame |
|---|---|
| graphics | 0.00 |
| mirror | 13.00 |
| audio | 17.00 |
| status | 20.00 |
| controller | 23.00 |
| chrbank | 38.00 |
| prgbank | 44.00 |
| savemem | 54.00 |
| stress | 56.00 |

On the menu, every PPU access landed on scanline 241 and every one came from
the NMI handler's address range (`nmi_pc=720`, `main_pc=0`).

### Coverage of legitimate rendering-time operations

The classifier does **not** treat every out-of-vblank access as invalid:
`$2000` and `$2005` during active rendering are `raster-ok`; any register with
rendering disabled is `blanked` at any scanline; scanline 240 is `postrender`
and safe. Register mirrors decode correctly — `$3FFF` as `$2007`, `$2FF5` as
`$2005`.

### Control results

| Control | Kind | Result |
|---|---|---|
| 13 legitimate-case tuples | synthetic | all permitted |
| 6 violation-case tuples | synthetic | all flagged |
| menu + nine screens | ROM execution | zero violations — positive |
| forced-blank redraw, 4,149 accesses with rendering off | ROM execution | correctly legitimate — positive |
| frame timing screen at 48 B and above | ROM execution | **violations detected**, 7.0 → 88.8 per frame — negative |
| frame timing screen at 0 B | ROM execution | zero — so the detector is not always firing |

### The frame timing screen's overrun

| Configured | Actual `$2007`/frame | Out-of-window/frame | `idle_min` |
|---|---|---|---|
| 0 B | 29.0 | 0.0 | 1300 |
| 16 B | 45.0 | 0.0 | 1152 |
| 32 B | 61.0 | 0.0 | 1130 |
| 48 B | 77.0 | **7.0** | 960 |
| 64 B | 93.0 | 22.0 | 880 |
| 80 B | 109.0 | 37.1 | 803 |
| 96 B | 125.0 | 52.8 | 703 |
| 112 B | 141.0 | 70.8 | 634 |
| 128 B | 157.0 | 88.8 | 543 |

**Not a defect, and not a contradiction of `Q_BUDGET_BYTES = 96`.** The
screen's own traffic exceeds its VRAM/FR figure, which counts only the
operator-selected load — at a configured 0 bytes it already writes 29. The
project's own emulator predicts the same crossing point from its published
cycle table: 18.9 cycles per configured byte, so 48 configured bytes implies
2,419 cycles against a 2,273-cycle window. What is new is that the intermediate
steps are characterised, where the existing table listed only "default" and
"max load".

**A vblank overrun is not a missed frame.** `missed_count` stayed 0 at every
step including 128 bytes: the update completes, just too late, corrupting the
picture rather than dropping a frame.

### OAM DMA and DMC DMA

**OAM DMA.** Mesen reports a `$4014` write as 256 individual writes to `$2004`.
Counting those as independent accesses overstates traffic by ~256 per frame,
which the first version of the instrument did. The watcher classifies the burst
once from its trigger. *Limitation:* a burst is judged by where it **starts**,
so one beginning in vblank and running past the end is recorded as `vblank`.

**DMC DMA.** Not modelled by the project's own emulator and **not measured
here**. The documented derivation stands: at most ~5 fetches in a 2,273-cycle
vblank, so **up to ~20 cycles**, inside the 356-cycle margin. This is a
derivation, not a measurement.

### Remaining measurement limitations

* Context attribution is by program counter range, so a routine the NMI calls
  outside its own range is attributed to the main thread. Both counts are
  printed; neither is asserted on.
* The ungated watcher is too expensive for long runs; the sustained run samples
  6.7% of frames rather than all of them.
* One emulator's model. Nothing here speaks to a real PPU's tolerance, or to
  CPU/PPU alignment, which the reference configuration pins to one fixed value
  on purpose.

**Mesen does not establish physical console compatibility, and nothing above is
offered as evidence that it does.**

---

## 5. Execution-mode isolation results

`mode_guard_check.lua` — **exit 95 as required**, with 18 assertions passing
first and then the deliberate violation caught. The two reported failures *are*
the expected outcome.

Each item Assignment 004-G §5 lists, and how it is enforced:

| Requirement | Enforcement | Asserted |
|---|---|---|
| no external data written into emulated RAM | `emu.write`/`write16`/`write32`/`writeWord` replaced by a guard | yes, all four |
| no external mapper register modification | same — mapper registers are writes | yes |
| no gameplay state injection | `emu.setState`, `emu.loadSavestate` replaced | yes, both |
| no diagnostic counter modification | same guard | yes |
| no save RAM as a reporting transport | `H.sramEcho` checks the mode itself and raises | yes, and save RAM read back as `00 00 00 00` |
| controller input permitted | `emu.setInput` deliberately **not** guarded | yes |
| read-only inspection permitted | reads, state, screenshots all exercised first | yes |

Also guarded: `emu.addCheat`, `emu.setScreenBuffer`, `emu.rewind`, `emu.step`.
Ten entry points in total, each asserted replaced.

**Independent corroboration.** Every authentic run reported
`mutating_calls = 0`, cross-checked by the driver, and the save chain's five
`.sav` files came back byte-identical after six separate processes — a host
hashing files, not the ROM reporting on itself.

**Separation of instrumented evidence.** `transport_check.lua` is the only
instrumented script. Its evidence is written to `evidence/*/instrumented/`,
every artifact carries `evidence_class`, and `preserve_evidence.py` records the
execution mode per save file so an instrumented `.sav` can never be read as
native persistence evidence.

---

## 6. Deterministic build results

| Check | Result |
|---|---|
| Two independent clean builds byte-identical | **yes** — `.nes`, `.prg` and `.chr` all identical |
| ROM length | **786,448 bytes** — exactly as required |
| `src/`, `assets/`, `config/rom.json` vs the accepted baseline `095d2ae` | **unchanged** — `git diff` empty |
| ROM vs the accepted canonical artifact | **8 bytes differ** |

### The binary comparison

An unchanged source tree is not a substitute for binary verification, so the
two ROMs were compared byte for byte:

```
canonical  : 786448 bytes 2674ef9369f2ba92950aca22c63828b9dd0825d736e3d3713393b1234fe2780b
rebuilt    : 786448 bytes 2a748cc4db5b8fbdfb97108f54de82048c6210cdc12ab1554107d9a5a6bbabde
differing bytes: 8
range: 0x07D096..0x07D09D (span 8 bytes)
  0x07D096-0x07D09D: b'366854FD' -> b'EF161517'
```

**Exactly one contiguous run of 8 bytes, and it is the build-identifier ASCII
string.** Nothing else differs in 786,448 bytes. The identifier is derived from
the git commit, so it changes with every commit by design, and
`docs/architecture/BUILD_SYSTEM.md` requires it to.

**Incidental finding:** the canonical release ROM's identifier is `366854FD`,
so the shipped package was built at commit `366854f` — two commits before
`095d2ae`, the revision it was recorded against. Harmless, but the release
package's provenance was one commit behind its documentation, and the
regenerated package (§9) fixes that.

---

## 7. Secondary emulator findings

**jsnes 3.1.0**, the project's established second emulator, chosen because it
installs reproducibly in this environment and was already wired into
`make crosscheck`. Mesen remains the sole reference acceptance environment.

| Evaluated | Result |
|---|---|
| NES 2.0 header support | **yes** — mapper 4, PRG 32×16 KiB, CHR 32×8 KiB, 786,448 bytes read correctly |
| MMC3 support | **yes** — loads as mapper type 4 |
| Full PRG capacity | **yes** — PRG bank test **128 pass / 0 fail**, agreeing with Mesen exactly |
| Full CHR capacity | **partial** — 1024 pass / 128 fail; see below |
| Native save support | **yes** — this run established it for the first time. The ROM wrote a record, classified it `VALID`, and the magic `NJD0` appeared at `$6000`. Agrees with Mesen. |
| Basic diagnostic execution | **yes** — 90 frames with no error, menu rendered correctly, all ten entries present |

### The one difference from Mesen

128 of the CHR bank test's 1,152 checks fail under jsnes. Those checks program
CHR register R0 with an **odd** unit number and assert the mapping does not
move, because the MMC3 ignores bit 0 of R0 and R1. jsnes's `mapper4.js` maps
`arg` and `arg + 1` directly without masking bit 0.

**The ROM is correct and jsnes is inaccurate** — per the NESdev MMC3 page, read
2026-12-05. This is exactly what an independent cross-check is for, and the
hardware contract is **not** weakened to accommodate it. Recorded in
`docs/hardware/JSNES_DISCREPANCY.md` and as E5 in `KNOWN_ISSUES.md`. Physical
validation settles it for certain.

### Infrastructure limitation encountered, and not pursued

Returning to the menu from the CHR bank screen proved unreliable under jsnes —
a `B` press is sometimes not observed. The save check was moved to run first,
while the ROM is freshly at its menu, which sidesteps it at no cost. Chasing it
further is the disproportionate effort Assignment 004-F §6 rules out, and it
does not invalidate the Mesen qualification.

---

## 8. Persistence evidence inventory

**14 native save files**, preserved from `build/nvram/` into the committed
`evidence/persistence/` tree, each verified by re-hashing the copy on disk.
All 8,192 bytes. `EVIDENCE_MANIFEST.json` records provenance and execution mode
for every one; its `problems` list is empty.

Two independent sessions produced the six save phases: the `after-*` set from
individual invocations, and the `chain-*` set from the orchestrated suite. Both
are kept, because two sessions reaching the same bytes is a stronger result
than one.

| File(s) | Produced by | Mode | SHA-256 |
|---|---|---|---|
| `after-write.sav`, `chain-after-write.sav` | `phase=write` | authentic | `1a43503984f6688a…` |
| `after-verify.sav`, `chain-after-verify.sav` | `phase=verify`, a **separate** process | authentic | `1a43503984f6688a…` |
| `after-untouched.sav`, `chain-after-untouched.sav` | `phase=untouched` | authentic | `1a43503984f6688a…` |
| `after-reset.sav`, `chain-after-reset.sav` | `phase=reset` | authentic | `1a43503984f6688a…` |
| `after-protect.sav`, `chain-after-protect.sav` | `phase=protect` | authentic | `1a43503984f6688a…` |
| `after-destruct.sav`, `chain-after-destruct.sav` | `phase=destruct` | authentic | `9f1dcbc35c350d60…` |
| `mode-guard.sav` | `mode_guard_check`, never wrote a record | authentic | `9f1dcbc35c350d60…` |
| `transport.sav` | `transport_check` | **instrumented** | written from outside the ROM — **not** persistence evidence |

### What the hashes establish

**Ten byte-identical files, across two sessions and twelve independent
processes.** A console reset, an unrelated play session, and a full 8 KiB
read-write-restore bit scan each left persistent memory bit-for-bit unchanged —
and did so twice, in separate sessions. That is CLAUDE.md invariant 8 confirmed
externally, by a host hashing files, not by the ROM reporting on itself.

**A second finding from the hashing:** `mode-guard.sav`, from an unseeded run
that never wrote a record, is byte-identical to **both** destruct files. So the
ROM's destructive erase returns NVRAM to the same state as a factory-blank
cartridge — now confirmed from two directions.

### Corruption rejection

Now verified under Mesen, by `transport_check.lua` in instrumented mode:

| Fault injected | ROM must report | Reported |
|---|---|---|
| one payload byte flipped at `$6010` | `BAD CKSUM` | **yes** |
| magic word zeroed at `$6000` | `NO RECORD` | **yes** |
| a fresh record written afterwards | `VALID` | **yes** — the positive control, so a detected failure is not because it always fails |

### Write protection and termination

* The mapper **honoured** the `$A001` write-protect bit (`sm_wp = 0`), and the
  ROM's `mmc3_ram_prot` shadow reads `$C0` — PRG RAM enabled and
  write-protected — whenever a save path is not running.
* The safe bit scan of `$6040–$7FFF` passed and left the existing record
  intact.
* **Clean termination is verified**: Mesen flushes the battery buffer on a
  clean exit, and all eight files above depend on that having worked.

### Untested abnormal termination

Stated because it bounds the claim:

* `SIGKILL` of the emulator **mid-write**, between the validity marker being
  cleared and the record completed — the single-fault case `save.s`'s write
  ordering exists for. **This is the one worth building next.** It needs
  host-side process control, so it belongs in `qualify.py`, not in Lua.
* A crash between writing the body and writing the validity marker.
* Simulated power loss during the destructive erase.
* Two processes sharing one `.sav` concurrently.

### Reporting transport robustness

| Property | Result |
|---|---|
| Maximum save-RAM payload | **8,188 bytes** (8,192 less a 4-byte header) |
| Explicit payload length | yes, big-endian in the header; authoritative on read |
| Integrity verification | CRC-32 per stdout blob; a mismatch means the bytes are **not** written as evidence |
| Both transports agree | **yes** — 8,188 bytes, crc32 `1125D319`, byte for byte |
| Over-capacity handling | reported, never truncated: 8,188 of 9,000 offered, return value `false` |
| Reliable extraction after termination | yes, from the flushed `.sav` |
| Isolation between sessions | each run gets a fresh work directory and an empty save directory |
| Channel/save-record collision | impossible: channel magic `'M'`, save magic `'N' 'J' 'D' '0'`; tested |

Primary channel is stdout, which has no size limit and touches no emulated
hardware. Save RAM is retained only for the cross-check above.

---

## 9. Release artifact locations and hashes

**Path: `release/`** — `/local/home/paulcoh/workplace/jrpg-engine/release`.

Regenerated from a verified clean build at commit `9212ef6`. **128 files**, all
**127 of 127** checksum entries verified with `sha256sum -c`
(`SHA256SUMS.txt` cannot hash itself).

| File | Bytes | SHA-256 |
|---|---|---|
| `m0-diagnostics.nes` | 786,448 | `9f0957334f334805e16ee209ba1ed94986c00c28e0219573bfcc5168c61f3e5c` |
| `m0-diagnostics.prg` | 524,288 | `c83557c6b5506fdf88113c33ccea88658d1bba25997fff64e96c53e30b61230b` |
| `m0-diagnostics.chr` | 262,144 | `f624711ebe080d3e6d8e77a5df57f2396d582fb1ea19e6a1c1cc4aaefaef89b1` |
| `m0-diagnostics-manifest.json` | 14,739 | `09706f305aba00ce03ea15c725a45e041d6460f21f5e579d04e8c14656d698d4` |
| `EMULATOR_VALIDATION.md` | 16,872 | `43ae0e66213c4712e64c746bd23e6b3d98122193fe07672ee8f34055c7e03fbb` |
| `QUICK_START.md` | 8,141 | `f3248a77294d7695647591b0b50976f32749eed64c31a24a7fef46673142b1b2` |
| `PHYSICAL_VALIDATION.md` | 40,818 | `d7b8c6d6f53faa26d1407438e61f995c7b84c1bdd9754994024da8a8b8e97ee7` |
| `RESULTS_TEMPLATE.md` | 9,974 | `0322e6842e9fc4e686f3fa25d6438999f8fa9db7496cb0740f4edcb034fb1c72` |
| `KNOWN_ISSUES.md` | 9,281 | `d522b826adc090503014c1c17b0e313d852a133311fcd1e454ab97f1c812b134` |
| `SHA256SUMS.txt` | 15,075 | `765291853dc2ba615e81d0d98f7af47de3516bb377dd8461a42a9eec0b45d3e9` |
| `evidence/` | 116 files | each hashed in `SHA256SUMS.txt` |
| `reference-emulator/` | 2 files | the contract and the generated settings |

Contents confirmed present: the ROM, its manifest, `SHA256SUMS.txt`,
`QUICK_START.md`, `EMULATOR_VALIDATION.md`, `RESULTS_TEMPLATE.md`,
`KNOWN_ISSUES.md`, the reference emulator configuration, the native emulator
screenshots, the qualification reports, and the preserved persistence evidence.
The raw `.prg` and `.chr` images and `PHYSICAL_VALIDATION.md` are included too,
for the deferred optional-M9 hardware path.

### Release provenance

Five distinct things, which the previous package conflated. Separated here
because the earlier release recorded a source association that was not the
revision it was built from.

| | Value |
|---|---|
| **Source revision** — the commit whose `src/`, `assets/` and `config/rom.json` produced this ROM | `9212ef68463ec90059e97a19fad6e2e8e024f84e` |
| **Embedded build identifier** — eight ASCII bytes at `0x07D096` | `9212EF68` |
| **ROM SHA-256** | `9f0957334f334805e16ee209ba1ed94986c00c28e0219573bfcc5168c61f3e5c` |
| **ROM length** | 786,448 bytes |
| **Release packaging revision** — the commit that contains `release/` | the commit after `9212ef6`; see §12 |
| **Qualification evidence revision** — what the 820 assertions ran against | `ef16151`, ROM `2a748cc4…`, build id `EF161517` |

The manifest is generated from the same clean tree the ROM was built from, so
it reports `build_id: 9212EF68`, `commit: 9212ef68…` and
`working_tree_dirty: false`. Source revision and recorded provenance cannot
disagree.

The packaging revision is necessarily one commit later than the source
revision: a ROM cannot embed the identifier of the commit that contains it.
That is a property of deriving the identifier from committed state, which
`BUILD_SYSTEM.md` requires, and it is **not** a self-referential scheme. The
manifest records the source revision, and the build was made from a verified
clean tree, so `dirty_tree` is `false` and there is no `+` marker.

**What the previous package got wrong.** Its ROM embedded `366854FD`, so it was
built at commit `366854f` — but it was recorded against `095d2ae`, two commits
later. The source tree was identical between those commits, so the ROM was
correct; only its recorded provenance was wrong. This package's manifest is
generated from the same clean tree it was built from, so the two cannot
disagree.

### Binary identity against the qualified runtime

The shipped ROM is not bit-identical to the one the 820 assertions ran against,
because the build identifier moved. Nothing else did, and that is verified
rather than asserted:

```
owner's previous ROM : 2674ef93…  build id 366854FD
final release ROM    : 9f095733…  build id 9212EF68
both 786448 bytes    : True
differing bytes      : 8, all within 0x07D096..0x07D09D
  previous: b'366854FD'   final: b'9212EF68'
bytes differing outside that field: 0
```

The qualified ROM (`2a748cc4…`, build id `EF161517`) was separately diffed
against the same previous ROM and also differed **only** inside that field.
Since both differ from a common reference only within one 8-byte range, they
differ from each other only within it too. **The shipped runtime is
byte-for-byte the qualified runtime outside the build-identifier field.**

This was checked at three successive build identifiers during finalisation
(`EF161517`, `7690E692`, `9212EF68`) and the answer was the same every time:
eight bytes, one contiguous field, nothing else. Which is what a deterministic
build whose only varying input is the commit hash should produce.

`evidence/` contains the **17 canonical screenshots** (named explicitly in
`make_release.py`, so a missing one is a packaging error), **14 native save
files** with provenance and execution mode recorded per file, and the
machine-readable JSON and text reports for every run, split by execution mode.

**The package does not depend on anything under `build/`.** Evidence is
packaged from the committed `evidence/` tree, which is what
`tools/preserve_evidence.py` exists to populate. This mattered: `make_release`
rebuilds `release/` with `rmtree`, so evidence staged inside it would have been
destroyed by the next packaging run.

---

## 10. Reference configuration verification

Verified by observable consequence, not by reading the file back. 19 of 19
checks passed.

| Observable | Measured |
|---|---|
| CPU cycles per frame | **29,780.500** — the exact NTSC figure, pinning `Nes.Region` and both `PpuExtraScanlines` knobs at once |
| scanlines per frame | **261.999**, from 29,780.500 ÷ (341/3) |
| NMI scanline | **241** on every one of 240 frames |
| output surface and PNG | **256 × 240** — no HD pack scaling |
| sprite limit enforced | **3 distinct pixel patterns in 24 frames** on the overloaded scanline: it flickers, which it could not with the limit lifted |
| sprite overflow flag | sets on the overloaded line |
| IRQs | **0**; frame IRQ inhibited, DMC IRQ disabled (invariant 7) |
| `$4018–$401F`, `$4020–$5FFF` | **0 accesses** (invariant 10), under a foreign emulator |
| mapper configuration | Mesen's own header parse: mapper 4, PRG 512 KB, CHR 256 KB, save RAM 8 KB, battery yes |
| determinism | two identical runs reach the same emulated cycle count |

### Two pinned settings shown to be ineffective

Both found by running the tests rather than by reading the configuration.

* **`Cheats.DisableAllCheats=true` does not stop a cheat added through the
  scripting interface.** With the setting on, Mesen accepted
  `emu.addCheat(emu.cheatType.nesCustom, "FFFC:AA")` and the ROM byte at
  `$FFFC` changed from `$43` to `$AA`. It governs cheat files and the cheat
  database only. The real protections are that no cheat file is shipped and
  that authentic mode guards `emu.addCheat`. The contract now records this, the
  test asserts the actual behaviour, and the cheat is cleared afterwards.
* **`Emulation.EmulationSpeed=100` does not throttle `--testRunner`.** Runs
  proceed at 190–294 fps. This is why accelerated execution is not
  overclocking — the cycle counts are identical — and why every report states
  *emulated* seconds rather than elapsed.

### Settings that cannot be independently observed

Recorded as pinned, not as verified: `Nes.ConsoleType`,
`Nes.DisableGameDatabase`, `Nes.RamPowerOnState`,
`Nes.RandomizeMapperPowerOnState`, `Emulation.RunAheadFrames`, and all
`Preferences.*`. Each is listed with its reasoning in `REFERENCE_EMULATOR.md`
§5 and emitted as an `UNVERIFIABLE` line by the run itself.

---

## 11. Remaining limitations and defects

### Open limitations

| | Limitation | Disposition |
|---|---|---|
| 1 | **Controller port 2 cannot be driven under Mesen** — the scripting interface ignores the port argument; every value drives player 1 and `emu.getInput(1)` stays idle. | Not emulation-verified under Mesen. Verified in the project's own emulator and on the hardware checklist. `qualify_integration.lua` **asserts** the limitation, so a Mesen that fixes it fails that check and the gap gets closed rather than forgotten. |
| 2 | **Audio is not verified in the container** — dummy audio device. | Register writes *are* checked against Mesen's own APU state. Listening is on the owner's list. |
| 3 | **Windows and macOS owner instructions are not walked through.** | Every such step marked `[DOCUMENTED]`; the document asks to be corrected. |
| 4 | **Abnormal termination mid-save is untested.** | §8. The highest-value next test. |
| 5 | **DMC DMA cycle stealing is derived, not measured.** | ~20 cycles of a 356-cycle margin. Neither emulator models it. |
| 6 | **jsnes CHR alignment difference.** | Emulator inaccuracy, not a ROM defect. §7. |
| 7 | **OAM DMA classified by burst start.** | A DMA starting in vblank and running past its end records as `vblank`. |
| 8 | **PPU context attribution is approximate** (program-counter range). | Both counts printed, neither asserted on. |

### Defects found and fixed — 15

Five in the recovered implementation, five in tests written during this work,
three in the project's own documentation, and two found while finalising the
release.

| # | Where | Defect |
|---|---|---|
| 1 | `harness.lua` | truncated an over-capacity payload into save RAM **and** wrote the bytes, so a corrupt PNG would be emitted as evidence |
| 2 | `run.py` | truncated a text report at the first NUL despite an explicit length |
| 3 | `harness.lua` | `H.addr` returned nil after `emu.stop`, masking the real error with a type error |
| 4 | `harness.lua` | no execution-mode concept at all, so "nothing was written" was unchecked |
| 5 | `run.py` | wrote the save-RAM payload with `write_text`, inflating 8,188 bytes to 12,283 and breaking the one comparison the channel exists for |
| 6 | `qualify_timing.lua` | classifier used scanline 261 for pre-render; Mesen uses −1, so it was dead code |
| 7 | `qualify_timing.lua` | counted each of OAM DMA's 256 `$2004` writes as independent |
| 8 | `qualify_config.lua` | **a test that could not fail** — divided a figure by itself to "derive" 262 scanlines |
| 9 | `qualify_integration.lua` | recovery pressed `B` once; the controller screen needs a one-second hold, so it reported a ROM fault that did not exist |
| 10 | `qualify_stress.lua` | compared bank shadows against defaults mid-run, which the stress screen changes by design — would have flagged a fault every sample |
| 11 | `dump_symbols.py` | omitted symbols a consumer read; `undefined & 0x7ff` is 0, so the reader silently returned `$0000` |
| 12 | `EMULATOR_ENVIRONMENT.md` | claimed per-screen screenshot capture was not possible; it is, and 17 images prove it |
| 13 | `contract.json` | two settings shared a 27-character reason too terse to review |
| 14 | `preserve_evidence.py` | described only the files it copied, so evidence preserved by an earlier session vanished from the manifest while staying in the tree |
| 15 | release packaging | the first attempt built from a dirty tree, producing build id `EF16151+`; a `+` means nobody else can reproduce the ROM, which is not acceptable release provenance |

Items 8 and 10 are the ones worth dwelling on: both were tests that would have
reported success regardless of the ROM's behaviour. Item 15 was caught by a
warning `make_release.py` already printed — the tooling worked, and the lesson
is to read its output rather than only its exit code.

---

## 12. Local commit identifiers

Branch **`m0b-assignment-004`**, from `095d2ae`. Working tree clean. Not merged
to `main`, not pushed.

| # | Commit | Subject |
|---|---|---|
| 1 | `e2bbed3` | pin and validate the reference emulator configuration |
| 2 | `8c240a2` | move the Mesen reporting transport to stdout, and add execution modes |
| 3 | `cdfc896` | commit the probes that establish the Mesen API facts |
| 4 | `b12d8d6` | add the Mesen qualification scripts |
| 5 | `40188f9` | add PPU access timing instrumentation with controls |
| 6 | `37487ee` | add the qualification orchestrator and the remaining scripts |
| 7 | `cb390e9` | add host and tool tests for the transport and the reference contract |
| 8 | `56506aa` | document the reference emulator, and correct two earlier claims |
| 9 | `6bd6e38` | Assignments 004/004-R/004-F session report (interim) |
| 10 | `eaef8f9` | pass Mesen's `--timeout` and resolve the test-runner ceiling |
| 11 | `67a8aa1` | execute the four outstanding scripts and fix what they found |
| 12 | `ef16151` | preserve qualification evidence and package it for the owner |
| 13 | `7690e69` | orchestrated qualification run, and the evidence it preserved |
| 14 | `9212ef6` | owner validation procedure, and milestone terminology corrected |
| 15 | *this commit* | final release package and handoff |

**The release ROM's source revision is commit 14 (`9212ef68…`)**, which is the
identifier embedded in it. Commit 15 is the packaging revision: it contains
`release/`, and a ROM cannot embed the identifier of the commit that contains
it. §9 sets out the five distinct provenance values.

To put the work on `main` when it is accepted:

```sh
git checkout main && git merge --ff-only m0b-assignment-004
```

---

## 13. Recommendation on M0-C readiness

**Recommend emulator-first acceptance of revised M0-B, subject to owner
validation in the reference emulator. Do not declare M0 complete, and do not
authorise M0-C until that validation returns.**

> **Terminology corrected.** Earlier versions of this report treated physical
> hardware validation as the gate for M0-B, and framed the absence of
> hardware results as the reason to withhold acceptance. That was wrong for
> this project. The approved project is **emulator-first**: physical hardware
> validation and dedicated cartridge manufacturing are deferred to **optional
> M9**. Unperformed physical tests are therefore **not** blocking revised M0-B
> or digital project completion. They remain fully documented as unverified —
> §11 and the list below — and nothing in this report claims otherwise.
>
> What still gates acceptance is the owner running the ROM in the reference
> emulator (§7 of Assignment 004-H, and `EMULATOR_VALIDATION.md`), which needs
> no hardware.

### Explicitly unverified, and deferred to optional M9

Documented, not blocking:

* original NES electrical behaviour;
* physical cartridge operation;
* physical battery-backed retention;
* physical CRT presentation;
* real-silicon timing behaviour, including the CPU/PPU alignment the reference
  configuration pins to one fixed value.

### What is now solid

Every Assignment 004 requirement is met. 820 Mesen assertions across 24 items
and 230 host tests pass. The sustained stress run covers 30.23 emulated minutes in one
continuous process with zero errors, zero missed deadlines and zero invalid PPU
accesses. Native persistence is established across six independent processes by
host-side hashing. Determinism holds, and the ROM differs from the accepted
canonical artifact in exactly 8 bytes that are the build identifier.

The apparatus has also demonstrated it can fail: a negative control that
detects a real in-ROM vblank overrun, fault injection that makes the save
diagnostic report corruption, a mode guard that stops a forbidden write, and
two of its own tests caught because they could not fail.

### Why M0-C should still wait

**Nothing here is evidence about real hardware, and the ROM exists to test real
hardware.** Both emulators agree with each other and with the project's own
model, which raises confidence that the ROM is correct — it says nothing about
whether a cartridge board has the capacity it claims, whether a real MMC3
behaves like the modelled one, or what the true vblank margin is on silicon
where CPU/PPU alignment varies and the reference configuration pins it.

The hardware architecture is **not** locked, and the open questions that
physical validation answers are the ones that would force a change.

### The owner's critical path

**`release/EMULATOR_VALIDATION.md` §9 — the eleven-step owner validation
procedure.** About twenty-five minutes on a PC or Mac. No NES, no cartridge, no
compiler, no Docker, no test harness. That procedure is the whole critical
path; everything below is optional.

Two steps in it carry disproportionate weight:

* **Step 6, the audio check.** The engineering container had a dummy audio
  device, so the audio diagnostic was only ever verified to the extent of its
  register writes and its on-screen state. Nobody has heard this ROM. The
  owner's ears are the only evidence that will ever exist for how it sounds.
* **Step 9, the save-across-restart check.** Automated runs proved this across
  twelve processes, but they did it by scripting; a human quitting and
  reopening the emulator is the version a player would experience.

Also worth reporting: any **wrong instruction** in the Windows or macOS
sections. They are marked `[DOCUMENTED]` because nobody walked through them.

Optional, and deferred to M9: `QUICK_START.md` then `PHYSICAL_VALIDATION.md` on
a real NES, photographing the frame timing screen's red vblank band, and
checking controller port 2 — the one input path no emulator run here could
exercise.

### Recommended next engineering work, in order

1. The mid-write `SIGKILL` persistence test (§8) — the only untested case the
   save format's write ordering was specifically designed for.
2. Measure DMC DMA cycle stealing rather than deriving it.
3. Close the pad-2 gap if a future Mesen fixes `emu.setInput`; the assertion
   already in place will announce it.

**No claim is made that physical NES compatibility has been verified. M0 is not
complete. M1 has not been started.**

---

## 14. Release finalisation — completed

The mechanical steps outstanding at the previous handoff have all been run and
observed.

| Step | Result |
|---|---|
| `make preserve-evidence` | 14 native save files, 55 screenshots, 41 reports; manifest problems: none |
| `make validate` | two clean builds byte-identical |
| `make release-package` | 128 files, build id `9212EF68`, `dirty tree: False` |
| `sha256sum -c SHA256SUMS.txt` | **127 of 127 OK** |
| `make test` | **230 tests, OK** |
| commits 13, 14, 15 | made; working tree clean |

Two defects were found and fixed while finalising:

* **`preserve_evidence.py` described only the files it copied**, not the files
  in the destination. A `make clean` between qualification runs changes what
  `build/nvram` holds, so evidence already preserved from an earlier session
  dropped out of the manifest while remaining in the tree — a manifest
  describing fewer files than it ships with. It now copies what is present and
  then describes the whole destination, marking which entries the run
  refreshed.
* **The first packaging attempt built from a dirty tree**, producing build id
  `EF16151+`. A `+` means the build is not reproducible by anyone else, which
  is not acceptable provenance for a release. The package was discarded,
  `release/` restored to match `HEAD`, and the ROM rebuilt from a verified
  clean tree. `make_release.py` already warned about this; the warning was the
  thing that caught it.

Keeping both sessions' save files made the persistence result stronger than it
was: **ten** byte-identical files across two independent sessions for the five
phases that must not disturb save memory, and three identical at the
blank/erased state.
