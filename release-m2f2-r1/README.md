# M2-F.2 initiative and individual turns — FINAL RELEASE PACKAGE

> **TECHNICAL PRODUCTION ACCEPTANCE: GRANTED.**
> **EXECUTIVE REVALIDATION OF R4: PASSED, 7 of 7 -- APPROVED.**
> (M2-F.2 itself was validated 13 of 13; this is the refinement's own
> focused revalidation, EV-H01 through EV-H07.)
>
> **PENDING FINAL HEADQUARTERS ADMINISTRATIVE CLOSURE.** M2-F.2 is **not**
> closed, **not** merged, **not** tagged and **not** published, and no
> milestone tag exists. This package is the accepted artifact and its
> record, prepared for that closure decision.

**NO COMBAT MECHANIC EXISTS, AND NONE IS AUTHORISED.** Nothing takes
damage, nothing is healed, no enemy decides anything, and there is no
victory, defeat, reward or drop. M2-F.2 added **who acts, in what order,
and when the round ends** — the schedule, not the actions it schedules.

## Artifact identities

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes`, **786,448 bytes** |
| **ROM SHA-256** | `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` |
| PRG SHA-256 | `c1568ff1ab372e77f38b80362ffc30ef4c914721985db01560e3d3dcaa68ac3c` |
| CHR SHA-256 | `c14cf5ea87b1c9bcdea7583a3e5c76878391c4cb2b195ebd73902503f9d9eed1` |
| **production-source revision** | `7243893` |

A clean isolated build of that revision reproduces the ROM, PRG **and**
CHR byte-identically.

## Technical acceptance summary

| | |
|---|---|
| regression gate | **1,437 / 1,437 PASS** — zero failures, errors, skips, missing, duplicated or unexpected identities, and zero nonterminal outcomes |
| independent emulator (Mesen, authentic) | **1,181 checks, 0 failures** across three inherited items |
| acceptance matrices | **P01–P11 satisfied · I01–I42 PASS · QF01–QF18 PASS · RC01–RC14 PASS** |
| negative controls | **NC01–NC29 reconciled, nothing unproven**; the RNG counter-removal control discriminating on both halves |
| resources | bank 4 **2,750 B** -- 23 of the 33 bytes recovered by removing the ready displacement remain unspent; bank 5, bank 63, zero page, BSS, the combat overlay and CHR all unmoved; RAM verdict **HELD** |
| timing | **0 missed deadlines**; water-vblank minimum **109 cycles**, 0 of 1,308 writes outside vblank |

## Executive validation record

All seven refinement items **PASS -- Approved**: initial battle
presentation · first-turn ownership · resting formation · command and action
presentation · successive turns · battle diagnostics · battle restoration.

**Defect M2F2-PRES-001 is CLOSED.** The R3 result of 6 of 7 is retained as the
historical record and is not overwritten.

## Known limitations

| | |
|---|---|
| no combat mechanic | damage, healing, status effects, enemy AI, victory, defeat and rewards are all deferred |
| enemy turns are a placeholder | released in **1–4 frames (17–67 ms)**, with no creature action — measured, and not a timer |
| enemy figures | provisional and unbalanced; no balance parameter is authorised |
| `rng_calls` | one byte, wrapping every sixteen full rounds, by contract |
| timing figures | **sampled** maxima and minima, not transferable allowances |
| the acting-member cue | the highlighted NAME alone -- 022-E.7 removed the automatic forward step and 020-E §4.1 had already removed the arrow |
---

## What changed, in one paragraph

A battle now runs **rounds**. On entry the engine seeds a random number
generator from the frame counter, rolls an initiative value for every
participating combatant, sorts them into an order, and grants the turn to one
at a time. The acting party member is the one whose **name is highlighted in
the status panel**, and the selection interface belongs to that member and no
other. Confirming an action plays the existing animation, ends that turn and
grants the next; an enemy's turn passes by itself after a brief placeholder
delay. When everyone has had a turn the round ends and a new order is rolled.
Because the seed comes from the frame counter, **the order differs from battle
to battle**.

**The player can no longer choose who acts.** The left/right actor cycle M2-D
used to demonstrate the highlight is retired: the schedule owns that now.

---

## The checklist

Twelve things to look at. For each, what correct looks like is in the right
column; anything else is the finding.

| # | What to do | What correct looks like |
|---|---|---|
| 1 | **Battle entry.** Stand still in exploration and press **SELECT held + A** | The M2-D battle scene you accepted appears: same battlefield, creatures, panel and colours. One party member's **name is highlighted in yellow** and the command list is waiting for that member |
| 2 | **Individual acting-member progression.** Pick a command and confirm it, then watch | The animation plays as before, then the turn passes: the highlight **moves to another member** and the command list is waiting again. One member acts at a time, never two |
| 3 | **Initiative-driven party order.** Note who acts first; leave the battle and enter a new one several times | The **first actor is not always the same member**, and the order within a round varies between battles. It is not the party's listed order and it is not the one you chose last time |
| 4 | **Command and target responsiveness.** Move the cursor through the command list, enter the ability list, choose a target with the d-pad | Exactly as responsive as M2-D: the cursor moves immediately, the labels change when you enter the ability list, and the battlefield pointer follows the d-pad |
| 5 | **Cancellation without turn consumption.** Enter the ability list or the targeting step and press **B** to back out — repeatedly | You come back to the command list **with the same member still acting**. Cancelling never passes the turn and never skips anybody |
| 6 | **Active-member highlight, and nobody stepping forward.** Watch the party as the turn passes | The highlight is on **exactly one** name at a time, and **nobody moves**: every member stays at its authored position, including the one whose turn it is. 022-E.7 removed the automatic forward step, so the highlighted name is the whole cue. A member stepping forward while merely choosing is the finding |
| 7 | **Existing action playback.** Confirm an action and watch it through | The same animation M2-D played, the same length. **Nothing takes damage and no number changes** — there is no damage mechanic, so the figures in the panel stay exactly where they are |
| 8 | **Enemy placeholder progression.** When the turn passes to a creature, do nothing | **You will almost certainly see nothing at all, and that is correct.** A creature's turn is released by the scheduler in the same breath it is granted — **measured at 1 to 4 frames, about 17–67 ms, typically 2 frames** across 32 observed enemy turns — so there is no pause to watch and no timer behind it. What you should see is the highlight moving on to the next **party** member without the creature acting, choosing or attacking: there is no enemy behaviour to observe. Your input does nothing during those frames, on purpose |
| 9 | **Continuous round progression.** Keep confirming actions, round after round, for a few minutes | It keeps going indefinitely. Every member gets a turn in each round, the order is re-rolled between rounds, and nothing stalls, repeats a member twice in one round, or stops granting turns |
| 10 | **Environment and formation diagnostics.** Press **SELECT** to change the environment; press **B held + SELECT** to change the formation | The backdrop changes, or the creatures change, as in M2-D. A **formation** change starts a fresh round — the highlight returns to a first actor — because the combatants are different creatures. An **environment** change does not disturb the round in progress |
| 11 | **Battle exit and exploration restoration.** Press **START** to leave, then walk around | Exploration comes back as you left it: same map, same position, same facing, water still animating. Leaving works from the command list |
| 12 | **Repeated battles and visible stability.** Enter and leave several battles, changing formation and environment in each | Nothing accumulates: no leftover highlight, no creature from a previous formation, no wrong colours, no member stuck forward, no stall. Each battle begins cleanly |

**Known and accepted, unchanged from earlier milestones:** villagers return to
their starting positions after a battle, because returning reloads the map;
and **SELECT in exploration still cycles the diagnostic benchmark
populations**, which is inherited behaviour carried forward as a maintenance
obligation rather than a defect.

---

## What is deliberately absent

| | |
|---|---|
| damage, healing, any HP change | no mechanic applies one; M2-F.3 and later |
| functional enemy AI | the AI class is recorded in the ROM and **nothing dispatches on it**. An enemy turn is a timed placeholder |
| victory, defeat, outcomes | **M2-F.7**; not authorised |
| rewards and drops | M2-F.6; not authorised |
| statuses doing anything | the bytes exist and nothing reads them |
| the visual damage reaction | deferred to M2-F; `bt_ehit` is written and never read |
| a balanced encounter | every enemy figure is a **provisional, unbalanced placeholder**. No balance parameter has Headquarters authorisation |

The order is produced by a seeded generator and an agility-weighted roll. It
is **not** tuned, and the fact that a fast member tends to act earlier is the
mechanism working, not a balance decision.

---

## The build

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| **SHA-256** | `7294e369b07d19a85da90291381c47f173e216d6fa1618d5a25250ae7967865b` |
| production-source revision | `7243893` |
| package revision | `4dc5680fb72d55936b138ce0b137321d4dba3601` |
| build manifest | `jrpg-engine-demo-manifest.json` |
| working tree | **has uncommitted changes** at packaging time |

To rebuild from source:

```
make all          # every target, including the test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**The accepted M2-F.1 artifact `d0f4dab7…` is preserved untouched** in
`release-m2f1-candidate/`, together with every earlier accepted package in
`release/`, `release-demo/`, `release-engine/`, `release-m2d/` and
`release-m2e/`. This ROM does not replace any of them.

