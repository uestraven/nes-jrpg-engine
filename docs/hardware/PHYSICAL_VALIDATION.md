# Physical validation guide

**Who this is for:** the project owner, operating a real NES. It assumes no
knowledge of 6502 assembly, the mapper, or the build system. Follow it in order
and write down what you see.

**Why it exists:** every result in this project so far comes from a computer
pretending to be an NES. That is useful, but it is not evidence about a console.
A software model can only be wrong in the same direction as the program it is
checking. Nine of the fourteen checks below cannot be performed any other way,
and two of them — battery retention and the vertical-blank overrun band — cannot
be established in an emulator at all.

**The single most important rule:** write down what you *see*, not what you
expected to see. A result that contradicts this document is the most valuable
thing you can produce. Do not mark anything PASS that you did not observe.

---

## Before you start

### What you need

| Item | Notes |
|---|---|
| An NTSC NES | A front-loading NES-001 is the machine the project targets. A top-loading NES-101 works too, and is easier to use, but it has no lockout chip so it cannot test that. |
| A standard NES controller | Plugged into **port 1**. A second controller in port 2 is optional (one check uses it). |
| **A CRT television** | Not optional for checks 2 and 4. The screen layout is deliberately kept away from the edges because a CRT cuts off the edges; you cannot check that on a modern flat panel, which shows the whole picture. |
| The ROM on a cartridge | Either a flash cartridge (`m0-diagnostics.nes`) or a programmed dedicated board. |
| Paper, or `RESULTS_TEMPLATE.md` | You will record fifteen results. |
| A camera or phone | For check 11. A photograph is the evidence. |

### Getting the ROM onto a cartridge

#### EverDrive N8 Pro (the selected development cartridge)

1. **Get the official firmware.** Download it from Krikzz, the manufacturer, at
   `https://krikzz.com` — the EverDrive N8 Pro support or downloads page. Do not
   use firmware from anywhere else.
   * The current release at the time of writing is **v25.1123** (23 Nov 2025).
   * Note which version your cartridge already has: **a cartridge running
     firmware older than v2.15 cannot install a `.efu` file directly.** Install
     v2.15 first, then the newer one.
2. **Prepare the microSD card** exactly as the manual that came with your
   cartridge instructs. (The vendor's page and manual could not be read from the
   engineering environment, so the manual in the box is the authority here, not
   this document.) A small, slow, name-brand card is generally more reliable with
   these cartridges than a large fast one.
3. **Install the firmware.**
   * `.efu` file: copy it to the card, insert the card, power on, and install it
     from the cartridge's own menu.
   * `.zip` file (legacy): unzip it and copy the folder it contains to the
     **root** of the card. Follow the notes that came with the download for the
     folder name — releases have used both `EDN8` and `MEGA`.
4. **Copy the ROM.** Put `m0-diagnostics.nes` anywhere on the card. A folder
   named `NES` or similar is fine.
5. **Insert the cartridge with the console switched OFF.** Never insert or
   remove a cartridge with the power on.
6. **Power on the NES**, then select `m0-diagnostics.nes` from the cartridge's
   file browser.

**Do not install a custom mapper file for this ROM.** The EverDrive supports
per-game mapper `.rbf` files, and this ROM must not need one: it uses standard
mapper 4. If it only runs with a custom mapper core, that is a finding to
report, not something to work around.

**Do not edit the ROM's header**, and do not use any "force mapper" or "mapper
override" option. If the cartridge disagrees with the ROM about the mapper, that
disagreement is the result.

#### Dedicated board

The `.prg` and `.chr` files are the raw data for the two memory chips —
`m0-diagnostics.prg` goes in the program ROM socket, `m0-diagnostics.chr` in the
character ROM socket. Neither file has a header; they are exactly the bytes the
chips should contain.

### The controls, everywhere in this ROM

| Button | Does |
|---|---|
| D-pad up/down | move the selection cursor |
| D-pad left/right | change pages or values, on screens that have them |
| **A** | select, or start a test |
| **B** | go back to the menu |

One exception: on the **controller test**, B is itself being tested, so a tap of
B is reported as a button press and does *not* leave the screen. **Hold B for one
second** to leave. The screen tells you so.

### How long this takes

| Part | Time |
|---|---|
| Checks 0-11 | about 30 minutes |
| Check 12, the integrated stress test | **30 minutes**, mostly unattended |
| Check 13, battery retention | 10 minutes powered off, then ideally 24 hours |
| Check 14, lockout | a minute, on a front-loader |

Checks 0-12 can be done in one sitting of about an hour. Check 13 needs a break
in the middle, and the 24-hour part needs a second session the next day.

---

## Check 0 — What the cartridge thinks the ROM is

**Do this before any diagnostic.** It takes a minute and it can save the whole
session: if the cartridge misreads the ROM, every later result would be about the
cartridge rather than about the hardware under test.

