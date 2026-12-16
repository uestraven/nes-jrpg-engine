# The reference emulator

How the project uses Mesen 2 as an independent, pinned reference emulator: what
the configuration is, how results get out of a headless run, how instrumented
and authentic execution are kept apart, and what the measurements do and do not
mean.

Companion documents: `docs/hardware/EMULATOR_ENVIRONMENT.md` (why a container,
how the image is built), `docs/architecture/FRAME_TIMING.md` (the vertical blank
budget and its derivation), `docs/hardware/REFERENCES.md` (hardware citations).

Every API fact in this document was **measured** against Mesen 2.1.1 on
**2026-12-05**, by the probe scripts named beside it, and not taken from
documentation or from memory. Mesen's Lua API is largely undocumented for
headless use, and two of the facts below contradict what the project previously
believed.

---

## 1. What is pinned

| | |
|---|---|
| Emulator | Mesen 2.1.1 |
| Archive | `Mesen_2.1.1_Linux_x64.zip` |
| Archive SHA-256 | `7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9` |
| Container base | `ubuntu:22.04` (glibc 2.35) |
| Image tag | `nes-jrpg-mesen:2.1.1` |
| Contract | `config/reference-emulator/contract.json` |
| Settings | `config/reference-emulator/settings.json` (generated) |

`config/reference-emulator/contract.json` lists 23 required settings, each with
the reason it is pinned. `tools/container/build_reference_settings.py` generates
the settings file from it, and `tools/container/validate_config.py` checks a
settings file against it. `tools/container/run.py` runs that validation as a
gate before every test: an unchecked configuration never gets to run an
acceptance test.

**File validation is necessary and not sufficient.** A key Mesen no longer
recognises would sit in the file, pass validation, and change nothing. Section 5
covers what is verified by observation instead.

---

## 2. The Lua sandbox, as measured

Probe: `tools/container/harness/probe_api.lua`. Run it with
`python3 -I tools/container/run.py --script probe_api.lua --mode authentic
--out build/evidence --keep-log`.

### Present and absent

| | |
|---|---|
| **Absent** | `io`, `os`, `package`, `require`, `loadstring` |
| Present | `print`, `dofile`, `loadfile`, `load`, `debug`, `coroutine`, `utf8` |

With no `io` and no `os`, a script cannot open a file, spawn a process, or read
an environment variable. It cannot write its own results to disk.

### Channels out of a headless process

There are exactly two, and the first of them was previously thought not to
exist.

1. **`print` to stdout.** With `--enableStdout`, `print` output reaches the
   process's stdout, which the driver captures. This is the primary reporting
   channel. It touches no emulated hardware and has no size limit.
2. **Cartridge save RAM.** Mesen flushes the battery-backed buffer to an
   8,192-byte `.sav` on clean exit. Writing it from outside the ROM modifies
   emulated hardware, so it is a *supporting* channel only (section 3).

`emu.log` does **not** reach stdout; it feeds Mesen's own log window, which a
headless run never shows. `emu.getLogWindowLog` can read it back, but that is a
round trip inside the process, not a way out of it.

> **Correction to the previous record.** An earlier session concluded that
> "the ONLY channel out of the process is its exit code", and
> `tools/container/mesen_verify.lua` still says so in its header comment,
> which is why that script reports everything through exit codes. That
> conclusion was wrong about `print`. The marker test is in `probe_api.lua`:
> it emits a distinct token through `print`, `emu.log` and `io.write`, and the
> host greps the captured stdout. `print`'s token arrives; `emu.log`'s does
> not; `io.write` does not exist. `mesen_verify.lua` has been left as it is —
> it works, and it is the one script whose exit-code-only design is now a
> deliberate second opinion rather than a limitation.

### Useful entry points

`takeScreenshot` (returns a PNG as a Lua string), `getScreenBuffer`,
`getScreenSize`, `getPixel`, `getState`, `read`/`read16`/`read32`,
`write`/`write16`/`write32`, `addMemoryCallback`, `addEventCallback`,
`setInput`, `getInput`, `getRomInfo`, `createSavestate`, `loadSavestate`,
`reset`, `stop`, `addCheat`, `getScriptDataFolder`.

