# M2-F.4 — 024-B: architecture and executable feasibility

Everything here is measured on the production engine, not proposed.
Baseline: `docs/milestones/M2F4_BASELINE.md`.

---

## 1. Unified combat execution (§5.1)

**An enemy action is the same three writes a player command is.**
`bt_demo_dispatch` (bank 4) publishes `act_kind`, `act_target` and
`act_stage = ACT_STAGE_REQ`; `cb_enemy_turn` (bank 5) publishes exactly those
three, with the same meanings. Neither writes `act_actor` — that is the
scheduler's.

The AI does none of the things §5.1 forbids:

| Forbidden | Why it cannot happen here |
|---|---|
| a separate damage formula | `cb_enemy_turn` contains no arithmetic on HP at all; the resolver's pipeline is the only one |
| writing party HP directly | it never names `cb_hp_*` |
| bypassing eligibility or commitment | `commit` is the resolver's and is reached only through `ACT_STAGE_REQ` |
| fabricating outcomes | it writes no `act_flags` bit and no `cb_outcome` |
| publishing artificial completion | it never writes `anm_subject`, the completion witness |
| retiring turns independently | `complete_turn` is the only retirement and requires the witness |

**The shared resolver needed no modification to accept an enemy action**, and
that is the central feasibility finding rather than a convenience: `k_attack`
reads the actor's `CB_F_ENEMY` bit from `cb_flags, x` and the target's from
`cb_flags, y` and refuses only a *same-side* pair. The damage pipeline reads
both the same way — the attacker's back row at step 7, the defender's at step
8, the defender's `CB_F_DEFEND` at step 13. Every C2 mechanic is therefore
already side-agnostic.

## 2. Behaviour definitions (§5.2)

**`cb_ai` is adopted; no parallel AI state structure exists.** The asset
compiler already validates the authored `ai` key against
`BT_ENEMY_AI = (passive, aggressive, caster, support)` and `init_enemies`
already copies it from `bt_edef_ai` into `cb_ai` at initialization.

**It had been written three times and read never since M2-F.1.**
`cb_enemy_turn` is its first reader, so enemy behaviour costs **zero new
RAM**.

**Only implemented resolutions are selected**, which is why the map is
deliberately small. Of the six commands `cb_resolve` dispatches, exactly two
have functional resolution: `ATTACK`, which runs accuracy, criticals and the
damage pipeline, and `DEFEND`, which sets the protection flag bank 5 owns.
`MAGIC`, `SKILL`, `ITEM` and `FLEE` reach `k_inert`, which commits and
completes **with no effect** — selecting one would be a no-effect turn by
another name, the very thing C1 replaces.

| Class | Action | Why |
|---|---|---|
| PASSIVE | DEFEND | a real implemented action, so a passive enemy is observably different without inventing a mechanic |
| AGGRESSIVE | ATTACK | |
| CASTER | ATTACK | **the bounded fallback §5.2 asks for** — no offensive ability resolution exists |
| SUPPORT | ATTACK | likewise: no heal resolution exists |

No new ability mechanic was introduced to demonstrate variety, which §5.2
forbids.

## 3. Target selection (§5.3)

**Count, then draw, then walk — never draw-and-retry.**

| §5.3 case | How |
|---|---|
| party and enemy slot ranges | the scan is `0 .. PTY_MAX-1`; an enemy actor targets the party side only |
| presence and living state | the `LIVE \| ALIVE` pair, the same test `schedulable` and `bt_target_ok` use |
| sparse populations | the walk counts **eligible** slots rather than assuming contiguity — BPI-001-A's correction, applied on this side too |
| revalidation before commitment | the resolver re-reads the target's flags at `k_attack`, after selection |
| no legal target | carry clear; the turn is held rather than publishing a request the resolver would refuse |

**Rejection sampling over slots would have been the unbounded retry loop
§5.4 forbids**: with one member alive of four, a draw-until-eligible rejects
arbitrarily often. Counting first makes the draw's range the number of
eligible targets, so every sample is usable and the cost is two bounded scans
and one `range_reject` however sparse the party is.

## 4. RNG and execution bounds (§5.4)

Preserved unchanged: Xorshift32, `range_reject`'s unbiased rejection, the
caller-owned `rng_calls` accounting, the raw-draw budget and its suspension,
and controlled-seed reproducibility. `ai_target` takes **at most one logical
sample per turn** and increments `rng_calls` exactly once, the same contract
the resolver's own draws observe. A spent budget returns carry clear and the
turn is re-attempted on a later frame — the accepted suspension, not a retry.

**Presentation never advances gameplay RNG**: `cb_enemy_turn` is reached only
from `cb_schedule`, in bank 5, and nothing in bank 4 calls it.

