# M2-F.4-R1 — Executive revalidation

Five criteria failed. Each has a route below, and each takes under a minute.

**Two ROMs are provided and the second exists to make this quick.** Start with
the qualification encounter: it reaches a weakened and a knocked-out member in
about twenty seconds, where the playable candidate needs two to four minutes
of real play.

| | |
|---|---|
| **The candidate** — the intended experience | `candidate-B-M2-F4R1-celestina-combat-demo.nes` |
| **The qualification encounter** — same engine, lower party HP | `qualification-M2-F4-Q-celestina.nes` |

The encounter differs from the candidate in **starting HP and nothing else**.
No combat formula and no enemy statistic is altered; its resource root holds
one real file, its roster, and symlinks everything else to the candidate's.

## Controls

**The inherited `CONTROLS-BPI001.md` table is wrong about the battle
gestures.** Use these — they are taken from the code that reads the pad.

| In exploration | |
|---|---|
| **SELECT held + A**, same frame | enter battle |
| D-pad / A | walk / interact |
| **SELECT alone** | cycles diagnostic NPC populations — avoid during review |

| In battle | |
|---|---|
| Up / Down | move the command cursor |
| A | confirm |
| Left / Right / Up / Down | move the target pointer |
| B | cancel back |
| **SELECT** | change environment |
| **B held + SELECT** | **change formation** |
| **START** | leave the battle |

---

## 1. Party HP visibly decreases — the finding that rejected the candidate

**Use either ROM.** Enter a battle, take one turn with any command, then
**wait without pressing anything** while an enemy acts.

| Watch | Expect |
|---|---|
| the struck member's **HP figure** in the status panel | it **drops**, within the same action |
| the figure against the message | `HIT 3` and a drop of exactly 3 |

**What was wrong:** the panel displayed the *persistent* party HP, which no
battle writes, while the resolver damaged the combatant's. Measured on the
rejected ROM: six damaging attacks, combatant HP fell six times, **the
rendered digits changed zero times**.

## 2. Which enemy is attacking

Same wait. **A pointer appears beside the acting enemy** for the duration of
its action — the same cursor you use when choosing a target.

Enemies are background tiles with no poses, so before this nothing on the
battlefield distinguished an attacking enemy from an idle one.

## 3. Which party member is targeted

Same wait. **The targeted member's name lights up** in the status panel, in
the highlight colour, on the same row as the HP figure that is falling.

Previously the highlight marked whichever member acted *last* — a member
doing nothing — which was worse than no cue at all.

## 4. Weak and knocked-out members — **use the qualification encounter**

Enter a battle. On every party turn choose **`MAGIC`**, confirm an ability,
confirm a target. It consumes your turn, deals no damage and gives no
defensive bonus, so the enemies survive and keep attacking.

| About | Expect |
|---|---|
| 20 seconds | a member at a quarter of its maximum adopts the **weak** pose |
| 25 seconds | a member at 0 HP adopts the **KO** pose and **stays down** |
| after that | the knocked-out member is **skipped** — you are never asked for its command |
| about 75 seconds | every member down; the battle **holds safely** and announces nothing |

Several members hold different states at once — one down, one weakened, one
healthy — each independently.

**On the candidate these are the same poses by the same route**, just two to
four minutes away rather than twenty seconds. The poses were always correct;
what was missing was any visible sign the party was being worn down.

## 5. A missed attack

Wait through enemy turns until one reads `MISS`. The attacker pointer and the
target highlight still appear — **you can still tell who attacked whom** — and
the HP figure does **not** move and the member does **not** flinch.

## 6. Passive and casting enemies (optional, 1 minute)

Hold `B` and tap `SELECT` at the command menu to cycle the formation to the
single large enemy. It **defends** instead of attacking: it is authored as a
passive behaviour class, and defending is a real action that halves the damage
it takes.

---

## What is deliberately absent

| | |
|---|---|
| **No victory, defeat or battle conclusion** | and the victory pose does not appear — BPI-001-R2 removed the enemy-liveness trigger because an empty formation is not an authoritative outcome |
| **The dead command menu after the last enemy falls** | a documented limitation of the incomplete battle lifecycle, **not a soft-lock** — leave with `START` |
| **No enemy abilities** | only attack and defend have functional resolution; a caster falls back to attacking rather than casting something with no effect |
| **Party HP does not persist out of battle** | the battle works on a copy, as it always has |
| **The three other party members are engineering artwork** | only slot 0 is Celestina |

## Pacing you approved, unchanged

48-frame action playback, 32-pixel maximum displacement, 16-frame idle
alternation, 20-frame hurt reaction, 48-frame reading hold, stationary
`DEFEND`, resting positions during command selection. No additional animation
frames, sprite palettes or weapon artwork. Celestina's approved artwork is
byte-identical.