**Do:** with `m0-diagnostics.nes` highlighted in the EverDrive's file browser,
open its **ROM Info** screen. (On the N8 Pro this is usually a button press on
the highlighted file; the manual that came with the cartridge says which.)

**Record what it reports, and compare:**

| Field | Expected | What yours says |
|---|---|---|
| Mapper | **4** | |
| Submapper (if shown) | **0** | |
| PRG size | **512 KB** | |
| CHR size | **256 KB** | |
| Save RAM | **8 KB** | |
| Battery | **yes / present** | |
| Mapper supported | **yes** | |
| Firmware / OS version | *(record whatever it says)* | |

Also record the firmware version from the cartridge's own menu or settings
screen, if it is not on the ROM Info screen.

**PASS:** every expected value matches.
**FAIL:** any mismatch — **write down exactly what it says and stop here.**

**If it mismatches, do not:**
* select a different mapper or use a "force mapper" option;
* install a custom mapper `.rbf` file for this ROM;
* edit the ROM file.

A mismatch is information about the cartridge, and overriding it would hide the
one thing this check exists to find. Report it and wait.

**Why this matters:** the ROM declares 512 KB of program memory, 256 KB of
character memory and 8 KB of battery-backed save memory in its header. If the
cartridge reads those fields differently, or says the mapper is unsupported,
then checks 6, 7 and 9 would be testing the cartridge's limitations rather than
the hardware — and would report failures that are not the ROM's fault and not
the console's.

---

## Check 1 — It boots

**Do:** Insert the cartridge. Switch the console on.

**Expect:** within about a second, a black screen with white text:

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

`XXXXXXXX` is an eight-character build code. A `+` at the end means the ROM was
built from uncommitted changes — fine for testing, but note it down, because that
build cannot be reproduced by anyone else.

There should be a small arrow to the left of `SYSTEM STATUS`. There should be
**no** stray sprites, coloured blocks or flickering anywhere on screen.

**PASS:** the text above is readable and nothing else is on screen.
**FAIL:** blank screen, flashing screen, garbage, or stray graphics. See T1-T4.

**Why this matters:** the console is running 6502 code out of the cartridge, the
graphics chip is initialised, and the character data is being read correctly. If
this fails, nothing else can be tested.

---

## Check 2 — The whole display fits on your television

**Do:** stay on the menu. Look at all four edges of the picture.

**Expect:** every line of text fully visible, with a visible black margin on all
four sides. The longest line (`D-PAD: MOVE   A: SELECT`) should not touch either
side edge.

**PASS:** all text visible with a margin all round.
**FAIL:** any text cut off at an edge.

**Why this matters:** this is the one check only a CRT can perform. Every
television cuts off a different amount, and the whole interface is confined to a
conservative safe area to survive that. If text is cut off on your set, the safe
area is not conservative enough and the layout needs changing — that is a real
finding and worth reporting.

---

## Check 3 — Controller: every button, both states

**Do:** from the menu, press down twice to reach `CONTROLLER TEST`, press A.

**Expect:**

```
  BUTTON     HELD  NEW

  UP         [ ]
  DOWN       [ ]
  LEFT       [ ]
  RIGHT      [ ]
  A          [ ]
  B          [ ]
  SELECT     [ ]
  START      [ ]

  PAD1 HEX: 00 PAD2: 00
  HELD COUNT:   000

  HOLD B 1 SEC TO EXIT
```

**Do, one button at a time:** press and hold each of the eight buttons.

**Expect for each:** the hollow box in the `HELD` column on **that row only**
fills in solid while you hold the button, and a tick appears briefly in the `NEW`
column at the moment you press. `PAD1 HEX` changes. `HELD COUNT` shows `001`.

**Do:** hold four buttons at once, for example A, Start, Left and Up.

**Expect:** four solid boxes, and `HELD COUNT: 004`.

**Do:** if you have a second controller, plug it into port 2 and press a button.

**Expect:** `PAD2` changes; `PAD1` stays `00`.

**Do:** release everything, then hold B for a full second.

**Expect:** you return to the menu.

**PASS:** all eight buttons light their own row and nothing else; simultaneous
presses count correctly.
**FAIL:** a box that is solid with nothing pressed (worn contact — see T5); a
button that does nothing; two rows lighting from one button; `HELD COUNT` wrong.

**Why this matters:** every later test is driven by this controller.

---

## Check 4 — Graphics, six pages

**Do:** from the menu select `GRAPHICS TEST`. Use **left/right** to move between
six pages. Each page names itself at the top.

### Page 1/6 — BG TILES + PALETTES
A block of patterned tiles in the middle of the screen, in **four vertical
strips, each a different colour**: blue-ish, amber, green, pink.

**FAIL:** all four strips the same colour, or colours in the wrong places.

