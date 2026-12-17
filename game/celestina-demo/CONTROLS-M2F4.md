# M2-F.4 — controls and playable combat routes

## The ROM

`M2-F4-celestina-combat-demo.nes` — NES 2.0, mapper 4 (MMC3). Candidate B of
assignment 024 §11: the approved Celestina resource configuration with
functional enemy AI, authentic party damage and combat-driven presentation.

**Everything below is reachable with the controller alone.** §11 requires
reproducible routes without debug memory injection, and none of these uses
any.

## Controls

### In exploration

| Input | Effect |
|---|---|
| **D-pad** | Walk |
| **A** | Interact |
| **B held + A** | Change map |
| **SELECT held + A** | **Enter battle** — both buttons on the same frame |
| **SELECT** alone | Cycles the diagnostic NPC populations — avoid during review |
| **START** | Resets the frame and error counters |

### In battle

| Input | Effect |
|---|---|
| **Up / Down** | Move the command cursor |
| **A** | Confirm. `ATTACK` asks for a target; `MAGIC` and `SKILL` open an ability list first |
| **Left / Right / Up / Down** | Move the target pointer |
| **B** | Cancel back |
| **SELECT** | **Change battle environment** — meadow / cavern |
| **B held + SELECT** | **Change formation** — which enemies you face |
| **START** | **Leave the battle** |

**The two `SELECT` gestures are read at the command menu only**, and `B` is
the HELD state rather than an edge.

**`CONTROLS-BPI001.md` lists "B held + A — Change environment" and that is
wrong.** `B` + `A` is the exploration **map** selector; the battle's
environment and formation are both on `SELECT`, and leaving a battle is
`START` rather than the entry gesture. Taken from `combat_adapt.s`'s
dispatch, which is the code that actually reads the pad — an inherited
documentation error rather than a behaviour change.

**Your turn is not always available, and that is new.** The command column
only accepts input while a living party member owns the turn. When an enemy
is acting, presses are ignored by design — wait for the action to finish.

---

## Route 1 — enemies attack back (about 30 seconds)

Enter a battle with `SELECT` + `A` on the same frame. Take your turn — any
command. Then **wait without pressing anything.**

| What you should see | |
|---|---|
| an enemy takes its own turn | no input from you; the scheduler grants it |
| a party member **flinches** | the hurt pose, about a third of a second |
| that member's **HP figure falls** in the status panel | |
| the outcome appears after the movement | `HIT` with a figure, or `MISS`, or `CRITICAL` |

**The flinch is what tells you who was hit.** It plays at the start of the
action, while you are watching the battlefield; the figure in the status
panel is the lasting record.

**No party member steps forward during an enemy's attack.** If one walks or
slides while an enemy is acting, that is a defect — it was one, and it is
fixed.

## Route 2 — weakened and knocked-out members (about 4 minutes)

This needs the party to take sustained damage, so **do not attack**.

1. Enter a battle.
2. On every party turn, choose **`MAGIC`**, confirm an ability, confirm a
   target. It consumes your turn, deals no damage and gives no defensive
   bonus — the enemies survive and keep attacking.
3. Repeat.

| About | What you should see |
|---|---|
| 2 minutes | a member whose HP has fallen to a **quarter of its maximum** adopts the **weak** pose and holds it |
| 3–4 minutes | a member reduced to **0 HP** adopts the **KO** pose and **stays down** |
| after that | **the knocked-out member is skipped** — the turn order passes over it and you are never asked for its command |

**Several members can be in different states at once** — one down, one
weakened, one healthy — and each holds its own pose independently.

**Choosing `DEFEND` instead halves incoming damage and roughly doubles the
time**; it is a legitimate route to the same place, just slower. `ITEM` does
**not** consume a turn and will leave you stuck on the same round.

## Route 3 — a passive enemy that defends (about 1 minute)

Hold `B` and tap `SELECT` at the command menu to cycle the formation until
you face the single large enemy (the Colossus) — three taps from the opening
four grubs. Then wait through its turn.

It **defends** rather than attacking — it is authored as a passive behaviour
class, and `DEFEND` is a real implemented action, so it halves the damage it
takes rather than doing nothing. The Crawler in the mixed formation is
authored as a caster and **attacks**, because no ability resolution exists
yet and that is its bounded fallback.

## Route 4 — the last enemy falls (about 2 minutes)

Attack normally until every enemy is defeated.

| What you should see | |
|---|---|
| the killing blow's **damage figure** appears first | then `DEFEATED` |
| no further turn is offered | nothing is announced |
| the party does **not** salute | |

**That is the ratified contract, not a defect.** BPI-001-R2 removed the
enemy-liveness victory trigger because an empty formation is not an
authoritative battle outcome. The dead command menu afterwards is a
**documented limitation of the incomplete battle lifecycle, not a
soft-lock** — leave with `START` and exploration resumes normally.
Battle conclusion and return are carried forward to a future combat outcome
milestone.

---

## What this build does NOT do

| | |
|---|---|
| **No victory, defeat or battle conclusion** | §6 C6 and §8 both forbid it here |
| **No rewards, experience or progression** | |
| **No enemy abilities or spells** | only ATTACK and DEFEND have functional resolution; a caster falls back to ATTACK rather than casting something that resolves to nothing |
| **No support behaviour** | the class exists in the compiler and no enemy is authored with it |
| **Party HP does not persist out of battle** | the battle works on a copy, as it always has |
| **The enemy action does not name its target in words** | the flinch and the falling figure are the association; naming it is an open item submitted to Headquarters |

## Two things that are expected

**The three other party members are temporary engineering artwork.** Only
slot 0 is Celestina.

**`SELECT` alone cycles the diagnostic NPC populations** — inherited, a
recorded maintenance obligation since M2-E closure.
