# Running the diagnostic ROM in an emulator

How to run `m0-diagnostics.nes` on your own computer, in the same emulator the
engineering work used as its reference. No compiler, no Docker, no engineering
tools — download one program, open one file.

This is **not** a substitute for running the ROM on a real NES. An emulator
cannot tell you whether a cartridge board works. It is useful for three things:
seeing what the ROM is supposed to look like before you test hardware, checking
whether a hardware failure is the ROM's fault or the board's, and capturing
screenshots to send back with a defect report.

`QUICK_START.md` covers the real console. `PHYSICAL_VALIDATION.md` is the full
hardware procedure.

---

## How confident to be in each instruction

The project's honesty rules apply to this document too, so every section says
which it is.

| Marker | Means |
|---|---|
| **[VERIFIED]** | the engineering agent did exactly this and observed the result |
| **[DOCUMENTED]** | taken from the emulator's own release notes and file layout; **not** performed on that operating system by the engineering agent |

Everything the engineering work actually ran was **Linux x86-64 Mesen 2.1.1
inside a container, driven from scripts**. No Windows machine and no Mac was
used at any point. The Windows and macOS steps below are therefore
**[DOCUMENTED]**: they are the standard procedure for those builds, and they
are the best available instructions, but nobody has walked through them. If a
step is wrong, that is worth reporting — see §9.

---

## 1. Get Mesen 2.1.1 **[DOCUMENTED]**

Use this exact version. Later versions will probably work, but 2.1.1 is the one
every engineering measurement was taken with.

Download page: <https://github.com/SourMesen/Mesen2/releases/tag/2.1.1>

Scroll to **Assets** at the bottom and pick the file for your machine:

| Your computer | File to download |
|---|---|
| Windows, any PC from the last decade | `Mesen_2.1.1_Windows.zip` |
| Mac with an Apple M1/M2/M3/M4 chip | `Mesen_2.1.1_macOS_ARM64.zip` |
| Mac with an Intel processor | `Mesen_2.1.1_macOS_x64.zip` |
| Linux, normal PC | `Mesen_2.1.1_Linux_x64.zip` |
| Linux, ARM machine | `Mesen_2.1.1_Linux_ARM64.zip` |

**Which Mac do I have?** Apple menu → **About This Mac**. If it says "Chip:
Apple M…" take ARM64; if it says "Processor: Intel…" take x64.

The Linux x64 archive is the one the engineering work used, and its SHA-256 is
**[VERIFIED]** as
`7a9947575cc198209f743fef83fb2b702b786ea705506bdf3f2aea01ab7c1ce9`.
The other archives' hashes have not been checked here.

### Windows **[DOCUMENTED]**

1. Right-click the downloaded `.zip` → **Extract All…**
2. Open the extracted folder and double-click **`Mesen.exe`**.
3. Windows may show "Windows protected your PC" because the program is not
   code-signed. Click **More info** → **Run anyway**. This is expected for a
   free emulator and is not a sign of a problem.
4. Nothing is installed; delete the folder when you are done.

### macOS **[DOCUMENTED]**

1. Double-click the `.zip` to extract it, then drag **Mesen** to
   **Applications**.
2. The first launch will be blocked because the app is not notarised.
   **Right-click** (or Control-click) the app → **Open** → **Open** again in
   the dialog. Using right-click → Open is what lets you past the warning;
   double-clicking will not offer the option.
3. On macOS 13 or later you may instead need **System Settings → Privacy &
   Security**, scroll down, and click **Open Anyway** next to the message about
   Mesen.

### Linux **[DOCUMENTED, with one verified detail]**

1. Extract the archive and make the binary executable:
   `chmod +x Mesen`
2. Run `./Mesen`.

**SDL2 is required on Linux.** This is **[VERIFIED]** — the engineering
container will not start Mesen without it. Install it with your package
manager:

| Distribution | Command |
|---|---|
| Ubuntu, Debian, Mint | `sudo apt install libsdl2-2.0-0` |
| Fedora | `sudo dnf install SDL2` |
| Arch | `sudo pacman -S sdl2` |