There is no entry point that writes a file. `getScriptDataFolder` returns a
path, but without `io` nothing can be written to it.

### Event and state facts

* `emu.eventType` has `nmi`, `irq`, `startFrame`, `endFrame`, `inputPolled`,
  `reset`, `scriptEnded`, `stateLoaded`, `stateSaved`, `codeBreak`.
* `emu.getState()` returns a flat table of dotted keys: `ppu.scanline`,
  `ppu.cycle`, `ppu.frameCount`, `cpu.cycleCount`, `cpu.pc`,
  `ppu.mask.backgroundEnabled`, `ppu.statusFlags.spriteOverflow`, and so on.
* The APU channels are named **`square1`** and **`square2`**, not `pulse1` and
  `pulse2`, and a channel's `$4015` enable bit appears as its length counter's
  `enabled` flag — `apu.square1.envelope.lengthCounter.enabled` for the pulse
  and noise channels, `apu.triangle.lengthCounter.enabled` for the triangle.
  There is **no** `apu.dmc.*.enabled`. Probe: `probe_apu.lua`.
* `emu.getScreenSize()` returns `{width = 256, height = 240}`.

### Scanline numbering

Probe: `tools/container/harness/probe_scanline.lua`.

| Scanline | What it is |
|---|---|
| `-1` | pre-render. **Not 261 — there is no scanline 261.** |
| `0`–`239` | visible |
| `240` | post-render idle; the `endFrame` event always fires here |
| `241`–`260` | vertical blank; the `nmi` event fires at 241, dot ~25-33 |

This is not a cosmetic detail. The pre-render line is where an overrunning
vertical-blank update lands *first*, so a classifier written to look for
scanline 261 silently sees nothing there. The first version of
`qualify_timing.lua` had exactly that defect.

### OAM DMA is reported as 256 writes to `$2004`

A `$4014` write is implemented as 256 individual writes to `$2004`, and a
debugger write callback sees every one of them. Any instrumentation that counts
PPU register writes will therefore see ~256 extra accesses per frame on any
screen that uses OAM DMA, and must not mistake them for a VRAM byte budget
overrun. `H.watchPpuWrites` classifies the DMA once, from its `$4014` trigger,
and counts the `$2004` traffic into that burst.

---

## 3. Reporting transport architecture

### Primary channel: stdout

The harness prefixes every line it emits with a sentinel, so its output can be
separated from Mesen's own:

| Sentinel | Carries |
|---|---|
| `@@L ` | one report line |
| `@@M ` | one `key=value` metadata pair |
| `@@B ` | a blob header: `name length crc32` |
| `@@D ` | one 76-character base64 line of the current blob |
| `@@X ` | the final line: the harness's own exit code |

`tools/container/run.py` decodes this. Binary payloads — screenshots, mostly —
go out base64-encoded, with the byte length and a CRC-32 declared in the header.

**No payload is ever silently truncated.** If a decoded blob's length or CRC-32
does not match its header, the driver records a transport problem and **does not
write the bytes as evidence**. Accepting a truncated PNG and calling it a
screenshot is precisely the failure this guards against. The harness's `@@X`
line is also cross-checked against the process exit code: a mismatch, or a
missing `@@X`, means the process died before finishing and the report is not a
complete account of the run.

There is no size limit on this channel. Measured screenshot sizes for the ten
diagnostic screens ran from 987 to 6,499 bytes, but that is a property of those
particular screens, not a guarantee for an arbitrary frame.

### Supporting channel: cartridge save RAM

Layout: byte 0 magic `0x4D`, byte 1 kind, bytes 2–3 payload length big-endian,
bytes 4 onward payload. **Capacity 8,188 bytes.**

Writing it from Lua modifies emulated hardware, so `H.sramEcho` refuses to run
outside instrumented execution. It returns `false` when the payload exceeds
capacity rather than truncating quietly, and the harness reports both the
offered size and the capacity.

