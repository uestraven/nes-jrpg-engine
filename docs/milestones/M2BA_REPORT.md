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

Every item below was executed and its result observed. §5 authorises targeted
verification, and **the authoritative full gate is deferred to M2-C** by §5's
own allowance — so what is here is the targeted set, named precisely.

### Targeted tests

| | |
|---|---|
| `tests/test_emulated_text.py`, whole file | **45 / 45**, 0 failed — M2-B's 22 plus **23 new** |
| host text and font classes | **28 / 28** — M2-B's 19 plus **9 new** |
| **new tests total** | **32** |

The 23 new emulated tests are `EmulatedProductionTextColumnBounds` (17) and
`EmulatedProductionTextFillBudget` (6); the 9 new host tests are
`HostTextColumnBoundAndFillAccounting`.

**§2's checklist, and where each item is covered:**

| §2 requires | Covered by |
|---|---|
| column 32 rejected | `test_column_32_is_refused`, + forced blank |
| column 255 rejected | `test_column_255_is_refused`, + forced blank |
| invalid columns on row 29 | `test_column_32_on_row_29_is_refused`, `…255_on_row_29_at_length_one…`, `…16_character_write_at_column_32_on_row_29…` |
| invalid rows | `test_an_invalid_row_is_still_refused` — rows 30, 31, 200, 255 |
| requests crossing a row boundary | `…crossing_a_row_boundary_is_still_refused`, `…a_string_crossing…` |
| strings, decimal and clearing, **both modes** | all three emitters; `wtext_dec8` and `wtext_dec16` have their own cases |
| rejected ⇒ carry set | asserted on every rejection |
| rejected ⇒ right counter | `wtext_bad` +1 **and** `wtext_refused` +0, both directions |
| rejected ⇒ queue unchanged | `ppubuf_len` compared across the call |
| rejected ⇒ no nametable or attribute change | **all 1,024 bytes of `$2000-$23FF`** compared, with no frame run between the snapshots |
| valid edges retained | column 31 row 29 × 1 (both modes), column 16 + 16 chars, `dec8` at column 29 row 29 |

**Two deliberate choices in that coverage.** The rejection oracle runs **no
frames** between its snapshots, because the probe rewrites its text rows every
frame and would otherwise change nametable 0 for reasons unrelated to the
request — `ppubuf_len` unchanged proves nothing was *queued* and the byte
comparison proves nothing was written *directly*, which covers both of
`wtext_emit`'s paths. And **forced blank is made real**: PPUMASK is written as
well as the `ppu_mask` shadow, because zeroing the shadow alone would take the
direct path with rendering still enabled, which invariant 4 forbids and which
would make the test describe something the hardware cannot do.

### Negative controls — all seven, both halves

`tools/run_farcall_controls.sh`, exit 0.

| Control | Must fail | Must still pass |
|---|---|---|
| **`break_wtext_column.py`** (new) | `test_column_32_on_row_29_is_refused` — **FAILED as required** | `test_an_invalid_row_is_still_refused` **and** `test_one_character_at_column_31_row_29_is_accepted` — **both passed** |
| `break_wtext_range.py` | the row-30 refusal — FAILED as required | the legal edge — passed |
| `break_wtext_base.py` | `EmulatedProductionText` — FAILED | `…TextLimits` — passed |
| `break_wtext_no_refusal.py` | `…TextQueuePressure` — FAILED | `…TextLimits` — passed |
| `break_farcall_no_restore.py` | the bank is restored — FAILED | the return value survives — passed |
| `break_farcall_wrong_bank.py` | the banked data read — FAILED | the bank is restored — passed |
| `break_farcall_return_context.py` | the return value survives — FAILED | the bank is restored — passed |

**The new control has TWO must-pass halves and they are the point.** 018-A put
the column bound in `wtext_cursor` while the row and wrap bounds stayed in
`wtext_check`, so removing the column bound must leave **every row case
passing** — which is precisely why the defect survived M2-B's 951-test gate,
stated as an executable fact rather than an explanation.

