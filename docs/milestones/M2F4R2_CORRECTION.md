# 024-E-R2 — Combat presentation, turn ownership and visual feedback

**Status: implementation complete, qualification in progress.**
Nothing is merged, tagged or published.

This revision answers the Executive's five observations on the 024-E-R1
candidate. It changed **no mechanic**: initiative, accuracy, damage, status
and the resolver are untouched, and the locked timing values — 48-frame
playback, 32-pixel reach, 16-frame idle, 20-frame hurt, 48-frame reading
hold, 0-pixel DEFEND — are unchanged.

---

## 1. What was wrong, and what each finding turned out to be

| # | Observation | Diagnosis | Class |
|---|---|---|---|
| A1 | `CHOOSE A COMMAND` appears when nobody can choose | the prompt was published at the reading hold's **expiry**, which happens after every action including an enemy's, and nothing ever cleared the line | defect |
| A2 | a party member's name stays highlighted when it is not acting | `bt_highlight_on` tested the **phase**, which is true from MENU through ANIM — before any actor is published, through every enemy turn and through all playback | defect |
| B | an enemy's attack has no animation at all | never implemented | gap |
| C1 | the party's damage reaction is not noticeable | the 20-frame hurt pose differs from an idle by a posture change inside one 16×24 frame, shown while the player is watching the enemy side | presentation |
| C2 | an enemy shows no damage reaction | `bt_ehit` was written in three places and **read nowhere**; M2-D deferred it here | gap |

Two further defects were found **by this revision's own measurements** and are
recorded below with the same weight: one introduced by A2 (§5), and one in the
enemy-reaction lifecycle that suppressed the attack cadence entirely (§6).

---

## 2. A1 — the prompt follows ownership

The publication is gated on `bt_highlight_on`, which is now the scheduler's
verdict rather than the phase, and the line is **cleared** when the verdict is
false. The prompt is published at the one edge where a party actor newly owns
a turn, in `cb_sync_actor`.

> Measured: **0 frames** showing the prompt without interactive party
> ownership, against a build on which it persisted through initiative
> generation, actor selection and the following enemy's whole turn.

## 3. A2 — the highlight follows ownership, in two parts

`bt_highlight_on` now requires: scheduler stage ACTIVE, a **party** actor
published in `act_actor`, no action in flight (`act_stage` IDLE) and an
interactive phase (MENU, SUBMENU or TARGET).

That alone was not enough, and the measurement said so. **The names are
background tiles**, so a highlight drawn during a party member's turn
persisted until something redrew them — **317 frames still highlighted** after
the predicate was correct. `cb_sync_actor` now clears `bt_actor` to `CB_EMPTY`
when ownership is lost, the value `bt_load` already writes at battle entry for
the same reason, and asks for **one** redraw rather than one per frame.

> Measured after both: highlighted without ownership in runs of **exactly two
> frames**, 15 transitions, none longer.

**AND TWO FRAMES WAS NOT THE FLOOR — ONE OF THEM WAS MY OWN ORDERING.** I
reported the two frames as the vblank floor for background tiles and the gate
disagreed: `test_the_highlight_in_the_nametable_follows_the_scheduled_actor`
allows the one-frame queue lag and no more. `bt_begin_anim` dirties the menu
column on the same frame `cb_sync_actor` clears the highlight, and
`bt_update`'s chain serviced the menu first — so the names waited a frame and
the stale highlight survived two. **The names now go first**, at zero bytes.

Both orders cost exactly one frame of one indicator. A name highlighted on a
member who is not acting is a **wrong** statement; the menu cursor lingering
one extra frame at the start of playback is a **late** one. Wrong is worse
than late — and the residual is now the genuine one-frame queue lag.

**The R1 target highlight is withdrawn.** A2 forbids highlighting a party
member during an enemy attack as a substitute for an impact animation, which
is precisely what R1 did; C1 supplies the reaction it was standing in for.

## 4. C1 — the party impact flicker

The reacting member's six sprites are withheld for alternate pairs of frames
across the existing 20-frame reaction. Something appearing and disappearing
reads wherever the player is looking; a posture change inside one frame does
not.

> Measured: six sprites alternating two frames on, two off, five times across
> the reaction — 444 drawn, 120 withheld — with the reaction's **length
> unchanged** as §8 requires. The approved artwork still draws on the frames
> it is present.

`anm_stage` and `anm_timer` already carry the state; bit 1 of the countdown is
the phase. **Zero new state.**