Only `transport_check.lua` uses it, which keeps the channel tested — it sends
the same payload over both channels so the host can compare them byte for byte —
without letting it contaminate anything else. In particular **no save-memory
test may use it**, because it would overwrite the bytes under test.

### Why not something cleaner

There is nothing cleaner available. `io` and `os` are absent, no `emu` entry
point writes a file, and `emu.log` does not leave the process. Given that,
stdout is as clean as it gets: it is a host-side channel that leaves the
emulated machine untouched.

---

## 4. Execution-mode isolation

Every harness script must declare its mode before `H.run`:

```lua
H.mode("authentic")        -- or H.mode("instrumented")
```

### Authentic execution

The harness **replaces** `emu.write`, `emu.write16`, `emu.write32`,
`emu.writeWord`, `emu.setState`, `emu.addCheat`, `emu.loadSavestate`,
`emu.setScreenBuffer`, `emu.rewind` and `emu.step` with functions that log the
violation and stop the run with exit code 95. A script cannot write emulated
memory, inject state, add a cheat, load a save state or paint the framebuffer,
even by accident.

What remains is reading memory, reading state, registering callbacks, taking
screenshots, and driving the controller through `emu.setInput` — which is
deliberately **not** guarded, because driving the controller *is* the authentic
path. `emu.reset` is not guarded either: a console reset is something a player
can do, and one of the save invariants is precisely that it must not disturb
save memory.

The guard is not taken on trust. `mode_guard_check.lua` declares authentic
mode, asserts that each forbidden entry point has actually been replaced, shows
that reads, state, screenshots and input still work, and then calls
`emu.write` on purpose. The driver is told to **expect** exit 95, so the item
passes when the guard works and fails when it does not.

### Instrumented execution

The same entry points are permitted, and every call to one is counted. The
count is reported as `mutating_calls` metadata. The driver cross-checks the
declared mode against what the harness reports and fails the item on
disagreement — an "authentic" run with a non-zero mutating-call count is a
transport problem, not a pass.

### Evidence separation

`run.py --out DIR` writes to `DIR/authentic/` or `DIR/instrumented/`, and every
result JSON carries an `evidence_class` field. An instrumented run's evidence is
never interchangeable with an authentic run's, and must never be cited as
describing unmodified gameplay.

A script may make authentic observations and then switch once, with
`H.enterInstrumented(why)`, which records the reason and the frame number so a
reader can see the observations preceded it. There is no way back.

---

### 4a. The instrumented architecture experiments (M1-C)

**Five** scripts run in **instrumented** mode and their evidence is written to
`evidence/instrumented/`. None of it describes unmodified gameplay and none of
it may be cited as doing so.

| Script | Why it must be instrumented |
|---|---|
| `experiment_scroll_seam.lua` | writes PPU memory and `$A000` directly to put the nametables into states the ROM cannot reach, to establish whether the horizontal TILE seam is concealed by the 8-pixel mask |
| `experiment_attr_seam.lua` | additionally writes **CHR ROM** and palette RAM to install a synthetic adversarial fixture — flat and checkerboard tiles whose patterns are identical across palettes — and performs the streaming writes a renderer would, to measure the residual ATTRIBUTE seam |
| `probe_api.lua` | enumerates the emulator's own API surface |
| `review_battle_poses.lua` | **CH002-C.** Writes `bt_pose` directly so every battle character pose can be displayed through the existing renderer. **Five of the ten poses — `walk`, `hurt`, `weak`, `ko`, `victory` — have NO runtime writer in the accepted engine**: no `sta bt_pose` sets them, so no authentic run can reach them and their artwork would otherwise be unexaminable on screen. What this establishes is that the renderer places them correctly when the byte is set, which is a claim about the RENDERER and never about gameplay. The reachable five are qualified authentically by `qualify_world_battle_poses.lua`, and the split between the two scripts is what keeps the two claims apart |
| `qualify_world_overlay_poison.lua` | **M2-E.** Writes the 288 overlay bytes at `$04A2-$05C1` with `$00`, `$FF`, `$AA`, `$55` and an address-dependent pattern, on the PRODUCTION ROM, to make reconstruction observable there. The production build carries no battle-side overlay writer, so without injection its overlay simply keeps exploration's values through a battle and a restoration claim would pass whether or not reconstruction happened. **It never uses the save-RAM transport**, because 021-C §5.3 forbids that in any test claiming NVRAM integrity: the channel would overwrite the bytes under test |

