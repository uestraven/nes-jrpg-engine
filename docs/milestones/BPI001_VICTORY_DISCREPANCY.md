# BPI-001 — the victory presentation discrepancy, characterised

**Status: the investigation is ACCEPTED and the correction is DONE —
BPI-001-R2.** Headquarters accepted this record as correctly distinguishing
the absence of a battle conclusion mechanic from an animation defect, and
ruled that the trigger described here still contradicted an earlier ruling:
**the absence of living enemies must not independently trigger victory
presentation.**

BPI-001-R2 removed that trigger. `BPI001_REPORT.md` §6b is the correction;
ROM `486b5929…`. **This document describes the behaviour of `3c5638e6…`, the
R1 build, and is retained as the measurement that produced the ruling** — not
as a description of the shipped state. What it measured about §2's timing
remains true of R2 for every pose except victory, which no longer appears.

**Carried forward to a future combat outcome milestone**, per the
disposition: the victory event, battle conclusion and return. **The dead
command menu after the final enemy falls remains a documented limitation of
the incomplete battle lifecycle rather than a soft-lock.**

**Measured on** `BPI-001-R1-celestina-presentation-demo.nes`,
`3c5638e696af5667a9cd181eb5d9a390d787358677944da657be44c1e2aca2c1`.
**Tool:** `tools/measure_victory_presentation.py`.
**Evidence:** `evidence/bpi001-victory/victory_presentation.txt`.

---

## 1. What is wrong, in one line

**The victory POSE is correct and the victory EVENT does not exist.** The
party salutes, correctly and on time, and then the battle neither concludes
nor responds.

## 2. What was measured

Twelve real turns, every frame sampled across the final playback and the
reading hold.

| | |
|---|---|
| The last enemy stops being LIVE+ALIVE | phase **ANIM**, `bt_timer` **48**, displacement **0 px** — the resolution applies at the *start* of the killing blow's playback |
| The three bystanders during that playback | **`idle_a` throughout, all 48 frames** |
| All four salute | frame **+47**, **together**, on the frame the phase returns to **MENU** |
| Published message | **`bt_msg` = 0 — nothing** |
| A further party turn | **never owned again**; the command menu is permanently dead |
| The salute | held **indefinitely** |
| Leaving with `SELECT` + `A` | **works** — phase 0, map 0, rendering on |

**It is not a soft-lock.** The player is not trapped; they are unacknowledged.

## 3. A prediction this refutes, recorded because it was mine

I expected the bystanders to celebrate **early**. `bt_anim_tick`'s rest
evaluation re-derives the pose of every slot at rest every frame, the three
non-acting members are at rest throughout the actor's animation, and
`bt_pose_rest` returns VICTORY as soon as no enemy is LIVE+ALIVE — which the
trace confirms happens at `bt_timer` 48, i.e. at the very beginning of the
playback. By that reasoning three members should have saluted for 48 frames
while the killing blow was still being swung, and before the defeat was
announced — the same complaint 023-D.1 corrected when the Executive asked that
the damage figure be shown before the word DEFEATED.

**They do not.** The rest evaluation sits in `bt_anim_tick`'s non-ANIM branch
and is not reached during playback at all, so the sequencing is right:
the blow lands, the outcome is read, and only then does the party salute.

Reading the code predicted a defect that measurement did not find. The
prediction is kept here because the next person to read `bt_pose_rest` will
make it too.

## 4. Why the scene goes quiet

Nothing here is a bug in BPI-001-B's work. Three separate absences compose
into the observed behaviour, and **each is a deliberate, recorded scope
boundary**:

1. **No outcome is written.** BPI-001 §4 forbids fabricating one;
   `bt_enemies_alive` derives the display condition and the mechanic's
   `cb_outcome` byte stays zero, which `world-combat` still asserts.
2. **No message is published.** `bt_msg` stays 0 because no victory message
   exists to publish — the message set is the resolver's, and a battle
   conclusion is not among its outcomes.
3. **No turn is granted.** The scheduler selects an actor from eligible
   combatants; with no enemy left there is nothing for a round to resolve
   against, so no further turn is published and ordinary command input is
   refused by `cb_sync_actor` — correctly, by its own contract.

**So the victory pose is the only thing in the engine that knows the battle
is over.** That is exactly what BPI-001-B was scoped to deliver, and it is
why §6 of this report recorded victory as *reachable* rather than as
*concluded*.

## 5. What my earlier report said, and what it should have said

`BPI001_REPORT.md` §3 recorded: *"`victory` was reached authentically: twelve
real turns defeated all four enemies and all four members held pose 9."*

Every word is true and it is **not the whole observation**. It omits that the
scene then accepts no input, publishes no message and must be left through the
diagnostic gesture. A reader would reasonably take "reached authentically" to
mean the presentation completed. The report is corrected to say both.

## 6. What a corrective assignment would need to decide

Not proposed, not estimated, and **not implemented**. Listed so the decision
is Headquarters' and the options are visible:

* whether a **battle conclusion** is authorised at all, which is a combat
  mechanic and today is not;
* whether a **victory message** may be published without an outcome byte —
  cheaper, presentation-only, and still a new string in a queue budget where
  any two text writes in one frame exceed 84 bytes;
* whether the scene should **return to exploration** on its own, which
  touches `battle_enter`'s return boundary and the M2-E overlay lifecycle;
* whether the **salute should be bounded** rather than held indefinitely.

Each has a different blast radius and only the last is purely presentational.

## 7. Disposition — what §6 actually resolved to

Of the four decisions §6 listed, Headquarters took the one §6 did not
anticipate: **none of them, yet — and remove the trigger meanwhile.** The
victory presentation is not deferred with its trigger left in place; the
trigger is gone, because enemy liveness was never an authoritative outcome
and a condition no producer writes is a trigger waiting to be re-enabled by
accident.

| §6 option | Disposition |
|---|---|
| a battle conclusion | **future combat outcome milestone** |
| a victory message | **not authorised**; R2 explicitly forbids messages |
| automatic return to exploration | **future combat outcome milestone** |
| bounding the salute | **moot** — there is no salute to bound |

## 8. Scope, as it stood when this was written

**No corrective change was made here.** The measurement tool and this record
are the deliverable. `hurt`, `weak` and `ko` remain escalated separately:
their gameplay qualification is deferred until functional party damage exists,
which is the same missing producer — an enemy turn that resolves.
