# Physical validation results

Fill this in as you work through `PHYSICAL_VALIDATION.md` and return it.
Write down **what you saw**, not what you expected to see. A result that
contradicts the guide is the most valuable thing in here.

For anything that fails, keep your notes and any photograph — they are usually
more useful than the verdict.

---

## Session details

```
ROM file name:                    ________________________________
ROM build id (shown on the menu): ________
SHA-256 of the ROM file, if you checked it: ____________________________________

Console model (NES-001 front-loader / NES-101 top-loader): ________________
Console modified in any way (lockout disabled, composite mod, etc.)? ______
   if yes, how:                   ________________________________

Display make and model:           ________________________________
Display type:  CRT  /  flat panel  /  upscaler + flat panel
   (checks 2 and 11 need a CRT)

Cartridge:  EverDrive N8 Pro  /  other flash cart: __________  /  dedicated board
Cartridge firmware / OS version:  ________
microSD card (make, capacity):    ________________________________

Tested by:                        ________________
Date and time started:            ________________
Date and time finished:           ________________
```

---

## Check 0 — ROM identification (EverDrive ROM Info screen)

```
Field                  Expected          What yours says
Mapper                 4                 ________
Submapper (if shown)   0                 ________
PRG size               512 KB            ________
CHR size               256 KB            ________
Save RAM               8 KB              ________
Battery                yes / present     ________
Mapper supported       yes               ________
Firmware / OS version  (record it)       ________

Verdict:  PASS / FAIL
Photograph attached:  YES / NO
If any field mismatched, exactly what it said:
________________________________________________________________
```

**If check 0 failed, stop and report. Do not override the mapper or edit the ROM.**

---

## Checks 1-5 — Boot, display, controller, graphics, audio

```
 1  Boots to the menu                         PASS / FAIL
       build id shown:  ________
       photograph attached:  YES / NO
       anything else on screen (stray sprites, flicker)?  ____________

 2  Whole display fits the television         PASS / FAIL
       if FAIL, which edge was cut off:  ____________
       how much was lost (characters):   ____________

 3  All eight controller buttons              PASS / FAIL
       any button that did not respond:  ____________
       any indicator solid with nothing pressed:  ____________
       HELD COUNT correct with 4 buttons held:   PASS / FAIL
       port 2 reported independently:            PASS / FAIL / NOT TESTED

 4  Graphics, six pages                       PASS / FAIL
       page 1/6  BG tiles + palettes, four colours   PASS / FAIL
       page 2/6  attribute checkerboard              PASS / FAIL
       page 3/6  four flipped F shapes, both         PASS / FAIL
                 priorities (one in front, one behind)
       page 4/6  16 sprites moving smoothly          PASS / FAIL
       page 5/6  band scrolls, up/down works         PASS / FAIL
       page 6/6  twelve sprites FLICKERING           PASS / FAIL
                 (flicker = pass; rock steady = fail)
       notes:  ____________________________________________

 5  All five sound channels                   PASS / FAIL
       PULSE 1   heard / silent        PULSE 2   heard / silent
       TRIANGLE  heard / silent        NOISE     heard / silent
       DMC       heard / silent        ALL       heard / silent
       each audibly different?                   YES / NO
       picture stayed steady during ALL CHANNELS? YES / NO
       notes:  ____________________________________________
```

---

## Check 6 — Program memory, all 512 KB

```
 PASS count: ________   (expected 00128)
 FAIL count: ________   (expected 00000)
 STATE:  FINISHED / RUNNING / IDLE
 Verdict:  PASS / FAIL
 Photograph attached:  YES / NO

 If FAIL, copy these exactly:
   FAILING BANKS:    ______ ______ ______ ______ ______ ______ ______ ______
   OBSERVED HEADER:  ______ ______ ______ ______
```

---

## Check 7 — Character memory, all 256 KB

```
 PASS count: ________   (expected 01152)
 FAIL count: ________   (expected 00000)
 STATE:  FINISHED / RUNNING / IDLE
 Screen went black for about half a second during the sweep?  YES / NO
    (yes is expected)
 Verdict:  PASS / FAIL
 Photograph attached:  YES / NO

 If FAIL, copy these exactly:
   FAILING UNITS:  ______ ______ ______ ______ ______ ______ ______ ______

 Visible demonstration:
   DEMO UNIT set to: ________   digits shown on screen: ________
   digits always matched DEMO UNIT?  PASS / FAIL
   photograph attached:  YES / NO
```

---

## Check 8 — Nametable mirroring

```
 VERT 2800 = 2000   PASS / FAIL
 VERT 2C00 = 2400   PASS / FAIL
 HORZ 2400 = 2000   PASS / FAIL
 HORZ 2C00 = 2800   PASS / FAIL
 The two modes looked different when scrolled      PASS / FAIL
 Menu was clean on return (no leftover pattern)    PASS / FAIL
 notes:  ____________________________________________
```

