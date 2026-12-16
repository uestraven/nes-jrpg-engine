# CH002-C — controls and quick start

## The ROM

`CH002-C-celestina-battle-demo.nes` — standard NES 2.0, mapper 4 (MMC3). Runs
in any accurate emulator and on real TKROM hardware.

It boots into the village with Celestina as the walking player, using the
**approved CH001-D overworld artwork**, so one ROM shows her in exploration
and in battle.

## Controls

| Input | Effect |
|---|---|
| **D-pad** | Walk |
| **A** | Interact with whatever she is facing |
| **B held + A** | Change environment — the next of six areas |
| **SELECT held + A** | **ENTER BATTLE** — both buttons on the same frame, at a completed step |
| **B** alone | Advance the viewport region |
| **SELECT** alone | Cycles the diagnostic NPC populations — avoid during review |
| **START** | Resets the frame and error counters |

### In battle

| Input | Effect |
|---|---|
| **Up / Down** | Move the command cursor |
| **A** | Confirm. `ATTACK` then asks for a target; `MAGIC` and `SKILL` open an ability list first |
| **B** | Cancel back |
| **Left / Right / Up / Down** | Move the target pointer while choosing a target |
| **SELECT held + A** | Leave the battle and return to the overworld |

**`SELECT` and `A` must go down on the same frame.** Pressing SELECT first
fires its own handler and cycles the NPC populations instead.

## A five-minute review route

1. **Village.** Walk a few steps so the overworld artwork is in view.
2. **`SELECT` held + `A`.** The battle scene composes in about half a second
   of black screen — that is the engine filling both nametables in forced
   blank, and is expected.
3. **Watch Celestina stand still for a few seconds.** She is the **top**
   member of the party column, on the right. The idle breathing alternates
   two poses every 16 frames, a little over half a second per pose.
4. **Wait for her turn.** The scheduler orders actors by initiative, so she
   is not always first — her name highlights in the status panel when the
   turn is hers.
5. **Choose `DEFEND`.** She holds the guard pose in formation without
   stepping forward.
6. **Choose `ATTACK`, then confirm a target.** She advances 32 pixels toward
   the enemies, holds the sword pose, and returns.
7. **Choose `MAGIC`, pick an ability, confirm.** The casting pose, same
   advance and return.
8. **`SELECT` held + `A`** to return to the overworld, and compare the two
   depictions of the same character.

## What you are being asked to judge

The artwork, in the engine, at native size:

* her battle stance, palette and proportions against the battlefield;
* whether the sword reads clearly, and whether it stays continuous between
  poses;
* whether the idle breathing reads as alive rather than as a twitch;
* whether the sword strike reads as a strike;
* visual consistency between the overworld and the battle depictions.

## Five things that are expected, not defects

> Three of these are now **formally ratified accepted limitations** of this
> ROM — **CH002-L01** (five poses lack runtime writers), **CH002-L02** (the
> attack pose is held throughout the advance and return) and **CH002-L03**
> (slot 0 displays ROWAN). They are carried forward to engine milestones and
> are not deficiencies awaiting a fix in this commission.

**The attack pose is held for the whole advance and return.** The accepted
engine sets the pose once when the command is confirmed and does not change
it again; there is no windup, strike and recovery sequence, and the contract
provides one attack pose rather than three. CH002-C §9 directs that this be
documented and **not** silently replaced.

**Five of the ten poses never appear in play.** `walk`, `hurt`, `weak`, `ko`
and `victory` have **no runtime writer at all** in the accepted engine — no
code sets them. Their artwork is compiled, correct and renders properly when
the state is set, which the instrumented pose-review script demonstrates, but
no gameplay path reaches them. See the reachability matrix in the report.

**Slot 0 is still named ROWAN in the status panel.** The renderer picks
artwork by party slot, not character identity — an inherited limitation
CH002-C §6 forbids redesigning — and the party name is separate game data.
"CELESTINA" is nine characters against a fixed eight-character field, so it
cannot simply be substituted. Flagged for the Game Project Manager.

**The other three party members are unchanged provisional engineering
artwork.** Only slot 0 is Celestina. §6 requires the other three be
preserved, and they are, byte-for-byte.

**`SELECT` alone cycles the diagnostic NPC populations.** Inherited
diagnostic behaviour, already a recorded maintenance obligation at M2-E
closure. Avoid it during review, or press again to cycle back.

## Optional: the pose-review script

`review_battle_poses.lua` displays **all ten poses**, including the five
gameplay cannot reach, by writing the pose state directly.

```sh
python3 -I tools/container/run.py --script review_battle_poses.lua \
    --mode instrumented --rom-name CH002-C-celestina-battle-demo \
    --symbols world --out /tmp/pose-review --timeout 900
```

**It is instrumented and its output is evidence about the RENDERER, not about
the game.** It must not be read as implemented combat functionality. Captures
from a run against this ROM are in the review package under
`evidence/pose-review/`.