Both experiments answer questions about **the PPU**, not about this engine, and
both predate the production renderer. `docs/decisions/0003` and
`docs/milestones/M1C_ATTRIBUTE_SEAM_GATE.md` cite them as what they are.

The production scrolling evidence is authentic: `qualify_world_player.lua`,
`qualify_scroll_visual.lua` and `qualify_world_stream.lua` are all
controller-driven.

## 5. Reference configuration qualification

`qualify_config.lua` verifies settings by their **observable consequences**.
Results below are from a run on 2026-12-05 that passed 19 of 19 checks.

| Setting | How it was observed | Observed |
|---|---|---|
| `Nes.Region=Ntsc` | CPU cycles per frame | **29780.500**, the exact NTSC figure |
| `PpuExtraScanlinesBeforeNmi=0`, `...AfterNmi=0` | same figure; one extra scanline would add ~113.7 cycles | unchanged |
| 262 scanlines | 29780.500 ÷ (341/3) | **261.999** |
| vertical blank starts at 241 | scanline at every `nmi` event | **241**, every frame |
| NMI inside vertical blank | same | yes |
| `EnableHdPacks=false` | `getScreenSize()` and the PNG IHDR | **256 × 240** |
| `RemoveSpriteLimit=false`, `AdaptiveSpriteLimit=false` | pixel row 124 on graphics page 6, which puts twelve sprites on one scanline | **3 distinct patterns in 24 frames** — the overloaded line flickers, which it could not do if the limit were lifted |
| sprite evaluation active | `ppu.statusFlags.spriteOverflow` | sets on the overloaded line |
| mapper IRQ, APU frame IRQ, DMC IRQ all off | `irq` event count, `apu.frameCounter.inhibitIRQ`, `apu.dmc.irqEnabled` | **0 IRQs**, inhibited, disabled |
| `$4018-$401F`, `$4020-$5FFF` never accessed | read and write callbacks on both ranges | **0 accesses** |
| mapper configuration | Mesen's own header parse | mapper 4, PRG 512 KB, CHR 256 KB, save RAM 8 KB, battery yes |
| persistent memory behaviour | the save chain, section 6 | record survives independent processes |
| `RandomizeCpuPpuAlignment=false`, `RandomizeMapperPowerOnState=false` | the same script run twice must reach the same emulated cycle count | compared by `qualify.py`'s determinism item |
| `DisableAllCheats=true` | `transport_check.lua` offers a cheat and checks the ROM byte | **INEFFECTIVE** — see below |

### Two pinned settings that do not do what their name suggests

Both found by running the tests, not by reading the configuration.

**`Cheats.DisableAllCheats=true` does not stop a cheat applied through the
scripting interface.** Measured 2026-12-06 by `transport_check.lua`: with the
setting on, `emu.addCheat(emu.cheatType.nesCustom, "FFFC:AA")` is accepted and
the ROM byte at `$FFFC` changes from `$43` to `$AA`. The setting evidently
governs Mesen's cheat files and cheat database only.

What actually protects a qualification run is that **no cheat file is shipped
or mounted into the container**, and that **authentic execution replaces
`emu.addCheat` with a guard that fails the run** — asserted by
`mode_guard_check.lua`. The setting is kept because it costs nothing and closes
the file-based path, but it is not the protection. The test now asserts the
real behaviour and clears the cheat afterwards, so instrumentation cannot
outlive the moment it was needed.