---

## Check 9 — Save memory

```
 WP INFO reported:  PASS / FAIL     <-- INFORMATIONAL ONLY, not a gate

 9a  Record written, numbers increase, slots alternate   PASS / FAIL
        after four presses, SLOT A: ______  SLOT B: ______
 9b  Corruption detected as BAD CKSUM on slot B         PASS / FAIL
        slot A stayed VALID                             PASS / FAIL
 9c  Safe bit scan                                      PASS / FAIL
        if FAIL, what BITSCAN said:  ____________

 9d  Retention across the five kinds of restart
        slot numbers before starting:  A ______  B ______
        9d-1  console RESET                    PASS / FAIL / NOT DONE
        9d-2  restart the ROM                  PASS / FAIL / NOT DONE
        9d-3  out to the cartridge menu, back  PASS / FAIL / NOT DONE
        9d-4  another ROM and back             PASS / FAIL / NOT DONE
        9d-5  complete power-off, 10 seconds   PASS / FAIL / NOT DONE
        did you exit to the cartridge menu before powering off?  YES / NO
        notes:  ____________________________________________

 9e  Full address test (DESTRUCTIVE)   PASS / FAIL / NOT RUN
        cancelled with B first, and nothing was erased?   PASS / FAIL
        BITSCAN after confirming:  ________
        both slots NO RECORD afterwards?                  PASS / FAIL
```

---

## Checks 10 and 11 — Frame timing and the vertical-blank band

```
10  At the DEFAULT workload (VRAM/FR 016, SPRITES 016):
       MISSED after FRAMES reached 01000:  ________  (expected 00000)
       IDLE at default:      ________
       IDLE MIN at default:  ________
       Verdict:  PASS / FAIL

    Raising the workload lowered IDLE?  YES / NO

11  Vertical-blank band (SELECT turns it on)
       band at default workload:   none / hair-thin / thin / thick
       band at MAXIMUM workload (VRAM/FR 128, SPRITES 064):
                                   none / thin / thick
       estimated band depth at maximum, as a fraction of screen height: ______
          (the prediction is about 15 lines, roughly 6% of the picture)
       VRAM/FR value at which the band first became noticeable: ________
       PHOTOGRAPH ATTACHED:  YES / NO     <-- the most valuable image here
       Verdict:  PASS / FAIL
       notes:  ____________________________________________
```

---

## Check 12 — Integrated stress test, 30 minutes

```
 Start:  time ________   ITERATIONS ________  ERRORS ________  MISSED ________
 End:    time ________   ITERATIONS ________  ERRORS ________  MISSED ________
 ITERATIONS wrapped through zero ______ times   (expected, roughly every 18 min)

 Controller worked during the run?  YES / NO
 Picture stayed clean for the whole run?  YES / NO
 Display still animating at the end?  YES / NO
 Menu clean after pressing B?  PASS / FAIL

 Verdict:  PASS / FAIL
 Photograph of final counters attached:  YES / NO

 If ERRORS became non-zero, ITERATIONS value when first noticed: ________
```

---

## Check 13 — Battery retention

**Record NOT APPLICABLE if you only have a flash cartridge.** A flash cartridge
keeps saves on its microSD card, so a pass here would not be battery evidence.

```
 Cartridge used:  dedicated board with battery / flash cartridge
 Battery fitted and measured voltage (if known): ________ V

 Slot numbers before power-off:  A ______  B ______
 10-minute test
    waited:  ________ minutes     cartridge removed from console?  YES / NO
    slot numbers after:  A ______  B ______
    Verdict:  PASS / FAIL / NOT APPLICABLE
    photographs (before and after) attached:  YES / NO

 24-hour test
    waited:  ________ hours
    slot numbers after:  A ______  B ______
    Verdict:  PASS / FAIL / NOT RUN
```

---

## Check 14 — Lockout compatibility

```
 Tested on an unmodified front-loading NES-001?  YES / NO
 Cartridge lockout chip fitted (if a dedicated board):  yes / no / unknown
 Verdict:  PASS / FAIL / NOT TESTED
 If FAIL: screen flashed rhythmically?  YES / NO     video attached:  YES / NO
```

---

## Anything else

Anything that surprised you, looked wrong, or that the guide did not mention:

```
________________________________________________________________
________________________________________________________________
________________________________________________________________
________________________________________________________________
```

Was anything in the guide unclear, wrong, or impossible to follow?

```
________________________________________________________________
________________________________________________________________
```

---

Until this comes back filled in, **no physical capability of any cartridge or
console is established by this project**, and its documentation says so
throughout.
