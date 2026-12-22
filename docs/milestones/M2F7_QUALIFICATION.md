# M2-F.7 — functional battle outcomes: qualification

Assignments 027-A through 027-F, and the 027-B architectural disposition.

**The fundamental combat loop closes.** A battle concludes by itself for the
first time: exploration → encounter → combat → victory, defeat or escape →
results → exploration.

---

## 1. The root cause, proven before anything was moved

027-B required the bank-5 entry hypothesis be proven before the terminal
evaluation was relocated into the presentation bank. **It was right to, and the
hypothesis is DISPROVEN.**

`tools/trace_defeat.py` captures a continuous instruction-level trace, counting
bank-4 and bank-5 execution by the PROGRAM COUNTER against the engine's own
mapper shadow — not by mapper writes, which would count `far_call`'s trampoline
rather than the callee.

| Frame | b4 | **b5** | phase | stage | act_stage | actor | outcome | alive |
|---|---|---|---|---|---|---|---|---|
| 0 | 902 | **35** | 5 ANIM | 5 | 7 PLAY | 6 | 0 | `00001111` |
| 47 | 400 | **113** | 2 MENU | 5 | 7 | 6 | 0 | `00001111` |
| **95** | 398 | **150** | 2 MENU | 5 | 0 | 255 | **2** | `00001111` |
| 96 | 875 | **96** | 6 EXIT | 0 | 0 | 255 | 2 | `00001111` |
| 108 | 0 | 0 | 6 | 0 | 0 | 255 | 2 | overlay reclaimed |
| 109 | 0 | 0 | **0** | 0 | 0 | 0 | — | exploration |

**Bank 5 is entered every frame throughout — 35 to 174 instructions, never
zero until the overlay is released.** Combat execution never stops. Had the
evaluation been moved into bank 4 on my reading, a working scheduler would have
been papered over.

**The scene exit is not unexplained.** It is 027-B's exit firing on a published
defeat: `cb_outcome` becomes 2 at frame 95, `bt_phase` becomes EXIT at 96.

**The slot layout is independently verified** against the `CB_F_ENEMY` bit the
engine itself stores, not against the mask's appearance: slots 0–3 at
`$04AA`–`$04AD` carry flags without it and slots 4–7 at `$04AE`–`$04B1` carry
it, so `00001111` is party-dead / enemies-alive.

### 1.1 What the trace decided

The publication happens at scheduler stage **ST_ACTIVE**, which never returns
to a round boundary while a side is exhausted. So:

* `do_retire` alone **cannot** detect a defeat — its seventh condition requires
  `CB_STAGE_SELECT`, and the scheduler never advances there.
* `do_init` and `do_select` hooks are **unreachable** in the wipe case. Both
  were implemented, measured, and **removed** — six bytes back.
* What publishes it is the **per-frame `sched_only` evaluation**, guarded by
  `act_stage == 0` so no action is in flight and no entry is mid-resolution.

That is the smallest architecturally correct solution: **one hook**. Gameplay
outcome authority stays in bank 5, no synthetic actor is selected and no extra
round is begun. `HostBattleOutcomes` asserts both halves — exactly one
scheduler hook, and the presentation bank forbidden from writing an outcome.

## 2. Resources

Against the ceilings the 027-B disposition states.

| Resource | Baseline | Now | Authorized | Remaining |
|---|---|---|---|---|
| Bank 4 | 4,056 | **4,197** | 4,200 | 3 |
| Bank 5 | 5,363 | **5,834** | 5,950 | 116 |
| Bank 6 | 4,049 | **4,098** | 4,200 | 102 |
| Combat overlay | 246 | **248** | 248 | **40 protected** |
| Bank 62 / 63 | 6,879 / 4,269 | **unchanged** | — | — |
| Permanent RAM | 1,628 | **unchanged** | — | — |

**Zero permanent RAM** — `ram_world.s` carries no new `.res`. The two overlay
bytes are `cb_reward_lo`/`cb_reward_hi`, a draw on the protected reserve, named
in 027-A's request and asserted at link time alongside the 248/40 ledger.

**Twenty-nine bytes were recovered rather than the request reopened** when the
escape restriction and the defeat correction arrived after the measurement: the
status accumulator moved into `Y`, the negative-sum arm became a signed add
whose carry is the underflow test, a third copy of the formation-index shift
became `cb_form_index`, the side walk uses its 4-alignment instead of a stored
limit, and a redundant `ldx` went.

