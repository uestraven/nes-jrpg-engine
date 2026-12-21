# Celestina — M2-F.6 Resonance playtest package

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

## What is new

**Resonance.** A damaging ability can leave a **mark** on the combatant it
strikes; a later compatible ability from a **different** combatant consumes the
mark and hits harder. Both sides have it — the party can resonate on an enemy
and the enemies can resonate on a party member.

A mark is drawn as a small sigil above the marked combatant, one shape per
element, and it disappears the moment it is consumed or expires.

---

## What to look for, in order

### 1. A deliberate party combination

**This is the thing to try first, and it needs the right encounter.**

* Enter a battle and press **`B` held + `A`** to cycle to a formation with a
  creature that survives a spell — **THE WARDEN** or **MIXED**. On **FOUR
  HARES** the hares have 18 HP and FLAME does about 56, so the hare that would
  carry the mark dies to the spell that applies it. That is the mechanic
  behaving correctly and it is why the first formation is the wrong place to
  look.
* With **SABLE** or **WREN**, cast **FLAME** at the creature. A **fire sigil**
  should appear above it. It will not appear every time — the chance is about
  41% for these characters, and a miss applies nothing at all.
* Then, with **CELESTINA** or **BRIAR** — a *different* character — use
  **LUNGE** on the same creature. The sigil should **vanish** and the damage
  should be about **half again** what LUNGE normally does.

**A character cannot react to its own mark.** CELESTINA carries both FLAME and
LUNGE; using both herself will not produce a reaction, by design.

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
2. **No message says "Resonance".** The feedback is visual — the sigil
   appearing, persisting and vanishing, with a larger damage figure. A dedicated
   outcome message was priced and not taken, because both code banks are at
   their authorised ceilings; §9 of `docs/milestones/M2F6_QUALIFICATION.md`
   states the cost.
3. **The sigil artwork is placeholder.** Three shapes — fire, ice, dark — drawn
   to be distinct in silhouette rather than finished. Artistic approval has not
   been sought.
4. **A party member cannot consume a mark on another party member**, and an
   enemy cannot consume one on another enemy. A mark lands on the side the
   applier attacks and a reaction needs that combatant hit, so each side
   resonates with itself. This is structural, not a gap in the content.
5. **Ice marks are reachable but their reactor is not in the shipped party.**
   FROST applies an ice mark and FLURRY reacts to it; FLURRY is on no
   character's authored list in the Celestina roster.

---

## The captures in this directory

Nine frames the emulator rendered **while the qualification items were
passing**, from `game/celestina-demo/evidence-026f/mesen/authentic/`. Each is
attributed by the `rom_sha256` its own run recorded, not by its timestamp:
`make validate` performs a complete second build, so a mtime comparison drops
captures that are perfectly valid for the ROM.

They are the composed battle scenes and the ability interface. **None of them
shows a Resonance sigil**, and that is honest rather than an omission: the
authentic Mesen items drive the inherited battle checks, and a mark requires a
successful application the item does not force. The sigil's appearance is
qualified by `EmulatedResonanceOccupancy` and
`test_an_injected_mark_renders_its_own_elements_sigil`, which read OAM
directly, and by the compile-time placement proof — §6 of
`docs/milestones/M2F6_QUALIFICATION.md`.