### Page 2/6 — ATTRIBUTE TABLE
A block of four-colour tiles in a **checkerboard of colours**, changing in
squares two tiles wide and two tiles tall.

**FAIL:** one uniform colour, or colour squares the wrong size.

### Page 3/6 — SPRITE FLIP + PRIORITY
A row of **four letter `F` shapes**: normal, mirrored left-to-right, upside down,
and both. Below, a four-tile diamond shape. Below that, two solid blocks on a
white bar: the **left one in front** of the bar, the **right one hidden behind**
it.

**FAIL:** all four `F`s identical (flipping not working); both blocks in front or
both hidden (priority not working).

### Page 4/6 — OAM DMA ANIMATION
**16 small sprites moving smoothly up and down** in a wave, in four colours.

**FAIL:** sprites frozen, jerky, or absent.

### Page 5/6 — BACKGROUND SCROLLING
A striped band **scrolling continuously sideways**. Hold **up** or **down** to
scroll it vertically too. The `SCROLL X` and `Y` numbers change.

**FAIL:** no movement, or the picture tearing or jumping.

### Page 6/6 — SCANLINE LIMIT DEMO
**Twelve sprites in a row, flickering.**

**This flicker is correct.** The screen says `FLICKER IS CORRECT HERE`. The
graphics chip can only draw eight sprites on any one horizontal line; the twelve
here take turns, which makes them flicker. The page exists to demonstrate that
hardware limit. **Record it as PASS if you see flickering.** If all twelve are
rock solid, something is wrong — see T6.

**PASS:** all six pages behave as described.
**FAIL:** note the page number and what you saw.

---

## Check 5 — Audio, all five channels

**Do:** from the menu select `AUDIO TEST`. Turn the television volume up.

Six entries: `PULSE 1`, `PULSE 2`, `TRIANGLE`, `NOISE`, `DMC`, `ALL CHANNELS`.
Select each with up/down and press **A**.

**Expect for each:**

| Entry | Sound |
|---|---|
| PULSE 1 | four rising musical notes, a thin buzzy tone |
| PULSE 2 | four rising notes, lower and thinner than Pulse 1 |
| TRIANGLE | four rising notes, a soft hollow tone |
| NOISE | four bursts of hiss, each a different pitch |
| DMC | four short percussive clicks, each at a different speed |
| ALL CHANNELS | all five at once — a chord with hiss and clicks over it |

Each sequence lasts about 1.6 seconds and stops on its own. `PLAYING` shows the
channel while it plays and `NONE` when it stops. `SELECT` stops it early.

**Do, during `ALL CHANNELS`:** watch the screen closely.

**Expect:** the text stays rock steady. The DMC channel steals CPU time from the
rest of the program, and if that caused a problem you would see the text flicker
or the picture jump.

**PASS:** all six produce sound, each audibly different, and the picture stays
steady during `ALL CHANNELS`.
**FAIL:** any channel silent (T7), or the picture disturbed during `ALL CHANNELS`.

**Why this matters:** this is all five native sound channels, and the combined
test is the only check of the DMC channel's interference with everything else.

---

## Check 6 — Program memory: all 512 KB

**This is the most important check in this document.**

**Do:** from the menu select `PRG BANK TEST`. Press **A** to start.

**Expect:** `STATE` changes to `RUNNING`, `BANK` counts up `000` to `063` twice
(once for `WINDOW A 8000`, once for `WINDOW B A000`), `PASS` counts up, and after
about two seconds:

```
  PHASE : WINDOW B A000
  BANK  : 000
  PASS  : 00128
  FAIL  : 00000
  STATE : FINISHED
```

**PASS:** `PASS: 00128` and `FAIL: 00000`.
**FAIL:** any non-zero `FAIL`. The `FAILING BANKS` line lists up to eight bank
numbers and `OBSERVED HEADER` shows the four bytes that were read instead of the
expected ones. **Write both down** — they identify the fault. See T8.

**Why this matters:** the cartridge holds 512 KB of program data as 64 separately
selectable 8 KB blocks. Each block contains a unique fingerprint, and this test
checks every one of them through both selectable windows, and also runs a tiny
piece of code out of each block. A cartridge that only really has 256 KB, or that
has two blocks wired to the same chip, fails here — it cannot fake 64 different
fingerprints. **This is the check that tells you whether the board actually has
the capacity it claims.**

---

## Check 7 — Character memory: all 256 KB

**Do:** from the menu select `CHR BANK TEST`. Press **A** to start.

**Expect:** **the screen goes black for about half a second.** That is normal —
reading graphics memory requires the display to be switched off. Then:

```
  PHASE : 2KB R1 0800
  UNIT  : 255
  PASS  : 01152
  FAIL  : 00000
  STATE : FINISHED
```

**PASS:** `PASS: 01152` and `FAIL: 00000`.
**FAIL:** any non-zero `FAIL`; note the `FAILING UNITS` numbers. See T8.

