# Quick start

Get the diagnostic ROM running on a real NES in about ten minutes, and know
within the first two whether anything is seriously wrong.

> **Start here only if you have the hardware in front of you.** This project is
> **emulator-first**: the validation that gates the current milestone is
> `EMULATOR_VALIDATION.md`, which runs the same ROM on your own PC or Mac in
> about twenty-five minutes and needs no NES, no cartridge and no flash cart.
> Physical hardware validation and a dedicated cartridge are **deferred to
> optional M9**. Nothing in this document is a prerequisite for accepting the
> current milestone.
>
> If you do have an EverDrive and an NES, this is still worth doing — real
> hardware answers questions no emulator can — but it is optional and it is not
> blocking anything.

This is the short version of the hardware path. The full procedure — fifteen
checks, pass and fail conditions, troubleshooting — is
`PHYSICAL_VALIDATION.md`. Do the quick start first: if something fails here,
the long version will not help until it is fixed.

You do **not** need to install a compiler, build anything, or touch the
engineering environment. Everything you need is in this package.

---

## What you need

* An NTSC NES (front-loader or top-loader) and a controller in **port 1**
* An EverDrive N8 Pro (72-pin) and its microSD card
* A television — **a CRT for the full procedure**, any display for the quick start
* This package

## What is in this package

| File | What it is |
|---|---|
| `m0-diagnostics.nes` | **the ROM** — this is the file you copy to the SD card |
| `m0-diagnostics.prg` | raw program-ROM data, for burning a dedicated cartridge later |
| `m0-diagnostics.chr` | raw character-ROM data, same |
| `SHA256SUMS.txt` | checksums, so you can confirm the files arrived intact |
| `m0-diagnostics-manifest.json` | what is in the ROM and how it was built |
| `QUICK_START.md` | this file |
| `EMULATOR_VALIDATION.md` | **run the ROM on your own PC or Mac first** — no cartridge needed |
| `PHYSICAL_VALIDATION.md` | the full fifteen-check procedure |
| `evidence/` | screenshots, save files and reports from the engineering runs |
| `reference-emulator/` | the pinned emulator configuration and the reason for each setting |
| `RESULTS_TEMPLATE.md` | fill this in and send it back |
| `KNOWN_ISSUES.md` | **read this** — things that look like faults but are not |

Only `m0-diagnostics.nes` goes on the SD card.

**No cartridge yet?** Start with `EMULATOR_VALIDATION.md`. It walks
through running the same ROM on Windows, macOS or Linux in the emulator the
engineering work used as its reference, which shows you what every screen
should look like before you test real hardware. It needs no compiler, no
Docker and no engineering tools.

---

## 1. Check the files arrived intact (optional, 30 seconds)

```sh
# macOS or Linux
cd <this package>
shasum -a 256 -c SHA256SUMS.txt

# Windows PowerShell
Get-FileHash m0-diagnostics.nes -Algorithm SHA256
```

Every line should say `OK`. The ROM must be **exactly 786,448 bytes**. If it is
not, the file is damaged — do not continue.

---

## 2. Firmware (first time only)

Get the official firmware from **Krikzz**, the manufacturer, at `krikzz.com`.
Do not use firmware from anywhere else.

* The current release at the time of writing is **v25.1123** (November 2025).
* **If your cartridge is running anything older than v2.15, install v2.15
  first**, then the newer one. Older firmware cannot install a `.efu` file
  directly.
* `.efu` files install from the cartridge's own menu. `.zip` files are the older
  format: unzip and copy the folder inside to the **root** of the card, following
  the notes that came with the download.

Prepare the card exactly as the manual that came with your cartridge says.

**Write down the firmware version.** You will need it for check 0, and every
later result is tied to it.

---

## 3. Copy the ROM

Copy `m0-diagnostics.nes` to the SD card. Anywhere is fine.

---

## 4. Check what the cartridge thinks the ROM is (one minute, worth it)

Put the card in the cartridge, the **cartridge in the console with the power
OFF**, then switch on.

