# BPI-001 — Battle Presentation and Character Interface

**Issuing authority:** Engine Project Headquarters
**Originating commission:** CH002 — Celestina Battle Metasprite
**Engineering agent:** Claude Code
**Demonstration ROM:** `BPI-001-celestina-presentation-demo.nes`,
SHA-256 `f9554283ee66aa0575222ba5dc65195bf587e5d3780396e0b0cac75c8cf89012`,
built by `game/celestina-demo/build-bpi001.sh` from a clean tree at
`7176feb`, manifest `working_tree_dirty: false`, build id `DA946FBD` — the
last commit to touch a ROM input, which is what `gen_build_id` derives it
from and why the two documentation commits after it do not move it.

**The CH002-C resource root built on the BPI-001 engine is byte-identical
to this ROM.** BPI-001 is an engine assignment and changed no authored
content, so that is the expected result; it is now asserted rather than
assumed, which is what makes the difference accounting in §5 mean
anything.

---

## 1. Executive summary

All four designated limitations are addressed. Three are resolved in the
runtime; one is **resolved in condition and blocked in production**, for a
reason that is measured rather than asserted and that cannot be removed
without new combat mechanics.

**BPI-001-R1 is complete and is §6a.** The Executive passed the original
candidate 10/10 and asked that the action be slower: 48 frames at the same
32-pixel reach. Those were one number and are now two. R1's ROM is
`3c5638e6…`; the original `f9554283…` is preserved beside it.

| | Designated limitation | Outcome |
|---|---|---|
| **A** | Two inherited battle regression suites fail | **Resolved.** 60 failing checks → 0, and a real runtime defect found behind them |
| **B** | Five battle poses have no runtime producer | **Two resolved, three escalated.** `walk` and `victory` are gameplay-reachable; `hurt`, `weak` and `ko` have correct producers no lifecycle can drive |
| **C** | Attack playback is static pose displacement | **Resolved.** A six-stage state-driven sequence |
| **D** | The interface cannot display CELESTINA in full | **Resolved.** Nine characters, with the figures and every command label intact |

**Resources: bank 4 2,865 → 3,122; bank 63 4,310 → 4,282 — capacity
RETURNED, not drawn; zero new RAM; no CHR, sprite-palette or OAM growth.**
Bank 4 is switchable and physically holds 8,192, so its growth is against
the window and not against a fixed-bank ceiling.

Qualification: **the engine gate PASS at 1,452 / 1,452 with zero skips and
the inventory reconciled**, **24 Mesen items / 2,394 checks / 0 failed**,
**54 game-content tests**, **15 / 15 approved-artwork checks**, and **five
negative controls all discriminating**.

---

## 2. BPI-001-A — regression remediation

### The root cause was a premise the code stated about itself

`bt_target_settle` and `bt_target_step` each carried:

```asm
        and #BT_F_TSIDE
        beq out                     ; enemies are contiguous
```

with the header *"Only the party side can have holes … Enemies are always
contiguous, so the enemy side needs nothing and gets nothing."*

That was true while nothing could kill an enemy. **023-D adopted the resolver
into production, and a defeated enemy became a hole in exactly the sense the
party side already handled** — LIVE and ENEMY stay set, ALIVE clears, HP
reaches zero. Neither routine was revisited, and the ATTACK command entered
target selection without settling at all.

### Measured on the accepted engine ROM `9484ba8f…`

One ATTACK kills enemy 0. The next turn enters target selection still
pointing at it, and **four A presses do nothing**: the phase stays TARGET,
`act_stage` stays IDLE, `act_target` never moves, no message, no sound. The
pointer cycles 0→1→2→3→0 and rests on the corpse again, so a player has to
discover that a direction press is needed first.

That is also why the harness stalled, and every later check cascaded from it.

### The fix

`bt_target_ok` is now the one eligibility predicate — party side an occupied
roster slot, enemy side LIVE **and** ALIVE — used by both routines, plus a
settle on the ATTACK path after its flags are written.

**The wrap is over the side's slots, not its authored count**, and the first
version got that wrong: it called `bt_target_count`, which reads the
formation's enemy count through `bt_form_cursor_ptr`, and that returned 0 on
the path `do_confirm` reaches after a formation sweep — so the settle bailed
at its own guard and left the pointer on a corpse with three live enemies
beside it. An unused enemy slot carries flags 0, which the predicate already
rejects, so no table is consulted.

### Classification of all 60 failures

| Root cause | Class | Checks |
|---|---|---|
| Target selection rests on a defeated enemy; confirm silently refused | **actual runtime defect** | the stall behind most of `world-battle`'s 36 |
| `act_hits`, `act_dmg_lo`, `act_target`, `act_tseq` persist after retirement | **obsolete expectation** — trivially true while the resolver was gated | 16 |
| "a live enemy has zero HP" / `flags are 3, expected LIVE\|ENEMY\|ALIVE` | **obsolete expectation** — that is the defeated-enemy contract | 2 |
| `cb_order` names the defeated enemy; the derived order omits it | **obsolete expectation** — the order was built before the kill | 1 |
| Playback no longer begins on the confirm frame | **obsolete expectation** — 023-C.2 interposed a validation pipeline | 1 |
| The command column sampled before its deferred redraw | **test infrastructure** | 2 |

