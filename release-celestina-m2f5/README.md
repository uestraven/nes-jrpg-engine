# Celestina JRPG — the production game, with M2-F.5 integrated

Assignment 025-E-R1. **This is the game, and it is the only artifact submitted
for playtesting.**

| | |
|---|---|
| ROM | `celestina-jrpg.nes` |
| SHA-256 | `5ca2870e1512ca9449490e80ad9f444fd23014586f03e8ed4b7041468b70143d` |
| reproducible | a complete second build is **byte-identical** |
| game regression | **65 / 65** |
| independent emulator | **25 Mesen items, 2,484 checks, 0 failed** |
| approved artwork | reproduced **byte-for-byte** |
| new RAM / bank / CHR allocation | **none** |

Build it with `game/celestina-demo/build-game.sh`; add `qualify` to run
everything in the table above.

---

## How to play it

Any NES emulator with MMC3 (mapper 4) support, or a flash cartridge. NES 2.0,
512 KiB PRG, 256 KiB CHR, NTSC.

| Control | Effect |
|---|---|
| D-pad | walk |
| A | interact |
| B held + A | change map |
| **SELECT + A together** | **enter a battle** |
| SELECT, at the battle menu | cycle the formation |
| B + SELECT, in a battle | cycle the environment |
| START, at the battle menu | leave the battle |

**SELECT and A must land on the SAME frame.** Pressed in sequence the gesture
does not register: the NMI is off through a forced-blank scene load, so the
controller keeps its stale value across one.

In a battle: UP/DOWN move the cursor, A chooses, B goes back, and **SELECT in
target selection toggles single ⇄ all targets.**

Choosing MAGIC or SKILL opens **the acting character's own ability list** — the
party each carry a different four.

| | Abilities |
|---|---|
| **CELESTINA** | LUNGE, MEND, GUARD, FLAME |
| **SABLE** | FLAME, FROST, BLAZE, RALLY |
| **BRIAR** | GUARD, LUNGE, BLAZE, WAKEN |
| **WREN** | FLAME, BLAZE, RALLY, WAKEN |

---

## What to look for

Each is reachable by hand, and each is a mechanic M2-F.5 added.

1. **An ability costs something.** Cast anything priced in MP and watch that
   character's MP in the status panel fall by exactly the authored amount.
2. **A multi-hit ability pays once.** FLURRY strikes three times for one
   payment.
3. **An unaffordable ability is refused.** **BRIAR carries BLAZE
   deliberately** — 9 MP against a maximum of 4, so it can never be paid for.
   Nothing is spent and no turn is consumed.
4. **An HP cost cannot kill the payer.** LUNGE costs HP and is refused when
   paying would leave zero.
5. **A heal saturates and never revives.** MEND stops at the maximum; a
   knocked-out ally is refused.
6. **A revival works, and the revived member waits a round.** WAKEN.
7. **Group targeting belongs to the ability; the choice is yours.** BLAZE and
   RALLY allow it — SELECT widens the pointer to four and narrows it back to
   the same one. A single-target ability refuses the toggle, and the pointer
   never disagrees with what is struck.
8. **Statuses apply, tick and expire.** FROST can slow; the enemies can
   poison, sleep and blind. Durations tick once per round, at the boundary.
9. **Enemies choose from authored behaviour.** A GRUB mostly attacks and
   sometimes uses a skill; **the CRAWLER in the MIXED formation casts** —
   press SELECT at the menu once to reach it; the COLOSSUS defends.

### What you will not see, and why each is accepted rather than broken

* **No victory or defeat.** Nothing ends a battle but START. A wiped party
  idles; leaving and re-entering restores it, because no battle writes the
  persistent party state.
* **No message when a turn is skipped.** A slept or paralysed combatant's turn
  passes silently — bank 4 is at its authorised ceiling with no bytes for the
  message.
* **MP returns on re-entry.** Battle-local MP is seeded from the persistent
  pool at entry and never written back.
* **No elemental effect.** Authored and compiled; nothing reads it yet.
* **No Resonance mark.** The artwork and the state exist; nothing earns one.

---

## What changed in the game, and what did not

**Changed — four schema sections and one figure, all in
`resources-ch002c/battle/battle.json`:**

* `elements`, `abilities` and `behaviours`, taken from the engine's authored
  set verbatim. That set is explicitly generic — "nothing here is keyed to
  Celestina or to a particular enemy" — and reusing a set the engine's
  validation and its 1,533-test gate already exercise is lower risk than
  parallel content that would have to earn the same evidence again.
* `party_abilities`, which IS game content: the assignment above, fitted to the
  roster's actual statistics.
* **The CRAWLER's HP, 46 → 90.** It is the only CASTER in any formation and so
  the only enemy that can show an authored enemy ability. Turn order is by
  agility, so three party members act before it; at 46 HP it was measured dead
  before its first turn — the two GRUBs beside it published 101 actions each
  and the caster published **none**. This is a demonstration decision, not a
  balance one.

**Not changed:** every approved asset. Celestina's overworld sprite, her
battle poses, the sprite palettes, the battlefields, the enemy artwork and
placement, the party geometry, the icon palette, the maps, the tilesets — all
byte-identical, and `verify_ch002_artwork.py` re-derives the approved CHR from
the committed archive on every qualified build.

No engine code is keyed to Celestina. The engine compiles whatever a resource
root supplies, which is what `--resource-root` is for.

---

## Honesty notes

**`celestina-jrpg.nes` and `CH002-C-celestina-battle-demo.nes` are the same
bytes.** They are built from the same resource tree by the same engine, so
they coincide — two names for one build rather than two releases. The
CH002-C script is kept because §6 forbids discontinuing a regression fixture,
and only this artifact is submitted.

**The directive names `game/celestina-demo/resources/` and this builds from
`resources-ch002c/`.** The former is the CH001-D *overworld* tree: every
directory in it but `sprites/` is a symlink into `assets/world/`, so it carries
the engine's roster — ROWAN, not CELESTINA — and no Celestina battle artwork at
all. Building from it would have discarded approved artwork, which §3.3
forbids, so the production tree is the one that carries every approved asset.
§6 forbids renaming resource directories, so the tree keeps its name.

**Every capture here is attributed by the ROM hash its run recorded, never by
mtime.** 47 are included, from the battle and ability items; the rest of the
run's captures stay in `game/celestina-demo/evidence-m2f5/`. Two files were
excluded as belonging to another ROM.

**Evidence class: host-verified, emulation-verified and
independent-emulator-verified. Nothing here has been observed on real
hardware.** No balance claim is made — every magnitude, chance and duration is
demonstration content.
