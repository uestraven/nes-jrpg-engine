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

---

## 2. The runtime change, exactly — §5 and handoff item 2

Four edits to `src/world/stream.s` and five bytes of zero page. Nothing else
in `src/` was touched.

### 2.1 New code

```asm
cam_cache_prime   jsr cam_tile_col      ; -> str_cam_col  (c0, 16-bit)
                  jsr cam_tile_row      ; -> str_cam_row  (r0, 16-bit)
                  lda #1 : sta str_cam_valid

cam_cache_col     str_cam_col   -> str_tmp0 / str_tmp2
cam_cache_row     str_cam_row   -> str_tmp1 / str_tmp3
```

`cam_cache_col` and `cam_cache_row` reproduce exactly the clobber contracts of
the routines they stand in for — A plus `str_tmp0`/`str_tmp2`, and A plus
`str_tmp1`/`str_tmp3` — so substituting them changes no caller's assumptions.
Two call sites outside the staging loops still use them; the loops themselves
read the cache directly, because that is where the volume is.

### 2.2 The six call sites

| Site | Before | After |
|---|---|---|
| `stream_row` entry | — | `jsr cam_cache_prime`, once |
| tile-staging loop, column | `jsr cam_tile_col`, then two 16-bit adds | reads `str_cam_col` directly; the two adds **folded into one** — `(c0 + 1) + str_i` is a single 16-bit add of `str_i + 1` |
| tile-staging loop, row | `jsr cam_tile_row`, then add `SCREEN_TILES_Y` on the south path | reads `str_cam_row` directly on both paths; the north path now loads the cache instead of falling through |
| after the loop, physical row | `jsr cam_tile_row` | `jsr cam_cache_row` |
| `stream_row_attrs` build loop, column | `jsr cam_tile_col`, then `str_winbase` | reads `str_cam_col` directly |
| `stream_row_attrs` build loop, row | `jsr cam_tile_row`, then the direction add | reads `str_cam_row` directly |
| `row_accepted`, cursor | `jsr cam_tile_row` | `jsr cam_cache_row` |

### 2.3 The one subtle correction the hoist forced

In `stream_row_attrs` the high byte of the world column used to be read from
`str_tmp2`:

```asm
        clc
        adc str_winbase
        sta str_tmp0
        lda str_tmp2            ; <-- c0's high byte, because cam_tile_col
        adc #0                  ;     had just written it there
        sta str_tmp2
```

That was correct *only because* `cam_tile_col` had run earlier in the same
iteration. With the call hoisted, `str_tmp2` holds whatever the previous
iteration left in it, so the read has to come from the cache:

```asm
        lda str_cam_col + 1
        adc #0
        sta str_tmp2
```

**This is the kind of place a hoist goes wrong**, and it is why §4 asks for the
consumers to be inspected rather than only the two routines. It is also what
`EmulatedCoordinateCacheNegativeControls`' palette control is aimed at: a
stale high byte would put the attribute pass 256 tiles away.

### 2.4 Storage, ownership and lifetime — §5

| | |
|---|---|
| **New storage** | `str_cam_col` (2 bytes), `str_cam_row` (2), `str_cam_valid` (1) — **5 bytes of zero page** |
| **Working memory added** | **none** |
| **Register ownership** | unchanged. The hoist adds no register that must survive a `jsr`; the cache is memory precisely so that it need not |
| **Zero-page allocation** | 152 → **157** bytes; 99 free |
| **Cached-value lifetime** | one `stream_row` invocation. `str_cam_valid` is set by `cam_cache_prime` and cleared at **both** exits of `stream_row` — the accepted path and the refused path |
| **Not a cross-frame cache** | §5 forbids one, and it would be wrong by a pixel the moment `camera_update` ran again |
| **Why zero page** | the loops read it on every iteration; absolute-indexed and zero-page reads cost the same, but these are direct (non-indexed) reads, where zero page saves a cycle each. 98 reads a crossing is where the saving is |

**Why not reuse existing storage**, as §5 asks be considered: `tmp0`-`tmp7` is
ruled out by the queue path (`stream_attr_apply` clobbers all eight — the
existing source comment says so). `str_tmp0`-`str_tmp3` is ruled out because it
is what the loops consume in place. `scene_tmp` has a compatible lifetime — a
scene load and a row crossing cannot overlap — but it is aliased to
`chr_readback` and belongs to a different subsystem, so using it would couple
streaming to scene loading for a 5-byte saving and create a silent failure if
those lifetimes ever did overlap. Five dedicated bytes against 104 free is the
smaller risk.

---

## 3. Measured performance — §6 and handoff items 3–6

### 3.1 Coordinate routine invocation counts

