# Assignment 008-A — streaming hot-path optimization (Lever 0)

**Status: IN PROGRESS.** Sections are filled as the work is done; nothing here
is a claim until its evidence is recorded.

**Branch:** `m1d-streaming-optimization`, from `320e7fd`.
**Qualification baseline:** `320e7fd` (M1-D.0).
**Accepted world engine baseline:** `9161f6c` (M1-C, tag `m1c-complete`).
**Authorised scope:** Lever 0 only — hoist loop-invariant camera-coordinate
calculations out of the row path's staging loops. Both loops, per the
Independent Repository Review Addendum §1.

---

## 1. Pre-implementation data-flow investigation — §4

**Completed before any runtime file was modified.** `git log` shows this
document committed ahead of the change; the measurements below are from
`320e7fd`'s ROM.

### 1.1 The call counts, measured

An instruction-level counting probe over two clean `stream_row` invocations
(read-only; discards any invocation an NMI entered):

| Routine | Calls per row crossing | In the tile-staging loop | In the attribute-staging loop | Outside both |
|---|--:|--:|--:|--:|
| `cam_tile_col` | **48** | 32 | 16 | 0 |
| `cam_tile_row` | **50** | 32 | 16 | **2** |
| `vrow_reduce` | 1 | — | — | 1 |
| **coordinate calls total** | **98** | 64 | 32 | 2 |
| `world_tile_at` | 32 | 32 | — | — |
| `world_palette_at` | 16 | — | 16 | — |

**98 calls, confirming the addendum's count exactly.** My preliminary report
described only the 64 in the tile loop and attributed the whole 4,723-cycle
coordinate cost to them. That was wrong: **the attribute loop's 32 calls and
the 2 outside are 34 of the 98**, and they account for about 1,632 cycles of
the 4,723 that the preliminary estimate silently assigned to the tile loop.

Per-call cost, from the profile: 2,304 ÷ 48 = **48 cycles** for
`cam_tile_col`; 2,400 ÷ 50 = **48 cycles** for `cam_tile_row`. Both are
`lda`/`sta` pairs plus three shift-pairs — six instructions, as the source
comment says.

### 1.2 The two routines, in full

```asm
.proc cam_tile_col            .proc cam_tile_row
        lda cam_x                     lda cam_y
        sta str_tmp0                  sta str_tmp1
        lda cam_x + 1                 lda cam_y + 1
        sta str_tmp2                  sta str_tmp3
        lsr str_tmp2                  lsr str_tmp3
        ror str_tmp0                  ror str_tmp1
        lsr str_tmp2                  lsr str_tmp3
        ror str_tmp0                  ror str_tmp1
        lsr str_tmp2                  lsr str_tmp3
        ror str_tmp0                  ror str_tmp1
        rts                           rts
.endproc                      .endproc
```

### 1.3 The eight questions §4 requires answered

**1. Derived exclusively from the relevant camera coordinates?**
**Yes.** `cam_tile_col` reads `cam_x` and `cam_x+1` and nothing else;
`cam_tile_row` reads `cam_y` and `cam_y+1` and nothing else. Each is a pure
16-bit logical shift right by 3 — a pixel-to-tile divide — of one camera axis.
No table, no map state, no mapper state, no PPU state.

**2. Do those camera coordinates remain invariant through the staging loops?**
**Yes, and the reason is structural rather than incidental.** `cam_x` and
`cam_y` are written in exactly six places, all in `src/world/camera.s`
(lines 234–247 and 297–310), all inside `camera_update`. The main loop is

```
wait_frame → handle_input → player_update → ent_update_all
           → camera_update → stream_update → camera_commit → draw
```

so `camera_update` has already finished before `stream_update` — and therefore
before `stream_row` — is entered, and cannot run again until the next frame.
**Nothing in the `stream_row` call tree writes either variable**, verified by
grep over all of `src/world/`. `camera_commit` copies `cam_x` to
`cam_shown_x`; it does not modify `cam_x`, and it runs after streaming.

