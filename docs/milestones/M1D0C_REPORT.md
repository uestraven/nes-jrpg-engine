# Assignment 008-C — entity world-pixel positioning (Lever 2)

**Status: IN PROGRESS.** Sections are filled as the work is done; nothing here
is a claim until its evidence is recorded.

**Branch:** `m1d-entity-position-optimization`, from `da81df6`.
**Accepted baseline:** `da81df6` (008-B), ROM
`28c22def7d3a7d9158c2dbe28337e7e3714e1beea1b9778ffa910289ac6fe64f` —
reproduced exactly by `tools/isolated_build.sh`.
**Deficit to close:** **867 cycles**, the accepted measured figure.

---

## 1. Pre-implementation coordinate investigation — §4

**Completed and committed before any runtime file was modified.**

### 1.1 The positional surface is four routines wide

Every reader and writer of `ent_mt_x`, `ent_mt_y`, `ent_off_x`, `ent_off_y`,
by grep over `src/world/`:

| Routine | What it does with position |
|---|---|
| `ent_set_state` (spawn) | writes `mt` from the ROM definition plus the map spawn; writes `off = 0` |
| `step_advance` (movement) | reads and writes `off` each frame; at completion zeroes `off` and increments or decrements `mt` |
| `can_step` (collision) | reads `mt` to compute the target metatile |
| `ent_screen_pos` (render) | reads `mt` **and** `off`, converts to world pixels, subtracts the camera |

**`ent_off_*` is read by exactly one routine outside its own maintenance:
`ent_screen_pos`.** Nothing else in the engine needs the subtile offset.
`ent_mt_*` is read by `can_step` and `ent_screen_pos`.

### 1.2 The invariant, and when it changes

```
world_pixel_x = ent_mt_x * 16 + ent_off_x        (ent_off_x signed, -15..15)
world_pixel_y = ent_mt_y * 16 + ent_off_y
```

| Event | What changes |
|---|---|
| Spawn | `mt` ← definition + map spawn, clamped; `off` ← 0; `step` ← 0 |
| Step initiation | `step` ← `MOVE_STEP_FRAMES`; `dir` set. **`mt` and `off` unchanged** |
| Every movement frame | `off` moves one pixel in `dir`; `step` decremented |
| Step completion | `off` ← 0 **and** `mt` ← `mt ± 1`, in that order, so the derived pixel position is continuous across the boundary |
| Blocked movement | nothing positional changes; the timer is reset so the entity retries |
| Direction change | `dir` only |
| Map selection / table reset | `ent_init` frees every slot; `ent_set_state` respawns |

### 1.3 Logical metatile ownership during an incomplete step — §4, emphasised

**During a step, `mt` holds the ORIGIN metatile, not the destination.** It
commits only at completion. That is what makes the next question decidable:

**Collision runs only when the entity is idle.** `can_step` is called from
exactly one place (`behaviour`), and `ent_update_all` calls `behaviour` only on
its `idle:` branch, guarded by `lda ent_step, x / beq idle`. So **every
collision test happens with `ent_step == 0`, and therefore with `off == 0`**.

The consequence matters for the design: **when position is read for collision,
`world_pixel >> 4` equals `mt` exactly.** During a step, when they could
disagree, nothing reads `mt` at all.

**But the disagreement is real and asymmetric**, which is why `mt` cannot
simply be derived everywhere:

| Travelling | `off` during the step | `px >> 4` during the step | `mt` during the step |
|---|---|---|---|
| right / down | 0 … +15 | `mt` | `mt` ✓ same |
| **left / up** | 0 … −15 | **`mt − 1`** | `mt` ✗ **differs** |

A derived metatile would advance at the *start* of a leftward or upward step
instead of at the end, which §7 forbids. Any design that drops `mt` must
therefore guarantee it is never read mid-step — which §1.3's guard does, but
only as long as that guard holds.

### 1.4 The horizontal and vertical rejection costs differ — §9, measured

`ent_screen_pos` computes X, tests it, and **returns early if X is outside**,
so a horizontally rejected entity never performs the Y conversion.