Also **[VERIFIED]**: Mesen needs working graphics drivers. In a headless or
virtualised environment with no GPU it hangs while starting its renderer unless
a software renderer is forced. On a normal desktop this does not arise.

Windows and macOS builds bundle what they need; no extra install.

---

## 2. First run **[DOCUMENTED]**

Mesen shows a short setup wizard the first time. Accept the defaults — the
keyboard layout it offers is the one assumed below.

**[VERIFIED]** aside: this wizard is what made automated testing awkward. It
blocks a scripted run forever with no message. Interactively it is harmless.

---

## 3. Load the ROM **[DOCUMENTED]**

**File → Open**, then select `m0-diagnostics.nes` from this package.

The main menu appears immediately: the title `NES JRPG ENGINE`, the subtitle
`HARDWARE DIAGNOSTICS`, a build identifier, and ten entries from
`SYSTEM STATUS` down to `STRESS TEST`.

**[VERIFIED]** — this is what the engineering runs produced, and
`evidence/screenshots/authentic/qualify_screens-menu.png` in this package is an
actual capture of it. Compare your screen with that image; they should match
apart from the build identifier.

---

## 4. Controls

### Keyboard **[DOCUMENTED]**

Mesen's default NES layout:

| NES button | Key |
|---|---|
| D-pad | arrow keys |
| A | X |
| B | Z |
| Start | Return |
| Select | Right Shift |

To check or change them: **Settings → Input**, then the gear icon beside
*Player 1*.

**[VERIFIED]** caveat worth knowing if you ever script Mesen: its key bindings
are stored as opaque numeric codes with no documented mapping, and **Select was
unbound** in the configuration the container generated. If Select does nothing
in the audio or save screens, bind it by hand in **Settings → Input**.

### A USB or Bluetooth controller **[DOCUMENTED]**

1. Plug the controller in, or pair it over Bluetooth, **before** starting Mesen.
2. **Settings → Input**, set *Player 1* to your controller.
3. Click the gear icon, then click each NES button in turn and press the
   physical button you want mapped to it.

Any controller the operating system recognises will work; there is nothing
NES-specific about it. An 8BitDo-style pad with a real D-pad is more pleasant
than an analogue stick for the controller test.

**Not verified at all:** no physical controller was used in this project. The
engineering runs drove input through the emulator's scripting interface.
Relatedly, **controller port 2 could not be exercised** in the reference
emulator — its scripting interface ignores the port argument — so pad 2 is
verified only in the project's own test emulator and on real hardware.

---

## 5. Match the reference settings **[DOCUMENTED procedure, VERIFIED values]**

The engineering measurements were taken with 23 settings pinned. The two that
matter most are **on by default in Mesen and must be turned off**, because they
change what you would see.

In **Settings → Emulation** and **Settings → Video**:

| Setting | Must be | Why |
|---|---|---|
| Region | **NTSC** | the ROM is NTSC-only |
| Remove sprite limit | **off** | leaving it on hides a deliberate demonstration — see below |
| Adaptive sprite limit | **off** | same |
| Extra scanlines before/after NMI | **0** | these overclock the console and would give the ROM time a real NES does not have |
| Enable HD packs | **off** | **Mesen's default is ON**; it would replace the ROM's own graphics |
| Run-ahead frames | **0** | re-simulates frames and would distort timing |
| Disable all cheats | **on** | |

The full list with the reason for each is
`evidence/reference-emulator/contract.json` in this package.

**Why the sprite limit matters.** Graphics page 6 deliberately puts twelve
sprites on one scanline. Real NES hardware draws at most eight per scanline, so
four drop out, and the ROM rotates which four — producing visible flicker. That
flicker is **correct behaviour** and the screen says so. With the sprite limit
removed, all twelve render steadily and you lose the demonstration. **[VERIFIED]**
— the engineering run measured the flicker to confirm the limit was active, by
checking that the pixels on that scanline change from frame to frame.

---

## 6. What to look at **[VERIFIED]**