### The oracles are stricter, not looser

* The enemy check asserted LIVE|ENEMY|ALIVE of every instantiated slot. It
  now asserts **ALIVE if and only if HP is non-zero, in both directions** — so
  it still catches a live enemy with zero HP, and newly catches a defeated
  enemy that kept its HP or a living one whose ALIVE bit cleared without its
  HP reaching zero.
* The order check demanded equality with the order derived from current
  state. It now requires that order be an **order-preserving subsequence** of
  `cb_order`, with a prefix of distinct LIVE slots followed by sentinels — so
  a reordering, a transposition, a **duplicate turn** and a **corrupt entry**
  all fail, and the last two could not be detected before.
* The settled-state check required every `act_*` byte to be zero. The
  **latches** must still clear and are still asserted; the **outcome record**
  must survive retirement, because the reading hold publishes the outcome
  message from exactly those bytes. Consistency is asserted instead: no
  damage without a hit, a target in range and still instantiated, no entry
  after a sentinel.

### And two cursor checks were right all along

They reported the command column empty. `bt_menu_dirty` only raises
`BT_F_CURSOR`; the draw happens on a later frame, because the column costs 66
of the 84 queue bytes and a pending message write cannot share the frame with
it. Waiting on the flag was **not** enough either — measured with it clear,
`wtext_refused` and `wtext_bad` both 0, the labels on screen and every cursor
cell reading tile 128. The check now **polls for the glyph itself**, bounded,
and logs any delay; it waited one frame in all 189 checks.

---

## 3. BPI-001-B — pose producers

### The resting pose is derived, never stored

`bt_pose_rest` computes a party slot's resting pose from combat state every
frame, with one priority defined in one place:

```
KO  >  VICTORY  >  WEAK  >  idle (breathing)
```

KO over everything, which §4 requires. VICTORY over WEAK because a survivor at
10% HP has still won; KO over VICTORY because the fallen do not salute.

A stored presentation-state byte would need an invalidation point for every
change in HP or liveness — the `ent_count` shape this project has already
paid for. Deriving it makes a stale pose unrepresentable and costs no RAM.

| Pose | Producer | State, all existing |
|---|---|---|
| `ko` | ALIVE clear | `cb_flags` |
| `victory` | no enemy LIVE+ALIVE | `cb_flags`, via `bt_enemies_alive` |
| `weak` | HP ≤ max/4, 16-bit compare | `cb_hp_*` with M2-C's `pty_hpmax_*` |
| `hurt` | AF_APPLIED set, AF_MISSED clear, party victim | `act_flags`, `act_target` |
| `walk` | the action sequencer | BPI-001-C |

### Three integration points, all existing paths

The breather re-derives per slot, with the refresh set widened from the two
idles to **every persistent pose** — leaving WEAK and KO out would freeze a
member in whatever pose it held when its HP last changed. The animation end
writes `bt_pose_rest` instead of an unconditional IDLE_A, which is what makes
hurt transient and KO persistent: writing IDLE_A there stood a knocked-out
member back up after every action.

### Hurt is an edge, and a miss cannot reach it

`AF_APPLIED` stays set for the rest of the action, so reacting to the level
would re-arm every frame and never expire; `anm_kind` latches "shown for this
action" and releases when `act_stage` returns to IDLE. **A miss sets
`AF_MISSED` and never `AF_APPLIED`**, so §4's "missed attacks must not trigger
damage reactions" is a property of the flags rather than a separate test.

No new RAM: `anm_stage`, `anm_timer` and `anm_kind` are three overlay bytes
`combat_sched.s` itself records as reserved and unused.

### Victory does not write `cb_outcome`

§4 forbids fabricating a combat outcome and no outcome mechanic is
authorised. `bt_enemies_alive` derives the condition; the mechanic's byte
stays zero, which `world-combat` still asserts.

### Verification

Injection, with the threshold pinned on **both** sides:

| Injected state | Pose |
|---|---|
| HP = max/4 exactly | **weak** |
| HP = max/4 + 1 | **idle** |
| HP = max/4 − 1 | **weak** |
| ALIVE cleared | **ko** |
| …after 240 further frames | **ko**, persistent |
| all enemies dead, member KO | **ko** |
| all enemies dead, member alive | **victory** |
| alive at 1 HP, all enemies dead | **victory** |

And `victory` was reached **authentically**: twelve real turns defeated all
four enemies and all four members held pose 9.

