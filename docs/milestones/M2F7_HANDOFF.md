# M2-F.7 handoff — what is known, and what is not authorised

**THIS DOCUMENT TRANSFERS KNOWLEDGE AND AUTHORISES NOTHING.** 026-H §5 is
explicit: no new production engineering, and M2-F.7 does not commence until its
own engineering delegation is issued. Everything below is context for whoever
receives that delegation.

---

## 1. The mandatory carry-forward requirements

Recorded verbatim in scope from 026-H §4, with what is already known about
each.

### 1.1 M2-F.7 — the battle's outcome

| Requirement | What exists today |
|---|---|
| Functional victory and defeat | **Nothing.** `cb_outcome` has one write site — `cb_initialize`'s zeroing — and `world-combat` asserts it stays zero. A wiped party idles forever because the scheduler has no eligible party actor and nothing heals |
| Functional escape | FLEE is a message and an animation |
| Defeated-enemy disappearance and background restoration | The painter can already blank and repaint an enemy's own cells — `bt_enemy_run`, measured at 23–26 queue bytes to blank a GRUB and 111–134 for a COLOSSUS, which is why a large creature's paint RESUMES across frames. **Permanent removal is a different lifecycle from the transient reaction** and nothing distinguishes them today |
| Battle rewards | No inventory, no experience, no progression |
| Persistent battle-result write-back | `pty_*` is **not written by a battle**, which is exactly what makes leaving and re-entering a full refresh. Changing that changes every harness that relies on it |

**The victory POSE artwork exists and its trigger is deliberately absent** —
BPI-001-R2 removed the trigger rather than gating it, because "a gate on a
condition no producer writes is a trigger waiting to be re-enabled by
accident". `bt_pose_rest`'s ladder is KO > WEAK > idle, and a written victory
is HELD out of the refresh set so an authoritative producer can still use it.

### 1.2 BPI-002 — presentation

* Differentiated physical, magical and special ability animations. Today
  ATTACK strikes and MAGIC, SKILL and ITEM all present the same cast.
* Improved Resonance marker artwork.
* Distinct Resonance reaction effects. **The reaction is the weakest of the
  three presentation events** — 026-F recorded that, and 026-F-R1 added the
  message line only.
* Victory presentation.

### 1.3 Combat balancing

* Reassess Resonance damage bonuses. `reso_bonus` is a **tunable** reaction
  bonus and 47 of its bytes are what the tunability costs; a shift-only variant
  was built and measured at 46 bytes against 93.
* Ensure successful combinations provide meaningful tactical rewards.
* Expand the resource-defined combination library. Three ship: fire, ice and
  dark. **The standing content requirement is a TEST** — every mark-bearing
  ability in playable content must have a follow-up carried by a different
  character and **affordable** by them.
* Rebalance ability costs, damage and application probabilities.
* **Preserve the Executive's preference for a rewarding cooperation
  mechanic.**

**Every numerical balance parameter still needs Headquarters authorisation.**

### 1.4 M2-F.8

* Reconcile the outstanding historical M2-F.2 negative control.
* **Reassess enemy group-target ability restrictions.** `validate_abilities`
  refuses a group-target ability in a behaviour list, so an enemy group attack
  is unreachable and SEQ05 is asserted on the party side of the same producer.
* Complete end-to-end combat qualification.

## 2. What the next milestone will trip over

Ordered by how expensive each was to learn.

1. **Bank 4, bank 5 and bank 63 are at their ratified ceilings with zero
   remaining.** Bank 6 has 51 bytes. Any net growth in the first three is a new
   request, and 026-G-R1 is the precedent for how to make one: build it,
   measure it, and submit the measured figure rather than an estimate.
2. **The water vblank margin is 109 cycles and is a SAMPLED MINIMUM.**
   Re-measure after any change that moves bank 62 or 63 code. The escalation
   threshold is 100.
3. **A write-only byte's lifecycle is an assumption until something reads it.**
   Four times here: `BT_F_CURSOR`, `bt_ehit`, `anm_shake` and `cb_limit`. A
   fifth, `act_mark_roll`, is withdrawn rather than given a reader.
4. **`range_reject` clobbers X and Y and destroys `cmb_a + 6`, `cmb_a + 7` and
   `cmb_prod + 2`** — and a routine that restores a register where it USES it
   has not restored it for its caller. That cost 026-F-R2 a whole mechanic.
5. **A predicate's failure arm needs its own `clc`.** Two guards sharing an
   exit through a `bcs` both arrive with the carry set.
6. **Counting button presses to reach a menu entry expires the day the menu is
   filtered** — twice in two work packages. Walk by identity.
7. **A redraw requested is not a redraw performed**: one queued text producer
   per frame, three requests on an actor edge.
8. **Every oracle that reads a figure through the party arrays, the overlay
   extents or a menu row is a premise with an expiry date.** Nine expired in
   025-F, ten in 026-G-R1, and every one failed looking like an engine defect.

## 3. Where the living descriptions are

| Subject | Document |
|---|---|
| Resonance | `docs/architecture/RESONANCE.md` |
| Abilities, costs, statuses, enemy behaviour, the menus | `docs/architecture/ABILITIES_AND_STATUS.md` §8.3 and §8.4 |
| The battle scene and its resources | `docs/architecture/BATTLE_SCENE.md` |
| Banked execution and the far-call ABI | `docs/architecture/BANKED_EXECUTION.md` |
| The production RAM map and the overlay | `docs/architecture/PRODUCTION_MEMORY_MAP.md` |
| The milestone's closure | `docs/milestones/M2F6_CLOSURE.md` |