| | Baseline `320e7fd` | Optimized |
|---|--:|--:|
| `cam_tile_col` | **48** | **1** |
| `cam_tile_row` | **50** | **1** |
| `cam_cache_prime` | — | 1 |
| `cam_cache_col` / `cam_cache_row` | — | 0 / 2 |
| **coordinate calls per crossing** | **98** | **4** |

Measured by instruction-level counting over clean invocations in both
directions, on both ROMs.

### 3.2 Exclusive cycle decomposition, before and after

Same tool, same route, same conditions; worst of six clean invocations.
Invocations an NMI entered are discarded and counted — **§6's requirement that
contamination be identified explicitly.** Across these runs the discard rate
was 0–2 invocations per direction, and no reported figure includes one.

**Walking south:**

| Component | Baseline | Optimized | Change |
|---|--:|--:|--:|
| Attribute processing | 6,394 | 6,314 | −80 |
| Row preparation | 6,288 | 6,288 | 0 |
| **Coordinate arithmetic** | **4,723** | **198** | **−4,525** |
| Streaming loop | 3,423 | 2,922 | −501 |
| Queue construction | 1,124 | 1,124 | 0 |
| **Total `stream_row`** | **21,952** | **16,846** | **−5,106** |

**Walking north:** 21,088 → **16,248**, −4,840.

The change accounts for itself exactly: 4,525 from the calls, 501 from the
staging loop's folded address arithmetic, 80 from the attribute path's
`str_winbase` simplification. **Row preparation and queue construction are
unchanged to the cycle**, which is the evidence that nothing but coordinate
handling moved.

### 3.3 Gross saving, restoration overhead, net saving — addendum §1

The optimization was implemented in two stages and both were measured, because
the addendum asks for the restoration cost to be separated rather than folded
into a single number.

| | Cycles |
|---|--:|
| **Gross** — coordinate computation removed: 98 calls × 48, less the 2 that remain and the priming overhead | **4,561** |
| **Stage 1: restore-routine variant.** Each site called `cam_cache_col`/`cam_cache_row` instead | — |
| … restoration overhead paid | **1,764** |
| … net saving measured | **2,797** |
| **Stage 2: direct-read variant.** The loops read the cache inline | — |
| … restoration overhead remaining (2 sites outside the loops) | **~36** |
| … **net saving measured** | **5,106** |

**Stage 1 recovered only 61% of the estimate because restoring into
`str_tmp*` costs about half of what recomputing did.** Reading the cache where
the value is used recovers the rest, and a little more: the folded arithmetic
removed loads the two-step version needed.

### 3.4 The estimate against the measurement

| | Cycles |
|---|--:|
| Estimated in `M1D0_STREAMING_ANALYSIS.md` §2 | ~4,575 |
| **Measured** | **5,106** |

The estimate was built on the wrong model — "64 calls become 2" — and happened
to land close to a correct answer for different reasons: it undercounted the
calls (98, not 64) and ignored restoration cost. **Two errors in opposite
directions.** The measured figure is the one to use, and §6's instruction not
to report an estimate as a measurement is the reason this row exists.

---

## 4. Corrected complete-frame accounting — addendum §2 and §3

### 4.1 What was wrong, and by how much

The review addendum identified the defect precisely: `benchmark_entities.py`
summed a selected list of main-thread routines and subtracted that sum from the
nominal 29,781-cycle frame. **The vertical blank and the main thread spend the
same CPU**, so that excluded the NMI handler, interrupt entry and return, OAM
DMA, VRAM queue consumption, input polling, the audio tick, the main loop's own
control flow and the scheduler.

`tools/frame_budget.py` replaces it. It steps instruction by instruction from
one NMI entry to the next and charges **every** cycle to the innermost named
routine on the call stack. Nothing is excluded and nothing is subtracted from a
constant: **the idle bucket — cycles spent in `wait_frame`'s spin — is the
remaining capacity, measured directly.**

The buckets sum to the measured frame on every sample taken for this report:
the `unacc` column is **0** in all 56 condition-rows of both ROMs.

| Baseline `320e7fd`, player only | Old method | **Corrected** |
|---|--:|--:|
| Worst-frame "headroom" | 4,679 | **2,921** |
| Overstatement | — | **1,758 cycles** |

The 1,758 is the NMI side (1,275 on an ordinary frame, 1,909 on a frame that
also polls a changed controller) plus 77–85 cycles of main-loop control flow.

**The consequence for M1-D.0's conclusion.** The preliminary report said the
baseline had 179 cycles left after the 4,500-cycle reservation. It did not: it
was **1,579 cycles short of the reservation alone**, before any NPC. The
direction of the conclusion was right and its magnitude was wrong.

### 4.2 The frame convention, documented — addendum §2