---

## 5. B and C2 — the enemy's own artwork animates

### 5.1 Two mechanisms were rejected on measurement, not on taste

* **An attribute tint of the enemy's own quadrants** costs 5 queue bytes per
  attribute byte, and `validate_battle` already guarantees every quadrant an
  enemy covers is its own palette. It is still wrong: a composited enemy's
  **transparent pixels are the battlefield's own**, and they index the same
  four entries — so recolouring the quadrant recolours the terrain inside the
  creature's bounding box. That is 020-D's visible rectangle, which the
  Executive rejected once already.
* **A CHR bank swap cannot be per-instance.** Composited patterns are deduped
  by resulting pattern, so the four GRUBs of formation 0 share theirs and a
  flashed bank would flash all four.

What is left is writing the enemy's own cells.

### 5.2 The measured cost, and why the paint resumes

Per enemy instance, against the 84-byte production budget:

| enemy | cells | blank | repaint |
|---|---|---|---|
| GRUB | 14 | 23–26 | 30 |
| CRAWLER | 31 | 48 | 55 |
| WARDEN | 56 | 68 | **92** |
| COLOSSUS | 90 | **111** | **134** |

GRUB and CRAWLER paint in one frame. The WARDEN and the COLOSSUS do not, so
the paint **resumes across frames** — which is what `anm_epos` is for. Both are
**single-enemy formations**, so a partially painted frame cannot disturb a
neighbour by construction.

> Measured on the COLOSSUS: exactly **two mid-paint frames per event**, one at
> each edge of the blink, **0 unexpected cells** and **0 residue** across 40
> events. On the WARDEN's attack, 6 mid-paint frames across its three pulses.

### 5.3 The two cadences

Both are derived from countdowns that already exist, so there is no schedule
to keep in step with anything and **no new timing state**.

| event | cadence | measured |
|---|---|---|
| enemy attack | bit 2 of `bt_timer`, upper half of the playback | **3 absences**, 11 frames absent of a 47-frame playback |
| damage reaction | `anm_timer` above `BT_HURT_HIDE` | **1 absence**, 12 frames |
| enemy DEFEND | none | **0 absences**, 8 observed |

Three fast pulses against one long absence is what makes §4's
"distinguishable from its attacking animation" a measurement. **DEFEND is not
an offensive action and does not animate**: the honest distinction is that
nothing strikes, and a third rhythm would read as an attack that did nothing.

### 5.4 The invariants

> Across formations 0, 1, 2 and 3: **other enemies changed 0 times**,
> **0 unexpected cells**, **0 residue** after any event, `wtext_refused` 0 and
> `str_overflow` 0.

`bt_enemy_tick` runs only on a frame whose `ppubuf_len` is still zero, so a
66-byte menu column or an 84-byte panel refresh can never lose a whole-command
refusal to the paint. The text has absolute priority and a deferred paint
costs one frame.

---

## 6. Two defects this revision's own measurement found

### 6.1 A2 made `bt_actor` oscillate every frame of every playback

With the actor edge tested before the phase, a party actor owning the turn
during ANIM wrote `bt_actor` and dirtied the names, then fell through to
`refuse`, where `clear_highlight` wrote `CB_EMPTY` and dirtied them **again**.

> Measured on the uncorrected build: the NMI was asked for **84 bytes on 47
> consecutive frames**, and four of the status panel's eight fields were
> **refused WHOLE** at the outcome publication — **19 refusals in 900 frames**,
> in five bursts. The panel silently keeps stale figures, which is the defect
> 024-E-R1 corrected arriving through a different door. The highlight itself
> flickered for the whole playback.

Testing the phase first makes the non-interactive phases take the `refuse` arm
**once**. After the correction: `wtext_refused` **0**, and the peak queue
distribution over 400 frames is `{0: 371, 5: 3, 10: 4, 22: 1, 25: 4, 30: 6,
66: 4, 84: 4}`.

**I first attributed those 19 refusals to a pre-existing defect** because
disabling `bt_enemy_tick` alone did not change the count — which left A2 in
place. The attribution was wrong and the correction is recorded rather than
smoothed over.

### 6.2 `bt_actor` had acquired a second meaning and three readers read the old one

A2 made `bt_actor` mean "which **name** is highlighted", and §4.6 requires
every selection indicator to disappear during playback. Three consumers were
still reading it as "which member is **acting**":