**THAT IS TRUE AND IT IS NOT THE WHOLE OBSERVATION.** It omits what happens
next, and a reader would reasonably take "reached authentically" to mean the
presentation completed. It does not: the party salutes correctly and on time
— all four together, on the frame the phase returns to MENU, +47 frames after
the last enemy died, with the bystanders staying `idle_a` for the whole
killing blow — and then **no message is published, no further turn is ever
owned, and the salute is held indefinitely.** The scene is not locked; the
player is unacknowledged, and leaves through the diagnostic gesture.
Characterised in full, with the frame trace, in
`BPI001_VICTORY_DISCREPANCY.md`. **The Executive has designated this as
requiring separate corrective action before production integration**; none is
made here, because a battle conclusion is a combat mechanic and §4 forbids
fabricating an outcome.

### ESCALATION — `hurt`, `weak` and `ko` have no lifecycle producer

Measured over twelve authentic turns, **party HP never changed**:
`(5,48,48) (69,34,34) (5,60,60) (69,231,231)`, constant. The cause is in the
scheduler's own words:

```asm
        ; an ENEMY needs no presentation: claim it here and let the next
        ; invocation complete it.
```

**An enemy turn is a placeholder.** It publishes no action, resolves nothing
and deals no damage; `cb_ai` is written three times and never read, the same
shape as `bt_ehit`; and ATTACK clears `BT_F_TSIDE`, so there is no
friendly-fire path either.

The conditions are correct and unreachable. Making them fire requires **enemy
action selection and resolution**, which §7 forbids as new combat mechanics
and §4 forbids introducing "merely to trigger artwork".

**What it needs:** an enemy turn that selects a target and publishes a request
through the existing `act_*` pipeline. The resolver already handles
everything after that — accuracy, damage, application, KO — so all three poses
would become gameplay-reachable with no further presentation work.

`GameHostPoseReachability` pins the absence at its source, so the day a combat
milestone adds enemy actions this fails and the matrix must be revised rather
than silently going stale.

---

## 4. BPI-001-C — action sequencing

The stages derive from `bt_timer`, the same countdown the displacement
triangle already uses, so the sequence and the movement cannot drift apart
and no new state is introduced.

| Stage | `bt_timer` | ATTACK | MAGIC | DEFEND |
|---|---|---|---|---|
| Ready / Advance | 31–24 | **walk**, adv → 16 | **walk**, adv → 16 | — |
| Strike / Recovery | 23–8 | **attack**, peak adv **32** | **cast**, peak adv **32** | **defend** |
| Return | 7–1 | **walk**, adv falling | **walk**, adv falling | — |
| Restoration | 0 | `bt_pose_rest` | `bt_pose_rest` | `bt_pose_rest` |
| Displacement | | 32 px | 32 px | **0 px** |

Measured frame by frame. Strike and recovery share the attack artwork, which
is all the approved ten-pose contract provides; §5 forbids additional frames,
and the CH002-B notes record that separate windup and recovery artwork would
expand the pose table and need authorisation. Casting is evaluated separately
as §5 asks — the same travel, `cast` at the apex. **DEFEND holds its guard in
formation**, which 023-D.1 P02 fixed at the Executive's request.

The arm writes `bt_pose` and nothing else: the timer, the triangle, the
resolution, the damage, the turn consumption, target selection and the
reading hold are untouched, so no action can resolve twice or differently.

---

## 5. BPI-001-D — full character names

Read back off the nametable:

```
row 24: |.CELESTINA  48  12.|      row 23: |.>ATTACK.....|
row 25: |.SABLE      34  30.|      row 24: |. MAGIC .....|
row 26: |.BRIAR      60   4.|      row 25: |. SKILL .....|
row 27: |.wren      999 999.|      row 26: |. DEFEND.....|
```

Nine characters of name, HP and MP unchanged at four right-aligned digits,
all six command labels intact, the `>` cursor present, and the active member
still highlighted — `wren` is WREN drawn in the alternate glyph set.

### The column came from the command panel, measured not assumed

§6 required the actual width be verified. The status panel's border was at
columns 14 and 31, interior **15–30, sixteen columns**, fully consumed by
8 + 4 + 4. The command panel occupied **0–13**, interior 1–12, with the menu
using **1–7** — a cursor plus a six-character label, the widest being ATTACK
and DEFEND. **Five interior columns were slack.**

Moving the boundary one column left makes the command panel 0–12 (interior
1–11, four still spare, every label intact) and the status panel 13–31, whose
interior 14–30 is **seventeen columns**. HP and MP did not move.

The whole row band 22–29 is background palette 3 in both environments, so
moving a border within it changes no attribute byte — §6's alignment
requirement is preserved by construction.

### Game-owned data, not a hardcoded Celestina

The CH002-C resource root carries its own roster with CELESTINA in slot 0.
The name-table index is a repeated-addition loop keyed on
`PTY_NAME_STRIDE_Z`, so widening the stride needed no change to the
arithmetic.

**Two constants had to move together** — the engine's `BT_PANEL_NAME_MAX` and
the asset compiler's own copy. The compiler refused CELESTINA until both did,
which is exactly what `HostBattlePanelMirror` exists to catch.

### A fixed-bank blocker, avoided by returning capacity

Widening the field grew **both** character-name tables and took bank 63 — a
**fixed** bank ratified at 83/83 with zero authorised capacity — to **4,318,
eight bytes past the 4,310 ceiling**, which §7 forbids outright.