**3. Does any iteration need an independently recalculated coordinate?**
**No.** Both loops derive their per-iteration value *from* the invariant one:

* The tile loop computes the world column as `c0 + 1 + str_i` and the world row
  as `r0 + 30` (south) or `r0` (north). `str_i` is the loop variable; `c0` and
  `r0` are not.
* The attribute loop computes the window member as
  `c0 + 1 + ((str_vcol − (c0+1)) mod 32)` and the same world row. `str_vcol`
  is the loop variable.

Every iteration wants the *same* `c0` and `r0`. The recomputation exists only
because each iteration destroys them — §1.4.

**4. Side effects required by subsequent operations?**
**Yes, and this is the crux of the change.** Each routine's "side effect" *is*
its return mechanism: `cam_tile_col` returns `c0` in `str_tmp0` (low) and
`str_tmp2` (high); `cam_tile_row` returns `r0` in `str_tmp1` and `str_tmp3`.
Those are precisely the locations `world_tile_at` and `world_palette_at` read
their inputs from. So a hoist cannot simply delete calls — **the consumers must
be changed to load from the cache instead**, which is why §4 says to inspect
the consumers and not only the two routines.

**5. Register and temporary-memory clobbers.**

| Routine | Clobbers | Preserves |
|---|---|---|
| `cam_tile_col` | **A**, `str_tmp0`, `str_tmp2` | X, Y, all `tmp*`, `str_tmp1`, `str_tmp3`, every flag consumer relies on |
| `cam_tile_row` | **A**, `str_tmp1`, `str_tmp3` | X, Y, all `tmp*`, `str_tmp0`, `str_tmp2` |
| `world_tile_at` | A, X, Y, `ptr`, `tmp0`, `tmp1` | **all `str_tmp*`** — it only reads them |
| `world_palette_at` | A, X, Y, `ptr`, `tmp0`, `tmp1` | **all `str_tmp*`** — it only reads them |
| `attr_index`, `attr_shift` | A, X, Y, `ptr`, `tmp0`, `tmp1` | all `str_tmp*` |
| `attr_set_owner` | **A only** | everything else |

The source comment above the two routines is the key piece of existing
evidence, and it is worth quoting because its premise is correct and its
conclusion does not follow:

> Recomputed on demand rather than held in scratch. `stream_attr_apply`
> clobbers `tmp0`-`tmp7` on its way through the update queue, so a loop cannot
> keep the camera position there, and six instructions is cheaper than the
> bookkeeping.

**`tmp0`-`tmp7` is indeed an unusable home for the cache** — the queue path
destroys it. That rules out one storage choice; it does not rule out caching.
And "six instructions is cheaper than the bookkeeping" is true per call and
false at 98 calls: six instructions × 98 is 4,704 cycles, 15.8% of a frame.
**The comment is not wrong about the hazard, it is wrong about the arithmetic**,
and the measurement is what makes that visible.

**6. Can the cache be overwritten by resource-decoding routines?**
**Not if it is given dedicated storage, and that is why it will be.**
`world_tile_at` and `world_palette_at` only *read* `str_tmp*`; they do not
write it. But both staging loops overwrite `str_tmp0`-`str_tmp3` themselves
(§1.4), so the cache cannot live there. Four dedicated zero-page bytes are
written by nothing except the hoist itself. The only bulk write that touches
them is `reset_handler`'s deterministic clear of all 2 KiB, which runs once at
boot before any streaming.

**7. Can NMI execution invalidate the cache?**
**No, on three independent grounds.** The NMI handler uses `nmi_tmp0`-`nmi_tmp3`
exclusively — `CLAUDE.md` invariant 3 requires it and a test enforces it — so
it touches neither `str_tmp*` nor any new zero-page cache variable. It does not
write `cam_x` or `cam_y`; it writes the PPU scroll registers from the
`scroll_x`/`scroll_y` shadows that `camera_commit` already published. And the
cache's lifetime is one `stream_row` invocation, entirely within one main-thread
frame, so no value survives into a frame whose camera differs.