* the pose sequencer (`ldx bt_actor`), and
* the compositor's displacement (`cpx bt_actor`) —

> Measured: the acting member held **one pose for the whole animation** and
> never advanced. Both now read `act_actor`, the combatant the resolver is
> resolving for, which the guard above them has already proved is a party
> slot — so the redundant range test goes with it and **four bytes come back**.

* and `cb_sync_actor` took the **menu column** redraw away with A1 and put
  nothing back, so after an action the command column kept the cursor-less
  form `bt_begin_anim` draws for §4.6 and **the cursor never returned**.
  `bt_menu_dirty` is requested at the publication edge; three requests in one
  frame cost nothing, because `bt_update`'s chain services at most one.

### 6.3 A stale `bt_ehit` suppressed the attack cadence entirely

`bt_hurt_tick` runs from `bt_anim_tick`'s **non-ANIM** arm, so a reaction armed
while damage applies is expired during the **reading hold** — after the
animation completion has already cleared `bt_ehit` once. The byte then kept
naming the struck enemy until the end of the **next** animation, which is the
enemy's own turn.

> Measured: an enemy attack with `bt_ehit` reading 0 for all 48 frames of its
> playback and **zero absences**. The reaction's own expiry is now the owner
> of the release; the completion's clear is retained, because it covers a
> reaction the action's end interrupts.

---

## 7. Resources

| resource | before | after | authorisation |
|---|---|---|---|
| bank 4 (BANK04) | 3,143 | **3,567** of 8,192 | ~3,330 granted, ~3,420 estimated — **147 over** |
| bank 5 (BANK05) | 3,060 | 3,069 | not constrained |
| bank 6 (BTRES) | 3,408 | 3,435 | **+32 granted, +27 taken** |
| bank 63 | 4,269 | 4,269 | unchanged |
| permanent RAM | — | **zero new** | draw 105 of 124, surplus 13, verdict HELD |
| battle overlay | 235 of 288 | **238**, 50 spare | 3 of the 53 spare, this document is the ledger |
| CHR | — | unchanged | — |

**Bank 4 exceeds the figure the consolidated request estimated, and that is
stated rather than absorbed.** The estimate of ~200 bytes for the enemy
animation was made before the painter was written; it is 348, of which the
resumable walk and the two source paths are most.

**31 bytes were recovered first, as §6 requires, and 19 of them because a HOST
TEST CAUGHT A SECOND COPY WITHIN A SECOND OF BEING WRITTEN.** The first draft
of `bt_cell_addr` wrote the `row * 32` shift chain out again — and
`bt_row_addr` already had it, differing only in whether the row arrives in A
or in `tmp7`, which is a calling convention and not a second algorithm. Both
now defer to it. `bt_formation` also carried the arithmetic inline and now
shares the same helper; a further 4 came back with the redundant range test in
§6.2. Bank 4 is switchable and physically holds 8,192, so **4,625 bytes remain
unused**; the overage is an **authorisation question, not a capacity one**, and
it needs Headquarters' ratification.

### The overlay ledger

`anm_epos` (2 bytes, `cbv_base + 235`) and `anm_eleft` (1 byte, `+ 237`) are
`=` aliases like every other `cbv_*` field. `ram_world.s` asserts their
adjacency and that `anm_eleft` is the model's last byte;
`HostCombatOverlayLedger` re-derives the same ledger from the map, asserts no
two fields share a byte and that the 238 are covered with **no gap**;
`cb_initialize` establishes all three. `anm_shake` **left the zeroed group**:
it now names the one enemy whose tiles are blanked, so zero would mean
"enemy 0 is hidden" and the first frame of a battle would repaint a creature
nothing had erased — the `bt_mark` sentinel hazard for the third time.

---

## 8. Negative controls

Five controls, all registered in `tools/run_m2f4_controls.py` and all
anchor-checked from the gate by `HostPythonDriverControlAnchors`. A sixth is
**retired with a measured reason**.

| key | patch | what it proves |
|---|---|---|
| `enemypaintall` | the animation paints the whole formation | stands for both rejected mechanisms: the observable is a neighbour changing, from a plausible implementation of the chosen one |
| `enemynorestore` | a blanked enemy is never repainted | the disappearance still happens, so every "did the artwork leave" oracle passes; only the residue test sees it |
| `enemywalker` | the paint walker's offset is clobbered | **every state variable still transitions correctly**, and so does every enemy's own artwork — see below |
| `enemydefend` | DEFEND pulses like an attack | the §4 distinction, which needs a presentation oracle |
| `enemyoscillate` | `bt_actor` oscillates during playback | **every ownership oracle passes on it**; the queue is what breaks |