**And bank 4's figure moved twice.** 027-C's first draft measured 4,129; the
corrected three-contributor want (§5a) cost 29 more, taking it to **4,158**
with 42 of the authorized 4,200 remaining. The 29 bytes buy the one thing the
first draft could not express — that the defeated, struck and attacking sets
are independent — and the alternative was a presentation defect, not a
saving.

## 3. The reward-result lifetime — 027-B §4

**The overlay reclamation is a real architectural boundary and it is now
measured.** The published reward read **16 inside the reading hold and 0 a
hundred and twenty frames later**: a concluded battle returns to exploration and
`load_scene` reclaims the combat model, after which those addresses are
attribute data.

Nothing extends the overlay's ownership into exploration and nothing assumes
its contents survive `load_scene`. Every oracle reads combat state **inside the
hold**, and `support.battle_drive_to_victory` returns there deliberately rather
than as a convenience. The `world-resolver` harness was restructured for the
same reason: it counted living enemies from `cb_flags` after the scene may
already have gone.

**Duplicate consumption is prevented by `cb_outcome` never being revised.** The
first non-zero value stands, so the reward and the persistent write-back hang
off that transition and need no latch — a latch being exactly where a second
fact could disagree with the first. `cb_initialize` zeroes the published total
with the other scene scalars, so a second battle cannot inherit the first's;
`EmulatedBattleLifecycle` drives two complete battles and requires the second's
reward be recalculated.

## 4. Qualification

### 4.1 Results

| Run | Result |
|---|---|
| Engine gate, complete inventory | **1,662 of 1,662, zero skips, inventory reconciled, artifacts unchanged** (027-R1; 1,649 at 027) |
| Engine host tier | **787 of 787** |
| Engine tool tier | **64 of 64** |
| Engine Mesen | **54 items, 3,669 checks, 0 failed** — attribution verified against `8718cc09…`, not assumed |
| Game regression | **91 of 91** |
| Game Mesen | **25 items, 2,489 checks, 0 failed** |
| Engine determinism | **IDENTICAL** on a complete second build — production `8718cc09…`, diagnostic `43336f4f…` |
| Game determinism | **IDENTICAL** on a complete second build |
| Water vblank margin | **109**, 1,308 rendering-enabled writes, **0 outside vblank** |
| Negative controls | **2 discriminating**, 1 unreachable with a measured reason |

Accepted artifacts:

| | |
|---|---|
| Celestina game ROM | `5e53fda762308319432d9317f69409abaec4d7f6b8114aa197fa354731352700` (027-R1); the 027 candidate `340c7a20…` is PRESERVED |
| Engine demonstration ROM | `8718cc09a6c1890ca5e75bc3e594464ef42714563066c8ee50d24ff169cad14d` (027-R1); the 027 candidate `f20fda04…` is PRESERVED |
| Playtest package | `release-celestina-027/` — **34 captures** attributed by the ROM hash each run recorded, 2 excluded as another ROM's, 0 unattributable; all 37 files verify against `SHA256SUMS.txt` |

**The game ROM is the Executive playtesting target** (025-E-R1); the engine
demonstration is an internal engineering and regression resource.

### 4.2 The mandatory list, 027-F

| Requirement | Evidence |
|---|---|
| All three outcome paths | `EmulatedBattleOutcomes` — victory, defeat, escape, each from the rendered nametable |
| Final-action and secondary-effect completion | the evaluation hangs off retirement, after `act_sec_done` clears; the victory oracle requires a damage line **before** the announcement and the announcement **last** |
| Enemy disappearance and background restoration | `test_a_defeated_enemys_artwork_is_gone_and_the_ground_restored`, plus the complement — a surviving neighbour keeps its artwork |
| Escape probability and RNG accounting | `HostBattleOutcomes` pins the arithmetic at the source; the runtime consumes **exactly one draw**, and a forbidden encounter consumes none because the restriction is read before the draw |
| Exactly-once reward | the authored sum, re-read across the hold, and `cb_outcome` never revised |
| Persistent HP, MP and status write-back | `test_the_surviving_party_is_written_back`; defeat writes nothing |
| Repeated entry and exploration restoration | `EmulatedBattleLifecycle` — two battles, and the player demonstrably moves again |
| Resonance, categories, command visibility | the engine gate and the game suites, unchanged |
| Celestina and Thorn Hare artwork | the game suites, with EN001-B's removal promise inverted |
| Resource, rendering and timing compliance | §2, and the water margin |
| Reproducible builds | §4.1 |

### 4.3 Negative controls

