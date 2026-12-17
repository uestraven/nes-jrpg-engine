# 024-E-R2 — Executive revalidation

Two ROMs. **Play candidate B.** Candidate A is the engine's own demonstration
build and is included only so a reviewer can confirm both carry the same
engine.

| | file |
|---|---|
| **The candidate — the intended experience** | `candidate-B-M2-F4R2-celestina-combat-demo.nes` |
| The engine demonstration build | `candidate-A-jrpg-engine-demo.nes` |

`SHA256SUMS.txt` carries both identities. Nothing here is merged, tagged or
published.

---

## What to look for

This revision answers the five observations on the R1 candidate. **No mechanic
changed** — the same initiative, accuracy, damage and resolver — and the
approved timings are untouched: 48-frame playback, 32-pixel reach, 16-frame
idle, 20-frame hurt, 48-frame reading hold, DEFEND holds position.

### 1. The command prompt only appears when you can give a command

`CHOOSE A COMMAND` used to return after **every** action, including an
enemy's, and then sit there through initiative generation and the next
enemy's whole turn. It now appears at the moment a party member actually
receives a turn, and the line is **cleared** the rest of the time.

> Watch the message line through two or three enemy turns in a row. It should
> never invite you to choose while an enemy is acting.

### 2. The highlighted name is the member whose turn it is

The yellow name used to stay lit on whoever acted last — through enemy turns,
through playback, and before anyone had been given a turn at all.

> Watch the party panel. Exactly one name is highlighted while you are
> choosing, and **no** name is highlighted while an enemy acts or while an
> action plays back.

A name may remain lit for **two frames** after ownership passes. That is the
floor for background tiles and is reported rather than hidden.

### 3. When a party member is hit, the member flickers

The hurt pose alone was not noticeable — it is a posture change inside one
small figure, shown for a third of a second while you are watching the enemy
side. The struck member now **blinks**: two frames present, two absent, five
times. The approved artwork still draws on the frames it is present and the
reaction is exactly as long as before.

### 4. When an enemy attacks, THAT enemy animates

Only the acting creature. It **blinks three times** during its approach and
then holds steady through the recovery. No other enemy moves, the battlefield
does not flash, and nothing is tinted.

> With **FOUR GRUBS** selected, watch the three grubs that are not acting.
> They should be perfectly still.

### 5. When an enemy is hit, THAT enemy reacts — differently

The struck creature **leaves the screen once, for about a fifth of a second**,
and comes back. One long absence against the attack's three quick pulses, so
you can tell a blow landing from a blow being thrown without reading the text.

> **An enemy that DEFENDS does not blink at all.** That is deliberate: nothing
> strikes, and the message line names the command. A third rhythm would read
> as an attack that did nothing.

### 6. The acting member steps forward again

Worth confirming explicitly, because fixing (2) briefly broke it: during
playback the acting member should change pose **and** advance toward the
enemies and return. If a member stands still through its own attack, that is
a regression and not a design change.

---

## Selecting the scenes

| gesture | effect |
|---|---|
| **SELECT** | cycle the environment (MEADOW, CAVERN) |
| **B held + SELECT** | cycle the formation (FOUR GRUBS, MIXED, THE WARDEN, COLOSSUS) |
| **START** | leave the battle |
| A / d-pad | the battle interface |

The two single-enemy formations — **THE WARDEN** and **COLOSSUS** — are the
large creatures. Their artwork is too big to rewrite inside one frame, so each
blink edge takes two frames and the creature may be visible as half-painted
for a single frame at each edge. That is measured, expected, and confined to
those two formations, which have no neighbour to disturb.

---

## If the battle seems to stop responding

**Defeat every enemy and the battle does not end** — victory and defeat are
deferred to a later milestone, so when the last creature falls the turn
scheduler has no one left to give a turn to and the command menu simply sits
there. That is the known deferral, not a hang.

**Press START from the command menu to leave.** The gesture is deliberately
ignored during an action's playback, so a START pressed while a character is
mid-attack does nothing; wait for the menu and press it again. Leaving and
re-entering restores a full formation and the party's full HP.

Reaching that state is quick because **WREN is deliberately the roster's
outlier** — level 9, 999 HP, attack 40, authored that way so the engine's
16-bit HP and MP fields are exercised by real content — and one blow from
WREN removes an 18-HP grub. Nothing about that is a balance decision yet.

## What is NOT in this revision

* **The weak pose is still hard to read, and that is an artwork finding, not a
  defect.** The engine selects it correctly — measured, six of six checks,
  including that HP at exactly a quarter of maximum counts as weak and that KO
  takes precedence. But the weak frame turns out to be the idle frame
  **shifted down three rows**, and a sprite that merely sits lower in a party
  that stands still does not read as a character in trouble. It is returned to
  the artwork workstream; no engine change is proposed.
* **Critical hits are rare on purpose.** The authored luck gives every
  combatant a 2–4% chance, and the probability was **not** raised to make one
  easy to find. The message line reads `CRITICAL` when one lands.
* No victory, defeat, rewards or saved progress.