### Three reported NOT PROVEN, and each was diagnosed before any oracle was touched

**`enemywalker` FOUND AN ORACLE GAP, WHICH IS WHAT A CONTROL IS FOR.** It
restores the scratch collision measurement actually found during
implementation — the offset held in `tmp6`/`tmp7`, destroyed by
`bt_scene_index`'s `env * BT_FORM_COUNT` product — and both of its original
keys **passed completely**. Measured on the patched build:

> **0 cells changed inside the enemies and 8 changed outside them**, on a
> +33-stride diagonal.

A painter that writes to the wrong *place* leaves every enemy's own cells
untouched and therefore perfectly correct, so a per-enemy-cell oracle is blind
to it by construction.
`test_nothing_outside_the_enemies_own_cells_is_ever_written` is the
complement — across the whole 32×18 battlefield, the only tiles that ever
change are tiles some enemy owns — and it asserts the inside count is
**non-zero** too, so it cannot pass on a build whose animation does nothing.
The control now also names the disappearance test, which fails because the
enemy never blanks at all.

**`enemynorestore` WAS STALE AGAINST A LATER FIX IN THIS SAME REVISION.** Its
first version removed `bt_enemy_want`'s reaction-tail test — and §6.3 then
made the reaction's expiry release `bt_ehit`, so the want falls through to the
attack arm, returns NONE anyway, and the enemy is repainted. Found by running
it; retargeted at the restore arm itself.

**`enemypaintfirst` IS RETIRED, AND THE REASON IS MEASURED.** The patch moves
the paint ahead of every text writer and removes both empty-frame gates, so a
30-byte paint should push a 66- or 84-byte text command past the budget and
`stream_queue_bytes` should refuse it whole.

> Measured on the patched build across **10 enemy-animation events**:
> `wtext_refused` **0**, `str_overflow` **0**, and the cadences identical to
> the shipped build's.

The contention is not reachable: a dirty bit raised by `bt_hurt_tick` or
`cb_sync_actor` — both of which run *after* the chain — is serviced on the
following frame, and the paint's transitions land elsewhere. **The gate is
retained as defence in depth with that reason recorded**, and the
queue-contention class is covered by `enemyoscillate`, which does
discriminate: 19 refusals in 900 frames with four panel fields refused whole.
A control that quietly vanished from the driver would be indistinguishable
from one nobody noticed was stale, so it is in the `RETIRED` table with its
measurement.

---

## 9. Tests

New: `EmulatedEnemyArtwork` in `tests/test_emulated_enemy_ai.py`, seven tests.
`support.battle_scene_tables()` and `support.battle_enemy_states()` are the
**one** definition of the scene tables and the per-enemy classifier;
`tools/measure_enemy_animation.py` imports them rather than carrying a second
copy, because the range arithmetic is the piece a wrong answer would make
invisible — a wrong first cell still classifies every tile it looks at as
plausible.

Four inherited tests changed, each for a behaviour change this revision makes
deliberately, none loosened:

* `test_a_steady_battle_frame_queues_nothing` — the panel refresh has been
  **84 bytes since 024-E-R1**, not 48; the figure is now **derived** from
  `BT_PANEL_NAME_MAX` and `BT_PANEL_DIGITS` rather than retyped, and the
  assertion stays an exact membership test rather than becoming a bound.
* `test_every_party_size_composes_the_right_sprite_count` — waits for
  `anm_kind` to clear, because C1 legitimately withholds a member's six
  sprites. Measured before the guard: a party of two composed 6 sprites.
* `advance_to_next_actor`, `reach_actor_change` and `run_until_actor_changes`
  — a transfer is the next **party slot** taking the highlight; `CB_EMPTY` is
  the cleared highlight and a bare inequality was satisfied before the action
  had finished.
* `HostBattleActiveCharacter.test_no_automatic_ready_displacement_remains` —
  the advance is keyed on `act_actor`, and the test now asserts `bt_actor` is
  **not** used, so §6.2's defect cannot return.

One Mesen criterion changed and is **stricter**:
`qualify_world_combat.lua`'s presentation-actor check now asserts
`bt_actor == act_actor` while the phase is interactive **and**
`bt_actor == CB_EMPTY` otherwise, so neither half can quietly stop being true.