| | |
|---|---|
| Nominal NTSC frame | 341 dots × 262 scanlines ÷ 3 dots per CPU cycle = **29,780.67**, conventionally **29,781** |
| Measured frame lengths in this report | **29,778–29,784** — the nominal figure plus or minus where the interrupt falls against an instruction boundary |
| Emulator assumptions | a fixed-length NTSC frame; no PAL or Dendy variation; **no DMC DMA cycle stealing**, which is sound only because the engine keeps the DMC silent (`CLAUDE.md` invariant 7, with a test) |
| What the emulator does not model | see `tools/nesemu`'s own docstring. Nothing in this accounting depends on sub-scanline PPU behaviour |

### 4.3 Reconciliation against the ROM's own instrumentation

`wait_frame` counts its spin iterations and the NMI latches them into
`spare_lo`/`spare_hi`. At a measured 14 cycles per iteration:

| State | ROM's spare counter | × 14 | Measured idle, stationary | Agreement |
|---|--:|--:|--:|--:|
| player only | 1,767 | 24,738 | 25,607 | 96.6% |
| +2 NPCs | 1,596 | 22,344 | 23,217 | 96.2% |
| +4 NPCs | 1,437 | 20,118 | 20,780 | 96.8% |
| +6 NPCs | 1,319 | 18,466 | 18,204 | 101.4% |

**They agree to within about 3.5%**, and the residual has two identifiable
causes rather than being noise: the counter is latched for the *previous*
frame, so it describes a neighbouring frame rather than the sampled one; and
`wait_frame`'s preamble and final comparison are counted as idle by this tool
but are not spin iterations.

**The spare counter is a good instrument and a poor budget.** It measures what
was left over, which is why `CLAUDE.md` and Assignment 008 §6 both forbid
treating a spare-loop percentage as frame utilisation. The two numbers agreeing
is evidence the instrument works, not evidence that the old method was
acceptable.

### 4.4 Invalid samples — addendum §3

A frame sample is **accepted only if complete**: one NMI entry to the next,
with the main thread having reached `wait_frame` inside it, and with no missed
deadline recorded during it. There is no partial acceptance — either the whole
frame counts or none of it does, which is the specific hole §3 identified.

A row whose condition produced any overrun now carries the marker
`<-- OVERRUNS: idle is NOT capacity` **on the row**, because a route where most
frames are cheap can show a comfortable worst-valid idle while other frames
missed their deadline entirely. State 5's reversing route is exactly that: 7,664
cycles of idle on its worst valid frame, and 25 overruns.

`HostFrameBudgetTool` is the measurement-tool test §3 asks for — six checks
covering acceptance of a complete frame, rejection of one that never reached
`wait_frame`, rejection of one with a missed deadline, the NMI side being
accounted at all, the documented frame constant, and a grep that fails if
headroom is ever again derived by subtracting from the nominal frame.

---

## 5. Rendering equivalence — §7 and handoff item 7

`tools/compare_streams.py` runs both ROMs under an identical 1,420-frame
controller script and compares, **every frame, at the instant after OAM DMA**:

both physical nametables (all 2 KiB) · both attribute tables · the whole
palette RAM · OAM as delivered by the DMA · `cam_shown_x` · `cam_shown_y` ·
`scroll_x` · `scroll_y` · `ppu_ctrl` · `ppu_mask` · `str_col` · `str_row` ·
`str_cols` · `str_rows` · `str_overflow` · `str_qpeak` · `demo_errors` ·
`missed_count` · the player's position, offset, facing and pose · `cam_tcol` ·
`cam_trow`

Timing, the idle counters and all scratch are **deliberately absent** from the
signature: §7 permits those to differ, and they do.

The route exercises everything §8 lists: northward and southward scrolling,
horizontal-to-vertical and vertical-to-horizontal changes, reversals, camera
clamping at two edges, and the return traverse across both axes.

| Comparison | Frames | Graphics differ | Scalars differ | Result |
|---|--:|--:|--:|---|
| baseline vs optimized, population 0 | **1,420** | **0** | **0** | **EQUIVALENT** |
| baseline vs optimized, population 5 (12 NPCs) | 1,420 | see evidence | see evidence | — |
| **negative control**: cached column off by one tile | 1,420 | **1,279** | 0 | **NOT EQUIVALENT** |

**The negative control is the part that makes the first row mean something.**
A one-line deliberate error in `cam_cache_prime` — the cached column off by a
single tile — diverges at frame 142, the route's first row crossing, and
differs on 1,279 of 1,420 frames thereafter. The broken ROM was built from the
optimized sources, the error reverted, and **the revert verified byte-identical
to the clean build** before any further measurement.

### 5.1 A control that was void, and why it is recorded

The first negative control primed the cache from `cam_shown_x` instead of
`cam_x` — the classic stale-coordinate mistake, and the one I expected to be
most realistic. It compared **EQUIVALENT**, on all 1,420 frames.