**`break_wtext_range.py` had to be re-anchored.** Its patch target quoted
comment text that 018-A rewrote, so it would have **failed to apply rather
than failed to discriminate** — reporting nothing useful. It now anchors on
the two instruction sequences, and a host test forbids prose anchors.

### Independent emulator — the authentic text item

| | |
|---|---|
| `make mesen-qualify --only world-text` | **exit 0, 16 checks, 0 failed**, 2.1 s |
| mode | **authentic**, 0 mutating calls |
| screenshot | `text-screen`, 4,510 bytes, **crc32 `332B5B6E`** |

The rendered output is unchanged by the correction, which is the expected
result: nothing the probe draws was ever out of bounds.

### Mapper-write timing

`tools/measure_water_vblank.py` on the corrected production ROM, across the
production route and synthetic states 0, 1 and 9 over 16 phase offsets.
Evidence: `evidence/m2b-text/prod_water_vblank_018a.txt`.

| | [M] |
|---|--:|
| rendering-enabled R0 animation writes | **1,308** |
| **writes outside vertical blank** | **0** |
| writes after a partial NMI drain | **0** |
| **minimum remaining vblank** | **111 cycles** (state 9) |
| per workload | route 113, state 0 115, state 1 113, state 9 **111** |

**Identical to M2-B and to M1-E.** The correction adds nine bytes to fixed
bank 63 and nothing to the NMI's path, so the 111-cycle cliff is unmoved —
and that is the figure an audio driver will have to fit inside.

### Determinism

| | |
|---|---|
| `make validate` | **exit 0** — complete second build, byte for byte |
| `make world-validate` | **exit 0** |

### What this verification is not

**The full 951-test gate was not re-run**, by §5's explicit allowance, and is
to be consolidated with M2-C. What ran is the text renderer's whole emulated
and host surface, every control, the authentic Mesen item, the timing
qualification and both determinism checks. **Every figure here is sampled**;
M1-D.0's fourth acceptance condition applies.

---

## 7. ROM identity

| | |
|---|---|
| M1 closure, owner-accepted | `2e14dbc32e542374928d1b1b62112da5cf67852e452fb211544c90eb2e402cfb` |
| after M2-A | `e61305e9098373ad13742e47198bb0a2343ee5b46c130b97f76328cd88ca8954` |
| after M2-B | `5b4c6ce44feeb86d695a8e581d9055c8367884115fc72870e1e186a798e8a779` |
| **after 018-A** | **`4e0cc61d71f36b5d35103aa411823a4041125fbdb091d0beece51eec4da12c53`** |
| the text fixture | `6918865d490f07f3fb20371ae5aecbfa66d60c93d12b034a9c4cf8ebdedacd31` |

**The other fixtures changed too, and that is correct**: `axis-fixture` and
`capacity-fixture` are recursive `$(MAKE) world` builds and so contain
`wtext.o`. Axis `cb8e09bb…`, capacity `f91c1945…`, probe `3a83e600…`.

**A confirmation worth recording.** The production ROM hash was
`4e0cc61d…` both before and after the commit, while the diagnostic ROM's
changed (`e681f27b…` → `fbe752ce…`). That is the documented asymmetry holding:
`build_id` is embedded only in `src/diagnostics/*`, so the diagnostic ROM
tracks the commit by design and the production ROM does not.

### Appearance

**Unchanged, and no owner visual evaluation is required** (§6). Nothing in the
production ROM calls the renderer, so the correction is nine bytes of
unreachable code. The `text-screen` screenshot is byte-for-byte the same
image as M2-B's — crc32 `332B5B6E` — because the demonstration probe never
made an out-of-bounds request.

---

## 8. Scope

**Stopping at the M2-B architectural review gate.** Not begun: M2-C,
party-state allocation, combat, audio, memory overlays. **No owner visual
evaluation is required** — §6 — and the production ROM still has no caller for
the renderer, so its appearance is unchanged.
