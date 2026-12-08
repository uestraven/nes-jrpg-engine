# Independent emulator environment

**Outcome: Mesen 2 now runs, headlessly and reproducibly, in a container, and
verifies the diagnostic ROM independently of this project's own emulator.** The
glibc blocker recorded in M0-A as blocker B2 is resolved.

```sh
make mesen-verify      # headless verification, result in the exit code
make mesen-capture     # boot the ROM and capture the screen to a PNG
tools/container/mesen.sh rominfo   # Mesen's own parse of the ROM header
```

## 1. What was evaluated

| Option | Available | Outcome |
|---|---|---|
| **Docker** | yes — client and daemon 25.0.18, with network access | **selected** |
| Podman, buildah, nerdctl, apptainer | no | not installed |
| User namespaces for rootless containers | available (`max_user_namespaces` = 125103) | not needed; Docker works |
| Host Mesen 2 | no | needs glibc 2.34/2.32/2.29; host has 2.26 |
| Host SDL2 | no | not installed and not installable without root |
| Host X server / Xvfb | no | not installed |
| Base image | **ubuntu:22.04** (glibc 2.35) | pinned |
| Mesen release | **2.1.1**, `Mesen_2.1.1_Linux_x64.zip` | pinned by sha256 |

## 2. Pinning

| Item | Value |
|---|---|
| Base image | `ubuntu:22.04` |
| Mesen release | 2.1.1 |
| Archive | `Mesen_2.1.1_Linux_x64.zip` |
| Archive sha256 | `7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9` |
| Image tag | `nes-jrpg-mesen:2.1.1` |

The archive is **not** downloaded during the image build. It is fetched once on
the host, its hash verified by `mesen.sh build`, and passed into the build
context — so the image is reproducible from a known artifact and the build needs
no network. Every run uses `--network none`.

## 3. Four problems, and how each was found

Worth recording because none of them produced a useful error message.

### 3.1 glibc — the original blocker

Mesen 2.1.1's Linux binary needs `GLIBC_2.34`, `GLIBC_2.32` and `GLIBC_2.29`.
Ubuntu 22.04 provides 2.35. Solved by the container. *How it presented:* a clear
dynamic-linker error. The only one of the four that said what was wrong.

### 3.2 No GL driver under Xvfb — silent hang

Mesen started, created 21 threads, and sat at 2% CPU forever. Xvfb provides no
hardware GL, and without a software rasteriser the renderer never finished
initialising.

Solved with `libgl1-mesa-dri`, `libglx-mesa0`, and `LIBGL_ALWAYS_SOFTWARE=1`
plus `GALLIUM_DRIVER=llvmpipe` in the image.

*How it was found:* by elimination — `ldd` showed every native library
resolving, and the process was alive but idle.

### 3.3 The first-run wizard — silent hang, and the real culprit

Even with GL fixed, Mesen still hung at 2% CPU with no output, **including with
`--testRunner`**. The cause was a **modal first-run configuration dialog**:
Mesen shows it when no settings file exists, and it blocks the headless path
indefinitely.

*How it was found:* by capturing the virtual display with `xwd` and looking at
it. Nothing else would have revealed it — there is no log line, no stderr, no
exit. The screenshot showed a "Mesen - Emulator Configuration / Please take a
moment to perform Mesen's initial setup" dialog waiting for a click.

Solved by seeding a minimal settings file
(`tools/container/settings.seed.json`); its mere presence suppresses the wizard.
Verified: with the seed, `emu.stop(42)` returns exit code 42 in seconds.

**This is the single most useful thing in this document.** Anyone automating
Mesen headlessly will hit it, and the symptom looks exactly like a container
problem.

### 3.4 The Lua sandbox — no file output

Mesen sandboxes the Lua environment in `--testRunner` mode:

* **no `io` library** — `type(io)` is not `"table"`, so a script cannot write a
  results file anywhere, including the folder `emu.getScriptDataFolder()`
  returns;
* **`dofile` cannot read from disk**, so a script cannot load a generated symbol
  table either;