**And its model snapshot was still 235 bytes.** The same script snapshots the
combatant model and compares it across an environment change, which is the
preservation half of the 022-C contract — with the literal left at 235 it
would have covered every byte the claim cares about *except* the three the
enemy animation writes. `HostBattleTimingMirror` now guards `CBV_SIZE`,
`BT_HURT_FRAMES` and `BT_READ_FRAMES` as well; the constant reader only
matched `BT_*`, and the first run of the widened test raised `KeyError`, which
is the tripwire reporting its own coverage gap.

### A new Mesen item: `world-battle-anim`

**A correct nametable is not a visible change**, which is the whole reason it
exists: 020-D's enemies had every tile index right and were invisible, and
M2-D's command cursor was set in a variable and drawn nowhere. The claims are
**pixel** claims made by **difference** — the creature's own screen region
must differ between a frame on which its artwork is present and one on which
it is absent, and the rest of the enemy half must not. No palette index is
compared against a screen pixel, which is the vacuous shape 020-E.1 recorded.

The per-cell exactness is deliberately **not** in the Lua; a second copy of
that arithmetic would be a second definition of the same oracle. What the
script derives instead is the **changed region**, which needs no range table —
and the result corroborates the Python oracle independently:

| meta | value |
|---|---|
| `reaction_box` | **4×4 at (6,6)** — exactly GRUB 0's authored footprint |
| `reaction_absent_frames` | **12** |
| `attack_box` | 4×4 |
| `attack_absences` | **3** |
| frames / mutating calls | 378 / **0**, authentic throughout |

**17 checks, 0 failed**, with sequential captures of both reactions written as
the frames the run actually rendered.

---

## 10. D — the weak pose, as two separate questions

§D requires the runtime defect and the artistic readability be investigated
**separately**, and they have different answers.

### 10.1 The runtime: PASS, six of six

`tools/measure_weak_pose.py`, slot 0, maximum HP 48, threshold
`floor(48 / 4)` = 12:

| HP | pose | expected |
|---|---|---|
| 13 | IDLE_A | IDLE |
| 12 | **WEAK** | WEAK — the boundary counts as weak |
| 11 | WEAK | WEAK |
| 0 | WEAK | WEAK |
| 12, ALIVE clear | **KO** | KO takes precedence |

and the composited metasprite uses the pose's own six tiles (first tile 42,
present in OAM). **There is no runtime defect.**

### 10.2 The artwork: a finding, returned to the artwork workstream

Compared pixel for pixel at native resolution, 384 pixels per 16×24 frame:

| comparison | pixels differing | silhouette |
|---|---|---|
| WEAK vs the nearer idle (IDLE_B) | 83 | 58 |
| **the breathing change (IDLE_A vs IDLE_B)** | **42** | **22** |
| KO vs an idle | 152 | 144 |
| HURT vs an idle | 88 | 77 |

So WEAK differs by about twice the breathing change — and the shape of that
difference is what matters:

> **WEAK IS IDLE_A TRANSLATED DOWN THREE ROWS.** Shifting the idle down and
> comparing again gives **57** differing pixels against 83 unshifted, so most
> of the measured difference is a **translation** rather than a changed
> posture, and the residual posture change (57) is only slightly more than the
> breathing animation (42).

A translated sprite in a party that stands still has nothing to be read
against: it looks like the character sitting lower, not like a character in
trouble. §D's disposition applies — **the artwork renders correctly and is
still hard to distinguish, so this returns to the artwork workstream** (16×24,
six native tiles, the approved palette, pose index 7, costume consistency,
Executive artistic approval). **No engine change is proposed**, and the
`HP ≤ floor(max/4)` rule and KO precedence are preserved exactly.

---

## 11. E — critical hits

`tools/measure_critical_hits.py` answers §E's five questions in order. The
formula and the independent expectation are **static** and are recorded here;
the frequency measurement is a long authentic run and its figures belong with
the qualification evidence.

`crit_chance` = `clamp(CRIT_BASE + luck >> 2, 0, CRIT_CAP)` with
`CRIT_BASE` = 2 and `CRIT_CAP` = 25, sampled against `range_reject(100)` and
critical when `sample < chance`; the multiplier is ×3/2 truncating and the
message line reads `CRITICAL`.

