# Celestina — M2-F.6 playtest package (026-G-R1)

**This is the Celestina game ROM, which is the primary production target and
the sole Executive playtesting target.** The placeholder engine demonstration
is an internal engineering and regression resource and is not in this package.

| | |
|---|---|
| ROM | `celestina-jrpg.nes` |
| Manifest | `celestina-jrpg-manifest.json` |
| Built by | `game/celestina-demo/build-game.sh` |
| Branch | `m2f6-resonance` |

The SHA-256 of every file is in `SHA256SUMS.txt`. Verify with
`sha256sum -c SHA256SUMS.txt` from inside this directory.

---

## What is new since 026-F-R2 — read this first

**A character is no longer offered a command it cannot use.** MAGIC is absent
from the command list when the acting character knows no magic, SKILL is absent
when it has no weapon skills, and the remaining commands **move up** so there
is never a blank row you can land the cursor on.

**In this party that is SABLE.** She is the only one of the four with no weapon
skill at all, so when her turn comes up the command column reads

```
>ATTACK
 MAGIC
 DEFEND
 ITEM
 FLEE
```

— five rows, no SKILL, and nothing below FLEE. CELESTINA, BRIAR and WREN each
carry both kinds and still see all six. **The quickest check is to let the turn
order reach SABLE and watch DEFEND sit where SKILL used to be**, then hold DOWN
through a full cycle and confirm the cursor never stops on an empty row.

Nothing else about the commands changed: each one still does exactly what it
did, the cursor still wraps, and `B` still backs out of a list.

`command-column-party-slot-0.png` to `…-slot-3.png` are the four columns as the
emulator rendered them during qualification, one per party slot in roster order
(CELESTINA, SABLE, BRIAR, WREN). **Slot 1 is the five-row one.** The emulator
names its own captures after the engine demonstration's roster, so they are
renamed here rather than shipped with the wrong character's name on them.

### What was new in 026-F-R2

**MAGIC and SKILL are now different menus.** They showed the same abilities —
every character's whole list appeared under both commands, so pressing SKILL
offered spells. Each command now lists only its own abilities, and **the
command each Resonance ability lives under is named in every step below**.

Nothing else changed about the menus: the same characters have the same
abilities at the same costs, and every Resonance combination is the same
combination.

**AND THE ICE COMBINATION NOW LANDS AS OFTEN AS IT SHOULD.** Testing the ice
walkthrough found a real engine defect that had nothing to do with the menus:
FROST carries a 40% chance of slowing its target, and when that chance FAILED
the mark application was sent to the wrong combatant and never rolled for at
all. FROST is the only mark-applying ability with a chance-based side effect,
which is why only the ice line showed it and why the fire line always worked.
Measured before the fix: nine of thirteen landed FROST casts never rolled for
a mark. Expect the ice sigil roughly half the time now, as the fire sigil
already appeared.

**Resonance.** A damaging ability can leave a **mark** on the combatant it
strikes; a later compatible ability from a **different** combatant consumes the
mark and hits harder. Both sides have it — the party can resonate on an enemy
and the enemies can resonate on a party member.

A mark is drawn as a small sigil above the marked combatant, one shape per
element, and it disappears the moment it is consumed or expires.

---

## START HERE — the encounter where Resonance works

**Enter a battle, then from the command menu hold `B` and press `SELECT`
twice, to reach THE WARDEN.** Do the first walkthrough there. One press reaches
MIXED, which also works; **FOUR HARES, the encounter you land in first, is the
one place a mark cannot be made to stick**, and §1 explains why so you do not
have to find out by trying.

Two notes on the gesture, both worth having before you use it:

* **`SELECT` alone cycles the ENVIRONMENT** (meadow / cavern) and leaves the
  creatures alone. It is `B` **held** plus `SELECT` that changes the formation.
* **Use it from the command menu, not while choosing a target.** During
  targeting, `SELECT` is the single/all-target toggle.

### Walkthrough 1 — fire

1. With **SABLE**, **WREN** or **CELESTINA**, cast **FLAME** — under
   **MAGIC** — at the Warden. A
   **fire sigil** should appear above it. It will not appear every time — the
   chance is roughly half, and a miss applies nothing at all, so repeat the
   spell until a sigil appears.
2. Then, with **CELESTINA** or **BRIAR** — a **different** character — use
   **LUNGE**, which is under **SKILL**, on the Warden. Three things should happen together: the sigil
   **vanishes**, the message line reads **`RESONANCE`** followed by the damage
   figure, and that figure is about **half again** what LUNGE normally does.

### Walkthrough 2 — ice

1. With **SABLE**, cast **FROST** — under **MAGIC**, which on her five-row
   column is the second entry — at the Warden. An **ice sigil** should
   appear. SABLE is the only character who can apply it, and she has 30 MP
   against FROST's 4 — so there are about seven attempts per battle. Leave and
   re-enter the fight (`START`, then the entry gesture) if you run her dry.
2. Then, with **WREN**, use **FLURRY**, which is under **SKILL**, on the
   Warden. The same three things:
   the sigil vanishes, the line reads `RESONANCE` with the figure, and the
   damage is higher than FLURRY's usual.

