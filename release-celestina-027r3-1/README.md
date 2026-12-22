# Celestina — 027-R3.1 pacing preview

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

## The four corrections in this build — read this first

### 1. A beat between the hit and the death — **now 24 frames**

027-R3.1 raises the interval from 15 frames to **24, about 0.40 seconds**
against the previous 0.25. Everything else about the sequence is unchanged:
the dissolve is still 32 frames and nonlethal attacks are not slowed at all.
This is the one thing to judge in this build.

### The interval, as it was described before

A defeated creature now stays on screen for a quarter of a second after its
flinch, with the damage figure still up, before it begins to dissolve. The
intent is that you can read what happened before the creature goes. **This
interval is provisional** — say if it wants to be longer or shorter.

Nonlethal hits are not slowed at all, and the interval happens once per
action however many creatures die in it.

### 2. Victory waits for you

The battle no longer returns to the overworld by itself. `VICTORY` and the
experience figure stay on screen until you **press A**. Holding A from the
attack that won the fight will not dismiss it — you have to release and press
again — and directions and B do nothing.

### 3. No more cursors over corpses

Choosing an all-target ability used to put a targeting pointer over defeated
creatures as well as living ones. Only eligible creatures are marked now.

### 4. The Resonance mark follows the attack

The sigil used to appear before the attack that caused it had played, which
gave the outcome away. It now appears after the attack and its flinch have
finished. A mark being *consumed* stays visible through the attack that
consumes it and goes with the outcome.

## The earlier corrections, still in

### 1. A dying creature now flinches before it dies

Previously a lethal hit skipped the damage reaction entirely: the creature was
struck and simply vanished, so the feedback every *surviving* creature gets was
missing exactly when it mattered most.

The order you should now see, every time:

> attack animation → **the creature flinches, exactly as a surviving one
> does** → it dissolves away → the next combatant acts, or `VICTORY`

### 2. The creature dissolves rather than disappearing

A defeated creature now breaks up in **alternating bands over about half a
second** instead of blinking out. Watch any kill and you should see the
creature half-there for several frames — that partial state is the death
animation, and it is what makes a death look different from a hit.

It is driven row by row, so it works the same on a thorn hare and on the
largest creature in the game.

**Victory now waits for it.** The announcement arrives after the last creature
has finished going, not over the top of it.

### 3. Running out of MP says so

Choosing an ability you cannot pay for used to display `NO TARGET`, which was
both wrong and the same message you got for every other refusal. It now says
which resource ran out:

| What happened | What you see |
|---|---|
| Not enough MP | `NOT ENOUGH MP` |
| Not enough HP | `NOT ENOUGH HP` |
| No charges left | `NO USES LEFT` |
| The caster is silenced | `SILENCED` |

A refused command **costs nothing**: no turn is used, no resource is spent,
and you stay in the menu and can choose something else or back out.

---

## What to look for, in order

1. **A nonlethal hit.** Attack a creature that survives. It blinks out briefly
   and comes back — unchanged from the build you last played.
2. **A lethal hit.** Finish one off. The *same* brief absence happens first,
   the creature comes back, and only then does it dissolve away. The whole
   attack animation plays with the creature still standing.
3. **A group attack.** Cast `BLAZE` under `MAGIC` on a mixed group. Creatures
   that die dissolve; creatures that survive come back. Nothing happens to
   their neighbours or to the ground.
4. **The last creature.** Watch it finish dissolving, then `VICTORY` with the
   experience figure.
5. **Run a caster dry.** Cast until the MP is gone, then try again: the line
   should read `NOT ENOUGH MP` and your turn should still be yours.

`nonlethal.txt`, `lethal.txt`, `group.txt` and `victory.txt` in this directory
are the frame-by-frame records of those four cases, taken from the
battlefield's own tiles during an authentic controller-driven run — `C` means
the creature is drawn, `B` that it is gone, `~` that it is partially
dissolved.

---

## What has NOT changed

* Every ability, cost, target and damage figure.
* Resonance and all three combinations.
* The MAGIC / SKILL split and the context-sensitive command column.
* The artwork — Celestina's sprites and the Thorn Hare are byte-for-byte the
  approved ones.
* Attack animation and damage reaction timings. **A kill takes about half a
  second longer than before, and that is the death animation.**

---

## Known limitations, unchanged from 027

1. No game-over, checkpoint or defeat penalty — M3 owns them.
2. Nothing spends the experience yet.
3. No encounter forbids escape; the capability exists and the content does not
   use it.
4. `START` still leaves a battle: the diagnostic controls have not yet been
   separated from the gameplay controls.

---

## The captures

The PNGs are frames the emulator rendered **while the qualification items were
passing against this exact ROM**, attributed by the ROM hash each run
recorded: **34 of them, with 2 excluded as another ROM's and 0
unattributable**.

`command-column-party-slot-0.png` to `…-slot-3.png` are the four command
columns in roster order (CELESTINA, SABLE, BRIAR, WREN); slot 1 is the
five-row one. The emulator names its own captures after the engine
demonstration's roster, so they are renamed here rather than shipped with the
wrong character's name on them.
