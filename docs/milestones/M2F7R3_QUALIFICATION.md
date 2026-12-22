# 027-R3 — combat pacing, victory confirmation, target eligibility and mark timing

Four corrections, consolidated into one candidate.

## 1. F7-PRES-003 — the reading interval

A 15-frame interval sits between the damage reaction and the dissolve, as
`anm_kind` 3. The creature stays on screen and the damage figure stays
readable. **It is one interval per ACTION rather than per casualty**, because a
single latch carries it — which is what §2 means by not multiplying the pause
by the number of defeated enemies.

`BT_DEATH_HOLD = 15` is **a provisional presentation parameter**, as §2 says:
one number in one place, with nothing derived from it.

Nonlethal attacks are untouched: the interval only exists where a casualty
hands over to a death presentation.

### And it exposed that the dissolve was being cut short

`bt_hurt_tick`'s `arm:` clears `anm_kind` whenever `act_stage` is not PLAY —
right for a stale reaction, wrong for a death presentation. **027-R2 hid it**
because the four dissolve stages had already finished by the time the clear
landed; moving the clear 15 frames earlier left the creature stuck
mid-dissolve with the catch-up finishing it in a single frame — a progressive
effect that ended in a jump. Kinds 2 and 3 own the latch now.

## 2. F7-PRES-004 — victory waits for the player

The results stay up indefinitely and a **fresh** A press acknowledges them.

**`pad1_new` is already the edge set, so "held A must not dismiss" cost
nothing.** `input_poll` computes `pad1 & ~pad1_prev` every frame in the NMI,
so the A still held from confirming the killing action produces no edge at
all. A latch, a timer or a "the discard must consume the edge" rule would each
have been an invention on top of a byte that already says exactly this.

Measured: `VICTORY 16` persists through **400 idle frames**; RIGHT and B do not
dismiss; **A held for 480 frames does not dismiss**, and a release-and-press
does. Escape and defeat keep the reading hold they were accepted with.

**The reading hold's prompt-or-clear is gated on the outcome.** Without that
the line went BLANK a second after `VICTORY 16` appeared — the outcome was
right, the scene was waiting correctly, and there was nothing on screen to
acknowledge.

## 3. F7-UI-002 — the pointer follows the eligibility contract

The all-target loop walked `bt_target_count`, which is **the formation's
occupancy and not the eligible population** — its own comment claimed
otherwise — so it drew a cursor over every corpse. Every index now goes
through `bt_target_ok`, the same predicate single-target selection and
`bt_target_step` use, entered after its own `ldx` so the loop need not write
`bt_target` and destroy the player's remembered single target.

**The defect was confined to rendering.** Resolution builds its target
sequence through `tseq_build`, which has always consulted eligibility; the
existing resolver oracles cover that and are unchanged.

## 4. F7-PRES-005 — a mark is a consequence, not a preview

`reso_mark` writes `cb_mark` during `do_apply`, stages before `bt_begin_anim`
publishes playback, so the sigil was on screen before the attack that caused
it. **No mechanic moves**: the application, its probability, the RNG draw, the
creator identity, the duration and the reaction eligibility are all exactly
where they were.

While an action is presenting, the combatant it is acting on shows no mark.
Measured: applied at frame 4, `mark_draw` **0 through the whole animation and
the whole reaction**, visible at 73. An untouched combatant's standing mark
draws throughout, which is what stops this being a blanket suppression.

**VP14 — a consumed mark stays until the outcome.** `reso_claim` clears
`cb_mark` at resolution, which must stay there because R09 depends on it, so
the element is recorded first and the renderer keeps the sigil up for the
struck target until the presentation ends. `act_mark_roll` carries it: 026-H
withdrew that byte with one writer and zero readers, so this is a **reuse
inside the ratified 248** and the 248/40 ledger does not move. `commit` clears
it beside `bt_ehit`.

**And the suppression key was wrong on a survivor.** `bt_ehit` is released at
retirement and the damage reaction outlasts it, so on a formation whose
creature survives the mask cleared while `anm_kind` was still 1 and the sigil
appeared during the tail of the very reaction it was meant to follow.
`act_target` is a combatant slot, so adding its bit covers the party and enemy
sides with one indexed read — VP16 — and is cheaper than the party-only test
it replaced.

## 5. The sequence, from the battlefield's own tiles

`evidence/m2f7r3/death-sequence/`. `C` drawn, `B` gone, `~` dissolving.

| Frame | What |
|---|---|
| 4–50 | attack playback, creature **present** |
| 53 | damage reaction — blank |
| 65 | **restored**, the reaction completing |
| 76 | the **reading interval**, `DEFEATED` readable, creature present |
| 89–114 | the dissolve, `~` |
| 115 | fully absent |
| **120** | `VICTORY 16` — and it stays until A |