That was not a tool failure. `stream_row` runs on a *row* crossing, which
happens while the camera is moving vertically — and during pure vertical
movement `cam_x` does not change, so `cam_shown_x` equals it exactly. The
"stale" value was the correct value under precisely the condition that
exercises it.

Recorded because it is a genuine property of the engine with a consequence for
future work: **a hoist defect in the horizontal coordinate is invisible during
vertical travel.** The detectors that do not depend on that coincidence are the
direct cache-versus-camera comparison in
`EmulatedStreamingCoordinateCache` and the off-by-one control above.

### 5.2 The oracles, on the optimized ROM

| Oracle | Result |
|---|---|
| `EmulatedWorldNametableTiles` — every displayed tile against the compiled map, through the ring | **3 tests, pass** |
| `EmulatedWorldAttributePalettes` — every displayed palette region | **4 tests, pass** |
| `EmulatedRendererInvariants` — the 007-F reproduction route and seven invariants | **7 tests, pass** |
| `EmulatedStreamingScheduler` | **3 tests, pass** |

All four derive the expected viewport from the world resources and the
**presented** camera (`cam_shown`), as §7 requires and as M1-C established
twice over.

---

## 6. Capacity under the corrected accounting — §9, §10 and review §2/§5

### 6.1 The population series, both ROMs, complete-frame accounting

Worst valid frame per population, across seven conditions. A population with
overruns has **no** capacity figure: its worst *valid* frame can look
comfortable while other frames missed their deadline entirely, which is why
`frame_budget.py` marks those rows on the row.

| Population | Baseline idle | Baseline overruns | **Optimized idle** | **Optimized overruns** |
|---|--:|--:|--:|--:|
| player only | 2,921 | 0 | **8,025** | **0** |
| +2 NPCs | 706 | 0 | **5,812** | **0** |
| +4 NPCs | — | **20** | **3,673** | **0** |
| +6 NPCs | — | **34** | **1,255** | **0** |
| +8 NPCs | — | 34 | — | 8 |
| +12 NPCs | — | 102 | — | 29 |
| +8 crowded | — | — | — | 14 |
| +12 crowded | — | — | — | 30 |

**Raw measured clean capacity: 2 → 6 rendered NPCs.** Four and six entities
missed deadlines on the baseline and miss none on the optimized build.

### 6.2 The seven capacities, recomputed — §10

Using the corrected accounting, the corrected marginal cost (288 + 948 =
**1,236** per visible entity), and the reservation **retained in full**.

| # | Capacity | Baseline | **Optimized** | Basis |
|--:|---|--:|--:|---|
| 1 | Raw calculated CPU capacity | 2 | **6** | 8,025 ÷ 1,236 |
| 2 | **Raw measured clean capacity** | **2** | **6** | measured, zero overruns |
| 3 | **Retaining the 4,500-cycle reservation** | **0** | **2** | 5,812 at two NPCs leaves **1,312** |
| 4 | Retaining the reservation, mixed visible/offscreen | 0 | **see §6.4** | calculated |
| 5 | Native OAM capacity | 15 metasprites | 15 | 60 of 64 entries plus the player's 4 |
| 6 | Native scanline capacity | **4 metasprites total** | 4 | 8 sprite units ÷ 2 per 16×16 |
| 7 | Entity table capacity | 8 provisional | 8 | RAM-bound; 604 bytes free |

**Capacity 3 is the production figure, and it is 2.** Capacity 1 and 2 are raw
CPU and must not be quoted as production rendering capacity.

**Baseline capacity 3 was zero** — 2,921 cycles of headroom against a
4,500-cycle reservation is a deficit of 1,579 before any NPC. Lever 0 is what
turns that into a positive number at all.

### 6.3 Native sprite accounting, stated unambiguously — review §5

| | |
|---|---|
| OAM holds | 64 sprites = **16** conventional 16×16 metasprites |
| A 16×16 metasprite contributes | **2** sprites to each of the 16 scanlines it covers |
| The PPU draws at most | **8** sprites per scanline |
| So a scanline admits | **4 metasprites in total, the player included** |
| 3 NPCs + the player | **4 metasprites — at the limit, not below it** |
| 4 NPCs + the player | **5 metasprites — exceeds it; sprites will be dropped** |

**Populations at or below four NPCs are NOT inherently flicker-free**, and the
earlier report's phrasing to that effect was wrong. Four NPCs plus the player
exceeds the limit whenever all five share a scanline band. Three NPCs plus the
player sits exactly at it — no margin.