`chardef_name`, the space-padded table, **has been read by nothing since
M2-C**: only a comment in `party.s`, a `.global` and one line of
`PARTY_STATE.md` ever named it, while `bt_member_name` reads the
NUL-terminated `chardef_name_z`. Removing it, with its now-unused generator
builder and a duplicated export, took the bank to **4,282** — the draw falling
from 83 of 83 to **55 of 55**.

The feature therefore lands with capacity **returned** rather than requested
and needed no authorisation. The generator says at the site that restoring
`chardef_name`, should Headquarters consider it a reserved interface rather
than dead data, costs that capacity back.

### And the engine does not bound the name write

A negative control reverting the **engine's** `BT_PANEL_NAME_MAX` changed
nothing observable — the full name still rendered. **Nothing in the engine
reads that constant.** Only `BT_PANEL_NAME_COL` is used, the write *position*,
and `bt_member_name` hands `wtext_write` a NUL-terminated string, so the
renderer writes until the terminator and the field width bounds nothing at
run time.

**The only protection against a name overflowing into the HP figure is the
asset compiler's refusal.** The control now targets the compiler and its
discriminator is that refusal. `BT_PANEL_NAME_MAX` in `world.inc` is a
documentation constant, consumed by the mirror test and the compiler's copy
and by no engine code — stated at the site rather than left as an
implication.

---

## 6. Qualification

### Mesen — 24 items, 2,394 authentic and instrumented checks, 0 failed

| Item | Checks | Was |
|---|---:|---|
| `world-battle` | 189 | **36 failed** |
| `world-combat` | 894 | **24 failed** |
| `world-battle-poses` | 31 | — |
| `battle-pose-review` *(instrumented)* | 23 | — |
| 20 others | 1,257 | unchanged |

### Negative controls — five, all discriminating

| Control | Must-fail | Must-pass |
|---|---|---|
| `break_target_contiguous` | `world-battle` 29 / 175 | combat and poses clean |
| `break_attack_no_settle` | `world-battle` 29 / 175 | combat and poses clean |
| `break_pose_priority` | precedence tests, 2 | — |
| `break_anim_hold` | `world-battle-poses` 4 / 31 | `world-battle` and `world-combat` 0 |
| `break_panel_name_width` | **the game build is refused** | the engine ROM still builds |

Each targets one claim and leaves the others intact. The check count drops
189 → 175 under the two targeting controls, which is the stall preventing
fourteen checks from running again.

**SUPERSEDED BY §6a's SWEEP.** The table above records BPI-001's hand sweep
on `f29eac16…`. All six controls — the five above plus R1's — are now
registered in `run_bpi001_controls.py`, anchor-checked from the gate, and
re-swept on the shipped sources. The measured result is §6a; the figures
differ from the hand sweep's because the driver counts failing CHECKS where
the hand sweep counted passing ones.

### Evidence attribution

Twenty-two of the twenty-four items carry `rom_sha256` =
`f9554283…`. The other two are `world-party` and `world-text`, which run
on `jrpg-party-fixture.nes` and `jrpg-text-fixture.nes` — isolated
test-only builds, by design, and **evidence about the engine in a state no
authored map reaches rather than about the shipped game's content.** A
capture is attributed by the ROM hash its own run recorded, never by its
mtime: `make validate` performs a complete second build, which makes the
ROM newer than captures that are perfectly valid for it.

### The engine gate — 1,452 of 1,452, zero skips

| | |
|---|---:|
| `Host*` — the built artifact is well formed | 692 |
| `Tool*` — the verification emulator is correct | 64 |
| `Emulated*` — the ROM behaves correctly under a hardware model | 696 |
| **total, every one with a terminal outcome of pass** | **1,452** |

Inventory reconciled as set algebra: **missing 0, duplicated 0, unexpected
0, unexpected successes 0**, artifacts unchanged. Run through
`make test-parallel`, 2,348 s wall clock against the serial gate's
projected ~9,000 s on this machine — CLAUDE.md sanctions the parallel path
as the ordinary qualification route and the serial gate is retained as the
reference. **Zero skips is the signal that this was a gate run and not
`test-quick`.**

### Host and game-content

54 game-content tests across both game-owned suites, including the new
`GameEmulatedPosePrecedence` and `GameEmulatedFullName`. These are
deliberately outside the engine's gate inventory, so they are run by
`build-bpi001.sh qualify` rather than by `make test`.

**THREE OF THEM FAILED FIRST, AND NONE OF THE THREE WAS ABOUT BPI-001.**
The suites assert that a demo ROM's PRG matches the engine's and that its
only differences are the artwork and the roster. Both invariants hold —
but only between artifacts from the **same commit**, and `build/` still
held CH001-D's and CH002-C's maps from an earlier one, saying bank 4
occupied 3,115 bytes where the engine's said 3,122. Every reported
difference was the leftovers. This is the same class of error as citing a
capture older than the ROM that produced it, and the correction is
structural rather than a widened assertion: `build-bpi001.sh qualify` now
rebuilds both references before the suites run, so the comparison cannot
silently straddle two commits.