**`Emulation.EmulationSpeed=100` does not throttle `--testRunner`.** Runs
proceed at 190–294 frames per second. This is why an accelerated run is not
overclocking — the emulated cycle counts are identical either way — and why
every report states *emulated* seconds rather than elapsed seconds.

### Settings that cannot be independently observed

Recorded so the qualification does not imply more coverage than it has.

* **`Nes.ConsoleType=Nes001`** — no behaviour distinguishes NES-001 from
  NES-101 for this ROM.
* **`Nes.DisableGameDatabase=true`** — the diagnostic ROM is in no database, so
  there is nothing for an override to change.
* **`Nes.RamPowerOnState=AllZeros`** and **`RandomizeMapperPowerOnState`** —
  reset clears RAM and programs every mapper register before anything reads
  them, so the power-on fill is unobservable from inside the ROM. Independence
  from startup state is tested in the purpose-built emulator, which boots from
  three different fills.
* **`Emulation.EmulationSpeed=100`** — host-side pacing. Measured fact:
  `--testRunner` is **not** throttled by it. Runs proceed at 190–270 frames per
  second. This is why an accelerated run is not overclocking — the emulated
  cycle counts are identical either way — and why reports state *emulated*
  seconds rather than elapsed seconds.
* **`Emulation.RunAheadFrames=0`** — re-simulation leaves no trace a script can
  read.
* **`Preferences.*`** — update checks, auto save states, rewind and single
  instance are host-application behaviour with no emulated consequence.

---

## 6. What the qualification suite covers

`python3 -I tools/container/qualify.py --out build/evidence`, or
`make mesen-qualify`. Each item is a separate Mesen process with its own
isolated work directory and its own empty save directory.

| Item | Mode | What it establishes |
|---|---|---|
| `probe_api` | authentic | the sandbox's actual capabilities |
| `qualify_config` | authentic | section 5 |
| `qualify_screens` | authentic | all ten screens, with a real PNG of each |
| `qualify_diag` | authentic | every self-test run to completion |
| `qualify_timing` | authentic | PPU access classification, both controls |
| `qualify_integration` | authentic | controller-driven integration |
| `mode_guard_check` | authentic | the mode guard works (expects exit 95) |
| `qualify_save` × 6 | authentic | native persistence across processes |
| `qualify_session` | authentic | a representative owner session |
| `qualify_stress` | authentic | the long integrated run |
| `transport_check` | instrumented | transports, and fault injection |

The save chain is the part that cannot be done inside one process: `write`
produces a `.sav`, `verify` reads it back in a **fresh** process, and
`untouched`, `reset` and `protect` each run in their own process against a copy
and must leave it **byte-identical**, which `qualify.py` checks by hashing.

---

## 7. PPU access timing: semantics and limits

### Why a blanket rule would be wrong

"A PPU register write outside vertical blank is a defect" is wrong in two
directions: a write with rendering **disabled** is safe at any scanline, which
is how every forced-blank redraw in this ROM works; and `$2000` and `$2005`
writes during active rendering are a legitimate technique, not a fault.

So `H.classifyPpuAccess` sorts every access into six classes, and only two are
violations:

| Class | Condition | Verdict |
|---|---|---|
| `vblank` | scanline 241–260 | permitted |
| `blanked` | rendering disabled | permitted |
| `postrender` | scanline 240, rendering on | permitted: no fetches occur |
| `prerender` | scanline −1, rendering on | **violation**: the vblank flag has cleared and the next frame's fetches have begun |
| `raster-ok` | active rendering, `$2000` or `$2005` | permitted |
| `raster-bad` | active rendering, `$2003`/`$2004`/`$2006`/`$2007` | **violation** |

Register decoding uses the PPU's three-bit select, so `$3FFF` classifies exactly
as `$2007` and `$2FF5` as `$2005`. There are controls for both mirrors.

### Callback timing semantics

