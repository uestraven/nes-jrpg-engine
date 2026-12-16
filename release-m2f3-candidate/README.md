# M2-F.3 — focused playtest candidate (023-D.1)

**ROM:** `jrpg-engine-demo.nes`
**SHA-256:** `9484ba8f5269389e9103ba91acb4d2e61dff08b1fdeace9adcd5119a1aeb7e65`
**Source revision:** `e0b18ab` on `m2f3-production-adoption`

**CHECK THE HASH BEFORE PLAYING.** Several candidates existed during 023-D and
023-D.1. A playtest of a superseded ROM proves nothing about this one;
`SHA256SUMS.txt` has the figure.

**NOT ACCEPTED.** This is submitted for your judgement, not designated as
accepted, not merged to `main`, and carries no tag.

---

## What to look at — two changes, about two minutes

023-D.1 changed the presentation of an attack and of DEFEND. Everything else is
as you saw it.

**1. Attack message timing.** Enter a battle (`SELECT` + `A` from the
overworld), press `A` for ATTACK and `A` again to confirm a target. Watch the
message line under the battlefield:

| when | what you should see |
|---|---|
| choosing a target | `CHOOSE A TARGET` |
| the moment you confirm | the line goes **blank** |
| the whole attack animation | **still blank** — no `ATTACKING`, no early result |
| the animation finishes | the outcome: `HIT`, `CRITICAL` or `MISS`, with the damage figure |
| if the blow was lethal, after a beat | `DEFEATED` replaces the figure |
| after about four fifths of a second | `CHOOSE A COMMAND` returns |

**Your correction is in this build.** A killing blow used to jump straight to
`DEFEATED` with no figure at all -- the one hit whose number mattered most was
the only one that never showed it. It now reports the damage first and
announces the defeat after about four tenths of a second.

The outcome used to appear *during* the movement, over a figure still walking,
and `ATTACKING` flashed before it.

**One thing to expect:** the prompt clears a few frames after your press rather
than on the exact frame — roughly 50 ms. Putting it on the confirm frame
itself needs code in a bank with 43 bytes left, so it was priced rather than
spent. Say if it reads wrongly to you.

**2. DEFEND no longer steps forward.** Press `DOWN` three times to DEFEND, then
`A`. The character should take the defensive pose **without leaving its place
in the formation**. An attack still steps forward and back, so the two should
look clearly different.

---

## What is NOT in this build, by scope

No enemy ever attacks you. Magic, skills and items do nothing. No healing, no
status effects, no victory or defeat sequence, and HP does not persist after a
battle.

**Two known presentation limitations**, both confirmed acceptable for this
stage and both visible:

* **A defeated enemy is still drawn.** When all four are down the battlefield
  looks exactly as it did at the start, and the battle simply holds.
* **The target cursor does not skip the dead.** Attacking a defeated enemy is
  refused — the line reads `NO TARGET` and **your turn is not consumed** —
  and you step the cursor past it with `RIGHT`.

## Captures

Two frames from an unrelated emulator, driven through the controller, for
comparison with what you see.