A fourth error was a genuine stale assertion of this assignment's own
making. The region list still named `chardef_name`, the dead space-padded
name table BPI-001-D removed to pay for the nine-character field — a
`KeyError` rather than a wrong answer. It now bounds `chardef_name_z`
alone and **asserts the other is absent**, so restoring the table without
widening the list fails with a message saying what happened instead of
reporting its bytes as an unexplained difference.

The script aborted at the failing suite before reaching Mesen, which is
`set -e` working as intended: **no qualification evidence was written, so
none could be mistaken for a pass.**

**The precedence tests inject state, and that is not a substitute for a
producer.** Their docstring says so: they establish that the precedence and
restoration rules are correct and ready, and nothing about gameplay
reachability, which §3 records separately.

---

## 6a. BPI-001-R1 — action pacing

**Executive playtest of the original candidate: 10/10 PASS, with one
refinement requested** — the battle action felt slightly too fast. §1 asked
for 48 frames (0.80 s) at the **same** 32-pixel maximum displacement.

**Demonstration ROM:** `BPI-001-R1-celestina-presentation-demo.nes`,
SHA-256 `3c5638e696af5667a9cd181eb5d9a390d787358677944da657be44c1e2aca2c1`,
built by `build-bpi001-r1.sh` from a clean tree at `5a7e6af`, build id
`5A7E6AFC`. **The original `f9554283…` is preserved and ships beside it**, as
§5 requires.

### The two parameters were one number

The displacement was `(BT_ANIM_FRAMES - bt_timer) * 2` — the triangle phase
shifted left once — so the reach was **defined as twice the half-duration**.
Raising the duration alone would have carried the acting member **48 pixels**,
half again as far, into the ranks of a composition the Executive has already
approved. §2's "decouple animation duration from travel distance" is therefore
this change and not the constant.

`BT_ADV_PIXELS` is now the reach and `BT_ANIM_FRAMES` only the duration. The
per-frame step is 32/24 — neither an integer nor a shift — so the ramp is a
25-byte table **ca65 computes from the two constants at assembly time**:
changing either regenerates it and cannot leave a stale table behind, which is
the second-copy defect this project has recorded four times.

**Both halves of the triangle index the same table**, so the advance and the
return are symmetrical by construction rather than by a second expression that
agrees with the first. The phase is **bounded before it becomes an offset** —
a `bt_timer` above the duration underflows the subtraction and would read
whatever follows the ramp as a displacement, the `ent_def` hazard again.

Measured, read back out of the built ROM:
`0, 1, 3, 4, 5, 7, 8, 9, 11 … 29, 31, 32` — monotonic, steps of 1 and 2 only,
**peak exactly 32**.

### The pose sequence needed no re-timing

Its stage boundaries are **fractions of the duration**, so READY → ADVANCE →
STRIKE → RECOVERY → RETURN rescaled in proportion and that arm is unchanged.
DEFEND still holds formation at zero displacement, preserved from 023-D.1 P02.

### Resource comparison, against the original candidate

| | |
|---|---|
| Differing bytes | **611** of 786,448 |
| Where | PRG bank 4 (**610**), bank 63 (**1**) |
| CHR | **byte-identical** — §3 forbids artwork change |
| Bank 4 | 3,122 → **3,158 (+36)**: 25 ramp, 11 lookup and bound. **Switchable**, holds 8,192 — growth against the window, not a fixed-bank ceiling |
| Bank 63 | **4,282, unchanged in size** |
| Permanent RAM | **none** — ZP 166, BSS 694, `ram_world.s` untouched |
| Sprite palette, OAM, resolution, turn consumption, reading hold | unchanged |

**Bank 63's single differing byte is accounted for rather than waved past:**
it is the low byte of `bt_fade_apply`'s address in `battle_apply_palettes`,
the callee having moved by exactly the 36 bytes bank 4 grew. Nothing in the
fixed bank changed in substance.

### The expectations were updated, and the protections are stronger

§4 asks that timing-dependent expectations be updated **without weakening
their protection**. Four were, and three new protections exist that the
original candidate did not have.

| | |
|---|---|
| `support.BT_ANIM_FRAMES` | was 32 with **nothing pinning it to `world.inc`** — the comment block claimed these were mirrored when only the panel constants were. A pacing change could have moved the ROM and left every emulated test driving the old count, which would not have failed, merely stopped covering the end of the animation. `HostBattleTimingMirror` pins four constants, §1's figures as literals, and the harness literals |
| the ramp bytes | **re-derived and compared against what the assembler emitted.** A rounding expression is easy to get subtly wrong and a reach of 31 or 33 pixels would pass every behavioural check |
| `test_the_actor_advances_and_returns` | asserted "it advanced, then it returned" — which passes on a 32-frame animation, a 48-pixel reach and a sawtooth alike. Now pins the peak, both monotonicities, the duration and the span |
| `anim-duration`, the combat harness | bounded 20..40 around the old constant and **failed on the approved build**. Now **derived** and the same width, 30..60 — still above a halving and below a doubling, so a build running the old timer fails it |
| `break_r1_recoupled_reach.py` | the control for the absolute assertions, because **every pose and sequencing check is relative** and all of them pass on a 48-pixel build |

