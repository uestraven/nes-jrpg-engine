# 027-R2 — enemy defeat presentation and ability rejection feedback

Three blocking defects, corrected together. The binding presentation sequence
of §2 is implemented, a dedicated death animation exists, and a player out of
MP is told so.

## 1. F7-UI-001 — the one message said `NO TARGET` for every reason

**And it was shown for every reason except that one.** `cb_reject_msg` has a
single caller — the pre-commit `reject` — and that label is reached only by a
**silenced** caster and an **unaffordable** cost. The genuine no-legal-target
case is POST-commit and goes to READY under the ratified no-refund policy, so
it never arrives there at all. A player out of MP was told the opposite of the
truth, and the three cost categories were indistinguishable from each other.

**The reason is the ability's own `CK_*`**, which the caller already has, so
nothing new carries it and §4's "investigate all existing resource-cost
categories together" is satisfied by construction rather than by three
separate fixes:

| Refusal | Line |
|---|---|
| silenced | `SILENCED` |
| insufficient MP | `NOT ENOUGH MP` |
| insufficient HP | `NOT ENOUGH HP` |
| no charges left | `NO USES LEFT` |

`CK_FREE` cannot be the reason a *cost* was refused, so index 0 carries
SILENCED. The longest line is 13 characters against `WTEXT_MAX`'s 16.

Measured on all three cost kinds, driven through the real menu: the line is
correct, **the turn does not move, no combat RNG is drawn, the pool it could
not afford is untouched, the round does not advance, no playback begins** and
the phase stays interactive so the player can still navigate or cancel.

## 2. F7-PRES-001 and F7-PRES-002 — the reaction, then the death

027-R1 made the damage reaction's blank *be* the removal. The Executive's
report follows directly from that: a lethal hit produced no flinch at all, so
what played was "attack, then it is gone", and the feedback every surviving
creature gets was missing exactly when it mattered most.

**The reaction is now identical for lethal and nonlethal hits.** Permanence is
suspended for the **struck set only** — a first draft suspended it for every
casualty and restored a creature that had already finished dissolving the
moment the next attack armed a reaction — so the creature blanks with the
other victims and is **restored** in the visible tail, exactly as a survivor
is. Only then does the death phase take it.

### The dissolve is row-interleaved, and the architecture chose that

A composited enemy is background tiles, and the painter **coalesces each
horizontal run into one queued command** — which is what keeps a COLOSSUS
affordable at all against the 84-byte budget. A per-cell dissolve would break
that machinery. Selecting whole **rows** costs one compare, leaves the
coalescer untouched, and generalises to any creature height.

Four stages of eight frames take rows by residue mod 4 in the order
**0, 2, 1, 3**, so a creature breaks up in alternating bands rather than being
wiped from one edge. `BT_DEATH_FRAMES` is **32** rather than a round 24
because the stage is `(32 − anm_timer) >> 3` — three shifts and no division;
the delegation asks for approximately 20–30 frames and this is the nearest
figure that keeps the arithmetic free. It is a multiple of 8 by contract and a
host test says so.

**This is a mechanism, not a Thorn-Hare workaround**: nothing in it names a
creature, a size or an artwork. No palette is touched, so no neighbour and no
battlefield tile can be affected — the delegation's explicit hazard is
unreachable by construction rather than avoided by care.

### Measured, from the battlefield's own tiles

`tools/measure_death_sequence.py`, evidence in
`evidence/m2f7r2/death-sequence/`. `C` composited, `B` blank, `~` partially
dissolved.

| Frame | Nonlethal | Lethal |
|---|---|---|
| 4–50 | present, playback | **present**, playback |
| 53 | blank — the reaction | **blank — the same reaction** |
| 65 | **restored** | **restored** |
| 73 | — | `~` the dissolve begins |
| 97 | — | fully blank |
| after | present | **permanently absent** |

And the victory scenario, which is the whole of DE09 in one table: the last
creature's dissolve **ends at frame 100 and `VICTORY 16` lands at 101**.

## 3. Three defects of my own, each recorded at its site

* **A scheduler-wide presentation hold stalled the round.** Testing
  `anm_kind` above the stage dispatch also blocked `do_init` and
  `do_select` — a latch the scheduler cannot advance was holding the
  scheduler that advances it. Measured: `cb_turn` 0x00 with no actor after
  240 frames. The hold is on the enemy turn alone now.
* **The dissolve's countdown on the non-ANIM arm froze when the player
  acted.** That arm is right for a damage reaction, which belongs to the
  reading hold, and fatal for a dissolve: a player action puts the phase into
  ANIM and nothing ever clears the latch. It ticks in every phase now, from
  `bt_death_tick`.
* **`waiting: rts` inserted before `store:` swallowed EVERY victory**, because
  `lda #CB_OUT_VICTORY` fell through into it. Measured: four enemies blank,
  `anm_kind` 0 and `cb_outcome` still 0 three hundred frames later. The
  `bt_hp_emit` hazard exactly — a fall-through is a dependency on textual
  adjacency and nothing enforces it. The guard returns through the existing
  `done:` now.