| Control | Verdict |
|---|---|
| `escapeshift` | **discriminating** — restores the logical shift, which turns a −5 difference into +125 and hands a cornered character a near-certain escape. The draw still happens, one RNG call is still consumed, the outcome is still written and the turn still consumed; only the ARITHMETIC can be asked, which is why the key names the host oracle |
| `defeatwriteback` | **discriminating on BOTH must-fail halves, after the host half was corrected.** The patch removes the BRANCH past the write-back and leaves the compare, and `test_a_defeat_writes_no_persistent_party_state` asserted only that `CB_OUT_DEFEAT` appeared before `jsr cb_export_party` -- so it passed on a build where every defeat persists a wiped party, and the control came back NOT PROVEN with its emulated half failing exactly as it should. That asymmetry is what pointed at the oracle rather than at the patch |
| `outcomeperentry` | **UNREACHABLE, with a measured reason.** Restoring the rejected per-entry placement changes nothing observable because the shipped drive is single-target: for a single-target kill the entry's completion and the action's coincide, so neither a value nor the announcement order moves. Measured twice — against the reward oracle and against the victory oracle's message sequence. `HostResonanceControlReachability.test_the_terminal_evaluation_is_still_per_action` is the sentry |

## 4-R1. F7-PRES-001 — THE DISAPPEARANCE PRECEDED THE ANIMATION THAT CAUSED IT

**The Executive's report was exact and the mechanism was already written down
in one of my own harness comments.** 027-C derives the defeated set from
`cb_flags` every frame, and `cb_flags` loses ALIVE inside `do_apply` — before
playback begins. So a lethally struck creature vanished at the instant its
damage was computed, and the attack animation, the damage figure and the
outcome line all played out against empty ground. While correcting a Mesen
item during 027 I wrote that "a defeated enemy is removed when `cb_flags`
loses ALIVE, during the apply — before `bt_hurt_tick` arms anything" and
treated it as a premise that had expired, rather than as the presentation
defect it describes.

### The correction: four terms, and no delay

| Term | When it contributes | What it is for |
|---|---|---|
| **permanence** `D & q_which` | once a casualty is already hidden | makes the removal permanent — and contributes **nothing** while the creature is still on screen |
| **the damage reaction** `bt_ehit` | the hide window, gated on `anm_kind == 1` | what actually blanks a casualty, so the disappearance and the feedback are **the same event** |
| **the catch-up** `D` | no playback, no reaction pending | a death no reaction carries — a poisoned enemy expiring at a round boundary |
| **the attack cadence** | unchanged | — |

**Not one delay was added.** Every boundary is an event the presentation
already publishes, which is what §4 of the delegation requires. The reaction's
expiry now narrows `q_which` to the casualties instead of clearing it, because
the permanence term reads that byte.

### A second route to the same symptom, found by the rendered-frame evidence

**`bt_hurt_tick` decrements `anm_timer` only while `anm_kind` is 1, so
RELEASING a reaction leaves the countdown FROZEN** — the same property
F5-PRES-002 records of a reaction armed too early. A frozen value of 9 or more
then satisfied the hide-window test on a LATER action and the struck set was
blanked during playback. Measured on the battlefield's own tiles: **fourteen
cells replaced at playback frame 3, with `anm_kind` 0, `bt_timer` 45 and a
party member acting** — indistinguishable from the primary defect, and only
the independent emulator's run reached it, because it arrives through a
formation recomposition that no fresh-battle fixture performs. The term is
gated on the latch now, for the same reason `bt_hurt_tick` gates its own
expiry on it.

### Acceptance criteria

| ID | Evidence |
|---|---|
| DP01 | `test_a_lethally_struck_enemy_is_visible_for_the_whole_animation` — every frame of the first contiguous playback run, plus `removal-after-playback` on rendered frames |
| DP02 | the same two, asserting the first absent frame carries `anm_kind == 1`; measured **frame 50, animation ended** |
| DP03 | `test_a_group_attack_distinguishes_casualties_from_survivors` — one group attack, casualties blanked and held, survivors composited at the end |
| DP04 | `test_a_casualty_never_comes_back_and_a_survivor_does`, every frame from the removal to the end of the window |
| DP05 | the complement in the same test, and `EmulatedEnemyArtwork`'s cadence counts, unchanged |
| DP06 | `test_victory_is_announced_after_the_last_creature_has_gone` — the rendered message line against the rendered cells in one log |
| DP07 | `test_no_cell_ever_holds_an_unexpected_tile` and `test_nothing_outside_the_enemies_own_cells_is_ever_written`, both inherited and both passing |
| DP08 | no timing constant and no combat arithmetic was touched; bank 4 **4,197 of 4,200**, every other resource unmoved |

