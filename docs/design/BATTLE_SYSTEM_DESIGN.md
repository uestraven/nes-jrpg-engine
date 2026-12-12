# Battle system design

**The Executive-approved battle design, recorded for assignment 020 §3.**

**THIS IS A DESIGN RECORD, NOT AN IMPLEMENTATION STATUS.** Almost nothing here
is implemented. M2-D builds the *scene, presentation and interface
foundations* and §14 excludes every mechanic. Each section below is marked:

| Mark | Meaning |
|---|---|
| **[M2-D]** | in scope for this assignment |
| **[RESERVED]** | approved design, implementation deliberately deferred |
| **[PROVISIONAL]** | approved in shape; numbers not settled |

Where this document and the code disagree, **this document is the design and
the code is the status.** `docs/architecture/BATTLE_SCENE.md` is the living
description of what exists.

---

## 1. Creative direction

| | | |
|---|---|---|
| view | traditional **side view** | **[M2-D]** |
| battlefield | **environment-themed**, at least two distinct | **[M2-D]** |
| sides | **enemies left, party right** | **[M2-D]** |
| encounters | **hybrid** random and scripted | **[RESERVED]** |
| encounter pacing | variable intervals, **guaranteed safe steps after a battle** | **[RESERVED]** |
| party size | **maximum four** | **[M2-D]** rendering; party state already holds four |
| enemy count | **maximum four** | **[M2-D]** |
| turn structure | **individual initiative turns** | **[RESERVED]** |
| initiative | **significantly random**, influenced by agility | **[RESERVED]** |
| commands | **ATTACK, MAGIC, SKILL, DEFEND, ITEM, FLEE** | **[M2-D]** navigable, non-functional |
| abilities | **resource-defined**, character-specific | **[RESERVED]** |
| animation | **expressive** | **[M2-D]** demonstration playback |
| interface | **classic split** | **[M2-D]** |

### What is deliberately absent, and stays absent

These are design decisions, not omissions, and M2-D must not add them:

* **no visible upcoming turn order**;
* **enemy HP, levels, weaknesses and resistances are hidden**;
* **no automatic Resonance combination suggestions**;
* difficulty is **challenging but fair, without mandatory grinding** — which is
  a balance statement, and balance is **[PROVISIONAL]**.

---

## 2. Combat rules — all [RESERVED]

**§14 excludes every item in this section.** It is recorded so that the
presentation and interface M2-D builds do not foreclose any of it.

### Attributes

**HP, MP, ATK, DEF, AGI, MAG, RES, LCK.**

> **M2-C allocated six of the eight.** `PARTY_STATE.md` §5 holds HP, MP, ATK,
> DEF, AGI and MAG. **RES and LCK do not exist yet**, and adding them costs
> **8 bytes** — one per slot per attribute — against the 431-byte remaining
> reservation. §14 excludes "persistent attribute expansion", so M2-D must not
> add them; whatever assignment does will charge 8 bytes explicitly.

### Damage and resolution

* **scaled subtraction** damage formulas **[PROVISIONAL]**;
* **traditional accuracy and evasion**;
* ability costs: **free, MP, HP and limited-use**;
* **single/all-target spell toggling** — and an all-target spell has **half
  potency per target at unchanged MP cost**;
* **random-target and multi-hit** skills;
* **front and back party rows**: a back-row character **deals and receives
  half melee damage**, while **ranged attacks, magic and healing are
  unaffected by row placement**;
* **conditional, resource-defined enemy intelligence** — not hard-coded;
* status effects: **Poison, Sleep, Silence, Blind, Paralysis, Confusion,
  Haste, Slow**, of which **Poison and Blind persist outside combat**;
* **classic victory, defeat and escape consequences** **[PROVISIONAL]**.

**The row rule is the one mechanic with an M2-D consequence**: §6 requires a
**horizontal offset distinguishing front and back rows**, so the row a
character occupies must be *visible* before it means anything.

---

## 3. Resonance — [RESERVED], with one [M2-D] obligation

The approved rules, exactly:

1. **one active mark per combatant**;
2. a mark **remains active through the end of the following round**;
3. an **identical** mark **refreshes** duration;
4. a **different** mark **replaces** the existing one;
5. a **compatible follow-up action consumes the mark and triggers a
   reaction**;
6. **a missed attack cannot trigger a reaction**;
7. a reaction takes **no additional accuracy roll**;
8. a **group ability evaluates each target independently**;
9. **no recursive reaction chains**;
10. **enemies can use Resonance**;
11. **active marks are visible**;
12. **combinations are defined through game resources**, not code.

**Rule 11 WAS M2-D's obligation, and 020-E.2 §2 WITHDREW THE DEMONSTRATION.**
Assignment 020 §6 and §8 asked for a visible mark on a party member and an
illustrative mark on an enemy. It was implemented and the Executive rejected
it on sight: a mark that nothing earns cannot be read, and it appeared on
every ordinary confirmation — including actions aimed at an ally, where it
landed on an unrelated enemy. `BATTLE_SCENE.md` records all three faults.

> **THE MECHANIC IS NOT WITHDRAWN — ONLY ITS PREMATURE DEMONSTRATION.**
> 020-E.2 §3 requires the artwork and the rendering capability preserved for a
> future functional implementation, and they are: `ind_mark`, `bt_mark`,
> `bt_ehit`, `bt_mark_pos` and the draw path in `bt_draw_indicators` all
> remain, and an injected mark still renders.
> `EmulatedBattleResonanceMark.test_the_rendering_capability_is_preserved`
> proves it, because **nothing in M2-D sets `bt_mark`** and an unreachable
> path with no test would rot unnoticed.
>
> So rule 11 now has **no M2-D obligation at all**. Every rule in this
> section is reserved, and what exists is the ability to draw a mark once
> something decides to set one.

**`bt_ehit` is allocated and never read, and the visual damage reaction is
DEFERRED TO M2-F.** The reaction assignment 020 §8 also described renders
nothing — found while investigating the mark and reported rather than quietly
implemented. The Executive deferred it as an **authorized scope deferral, not
an outstanding M2-D blocker**: a damage reaction belongs with functional damage
processing, which is M2-F's subject.

`bt_ehit` is **retained** for it. One byte of the scene's approved sixteen,
cleared to `BT_NO_MARK` when an animation ends, with no consumer — so M2-F
inherits a byte whose lifecycle is already right.

**Rules 2, 3, 4 and 9 are the ones a future implementation will find hardest**
and they are recorded verbatim for that reason. Rule 9 in particular is what
stops a reaction triggering a reaction; rules 3 and 4 together mean a mark
needs an identity *and* a deadline, which is **two bytes per combatant** and
therefore a future allocation request.

---

## 4. What M2-D actually delivers

For the avoidance of the confusion this project has had before — a capability
shipped with no caller described as a working feature:

| | |
|---|---|
| a battle scene the Executive can **enter, inspect, navigate and leave** | yes |
| **battlefield composition**, two environments | yes |
| **four distinguishable characters**, front and back rows, ten demonstration poses | yes |
| **three enemy formations**: four small, mixed-size, one large | yes |
| **a navigable six-command menu**, submenus, targeting, single/all toggle | yes |
| party names, HP and MP **read from M2-C party state** | yes |
| **a functional battle turn** | **no** |
| **any mechanic in §2 or §3** | **no** |

**No command alters party HP, MP, experience, inventory or progression**, and
a host test asserts it: the demonstration interface is forbidden from calling
`party_put`.

---

## 5. Open decisions this design does not settle

1. **every numerical balance parameter** — damage coefficients, accuracy
   curves, initiative variance, status durations, encounter intervals;
2. **the effective-statistic derivation** (base plus equipment), which
   `M2C_REPORT.md` §11 already names as the first thing a battle needs and the
   first thing M2-C deliberately did not define;
3. **RES and LCK**, 8 bytes, unallocated;
4. **Resonance mark storage**, ~2 bytes per combatant, unallocated;
5. **the scene-specific memory overlay**, which is **M2-E's** subject — §10
   forbids M2-D from implementing it;
6. **the row assignment interface**: the rows are *rendered* in M2-D and
   nothing lets a player *change* a character's row.