**AND ONE EXPECTATION I ADDED WAS WRONG AND IS RECORDED AS SUCH.** The first
version of the emulated test pinned the per-frame step, which **fails on a
correct build**: `run_frames(1)` lands on PPU frame boundaries rather than at
the end of the main loop's work, so the sampler misses a ramp value and
repeats the first — measured `0, 0, 0, 0, 1, 4, 5, 7 …`, a step of **three**
the engine never took. The step bound belongs to the host test that reads the
ROM bytes; what the emulated test checks is that every published displacement
is one the approved ramp **contains**, which no off-triangle value satisfies.
This is the `run_frames(1)` hazard CLAUDE.md already records, reached from a
new direction.

### Qualification

| | |
|---|---:|
| Engine gate, `make test-parallel` | **1,458 / 1,458, zero skips**, inventory reconciled |
| Mesen items / checks / failed | 24 / **2,398** / **0** |
| Approved-artwork checks | 15 / 15 |
| Game-content tests | 54 / 54 |
| Negative controls | **6 / 6 discriminating**, both halves of each |

The four new Mesen checks are the pose harness's peak-displacement and
duration assertions on each travelling action.

### Negative controls — six, all discriminating, both halves of each

Run through `run_bpi001_controls.py` on the shipped sources. **Read the
halves, not the count:** "19 controls" was true of M2-D and three of them
verified nothing.

| Control | Must-fail — and it did | Must-pass — and it did |
|---|---|---|
| `targetcontig` | `world-battle`, **33 failing checks** through the named assertion | `EmulatedBattleTargetMode` 7, `EmulatedCombatInitialization` 13 |
| `attacknosettle` | `world-battle`, **33 failing checks** | same two, 7 and 13 |
| `poseprio` | `GameEmulatedPosePrecedence`, **2 assertion failures of 4** | `EmulatedBattleInterface` 8 |
| `animhold` | `world-battle-poses`, **8 failing checks** | `world-combat` passed whole |
| `panelname` | **the game build refused by the named compiler guard** | **the engine ROM still built** |
| `r1reach` | `test_the_actor_advances_and_returns`, `test_the_reach_is_not_derived_from_the_duration`, and `world-battle-poses` with **4 failing checks** — all three | `test_the_executive_pacing_figures_are_the_ones_in_the_rom`, `EmulatedCombatInitialization` 13 |

**FOUR OF THE SIX REPORTED NOT PROVEN ON THE FIRST RUN AND ALL FOUR WERE MY
REGISTRATION, NOT THE CONTROLS OR THE ORACLES.** Each was diagnosed before
anything was concluded, which is the rule this project arrived at the hard
way.

* `targetcontig` and `attacknosettle` **were failing the item, 8+ checks
  each**, and my attribution string named a message the failure never
  prints. The defect manifests as a **turn stall** — with the pointer able to
  rest on a defeated enemy, confirming does nothing and the round never
  grants the next turn, which is exactly the "four A presses do nothing" §2
  measured by hand. `TURN_STALL` is now the attribution.
* `poseprio` reported `SELECTED NO TESTS -- STALE KEY` on a key that was
  never stale: the game-owned oracle reads the CH002-C ROM and its
  `setUpClass` **skips** when that ROM is absent — `OK (skipped=1)`,
  `Ran 0 tests`. Nothing had built the artifact it reads.
* `panelname`'s world build **succeeded, correctly**: the engine's
  placeholder roster has no name over eight characters, so narrowing the
  field changes nothing there. Only the game root carries `CELESTINA`, so
  the refusal under test is the **game** build's — which is what §5's
  measured result said all along.

A control may now declare that it needs the game ROM built in the mutated
worktree, and the game build's output is kept **separate** from the engine
build's so a refusal is attributed to the build it actually names.

### A correction to §6 of this report

**BPI-001 wrote five negative controls, registered none of them in any
driver, and an earlier revision of §6 said the gate had re-established that
their patches still apply. It had not.** `HostNegativeControlAnchors` reads
only `run_farcall_controls.sh` and `HostPythonDriverControlAnchors` only the
five drivers it names, so not one of the five was anchor-checked — which is
exactly the claim 020-G §4 forbids without those checks. The correction is to
make the claim true rather than to reword it: `run_bpi001_controls.py`
registers all five plus R1's and is in the anchor list.

Three of the six do not have the shell driver's `unittest -k` shape — two are
measured by **Mesen items** and one by **the build being refused**, since
nothing reads `BT_PANEL_NAME_MAX` at run time. `run_overlay_controls` already
runs all four kinds, so its primitives are imported rather than copied.

Two further gate gaps fell out of writing it, both pre-existing:

* the driver parser knew five factory spellings, so **the resolver driver's
  `battle` and `combat` keys were already invisible to it** before BPI-001
  existed. It now knows eleven;
