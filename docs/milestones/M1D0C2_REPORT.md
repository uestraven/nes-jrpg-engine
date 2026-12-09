# Assignment 008-C.2 — behaviour-definition caching (Lever 4)

Baseline **`285d542`**, ROM
`58eb9d9f5c1de7c47ea68c356736a969fd30b15eedcfcd290cde6159f502e669`.
Branch `m1d-behaviour-cache`.

**Scope: Lever 4 only.** Lever 2 and Lever 3 are deferred. The coordinate
architecture is not changed.

---

## 1. Pre-implementation register and flag analysis — §6

**Committed before any runtime file changed**, so the order is on the record.

### 1.1 The two call sites, and what X holds at each

```
ent_update_all:
slot_loop:
        ldx cnt1                    ; X := slot
        lda ent_flags, x
        and #ENT_F_ACTIVE
        beq next
        lda ent_step, x             ; X unchanged
        beq idle
        jsr step_advance
        jmp animate
idle:   jsr behaviour               ; <-- X = slot, PROVEN
animate:
        ldx cnt1                    ; X := slot
        jsr anim_advance            ; <-- X = slot, PROVEN
```

| Call site | X at entry | Established by |
|---|---|---|
| `behaviour` | **the slot index** | `ldx cnt1` at `slot_loop`; the three instructions between it and the `jsr` are `lda abs,x`, `and #`, `beq`, `lda abs,x`, `beq` — none writes X |
| `anim_advance` | **the slot index** | `ldx cnt1` on the instruction immediately before the `jsr` |

So **a dedicated-byte cache can be read with `lda ent_beh, x` at both sites
with no reload**, and the §11 projection's 4-cycle replacement is achievable.

`step_advance` clobbers X? No — it is entered with X = slot and uses it
throughout; it never writes X. That matters because `animate:` is reached
through `step_advance` as well as from `idle:`, and the `ldx cnt1` there
would otherwise be load-bearing. It is kept regardless: removing it would
make `anim_advance`'s precondition depend on `step_advance`'s internals.

### 1.2 What `def_byte_beh` clobbers, and who depended on it

```
def_byte_beh: ldx cnt1 / lda ent_def,x / ... / ldy #ENT_DEF_BEH / lda (ptr),y
```

| Resource | Effect |
|---|---|
| **A** | **the return value** — the behaviour byte |
| **X** | destroyed (`tax` on `ent_state` mid-routine), then *not* restored |
| **Y** | destroyed (`ldy #ENT_DEF_BEH`) |
| `tmp0`, `tmp1`, `ptr` | destroyed |
| flags | set by the final `lda`, or by `lda #ENT_BEH_STILL` on the free-slot path |

**X is the one that matters.** Four `ldx cnt1` reloads exist in the two callers
*only* because `def_byte_beh` destroyed X:

