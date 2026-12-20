# Celestina JRPG — the consolidated production ROM, with the Thorn Hare

EN001-B. **This is the game, and it is the only artifact submitted for
playtesting.** Every earlier release directory is untouched and verifies
against its own `SHA256SUMS.txt`.

| | |
|---|---|
| **game ROM** | **`celestina-jrpg.nes`** |
| **SHA-256** | **`0f5ba57d285638384347680d7066c26876681e797d4aa989c87abeeabee0b29d`** |
| reproducible | a complete second build is **byte-identical** |
| game regression | **81 / 81** |
| independent emulator | **25 Mesen items, 2,484 checks, 0 failed** |
| approved artwork | reconstructs `mask.json` **32 of 32 rows** |
| new RAM / bank / CHR / palette allocation | **none** |

Built by `game/celestina-demo/build-game.sh`; add `qualify` to run everything
in the table above.

## What this ROM contains

* M2-F.5 functional abilities, status effects and enemy AI.
* 025-F's corrected **group damage reactions** — every struck enemy animates.
* 025-G's **visible ability costs**, multi-digit capable.
* 025-G's **functional limited-use abilities** — the charges are seeded.
* EN001-B's **approved Thorn Hare artwork**, replacing the placeholder GRUB
  in the Celestina game.

## Screenshots

| file | what it shows |
|---|---|
| `hare-meadow.png` | four Thorn Hares in MEADOW |
| `hare-cavern.png` | the same four in CAVERN, with the formation line reading `CAVERN  FOUR HARES` |
| `hare-targeting.png` | target selection against them |
| `ability-costs.png` | the ability list beside the Hares: `GUARD` free, `LUNGE 5HP`, `BLAZE 9MP`, `WAKEN X1` — all four cost forms |
| `battle-returned.png` | exploration after the battle returns |

All five are **authentic** execution — no injected state, no cheats, no save
states.

## The Thorn Hare

32 × 32, four by four tiles, background palette 2, composited over the
battlefield at build time through its transparency mask. The terrain shows
through: the creature is drawn, not boxed.

**Its statistics and behaviour are the placeholder's, unchanged** — hp 18,
attack 9, defense 4, agility 7, magic 0, resistance 2, luck 3, `aggressive`.
The directive retains them and EN001-B introduces no balance decision.

**Naming.** No enemy name is displayed anywhere in a battle — the message
repertoire is ten fixed strings — so the enemy's authored identifier is the
full `THORN HARE`. A formation name *is* displayed and the compiler bounds it
at ten characters, so `FOUR THORN HARES` (16) is refused and the line reads
`FOUR HARES`.

## What did not change

The engine demonstration ROM keeps the placeholder, as do every isolated
fixture and every other approved Celestina asset. Bank 4, bank 5 and bank 6
hold byte-for-byte the figures 025-G left; the CHR image is the same size and
the same three background banks; and the per-scene VRAM cost is identical at
56 of 64 cells.

No new ability, palette, animation system or allocation of any kind.

---

The engineering record is `docs/milestones/EN001B_REPORT.md`.