* the key-existence check scanned only `tests/`, so a key naming a
  **game-owned** oracle would have read as naming nothing.

**And 22 controls from earlier milestones are reachable from no driver at
all** — M1-D's collision, occupancy, NPC and interaction sets, M1-E's water,
008-C.2's behaviour cache. Writing six more drivers is the unrelated
modification §3 forbids, so the gap is recorded as `KNOWN_ORPHANS` with the
rule that **the list may only ever shrink**, and any qualification citing one
of those must say it was swept by hand. Applying every patch on disk was tried
first and is wrong: 58 of them target trees that check does not copy and are
**meant** not to apply.

---

## 6b. BPI-001-R2 — the victory trigger scope correction

**R1 is closed and accepted; its pacing approval remains valid and R2 changes
no pacing parameter.** The victory presentation investigation (§6c,
`BPI001_VICTORY_DISCREPANCY.md`) was accepted, and Headquarters ruled that the
current trigger still contradicted an earlier ruling: **the absence of living
enemies must not independently trigger victory presentation.**

**Demonstration ROM:** `BPI-001-R2-celestina-presentation-demo.nes`,
SHA-256 `486b59299423d93da3fcbf9587e9d7bf682e9d162ec5c77620568c54fe1437a0`,
built from a clean tree at `629d98f`, build id `629D98F2`. R1 is preserved
and ships beside it.

### What the correction is

| Directive | What was done |
|---|---|
| Remove the automatic trigger based solely on enemy liveness | `bt_enemies_alive` is **deleted**, with its one caller; `bt_pose_rest`'s ladder is now **KO > WEAK > idle** |
| Retain the approved artwork and renderer support | artwork, the six compiled tiles per slot and the compositor path are **unchanged** — and the pose left the refresh set, below |
| Preserve `cb_outcome` and its contract | **one write site**, `cb_initialize`'s zeroing to "none"; `world-combat` still asserts zero |
| Defer authentic activation | victory joins `NO_LIFECYCLE_PRODUCER`, labelled distinctly from the other three |
| Preserve R1 pacing and all other behaviour | 48 frames / 32 px untouched |

**THE TRIGGER IS REMOVED, NOT GATED.** A gate on a condition no producer
writes is a trigger waiting to be re-enabled by accident, and
`bt_enemies_alive` had exactly one caller — retaining it would have left dead
code in a switchable bank with no decision behind it.

### Taking the pose out of the refresh set is what retains the renderer support

This is the half of the correction that is not in the directive's wording and
without which "retain renderer support" would have been nominal.

`bt_anim_tick`'s refresh set is **exactly the poses `bt_pose_rest` can
produce** — it re-derives them every frame for any slot at rest. Had victory
stayed in it while the derivation was removed, an explicitly written victory
would have been **overwritten by an idle on the very next frame**, making the
approved artwork unreachable even to the authoritative outcome producer
activation is deferred to. That is the opposite of a deferral.

Out of the set, a written victory is **held**, like every other pose nothing
derives. `test_the_victory_artwork_is_retained_and_an_explicit_write_is_held`
holds one for 120 frames.

### Resources — capacity returned

| | |
|---|---|
| Differing bytes vs R1 | **1,001** of 786,448 |
| Where | PRG bank 4 (**1,000**), bank 63 (**1**) |
| CHR | **byte-identical** |
| Bank 4 | 3,158 → **3,128 — thirty bytes RETURNED** |
| Bank 63 | **4,282, unchanged in size.** Its one differing byte is the low byte of `bt_fade_apply`'s address — **the same single relocation operand R1 moved the other way**, back by exactly the 30 bytes returned |
| Permanent RAM | **none**; `ram_world.s` untouched |

### Expectations updated to the ratified contract

§4's requirement is to update them **without weakening their protection**.

| | |
|---|---|
| `test_victory_outranks_weak_but_not_ko` | **inverted, not deleted**, and renamed. The same injected state — 1 HP, every enemy dead — must now produce **WEAK**. Asserting merely "not victory" would be satisfied by a build whose resting pose was broken in any direction, so the pose it must actually be is pinned |
| `test_ko_overrides_every_other_resting_pose` | its second clause becomes "an empty formation changes **nothing** about a resting pose" |
| `test_every_pose_now_has_a_runtime_writer` | nine of ten. A **reference is not a writer**: the compositor still names the pose, which is the retained renderer support |
| **new** — `…_artwork_is_retained_and_an_explicit_write_is_held` | the half a "no longer triggers" test cannot see |
| **new** — `test_the_victory_trigger_is_gone_and_the_artwork_is_not` | asserts the trigger's absence **and** the pose's presence, because deleting the artwork entirely would satisfy a removal test on its own |
| **new** — `test_cb_outcome_is_still_not_written` | exactly one write site, and it is the initializer's |
| `review_battle_poses.lua` | victory returns to the **direct-write** path — which works for the same reason the deferral does — and is labelled **"NO PRODUCER, BY DECISION"** against the other three's "PRODUCER PRESENT, NO LIFECYCLE". The blocked count is 4 and **the log distinguishes the two reasons per pose**, so it cannot be read as four of a kind |
| `qualify_world_battle_poses.lua` | `reachable_victory` metadata is now **"no"**, with the ruling beside it |