**FLURRY strikes three times**, so the reaction's bonus lands on the hit that
consumed the mark rather than on all three.

### The three combinations

| Mark | Applied by | Consumed by |
|---|---|---|
| **fire** | `MAGIC` FLAME — SABLE, WREN, CELESTINA · `MAGIC` BLAZE — SABLE, BRIAR | `SKILL` **LUNGE** — CELESTINA, BRIAR |
| **ice** | `MAGIC` FROST — SABLE | `SKILL` **FLURRY** — WREN |
| **dark** | DRAIN — a thorn hare | **SPORE** — a different thorn hare |

**Every mark is applied under `MAGIC` and consumed under `SKILL`** — so the
follow-up always comes from a character that HAS a SKILL command, which SABLE
does not. That is consistent rather than coincidental: the two consumers are a
weapon lunge and a three-hit flurry, and she carries neither.

**Every mark is applied under `MAGIC` and consumed under `SKILL`.** That falls
out of what the abilities are rather than being a rule: an ability is a SKILL
when it is authored as a physical one, and the two consumers are a weapon
lunge and a three-hit flurry. The enemies' DRAIN and SPORE are not on any
menu.

**WREN carries FLURRY instead of BLAZE in this build.** That is a provisional
demonstration substitution, not a progression or balance decision: before it,
FROST applied an ice mark that nothing in the game could consume, which reads
as the mechanic being broken. SABLE and BRIAR keep BLAZE, so group magic is
unchanged, and WREN keeps FLAME.

**A character cannot react to its own mark.** CELESTINA carries both FLAME and
LUNGE; using both herself will not produce a reaction, by design — the mechanic
is a combination between characters.

---

## What to look for, in order

### 1. Why FOUR HARES is not the place to start

A hare has **18 HP** and FLAME does about **56**, so the hare that would carry
the mark **dies to the spell that applies it** — and a defeated combatant
carries no mark. That is the mechanic behaving correctly, and FOUR HARES is
retained unchanged as the ordinary low-level encounter it was. It simply cannot
demonstrate Resonance, which is why the walkthrough above starts elsewhere.

### 2. The mark's lifetime

A mark lasts through the end of the **following** round and then goes. If
nothing consumes it, it should simply disappear at a round boundary — not
linger, and not vanish immediately.

### 3. The enemies doing it to you

Thorn hares now occasionally cast **DRAIN**, which leaves a **dark sigil** on a
party member, and **SPORE**, which reacts to it. Watch for a sigil appearing
over one of your own characters and a later hare hitting that character
harder.

**SPORE also inflicts poison**, so a marked character may start losing a few HP
each round. That is new and deliberate — the alternative reactor inflicted
*sleep*, which could lock a character out of the fight entirely, and that was
judged too harsh for the first encounter.

### 4. What should NOT happen

* The message line should never say `RESONANCE` for an ordinary hit, and never
  keep saying it into the next action.
* A sigil should never appear on a character or creature an attack **missed**.
* A sigil should never be left behind after the creature carrying it is
  defeated.
* Two sigils should never overlap each other or the targeting cursor.
* Nothing should flicker or disappear when several sigils are on screen at
  once — up to eight can be, and the sprite budget was measured with all eight
  up.

---

## Known limitations carried into this playtest

1. **Victory and defeat are still not processed.** A wiped party idles; leave
   and re-enter the battle.
2. **The sigil artwork is placeholder.** Three shapes — fire, ice, dark — drawn
   to be distinct in silhouette rather than finished. Artistic approval has not
   been sought.
4. **A party member cannot consume a mark on another party member**, and an
   enemy cannot consume one on another enemy. A mark lands on the side the
   applier attacks and a reaction needs that combatant hit, so each side
   resonates with itself. This is structural, not a gap in the content.
4. **The ice line is rate-limited by SABLE's MP.** She is the only FROST
   carrier and 30 MP buys about seven attempts per battle at roughly even
   odds, so an unlucky fight can show none. Leaving and re-entering restores
   it. Both combinations were verified through authentic controller input
   before this package was built.

---

## The captures in this directory

Frames the emulator rendered **while the qualification items were
passing**, from `game/celestina-demo/evidence-026fr1/mesen/`. Each is
attributed by the `rom_sha256` its own run recorded, not by its timestamp:
`make validate` performs a complete second build, so a mtime comparison drops
captures that are perfectly valid for the ROM.

They are the composed battle scenes, the ability interface and the resting
poses. **None of them shows a Resonance sigil or the `RESONANCE` message**, and
that is honest rather than an omission: the authentic Mesen items drive the
inherited battle checks, and both a mark and a reaction require a successful
application the item does not force.

What qualifies those two is the unit tier, reading the hardware state rather
than a screenshot: `EmulatedResonanceOccupancy` and
`test_an_injected_mark_renders_its_own_elements_sigil` rasterise OAM, and
`test_a_reaction_announces_itself_on_the_message_line` and
`test_a_multi_entry_reaction_still_announces` decode the **nametable**. The
placement is additionally proven at compile time. See
`docs/milestones/M2F6_QUALIFICATION.md` §6 and
`docs/milestones/M2F6R1_REQUALIFICATION.md` §1.
