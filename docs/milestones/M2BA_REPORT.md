# M2-B-A correction report: the text renderer's bounds and fill accounting

**Assignment 018-A.** Baseline `b8e8ece`. A targeted correction to two defects
the architect identified in the M2-B text renderer — **not** a redesign, and
no new timing architecture or renderer optimization, which §4 forbids.

**Measured [M], from the linker [L], derived by reading the source [D].**

---

## 1. The invalid starting column — §1

### What was wrong

`wtext_cursor` computes `$2000 + row * 32 + column`. **After that addition the
column and the row are one number and cannot be separated again** — so
`wtext_check`'s recovery of the column as `tmp1 & 31` was only correct for a
column that was already in range.

A column of 32 makes the address `row * 32 + 32`, which **is** column 0 of
row + 1, and the mask read it back as a perfectly legal 0 on a row nothing
re-derived.

### Reproduced before anything was changed

`tools/reproduce_wtext_column.py`, against the `b8e8ece` fixture built in its
own worktree by `tools/isolated_build.sh`. Evidence:
`evidence/m2b-text/column_defect_before.txt`.

| Request | Address computed | Outcome | Damage [M] |
|---|---|---|---|
| `wtext_clear` col 32, row 29 | **`$23C0` — the attribute table** | **ACCEPTED**, C=0, counted 0 | **8 attribute bytes changed** |
| `wtext_write` col 32, row 29, 16 chars | `$23C0` | **ACCEPTED** | **15 attribute bytes changed** |
| `wtext_clear` col 255, row 29, **length 1** | `$249F`, past `$23BF` | **ACCEPTED** | — |
| `wtext_clear` col 32, row 0 | `$2020` — row 1 | **ACCEPTED** | wrong row |

**$23C0 is the attribute table**, so the consequence is not a glyph in the
wrong place: it is the background palettes of a whole screen band, written
with glyph indices.

**One case was refused for the wrong reason, and it matters.** Column 255 at
length 8 *was* refused — `$9F & 31` is 31, and 31 + 8 passes 32, so the wrap
check caught it incidentally. **A test written at length 8 would have reported
the column bound as working.** The reproduction and the regression both use
length 1 for that case deliberately.

### The correction

**An invalid-cursor sentinel, and no new persistent RAM** — which is the order
of preference §1 states.

* `wtext_cursor` compares the column against `NT_TILES_W` **before its first
  `sta tmp1`**, because after the fold the evidence is gone.
* On refusal it stores **`$FF` into `cnt0`** — the byte `wtext_check` already
  range-checks against `NT_ROWS`. So **all five emitters refuse through the
  existing path**, carry set and counted in `wtext_bad`, with no second
  validation path to keep in step and **no emitter changed**.
* **`tmp0`/`tmp1` are deliberately left alone** on refusal, so a bad cursor
  call cannot make a later correct one wrong.
* **`wtext_check` reads `cnt0` before `tmp1`**, so the stale cursor is never
  consulted. A host test pins that ordering.

**The row needed no equivalent.** `cnt0` holds the row verbatim and
`wtext_check` compares the whole byte, so rows 30–255 were already refused —
and a test now says so rather than leaving it to inspection.

### After

`evidence/m2b-text/column_fix_after.txt`, same tool: all four cases **refused,
carry set, `wtext_bad` +1 each, queue unchanged, zero attribute bytes
changed**, and the legal edge at column 31 row 29 **still accepted**.

---

## 2. Why a 951-test gate missed it

Worth recording, because it is the reusable part.

**The row bound and the wrap bound live in `wtext_check` and were correct**,
and every bounds test M2-B wrote exercised those. The column defect is
invisible to all of them: it does not produce a bad row, a bad length, or a
wrap. And its *consequence* — an attribute write — is only reachable at **one
row out of thirty**, so even a test that stumbled onto column 32 at row 4 would
have seen a tile land one row down and nothing worse.

This is the same shape as M1-E-A: **a condition that was covered, and an
oracle that could not see the defect in it.** The two controls are now
separated so neither can stand in for the other —
`break_wtext_range.py` targets `wtext_check`'s row and wrap bounds,
`break_wtext_column.py` targets the cursor's column bound, and each must leave
the other's tests passing.

---

## 3. The fill's occupancy — §3

### The inconsistency

| Said | Source |
|---|---|
| **5** | `TEXT_RENDERING.md` §4 |
| **5** | the measurement, `evidence/m2b-text/wtext_cost.txt` |
| **6** | **`wtext_clear`'s budget check** — `adc #(Q_CMD_HEADER + 2)` |