## 4. Expired premises, inverted rather than relaxed

Four inherited oracles carried 027-R1's premise that **a casualty never
returns** — the premise that *was* the defect. `assert_death_sequence`
replaces it and is stricter: a casualty must blank, **return**, show at least
one partially dissolved frame, and end absent. An instant disappearance — the
one technique §3 rejects — fails it.

Two observation windows had to outlast the dissolve, and the victory log had
to stop at `BT_PHASE_EXIT`: past that the nametable is exploration's and every
cell classifies as `?`, which the oracle read as a creature in an unexpected
state rather than as a battle that was over.

## 5. Acceptance matrix

| ID | Criterion | Evidence |
|---|---|---|
| DE01 | Enemy visible throughout attack playback | the lethal sequence, frames 4–50 `C`; `test_a_lethally_struck_enemy_is_visible_for_the_whole_animation`; `removal-after-playback` on rendered frames |
| DE02 | Nonlethal reaction unchanged | the nonlethal sequence — blank 53, restored 65, identical timings to the accepted build |
| DE03 | Lethal produces the normal reaction | the two tables side by side; `assert_death_sequence` requires the RETURN |
| DE04 | Death begins after the reaction | dissolve arms at 73, reaction released at 72 |
| DE05 | Death distinguishable from damage | `~` frames exist only for a casualty; the reaction has none |
| DE06 | Permanently absent | every frame from 97 to the scene's end |
| DE07 | Group mixed outcomes | the group sequence: casualties [0], survivors [1, 2], each taking its own path |
| DE08 | Neighbours and battlefield unaffected | no palette is written; `test_nothing_outside_the_enemies_own_cells_is_ever_written` |
| DE09 | Victory waits | dissolve ends 100, `VICTORY` at 101; the gate is in `cb_terminal`, where both callers meet |
| DE10 | Insufficient MP accurate | `EmulatedAbilityRejectionFeedback`, rendered line |
| DE11 | HP and limited accurate | the same class, all three kinds |
| DE12 | No turn, resource or RNG consumed | the same class, asserting four counters and the phase |
| DE13 | Pacing intact | no cadence constant moved; the reaction is 20 frames and the attack 48 as accepted. **A kill now takes 32 frames longer, which is the feature** |
| DE14 | Resource, VRAM, mapper, timing | §6 below |

## 6. Resource ledger

| Resource | 027-R1 | 027-R2 | Ceiling | Remaining |
|---|---|---|---|---|
| Bank 4 — presentation | 4,197 | **4,323** | **4,323** (raised on the measured figure) | 0 |
| Bank 5 — execution | 5,917 | **5,922** | 5,950 | 28 |
| Bank 6 — resources | 4,098 | **4,102** | 4,200 | 98 |
| Combat overlay | 248 | **248** | 248 | 0, with 40 protected |
| Permanent RAM / ZP / CHR / palette | — | **unchanged** | — | — |

Five bytes were recovered before the request by dropping a duplicate
derivation — `bt_enemy_dead` was being called twice for an answer two
instructions old.

## 7. Results

| Run | Result |
|---|---|
| Engine gate, complete inventory | **1,664 of 1,664, zero skips, inventory reconciled, artifacts unchanged** |
| Engine host tier | **787 of 787** |
| Engine Mesen | **54 items, 3,669 checks, 0 failed** |
| Game regression | **91 of 91** |
| Game Mesen | **25 items, 2,489 checks, 0 failed** |
| Engine determinism | **IDENTICAL** on a complete second build |
| Game determinism | **IDENTICAL** on a complete second build |
| Water vblank margin | **109**, 1,308 rendering-enabled writes, **0 outside vblank** |

| Artifact | |
|---|---|
| **Celestina game ROM** | `1eba67a94b9a1a622756693b547f287ccf10efd5c246ce80ff1e58244148c8c1` |
| Engine demonstration ROM | `40f8d272fc1912fbbbb2b5b7589426eb5ec173fde89026b789115786302f1101` |
| Playtest package | `release-celestina-027r2/` — 41 files, all verifying |
| Preserved | the 027 and 027-R1 candidates and their packages, untouched |

**Nothing is integrated, tagged or published**, per §8.

## 8. One harness premise expired with the dissolve

`battle_drive_to_victory`'s inner loop broke on "the action is over" — which
027-R2 makes true **32 frames before the creature has finished going**,
because the dissolve runs with `act_stage` 0 and the reading hold expired. The
helper then asked for another turn, the scheduler was holding the enemy turn
for the dissolve, the battle concluded underneath it, and `wait_for_a_turn`
raised with `bt_phase` 0 — **which reads as a scheduler stall**. It settles on
the presentation too now, and checks the outcome *before* waiting rather than
after it.

Three stale checks were repointed rather than relaxed: two control anchors
against the restructured want and the renamed refusal arm, and
`test_defeat_is_tested_before_victory`, which read raw text and was tripped by
a comment that quotes `lda #CB_OUT_VICTORY` — the instruction order had not
changed at all.