## 6. Acceptance matrix

| ID | Requirement | Evidence |
|---|---|---|
| VP01 | Feedback visible for the interval | §5, frames 76–88 with the figure up |
| VP02 | Death begins after it | dissolve arms at 89 |
| VP03 | Nonlethal pacing unchanged | `nonlethal.txt` — blank 53, restored 65, no interval |
| VP04 | Mixed group outcomes | `group.txt` — casualties [0], survivors [1, 2] |
| VP05 | Victory waits for the animations | §5, `VICTORY` at 120 after absence at 115 |
| VP06 | Results persist until A | 400 idle frames; RIGHT and B do not dismiss |
| VP07 | Held or stale input cannot dismiss | A held 480 frames; release-and-press does |
| VP08 | Rewards and write-back once | `cb_outcome` never revised; the 027 oracles |
| VP09 | Defeated excluded from highlighting | `bt_target_ok` on every index |
| VP10 | Resolution excludes the ineligible | `tseq_build`, unchanged; resolver oracles |
| VP11 | Exploration and combat intact | the gate, after the preview |
| VP12 | Resource and timing | §7 |
| VP13 | New marks hidden until both finish | `test_a_new_mark_waits_for_the_attack_and_the_reaction` |
| VP14 | Consumed marks stay to the outcome | the element record and its renderer arm |
| VP15 | Group mark sequencing | the same mask covers a group with no per-target state |
| VP16 | Party and enemy consistent | `act_target` is a slot, so one read covers both |
| VP17 | Mechanics and RNG unchanged | `EmulatedResonanceRules` and the combat suite, unchanged |

## 7. Resource ledger

| Resource | 027-R2 | 027-R3 | Ceiling | Remaining |
|---|---|---|---|---|
| Bank 4 | 4,323 | **4,430** | **4,430** | 0 |
| Bank 5 | 5,922 | **5,931** | 5,950 | 19 |
| Bank 6 | 4,102 | **4,102** | 4,200 | 98 |
| Combat overlay | 248 | **248** | 248 | 0, 40 protected |
| RAM / ZP / CHR / palette | — | **unchanged** | — | — |

Headquarters authorised **4,418** on the measured figure for the four
corrections; **resolving VP14, directed in the same message, cost 12 more.**
That is reported rather than absorbed.

## 7a. 027-R3.1 — the interval at 24 frames

A Headquarters-selected refinement: `BT_DEATH_HOLD` 15 → **24**, about 0.40
seconds against 0.25. **Nothing derives from the number** — unlike
`BT_DEATH_FRAMES`, which the stage arithmetic requires to be a multiple of
eight — so it is one literal in one place and **bank 4 is unmoved at 4,430**.

Measured: the interval runs frames **72–96** where it ran 72–88; the dissolve
is unchanged at 32 frames; the nonlethal sequence has the same eight changes
in the same places. `evidence/m2f7r31/death-sequence/`.

### VP15, completed — and asserted where a group cast actually works

A new oracle in the Resonance class could not reach a group attack at all:
that class runs on a **single-enemy formation, because that is where a mark
can stick**, and after three corrections it still reported *the committed
action was not all-target (act_flags 0x90)*. **A derived `(category, row)`
that reaches the menu is not proof the menu committed it**, so the flag the
engine itself records is what the oracle tests, and it skips honestly rather
than passing on a single-target cast.

The assertion therefore lives in the enemy-AI group test, which already
drives a genuine group attack with a mixed outcome: **no mark may be drawn
over any struck combatant while the action is still being presented**, read
from the same frames that prove the casualties and survivors animate
correctly. Nothing is injected there — `reso_mark`'s own writes during those
entries are what would show.

Two further oracles: a defeated enemy shows no mark on **any** frame of its
death presentation, and an untouched combatant's standing mark is drawn
throughout.

### Two more expired premises

| What failed | Why, and what it says now |
|---|---|
| the game's victory oracle | waited 600 frames for an automatic release and reported it never came — true, and now the authorised behaviour. It asserts BOTH halves: the scene must not leave unacknowledged, and must leave when A is pressed |
| `world-resolver`'s exhaustion check | required a concluded battle to RELEASE. "Every enemy defeated and the scene still open" is now legitimate; what stays unrepresentable is open, exhausted and **no outcome published**. The harness accepts the published outcome and then drives the release with the A press a player would make, so the original claim is kept rather than dropped |
| `iface-all-row0` | expected **four** cursors because four was the formation's size — right by accident while a corpse was highlighted. The expectation is derived from the same condition the engine checks |

## 8. Results

*The complete gate runs after the Executive preview, per §7 of the
delegation.*