Find `m0-diagnostics.nes` in the cartridge's file browser and open its **ROM
Info** screen before launching it. Check:

| Field | Must say |
|---|---|
| Mapper | **4** |
| PRG size | **512 KB** |
| CHR size | **256 KB** |
| Save RAM | **8 KB** |
| Battery | **yes** |

**If any of those is different, stop and tell us what it says.** Do not use a
"force mapper" option, do not install a custom mapper file, and do not edit the
ROM. A mismatch is useful information about the cartridge, and overriding it
would hide exactly what we need to see.

Photograph this screen if you can.

---

## 5. Run it

Select `m0-diagnostics.nes`.

Within about a second you should see, in white text on black:

```
  NES JRPG ENGINE
  HARDWARE DIAGNOSTICS

  BUILD: XXXXXXXX

  > SYSTEM STATUS
    GRAPHICS TEST
    CONTROLLER TEST
    AUDIO TEST
    PRG BANK TEST
    CHR BANK TEST
    MIRRORING TEST
    SAVE MEMORY TEST
    FRAME TIMING TEST
    STRESS TEST

  D-PAD: MOVE   A: SELECT
```

A small arrow should sit next to `SYSTEM STATUS`, and **nothing else** should be
on screen — no stray coloured blocks, no flickering sprites.

**Write down the eight-character `BUILD:` code.** It identifies exactly which ROM
you tested. (A `+` at the end means it was built from uncommitted changes — note
that too.)

**Controls, everywhere:** D-pad moves, **A** selects, **B** goes back. The one
exception is the controller test, where B is itself being tested — there you
**hold B for a second** to leave.

If you get a black screen, a flashing screen, or garbage, go to
Troubleshooting in `PHYSICAL_VALIDATION.md` — T1 through T4 cover all of them,
and the most common cause by far is a dirty cartridge connector.

---

## 6. The two tests worth running immediately

These two answer the biggest question — does this cartridge really have the
memory the ROM expects — in under a minute.

### Program memory

Select **`PRG BANK TEST`**, then press **A**.

Watch `BANK` count `000` to `063` twice, then after a couple of seconds:

```
  PASS  : 00128
  FAIL  : 00000
  STATE : FINISHED
```

**`00128` and `00000` is a pass.** Anything else: photograph the screen, note the
`FAILING BANKS` and `OBSERVED HEADER` lines, and report them.

### Character memory

Press **B**, select **`CHR BANK TEST`**, press **A**.

**The screen will go black for about half a second. That is normal** — reading
graphics memory requires the display to be switched off. Then:

```
  PASS  : 01152
  FAIL  : 00000
  STATE : FINISHED
```

**`01152` and `00000` is a pass.**

Then press **right** a few times and watch the three small digits at the bottom
of the screen change to match the `DEMO UNIT` number. That is the cartridge's
graphics memory being switched under your eyes.

---

## 7. What next

If the two tests above passed, the cartridge almost certainly has the memory we
need, and the rest of the procedure is worth the time.

Work through `PHYSICAL_VALIDATION.md` from check 0, and fill in
`RESULTS_TEMPLATE.md` as you go. Budget about an hour, plus 30 minutes of mostly
unattended stress test, plus a wait for the battery check.

**Read `KNOWN_ISSUES.md` first.** It is short, and it lists the things that look
like faults but are not — including a test that is *supposed* to make the sprites
flicker, and a check that may report `FAIL` on a perfectly good cartridge.

## The three results we most want

1. **PRG and CHR bank tests** (checks 6 and 7) — whether the memory is really there.
2. **The red band photograph** (check 11) — the only measurement of the console's
   real timing we can get. Nothing in software can substitute for it.
3. **Battery retention** (check 13) — and only from a dedicated cartridge with an
   actual battery. A flash cartridge cannot answer it, because it keeps saves on
   the SD card.

Write down what you see, not what this document says you should see. A result
that contradicts us is the most useful thing you can send back.