**Then, the visible part.** At the bottom:

```
  DEMO UNIT: 008
  SPRITES SHOW THE UNIT NUMBER
```

and three small digits on screen reading `008`.

**Do:** press **right** several times, then **left**.

**Expect:** the number next to `DEMO UNIT` counts up, **and the three digits on
screen change to match it**. At `DEMO UNIT: 042` the sprites read `042`.

**PASS:** the on-screen digits always match `DEMO UNIT`.
**FAIL:** the digits do not change, or do not match.

**Why this matters:** each of the 256 graphics blocks draws its own number. When
you switch block, the picture changes to that block's number — so you are
watching the graphics memory being switched, with your own eyes. The automated
count proves all 256 blocks are distinct; this proves the right one is selected.

---

## Check 8 — Nametable mirroring

**Do:** from the menu select `MIRRORING TEST`.

**Expect:**

```
  MODE  : VERTICAL
  A: TOGGLE  L/R: SCROLL

  ALIAS CHECKS
   VERT 2800 = 2000  PASS
   VERT 2C00 = 2400  PASS
   HORZ 2400 = 2000  PASS
   HORZ 2C00 = 2800  PASS
```

**PASS:** all four say `PASS`.
**FAIL:** any `FAIL`. See T9.

**Do:** press **right** (scroll moves to 128), then press **A** to toggle the
mode, then **A** again, watching the right-hand half of the screen each time.

**Expect:** with `MODE: VERTICAL` and the screen scrolled, the right-hand half
shows a **speckled grey pattern** with `PAGE 1` in it. With `MODE: HORIZONTAL`,
the right-hand half shows **this text screen again**, repeated.

**PASS:** the two modes look different in that way.
**FAIL:** both modes look the same.

**Do:** press **left** to return the scroll to 0, then **B**.

**Expect:** the menu, looking exactly as it did in check 1 — no leftover
speckled pattern, no shifted text.

**PASS:** the menu is clean.

**Why this matters:** the console has memory for two screens, and the cartridge
decides how they are arranged. Both arrangements must work, and leaving one test
must not leave the next screen broken.

---

## Check 9 — Save memory

**Do:** from the menu select `SAVE MEMORY TEST`.

**Expect, on a cartridge whose save memory is empty:**

```
  SLOT A:  NO RECORD  00000
  SLOT B:  NO RECORD  00000

  WP INFO: PASS
  BITSCAN: NOT RUN
  ACTION : NONE
```

`WP INFO` is **informational, not a pass/fail gate**. It reports whether the
cartridge refuses writes when told to. Many MMC3-compatible boards never
implemented that feature. `FAIL` here means "this board does not block writes" —
note it and move on.

### 9a — Write a record

**Do:** press **A**.

**Expect:** `SLOT A: VALID 00001` and `ACTION: WROTE REC`.

**Do:** press **A** three more times.

**Expect:** the sequence numbers increase, alternating between slots. After four
presses: `SLOT A: VALID 00003`, `SLOT B: VALID 00004`.

**PASS:** both slots `VALID` with increasing numbers.

### 9b — Corruption is detected

**Do:** press **START**.

**Expect:** `SLOT B: BAD CKSUM`. `SLOT A` stays `VALID`.

**PASS:** exactly that. This deliberately damages one byte of slot B, and the
checksum catches it. If it stayed `VALID`, the integrity check is not working.

**Do:** press **A** to write a fresh record over the damaged slot.

### 9c — Scan all 8 KB

**Do:** press **SELECT**. The screen goes black briefly.

**Expect:** `BITSCAN: PASS` and `ACTION: BIT SCAN`.

**PASS:** `PASS`. **FAIL:** `FAIL` means a byte of save memory would not hold a
value — the memory chip or its battery circuit is faulty.

This test reads, writes and **restores** every byte, so your records survive it.
It cannot detect two addresses wired to the same byte; check 9e does that.

### 9d — Retention across the five different kinds of restart

These are five different operations and they do not prove the same thing. Do each
one, and record each separately.

**First, note the slot numbers.** Write them down; you will compare against them
five times.

| # | Operation | How | What it proves |
|---|---|---|---|
| 9d-1 | **Console RESET** | press the console's RESET button | the ROM's own reset path does not erase save memory |
| 9d-2 | **Restart the ROM** | from the EverDrive menu, select `m0-diagnostics.nes` again | a fresh ROM start reads the existing record correctly |
| 9d-3 | **Return to the EverDrive menu** | the cartridge's menu shortcut (your manual says which button combination) and back into the ROM | the cartridge's own save handling preserved the data |
| 9d-4 | **Switch to another ROM and back** | load any other game, then come back to `m0-diagnostics.nes` | the cartridge did not hand our save memory to the other game, or lose ours |
| 9d-5 | **Complete power-off** | switch the console OFF at the power switch, wait 10 seconds, switch ON, reload the ROM | the data survives losing power |

