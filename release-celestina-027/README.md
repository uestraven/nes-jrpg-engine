# Celestina — M2-F.7 playtest package (027-R1)

**This is the Celestina game ROM, which is the primary production target and
the sole Executive playtesting target.** The placeholder engine demonstration
is an internal engineering and regression resource and is not in this package.

| | |
|---|---|
| ROM | `celestina-jrpg.nes` |
| Manifest | `celestina-jrpg-manifest.json` |
| Built by | `game/celestina-demo/build-game.sh` |
| Branch | `m2f7-battle-outcomes` |

The SHA-256 of every file is in `SHA256SUMS.txt`. Verify with
`sha256sum -c SHA256SUMS.txt` from inside this directory.

---

## The correction in this build — read this first

**A defeated creature no longer vanishes before the attack that killed it.**
In the previous candidate a lethally struck enemy disappeared the instant its
damage was calculated, so you watched the attack animation, the damage figure
and the outcome line play out against empty ground. The visible order is now

> attack animation → damage feedback → the creature disappears → next action
> or victory

and **nothing was slowed down to achieve it**: the creature's disappearance IS
its final damage reaction, which is the same brief absence every struck
creature already shows. A survivor comes back from that absence; a casualty
does not.

Worth watching for specifically:

* the last hit on a creature plays its **whole** animation with the creature
  still there;
* the creature then blinks out, exactly as a damaged creature blinks, and
  stays out;
* its neighbours are untouched, and an already-dead creature never flickers
  back during a later attack;
* `VICTORY` arrives after the final creature has gone, not before.

A second route to the same symptom was found while qualifying this and is
also fixed: after changing formation mid-battle, a stale countdown could blank
a struck creature during playback.

## What is new in M2-F.7 — read this next

**A battle can now END.** Before this build a fight went on for ever: the
enemies could be reduced to nothing and the scene simply kept asking you to
choose, because victory, defeat and escape did not exist. All three do now.

* **Victory** — the last enemy falls, the final action finishes playing, the
  message line reads **`VICTORY`** followed by the experience total, and the
  battle returns you to the overworld by itself. You do not press `START`.
* **Escape** — `FLEE` is a real command. It either works, and the line reads
  **`ESCAPED`** before the scene leaves, or it fails, the line says so, and
  **the attempt costs that character its turn** and the fight continues.
* **Defeat** — if every party member is incapacitated the battle ends with
  **`PARTY DOWN`** and returns to the overworld. **There is no game-over screen
  and no penalty**: those belong to a later milestone, and this build
  publishes the result rather than inventing a consequence for it.

**A defeated enemy disappears.** Its artwork is removed on the frame its last
damage reaction plays and the battlefield behind it is restored — the ground,
the texture, the horizon. It does not come back, it cannot be targeted, and it
does not act. Its neighbours are untouched.

**Your HP and MP carry out of the fight.** After a victory or a successful
escape, whatever the party has left is written back and is still there the next
time you fight. Poison and Blind carry out too. Everything else a battle
produces — marks, buffs, the turn order — is battle-only and is cleared.

**A defeat writes nothing back.** The party that walked in is the party you
still have, which is deliberate: there is no recovery policy to apply yet, so
the engine declines to invent one.

---

## Getting into a fight

Hold `SELECT` and press `A` in the overworld. Inside the battle, hold `B` and
press `SELECT` to change the formation, and press `SELECT` alone to change the
environment. `START` still leaves a battle immediately — that is the
demonstration exit and is unchanged.

---

## START HERE — the four things to check, in order

### 1. Victory, and the experience figure

**FOUR HARES is the right encounter for this one.** It is where you land
first, the hares have 18 HP each, and a single `MAGIC` FLAME does about 56 — so
one spell removes one hare and four actions finish the fight.

What to watch for, in this order:

1. The last hare's damage figure appears as usual.
2. Its artwork **vanishes** and the ground behind it is intact — no black box,
   no hole, no leftover edge.
3. The line then reads **`VICTORY   16`**.
4. A few seconds later the overworld comes back on its own, and you can walk.

**16 is the authored total, not a placeholder**: a thorn hare is worth 4 and
there are four of them. The other encounters pay

| Encounter | Experience |
|---|---|
| FOUR HARES | 16 |
| MIXED | 17 — a crawler at 9 and two hares at 4 |
| THE WARDEN | 30 |
| COLOSSUS | 60 |

