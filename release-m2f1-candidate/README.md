# M2-F.1 combatant state — Executive validation CANDIDATE

> **EXECUTIVE VALIDATION: PASS — ten of ten criteria, no observations and no
> reported defects**, on the ROM below. Recorded per the 022-C Executive
> validation result.
>
> **THIS IS STILL A QUALIFICATION CANDIDATE, NOT AN ACCEPTED RELEASE.**
> Assignment 022-C §19. M2-F.1 is **not** closed, the technical qualification
> is not complete, and nothing here has been merged, tagged or published.
>
> **THE VALIDATED BYTES AND THESE BYTES ARE THE SAME.** The SHA-256 below was
> produced by a build from a dirty tree; the final clean build from a
> committed revision reproduces it exactly, so Executive acceptance carries
> forward without resubmission. Every documentation commit since has been
> verified not to move the ROM.

**NO COMBAT MECHANIC IS IMPLEMENTED, AND NONE IS AUTHORISED.** No damage, no
turn order, no initiative, no statuses, no AI, no victory or defeat. M2-F.2
and later are not authorised. The battle scene you will see is **M2-D's**, and
M2-D's appearance was accepted.

---

## What M2-F.1 actually did, and why there is nothing new to look at

It establishes **235 bytes of combatant state** — four party members and four
enemy instances, each with an identity, current HP, six combat statistics,
status bytes, a Resonance mark slot and a pose — at the moment a battle
begins, and re-establishes the enemy half whenever the formation changes.

Those bytes live in **memory M2-E already made available**, so the build uses
**no new RAM at all** beyond the eight bytes approved for the party's
RESISTANCE and LUCK. And **nothing reads them yet**: there is no mechanic to
consume a combatant's attack value, so a correct build and a build that
established nothing look exactly the same on screen.

**So the ask is a confirmation of sameness, not a review of a feature.**

| What to try | What correct looks like |
|---|---|
| Enter a battle | **Exactly** the M2-D scene you accepted: same battlefield, same creatures, same panel, same colours |
| Navigate the command menu, pick a command, watch the animation | Unchanged — the cursor moves the same way and the animation is the same length |
| Press **B held + SELECT** to change the formation | The creatures change, as before. The scenery, the panel and the party are unaffected |
| Press **SELECT** to change the environment | The backdrop changes and the creatures stay exactly as they were |
| Change the formation several times in a row | Each change is clean: no flicker beyond the usual blank, no leftover creature, no wrong colours |
| Press **START** to leave, then walk around | Exploration comes back as you left it, exactly as in M2-E |
| Enter and leave several battles | Nothing accumulates anywhere |

**If anything at all looks different from the battle scene you accepted in
M2-D, that is the finding.** Sameness is the requirement.

**Known and accepted, unchanged from earlier milestones:** villagers return to
their starting positions after a battle, because returning reloads the map;
and **SELECT in exploration still cycles the diagnostic benchmark
populations**, which is inherited behaviour carried forward as a maintenance
obligation rather than a defect.

---

## What is deliberately absent

| | |
|---|---|
| any combat mechanic | M2-F.2 and later; not authorised |
| visible HP changing during a battle | nothing applies damage |
| turn order or initiative | the slots act in index order because nothing sorts them. **The battle's actor selector is a DEMONSTRATION of the name highlight, not a turn-order system** — it does not decide who acts, because nothing acts |
| enemy behaviour | the AI class is recorded in the ROM and nothing dispatches on it |
| victory, defeat and battle outcomes | **M2-F.7**; not authorised |
| rewards and drops | M2-F.6; not authorised |

The enemies' numbers — HP, attack and the rest — are **provisional and
unbalanced placeholders**. Every balance parameter needs Headquarters
authorisation and none has been given, so they are ordered by creature size
and nothing more should be read into them.

---

## The build

| | |
|---|---|
| ROM | `jrpg-engine-demo.nes` |
| **SHA-256** | `d0f4dab77c1e5aa801738b705c9086e53b5bdba2c882afb63c9dbee2a49172fe` |
| source revision | `662a273c0769ad8e204175f0f6d4e26617dacd04` |
| | (`662a273`) |
| build manifest | `jrpg-engine-demo-manifest.json` |

To rebuild from source:

```
make all          # every target, including the test fixtures
make world        # the demonstration ROM alone
make validate     # a complete second build, compared byte for byte
```

The ROM is the one `ld65` wrote; nothing post-processes build output.

**It differs from M2-E's `3a78f482…` by design**: the combatant model and its
initializer are production code. Every prior accepted artifact is preserved
untouched in `release/`, `release-demo/`, `release-engine/`, `release-m2d/`
and `release-m2e/`.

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
| D-pad | move the selection cursor |
| A | confirm |
| B | cancel |
| **SELECT** | change the environment |
| **B held + SELECT** | change the **formation** — the one input M2-F.1 changed the behaviour behind |
| START | leave |

---

## Captures

From the authentic Mesen qualification run — frames the independent emulator
actually rendered while the item was passing, not a separate capture pass.

| file | what it shows |
|---|---|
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

---

## What this package is not

It is not a release, not a merge, not a tag, and not a publication. It is a
ROM and its checksum, for hands-on validation.