For each one: go to `SAVE MEMORY TEST` and compare the slot numbers.

**PASS (each):** the same slot numbers as before.
**FAIL (each):** `NO RECORD`, `BAD CKSUM`, or different numbers. Record **which**
of the five failed — they have different causes:

* **9d-1 fails** → the ROM's reset path is erasing save memory. A serious ROM
  defect; report it immediately.
* **9d-2 or 9d-3 fails** → the cartridge's save handling is not persisting the
  data. An EverDrive-specific finding.
* **9d-4 fails** → the cartridge is not keeping per-game saves separate.
* **9d-5 fails** → the data is not surviving power loss.

**Important, and the reason 9d-5 is not check 13.** On an EverDrive, save memory
is managed by the cartridge's firmware and written to the microSD card — **there
is no battery involved in your save**. So 9d-5 passing proves that *the save
record format survives a cold start*, which is worth knowing, and proves
**nothing at all** about whether a real cartridge's battery circuit works. That
is check 13, and it needs a dedicated board.

**One EverDrive-specific caution:** some flash cartridges write the save to the
SD card when you **exit to the menu**, not continuously. So for 9d-5, prefer
exiting to the cartridge menu first, then powering off. If 9d-5 fails but 9d-3
passes, suspect this and note it — it is cartridge behaviour, not a ROM fault.

### 9e — Full address test (destructive)

**This erases all save data on the cartridge. Only do it on a cartridge with
nothing you want to keep.**

**Do:** hold **SELECT and START together**.

**Expect:**

```
  DESTRUCTIVE TEST

  ERASES ALL 8KB OF SAVE
  MEMORY, BOTH RECORDS.

  A: CONFIRM AND ERASE
  B: CANCEL
```

**Do:** press **B** first, to confirm cancelling works. Check the slots are
untouched. Then come back and press **A**.

**Expect:** a brief black screen, then `BITSCAN: PASS`, `ACTION: ERASED ALL`, and
both slots `NO RECORD`.

**PASS:** `BITSCAN: PASS`.
**FAIL:** `FAIL` means two or more addresses in save memory are wired to the same
byte — the chip is smaller than 8 KB, or an address line is not connected. Note
it; this is a real hardware fault.

**Why this matters:** save memory is the only part of the cartridge that must
survive power loss, and a fault in it loses a player's game.

---

## Check 10 — Frame timing

**Do:** from the menu select `FRAME TIMING TEST`.

**Expect:** a moving display with sprites, a scrolling band, a tone playing, and:

```
  FRAMES  : 00072
  MISSED  : 00000
  IDLE    : 01253
  IDLE MIN: 01220
  VRAM/FR : 016
  SPRITES : 016
  VB BAND : OFF
```

| Line | Means |
|---|---|
| `FRAMES` | frames since the screen opened — should climb steadily |
| `MISSED` | **must stay `00000`** |
| `IDLE` | spare processing time this frame. Bigger is better |
| `IDLE MIN` | the lowest spare figure seen. **This is the number that matters** |
| `VRAM/FR`, `SPRITES` | the workload, which you can change |

**Do:** hold **up** to raise `SPRITES`, and press **right** to raise `VRAM/FR`.

**Expect:** `IDLE` and `IDLE MIN` fall as the workload rises.

**PASS:** `MISSED` stays `00000` at the default workload (`VRAM/FR: 016`,
`SPRITES: 016`) over at least 1,000 frames (watch `FRAMES` reach `01000`).
**FAIL:** `MISSED` climbing at the default workload.

**Note:** at the **maximum** workload (`VRAM/FR: 128`), the program deliberately
does more graphics work than fits in the time available. That is what check 11
looks at. `MISSED` may still read `00000` there — that counter measures a
different deadline.

---

## Check 11 — The vertical-blank band (photograph this)

**This check cannot be performed in an emulator.** It is the single most valuable
piece of evidence you can produce.

**Do:** on the frame timing test, press **START** to reset the counters, then
press **SELECT** once. `VB BAND` reads `ON`.

**Expect at the default workload:** the picture looks normal. Possibly a very
thin red tint along the very top edge.

**Do:** press **right** repeatedly until `VRAM/FR : 128`, and hold **up** until
`SPRITES : 064`.

**Expect:** a **red band across the top of the picture, roughly 15 television
lines deep** — a thin strip, about 6% of the screen height. It should be clearly
visible but not large.

**Do:** photograph the screen. Press **left** repeatedly and watch the band
shrink.

**PASS:** the band is absent or hair-thin at the default workload, and clearly
visible at maximum. Record the `VRAM/FR` value at which you first notice it.
**FAIL:** a thick band at the *default* workload, or no band at all at maximum.