---

## Controls

### In exploration

| Input | Effect |
|---|---|
| D-pad | walk |
| **A** | interact with whatever you are facing |
| **B** | cycle the region of an oversized map |
| **SELECT** | cycle the benchmark population *(diagnostic, inherited)* |
| **B held + A** | cycle to the next map |
| **B held + SELECT** | toggle the vertical-blank timing band |

### Entering and leaving a battle

| Input | Effect |
|---|---|
| **SELECT held + A** | enter the battle scene (both buttons on the same frame) |
| **START** | leave the battle and return to exploration |

Entry needs you to be **standing still** — it is refused mid-step, on purpose.

### In the battle scene

| Input | Effect |
|---|---|
| D-pad | move the selection cursor, or the target pointer |
| A | confirm |
| B | cancel, without passing the turn |
| **SELECT** | change the environment |
| **B held + SELECT** | change the formation — which starts a fresh round |
| START | leave |

**LEFT and RIGHT no longer change who is acting.** That was M2-D's
demonstration of the highlight; the initiative order decides it now.

---

## Captures

From the authentic Mesen qualification run — frames the independent emulator
actually rendered while the item was passing, not a separate capture pass.
Each is attributed by the **ROM hash its own run recorded**.

| file | what it shows |
|---|---|
| `world-battle-accepted-battle-cavern-colossus.png` | |
| `world-battle-accepted-battle-cavern-grubs.png` | |
| `world-battle-accepted-battle-cavern-mixed.png` | |
| `world-battle-accepted-battle-cavern-warden.png` | |
| `world-battle-accepted-battle-meadow-colossus.png` | |
| `world-battle-accepted-battle-meadow-grubs.png` | |
| `world-battle-accepted-battle-meadow-mixed.png` | |
| `world-battle-accepted-battle-meadow-warden.png` | |
| `world-battle-accepted-battle-menu.png` | |
| `world-battle-accepted-battle-returned.png` | |
| `world-battle-accepted-battle-targeting.png` | |
| `world-battle-accepted-iface-ability.png` | |
| `world-battle-accepted-iface-all-ally.png` | |
| `world-battle-accepted-iface-all-enemy.png` | |
| `world-battle-accepted-iface-animation.png` | |
| `world-battle-accepted-iface-command-briar.png` | |
| `world-battle-accepted-iface-command-rowan.png` | |
| `world-battle-accepted-iface-command-sable.png` | |
| `world-battle-accepted-iface-command-wren.png` | |
| `world-battle-accepted-iface-restored.png` | |
| `world-battle-accepted-iface-single-again.png` | |
| `world-battle-accepted-iface-single-only-cursor.png` | |
| `world-battle-accepted-iface-target-ally.png` | |
| `world-battle-accepted-iface-target-colossus.png` | |
| `world-battle-accepted-iface-target-small.png` | |
| `world-battle-accepted-iface-target-warden.png` | |
| `world-battle-battle-cavern-colossus.png` | |
| `world-battle-battle-cavern-grubs.png` | |
| `world-battle-battle-cavern-mixed.png` | |
| `world-battle-battle-cavern-warden.png` | |
| `world-battle-battle-meadow-colossus.png` | |
| `world-battle-battle-meadow-grubs.png` | |
| `world-battle-battle-meadow-mixed.png` | |
| `world-battle-battle-meadow-warden.png` | |
| `world-battle-battle-menu.png` | |
| `world-battle-battle-returned.png` | |
| `world-battle-battle-targeting.png` | |
| `world-battle-candb-battle-cavern-colossus.png` | |
| `world-battle-candb-battle-cavern-grubs.png` | |
| `world-battle-candb-battle-cavern-mixed.png` | |
| `world-battle-candb-battle-cavern-warden.png` | |
| `world-battle-candb-battle-meadow-colossus.png` | |
| `world-battle-candb-battle-meadow-grubs.png` | |
| `world-battle-candb-battle-meadow-mixed.png` | |
| `world-battle-candb-battle-meadow-warden.png` | |
| `world-battle-candb-battle-menu.png` | |
| `world-battle-candb-battle-returned.png` | |
| `world-battle-candb-battle-targeting.png` | |
| `world-battle-candb-iface-ability.png` | |
| `world-battle-candb-iface-all-ally.png` | |
| `world-battle-candb-iface-all-enemy.png` | |
| `world-battle-candb-iface-animation.png` | |
| `world-battle-candb-iface-command-briar.png` | |
| `world-battle-candb-iface-command-rowan.png` | |
| `world-battle-candb-iface-command-sable.png` | |
| `world-battle-candb-iface-command-wren.png` | |
| `world-battle-candb-iface-restored.png` | |
| `world-battle-candb-iface-single-again.png` | |
| `world-battle-candb-iface-single-only-cursor.png` | |
| `world-battle-candb-iface-target-ally.png` | |
| `world-battle-candb-iface-target-colossus.png` | |
| `world-battle-candb-iface-target-small.png` | |
| `world-battle-candb-iface-target-warden.png` | |
| `world-battle-iface-ability.png` | |
| `world-battle-iface-all-ally.png` | |
| `world-battle-iface-all-enemy.png` | |
| `world-battle-iface-animation.png` | |
| `world-battle-iface-command-briar.png` | |
| `world-battle-iface-command-rowan.png` | |
| `world-battle-iface-command-sable.png` | |
| `world-battle-iface-command-wren.png` | |
| `world-battle-iface-restored.png` | |
| `world-battle-iface-single-again.png` | |
| `world-battle-iface-single-only-cursor.png` | |
| `world-battle-iface-target-ally.png` | |
| `world-battle-iface-target-colossus.png` | |
| `world-battle-iface-target-small.png` | |
| `world-battle-iface-target-warden.png` | |
| `world-combat-combat-animation.png` | |
| `world-combat-combat-entry.png` | |
| `world-combat-combat-environment-changed.png` | |
| `world-combat-combat-exploration-restored.png` | |
| `world-combat-combat-exploration.png` | |
| `world-combat-combat-formation-0.png` | |
| `world-combat-combat-formation-1.png` | |
| `world-combat-combat-formation-2.png` | |
| `world-combat-combat-formation-3.png` | |
| `world-combat-combat-targeting.png` | |
| `world-overlay-overlay-battle-composed.png` | |
| `world-overlay-overlay-battle-recomposed.png` | |
| `world-overlay-overlay-explore-after-streaming.png` | |
| `world-overlay-overlay-explore-east-clamp.png` | |
| `world-overlay-overlay-explore-restored-first-frame.png` | |

---

## What this package is not

It is not a release, not a merge, not a tag and not a publication, and it is
not an Executive validation. It is a ROM, its checksum and a checklist,
prepared for Headquarters to release into validation if and when the technical
qualification is accepted.