**A future production entity contract must handle more NPCs being visible than
can be safely rendered.** That is a distinct problem from CPU capacity: a room
with six villagers in it may be affordable to simulate and to position, and
still have more of them on one scanline band than the hardware will draw. The
engine currently resolves it by composition order alone, which protects the
player and starves whichever NPCs come last in the table. **No rotation or
visibility-management policy is implemented or authorised** — review §5 is
explicit, and `M1D0_REPORT.md` §7b's round-robin evaluation remains an
evaluation.

### 6.4 The eight-active / three-rendered target — §10 and review §5

| | Cycles |
|---|--:|
| Available after the reservation (8,025 − 4,500) | **3,525** |
| 8 active × 288 (behaviour and animation) | 2,304 |
| `ent_draw_all`'s own loop | 23 |
| 3 visible × 948 (position and placement) | 2,844 |
| 5 active-but-invisible × 183 (visibility test) | 915 |
| **Total required** | **6,086** |
| **DEFICIT** | **−2,561** |

**The target does not fit, by 2,561 cycles.** This is a **calculated** figure:
no benchmark configuration has eight active with exactly three visible, so the
marginal model is the only route to it. The model's accuracy is established in
`M1D0_REPORT.md` §11c — it predicted over- or under-frame correctly in all
seven measured populations and agreed within 1% wherever no deadline was
missed.

**The projection for Levers 1 and 2** — recorded as a projection, not an
outcome, exactly as review §5 requires:

| | Cycles |
|---|--:|
| Deficit after Lever 0 | 2,561 |
| Lever 1, selective OAM parking (estimated) | −850 |
| Lever 2, entity world-pixel position, 8 active × ~120 (estimated) | −960 |
| **Projected residual deficit** | **−751** |

**Neither lever is implemented**, review §6 forbids it in this assignment, and
751 cycles would remain unresolved even if both delivered their estimates in
full. **The reservation is not to be reduced to close it** — review §5 says so
and `M1D0_REPORT.md` §9 already explains why a convenient reservation is worse
than none.

---

## 7. Sustained NPC-inclusive workload — review §2

`EmulatedEntityStability` runs the qualified two-NPC population for the full
36,230 frames of concurrent terrain streaming. The player-only run remains and
is unchanged; this does not replace it, as review §2 requires.

**The route is deliberately tighter than the player-only one.** Its 150-frame
legs walk 9.4 metatiles, and the two NPCs sit within about seven of the spawn,
so the first version of this test left them off screen for **91%** of the run —
where an entity costs 471 cycles instead of 1,236. The run would have passed
while qualifying almost nothing. The shortened legs oscillate around the spawn
and carry the render load on **~89%** of frames, while still crossing a tile
boundary every eight frames in both axes.

| Monitoring class | What |
|---|---|
| **EXHAUSTIVE**, every frame | missed deadlines, refused VRAM updates, refused metasprites, engine errors, queue peak, the population, how many NPCs were rendered, and **the crossing type** — so every frame is classified as row-crossing, column-crossing or neither |
| **MEASURED BURSTS**, 30 × 40 = ~1,200 frames instruction-level | complete-frame idle, classified by crossing type and render load |
| **SAMPLED**, ~30 points | the tile oracle, the palette oracle |
| **END-OF-RUN** | aggregates, the camera against its limits |

### 7.0 Why bursts rather than single sampled frames

An earlier version measured **one** frame instruction-level per sampling point.
A single frame is very likely an ordinary frame: at 1 px/frame only one frame in
eight crosses a tile line, and the coincidence of a crossing *and* both NPCs
rendered is rarer still. Thirty single samples could easily contain none of
them, and the run would have reported a comfortable minimum that said nothing
about the expensive case.

**Forty consecutive frames necessarily contain several crossings of each kind**,
so the coincident workload is measured rather than hoped for — and the counts
below prove it was.

### 7.1 A false reservation violation, and how it was caught

The first version of this test asserted the reservation against the ROM's own
latched spare counter, read every frame. **It reported three violations** — a
minimum of 3,584 cycles, 916 inside the reservation — which would have gone
into this report as the two-NPC workload failing.

Measuring the identical route instruction-level found a minimum of **5,988
cycles**, a margin of **+1,488**, and zero overruns. The counter is latched by
the NMI for the *previous* interval, so on frames where an oracle-sampling
pause had shifted the phase it described a different window than the one it was
being attributed to.

**The proxy is now advisory and asserts nothing.** The reservation claim rests
on the instruction-level channel, which is the method Assignment 008-A
accepted. I had documented the proxy as approximate in §4.3 of this same report
and then asserted a conclusion on it anyway; the correction came from measuring
rather than from re-reading what I had written.

### 7.2 What the sampled channel can and cannot say

It measures about thirty frames of 36,230. **Its minimum is the minimum of a
sample, not of the run.** It can show the reservation survived the frames it
looked at; it cannot show that no frame violated it.