**Why this matters:** the console only lets a program change the picture during a
brief gap between frames. The program tints the screen red for exactly as long as
it is doing that work, so the depth of the red band *is* the overrun, measured in
television lines. Measurement predicted that the default workload uses about 84%
of the gap and the maximum workload overruns it by roughly 73 lines. Your
photograph either confirms that on real hardware or refutes it. **No band at
maximum workload would mean the measurement is wrong, which is important to
know.**

---

## Check 12 — Integrated stress test, 30 minutes

The longest check, and mostly unattended. Set a timer.

**Do:** from the menu select `STRESS TEST`.

**Expect** sprites moving and changing shape every frame, a bar at the bottom
animating, a tone playing, and:

```
  ITERATIONS :00014
  ERRORS     :00000
  PRG BANK   :014
  CHR UNIT   :022
  SPRITES    :032
  MISSED     :00000
```

`ITERATIONS` climbs by about 60 per second. `PRG BANK` and `CHR UNIT` change
every frame — the sprites change shape because the character memory bank they
are drawn from is being switched 60 times a second.

### Record the starting counters

As soon as the screen appears, write down:

```
  start time  ______      ITERATIONS ______   ERRORS ______   MISSED ______
```

`ITERATIONS` and `ERRORS` should both be near zero; `MISSED` should be `00000`.

### Let it run for 30 minutes

Leave the console on and the screen showing the stress test.

**Interact with the controller during the run** — this is part of the test, not a
distraction. The workload includes reading the controller every frame, so a
controller that is never touched leaves that path only half exercised. Every few
minutes:

* press and release each of the eight buttons a few times;
* hold two or three buttons at once for a second or two;
* press and hold the D-pad in each direction.

Do **not** press **B**: that leaves the screen and ends the test. If you do,
start again and note it.

The counter is a 16-bit number, so `ITERATIONS` wraps from `65535` back to
`00000` roughly every 18 minutes. **That is expected and is not an error.** Note
each time it wraps.

### Record the final counters

After 30 minutes:

```
  end time    ______      ITERATIONS ______   ERRORS ______   MISSED ______
  wraps observed ______
```

### Pass and fail

**PASS:** after 30 minutes, **`ERRORS: 00000` and `MISSED: 00000`**, the display
is still animating normally, and the picture has not become corrupted.

**FAIL — any of these:**

| Observed | Means |
|---|---|
| `ERRORS` is non-zero | a program memory bank returned the wrong fingerprint at least once. **Note the `ITERATIONS` value when you first notice it.** |
| `MISSED` is non-zero | the console could not keep up with the frame deadline |
| The picture becomes corrupted or garbage appears | a graphics or banking fault |
| It freezes — counters stop climbing | a crash |
| The console switches itself off, or the screen starts flashing rhythmically | a power or lockout problem; see T2 and T3 |

**Expected acceptable behaviour, to be clear about what is NOT a failure:**

* `ITERATIONS` wrapping through zero — expected, several times.
* Sprites flickering — expected. Thirty-two sprites are packed closely and the
  console can only draw eight on any one line.
* The sprites' shapes changing constantly — expected, that is the character
  memory banking.
* A faint buzz or click from the speaker — expected, a tone is playing.

**Do, at the end:** press **B**.

**Expect:** the menu, looking exactly as it did in check 1 — no leftover sprites,
no corrupted text.

**Why this matters, and why 30 minutes:** this runs everything at once and checks
a program memory bank's fingerprint **every single frame** — about 108,000 checks
in half an hour. An intermittent fault, which is what a dirty connector, a
marginal chip, a cold solder joint or a failing console gives you, will not show
up in a 2-second test. It shows up here, and essentially nowhere else in this
procedure.

It never writes to save memory, so it is safe to leave running and it cannot
disturb the records from check 9.

---

## Check 13 — Battery retention (the real one)

**This cannot be performed in an emulator, and a flash cartridge cannot answer
it either** — flash cartridges keep saves on their SD card, with no battery
involved. **This check requires a dedicated board with a battery.**

**Do:**

1. Go to `SAVE MEMORY TEST`. Press **A** twice. **Write down both slot numbers.**
2. Switch the console **off** at the power switch.
3. **Remove the cartridge from the console.**
4. Wait **ten minutes**. Longer is better; overnight is better still.
5. Reinsert the cartridge, switch on, go to `SAVE MEMORY TEST`.

**PASS:** both slots `VALID`, with exactly the numbers you wrote down.
**FAIL:** `NO RECORD`, `BAD CKSUM`, or different numbers. The battery is dead,
not fitted, or not connected. See T10.

**Do, if it passed:** repeat with a 24-hour wait. Ten minutes proves the battery
is connected; a day begins to suggest it will hold a save for years.

**If you only have an EverDrive, record this check as NOT APPLICABLE.** Do not
record it as a pass. An EverDrive will almost certainly "pass" it, because its
firmware wrote your save to the microSD card — which is a different mechanism
with different failure modes, and card storage does not go flat after six years
in a drawer. Writing PASS here on EverDrive evidence would be the single easiest
way to declare the save system validated when it has not been.