| combatant | luck | expected rate |
|---|---|---|
| ROWAN | 4 | 3% |
| SABLE | 7 | 3% |
| BRIAR | 3 | 2% |
| WREN | 9 | 4% |
| GRUB | 3 | 2% |
| CRAWLER | 4 | 3% |
| WARDEN | 5 | 3% |
| COLOSSUS | 6 | 3% |

**The production probability is NOT raised**, which §E forbids — so observing
a 2–4% event costs run length. The eligibility claim is structural:
`AF_CRITICAL` is set in exactly one place, inside `do_crit`, which the stage
machine reaches only from acceptance — a miss publishes `AF_MISSED` and never
enters it.

### 11.1 The measured frequency, authentically

> **11 criticals in 355 landed hits — 3.10%**, across 400 completed actions,
> 46,091 frames and 21 authentic re-entries. 95% interval ±1.80 →
> **[1.30%, 4.90%]**, which brackets the 2–4% the authored luck predicts.

| attacker | landed | missed | critical | observed | expected |
|---|---|---|---|---|---|
| party 0 ROWAN | 56 | 10 | 2 | 3.57% | 3% |
| party 1 SABLE | 61 | 6 | 1 | 1.64% | 3% |
| party 2 BRIAR | 57 | 7 | 2 | 3.51% | 2% |
| party 3 WREN | 64 | 3 | 4 | 6.25% | 4% |
| enemy 1 | 22 | 1 | 0 | 0.00% | 2–3% |
| enemy 2 | 38 | 7 | 1 | 2.63% | 2–3% |
| enemy 3 | 57 | 10 | 1 | 1.75% | 2–3% |

**It reaches the screen.** `CRITICAL` was read out of the **nametable** on 432
frames, through the same encoder every other text oracle uses — a flag set and
never rendered is the `BT_F_CURSOR` defect, so the oracle is the glyphs and
not the flag. The critical damage values observed were 1, 4, 6, 10, 10, 13,
13, 28, 28, 28, 28.

### 11.2 Two things the measurement had to learn first

**A DEFEATED FORMATION STALLS THE BATTLE.** Victory is deferred, so when the
last creature falls the scheduler has no eligible combatant — measured, 2,048
of 4,000 frames with every enemy dead — and the first two runs spent their
whole frame budget there, returning 19 actions in 60,000 frames. Detecting a
defeated formation as well as a wiped party and re-entering authentically is
what made the figure above possible.

**AND IT ARRIVES QUICKLY BECAUSE WREN IS DELIBERATELY THE ROSTER'S OUTLIER** —
level 9, 999 HP, attack 40, authored that way so the engine's 16-bit HP and MP
fields are exercised by real content — so one blow removes an 18-HP GRUB. It
reads exactly like a leftover debugging value; the roster's own comment says
it is not, which is why it was checked before being reported as a balance
defect. **No balance parameter is touched.**

**START IS IGNORED DURING PLAYBACK**, which is why the third attempt could not
leave: `cb_diag_request` acts only while `bt_phase` is MENU. Measured both
ways — pressed at phase 5, still in the battle 400 frames later; pressed from
the settled command phase, exits cleanly, and re-entry restores a full
formation and party HP of 48/34/60/999, confirming `init_party` reads the
persistent `pty_*` state no battle writes back. The gesture has a documented
phase and the tool was not observing it. `REVALIDATION.md` now tells the
playtester both facts, so a won battle is not read as a hang.

---

## 12. Qualification