Mesen invokes a write callback for the CPU write as it happens, so
`emu.getState()` inside the callback reports the scanline and dot the write
landed on. The callback does **not** fire for Lua-originated `emu.write` calls,
so the watcher sees ROM behaviour only.

### Controls

A detector that only ever reports violations cannot be shown not to
over-report, and one that never reports anything cannot be shown to work at
all. Both directions are covered:

* **Synthetic**, in `qualify_timing.lua` section A: 19 fabricated
  `(address, scanline, rendering)` tuples with their expected verdicts — 6
  violations and 13 legitimate cases, including both mirrors and a VRAM write
  at pre-render with rendering *off*, which must come back `blanked`.
* **Positive, on real traffic**: the menu and the nine non-timing screens must
  produce zero violations.
* **Positive, on real traffic**: a forced-blank screen redraw writes **4,149**
  accesses with rendering off — far more than the 96-byte vblank budget — and
  must be reported as legitimate.
* **Negative, on real traffic**: the frame timing screen is the project's
  deliberate over-commit, and the instrumentation is **required** to notice it.

### Measured results, 2026-12-05

Steady-state VRAM traffic per frame, `$2007` writes only, against the
documented 96-byte budget. All nine screens: **zero** `raster-bad`, **zero**
`prerender`, no OAM DMA started during active rendering.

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

The frame timing screen, swept across its operator-selected VRAM load:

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

Three things to read out of this, carefully.

1. **The instrumentation detects a real overrun**, from scanline 61 to 77
   actual bytes per frame. That is the negative control passing.
2. **The screen's own traffic is larger than its VRAM/FR figure.** The figure
   counts only the operator-selected load; the screen also animates a sprite
   canvas, scrolls every frame and keeps audio running. At a configured 0 bytes
   it is already writing 29.
3. **This does not contradict `Q_BUDGET_BYTES = 96`,** and it is not a defect.
   The budget in `FRAME_TIMING.md` is derived for a vertical blank whose other
   costs are the standard ones; the frame timing screen deliberately spends more
   than that elsewhere in its NMI. The project's **own** emulator predicts the
   same crossing point: its table gives 1,814 vblank-critical cycles at a
   configured 16 bytes and 3,928 at 128, which is 18.9 cycles per configured
   byte, so 48 configured bytes implies 2,419 cycles against a 2,273-cycle
   window. Two independent models agree on where the screen starts to overrun.
   What is new is that the intermediate steps are now characterised, where the
   existing table lists only "default" and "max load".

**An overrun of the vertical blank window is not the same thing as a missed
frame.** `missed_count` stayed at 0 at every step, including 128 bytes: the
update still completes, just too late, which corrupts the picture rather than
dropping a frame. Both figures are reported for that reason.

### Limitations of these measurements

* **Context attribution is approximate.** A write is attributed to the NMI when
  its program counter lies in the handler's address range, so a routine the
  handler calls outside that range is attributed to the main thread. Both
  counts are printed; neither is asserted on.
* **OAM DMA is classified by its start**, not its finish, so a DMA that begins
  inside vertical blank and runs past the end of it is recorded as `vblank`.
* **One emulator's model.** None of this says anything about a real PPU's
  tolerance, and nothing about CPU/PPU alignment, which the reference
  configuration pins to one fixed value on purpose. Real hardware varies.
* The watcher calls `emu.getState()` per access, which is affordable for runs
  of a few hundred frames and not for runs of a hundred thousand. The long
  stress run deliberately installs no watcher.

---

## 8. Known limitations

### `emu.setInput` ignores its port argument

Measured with `tools/container/harness/probe_pad2.lua`: for every port value
0, 1, 2 and 3, the input reaches **player 1** only, and `emu.getInput(1)` stays
idle throughout.

Consequence: **controller port 2 is not emulation-verified under Mesen.** It
*is* verified under the project's own emulator — see the pad-2 assertion in
`tests/test_emulated.py` — and it is on the physical validation checklist.
`qualify_integration.lua` asserts the limitation rather than assuming it, so a
future Mesen that fixes it will make that check fail and the coverage gap will
get closed instead of being forgotten.