### The negative control is the sharpest in this milestone

`break_enemy_early_removal.py` restores the unconditional want. Measured with
it applied: **`EmulatedEnemyArtwork`'s eighteen per-cell oracles ALL PASS** —
every cell holds the right tile in the right place and nothing is written
outside a creature's own range, because the removal is correct in every
respect except WHEN — while `EmulatedEnemyRemovalSequence` fails 2 of 13.
Verdict **DISCRIMINATING**.

## 4a. THE DEFEAT ANNOUNCEMENT COLLIDED WITH AN EXISTING MESSAGE, AND THE ORACLE SAID SO IN ITS OWN COMMENT

**`DEFEATED` was already taken.** 023-D.1a emits it on the message line at the
reading hold's midpoint whenever the struck TARGET is dead, and 027-E's first
draft announced a party wipe with the same word -- the same row, inside the
same hold, meaning two unrelated things.

The defeat oracle asserted that `DEFEATED` appeared among the lines seen, and
**a party wipe is reached by enemy attacks that each kill a member**, so every
one of them puts that word on the line on its way past: the assertion would
have passed on a build whose outcome announcement never appeared at all. The
test's own comment records having seen `cb_outcome` 0 "with `DEFEATED` on the
line" during development and reading it as a broken defeat path -- the
ambiguity was visible in the evidence before it was recognised.

The authored line is **`PARTY DOWN`**, which only `cb_conclude` emits. **Two
bytes of bank 6**, which took it to 4,098.

### 4b. And renaming it found that A DEFEAT WAS NEVER ANNOUNCED AT ALL

**The rename was meant to remove an ambiguity and it exposed a defect
underneath it.** `cb_conclude` opened with `cmp #CB_OUT_DEFEAT / beq done`,
which is correct about the write-back — 027-D retains the final state rather
than writing a wiped party back — and also skipped `clear_msg_line`,
`put_label` and the reading hold. So:

* **the `a_defeat` arm was dead code**, present and unreachable;
* a defeat published its outcome, left the scene, and **never put a line on
  the screen**;
* and it took no reading hold, so the exit fired on the next frame.

**Every other assertion passed throughout** — the outcome was `CB_OUT_DEFEAT`,
nothing was written back, the reward was zero, the scene returned and the
player walked. The only oracle that could have seen it asked for `DEFEATED`,
which the enemy attacks doing the wiping put on the line themselves. The fix
is one branch target, `beq announce`, at **zero bytes**.

**A draft of the corrected oracle then went too far** and additionally
forbade the bare `DEFEATED` from appearing at all, which fails a correct
build: a wipe cannot happen without members being killed. The discrimination
belongs in requiring the line only the conclusion can produce, not in denying
one something else legitimately produces — and the test now requires BOTH, so
it also fails if the drive never actually wiped the party.

## 5a. THE 027-C REGRESSION, AND WHAT THE COMPLETE GATE FOUND THAT EVERY TARGETED RUN DID NOT

**Three sets, treated as alternatives, cost the acting enemy its entire attack
cadence — and nine targeted suites passed on it.** The first draft of
`bt_enemy_want` ORed the defeated mask into the struck one and branched to the
attack cadence only when the result was empty. So:

* one defeated creature suppressed **every** later attack pulse, because the
  wanted set was never empty again for the rest of the battle;
* a struck SURVIVOR inside the reaction's visible tail was never restored,
  because "nothing to hide" and "restore now" had become one answer.

Measured on the patched build: the acting enemy showed **0 absences** during
its attack, where §4's cadence is three; and a struck enemy's cells read `B`
where `C` was required. **Neither symptom is visible to a state oracle** — the
flags, the timers, the phase and the queue were all correct throughout, and
the only thing wrong was which cells held which tile.

The correction makes the three contributors independent and ORs them:

1. the **defeated** set, every frame, for ever — derived from `cb_flags`;
2. the **struck** set, while the reaction's hide window is open;
3. the **acting** enemy, on the absent half of its attack pulse.

The cadence moved into `bt_attack_absent` so it is reached on every frame
rather than only when nothing else wants hiding, and the painter's restore arm
now takes the complement **against the wanted set** rather than against
emptiness — which is what stops a defeated enemy reappearing the instant an
attack pulse ends. Repainting `q_which`'s lowest member, which the inherited
code did, would have put the battle's first casualty back on screen.

