# M2-F.7 — 027-A: consolidated architecture and feasibility

Assignment 027-A. The six areas assessed, **measured on a linked artifact**
rather than estimated, and one consolidated resource request.

Baseline reconciled against §2 before a byte was written: bank 4 4,056, bank 5
5,363, bank 6 4,049, bank 63 4,269, overlay 246/288, committed RAM 1,628.
Branched from `m2f6-complete`; `M2F7_HANDOFF.md` reconciled.

---

## 1. The consolidated resource request

| Resource | Baseline | Measured | Request |
|---|---|---|---|
| **Bank 4** (BANK04) | 4,056 | **4,129** | **+73** |
| **Bank 5** (BANK05) | 5,363 | **5,843** | **+480** |
| Bank 6 (BTRES) | 4,049 | **4,092** | **none** — inside the ratified 4,100 |
| Combat overlay | 246 | **248** | **+2 of the 42 protected reserve** |
| Bank 62 | 6,879 | **6,879** | none |
| Bank 63 | 4,269 | **4,269** | none |
| Permanent RAM | 1,628 | **1,628** | none |
| CHR / palette | — | unchanged | none |

**The request is bank 4 +73, bank 5 +480, and two bytes of the overlay's
protected reserve. Nothing else.** No fixed-bank growth and no permanent RAM
growth, which 027-A forbids: `git diff` on `ram_world.s` contains **zero `.res`
changes**, and banks 62 and 63 are byte-for-byte their baseline.

**Bank 6 finishes at 4,092 of 4,100 — eight bytes.** That is the figure to
watch: 027-E's presentation work and any further authored content must fit
inside it or come with its own request.

### 1.1 Where the 480 bytes of bank 5 go

| Component | Bytes |
|---|---|
| Outcome detection — `cb_side_alive`, `cb_terminal`, the `do_retire` call | 64 |
| Escape — the formula, the fastest-enemy scan, the draw, the `k_flee` arm | 157 |
| Reward and persistent write-back — `cb_export_party`, `cb_status_export`, `cb_reward` | 175 |
| `cb_conclude` — the single conclusion point | 21 |
| Outcome announcement in `cb_outcome_msg` | 63 |

Bank 4's 73 is the FLEE request publication (21), the defeated-enemy removal
and `bt_enemy_dead` (35), and the outcome-driven exit (17).

## 2. What the measurement demonstrates

Not just that it links — that it **works**, driven in the emulator:

| Path | Observed |
|---|---|
| Victory | `cb_outcome` = 1 after ten driven turns on the four-GRUB formation |
| Reward | **16** — four GRUBs at the authored 4 XP each, summed and published |
| Exit | `bt_phase` reached **6 (EXIT)** after the reading hold, with no gesture |
| Write-back | `pty_hp_lo` carries the surviving figures |
| Escape | `cb_outcome` = 3, **exactly one RNG draw** |
| Failed escape | the turn is consumed and combat continues |

## 3. The architecture, area by area

### 3.1 Outcome detection — `do_retire` is the one evaluation point

Retirement is the single event that ends every action, armed or not, and it
runs **after `act_sec_done` clears** — so every secondary effect has resolved.
Evaluating inside `do_apply` would fire per ENTRY: a group attack that defeats
the last two enemies would conclude the battle twice, the first conclusion
landing before the second enemy had taken its damage.

**Defeat is tested before victory**, which is how the binding specification's
precedence is expressed — the ORDER is the precedence, and ranking the
constants numerically would put the same fact in two places.

**`cb_outcome` is never revised once written.** That single property is what
makes "exactly once" free for the reward and the write-back: they hang off the
transition and need no latch, and a latch is precisely where a second fact
could disagree with the first.

### 3.2 `participates` is the ONE liveness predicate — and my first draft copied it

`cb_side_alive`'s first version re-derived the LIVE-and-ALIVE test inline. It
was a second copy within minutes of being written, and it had **already lost
the `CB_F_FLED` arm** — so an escaped combatant would have counted toward its
own side's survival. Eighth instance of that shape in this project; the first
seven each cost a defect. `participates` is now exported and this is built on
it.

### 3.3 Escape — FLEE becomes a resolved action

That is the whole design. FLEE was a message and an animation; handling the
roll in bank 4 would have meant inventing a turn-consumption path beside the
one `commit` and `do_retire` already run. Publishing a request instead gives
the **failure case the entire existing lifecycle for free** — the turn is
consumed, the round advances, the enemies act — and keeps every `cb_*` write in
bank 5, which the addendum requires.

The approved formula, implemented as specified:

```
P = clamp(5, 90, 50 + floor((AGI_a - AGI_e) / 2) + floor(LCK_a / 8))
```

**The middle term is signed and the shift must be arithmetic.** `lsr` would
shift a zero into bit 7, turning −4 into +126 and handing a cornered character a
near-certain escape; `cmp #$80 / ror a` copies the sign in first, which floors
toward negative infinity and so agrees with the `floor` convention every other
authored figure uses. The negative sum is handled by subtracting the magnitude,
because `50 + (−60)` as an unsigned byte is 246 and only the carry distinguishes
it from the true −10.