Every screen below was captured during the engineering runs; the images are in
`evidence/screenshots/authentic/`. Compare yours against them.

| Menu entry | What it should show |
|---|---|
| SYSTEM STATUS | configured values and measured values, kept visibly separate, and a line stating the configured ones are *not detected* |
| GRAPHICS TEST | six pages, L/R to move between them; page 6 flickers, correctly |
| CONTROLLER TEST | every button lighting up as you press it; hold B for one second to leave |
| AUDIO TEST | five channels plus a combined test; A plays, Select stops |
| PRG BANK TEST | press A; it should finish at **128 pass / 0 fail** |
| CHR BANK TEST | press A; it should finish at **1152 pass / 0 fail** |
| MIRRORING TEST | four alias checks passing in both modes; A toggles |
| SAVE MEMORY TEST | writes a save record; see §7 |
| FRAME TIMING TEST | spare time per frame; Select turns on the red vblank band |
| STRESS TEST | an integrated workload; errors should stay at 0 |

In an emulator all of these pass. That is expected and proves little about
hardware — it is the *baseline* you compare a real console against. If a check
fails on your NES but passes here, suspect the cartridge or the console, not
the ROM.

---

## 7. Save files **[VERIFIED behaviour, DOCUMENTED locations]**

The ROM has 8 KiB of battery-backed save memory. Open **SAVE MEMORY TEST** and
press **A** to write a record; the slot should read `VALID`.

Close Mesen, reopen it, load the ROM again and go back to that screen. The
record must still be there with the same sequence number. **[VERIFIED]** — the
engineering runs did exactly this across six separate emulator processes, and
the resulting save files are in `evidence/persistence/` with their hashes.

The file is named after the ROM with a `.sav` extension. Where it lands
**[DOCUMENTED]**:

