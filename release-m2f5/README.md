# M2-F.5 — functional abilities, costs, statuses and expanded enemy AI

The qualified candidate for Executive playtest. Assignment 025-E.

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| SHA-256 | `45fd28782bfc5b1c79c9cec7a9d14e56f3470fb381c56bf27b42c91c3ba10863` |
| reproducible | a complete second build is **byte-identical** |
| gate | **1,533 / 1,533, zero skips** |
| independent emulator | **54 Mesen items, 3,657 checks, 0 failed** |
| negative controls | **13: 12 discriminating, 1 masked, 0 not proven** |
| new permanent RAM | **none** |

The full report is `docs/milestones/M2F5_QUALIFICATION.md`. The living
description of what was built is `docs/architecture/ABILITIES_AND_STATUS.md`.

---

## What is in this directory

* `jrpg-engine-demo.nes` — the ROM, and `SHA256SUMS.txt` covering every file.
* `jrpg-engine-demo-manifest.json` — the build manifest.
* `qualification-summary.json` — the Mesen suite's machine-readable result.
* 61 PNG captures.

**EVERY CAPTURE IS ATTRIBUTED BY THE ROM HASH ITS RUN RECORDED, NEVER BY ITS
MTIME.** A capture older than the ROM may be perfectly valid — `make validate`
performs a complete second build and so makes the ROM newer than captures that
belong to it — and a capture from an earlier build is an earlier build's
frame, whatever its timestamp says. The first packager this project wrote
collected 78 PNGs from runs against ROMs that no longer existed.

Of the captures this run produced: **61 are here**, from the six items this
milestone's claims rest on; **257 more were produced by other items on this
same ROM** and are left in `build/evidence/` rather than duplicated into a
package meant to be read; **381 files were excluded** as belonging to a
different ROM (the diagnostic ROM, the isolated fixtures) or to no listed
blob.

---

## How to play it

Any NES emulator with MMC3 (mapper 4) support, or a flash cartridge. The ROM
is NES 2.0, 512 KiB PRG, 256 KiB CHR, NTSC.

### Reaching a battle

| Control | Effect |
|---|---|
| D-pad | walk |
| A | interact |
| **B held + A** | change map |
| **SELECT + A together** | **enter a battle** |
| SELECT (in a battle, at the menu) | cycle the formation |
| B + SELECT (in a battle) | cycle the environment |
| START (in a battle, at the menu) | leave the battle |

**SELECT and A must be pressed on the SAME frame.** Pressed in sequence the
gesture does not register: the NMI is off through a forced-blank scene load,
so `pad1` keeps its stale value across one.

### In a battle

| Control | Effect |
|---|---|
| UP / DOWN | move the cursor |
| A | choose |
| B | go back |
| **SELECT (in target selection)** | **toggle single ⇄ all targets** |

Choosing MAGIC or SKILL opens the acting character's own ability list. **The
list is per character and authored**, so ROWAN, SABLE, BRIAR and WREN each
carry a different four.

---

## What to look for

Each of these is a mechanic 025 asked for, and each is reachable by hand.

1. **An ability costs something.** Cast anything with an MP cost and watch the
   MP figure in the status panel fall by exactly the authored amount. The
   figure follows the battle-local pool, not the persistent party copy.
2. **A multi-hit ability pays once.** FLURRY strikes three times and costs
   what one strike does.
3. **An unaffordable ability is refused.** **BRIAR carries BLAZE
   deliberately**: it costs 9 MP against a maximum of 4, so it can never be
   paid for. The action is refused before anything is spent — no deduction, no
   turn consumed.
4. **An HP cost cannot kill the payer.** LUNGE costs HP and is refused when
   paying would leave zero.
5. **A heal saturates and never revives.** MEND stops at the maximum; a
   knocked-out ally is refused.
6. **A revival works and the revived member waits a round.** WAKEN restores a
   knocked-out ally; it cannot act until the next round.
7. **Group targeting is the ability's and the choice is yours.** BLAZE and
   RALLY permit all-target; SELECT widens the cursor to four and narrows it
   back to the same one. A single-target ability refuses the toggle, and the
   cursor never disagrees with what is struck.
8. **Statuses apply, tick and expire.** FROST can apply Slow; the enemies can
   apply Poison, Sleep and more. Durations tick once per round, at the round
   boundary.
9. **Enemies choose.** Each enemy class has an authored weighted rule list.
   A GRUB mostly attacks and sometimes uses a skill; the CRAWLER casts; the
   COLOSSUS defends.

### What you will NOT see, and it is not a defect

* **No victory or defeat.** Nothing ends a battle but START. A wiped party
  idles; leaving and re-entering restores it, because no battle writes the
  persistent party state.
* **No message when a turn is skipped.** A slept or paralysed combatant's turn
  passes silently. Bank 4 has no bytes left for the message.
* **MP comes back on re-entry.** Battle-local MP is copied from the persistent
  pool when a battle starts and is never written back.
* **No elemental effect.** The element is authored and compiled; nothing reads
  it yet.
* **No Resonance mark.** The artwork and the state are there; nothing earns
  one.

---

## Honesty note on the evidence class

Everything above is **host-verified, emulation-verified or
independent-emulator-verified**. **Nothing here has been observed on real
hardware.** The `world-abilities` Mesen item's MP claim is the strongest
visual evidence in this package: it decodes the status panel's MP field out of
the PPU nametable and requires it to agree with the combatant model — and it
failed on a real defect before it passed.

No balance claim is made. Every magnitude, chance and duration is
demonstration content.