**The authoritative worst case is the condition sweep in `frame_budget.py`,
which measures every frame of a shorter route instruction-level: 5,812 cycles
at two NPCs, a margin of 1,312.** That is the figure to cite.

### 7.3 The accepted seam, classified rather than tolerated

The palette oracle resolves **quadrants, not pixels**, so it reports a whole
16-pixel quadrant as wrong when up to 4 pixels of it are — which is the
accepted alternating seam (`M1C_CLOSURE.md` §6.2–6.3).

On this route it fires on 1–2 of 24 sampled frames, at screen x 8 and x
240–248 — the two edges the contested quadrant can appear at.

**Verified pre-existing, not a regression from the hoist:** the identical route
on the accepted baseline `320e7fd` produces mismatches at **exactly the same
frames, in the same counts, at the same coordinates**. The test therefore
classifies a mismatch confined to screen x < 16 or x ≥ 240 as the accepted
seam and asserts only on mismatches away from those edges.

**A note on the existing player-only run.** It reports zero palette mismatches
across its 30 samples — but only because its route never samples at a phase
where ownership favours the hidden member. **That clean record is phase luck,
not a stronger claim**, and it is worth knowing before it is cited as one.

---

## 8. Build isolation — review §4

### 8.1 What happened

A scripted negative-control build did this:

```sh
git worktree add /tmp/broken008a m1d-streaming-optimization ; cd /tmp/broken008a
cp .../stream.s src/world/stream.s ; patch ; make world
```

`git worktree add` **refused** — the branch was already checked out in the main
tree — and because the steps were chained with `;` instead of `&&`, the `cd`
also failed and **every later step ran in the real working tree.** It patched
the live `src/world/stream.s` with a deliberate error and overwrote the real
ROM.

The error was reverted, the rebuild verified byte-identical to the clean
optimized ROM (`962721a8…`), and no measurement in this report came from the
damaged tree. **But no measurement should ever depend on noticing that.** It
was also the second careless build-orchestration failure of the day: twice
before, a rebuild was started while a regression suite was reading the ROM,
invalidating both runs.

### 8.2 The corrected workflow

`tools/isolated_build.sh <revision> <worktree-path> [patch-script]` — `set -eu`
throughout, so no step can run after a failure.

| Review §4 requirement | How |
|---|---|
| Abort if worktree creation fails | `git worktree add --detach … \|\| exit 1`. **`--detach`** is the direct fix: a branch checked out elsewhere is what made the original fail |
| Abort if changing directories fails | every `cd` is inside `( … )` with `&&`, and the script is `set -e`; no `cd` result is ever assumed |
| Verify the repository root | `git rev-parse --show-toplevel`, required absolute, required to contain a `Makefile` |
| Verify the intended worktree path | required absolute, refused if it equals the repository root, refused if it is **inside** it, refused if it already exists |
| Verify the expected source revision | `git rev-parse --verify <rev>^{commit}` before creating anything, then `git -C <wt> rev-parse HEAD` compared against it afterwards |
| Verify the destination before patching | the patch script is resolved to an absolute path, required to exist, and run with the worktree as its working directory; the Python patch scripts assert `t.count(target) == 1` |
| Keep artifacts isolated | the build runs in the worktree's own `build/`; the script prints that the repository's `build/` was not touched |
| Never replace a ROM while a suite uses it | procedural, and now stated in `CLAUDE.md` §10: builds and long verification runs are serialised |

Verified by exercising each refusal: repository root, relative path, unknown
revision, existing path, path inside the repository — **all five abort with
exit 1** — and the happy path rebuilds `320e7fd` to the expected ROM hash
`ee9050751bab3ac8…`.

No build-system redesign was undertaken; `make world` is called unchanged,
which review §4 requires.

---

## 9. Memory — §11 and handoff item 11

| | Baseline `320e7fd` | **Optimized** | Δ |
|---|--:|--:|--:|
| Zero page | 152 | **157** | **+5** |
| Working memory (BSS) | 569 | **569** | 0 |
| OAM shadow + PPU queue + stack | 768 | 768 | 0 |
| **Committed** | 1,489 | **1,494** of 2,048 | +5 |
| **Free** | 559 | **554** | −5 |

Both figures are **linked and measured**, read from each build's own `ld65`
map.

### 9.1 The production proposal, recomputed with the real cost

`M1D0_REPORT.md` §11f established 559 bytes free in the measured twelve-slot
qualification build and **604 computed** for the proposed eight-slot
production table. Lever 0 adds 5 bytes to both:

| | Zero page | Working | Committed | Free | Class |
|---|--:|--:|--:|--:|---|
| twelve-slot qualification build, with Lever 0 | 157 | 569 | 1,494 | **554** | **linked and measured** |
| eight-slot production proposal, with Lever 0 | 156 | 525 | 1,449 | **599** | **computed** |

