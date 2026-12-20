# F5-PRES-002 — premature group-target damage reactions

Delegation 025-F-R2. **One condition changed, and bank 4 got three bytes
smaller.** No delay was introduced, no cadence moved, and no mechanic,
mathematic or resource allocation was touched.

---

## 1. The defect, traced

`bt_begin_anim` runs when bank 5 publishes `ACT_STAGE_READY`, which is
**after** the whole entry walk. A multi-entry action walks **one entry per
frame** and raises `AF_APPLIED` on the first of them — and
`bt_hurt_tick`'s producer tested `act_stage != 0`, true of every resolution
stage. So the reaction armed in the middle of resolution, while the phase was
still TARGET.

Traced on the Celestina ROM through the real menu, all-foes ability, four
enemies (`tools/trace_group_sequence.py`):

```
 f  phase  pose   stage flags ehit qwhich kind timer  enemies
 0  TARGET CAST       2     0    0      0    0     0  CCCC
 4  TARGET CAST       2    10    1      0    1    20  CCCC   <- ARMED
 5  TARGET CAST       3     0    1      1    1    20  BCCC   <- ALREADY BLANKED
 9  TARGET CAST       3     0    3      3    1    16  BBCC
13  TARGET CAST       3     0    7      7    1    12  BBBC
16  ANIM   CAST       7    90    F      7    1     9  BBBC   <- ANIMATION STARTS
```

**The reaction began eleven frames before the attack animation**, and
`anm_timer` then froze at 9 for the whole animation — the countdown only ticks
in `bt_anim_tick`'s non-ANIM arm — so all four creatures stayed absent through
the entire attack. Exactly what the Executive reported.

**Single-target never showed it** because apply and READY land in the same
resolver pass, leaving no window.

## 2. The correction

```asm
arm:    lda act_stage
        cmp #ACT_STAGE_PLAY     ; was: bne live_action
        beq live_action
```

`ACT_STAGE_PLAY` is the stage **bank 4 itself sets when it arms playback**, so
requiring it makes the producer *"the animation for this action has started"*
instead of *"some damage has been computed"*.

**It introduces no delay.** `bt_hurt_tick` runs from the non-ANIM arm, so the
earliest frame it can arm on is still the frame after the animation ends —
which is precisely where the single-target case already armed. That is the
whole reason that case never showed the defect, and it is why this is a
condition rather than a timer.

Stages 2–5 now take the latch-release path, which is correct rather than
merely harmless: no reaction has been armed during resolution, so clearing a
latch that is already zero costs nothing, and the latch must still be released
when the action ends at stage 0.

### No allocation — bank 4 shrank

| segment | EN001-B | now | delta |
|---|---|---|---|
| BANK04 | 3,901 | **3,898** | **−3** |
| BANK05 | 4,959 | 4,959 | 0 |
| BTRES | 3,805 | 3,805 | 0 |
| banks 62 + 63 | 11,148 | **11,148** | 0 |

The `cmp` was paid for by folding two reads of `act_flags` into one: APPLIED
set and MISSED clear is exactly `flags & (AF_APPLIED | AF_MISSED) ==
AF_APPLIED`, five bytes cheaper than the two-read form.

## 3. The corrected sequence

```
 f  phase  stage flags ehit qwhich kind timer  enemies
 0  TARGET     2     0    0      0    0     0  CCCC
16  ANIM       7    90    F      0    0     0  CCCC   <- animation, enemies intact
55  ANIM       7    90    F      0    0     0  CCCC
63  MENU       7    90    F      0    0     0  CCCC
65  MENU       7    10    F      1    1    20  BCCC   <- reactions begin
68  MENU       7    10    F      F    1    17  BBBB   <- all four, sequentially
77  MENU       7    10    F      E    1     8  CBBB   <- restoring
80  MENU       7    10    F      0    1     5  CCCC
84  MENU       7    10    0      0    1     0  CCCC   <- set released
```

| event | group | single |
|---|---|---|
| attack animation onset | frame **16** | frame **4** |
| damage reaction onset | frame **65** | frame **53** |
| action completion | frame **112** | frame **100** |

Sequential group reactions, which the delegation permits. The accumulated set
still reaches `0b1111` and every struck enemy blanks and returns.

## 4. Qualification

| ID | criterion | oracle | result |
|---|---|---|---|
| SEQ01 | single-target sequencing correct | `test_single_target_attack_sequencing_remains_correct` | PASS |
| SEQ02 | group animation precedes reactions | `test_group_target_animation_precedes_the_damage_reactions` | PASS |
| SEQ03 | every damaged enemy reacts; set preserved | `test_every_damaged_enemy_reacts_and_the_set_is_preserved` | PASS |
| SEQ04 | misses show no reaction | `test_a_missed_attack_shows_no_damage_reaction` | PASS |
| SEQ05 | enemy ordering equivalent | `test_an_enemy_action_shows_the_party_reaction_after_its_playback` | PASS |
| SEQ06 | no premature or stale reactions | SEQ02's `premature` frame is `None` | PASS |
| SEQ07 | pacing unchanged | `test_the_approved_animation_cadence_is_unchanged` | PASS |
| SEQ08 | VRAM, CPU, ceilings compliant | bank table above; water vblank re-measured | PASS |
| SEQ09 | Thorn Hare and cost integrations intact | game suite, 81/81, plus the captures | PASS |
| SEQ10 | ROM reproduces byte-identically | complete second build | **IDENTICAL** |

**Every oracle watches the rendered nametable against the phase, not
`anm_kind`.** The internal flags were *correct for what they meant*; what they
meant was wrong, so a state-only test would have been satisfied throughout.

Executed: engine sequencing class **6/6**, host tier **OK**, game regression
**81/81**, Mesen **25 items / 2,484 checks / 0 failed**, water vblank **1,308
writes / 0 outside / minimum 109** (113/113/115/109 per workload), reproducible
**IDENTICAL**.

### The negative control

`break_seq_premature_reaction.py` restores `bne live_action`:
**DISCRIMINATING.** Its must-pass half is the point —
`test_every_damaged_enemy_reacts_and_the_set_is_preserved` **passes under the
defect**, because the masks and flags stay internally consistent and every
struck enemy still blanks and returns. Only the ordering oracle sees it.

### SEQ05, in the only form the content can take

**An enemy group attack is unreachable, and that is a compiler rule rather
than an omission.** `validate_abilities` refuses a group-target or MP-cost
ability in a behaviour list, and every authored rule across all four classes is
`one_foe`, `one_ally`, `random` or a built-in — measured. What SEQ05 can
therefore assert is that the enemy's side of the same producer orders
correctly: `bt_hurt_tick` serves the party path too, through
`act_target < PTY_MAX`, and the `ACT_STAGE_PLAY` gate is shared. The test
requires that no party member shows HURT before the enemy's playback begins.

## 5. Scope

No broad gate rerun: the change is one comparison inside `bt_hurt_tick`'s
producer, the fixed banks did not move, and the game artifact is the subject
of revalidation. Preserved: EN001-B's ROM `0f5ba57d…` in
`release-celestina-en001b/`, its Mesen evidence (this run's went to
`evidence-025fr2/`), and every earlier release package.

**Deliverable:** `release-celestina-025fr2/`, ROM
`4e83f70ad0f3feff33c8a1859b39149c124a967ac6eb3fc5f00331b8f247f0bc`.