| gate | result |
|---|---|
| host tier | **710 tests, 0 failures** |
| Mesen, production candidate | **25 items, 2,416 checks, 0 failed** |
| negative controls (024-E-R2's own) | **5 of 6 discriminating, 1 retired with its measurement** |
| enemy animation, all four formations | 0 neighbour changes, 0 unexpected cells, 0 residue, `wtext_refused` 0, `str_overflow` 0 |
| weak pose | runtime 6 of 6; artwork returned to its workstream |
| water vblank margin | **1,308 rendering-enabled writes, 0 outside vblank, minimum 109 cycles** — unmoved from M2-F.3 |
| determinism | `world-validate` and `validate` both pass — each performs a complete second build and compares byte for byte |
| gate, after the four corrections | **1,494 of 1,495**, the one remainder a stale control anchor, now retargeted — host tier re-run 711/711 |
| production ROM (candidate A) | `8555df95e4064524ced2ad13e0d7bab714561b0957cda445c4a34376a1b4bbd1` |
| Celestina candidate B | `a53e4347cd5e3f5710d1c2a1d6481c808b0861a2e59219c6443877c21ae6a74a` |

**The ROM identity changed after the first gate run.** The highlight ordering
fix is a one-line reorder in `bt_update`'s draw chain, so the artifact moved
from `9867931e…` to `8555df95…`; determinism passes on the new one and both
release candidates were rebuilt and re-hashed against it. The earlier hashes
appear in commits before `cd72702` and are not the submitted artifacts.

**The gate's second run found one more thing, and it was the anchor check
doing its job**: `break_battle_cursor.py` patched the menu arm by its
fall-through label, which the reorder changed from `try_names` to
`try_message`. Retargeted; the defect it restores is unchanged. A
control-script edit does not touch the ROM, so the gate's emulated verdict
stands on `8555df95…` without a re-run.

The Mesen sweep covers world-render, world-player, world-sprites,
world-battle-poses, battle-pose-review, world-scroll, world-seam,
world-entities, world-transitions, world-npcs, world-collision,
world-interact, world-visibility, world-water, world-tear, world-clamp,
world-timing, world-text, world-party, world-battle, **world-battle-anim**,
world-combat, world-overlay, world-resolver and world-stress.

**Two stale literals in one Mesen script were found by running it**, and both
were extents of the thing this revision changed: `CBV_SIZE` at 235 (the model
snapshot would have covered every byte except the three the animation writes)
and `cbv_last` at `$058C`. The size is now pinned against `world.inc` by
`HostBattleTimingMirror` and the end address is **derived** from the base and
the size rather than written independently — writing it a second time was the
same mistake twice.

**The water margin was re-measured because the revision touches bank 4 and
bank 5 and the rule is to re-measure after anything that could move bank 62 or
63 code.** Nothing moved — bank 63 is byte-identical at 4,269 — and the margin
confirms it: 109 cycles, the same figure M2-F.3 recorded, with the binding
write still synthetic state 9 after a 48-byte queue drain. The escalation
threshold is 100, so this is inside it by nine cycles and it is a **sampled
minimum, not an allowance**.

Mid-paint frames per formation, which is the resumable paint made visible:

| formation | mid-paint frames |
|---|---|
| 0 FOUR GRUBS | 0 |
| 1 MIXED | 0 |
| 2 THE WARDEN | 28 |
| 3 COLOSSUS | 16 |

Exactly as the 84-byte budget predicts: only the two creatures whose paint
exceeds it, and both are single-enemy formations.

---

## 12a. One reasoned bound, recorded rather than spent on

`bt_enemy_tick` re-reads `bt_enemy_want` when a pass completes instead of
capturing it at the start. A blank pass finishes in one frame for a GRUB or a
CRAWLER and two for the WARDEN or the COLOSSUS, while the attack cadence flips
every four frames and a reaction's absence lasts twelve — so the want cannot
change inside a pass **at the measured rates**, and capturing it would cost an
overlay byte for a case nothing reaches.

It is not unconditionally safe. The paint takes only frames on which
`ppubuf_len` is zero, so a long enough run of busy frames could stretch a pass
past a flip; `anm_shake` would then name the wrong creature, the next pass
would repaint an enemy that is already intact (harmless — the write is
idempotent) and the blanked one would stay erased until the next composition.

> Measured: **0 residue across all four formations and more than forty
> events**, plus the Mesen item's own end-of-action check that `anm_shake` is
> back to the no-mark sentinel.

Recorded here and at the site, so a future workload that queues far more per
frame knows what to re-measure.

---

## 13. Recorded limitations

Each is measured, none is a defect, and none is proposed for correction here.

1. **The weak pose is hard to read, and it is an ARTWORK finding.** The engine
   selects it correctly (six of six); the frame is the idle frame translated
   down three rows. Returned to the artwork workstream — 16×24, six native
   tiles, the approved palette, pose index 7, costume consistency, Executive
   artistic approval. §10.
2. **A defeated formation stalls the battle.** Victory is deferred, so the
   scheduler has no eligible combatant — 2,048 of 4,000 frames with every
   enemy dead. START from the command menu leaves; re-entry restores a full
   formation and the party's full HP. §11.2.
3. **START is ignored during playback.** `cb_diag_request` acts only while
   `bt_phase` is MENU. Documented behaviour, now also in the revalidation
   notes so a playtester does not read it as a hang.
4. **The WARDEN and the COLOSSUS show one half-painted frame at each blink
   edge.** Their artwork exceeds the 84-byte queue budget (92 and 134 to
   repaint), so the paint resumes. Both are single-enemy formations, so no
   neighbour can be disturbed. §5.2.
5. **The paint's completion re-reads `bt_enemy_want` rather than capturing
   it.** Safe at the measured rates, not unconditionally. §12a.
6. **The enemy paint's empty-frame gate is defence in depth whose necessity is
   not demonstrated.** Removing it changed nothing across 10 events; retained
   with that measurement recorded. §8.
7. **WREN is deliberately the roster's outlier** (level 9, 999 HP, attack 40),
   so demonstration combat ends quickly. Authored content, not a balance
   decision; no balance parameter is touched.

---

## 13a. Dispositions requested in the submission

### The retired negative control — `enemypaintfirst`

**Disposition: RETIRED, with its measurement, not deleted.** Recorded in
`tools/run_m2f4_controls.py`'s `RETIRED` table beside `aidupeturn`, because a
control that quietly vanishes from a driver is indistinguishable from one
nobody noticed was stale.

| | |
|---|---|
| what it patches | moves the enemy paint ahead of every text writer and removes both empty-frame gates |
| expected observable | a 30-byte paint pushes a 66- or 84-byte text command past the budget; `stream_queue_bytes` refuses it **whole**, so a menu row or a status field does not appear |
| **measured on the patched ROM** | **`wtext_refused` 0, `str_overflow` 0, cadences identical to the shipped build's, across 10 enemy-animation events** |
| why | a dirty bit raised by `bt_hurt_tick` or `cb_sync_actor` — both of which run *after* the chain — is serviced on the following frame, so the paint's transitions and the text writes land on different frames |
| what happens to the gate | **retained as defence in depth**, with that measurement recorded at the site; the iteration fact EX11 established is real and the next producer should not have to rediscover it |
| how the class stays covered | **`enemyoscillate` discriminates on exactly this class** — 19 refusals in 900 frames with four panel fields refused whole |

It was diagnosed by building the patched ROM and measuring it, not by
inspecting the oracle. Its first-sweep evidence stands in
`evidence/m2f4r2/controls-first-sweep.txt`.

### The weak-pose investigation — §D

**Disposition: NO ENGINE CHANGE. Returned to the artwork workstream.**

§D required the runtime defect and the artistic readability be investigated
**separately**, and they have different answers:

| question | verdict |
|---|---|
| does the runtime select it? | **PASS, six of six** — threshold `floor(max/4)`, 12 of 48 counts as weak, 13 does not, KO takes precedence at the threshold, and the composited metasprite uses the pose's own six tiles |
| does it read as different? | **NO — and the reason is specific** |

> WEAK differs from the nearer idle by 83 of 384 pixels against the breathing
> change's 42 — but **shifting IDLE_A down three rows brings it to 57**. Most
> of the measured difference is a **translation**, and the residual posture
> change is only slightly more than the breathing animation.

A translated sprite in a party that stands still looks like the character
sitting lower, not like a character in trouble. **`HP ≤ floor(max/4)` and KO
precedence are preserved exactly** and no engine change is proposed. What the
artwork workstream inherits: 16×24, six native tiles, the approved palette,
pose index 7, costume consistency, and Executive artistic approval.
`tools/measure_weak_pose.py` prints all three frames at native resolution and
runs the translation test, so the next artwork revision can be judged against
the same yardstick. Evidence: `evidence/m2f4r2/weak-pose-slot0.txt`.

---

## 14. What is NOT in this revision

No victory, defeat, rewards, persistence or new mechanics. No merge, tag or
publication.

### The one thing that needs Headquarters

> **Bank 4 stands at 3,567 of 8,192 — 147 bytes over the ~3,420 the
> consolidated request estimated, and 237 over the ~3,330 originally granted.**

It is an **authorisation question, not a capacity one**: the bank is
switchable, 4,625 bytes remain unused, and no other claimant exists. The
estimate was made before the painter was written and the painter is 348 bytes,
of which the resumable walk and the two source paths are most. **31 bytes were
recovered first**, as §6 requires — 19 of them because a host test written for
this revision caught a duplicate `row * 32` shift chain within a second of
being written, and 4 with a range test the `act_actor` correction made
redundant.

Nothing further is requested. The figure is stated in `config/engine-demo.json`
alongside the measurement, so a reader who sees 3,567 also sees what it bought
and what was given back first.