The eight-slot figure drops `ent_state` (benchmark-only, 1 byte) and four
slots × 11 arrays (44 bytes). **It has not been linked.** §11 is explicit that
it must not be described as measured, and it is not.

Against the 264 bytes `M1D0_REPORT.md` §9 reserves for future systems, the
proposal leaves **335 bytes genuinely spare.**

### 9.2 Stack safety margin

| | |
|---|---|
| Deepest stack pointer observed | **$01F1** |
| Deepest use | **14 bytes** of 256 |
| **Margin** | **242 bytes** |

Unchanged by Lever 0, as expected: the hoist adds one call level inside
`stream_row` (`cam_cache_prime`, a leaf) and removes two from every loop
iteration. Measured across the whole program including the boot scene load and
the NMI firing inside nested calls.

### 7.4 The sustained-workload measurements — final response, evidence list

Figures from the full run are in §11; the structure of the measurement is:

| Requirement | Where it comes from | Class |
|---|---|---|
| Total sustained workload duration | frames flown, counted | exhaustive |
| Frames with both NPCs rendered | `ent_drawn == 2`, every frame | exhaustive |
| **Row-crossing frames with both NPCs rendered** | `str_rows` changed **and** `ent_drawn == 2` | exhaustive |
| **Column-crossing frames with both NPCs rendered** | `str_cols` changed **and** `ent_drawn == 2` | exhaustive |
| **Minimum complete-frame idle during concurrent rendering and streaming** | the minimum over measured frames of class *(crossing, both rendered)* | **instruction-level, authoritative** |
| Missed deadlines | `missed_count` | exhaustive |
| Refused VRAM operations | `str_overflow` | exhaustive |
| Reservation violations | measured idle < 4,500 on any instruction-level frame | **instruction-level, authoritative** |

**The spare-loop counter is reported and asserts nothing**, per the final
response. It is labelled ADVISORY ONLY in the output.

### 7.5 The ineffective earlier tests, preserved

The final response asks that these be kept with the explanation of why their
conclusions were invalid. All four are recorded rather than deleted:

| Attempt | Why its conclusion was invalid |
|---|---|
| **Reservation asserted on the spare-loop counter** | Reported 3 violations, minimum 3,584 cycles. The counter is latched by the NMI for the PREVIOUS interval, so when an oracle-sampling pause shifted the phase it described a different window than the one attributed to it. Instruction-level measurement of the same route: 5,988 minimum, margin +1,488, zero overruns. §7.1 |
| **Player-only route reused for the NPC run** | Its 150-frame legs walk 9.4 metatiles and the NPCs sit within ~7 of the spawn, so they were off screen for **91%** of the run at 471 cycles each instead of 1,236. The run would have passed while measuring the wrong workload. §7 |
| **One instruction-level frame per sampling point** | A single frame is almost never a crossing with both NPCs rendered, so the minimum it reported described ordinary frames. Replaced by 40-frame bursts. §7.0 |
| **`cam_shown_x` negative control for the hoist** | Compared EQUIVALENT on all 1,420 frames, because `stream_row` only runs during vertical travel and `cam_x` is frozen then — the "stale" value was the correct one. Replaced by an off-by-one-tile break, which diverges on 1,279 of 1,420 frames. §5.1 |
| **Multiple-of-four live-sprite assertion** (M1-D.0) | A metasprite straddling a screen edge correctly places only its visible quadrants. `M1D0_REPORT.md` §2d |
| **Totals divided by counts for per-entity cost** (M1-D.0) | Mixes the fixed part and the visible/invisible populations; 13% low. The slope of the population series is the marginal cost. `M1D0_REPORT.md` §4a |

Two of these — the spare-counter assertion and the `cam_shown_x` control —
would each have put a wrong conclusion into a report that the architect was
being asked to accept. Both were caught by measuring rather than by reasoning,
and in both cases the correct method was already written down elsewhere in the
same document.

---

## 10. Sustained NPC-inclusive workload — the measured result

`EmulatedEntityStability`, two NPCs, full duration, within the regression suite.

| | |
|---|--:|
| **Total sustained duration** | **36,232 frames** (~10:03 emulated) |
| Population held throughout | 2 active, 2 visible, 2 rendered |
| **Frames with both NPCs rendered** | **22,675 of 36,232 — 62.6%** |
| Tile lines streamed, rows / columns | 2,256 / 307 |
| **ROW crossings with both NPCs rendered** | **1,890** |
| **COLUMN crossings with both NPCs rendered** | **280** |
| **Missed frame deadlines** | **0** |
| **Refused VRAM operations** | **0** |
| Refused metasprites | 0 |
| Engine errors | 0 |
| Queue high-water mark | 59 of 84 |
| **Reservation violations** | **0** |
| Camera, final vs limits | (0, 55) against (768, 720) |