### 5b. Four premises expired with 027-C, and the COMPLETE gate is what found them

Each failed looking like an engine defect, and each was a statement that was
true only while nothing erased a dead combatant or ended a battle by itself.

| What failed | Why it was right before, and what it says now |
|---|---|
| `EmulatedEnemyArtwork`, three oracles | "every enemy that is not this cadence's subject stays composited" was complete while nothing removed one. They read the defeated set from `cb_flags` now — the same distinction `bt_enemy_dead` makes in the runtime — so a SURVIVOR must return and a DEFEATED one must not, which is **stricter** than the original and not an exemption |
| `EmulatedOverlayBattleSideWrites` and `EmulatedOverlayOwnershipWindow`, five oracles | the probe writes an arbitrary pattern over all 288 overlay bytes, and since 027-B one of them — `cb_outcome` — **ends the battle**. Measured: `bt_phase` 6 after three probe frames, and **126 of 284 bytes holding reclaimed EXPLORATION state** rather than the pattern, which reads as "the overlay was never written" and was actually "the battle was over". `ovp_tick` releases that one byte after its read pass, so 021-B §5's "all 288 written and read back" stays literally true; the alternative was a fixture-only conditional inside the production scene lifecycle, which is a worse thing to own |
| `EmulatedResolverHold` | the M2-F.3 **exhaustion hold** — correct while victory did not exist, when the honest claim was that a wiped side left the battle idling quietly. Inverted: the same drive must now reach `CB_OUT_VICTORY` and leave the scene, and the no-actor check is retained **up to the publication** |
| `EmulatedCombatEnvironmentPreservation` | it seeded all 248 model bytes with `(i * 7 + 3)`, which is non-zero at `cb_outcome` — so the gesture compared a reclaimed overlay against a battle-owned one and reported most of the model as altered. That byte is seeded to the value every entry establishes; the other 247 keep their arbitrary pattern |

**The gate found all of them and every targeted run was green**, which is the
026-H lesson repeating: a complete inventory is not a slower version of a
targeted one.

## 5. Expired promises, each of which failed as designed

Four tests promised to fail the day this milestone arrived, and all four kept
the promise.

1. **`test_cb_outcome_is_still_not_written`** said a second write site "would be
   a mechanic recording an outcome" — which is exactly what 027 authorises. It
   now requires two sites with `cb_conclude` as the producer.
2. **EN001-B's `..._artwork_is_restored_not_left_blanked`** asserted the
   opposite of 027-C's correction. It now requires the artwork gone **and still
   gone ninety frames later**, which a merely transient blank would fail.
3. **`world-resolver`'s exhaustion hold** required no actor published for 180
   frames with every enemy dead — the diagnostic behaviour M2-F.7 ends.
   Measured: 180 of 180, from a reclaimed overlay.
4. **Two inherited controls** went stale against the `bt_enemy_want` widening
   and the FLEE comment; the anchor class caught both within seconds and both
   are stricter now.

## 6. Defects found in my own work, every one by driving it

* **`commit` returns no success carry** — it ends on `and #<~AF_PER_ENTRY` — so
  `bcc rej` sent every escape to the rejection arm, publishing `NO TARGET` with
  zero RNG draws. That reads as a targeting defect. Same class as
  `bt_cmd_block`'s shared exit.
* **The victory announcement was in `cb_outcome_msg`**, which runs when playback
  releases and again at the hold's midpoint — and `cb_outcome` is written at the
  hold's END. The line came out **empty** with the outcome and reward both
  correct.
* **`cb_initialize` did not zero the reward**, so a second battle would publish
  the first's total.
* **The three-contributor want was my own regression and the GATE caught it**,
  not a review and not a targeted suite — §5a. Treating the defeated, struck
  and attacking sets as alternatives is the plausible reading of the inherited
  code, costs one branch, and silently removes an approved animation cadence.
* **`cb_side_alive`'s first draft copied the LIVE-and-ALIVE test** and had
  already lost the `CB_F_FLED` arm, so an escaped combatant would have counted
  toward its own side's survival. Eighth second-copy in this project; it is
  built on the exported `participates` now.

And five oracle defects, each of which made a working engine look broken: the
party killed the enemies instead of dying; a re-heal wrote only the low HP byte
so a member above 255 HP never died; the re-heal kept the party alive
indefinitely; `cb_outcome` was read after the scene left; and an attack that
missed was treated as a failure to defeat.