| Outcome | Measured cost | Conversions performed |
|---|--:|--:|
| **visible** | **265 cycles** | 2 |
| **rejected on X** | **138 cycles** | 1 |
| rejected on Y | ~270 cycles | 2 |

Measured over state 1 (both visible), state 8 (3 visible, 5 rejected on X) and
state 5 (9 visible, 3 rejected).

**So the estimate of "120 cycles per active entity" does not apply uniformly**,
exactly as §9 warns. Removing both conversion loops saves ~120 for a visible
entity and only ~60 for one rejected on X. At state 8 — 3 visible, 5 rejected
on X — that is `3 × 120 + 5 × 60 = 660`, **not 960**, and 660 does not close a
867-cycle deficit.

A design that only replaces the *shift loops* therefore cannot reach the
target. One that also removes the offset addition and lets the subtraction read
storage directly can:

| Per axis | Current | With world-pixel storage |
|---|--:|--:|
| `mt * 16` conversion | ~74 | 0 |
| signed offset addition | ~20 | 0 |
| camera subtraction | ~18 | **22** |
| **total** | **~112** | **~22** |

≈ **90 cycles per axis**, so ~180 per visible entity and ~90 per X-rejected
one: `3 × 180 + 5 × 90 = 990` at state 8, before maintenance.

### 1.5 TWO DEFECTS IN THE BENCHMARK, found by this investigation

Both are in the fixture, not the engine, and both predate 008-C.

#### 1.5.1 No benchmark entity has ever moved

`step_advance` was **never called** in 900,000 instructions at state 8. Over
400 frames at states 1 and 8, no slot was ever observed mid-step.

`can_step` is called once per pacing entity per 64 frames and was **blocked on
every one of 6 observations**, always with `dir = DIR_LEFT`.

| Consequence | |
|---|---|
| `step_advance` is unexercised | so **position maintenance has never been measured**, and the per-entity figure of 288 cycles excludes it entirely |
| The 8/3 capacity figure describes **stationary** NPCs | which is not the production case, and is the same class of objection §16 raises against a route where NPCs stop being visible |
| Lever 2's cost side is unmeasurable as things stand | its whole subject is maintaining position *during movement* |

**This must be fixed before Lever 2 can be evaluated honestly**, or the
measurement would credit a saving on the draw path while charging nothing for
the maintenance path, because the maintenance path never runs.

#### 1.5.2 The spawn clamp sends negative coordinates to the wrong edge

```asm
clamp_x:
        cmp map_width       ; a negative offset arrives as 252..255
        bcc :+              ; 252 < 64 is false
        lda map_width       ; so it clamps to map_width - 1
        sec
        sbc #1
:       rts
```

A spawn offset that would place an entity west or north of the map underflows
to `$FC`-`$FF`, compares as a large *positive* number, and is clamped to the
**far** edge instead of to 0.

Measured, spawn `(10, 14)`:

| Layout | Slot | Table asks for | Lands at |
|---|--:|---|---|
| distributed | 10 | (−2, 5) | **(63, 5)** |
| sparse | 4 | (−4, 4) | **(63, 4)** |
| sparse | 6 | (−5, 25) | **(63, 25)** |

Three slots across two layouts stand at the eastern map edge instead of west
of the spawn. They are still off screen, so the **populations** every previous
measurement reported are correct — but their positions are not what the tables
say, and two of them are at `map_width - 1`, where an eastward step is refused
by the bounds check. That is part of why nothing moves.

### 1.6 What this means for the design choice

The investigation changes the shape of the assignment:

1. **Fix the benchmark first** — the clamp, and a layout from which entities
   can actually walk — otherwise Lever 2's maintenance cost is measured as
   zero and its draw saving is measured against a workload no production
   scene resembles.
2. **Then measure the real baseline**, with entities moving, which will be
   *worse* than 3,633 and so a larger deficit than 867.
3. **Then implement Lever 2** and measure against that.

§13 of 008-C asked for the baseline evidence to be strengthened before the
candidate was evaluated, and this is the same principle one level deeper: the
baseline was measuring a workload in which the subject of the optimization
never executed.