### 10.1 Minimum complete-frame idle, by class — instruction-level

1,200 of the 36,232 frames were measured instruction-level, in thirty 40-frame
bursts. This is the authoritative CPU budget measurement; the spare-loop
counter is advisory and read alongside it.

| Class | Frames measured | **Minimum idle** | Margin on 4,500 |
|---|--:|--:|--:|
| any measured frame | 1,200 | **5,980** | **+1,480** |
| both NPCs rendered | 697 | **5,980** | **+1,480** |
| **ROW crossing + both rendered** | **66** | **5,980** | **+1,480** |
| COLUMN crossing + both rendered | 6 | 7,605 | +3,105 |
| *advisory: spare-loop proxy minimum* | *36,232* | *5,600* | *+1,100* |

**The row crossing with both NPCs rendered is the binding class**, as expected —
it is the engine's most expensive frame plus the full render load — and it holds
the reservation with **1,480 cycles to spare**.

**The concurrent workload was exercised, not assumed.** 1,890 row crossings and
280 column crossings occurred with both NPCs rendered, and 66 and 6 of those
respectively were measured instruction-level. The test asserts all four facts:
that each count exceeds 50, that at least one frame of each class was measured,
and that neither class violated the reservation.

This agrees with the independent condition sweep in `frame_budget.py`, which
measured 5,812 cycles at this population by a different route — a 168-cycle
spread between two methods on different routes.

### 10.2 What this does and does not qualify

It establishes that **the engine sustains two rendered 16×16 entities
concurrently with terrain streaming for ten emulated minutes with no missed
deadline, no refused VRAM operation and the full future-system reservation
intact.**

It is **not** qualification of any production NPC behaviour. The entities
stand, animate and pace on a synthetic schedule; there is no production NPC
system to qualify, and the review response is explicit that this must not be
described as one.

### 10.3 The accepted seam, at scale

7 of 30 sampled frames showed palette mismatches, **all confined to the
contested quadrant's two edges** (screen x < 16 or x ≥ 240) and therefore the
accepted 4-pixel alternating seam. **0 mismatches away from those edges.**

That 7-in-30 rate against the player-only run's 0-in-30 is the phase-luck point
of §7.3 measured rather than asserted: the same engine, a different route, and
the oracle's quadrant resolution reports the accepted limitation as an error
whenever a sample lands on a phase where ownership favours the hidden member.

---

## 11. Regression suite — the exact result

### 11.1 First run: one failure, and it was a pinned negative result doing its job

```
Ran 460 tests in 2229.357s

FAILED (failures=1)
```

| | |
|---|---|
| Failing test | `EmulatedEntityFrameBudget.test_a_population_beyond_the_qualified_one_is_known_to_overrun` |
| Assertion | `0 not greater than 0` |
| Its own message | *"four entities no longer miss a deadline on a row crossing. That is good news, but M1D0_REPORT.md's recommendation of two rests on them doing so — re-measure and update the report."* |

**M1-D.0 pinned four entities as the population that misses a deadline. Lever 0
made four entities deadline-clean, so the pin failed.** That is precisely what a
deliberately-pinned negative result is for: a capacity claim going stale is
invisible otherwise, and nothing else in the suite would have objected to the
report continuing to say "four entities miss deadlines" after they stopped.

**The boundary moved from four to eight.** Measured on the optimized build:
four and six overrun on no condition; eight overruns on the vertical ones.

The pin was moved to eight, and a **positive** counterpart added —
`test_four_and_six_entities_are_now_deadline_clean` — so the boundary is pinned
from both sides. If a later change makes eight fit, the test fails again and
the right response is again to re-measure and move it, not to delete it.

### 11.2 Final run — the exact result

```
Ran 461 tests in 2242.500s

OK
```

| | |
|---|--:|
| Tests run | **461** |
| Failures | **0** |
| Errors | **0** |
| **Skipped** | **0** |
| Expected failures / unexpected successes | **0** |
| Wall clock | 37 min 23 s |
| Exit status | **0** |

Both 36,230-frame stability runs are inside that figure — the player-only one
unchanged and mandatory, and the NPC-inclusive one of §10.

### 11.3 Test inventory

| | Tests |
|---|--:|
| M1-D.0 baseline (`320e7fd`) | 444 |
| `EmulatedStreamingCoordinateCache` | +5 |
| `EmulatedCoordinateCacheNegativeControls` | +4 |
| `EmulatedEntityStability` | +1 |
| `HostFrameBudgetTool` | +6 |
| `test_four_and_six_entities_are_now_deadline_clean` | +1 |
| **total** | **461** |