**8. Both upward and downward row-streaming paths.**
Both use the same `c0` and the same `r0`; they differ only in what they *add*
to `r0` — `+ SCREEN_TILES_Y` travelling south, nothing travelling north, under
`str_dir`. The hoist caches `r0` before that addition, so both paths are served
by one cached value and the direction test is untouched. Profiling confirms the
two directions cost the same to the cycle (21,952 both ways), which is
consistent with them executing the same number of calls.

### 1.4 Why the recomputation exists: each iteration destroys its own inputs

**Tile-staging loop**, per iteration:

| Step | Effect on the cached values |
|---|---|
| `jsr cam_tile_col` | `str_tmp0:str_tmp2` = `c0` |
| `adc #1`, then `adc str_i` | **`str_tmp0` is now the world column — `c0` destroyed** |
| `jsr cam_tile_row` | `str_tmp1:str_tmp3` = `r0` |
| `adc #SCREEN_TILES_Y` (south) | **`str_tmp1` is now the world row — `r0` destroyed** |
| `jsr world_tile_at` | reads all four; writes none of them |

**Attribute-staging loop**, per iteration — it destroys them *twice*:

| Step | Effect |
|---|---|
| `jsr cam_tile_col` | `str_tmp0:str_tmp2` = `c0` |
| `adc #1 → str_winbase`; member resolution; `adc str_winbase` | **`str_tmp0` destroyed** |
| `jsr cam_tile_row`; `adc #SCREEN_TILES_Y` | `r0` computed then **destroyed** |
| `jsr world_palette_at` | reads them |
| `lda str_vcol → str_tmp0`; `lda str_row_phys → str_tmp1` | **destroyed again**, now holding attribute-grid coordinates for `attr_index`/`attr_shift` |

So the loops recompute because they consume their inputs in place. **The fix is
to hold `c0` and `r0` somewhere the loops do not write, and load from there.**

### 1.5 The data-flow argument, stated once

> `c0 = cam_x >> 3` and `r0 = cam_y >> 3` are pure functions of two variables
> that no code in the `stream_row` call tree writes, and that only
> `camera_update` — which has already returned — can write. Every one of the 98
> call sites wants the same two values. Therefore computing them once per
> `stream_row` invocation and reading the results from storage that neither
> staging loop nor any routine they call writes is **behaviourally identical**
> to recomputing them, and the only observable difference is elapsed time.

The claim is conditional on the cache's storage not being written by anything
else, which §1.3 item 6 establishes for dedicated storage and which §2 records
as an explicit allocation.

### 1.6 What is NOT invariant, and is therefore not hoisted

Named so that the boundary of the change is explicit:

| Quantity | Why it stays per-iteration |
|---|---|
| the world column `c0 + 1 + str_i` | depends on the loop variable |
| the window member `c0 + 1 + ((str_vcol − (c0+1)) mod 32)` | depends on the loop variable |
| `str_winbase` (`c0 + 1`, low byte) | **invariant**, but it is a single `adc` from the cached `c0`; hoisting it as well is a second-order saving and is included, since it costs nothing extra |
| the world row `r0 + 30` or `r0` | invariant *within one direction*, but it is one `adc` from the cached `r0`. **Not** pre-added into the cache, because the cache must serve both the pre-addition consumers (`world_tile_at`, which wants the final row) and nothing else; keeping the cache at `r0` and adding per use preserves the existing arithmetic exactly |
| `attr_set_owner`'s ownership decision | reads `cam_x` directly; invariant too, but it is called at most once per crossing and costs 27 cycles. **Left alone** — §3 of the assignment forbids changing attribute ownership |
| `str_row_phys`, `str_vcol`, `str_i` | loop variables |
| the physical row (`vrow_reduce`) | computed once already |

**Nothing about attribute ownership, queue semantics or presentation scheduling
is touched**, as §3 and the addendum §1 both require.
