# BPI-001 — controls and playtest route

## The ROM

`BPI-001-celestina-presentation-demo.nes` — NES 2.0, mapper 4 (MMC3).

It is the CH002-C demonstration on the corrected engine: Celestina walks the
overworld in her approved CH001-D artwork and fights as party slot 0 in her
approved CH002-B artwork, with the four presentation defects BPI-001 was
raised to fix.

## Controls

| Input | Effect |
|---|---|
| **D-pad** | Walk |
| **A** | Interact |
| **B held + A** | Change environment |
| **SELECT held + A** | **Enter / leave battle** — both buttons on the same frame |
| **SELECT** alone | Cycles the diagnostic NPC populations — avoid during review |
| **START** | Resets the frame and error counters |

### In battle

| Input | Effect |
|---|---|
| **Up / Down** | Move the command cursor |
| **A** | Confirm. `ATTACK` then asks for a target; `MAGIC` and `SKILL` open an ability list first |
| **Left / Right / Up / Down** | Move the target pointer |
| **B** | Cancel back |

## What to look at, in order

### 1. The full name — BPI-001-D

Enter a battle. The status panel's first row reads **`CELESTINA`** in full,
nine characters, with HP `48` and MP `12` beside it. Previously the field was
eight columns and the name could not be shown.

Check the three members below her still read `SABLE`, `BRIAR` and `WREN` with
their own figures, and that all six command labels — `ATTACK`, `MAGIC`,
`SKILL`, `DEFEND`, `ITEM`, `FLEE` — are intact with the `>` cursor beside the
selected one. **The column the name gained came from the command panel**,
which had five unused interior columns; nothing was taken from the figures.

### 2. The idle breathing — BPI-001-B

Watch the party stand still for a few seconds. Two idle poses alternate every
16 frames, a little over half a second each.

### 3. The attack sequence — BPI-001-C

Wait for Celestina's turn — her name highlights when the turn is hers — then
choose `ATTACK` and confirm a target. Watch for:

1. she **walks** out as she advances;
2. the **sword strike** lands at full reach, at the furthest point of the
   advance;
3. she holds the follow-through;
4. she **walks** back;
5. she returns to breathing.

Previously the strike pose was held rigidly across the whole advance and
return — the character slid forward and back in a fixed posture. That is what
§5 replaced.

### 4. Casting, evaluated separately

Choose `MAGIC`, pick an ability, confirm. The same walk out and back, but the
**casting** pose at the apex instead of the strike.

### 5. Defending stays in formation

Choose `DEFEND`. She holds the guard **without stepping forward at all** —
023-D.1 fixed that at your request and BPI-001 preserves it.

### 6. The target pointer skips defeated enemies — BPI-001-A

Keep attacking until an enemy falls, then press a direction while targeting.
The pointer **skips the defeated enemy**. Before BPI-001 it rested on the
corpse and pressing A did nothing at all, with no message and no sound — you
had to discover that a direction press was needed first.

Each enemy takes two or three hits; the whole formation falls in about a dozen
turns.

### 7. What happens when the last enemy falls — and what does not

**Nothing announces it.** The party does not salute, no message appears, no
further turn is offered, and the battle does not end. Leave with
`SELECT` + `A`.

**That is the ratified contract, not a defect.** BPI-001-B produced the
victory pose from "no enemy is LIVE and ALIVE", and Headquarters ruled that
the absence of living enemies **must not independently trigger victory
presentation** — an empty formation is not an authoritative battle outcome.
BPI-001-R2 removed the trigger. The approved artwork, its compiled tiles and
the renderer path are all retained, and an explicitly written victory pose is
held, so a future outcome producer can show it without any further engine
work.

The dead command menu after the last enemy falls is a **documented limitation
of the incomplete battle lifecycle, not a soft-lock** — the player is
unacknowledged, not trapped. Battle conclusion and return are carried forward
to a future combat outcome milestone.

## Four poses you will NOT see, and why — for two different reasons

`hurt`, `weak`, `ko` and `victory` are all implemented and correct, and none
of them appears in play. **The reasons are not the same and should not be
read as one.**

**`hurt`, `weak` and `ko` have producers that no lifecycle can drive.** They
are derived from a party member's HP and liveness, and **nothing in this
engine can damage a party member**: an enemy turn is a placeholder that
publishes no action, and there is no friendly-fire path. Measured over twelve
real turns, party HP never changed. Making them appear requires enemy action
selection and resolution, which is new combat mechanics — forbidden by
BPI-001 §7 and by §4's prohibition on introducing mechanics "merely to
trigger artwork". **Referred to the combat milestone, not worked around.**

**`victory` has no producer at all, by ratified decision.** It had one —
"no enemy is LIVE and ALIVE" — and Headquarters ruled that condition must not
independently trigger a victory presentation. BPI-001-R2 removed it. The
artwork and the renderer path are retained and an explicit write is held, so
activation needs an authoritative battle outcome and nothing else.

Their artwork and their conditions can be inspected through the instrumented
pose-review script:

```sh
python3 -I tools/container/run.py --script review_battle_poses.lua \
    --mode instrumented --rom-name BPI-001-celestina-presentation-demo \
    --symbols world --out /tmp/pose-review --timeout 900
```

**That is renderer evidence and is not gameplay.** It must not be read as
implemented combat functionality.

## Two things that are expected

**The three other party members are temporary engineering artwork.** Only
slot 0 is Celestina; §6 of CH002-C required the others be preserved and they
are, byte for byte.

**`SELECT` alone cycles the diagnostic NPC populations** — inherited
behaviour, a recorded maintenance obligation since M2-E closure.