`AGI_e` is the fastest **living** enemy, by scan — not a cached maximum, for the
reason `party_count` is a routine.

### 3.4 Defeated-enemy disappearance — the final reaction IS the disappearance

**This is the cheapest finding in the package.** A struck enemy is already
blanked for its damage reaction's duration; a defeated one is in both the
struck set and a derived defeated set, so it blanks on the same frame and is
simply **never restored**. No second lifecycle, no removal queue, no new state —
and the set is derived from `cb_flags` every frame, so a stale mask is
unrepresentable and a revival puts the artwork back for free.

**No attribute write is needed.** `validate_battle` already refuses an enemy
unless every quadrant it covers is its own palette in every environment, so
blanking back to the battlefield's own tiles restores the correct appearance
with the attribute table untouched. "Restore the underlying tiles and
attributes" is therefore tiles-only, by construction.

Requirement 5 — *prevent the defeated combatant from acting or being selected* —
**is already met by existing code**: `schedulable` tests ALIVE and
`bt_target_ok` settles off a dead enemy. Nothing was added for it.

The queue cost is the painter's existing one, unchanged: 23–26 bytes to blank a
GRUB and 111–134 for a COLOSSUS, which is why a large creature's paint already
resumes across frames. The 84-byte budget and the attack-before-damage ordering
are untouched.

### 3.5 Rewards and persistent write-back — the interface already exists

**`PF_STATUS = 14` and `pty_status` were already declared**, M2-C having
reserved the array with "bit meanings TBD", and `party_put` already routes to
it. So the persistent status export costs **no RAM and no bank-63 bytes** —
only call sites. `party_put` is in the fixed bank, so bank 5 reaches it with an
ordinary `jsr`.

Only **Poison and Blind** cross the boundary, as PRESENCE rather than duration:
a remaining count is a property of the battle that produced it, and carrying one
would need a decrement in exploration that no system owns.

**Defeat writes nothing back, deliberately.** 027-D requires the defeated-party
outcome and final combat state be retained for the future defeat handler rather
than reconciled by a policy this milestone would have to invent — and writing a
wiped party's zero HP into `pty_hp` would be exactly such a policy, an
unrecoverable one, because nothing heals.

The reward is **resource-defined**: `bt_edef_xp`, one byte per enemy definition
in bank 6, authored as `experience` in `battle.json` and validated by the same
loop and bounds as every other combat statistic. The total is published 16-bit
in `cb_reward_lo`/`cb_reward_hi` — the two overlay bytes this request draws —
because four large rewards exceed a byte. **Nothing accumulates it into a
character**: M3 owns that boundary and it is preserved.

### 3.6 Outcome presentation and exploration restoration

`battle_restore` already rebuilds the arrival record and restores exploration
banking; what was missing was **anything but START reaching it**. Testing
`cb_outcome` beside the START test keeps **one exit site** rather than giving
the natural conclusion a second path that could diverge.

The announcements are bank-6 literals published by bank 5 through `put_label` —
`bt_msg_reso`'s precedent, and for the same reason. A terminal outcome is tested
**before** the action's own line, because the action that concluded the battle
has a perfectly good line of its own and showing `HIT 47` would end the fight
with no statement that it had ended.

## 4. Open items for 027-B to 027-F

Stated now rather than discovered later.

1. **The victory line was empty at the sample.** `cb_outcome` and the reward
   were correct and `bt_phase` reached EXIT, but the message line read `''`
   when sampled after the hold. 027-E must verify the announcement **on the
   rendered nametable**, not from state — the `BT_F_CURSOR` lesson.
2. **A first FLEE attempt read `NO TARGET` with zero draws.** The second
   succeeded. The refusal came from bank 4's targeting, not the resolver, and
   027-B must establish exactly which press sequence reaches the roll.
3. **Bank 6 has eight bytes left.**
4. **Escape has no resource-defined restriction yet.** 027-B requires
   designated encounters be unescapable; the natural home is a per-formation
   flag in bank 6, which the eight remaining bytes can hold.
5. **The disappearance is a flicker-out, not a reaction-then-vanish.** It falls
   out of reusing the reaction's blank and costs almost nothing; whether the
   Executive wants a distinct removal beat is a presentation question.
6. `cb_initialize` must zero `cb_reward_lo/hi` with the other scene scalars —
   not yet wired, and a stale reward would be published by the next battle.

## 5. What this package did NOT do

No qualification, no negative controls, no game build, no Mesen run, no
regression gate. 027-B through 027-F are conditionally authorised **following
resource feasibility acceptance**, and this is the request.

The working tree carries the measured implementation so the figures can be
re-derived; **nothing is integrated, no accepted artifact is modified, and the
production ROMs are not shipped from it.**