**The figure is published for a future progression system and nothing spends
it yet.** Levelling, accumulation and inventory are M3. What this build
guarantees is that the number is the authored sum, that it is calculated
**exactly once**, and that a second battle recalculates rather than inheriting
the first's.

### 2. The enemy that disappears, one of several

Fight **MIXED** (hold `B`, press `SELECT` once). Kill **one** hare and leave
the crawler alive.

* The dead hare's cell is **ground**, drawn as the battlefield draws it.
* The crawler and the other hare are **exactly as they were** — this is the
  part worth looking at closely, because the removal paints over the
  background and a mistake there would show up on a neighbour first.
* Keep playing for a while. The removed hare must stay removed — not flicker
  back during the next attack animation, not reappear when another creature is
  struck.

### 3. Escape, both ways

From any encounter, choose **`FLEE`**.

* It is a **chance**, not a certainty. It depends on the acting character's
  agility against the fastest living enemy's, plus a little luck, and it is
  clamped so that nothing is ever hopeless or ever guaranteed — between about
  5% and 90%.
* **A failure costs the turn.** The line tells you the escape failed and play
  moves on to the next combatant. That is the authorised behaviour, not a
  dropped input.
* **WREN is the one to try it with** — her agility is far above the rest of the
  party, so she escapes most of the time. A slower character against THE
  WARDEN is the other end of the range.
* A success reads **`ESCAPED`** and the scene leaves. **Your HP and MP are
  kept**, exactly as after a victory. Re-enter and check the figures.

**No encounter in this build forbids escape.** The engine and the asset
compiler support marking an encounter unescapable, and nothing in the shipped
content uses it: which encounters a player may not flee is a content decision
and is not mine to make. The capability is tested, not exercised.

### 4. Defeat

This one takes deliberate effort, and that is worth knowing before you try.

**COLOSSUS is the encounter for it** — 240 HP, and it hits hardest. Choose
`DEFEND` or `ITEM` every turn, do not heal, and let it work. When the last
member goes down:

* The line reads **`PARTY DOWN`**.

  **It does not read `DEFEATED`, and that is deliberate.** `DEFEATED` already
  appears on this line whenever a creature you struck is killed, so announcing
  a party wipe with the same word would be unreadable — and a party wipe is
  reached by enemy attacks that each put that word on the line on the way
  past.
* The overworld comes back. **Nothing else happens** — no game-over, no
  penalty, no teleport, no lost progress.
* **Your party is exactly as it was before the battle.** Walk back in and the
  figures are the pre-battle ones. That is defeat declining to write anything
  back rather than a healing mechanic.

**Where both sides go down together, defeat wins.** If your last member and
the last enemy fall on the same action, the battle is a defeat and not a
victory. That is an explicit decision of the delegation, not a tie-break
accident.

---

## What has NOT changed

* Resonance, the marks and all three combinations, exactly as in 026-G-R1.
* The MAGIC / SKILL split and the context-sensitive command column.
* Every ability, its cost, its target and its numbers.
* The artwork — Celestina's sprites and the Thorn Hare are byte-for-byte the
  approved ones.
* The overworld, the maps, the NPCs and the water.

---

## Known limitations, stated rather than discovered

1. **No game-over, no checkpoint, no defeat penalty.** M3 owns them. The
   defeat result and the final combat state are published for that handler.
2. **Nothing spends the experience.** It is calculated, displayed and
   published; accumulation and levelling are M3.
3. **No encounter forbids escape** — see §3.
4. **An enemy's removal is permanent for the battle, not a death animation.**
   The final damage reaction is the disappearance; there is no separate
   dissolve, and differentiated effects are BPI-002.
5. **`START` still exits a battle.** The diagnostic controls have not yet been
   separated from the gameplay controls — a maintenance obligation carried
   since M2-E and not in this milestone's scope.

---

## The captures

The PNGs are frames the emulator rendered **while the qualification items were
passing against this exact ROM**, attributed by the ROM hash each run
recorded: **34 of them, with 2 excluded as another ROM's and 0
unattributable**. The counts are printed by the packager rather than
hidden.

`command-column-party-slot-0.png` to `…-slot-3.png` are the four command
columns in roster order (CELESTINA, SABLE, BRIAR, WREN); slot 1 is the
five-row one. The emulator names its own captures after the engine
demonstration's roster, so they are renamed here rather than shipped with the
wrong character's name on them.