`queue_write_fill` writes count, flags, address high, address low and value,
and advances `ppubuf_len` by **exactly 5**. Its sixth byte is the terminator,
written *past* `ppubuf_len` and overwritten by the next command — the same
reason a byte run costs payload + 4. **The code was the one that was wrong.**

### Corrected, and the boundary verified in both directions

`Q_FILL_BYTES = Q_CMD_HEADER + 1` now lives in `world.inc`, derived rather
than written as a bare number, and `wtext_clear` charges it.

| | [M] |
|---|--:|
| a fill's occupancy, count 1, 8 and 16 | **5 bytes, identical** |
| `ppubuf_len` = 79 + 5 = 84 | **accepted** — the byte the old check lost |
| `ppubuf_len` = 80 + 5 = 85 | **refused**, counted in `wtext_refused`, queue unchanged |
| `Q_BUDGET_WORLD` | **84, unchanged** |

**Both sides are pinned.** A test that only checked the accepting side would
be satisfied by a check with no budget at all.

**`queue_write_fill`'s own `adc #6` is untouched and a host test asserts it.**
It is a 256-byte queue-overflow guard, it trips at `ppubuf_len` ≥ 250, it is
unreachable under an 84-byte budget, and it is **shared with the diagnostic
ROM**, whose contract is frozen.

### One thing I found and did NOT change

**`src/world/stream.s:266` carries the same off-by-one in prose** — it
describes a single-byte attribute command as "six queue bytes" where the
charged cost is 5. It is a comment, not a check, and it concerns a byte run
rather than the fill §3 names. CLAUDE.md forbids modifying production
streaming code outside an assignment that names it, so it is **reported rather
than corrected**. Nothing computes from it.

---

## 4. The usage contract — §4

Published as `TEXT_RENDERING.md` **§5a**, and propagated to `wtext.s`'s header:

> **The production text renderer is qualified for NON-STREAMING INTERFACE
> SCENES only. Simultaneous production text rendering and world streaming is
> NOT authorized until the combined workload has been qualified.**

**Queue capacity alone does not establish timing safety**, and §4 is right to
separate them. The 20-plus-48-of-84 arithmetic is about **VRAM bytes**:

* **the binding constraint is the main thread's frame, not the vertical
  blank.** The worst row-streaming frame already uses about **87%** of the
  measured idle slack, and a 16-character write costs **1,220 cycles** of
  main-thread time. **Nothing has measured those two in the same frame.**
* **the 4,500-cycle reservation sits inside the 4,644-cycle measured idle**,
  leaving **144 cycles** unreserved — far less than one text update costs. It
  would have to be charged to the reservation explicitly, as a far call is.
* text over a scrolling world would be overwritten anyway: nametable 0 is the
  exploration ring.

**No new timing architecture and no renderer optimization**, per §4. What is
missing is a *measurement*, not a change.

---

## 5. Resource changes — §5

| | M2-B | after 018-A | Δ |
|---|--:|--:|--:|
| `wtext.o` `WORLD2` code | 287 | **296** | **+9** [L] |
| its `pow10` table, `WORLDRO2` | 10 | **10** | 0 |
| **persistent RAM (BSS)** | 589 | **589** | **0** |
| **free internal RAM** | 525 | **525** | **0** |
| **surplus above the 512-byte reservation** | 13 | **13** | **0** |
| zero page | 166 | **166** | 0 |
| bank 63 free | 4,815 | **4,806** | **−9** |
| bank 62 free | 1,507 | **1,507** | 0 |
| CHR occupied | 4,272 in 6 units | **4,272 in 6 units** | 0 |

**No additional persistent RAM, which §1 requires** — the sentinel reuses
`cnt0`, which already held the row. The whole cost is **9 bytes of fixed bank
63**: the column compare, the branch, and the two-instruction sentinel tail.

**The approved font artwork, the diagnostic renderer and every existing
resource contract are unchanged.** `src/runtime/text.s` is untouched and a
test asserts it; the CHR image is byte-identical; `Q_BUDGET_WORLD` is still 84.

---

## 6. Verification — §5

<!-- VERIFICATION -->

---

## 7. ROM identity

<!-- ROMS -->

---

## 8. Scope

**Stopping at the M2-B architectural review gate.** Not begun: M2-C,
party-state allocation, combat, audio, memory overlays. **No owner visual
evaluation is required** — §6 — and the production ROM still has no caller for
the renderer, so its appearance is unchanged.