| Reload | Site | Needed after the cache? |
|---|---|---|
| `behaviour`, at `pace_v:` | after `jsr def_byte_beh`, `cmp`, `beq` | **no** — `lda ent_beh,x` / `cmp` / `beq` write neither X |
| `behaviour`, at `pace_h:` | the same | **no** |
| `behaviour`, after `jsr can_step` | `can_step` does its own `ldx cnt1` | **YES — keep.** This one is not ours |
| `anim_advance`, the POSE_STAND path | after `jsr def_byte_beh` | **no** |
| `anim_advance`, at `walking:` | reached from `bne walking` (X = caller's) and from `beq walking` (X unchanged) | **no** |

Four reloads become removable, 12 cycles. §6 permits removing a reload "only
where correctness is established and the change remains within the caching
scope"; these four exist *because* of the removed routine, which is exactly
that scope. The `can_step` reload is left alone.

### 1.3 Flag semantics are preserved exactly

Both call sites consume the value only through a `cmp` immediately after:

```
behaviour:     cmp #ENT_BEH_PACE / beq ... / cmp #ENT_BEH_PACE_V / beq ...
anim_advance:  cmp #ENT_BEH_ANIM / beq walking
```

`cmp` sets N, Z and C from its own comparison, so the flags `jsr
def_byte_beh` returned were **dead on arrival at both sites**. `lda ent_beh,x`
sets N and Z from the loaded byte and leaves C alone, where the `jsr`
returned with C from the `rts`'s caller-visible state — also dead, for the
same reason. **No flag the removal changes is read before being rewritten.**

### 1.4 The free-slot path, and why clearing the cache to zero is exact

`def_byte_beh` returns **`ENT_BEH_STILL` for a slot whose `ent_def` is
`ENT_FREE`**. `ENT_BEH_STILL` is **0**.

So `ent_init` writing **0** into every `ent_beh` slot reproduces that
behaviour byte-for-byte, and it is not a coincidence worth relying on
silently: it is asserted by a test, so that renumbering `ENT_BEH_STILL`
cannot quietly change what a free slot means.

**This path is not reachable today** — `ent_update_all` iterates
`0 .. ent_count-1` and skips any slot without `ENT_F_ACTIVE` — but it was
reachable in the routine being removed, and equivalence is the requirement.

### 1.5 The initialization point

`ent_set_state`'s spawn loop already holds the record open through `ptr` and
already reads `ENT_DEF_FLAGS` from it:

```
        ldy #ENT_DEF_FLAGS
        lda (ptr), y
        ora #ENT_F_ACTIVE
        sta ent_flags, x
```

Three instructions beside it, with X already the slot index and `ptr` already
pointing at the record:

```
        ldy #ENT_DEF_BEH
        lda (ptr), y
        sta ent_beh, x
```

`ldy #` 2 + `lda (ptr),y` 5 + `sta abs,x` 5 = **12 cycles per entity, once per
spawn.** No second pointer setup and no second layout selection.

### 1.6 The page-crossing question — §6

NESdev *CPU addressing modes* (read **2026-12-08**) lists absolute indexed
`a,x` as **"4+"** cycles and defines the plus: *"+ means add a cycle for write
instructions or for page wrapping on read instructions, called the "oops"
cycle"*, and *"Store instructions always have this "oops" cycle."*

So:

* **`lda ent_beh, x` is 4 cycles** — unless `ent_beh + X` crosses a page, in
  which case 5.
* **`sta ent_beh, x` is always 5 cycles**, which is what the spawn-time cost
  of §1.5 and the `ent_init` clear below are charged at.

With `ENT_MAX = 12` a 12-byte array straddles a page only if it starts in the
last 11 bytes of one.
The linked address is checked after the build and recorded in §2; if it
straddled, the declaration would be reordered rather than the cost accepted,
because a 1-cycle penalty on 2 of 16 reads is exactly the kind of thing that
makes a measured figure disagree with a projection for no visible reason.

### 1.7 What this means for the projection

| | Cycles |
|---|--:|
| Removed per call, measured (008-C.1) | **86** |
| Replacement, `lda ent_beh, x` | **4** (5 if page-crossing) |
| `jsr`/`rts` pair also removed | **12** |
| Redundant `ldx cnt1` reloads removed, per call that reaches them | 3 each, 4 sites |
| Added at spawn, per entity, once | **12** |

The 008-C.1 projection of 1,314 counted only the 86 → 4 change on 16 calls. It
did **not** count the `jsr`/`rts` pair or the four reloads, both of which this
analysis says also go. **The projection is therefore conservative**, and §12
reports what was actually measured rather than a revised projection.

---

## 2. The exact runtime changes — §21.1

Three source files, twelve bytes of RAM, one routine deleted.

### 2.1 `src/world/ram_world.s`

```asm
ent_beh:        .res ENT_MAX    ; cached ENT_BEH_*
```

Linked at **`$0634`–`$063F`** — one page, so §1.6's "oops" cycle never
applies and `lda ent_beh, x` is 4 cycles for every slot.

### 2.2 `src/world/world.inc`

`.global ent_beh`.

### 2.3 `src/world/entity.s`

| Routine | Change |
|---|---|
| `ent_init` | `sta ent_beh, x` added to the loop that already clears `ent_flags`. Zero is `ENT_BEH_STILL`, which is exactly what the removed routine returned for a free slot |
| `ent_set_state` | three instructions beside the existing `ENT_DEF_FLAGS` read: `ldy #ENT_DEF_BEH / lda (ptr), y / sta ent_beh, x`. 12 cycles per entity, once per spawn |
| `behaviour` | `jsr def_byte_beh` → `lda ent_beh, x`; the `ldx cnt1` at `pace_v:` and `pace_h:` removed |
| `anim_advance` | `jsr def_byte_beh` → `lda ent_beh, x`; both `ldx cnt1` reloads removed |
| `def_byte_beh` | **deleted**, 76 lines, replaced by a comment recording what its old header was right about |

**`ent_def` is retained.** It identifies the record, and nothing about this
change makes a definition index unnecessary. **`ENT_DEF_BEH` is retained** —
it is the field the cache is initialized from.

**What the old header was right about.** It argued that caching the six-byte
record would cost 72 bytes for a field read a few times a frame. That is
still true and still refused: **entire ROM definition records are not
cached.** One byte of the record is, because that byte is on the hot path and
the other five are not. The same header's estimate of "about 30 cycles" for
the derivation was low by nearly a factor of three — measured, it was **86**.

---

## 3. Cache ownership and initialization contract — §21.2, §5

| | |
|---|---|
| **Authoritative source** | the ROM definition record. `ent_beh` is a copy of one field of it |
| **Written with a real value** | **one place only** — `ent_set_state`'s spawn loop |
| **Cleared** | `ent_init`, to `ENT_BEH_STILL` |
| **Invalidation points** | **none.** There is no per-frame refresh and no staleness check |
| **Read** | `behaviour` and `anim_advance`, through `lda ent_beh, x` |

**The invariant:** for every active entity, `ent_beh` equals the behaviour
field of its associated ROM definition record.

**Why no invalidation is correct rather than merely convenient.** The
classification is a pure function of `ent_def` and `ent_state`. `ent_def` is
written only by `ent_init` (to `ENT_FREE`) and by `ent_set_state`;
`ent_state` is written only by `handle_input`, which calls `ent_set_state` on
the next instruction. `ent_set_state` respawns **every** slot. So the inputs
cannot change without the cache being rewritten.

### 3.1 Inactive slots

**Intentionally irrelevant, and cleared anyway.** `ent_update_all` iterates
`0 .. ent_count-1` and skips any slot without `ENT_F_ACTIVE`, so an inactive
slot's cached byte is unreachable. It is still cleared to `ENT_BEH_STILL`,
because that is what `def_byte_beh` returned for `ent_def == ENT_FREE` and
equivalence should not depend on the unreachability staying true.
`test_a_free_slot_caches_the_still_classification` pins both facts, including
that `ENT_BEH_STILL` is 0 — so renumbering the constant cannot quietly change
what a free slot means.

### 3.2 The future requirement

**Any production operation that changes an *instantiated* entity's behaviour
classification must write `ent_beh` at the same time.** A scripted NPC that
stops pacing, a cutscene that takes control, an interaction that changes a
villager into a merchant — each must update the runtime record explicitly.
There is deliberately **no** per-frame invalidation to catch an omission, and
no runtime check: the cost of one would be most of what the cache saves. The
protection is `EmulatedBehaviourCache`, which compares every active slot
against its ROM record across every population.

This is the one liability the design takes on, and it is stated here rather
than left to be discovered.

---

## 4. Register and flag preservation, as delivered — §21.3

§1 is the pre-implementation analysis; this is what the code does.

| | Before | After |
|---|---|---|
| X at `behaviour` entry | slot index, and `def_byte_beh` reloaded it internally | slot index, and **the routine now depends on it** — documented in its header |
| X at `anim_advance` entry | slot index, reloaded internally | slot index, **depended on** |
| A | the behaviour byte, from `lda (ptr), y` | the behaviour byte, from `lda ent_beh, x` |
| Y | destroyed by `ldy #ENT_DEF_BEH` | **untouched** |
| `tmp0`, `tmp1`, `ptr` | destroyed | **untouched** — the cache read needs no scratch at all |
| N, Z | set from the loaded byte | set from the loaded byte |
| C | whatever the `rts` left | **unchanged by the load** |

**The flags are safe because both call sites overwrite them immediately.**
Each consumes the value through a `cmp` on the next instruction, and `cmp`
sets N, Z and C itself. The flags `def_byte_beh` returned were dead on
arrival at both sites.

**The reload that was kept.** `ent_update_all`'s `animate:` label still does
`ldx cnt1` before `jsr anim_advance`, even though `step_advance` happens not
to write X. Removing it would make `anim_advance`'s precondition depend on
`step_advance`'s internals, which is a coupling worth 3 cycles. The reload
after `jsr can_step` is also kept: `can_step` really does destroy X.

**Four reloads removed**, 12 cycles, all four existing only because the
removed routine destroyed X.

### 4.1 Scratch discipline

`behaviour` and `anim_advance` no longer clobber `tmp0`, `tmp1` or `ptr`.
Their header comments were updated. This is a *relaxation* of their
contracts, so no caller can be broken by it — but the headers are the record,
and a future caller reading a stale "clobbers ptr" would reload for nothing.

---

## 5. Cache-versus-ROM oracle results — §21.4

`EmulatedBehaviourCache`, 11 tests. The oracle reads
`ent_bench_counts`, `ent_bench_layout` and the definition records **through
the CPU bus**, the same window the engine reads them through, and knows
nothing about `ent_set_state`.

| | |
|---|--:|
| Cached classifications verified against ROM records | **68** |
| Populations covered | **all 10** |
| Layout families covered | distributed, concentrated, sparse, sparse-moving |
| Behaviour classes observed in the cache | **all 4** — STILL, ANIM, PACE_H, PACE_V |
| Disagreements | **0** |

Covered, each as its own test: initial spawn; every population; switching
distributed ↔ crowded; switching stationary ↔ moving mixed; slot reuse;
population shrink then growth; a scene and map change; 600 frames of movement
and animation; a free slot's classification; and the obsolete routine's
absence from the sources and the linked symbol table.

**Correctness before the first entity update.** `§8` asks for this
specifically, so it is checked at `ent_update_all`'s **entry** on the first
frame after `ent_set_state` returns, found by stepping instruction by
instruction. A cache initialized one frame late would pass a check taken a
frame later and fails this one.

---

## 6. Entity-slot reuse results — §21.5

The 8 → 9 transition is the hardest case the fixture offers: the same eight
slots, a different layout, and **seven of the eight change classification**.

| Slot | State 8 | State 9 |
|--:|---|---|
| 0 | ANIM | **PACE_H** |
| 1 | ANIM | **PACE_V** |
| 2 | ANIM | ANIM |
| 3 | STILL | **PACE_H** |
| 4 | STILL | **PACE_H** |
| 5 | STILL | **PACE_V** |
| 6 | STILL | **PACE_V** |
| 7 | STILL | **PACE_H** |

Verified in both directions and repeatedly (8 → 9 → 8 → 9), and through the
shrink-then-growth sequence 12 → 2 → 12 → 2 → 12-crowded → 4 → 12. Zero
disagreements. The one slot that does not change is asserted to be in the
minority, so the test cannot pass on coincidence.

---

## 7. Negative-control results — §21.6, §9

Three builds, each produced by `tools/isolated_build.sh` from the candidate
revision with one deliberate defect patched in, each checked by
`tools/check_cache.py` with **both** detectors §9 requires.

| Control | Cache vs ROM | Entities that moved | Stepping frames | Entities that animated |
|---|--:|--:|--:|--:|
| **1. missing initialization** | **50 of 68** | 0 | 0 | 0 |
| **2. wrong field copied** | **67 of 68** | 1 | 77 | 1 |
| **3. stale on slot reuse** | **46 of 68** | 1 | 72 | 1 |
| **the candidate** | **0 of 68** | **7** | **470** | **8** |

ROM SHA-256 of each: `55ded346…`, `c85508c1…`, `b4b8894e…`. The repository's
own build was verified unchanged at `d2b6612d…` afterwards, and all three
controls were built in detached worktrees.

**Three genuinely different wrong answers**, which is why three were needed
and why none of them "leaves the effective behaviour unchanged":

1. **Missing** leaves every slot at `ent_init`'s zero, so everything reads
   STILL. Nothing paces, nothing animates — and **state 1 is correctly
   unaffected**, because its slots *are* STILL. 50 of 68, not 68 of 68.
2. **Wrong field** copies the signed spawn offset, so the cached
   "classification" is `$F2`, `$0A` and the like — values outside the
   enumeration entirely, which a `cmp` chain handles by accident rather than
   by design. It affects state 1 too (67 of 68), and **one slot's offset byte
   happens to be a valid class value, so one entity still paces.** Detected
   anyway: 1 mover against 7.
3. **Stale reuse** initializes only slot 0, so seven slots keep the previous
   population's class. **This is the shape the design is most exposed to**,
   because there is one initialization point and no invalidation point: an
   incomplete initialization is permanent and silent.

### 7.1 The suite-resident counterparts

`EmulatedBehaviourCacheNegativeControls`, 4 tests, keeps the detection
capability inside the suite by corrupting the cache in emulated RAM. They are
**instrumented** and could never be cited as authentic gameplay.

**One of them caught my own wrong assumption.** Zeroing the cache mid-run
still showed two entities moving over eighteen stepping frames, and I first
recorded that as a failure. The ROM was right: the cached class governs the
**decision** to start a step, not the **advance** of one already running —
`ent_update_all` calls `step_advance` whenever `ent_step` is non-zero and that
path never consults the class. The test now drains in-flight steps first and
says so. It is also why control 1 shows zero movers: there, no step is ever
started to be in flight.

---

## 8. Movement and rendering equivalence — §21.7, §10

### 8.1 Entity-state equivalence

`tools/compare_entities.py`, all fourteen fields §7 lists —
`ent_def`, the behaviour classification, metatile coordinates, signed
offsets, the derived world pixel, direction, remaining movement frames,
behaviour timer, animation timer, pose, flags — plus the movement attempt,
accept and refuse counts.

**The baseline has no cache**, so its classification is derived the way the
baseline itself derives it: `ent_def` indexed into the layout's record table.
That is the comparison that matters — the candidate must agree with what the
baseline *computed*.

| State | Route | Baseline missed | Candidate missed | Identical | Verdict |
|---|---|--:|--:|---|---|
| 0, player only | mixed | 0 | 0 | 456/456 | **EQUIVALENT** |
| 1, +2 NPCs | mixed | 0 | 0 | 458/458 | **EQUIVALENT** |
| 2, +4 NPCs | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| 4, +8 NPCs | mixed | **1** | 0 | 9/459 | NOT EQUIV — overloaded |
| **4, +8 NPCs** | **horizontal** | **0** | **0** | **440/440** | **EQUIVALENT** |
| 5, +12 NPCs | mixed | 31 | 4 | 17/426 | NOT EQUIV — overloaded |
| 5, +12 NPCs | horizontal | 4 | 0 | 9/436 | NOT EQUIV — overloaded |
| 6, +8 crowded | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| **7, +12 crowded** | **horizontal** | **0** | **0** | **440/440** | **EQUIVALENT** |
| 8, stationary mixed | mixed | 0 | 0 | 460/460 | **EQUIVALENT** |
| **9, moving mixed** | mixed | 0 | 0 | **460/460** | **EQUIVALENT** |

**Every NOT EQUIVALENT is a population where the BASELINE missed a deadline**,
and the divergence is attributable rather than argued: a build that misses a
deadline skips a main-loop body, so its entities fall one animation frame
behind and every timer diverges. States 4 and 7 were NOT EQUIVALENT on the
mixed route and **EQUIVALENT on a column-crossing-only route where the
baseline is deadline-clean** — 440 of 440 identical. That is the
deadline-clean counterpart §10 asks for, obtained by changing the route
rather than by weakening the oracle.

**State 5, twelve distributed entities, has no deadline-clean route on the
baseline**, so it is reported only as an overloaded comparison.

### 8.2 Two harness errors, both of which produced false differences

Recorded because they are the same class of error twice and the fix made the
comparison stricter, not looser.

1. **Legs were measured in main-loop iterations, not frames.** The candidate
   is faster, so it reached a given iteration count at a different point
   within a frame; the inter-leg pause then left the two builds a frame out
   of phase. State 1 reported six differing samples, every one of them slot
   0's VISIBLE and DRAWN bits at the moment an NPC crossed the viewport edge.
   The ROM responds to input per *frame*, so legs are now measured in frames.
2. **Samples were paired by list position.** A sample landing on the other
   side of a measurement window's edge shifted the whole tail by one. Samples
   are now tagged with the ROM's own `frame_count` and paired by it, and the
   non-overlapping counts are printed so a shrinking overlap cannot hide
   behind a passing verdict.

### 8.3 Rendering equivalence

`tools/compare_streams.py` — all 256 OAM bytes, both nametables, both
attribute tables, palette RAM, the committed camera, the scroll shadows,
PPUCTRL/PPUMASK, the streaming cursors and the player's state. Results in
§17.

---

## 9. Gross and net cycle savings — §21.8

Measured per call in 008-C.1 and re-measured here as a whole-frame figure.

| | Cycles |
|---|--:|
| `def_byte_beh`, per call, measured | **86** |
| Calls per frame at 8 active, measured | 10–16 |
| **Gross removed, worst binding frame** | **1,378** (16 calls) |
| `jsr`/`rts` pair per call, also removed | 12 |
| **Replacement**, `lda ent_beh, x` × 16 | **64** |
| Four `ldx cnt1` reloads removed | 12 |
| **Added at spawn**, per entity, once | **12** |

`ent_update_all`, over 280 frame-aligned pairs of the state-9 route:

| | Baseline | Candidate | Δ |
|---|--:|--:|--:|
| mean | 2,094 | **878** | **−1,216** |
| max | 2,434 | **1,264** | **−1,170** |
| on the baseline's binding frame | 2,288 | — | — |
| on the candidate's binding frame | — | **853** | — |

`ent_draw_all` mean 3,673 → 3,678 and max 3,799 → 3,804: **unchanged**, as it
must be. The cache touches the update path only.

---

## 10. Frame-aligned comparison and the two binding frames — §21.9, §21.10, §1

**The two figures §1 requires be kept apart.**

### 10.1 The binding frame of each build — different frames

| | Baseline | Candidate |
|---|---|---|
| `frame_count` | **146** | **116** |
| crossing | row | row |
| rendered | 3 | 3 |
| **entities moving** | **0** | **1** |
| reclaimable idle | **3,517** (−983) | **4,949** (+449) |
| `ent_update_all` | 2,288 | 853 |

**Improvement in the workload minimum: +1,432 cycles.** Those are different
frames, so this is a property of the workload, not of any frame.

Cross-checked both ways:

* the **baseline's** binding frame, measured on the candidate: **4,966**
  (+1,449);
* the **candidate's** binding frame, measured on the baseline: **3,675**
  (+1,274).

### 10.2 Frame-aligned net saving — the same frame on both builds

280 frames, every one measured instruction-level on both builds, paired by
the ROM's own frame counter. 0 overruns and 0 incomplete samples on either
side.

| | Cycles |
|---|--:|
| **minimum** | **+909** |
| median (typical) | **+1,263** |
| mean | +1,211 |
| **maximum** | **+1,460** |

| Condition | min | median | max | frames |
|---|--:|--:|--:|--:|
| row crossing | +924 | +1,265 | +1,449 | 18 |
| column crossing | +910 | +1,101 | +1,362 | 17 |
| no crossing | +909 | +1,264 | +1,460 | 245 |
| 3 rendered | +909 | +1,258 | +1,460 | 264 |
| **no entity moving** | **+1,348** | **+1,448** | +1,460 | 52 |
| **at least one moving** | **+909** | **+1,104** | +1,362 | 228 |

### 10.3 Why the binding frame moved, and it is not a surprise

**The saving is larger when nothing is moving.** A moving entity skips
`anim_advance`'s class read — it branches to `walking` before the lookup — so
it had *one* lookup to remove where an idle entity had two. The cache
therefore helps idle entities about 340 cycles more than moving ones, and
that is exactly enough to swap the two classes:

| Class | Baseline worst | Candidate worst |
|---|--:|--:|
| no entity moving | **3,517** ← binding | 4,966 |
| at least one moving | 3,675 | **4,949** ← binding |

§12's instruction not to assume the original worst frame remains the worst
is confirmed by measurement, and the mechanism is understood rather than
merely observed.

---

## 11. Synchronized expensive workloads — §13, §21.11

Three kinds of evidence, kept apart, from
`tools/measure_synchronized.py --state 9`.

### 11.1 Representative — controller-reachable, nothing written

460 frames, every one measured instruction-level. **0 overruns, 0 incomplete
samples, 0 reservation violations.** Worst reclaimable idle **4,846**
(+346).

**What the route actually produced:**

| Co-occurrence | Frames |
|---|--:|
| 1 movement decision | 31 |
| 2 movement decisions | 5 |
| 2 accepted in one frame | 5 |
| OAM occupancy fell (clipping or shrink) | 6 |
| a **column** crossing with a movement decision | 2 |
| a **row** crossing with a movement decision | **0** |

| Condition | Worst idle | Margin | Frames |
|---|--:|--:|--:|
| ROW crossing + 3 rendered | 4,846 | +346 | 31 |
| COLUMN crossing + 3 rendered | 6,223 | +1,723 | 22 |
| a movement decision in the frame | 6,223 | +1,723 | 36 |
| a step advancing AND a row crossing | 4,846 | +346 | 24 |
| a refused decision in the frame | 21,803 | +17,303 | 3 |
| OAM occupancy fell in the frame | 5,859 | +1,359 | 6 |

**The expensive co-occurrence the route never reaches is a row crossing with a
movement decision** — zero frames of 460. That is not luck: the fixture
phases the behaviour timers deliberately (`ent_timer = slot * 8 + 8`) so the
eight entities do not all evaluate together.

### 11.2 Instrumented bounds — entity RAM written

Every active slot forced into the expensive case on a crossing frame. **These
are upper bounds on cost, not reachable workloads, and no frequency may be
inferred from them.**

| Forced condition | Row crossing | Column crossing |
|---|--:|--:|
| all 8 **decide** | **3,933 (−567)** | 5,154 (+654) |
| all 8 complete a step | 6,579 (+2,079) | 7,406 (+2,906) |
| all 8 mid-step | 4,801 (+301) | 6,167 (+1,667) |

19 qualifying frames found per condition.

### 11.3 The shortfall, reported rather than buried

**`decide/row` leaves 3,933 cycles — a margin of −567.** Seven simultaneous
movement decisions (one slot was mid-step) in a row-crossing frame exceed the
reservation.

This is the engine's worst case at eight active entities, and the recommended
workload is safe from it for one reason: **the behaviour timers are phased.**
That phasing is a property of the benchmark fixture, not of the engine, so it
is a constraint a production behaviour system inherits — if a future system
lets eight NPCs re-evaluate on the same frame, this is what it costs.

**The first version of this measurement reported three of the six conditions
as unreachable.** They were not: the six passes share one emulator, the
player had walked to the end of its travel, and the camera had stopped
crossing boundaries. Each pass now reloads the scene first.

---

## 12. Sustained qualification — §15, §21.13

36,232 frames of state 9. **Monitoring classes, kept distinct as §2 of the
acceptance requires:**

| Channel | Coverage | What it establishes |
|---|--:|---|
| **EXHAUSTIVE** | **36,232 of 36,232 frames** | missed deadlines, refused VRAM updates, refused metasprites, engine errors, queue peak, the active population, the rendered count, the moving count, and every per-slot metatile change |
| **INSTRUCTION-LEVEL** | **1,200 of 36,232 frames** (30 bursts of 40) | complete-frame cycle accounting — the only basis for any idle or reservation figure |
| **SAMPLED ORACLES** | **30 frames** | the tile oracle, the palette oracle, and the OAM prefix invariant |
| **END-OF-RUN** | once | aggregates and the camera against its limits |

### 12.1 Exhaustive results

| | |
|---|--:|
| Frames | **36,232** |
| Missed frame deadlines | **0** |
| VRAM updates refused | **0** |
| Metasprites refused | **0** |
| Engine errors | **0** |
| Queue high-water mark | **59 of 84** |
| Active population held | 8 throughout |
| **Completed movement steps** | **3,175** — DOWN 681, LEFT 906, RIGHT 908, UP 680 |
| Tile lines streamed | 1,745 rows / 2,045 columns |
| Row crossings with 3 rendered | **553** (of which **443** with movement) |
| Column crossings with 3 rendered | **864** |
| Rendered-count distribution | 1:499 · 2:9,440 · **3:11,054** · 4:13,026 · 5:2,213 |
| Moving-population distribution | 0:7,572 · 1:10,710 · 2:14,732 · 3:3,218 |
| Frames rendering at least 3 | 26,293 (72.6%) |
| Frames rendering **more** than 3 | 15,239 (42.1%) |

### 12.2 Instruction-level results, with their exact sample counts

**§2 of the acceptance is explicit about this, so the counts are stated
beside every figure. 443 row crossings coincided with NPC movement; 23 of
them received complete-frame cycle measurement.**

| Class | Worst idle | Margin | **Frames measured** |
|---|--:|--:|--:|
| any measured frame | 3,986 | −514 | **1,200** |
| exactly 3 rendered | **4,571** | **+71** | **343** |
| ROW crossing + 3 rendered | 4,571 | +71 | **24** |
| **ROW crossing + 3 rendered + MOVING** | **4,571** | **+71** | **23** |
| COLUMN crossing + 3 rendered | 6,128 | +1,628 | **26** |
| no entity moving | 4,011 | −489 | **214** |

**Reservation violations within the recommended workload (≤ 3 rendered): 0.**

### 12.3 The four violations at four rendered NPCs — §1 of the acceptance

Recorded in full, not reclassified:

| Frame | Idle | Margin | Rendered | Crossing | Moving |
|--:|--:|--:|--:|---|--:|
| 14,440 | 3,989 | **−511** | 4 | row | 1 |
| 20,424 | 3,986 | **−514** | 4 | row | 1 |
| 26,407 | 4,011 | **−489** | 4 | row | 0 |
| 31,225 | 4,339 | **−161** | 4 | row | 3 |

**All four are four-rendered row crossings.** They establish that the
recommended eight-active / three-rendered workload **must not be generalized
to eight-active / four-rendered operation.**

Four rendered NPCs plus the player is five 16×16 metasprites on a scanline,
which already exceeds the native four-metasprite limit — so the CPU
reservation and the sprite limit are crossed by the same frames. **Three
rendered is the binding population on both axes.**

The fixture's NPCs pace and nothing manages their visibility, so over 36,232
frames a fourth and fifth wander into view on 42.1% of frames. Production
visibility and activation policy is M1-D.2's subject, and nothing here
anticipates it. The route was **not** adjusted to avoid those frames: §7
forbids modifying the fixture for a more favourable capacity result, and that
applies to the route as much as to the layout.

### 12.4 The sampled channel's limit, said plainly

The instruction-level channel measured **1,200 of 36,232 frames**, so its
minimum is a sample's minimum and not the run's. It cannot show that no frame
anywhere violated the reservation. What it does show is that the binding class
— a row crossing, three rendered, with movement — was measured 23 times and
held the reservation on all 23.

**The 4,571-cycle figure supersedes the 4,846 of the 440-frame classified
route**, because it is worse and both are measured. The classified route
covers a small part of the map; this run covers much more of it. **Cite +71.**

---

## 13. Capacity requalification — §14, §21.12

### 13.1 The population series, re-measured

Seven conditions per population, complete-frame accounting, every frame
measured:

| Population | 008-C.1 worst idle | **Candidate** | Overruns |
|---|--:|--:|--:|
| +4 NPCs | 4,633 | **5,344** | 0 |
| +6 NPCs | 2,333 | **3,218** | 0 |
| **+8 NPCs** | 314 *(2 overruns)* | **1,367** | **0** |
| +12 NPCs | — *(overran)* | 104 | **4** |
| +8 crowded | — | **1,482** | 0 |
| **+12 crowded** | — *(overran)* | **306** | **0** |
| 8 active / 3 rendered, stationary | 3,633 | **4,972** | 0 |
| **8 active / 3 rendered, moving** | 3,517 | **4,896** | 0 |

### 13.2 The seven capacities

| # | Capacity | 008-C.1 | **Candidate** |
|--:|---|--:|--:|
| 1 | raw calculated CPU | 7 | **7** |
| 2 | **raw measured deadline-clean** | **6** | **8** distributed (12 crowded) |
| 3 | **retaining the 4,500 reservation** | 4 (margin **+133**) | **4** (margin **+844**) |
| 4 | **sustained-qualified** | *none — the target failed* | **3 rendered with 8 active**, margin **+71** |
| 5 | native OAM | 15 metasprites | **15** |
| 6 | **native scanline** | 4 metasprites total, **player included** | **unchanged** |
| 7 | entity table | 8 proposed / 12 benchmark | **unchanged** |

**Capacities 1 and 2 are raw CPU and are not production rendering capacity.**
Capacity 6 is unchanged by anything in this assignment and is the limit that
three-rendered shares with capacity 4.

**Capacity 4 is the new row**, and it is the one the assignment was for: the
eight-active / three-rendered workload is now sustained-qualified over 36,232
frames. It did not exist before, because the target failed.

### 13.3 The pinned population boundary, moved a fourth time

| | |
|---|---|
| M1-D.0 | **four** — four, six and eight all overran |
| 008-A, Lever 0 | **eight** — four and six became clean |
| 008-B, Lever 1 | **twelve** — eight became clean |
| 008-C.1, the benchmark correction | **eight** — movement made eight overrun again. The first move *downward* |
| **008-C.2, Lever 4** | **twelve** — eight is clean again, and so is twelve-crowded |

Both assertions moved together, as §14 requires: the negative pin now holds
**state 5, twelve distributed entities** (4 overruns), and the positive list
is **four, six, eight and twelve-crowded**. Neither test was deleted.

**This pin has objected four times to a capacity claim going stale, and
nothing else in the suite cares where the boundary is.**

---

## 14. Memory — §16, §21.14

**Measured** from the build's own `ld65` map:

| | 008-C.1 | **Candidate** | Δ |
|---|--:|--:|--:|
| Zero page | 158 | **158** | **0** |
| OAM shadow / PPU queue / stack | 256 each | 256 each | 0 |
| Working memory (BSS) | 569 | **581** | **+12** |
| **Committed** | 1,495 | **1,507** of 2,048 | +12 |
| **Free** | 553 | **541** | **−12** |
| Stack high-water | `$01F3`, 12 bytes deep | **`$01F3`**, margin 244 | 0 |

**One byte per entity, twelve at `ENT_MAX = 12`.** Exactly the §16
expectation. The zero page is untouched — the array is in BSS, where
`lda abs,x` costs the same 4 cycles as `lda zp,x` and zero page is the
scarcer resource.

`ent_beh` links at **`$0634`–`$063F`**, within one page, so no read pays the
"oops" cycle.

**Computed, not linked** — the eight-slot production proposal with the cache:
committed 1,458, **590 free**. No eight-slot build has been linked, and this
is not described as measured.

No unrelated memory optimization was introduced.