### A Mesen process in this container dies after about 100 seconds

**RESOLVED 2026-12-05.** `--testRunner` enforces a wall-clock timeout that
defaults to **100 seconds**. Pass **`--timeout=N`**, in seconds.

```
/opt/mesen/Mesen --enableStdout --timeout=900 --testRunner script.lua rom.nes
```

### Evidence, by class

The two are kept apart deliberately, because they were obtained differently and
support different things.

**Source-confirmed** — read from the tagged Mesen 2.1.1 source by the project
architect, at `UI/Utilities/CommandLineHelper.cs` and
`UI/Utilities/TestRunner.cs`:

* `TestRunnerTimeout` defaults to **100**.
* `ProcessCommandLineArgs` recognises `timeout=` followed by an integer.
* `TestRunner` compares `Stopwatch.ElapsedMilliseconds` against the timeout
  multiplied by 1,000 — so the unit is wall-clock seconds.
* The argument is **omitted from `GetAvailableSwitches`**, which is why it does
  not appear in `--help` and why five guessed spellings all failed here.
* The test-runner loop imposes **no fixed frame ceiling**.

**Experimentally verified** — measured in this container, with the bare probe:

| Invocation | Frames | Wall clock | Exit |
|---|---|---|---|
| default (no `--timeout`) | 29,400 of 60,000 | 100 s | 255 |
| **`--timeout=900`** | **60,000 of 60,000** | **202 s** | **0** |

The pinned binary therefore behaves as the tagged source describes, so no
binary-provenance investigation was needed. `tools/container/ceiling_probe.sh`
reproduces both rows; set `MESEN_TIMEOUT=100` to get the failure back.

### Correction to this project's own earlier diagnosis

Two successive diagnoses here were wrong, and both are recorded because the
reasoning errors are instructive.

1. First this section said "a ~100 second wall-clock ceiling" — **correct**,
   but asserted without a mechanism and mixed in with a run that does not fit.
2. Then it was changed to "a ~30,000-frame limit", on the grounds that the bare
   probe stopped at exactly 29,400 four times while wall clock varied 100-104 s.
   That was **wrong**. The frame count was reproducible only because the
   workload, and therefore the host throughput, was identical across those four
   runs; the varying 100-104 s was the real signal and it was explained away.

The lesson worth keeping: a figure that is reproducible across runs of the
*same* workload says nothing about which variable is causal. The three runs
that mattered were the ones with *different* throughput — 42, 268 and 294 fps —
and all three stopped at ~100 s.

### Hypotheses eliminated before the answer was found

Recorded so nobody repeats them. Each was tested directly:

| Hypothesis | How it was tested | Result |
|---|---|---|
| this project's harness | 7-line bare probe, no harness at all | dies identically |
| `xvfb-run` | long-lived `Xvfb` + `DISPLAY` instead | no change |
| `print` volume | probe printing nothing until the end | also dies |
| software rendering cost | `--noVideo --noAudio` | no change |
| `qualify_timing`'s early death | — | see below |
| five spellings of the switch | `--testRunnerTimeout` with `3600`, `5`, `=5`, lowercase, single-dash | none took effect |

The switch could not be found by inspection either: Mesen's `--help` opens the
GUI and hangs under Xvfb, and the `help.txt` baked into the image at build time
contains only an `XOpenDisplay failed` exception because the build had no
display. Reading the source was the only route, which is a reasonable thing to
reach for sooner next time.

`qualify_timing`'s 4,207-frame stop is explained by the same timeout: that run
installed a PPU watcher calling `emu.getState()` on every PPU access, which cut
throughput to ~42 fps, so 100 seconds bought only 4,207 frames. No second cause
is needed, and the earlier speculation about an out-of-memory abort was
unnecessary.

### Coordinating the timeout layers

Four layers now, and the ordering matters: only Mesen can flush the harness
report and the save file on its way out, so every outer layer must be slower
than Mesen's own timeout. `run.py` derives all of them from one `--timeout`:

| Layer | Value | Margin |
|---|---|---|
| Mesen `--timeout=N` | `N` | — |
| shell `timeout` | `N + 60` | 60 s |
| Python `subprocess` | `N + 180` | a further 120 s |
| harness frame budget | per script | — |

Each run's evidence JSON records all three numbers under `timeouts`.

### The original observations, for the record

All 2026-12-05, all exit 255 with **empty stderr**:

| Run | Harness | Frames reached | Wall clock | fps |
|---|---|---|---|---|
| `qualify_timing` | yes | 4,207 | 100.6 s | 42 |
| `qualify_stress` | yes | 27,000 of 109,000 | 100.6 s | 268 |
| bare probe, `xvfb-run` | **no** | 29,400 of 60,000 | 100 s | 294 |
| bare probe, long-lived `Xvfb` | **no** | 29,400 of 60,000 | 104 s | 283 |
| bare probe, silent until the end | **no** | < 40,000 (printed nothing) | ~100 s | — |
| bare probe, `--noVideo --noAudio` | **no** | 29,400 of 60,000 | 100 s | 294 |
| bare probe, per-10-frame logging | **no** | **last line 29,740** | ~100 s | — |

The bare probe used for every row above, which is what ruled out this
project's own code, is seven lines:

```lua
local n = 0
emu.addEventCallback(function()
  n = n + 1
  if n % 600 == 0 then print("@@TICK " .. n) end
  if n >= 60000 then print("@@DONE " .. n); emu.stop(0) end
end, emu.eventType.endFrame)
```

In each failing row Mesen exits 255 having written nothing after its last good
line, so the harness's `@@X` line never arrives. The driver reports that as an
incomplete run rather than a pass, which is how the truncated stress run was
correctly classified at the time.

With `--timeout=900` the same probe reaches `@@DONE 60000` and exits 0.

### Audio is not verified in the container

The audio device is a dummy. The audio diagnostic is verified to the extent of
its register writes — which **is** checked against Mesen's own APU state, not
just the ROM's shadows — and its on-screen state.

### Other limitations

* `--testRunner` does not render to a window, so a virtual-display capture of a
  headless run is blank. Screenshots come from `emu.takeScreenshot()`.
* Mesen shows a modal first-run configuration wizard when no settings file
  exists, and it blocks `--testRunner` indefinitely with no output. The
  reference settings file suppresses it.
* Xvfb provides no GL driver; Mesa's software rasteriser is required or Mesen
  hangs during renderer initialisation.
* Mesen's keyboard bindings are opaque auto-assigned key codes, so GUI-mode
  keyboard automation is not used. All input goes through `emu.setInput`.

---

## 9. Scripts

All under `tools/container/`.

| File | Purpose |
|---|---|
| `mesen.sh` | build the image; the original exit-code-only verification |
| `mesen_verify.lua` | that verification; a deliberate exit-code-only second opinion |
| `Dockerfile.mesen` | the pinned image |
| `build_reference_settings.py` | generate the settings file from the contract |
| `validate_config.py` | check a settings file against the contract |
| `gen_lua_symbols.py` | emit the symbol prelude from the build's map and debug files |
| `run.py` | run one harness script; decode the transport; write evidence |
| `qualify.py` | run the whole suite; the save chain; host-side comparisons |
| `harness/harness.lua` | the harness: transport, modes, input, PPU instrumentation |
| `harness/probe_*.lua` | the capability probes that establish section 2 |
| `harness/qualify_*.lua` | the qualification scripts |
| `harness/mode_guard_check.lua` | the mode-guard isolation evidence |
| `harness/transport_check.lua` | transport round trip and fault injection |

A note for anyone writing a harness script: the driver concatenates the symbol
prelude, the `ARGS` table, `harness.lua` and the script into **one Lua chunk**,
so `harness.lua`'s file-local variables are in scope in the script. Do not
declare locals named `held1`, `held2`, `lines`, `failures` or `mode`; use the
`H.*` functions instead.