### Two things the gate caught, and one test of mine that was wrong

* **`break_pose_priority.py` anchored on the victory arm** and stopped
  applying the moment it was removed. `HostPythonDriverControlAnchors` caught
  that **in the gate** rather than an hour into a sweep, which is exactly what
  020-G §4 made it mandatory for. Retargeted to the surviving KO/WEAK
  boundary, patch dry-run verified, injected defect unchanged.
* **My first `cb_outcome` test forbade `sta cb_outcome` outright** and failed
  on `cb_initialize`'s own zeroing — the write that establishes "nothing has
  concluded" in the first place. The contract is one write site, not none.

### Qualification

| | |
|---|---:|
| Engine gate, `make test-parallel` | **1,458 / 1,458, zero skips**, inventory reconciled |
| Mesen items / checks / failed | 24 / **2,398** / **0** |
| Approved-artwork checks | **15 / 15** — CHR byte-identical, no artwork change |
| Game-content tests | **57 / 57** (three new) |
| `world-battle` / `world-combat` | 189 / 894, **0 failed** |
| `world-battle-poses` (authentic) | 35, **0 failed** |
| `battle-pose-review` (instrumented) | 23, **0 failed** |

**The check count is identical to R1's 2,398**, which is the expected result
of a correction that removes a trigger and changes no oracle's arity: the
pose-review item still displays all ten poses and still makes 23 checks —
what changed is which of them is driven by an explicit write and how it is
labelled.

---

## 7. Deviations and limitations

1. **`hurt`, `weak` and `ko` are unreachable in play.** §3. Escalated to the
   combat milestone, not worked around.
2. **Strike and recovery share one pose.** The ten-pose contract provides no
   windup or recovery artwork and §5 forbids additional frames.
3. **`BT_PANEL_NAME_MAX` bounds nothing at run time.** §5. The protection is
   the compiler's refusal.
4. **`chardef_name` was removed as dead data.** §5. Reversible at the cost of
   the capacity it returned.
5. **The accepted CH001-D and CH002-C ROMs no longer rebuild.** BPI-001
   changes the engine by design. `ACCEPTED_ARTIFACTS.md` records all three
   approved identities with the commits that produced them, following this
   project's own R4 precedent. Measured at this commit: CH001-D's root now
   builds to `27daf4c9…` against the accepted `d4f8e403…`, and CH002-C's
   builds to `f9554283…` against the accepted `efe1110b…` — the latter
   being byte-identical to the BPI-001 ROM, since the two differ only in
   artifact name. **Their structural invariants are unchanged and are what
   the game suites examine**; only the hashes move.
6. **`SELECT` alone still cycles the diagnostic NPC populations** —
   inherited, a recorded maintenance obligation since M2-E closure.
7. **22 negative controls from earlier milestones are reachable from no
   driver.** §6a. Recorded as `KNOWN_ORPHANS`, may only shrink, and a
   qualification citing one must say it was swept by hand. Out of scope for
   BPI-001-R1 under §3.
8. **A per-frame displacement step cannot be measured by a frame-boundary
   sampler.** §6a. The property is asserted against the ROM's own ramp
   instead; this is a measurement limitation, not an engine one.
9. **The victory pose has no producer, by ratified decision — BPI-001-R2.**
   The absence of living enemies must not independently trigger a victory
   presentation, so the trigger is removed; the artwork and renderer path are
   retained and an explicit write is held. §6b. **The salute no longer
   appears at all in play**, which is the ratified contract rather than a
   regression.
10. **The battle does not conclude and the command menu goes dead after the
   last enemy falls.** A documented limitation of the incomplete battle
   lifecycle, **not a soft-lock** — the player is unacknowledged, not
   trapped, and `SELECT` + `A` returns to exploration normally. Battle
   conclusion and return are carried forward to a future combat outcome
   milestone. Measured in full in `BPI001_VICTORY_DISCREPANCY.md`.
11. **`hurt`, `weak` and `ko` gameplay qualification is DEFERRED until
   functional party damage exists** — the Executive's disposition. Their
   precedence and restoration rules are qualified by injection and are ready.
   **They are blocked for a DIFFERENT REASON from victory and the two must
   not be conflated**: these have correct producers that no lifecycle can
   drive, victory has no producer at all by decision.

## 8. Known issues

None attributable to BPI-001.

---

## 9. Repository and publication status

| Action | Status |
|---|---|
| Merged into `main` | **no** |
| Tags created or modified | **no** |
| Pushed or published | **no** |
| New RAM, CHR, sprite palette or OAM | **none** |
| Fixed-bank growth | **none — 28 bytes returned** |

Final integration, tagging and publication remain subject to Headquarters
acceptance and Executive playtesting. `CONTROLS-BPI001.md` carries the
playtest route.