Check 9d-5 is the EverDrive version of this question, and it is deliberately
numbered separately.

**Why this matters:** a player's save is kept alive by a battery for years. This
is the only check in the whole procedure that touches that, and it is the reason
the save diagnostic exists. It is also the gate that a dedicated cartridge has to
pass and an EverDrive cannot — see `docs/hardware/PROCUREMENT.md` §6.

---

## Check 14 — Lockout compatibility (front-loading NES only)

**Do:** on an **unmodified front-loading NES-001**, insert the cartridge and
switch on.

**PASS:** it boots, as in check 1.
**FAIL:** the screen flashes rhythmically, about once a second, or stays grey.
That is the console's lockout chip rejecting the cartridge. See T11.

Skip this check on a top-loader: it has no lockout chip, so passing there proves
nothing about a front-loader.

---

## Evidence to collect

Photographs and video are asked for only where they actually prove something.
Most checks are adequately recorded by writing the numbers down.

| Check | Evidence | Why this form |
|---|---|---|
| **0 — ROM identification** | **Photograph of the ROM Info screen** | It records the mapper, sizes and firmware version in one shot, and ties every later result to a specific cartridge configuration. |
| **1 — Boot** | **Photograph of the main menu** | Shows the build identifier, so the results can be tied to a specific ROM build. Also the one image that proves the whole chain worked. |
| 2 — Display fits | Photograph only if it **fails**, framed to show which edge is cut off | A pass is adequately recorded as "all text visible with a margin". |
| 3 — Controller | Written results | Eight buttons, written down, is clearer than a photograph of indicator boxes. |
| 4 — Graphics | Photograph only of a page that **fails** | A pass is "as described". |
| 5 — Audio | Written results. **Video with sound if any channel is wrong** | A silent channel is much easier to diagnose from a recording than from a description. |
| **6 — PRG bank test** | **Photograph of the finished screen** | Shows `PASS: 00128`, `FAIL: 00000` and `STATE: FINISHED` together. If it fails, this image carries the failing bank numbers and the observed bytes, which is exactly what is needed to diagnose it. |
| **7 — CHR bank test** | **Photograph of the finished screen**, plus one of the demo digits at a chosen `DEMO UNIT` | The counts prove the sweep; the digits photograph proves the visible demonstration matched the selected unit. |
| 8 — Mirroring | Written results | Four PASS/FAIL lines. |
| 9 — Save memory | Written results per sub-check (9a-9e), including which of the five 9d operations were done | The sub-checks have different meanings, so one overall verdict loses the information. |
| **10/11 — Frame timing** | **Photograph of the red band at maximum load**, and the `IDLE MIN` value at default load | **The single most valuable image in the set.** The band's depth is a direct measurement of vblank overrun on real hardware, and it is the only timing figure here that is not a software counter. Nothing else can confirm or refute the predicted 14.6 scanlines. |
| **12 — Stress test** | **Photograph of the final counters after 30 minutes**, plus the start/end figures written down | Shows `ERRORS` and `MISSED` against a large `ITERATIONS` count. The written start figures let the run length be verified. |
| **13 — Battery retention** | **Two photographs of the save screen**: before power-off and after the wait | The slot sequence numbers must be legible in both. This is the only evidence that a battery circuit works. |
| 14 — Lockout | Written result; **video if it fails** | The flashing-screen failure is much clearer in a few seconds of video than described. |

**How to photograph a CRT:** turn the room lights down, do not use flash (it
washes out the screen and reflects), and if your camera allows it set a shutter
speed of 1/30 s or slower so you capture a whole frame rather than part of one. A
slightly blurry photograph in which the text is readable is more useful than a
sharp one with a dark band across it.

Name the files so they can be matched up, for example
`check06-prg-bank-test.jpg`, `check11-band-max-load.jpg`.

---

## Troubleshooting

**T1 — The flash cartridge will not load the file.**
Most likely the loader does not understand the ROM's NES 2.0 header. Try another
ROM to confirm the cartridge works at all, then ask the engineering side for an
iNES 1.0 development build. Also confirm the SD card is formatted as the
cartridge's documentation requires.

**T2 — Completely black screen, no sound.**
Switch off. Remove the cartridge, inspect the edge connector for dirt or
corrosion, clean the contacts with isopropyl alcohol and a lint-free cloth, and
reseat it firmly. A front-loading NES with a worn connector often needs several
attempts; this is the single most common NES fault and is not a sign of a ROM
problem. If a known-good commercial cartridge also fails, the console's connector
needs replacing.

**T3 — Screen flashes rhythmically, roughly once a second.**
The console's lockout chip is rejecting the cartridge. See T11.

