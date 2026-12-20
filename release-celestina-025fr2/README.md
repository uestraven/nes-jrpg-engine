# Celestina JRPG — corrected action sequencing

Delegation 025-F-R2, defect F5-PRES-002. **For focused Executive
revalidation.** EN001-B's ROM `0f5ba57d…` is preserved in
`release-celestina-en001b/`, and every earlier release package verifies
against its own `SHA256SUMS.txt`.

| | |
|---|---|
| **game ROM** | **`celestina-jrpg.nes`** |
| **SHA-256** | **`4e83f70ad0f3feff33c8a1859b39149c124a967ac6eb3fc5f00331b8f247f0bc`** |
| reproducible | a complete second build is **byte-identical** |
| game regression | **81 / 81** |
| independent emulator | **25 Mesen items, 2,484 checks, 0 failed** |
| water vblank margin | **109**, 1,308 writes, **0 outside vblank** |
| allocation | **none — bank 4 shrank 3 bytes** |

## What was wrong

Group-target abilities showed the enemies' damage reactions **before** the
acting character's attack animation. The reaction armed on `AF_APPLIED`, which
for a multi-entry action appears eleven frames before playback begins — so all
four creatures were already absent when the attack started, and stayed absent
through it.

## What to check

Choose **MAGIC → BLAZE**, press **SELECT** to widen the pointer to all four
Thorn Hares, and confirm. The order should now read:

1. the pointer is up, all four Hares visible;
2. the acting character walks out and casts — **the Hares stay put**;
3. the four flicker out and back, one after another;
4. the outcome line, then the next combatant.

An ordinary **ATTACK** should look exactly as it did; that case never had the
defect.

Measured frame sequence, group ability:

| event | frame |
|---|---|
| attack animation onset | **16** |
| damage reaction onset | **65** |
| action completion | **112** |

and single-target: **4**, **53**, **100**.

Sequential group reactions, which the delegation permits — each creature is
absent in turn rather than all on one frame.

## What did not change

No delay was added: the correction is a **condition**, not a timer. The
approved cadence is untouched (`BT_ANIM_FRAMES` 48, `BT_READ_FRAMES` 48,
`BT_HURT_FRAMES` 20, `BT_HURT_HIDE` 8), and so are the combat mathematics,
resource costs, RNG behaviour, the Thorn Hare artwork and the ability-cost
display.

## Screenshots

| file | what it shows |
|---|---|
| `hare-meadow.png` | four Thorn Hares in MEADOW |
| `hare-cavern.png` | the same in CAVERN |
| `targeting.png` | target selection |
| `ability-costs.png` | `GUARD` free, `LUNGE 5HP`, `BLAZE 9MP`, `WAKEN X1` |

All authentic execution — no injected state, no cheats, no save states.

---

The engineering record is `docs/milestones/F5PRES002_REPORT.md`.