| System | Location |
|---|---|
| Windows | `Documents\Mesen2\Saves\` |
| macOS | `~/Library/Application Support/Mesen2/Saves/` |
| Linux | `~/.config/Mesen2/Saves/` |

The Linux path is **[VERIFIED]** — it is where the container found the file.
If you cannot find it, **Help → Open Mesen folder** (or the equivalent in
Settings) opens the right directory.

Mesen writes the save when the emulator closes **cleanly**. Killing the process
may lose it. **Not tested:** what happens if the emulator is killed in the
middle of a save write. The ROM's save format is designed so that a loss at
that moment leaves one slot intact, but that has not been demonstrated.

---

## 8. Screenshots **[DOCUMENTED]**

**Tools → Take Screenshot**, or press the screenshot hotkey shown in
**Settings → Shortcut Keys**. Images land in a `Screenshots` folder beside the
`Saves` folder above.

Your operating system's own screenshot tool is fine too and captures the window
border, which is sometimes clearer in a defect report.

---

## 9. The owner validation procedure

Eleven steps, about twenty-five minutes. This is the procedure that gates
acceptance of this milestone. It needs **no NES, no cartridge, no compiler, no
Docker and no test harness** — only Mesen and the files in this package.

Work through it in order and note anything that differs from what is described.
A blank line after each step is there to be written in.

**1. Get the emulator.** §1 above. Mesen 2.1.1, the build matching your
machine. ☐

**2. Load the ROM.** **File → Open** → `m0-diagnostics.nes`. The main menu
should appear within a second: `NES JRPG ENGINE`, `HARDWARE DIAGNOSTICS`, a
build identifier, and ten entries. Compare with
`evidence/screenshots/authentic/qualify_screens-menu.png`. ☐

**3. Apply the reference settings.** §5 above. The two that are **on by
default and must be turned off** are *Enable HD packs* and *Remove sprite
limit*. ☐

**4. Set up input.** Keyboard is fine: arrows, **X** = A, **Z** = B,
**Return** = Start, **Right Shift** = Select. If you have a USB or Bluetooth
controller, §4 covers it. If Select does nothing later, bind it by hand —
Mesen's auto-configuration left it unbound here. ☐

**5. Check the picture.** Open **SYSTEM STATUS**. Text should be crisp and
steady, no flicker, no torn or shifted rows. It should state its configured
values *and* say they are **not detected** — that distinction is deliberate. ☐

**6. Check the audio.** Open **AUDIO TEST**. Play each of the five channels in
turn with **A**, stopping with **Select**: Pulse 1, Pulse 2, Triangle, Noise,
DMC. Then the sixth entry, *All channels*. You should hear four rising notes
per channel; the DMC is a short rough sample. **This is the one check no
automated run could make** — the engineering container had no real audio
device, so your ears are the only evidence here. ☐

**7. Exercise the controller.** Open **CONTROLLER TEST**. Press every button
and confirm each lights up in the `HELD` column, and that `NEW` flickers on the
press. Leave by **holding B for one second** — a tap deliberately does not
exit, because B is one of the buttons under test. ☐

**8. Run the banking tests.** These are the long ones and the most meaningful.
* **PRG BANK TEST** → press **A**. Expect **PASS 00128 / FAIL 00000**, state
  `FINISHED`. ☐
* **CHR BANK TEST** → press **A**. Expect **PASS 01152 / FAIL 00000**, state
  `FINISHED`. ☐
* **MIRRORING TEST** → all four alias checks pass; **A** toggles the mode and
  they should still pass. ☐

**9. Confirm the save survives a restart.** This is the one step people skip
and it is the whole point of the save screen.
1. Open **SAVE MEMORY TEST**. Note the sequence number.
2. Press **A** to write a record. `SLOT A` should read `VALID`.
3. **Quit Mesen completely** — not just close the ROM.
4. Start Mesen again, load the ROM again, open **SAVE MEMORY TEST**.
5. The record must still be there, `VALID`, with the same sequence number. ☐

If it is gone, say so — that is a real defect and worth reporting immediately.
Mesen writes the save on a clean exit; killing the process may lose it.

**10. Watch it run at normal speed.** Open **GRAPHICS TEST** and step through
all six pages with **L/R**. Animation should be smooth and input should respond
immediately. Page 6 **flickers on purpose** — twelve sprites on a line the
hardware can only draw eight of — and the screen says so. Then open **FRAME
TIMING TEST**, press **Select** to turn on the red vblank band, and watch for
a few seconds. ☐

**11. Write down anything unexpected.** Anything that differs from the
descriptions above, or from the screenshots in `evidence/screenshots/`. "Looked
fine" is a useful result too — say that if it is what you saw. ☐

### What a clean run of this procedure establishes

That the ROM behaves as designed in the reference emulator, on your machine,
driven by a human. Combined with the automated qualification it is the
acceptance evidence for this milestone.

### What it does not establish

Anything about real hardware. See the last section of this document.

---

## 10. Reporting a problem

Please include:

1. **What you expected and what you saw.** A screenshot is worth more than a
   description.
2. **The build identifier** from the menu screen, exactly as shown.
3. **Mesen's version and your operating system**, including which Mac chip or
   which Windows version.
4. **Which settings you changed** from §5, if any.
5. For a save problem, the `.sav` file itself.

Fill in `RESULTS_TEMPLATE.md` if you are working through the full procedure.

**If a step in this document is wrong**, that is worth reporting on its own.
Every Windows and macOS instruction here is marked **[DOCUMENTED]** precisely
because nobody has walked through it, and a wrong instruction in an owner-facing
document is a real defect.

---

## 11. What this does and does not establish

An emulator run shows the ROM behaves as designed under **one model** of the
hardware. It says nothing about:

* whether a cartridge board has the PRG and CHR capacity it claims — only the
  bank tests on real hardware can say that;
* whether the mapper on your board behaves like the modelled MMC3;
* the real vertical-blank timing margin, which depends on CPU and PPU alignment
  that an emulator pins to one fixed value;
* audio, which the engineering container could not verify at all because its
  audio device was a dummy. On your desktop you *can* hear it, and that is
  genuinely useful feedback.

**No claim is made anywhere in this package that physical NES compatibility has
been verified.** That is what `PHYSICAL_VALIDATION.md` is for, and it needs a
real console.