* **`emu.log()` does not reach stdout**, even with `--enableStdout`. That switch
  mirrors Mesen's own internal log, not the script's.

Consequences for the design, all of them worked around rather than wished away:

* **The only channel out of a headless run is the process exit code.** Every
  check reports through `emu.stop(code)`, and `mesen.sh` decodes the codes into
  sentences.
* **Symbol addresses are injected as a prelude.**
  `tools/container/gen_lua_symbols.py` emits a `SYM = { ... }` table from the
  build's own map and debug files, and `mesen.sh` concatenates it in front of the
  script. Nothing about the ROM's layout is hard-coded in Lua.
* **`--testRunner` does not render.** Screenshots need GUI mode. See §6.

## 4. API facts established by experiment

The shipped Lua API documentation (embedded in the binary) lists function names
and descriptions but not the enum values or the state-table shape. These were
determined by running probe scripts that encoded their findings in the exit code:

| Fact | Value | How |
|---|---|---|
| CPU memory view | `emu.memType.nesMemory`, addressed with **CPU addresses** | read `$0000` (the ROM's `frame_count`) across frames and found the view whose value moved |
| PPU memory view | `emu.memType.nesPpuMemory`, addressed with **PPU addresses** | read `$2042`, which holds the `N` of `NES JRPG ENGINE`, and checked for tile 46 |
| Frame event | `emu.eventType.endFrame` fires | callback incremented a counter |
| Input event | `emu.eventType.inputPolled` fires; `emu.setInput(table, 0)` must be called from it | driving the menu worked |
| Execution breakpoints | `emu.callbackType.exec` with `emu.addMemoryCallback(fn, type, addr, addr, emu.cpuType.nes, emu.memType.nesMemory)` | armed at the ROM's `nmi_handler` address and observed firing |
| `emu.getState()` | a flat table of 50+ internal keys; **no documented `pc` path** | the five obvious paths all returned nothing usable, so the PC check was replaced with a PPU-palette check and an exec breakpoint, both of which use documented APIs |

## 5. What the workflow verifies

`make mesen-verify` runs one headless session performing seven checks and
reporting the first failure through the exit code.

### Mesen's own reading of the ROM header

Mesen parses the NES 2.0 header with its own code, so this is an independent
confirmation of every field the hardware contract declares:

```
[iNes] NES 2.0 file: Yes
[iNes] Mapper: 4 Sub: 0
[iNes] PRG ROM: 512 KB
[iNes] CHR ROM: 256 KB
[iNes] CHR RAM: 0 KB
[iNes] Work RAM: 0 KB
[iNes] Save RAM: 8 KB
[iNes] Mirroring: Horizontal
[iNes] Battery: Yes
```

(`Mirroring: Horizontal` is Mesen reporting the header's hardwired-layout bit,
which is irrelevant for mapper 4 — the MMC3 controls mirroring at runtime, which
the mirroring diagnostic verifies. Not a discrepancy.)

### The checks

| # | Check | Exit code on failure |
|---|---|---|
| 1 | Boots and draws the menu, read back from Mesen's nametable | 10 |
| 2 | Background and sprite rendering enabled | 11 |
| 3 | Vblank NMI enabled | 12 |
| 4 | PPU palette memory holds the ROM's default palette | 50 |
| 5 | Execution observed at the NMI handler address (exec breakpoint) | 51 |
| 6 | PRG bank test: 128 pass / 0 fail | 20/21/22 |
| 7 | CHR bank test: 1,152 pass / 0 fail | 30/31/32 |
| 8 | Mirroring: 4 of 4 alias checks | 40 |

Current result: **all pass**.

Checks 6 and 7 matter most, because they are performed by Mesen's independent
MMC3 implementation. Check 7 in particular resolved the jsnes disagreement — see
`docs/hardware/JSNES_DISCREPANCY.md`.

## 6. Per-screen screenshot capture IS automated

> **This section previously said the opposite.** It recorded that per-screen
> capture in the container was not automated and not practical. That conclusion
> rested on one true observation and one wrong inference. Corrected
> 2026-12-05; the superseded reasoning is kept below because it explains why
> the obvious approaches do not work.

**What is true:** `--testRunner` does not render to a window, so an X11 capture
of a headless session is a uniformly black image. And Mesen's GUI key bindings
really are opaque integer key codes assigned by its own auto-configuration
(observed: A=4097, B=4096, Up=4125, Down=4124, Left=4123, Right=4122,
Start=4107, Select=**unbound**), with no documented mapping to X11 keysyms, so
`xdotool` cannot be aimed at them.

**What was wrong:** the inference that a frame therefore cannot be captured.
`emu.takeScreenshot()` renders the current frame and returns it as a PNG in a
Lua string, independently of whether anything is on a display. Combined with
`emu.setInput` for navigation and the stdout reporting channel for exfiltration,
the whole capability falls out:

```
python3 -I tools/container/run.py --script qualify_screens.lua \
    --mode authentic --out build/evidence
```

Measured on 2026-12-05: one run navigated the menu with the controller, entered
all ten diagnostic screens, and produced **17 genuine 256 × 240 PNGs** — the
menu, each of the ten screens, the five further graphics pages and the
controller screen under load — alongside 123 passing content assertions, in 3.2
seconds. Each image's byte length and CRC-32 are declared by the harness and
checked by the driver, so a truncated capture is reported rather than written.

See `docs/architecture/REFERENCE_EMULATOR.md` for the transport, and §7 below
for the desktop procedure, which remains the right tool for interactive work.

## 7. Desktop procedure, for the project owner

Mesen 2 on a desktop needs none of the above workarounds. For capturing
individual diagnostic screens, or for debugging:

1. Download Mesen 2.1.1 for the platform in use from
   `https://github.com/SourMesen/Mesen2/releases/tag/2.1.1`.
2. Run it and complete the first-run wizard (the dialog that blocks headless
   automation is harmless interactively).
3. **File → Open** and select `m0-diagnostics.nes` from the release package.
4. Navigate with the keyboard; the wizard's arrow-key layout is the default.
5. Capture with **Tools → Take Screenshot**, or the host OS screenshot key.
6. For register-level inspection: **Debug → Debugger**, and **Debug → PPU
   Viewer** for nametables, CHR banks and palettes. The PPU viewer is the
   quickest independent confirmation that CHR banking is selecting what the CHR
   test says it is.

Desktop Mesen is also the right tool if a physical test fails and the question
is whether the ROM or the cartridge is at fault: run the same ROM in Mesen, and
if the diagnostic passes there and fails on hardware, the cartridge is implicated.

## 8. Reproducing the environment from scratch

```sh
# 1. Fetch the pinned Mesen release once (needs network)
mkdir -p /tmp/mesen-dl
curl -sL -o /tmp/mesen-dl/Mesen2.zip \
  https://github.com/SourMesen/Mesen2/releases/download/2.1.1/Mesen_2.1.1_Linux_x64.zip
sha256sum /tmp/mesen-dl/Mesen2.zip
# expect 7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9

# 2. Build the image (hash is verified; no network used inside the build)
tools/container/mesen.sh build

# 3. Verify
make build
make mesen-verify
```

`make mesen-verify` and `make mesen-capture` both fail with a clear message, and
never silently pass, when docker or the image is unavailable.

## 9. Limitations of this environment

* **It is still an emulator.** Mesen is accuracy-focused and independently
  implemented, which makes agreement with this project's emulator meaningful —
  but two emulators agreeing is not hardware. Physical validation remains
  mandatory.
* Audio is not verified. The container uses a dummy audio device; the audio
  diagnostic is verified only to the extent of its register writes.
* Rendering is software-rasterised, so nothing here says anything about CRT
  behaviour, overscan or the sprite-per-scanline limit as displayed.
* Mesen's own NES DB may apply per-game overrides to known ROMs. This ROM is not
  in any database, so no override can apply — but a future build with a
  colliding hash theoretically could.