Measured: **3 logical samples per enemy attack** — accuracy, critical and
damage — matching the player's.

## 5. Feasibility exit condition (§5.5) — nine of nine

Measured on an authentic controller-driven battle, **no memory injection**.
`tools/measure_enemy_turn.py`.

| | Step | Observed |
|---|---|---|
| 1 | an enemy legitimately owns its turn | slot 6, three enemy turns |
| 2 | the AI selects an eligible action | `ATTACK` published |
| 3 | a valid party target is selected | slot 2; every target `< PTY_MAX` |
| 4 | the shared resolver accepts the action | `act_committed` 1 |
| 5 | the action changes party HP by the accepted rules | 60 → 56, 48 → 42, 999 → 998 |
| 6 | presentation receives the combat event | `AF_APPLIED` set, hurt pose observed |
| 7 | playback and reading hold complete | ANIM, then the 48-frame hold |
| 8 | the action retires exactly once | 3 retirements across 3 turns |
| 9 | the scheduler progresses | rounds advance; exhaustion holds safely |

## 6. Three blockers, each found by measurement

Reading the code predicted none of them.

### 6.1 The enemy turn was unreachable from the fixed bank

`battle_frame` entered bank 5 while the stage was ACTIVE **only if an action
was already pending** — right for a party actor waiting on the controller,
and exactly the state an enemy must act from. Measured before the correction:
three enemy turns owned across two rounds with `act_stage` 0 throughout and
nothing published.

The obvious repair is a fixed-bank actor test, about six bytes. **§9
authorises zero net growth in bank 63**, so it is unavailable — and it is the
wrong shape anyway: that module's own comment says routing belongs in the
switchable bank "where a byte is abundant". Deleting the now-redundant
`act_stage` test moved the decision into `cb_schedule` and **returned 13
bytes of fixed bank**.

**The cost moved to the frame.** Bank 5 is now entered on every ACTIVE frame,
including every frame a player spends in the menu, which previously cost
nothing and now costs one far call. 024-D measures it; §9 is explicit that a
historical sampled margin is not a spending allowance.

### 6.2 Bank 4 demoted every enemy turn before it could act

`cb_sync_actor`'s enemy arm released stage ACTIVE back to TURN_SELECT "so the
scheduler can consume the placeholder", and bank 4 runs before bank 5 — so the
window was **exactly one frame**. Measured: five enemy-actor frames in 900,
each a single frame at stage 4 with `act_stage` 0, `anm_subject` `$FF` and
flags `$07`. The state `cb_enemy_turn` needs was correct and never survived.

There is no placeholder to consume any more, so the release is gone. What
that arm exists for — leaving `bt_actor` untouched, because an enemy index
reads past every `PTY_MAX`-long array, and refusing ordinary input — both
remain.

### 6.3 A party member walked forward while an enemy attacked it

`cb_sync_actor` deliberately leaves `bt_actor` stale for an enemy actor, and
the sequencer's guard bounded only the **index**, so the previous actor
animated the enemy's attack: measured `walk idle_a idle_a idle_a`. The test
is now on `act_actor`, and it branches to `no_advance` rather than
`pose_done` — stopping at the pose alone would have left the stale member
**sliding forward** without changing posture, because the displacement
triangle sits past that label.

## 7. Resource consumption, measured

| Bank | Baseline | After 024-C1 | Change | Authorisation |
|---|---:|---:|---:|---|
| 4 — presentation | 3,128 | **3,125** | **−3** | preserve occupancy; met |
| 5 — combat execution | 2,931 | **3,060** | **+129** | 481 authorised; **352 remain** |
| 6 — battle resources | 3,408 | 3,408 | 0 | no growth presumed; met |
| 63 — world code | 4,282 | **4,269** | **−13** | zero net growth; met with 13 returned |

**Permanent RAM: zero added.** Zero page: zero added. The combat overlay's
layout and ownership are unchanged — `cb_ai` is an existing field and
`cb_enemy_turn` adds none.

**The 13 returned bank-63 bytes are not an allowance**, by the same reasoning
§9 applies to BPI's 28: they are returned capacity, and spending them needs
authorisation.

## 8. Execution invariants

| Invariant | State |
|---|---|
| EX11, two sequential far calls, bank 4 then bank 5 | **unchanged** — making the bank-5 call unconditional does not add a third |
| far-call nesting depth 1 | unchanged; `cb_enemy_turn` calls nothing outside bank 5 except the fixed bank |
| bank-6 resource mapping | untouched |
| mapper and NMI discipline | untouched |
| VRAM queue, OAM, sprites per scanline | no new writes; an enemy's playback moves no party artwork |
| water-vblank 100-cycle threshold | to be re-measured in 024-D; bank 63 code moved |