**T4 — Garbage characters, wrong colours, or stray blocks on the menu.**
Note exactly what you see and photograph it. Try check 7 (character memory): if
that reports failures, the character ROM is the problem. If check 7 passes but
the menu still looks wrong, report it — that combination is informative.

**T5 — A `HELD` box is solid with nothing pressed.**
A worn or dirty controller contact. Try another controller. If a second
controller behaves correctly, the first one needs cleaning or replacing — the
cartridge is fine.

**T6 — The twelve sprites on graphics page 6 do *not* flicker.**
Unexpected. The console cannot draw more than eight sprites on one line, so
something must give. Photograph it and report it; it may mean an emulator or
clone console is in use rather than a genuine NES.

**T7 — One sound channel is silent.**
Check the television volume and that the other channels do work. If exactly one
channel is silent, that channel of the console's sound hardware may be faulty —
try a different console. If the DMC channel specifically is silent, note it: it
is the most complex channel and the most likely to reveal a real fault.

**T8 — Program or character memory test reports failures.**
This is a real finding, and it is what the test is for. **Write down the failing
block numbers and the `OBSERVED HEADER` bytes**, then report them. The pattern
says what is wrong:
* Failures on **banks 32-63 only** → the board addresses 256 KB, not 512 KB.
* Failures on **every odd bank**, or on **half the banks**, → one address line is
  not connected.
* **Scattered individual failures** → a marginal chip or a bad solder joint.
* **Everything fails** → the mapper is not responding at all; check the mapper
  chip and its connections.

**T9 — A mirroring check reports `FAIL`.**
The cartridge is not controlling the two screen memories as expected. On a
reproduction board this usually means the mirroring control line (CIRAM A10) is
not connected to the mapper. Report which of the four checks failed; that
identifies which arrangement is wrong.

**T10 — Save data lost after the console was off.**
In order of likelihood: no battery fitted; a dead battery (an original cartridge
battery from the 1990s is certainly dead and should simply be replaced); a bad
solder joint on the battery holder; or the save memory chip not being in the
battery-backed position on the board. Measure the battery voltage — it should be
close to 3 V. Below 2.5 V, replace it.

**T11 — Lockout rejection on a front-loader.**
The cartridge needs a region-matching lockout chip to satisfy an unmodified
front-loading NES. Options are discussed in
`docs/hardware/PROCUREMENT.md` §8. For development, a top-loading NES has no
lockout chip and will run the cartridge as-is. Note that modifying the console to
disable its lockout conflicts with the project's stated requirement of an
unmodified NES, so it is a development workaround only.

---

## Results table

Copy this, fill it in, and return it. For anything that fails, attach what you
wrote down and any photograph.

```
ROM build id (from the menu):  ________
Console model (NES-001 / NES-101):  ________
Console modified in any way?  ________
Display (CRT make/model):  ________
Cartridge (flash model / dedicated board):  ________
Date tested:  ________

  1  Boots to the menu                        PASS / FAIL  ____________
  2  Whole display fits the television        PASS / FAIL  ____________
  3  All eight controller buttons             PASS / FAIL  ____________
  4  Graphics, six pages                      PASS / FAIL  ____________
       page that failed, if any:  ____________
  5  All five sound channels                  PASS / FAIL  ____________
  6  PRG bank test   PASS count: ______  FAIL count: ______
       failing banks / observed bytes:  ____________
  7  CHR bank test   PASS count: ______  FAIL count: ______
       failing units:  ____________
       demo digits follow DEMO UNIT             PASS / FAIL
  8  Mirroring, four alias checks             PASS / FAIL  ____________
       two modes look different                PASS / FAIL
       menu clean on return                    PASS / FAIL
  9a Save record written, numbers increase    PASS / FAIL
  9b Corruption detected as BAD CKSUM         PASS / FAIL
  9c Safe bit scan                            PASS / FAIL
  9d Record survived RESET                    PASS / FAIL
  9e Full address test (destructive)          PASS / FAIL / NOT RUN
     WP INFO reported (informational only):   PASS / FAIL
 10  Frame timing, MISSED stayed 00000        PASS / FAIL
       IDLE MIN at default workload:  ______
 11  Vertical-blank band
       band at default workload:  none / thin / thick
       band at maximum workload:  none / thin / thick
       VRAM/FR at which it first appears:  ______
       photograph attached:  YES / NO
 12  Stress test, five minutes
       ITERATIONS reached:  ______  ERRORS: ______  MISSED: ______
 13  Battery retention, 10 minutes            PASS / FAIL / NOT APPLICABLE
       Battery retention, 24 hours             PASS / FAIL / NOT RUN
 14  Front-loader lockout                     PASS / FAIL / NOT TESTED

Anything else you noticed:
________________________________________________________________
```

Until this table comes back filled in, **no physical capability of any cartridge
or console is established**, and the project's documentation says so throughout.
